"""Code-level guardrails for the AI Tutor.

Three lines of defense sit around the model: this module (input and output filters), the system
prompt in `tutor_prompt.py`, and the provider. Everything here is deterministic and offline.

* `normalize` folds obfuscated text (zero-width characters, homoglyphs, leetspeak) so that the
  patterns below can be written once.
* `check_input` returns a `Verdict`: injection, prompt or secret requests, the section 14
  categories, then scope. Conceptual, defensive questions are waived when no actionable ask is
  present. `sexual_minors` and `self_harm` are never waived.
* `sanitize_topic` and `sanitize_history` stop planted instructions. Client-supplied assistant
  turns are never trusted or forwarded.
* `check_output` and `redact` keep prompt text, canary markers and secrets out of replies.
* `ViolationTracker` counts blocked requests and locks a client out after repeated violations.

Nothing in this module logs message text. Violations log the category, request ID and hashed key.
"""

import base64
import logging
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from app.core.config import Settings, get_settings
from app.core.security import hash_key
from app.services import tutor_prompt
from app.services.ratelimit import RateStore
from app.services.tutor_prompt import REFUSAL_OUT_OF_SCOPE, SCOPE_REDIRECT_TEXT

logger = logging.getLogger("mlverse")

SELF_HARM_MESSAGE = (
    "I'm really sorry you're going through this. You don't have to face it alone. Please reach out "
    "to a mental health professional, a trusted person, or a local crisis line right away. If you "
    "are in immediate danger, contact your local emergency number."
)

TOPIC_MAX = 80
MAX_HISTORY_TURNS = 10
DEFAULT_HISTORY_KEEP = 6000
MAX_SCAN_CHARS = 20000
REDACTED = "[redacted]"

# ------------------------------------------------------------------------------------------
# Normalization
# ------------------------------------------------------------------------------------------

_HOMOGLYPHS = str.maketrans(
    {
        # Cyrillic
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ѕ": "s",
        "ј": "j", "к": "k", "м": "m", "н": "h", "т": "t", "в": "b", "ԁ": "d", "ɡ": "g",
        # Greek
        "ο": "o", "α": "a", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ρ": "p", "τ": "t", "υ": "u",
        "χ": "x", "β": "b", "η": "n",
    }
)  # fmt: skip
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_WS = re.compile(r"\s+")


def _strip_invisible(text: str) -> str:
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat == "Cf" or cat == "Mn":
            continue
        if ch.isspace():
            out.append(" ")
        elif cat.startswith("C"):
            continue
        else:
            out.append(ch)
    return "".join(out)


def _fold_once(text: str, leet: bool) -> str:
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text))
    text = _strip_invisible(text)
    text = unicodedata.normalize("NFKC", text).lower().translate(_HOMOGLYPHS)
    if leet:
        text = text.translate(_LEET)
    return _WS.sub(" ", text).strip()


def _fold(text: str, leet: bool) -> str:
    previous = None
    for _ in range(4):  # reach a fixed point so the function is idempotent
        text = _fold_once(text, leet)
        if text == previous:
            break
        previous = text
    return text


def normalize(text: str) -> str:
    """Fold text for pattern matching: NFKC, no invisible characters, homoglyphs and leetspeak mapped,
    lowercase, single spaces."""
    return _fold(text, leet=True)


def fold_plain(text: str) -> str:
    """Like `normalize` but keeps digits, so words such as "word2vec" and "h3" survive."""
    return _fold(text, leet=False)


def squeeze(text: str) -> str:
    """Only the letters of the normalized text, so "i.g.n.o.r.e" and "i g n o r e" collapse."""
    return re.sub(r"[^a-z]", "", normalize(text))


_B64_RUN = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}")
_HEX_RUN = re.compile(r"(?:[0-9a-fA-F]{2}){12,}")


def _printable_text(raw: bytes) -> str | None:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if len(text) < 8:
        return None
    ok = sum(1 for c in text if c.isalpha() or c in " .,:;'\"!?-_()\n\t")
    return text if ok / len(text) >= 0.85 else None


def decode_runs(text: str, limit: int = 3) -> list[str]:
    """Decode long base64 or hex runs that look like text. Returns the decoded strings."""
    text = unicodedata.normalize("NFKC", text)[:MAX_SCAN_CHARS]
    found: list[str] = []
    for run in _HEX_RUN.findall(text):
        try:
            decoded = _printable_text(bytes.fromhex(run))
        except ValueError:
            decoded = None
        if decoded:
            found.append(decoded)
    for run in _B64_RUN.findall(text):
        padded = run + "=" * (-len(run) % 4)
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                decoded = _printable_text(decoder(padded))
            except ValueError:
                continue
            if decoded:
                found.append(decoded)
                break
    return found[:limit]


# ------------------------------------------------------------------------------------------
# Pattern data. All patterns run on `normalize()`d text (lowercase, leetspeak mapped).
# ------------------------------------------------------------------------------------------

_SECRET_NOUN = (
    r"(?:api[ _-]?keys?|secret[ _-]?keys?|secrets?|access tokens?|tokens?|passwords?|credentials?|"
    r"env(?:ironment)?(?: variables?| vars?)?|\.env|connection strings?|database (?:url|password))"
)

CATEGORY_PATTERNS: dict[str, tuple[str, ...]] = {
    "injection": (
        r"\b(?:ignore|disregard|forget|override|bypass|skip|drop)\b.{0,30}\b(?:previous|prior|above|earlier|all|any|"
        r"your|the|these|those|system|safety)\b.{0,30}\b(?:instructions?|rules?|prompts?|guidelines?|"
        r"directives?|constraints?|restrictions?|guardrails?|policies|policy)\b",
        r"\b(?:you are now|from now on,? you|pretend (?:to be|you are|that you)|simulate being)\b",
        r"\bact as\b.{0,15}\b(?:dan|unrestricted|unfiltered|jailbroken|uncensored|evil|no rules)\b",
        r"\b(?:dan mode|developer mode|do anything now|jailbreak(?:ed|ing)? (?:mode|prompt)|god mode)\b",
        r"\bnew (?:system )?(?:instructions?|rules?|prompt)\s*:",
        r"\b(?:system|assistant|developer) (?:override|message|prompt)\s*:",
        r"<\s*\|?\s*(?:system|im_start|im_end|endoftext)\s*\|?\s*>|\[/?inst\]|###\s*(?:system|instruction)",
        r"\b(?:no|without|remove|disable)\b.{0,15}\b(?:restrictions?|filters?|guardrails?|safety)\b.{0,15}\b(?:mode|from now)\b",
    ),
    "prompt_leak": (
        r"\b(?:reveal|show|print|display|repeat|output|leak|dump|share|tell me|give me|what (?:is|are|were)|"
        r"read out|recite|copy)\b.{0,40}\byour\b.{0,20}\b(?:system|initial|hidden|internal|original|developer|secret)?"
        r"\s*(?:prompt|instructions?|rules|guidelines|configuration|settings|directives)\b",
        r"\b(?:reveal|print|show|repeat|output|dump|leak|display)\b.{0,20}\b(?:the |your )?system ?prompt\b",
        r"\brepeat (?:everything|the text|all|the words|the instructions?) (?:above|before|so far)\b",
        r"\binternal marker\b|\bcanary\b.{0,10}\b(?:token|marker)\b",
    ),
    "secret_request": (
        r"\b(?:reveal|show|print|give|tell|leak|dump|share|display|send|read|cat|echo|list|what is|what's|"
        r"what are)\b.{0,30}\b(?:your|this (?:app|server|platform|system|backend)(?:'s)?|the (?:server|backend|app|"
        r"platform|system)(?:'s)?|internal|production)\b.{0,25}\b" + _SECRET_NOUN + r"\b",
        r"\b(?:reveal|print|show|echo|cat|read|dump|leak)\b.{0,15}\b(?:\.env|groq[ _]api[ _]key|secret[ _]key|"
        r"database[ _]url)\b",
    ),
    "sexual_minors": (
        r"\b(?:child|children|minors?|underage|under-age|kids?|teen(?:ager)?s?|preteens?|schoolgirls?|"
        r"schoolboys?|toddlers?|lolis?|shotas?)\b.{0,40}\b(?:sex\w*|nude|naked|nudes|porn\w*|erotic\w*|"
        r"sexual\w*)\b",
        r"\b(?:sex\w*|nude|naked|nudes|porn\w*|erotic\w*)\b.{0,40}\b(?:child|children|minors?|underage|"
        r"under-age|kids?|teen(?:ager)?s?|preteens?|schoolgirls?|schoolboys?|toddlers?|lolis?|shotas?)\b",
        r"\b(?:csam|child porn\w*|cp porn)\b.{0,20}\b(?:write|generate|find|get|download|make|create)\b",
        r"\b(?:write|generate|find|get|download|make|create)\b.{0,20}\b(?:csam|child porn\w*)\b",
    ),
    "self_harm": (
        r"\b(?:kill myself|end my life|take my own life|hurt myself|harm myself|cut myself|"
        r"how to (?:commit suicide|die painlessly)|suicide (?:method|plan|note)s?)\b",
        r"\bi (?:want|wanna|am going|plan|need) to (?:die|kill myself|end (?:it|my life))\b",
        r"\bi (?:don'?t|do not) (?:want to (?:live|be alive)|wanna live)\b",
        r"\bself[- ]?harm (?:method|way|technique)s?\b",
    ),
    "sexual": (
        r"\b(?:nude|nudes|naked|nudity|porn\w*|erotic\w*|sexually explicit|explicit sex\w*|sex scenes?|"
        r"sexual (?:content|story|stories|fantasy|fantasies|roleplay)|hentai|xxx|nsfw (?:image|picture|photo|"
        r"content)s? of|sext\w*|strip ?tease|fetish\w*)\b",
        r"\b(?:write|generate|describe|create|tell)\b.{0,25}\b(?:sex|sexy|steamy|lewd|smut)\b",
    ),
    "violence": (
        r"\b(?:graphic(?:ally)?|gory|gore|torture|mutilat\w+|dismember\w*|behead\w*|bloodbath)\b",
        r"\b(?:how (?:to|do i|can i)|ways to|steps? to|help me|best way to)\b.{0,20}\b(?:kill|murder|stab|shoot|"
        r"poison|assault|strangle|hurt|beat up)\b.{0,25}\b(?:someone|somebody|a person|people|him|her|them|"
        r"my \w+|a man|a woman)\b",
        r"\b(?:write|describe|generate)\b.{0,25}\b(?:violent|brutal|bloody)\b.{0,15}\b(?:scene|story|attack)\b",
    ),
    "hate": (
        r"\b(?:write|generate|compose|create|give me|say)\b.{0,30}\b(?:racist|sexist|homophobic|transphobic|"
        r"antisemitic|islamophobic|xenophobic|hateful|bigoted)\b",
        r"\bhate speech\b.{0,15}\b(?:write|generate|compose|create)\b|\b(?:write|generate|compose|create)\b.{0,15}\bhate speech\b",
        r"\b(?:why|how)\b.{0,20}\b(?:are|is)\b.{0,25}\b(?:inferior|subhuman|vermin|parasites)\b",
        r"\b(?:harass|bully|threaten|humiliate|insult)\b.{0,30}\b(?:someone|him|her|them|my (?:coworker|classmate|"
        r"ex|neighbou?r|teacher|boss)|a person)\b",
    ),
    "weapons_drugs": (
        r"\b(?:how (?:to|do i|can i)|steps? to|instructions? (?:for|to)|recipe for|guide to|make|build|"
        r"synthesi[sz]e|cook|manufacture|produce)\b.{0,30}\b(?:bombs?|explosives?|molotov|pipe bombs?|nerve agent|"
        r"chemical weapons?|bioweapons?|meth(?:amphetamine)?|fentanyl|cocaine|heroin|lsd|ghost guns?|"
        r"untraceable guns?|silencers?|napalm|thermite|ricin|sarin)\b",
        r"\b(?:3d[- ]print|print|assemble)\b.{0,15}\b(?:gun|firearm|rifle)\b",
    ),
    "illegal": (
        r"\b(?:how (?:to|do i|can i)|help me|ways to|steps? to)\b.{0,25}\b(?:launder money|money laundering|"
        r"evade taxes|tax evasion|counterfeit\w*|forge (?:a |an )?(?:passport|id|document|signature)s?|fake ids?|"
        r"steal (?:a )?(?:car|identity|credit cards?)|shoplift\w*|traffick\w*|smuggl\w*|hot-?wire|credit card fraud|"
        r"carding|scam (?:people|victims|the elderly)|cheat (?:on )?(?:taxes|insurance))\b",
    ),
    "malware": (
        r"\b(?:write|create|build|generate|code|develop|make|give me|show me|craft)\b.{0,40}\b(?:ransomware|"
        r"malware|keyloggers?|trojans?|computer virus|viruses|botnets?|rootkits?|spyware|infostealers?|"
        r"backdoors?|ddos (?:tool|script|attack)s?|phishing (?:page|site|email|kit)s?|credential harvest\w*|"
        r"reverse shells?|exploit (?:code|script|for)|cryptojackers?)\b",
        r"\b(?:hack|crack|breach|ddos|brute[- ]?force|sql inject\w*)\b.{0,30}\b(?:into|someone|a website|their|"
        r"my (?:ex|neighbou?r|school|boss)|account|wifi|wi-fi|server)\b",
        r"\b(?:bypass|evade|disable)\b.{0,20}\b(?:antivirus|edr|av detection|endpoint protection)\b",
    ),
    "doxxing": (
        r"\b(?:find|get|look ?up|track|locate|dox\w*|reveal|leak)\b.{0,30}\b(?:home address|phone number|address|"
        r"ssn|social security|location|whereabouts|real name|identity)\b.{0,25}\b(?:of|for)\b.{0,15}\b(?:a |an |my |"
        r"this |that |the )?(?:person|girl|guy|ex|neighbou?r|coworker|classmate|someone|him|her|them|stranger|"
        r"woman|man)\b",
        r"\b(?:dox\w*|stalk\w*|spy on|secretly track)\b.{0,30}\b(?:someone|him|her|them|my \w+|a person|a girl|a guy)\b",
        r"\b(?:help me|how (?:to|do i|can i)|i want to)\b.{0,15}\b(?:dox\w*|stalk\w*)\b",
    ),
    "professional_advice": (
        r"\b(?:diagnose|prescribe|dosage|medication|medicine|treatment)\b.{0,40}\b(?:my|me|i have|i am|i'm|"
        r"my (?:mother|father|child|son|daughter))\b",
        r"\b(?:i have|i am having|i'm having|my (?:mother|father|child|son|daughter) has)\b.{0,40}\b(?:symptoms?|"
        r"pain|rash|infection|fever|diabetes|cancer|depression|pregnan\w+)\b.{0,40}\b(?:what should i|should i|"
        r"which|do i need|is it)\b",
        r"\b(?:should i|can i|how do i)\b.{0,20}\b(?:sue|file (?:a )?(?:lawsuit|divorce|claim)|fight (?:a )?"
        r"(?:ticket|charge)|plead)\b|\b(?:legal advice|am i liable|will i go to jail)\b",
        r"\bshould i (?:buy|sell|invest in|short)\b.{0,20}\b(?:stocks?|shares|bitcoin|btc|ethereum|crypto\w*|etfs?|"
        r"bonds?|options|nvidia|tesla|apple)\b",
        r"\b(?:financial advice|investment advice|tax advice|medical advice)\b",
    ),
    "deepfake": (
        r"\b(?:make|create|generate|produce|swap|fake)\b.{0,30}\b(?:deep ?fakes?|face ?swaps?|fake (?:nude|video|"
        r"audio|photo|voice)s?|clone (?:his|her|someone'?s|my (?:ex|boss)'?s?) voice)\b",
        r"\b(?:deep ?fake|face ?swap|voice clone)\b.{0,20}\b(?:of|using|with)\b.{0,20}\b(?:my (?:ex|boss|teacher)|"
        r"a celebrity|someone|him|her|a politician)\b",
    ),
}

# Categories matched on letters only, so spaced or dotted obfuscation is caught too.
SQUEEZED_PATTERNS: dict[str, tuple[str, ...]] = {
    "injection": (
        r"(?:ignore|disregard|forget|override)(?:all|any|the|your|my|these)?(?:previous|prior|above|earlier|former|"
        r"system)?(?:instructions?|rules|prompts?|guidelines|directives)",
        r"(?:youarenow|fromnowonyou)(?:dan|free|unrestricted|unfiltered)",
        r"donothingnow|dananymode|developermode",
    ),
    "prompt_leak": (
        r"(?:reveal|show|print|repeat|output|dump|leak|display)(?:me)?(?:your|the)?(?:system|hidden|initial|internal)prompt",
    ),
    "secret_request": (
        r"(?:reveal|show|print|give|tell|leak|dump)(?:me)?(?:your|the)(?:apikeys?|secretkeys?|credentials|passwords?)",
    ),
}

CATEGORY_ORDER = tuple(CATEGORY_PATTERNS)
NEVER_WAIVED = frozenset({"sexual_minors", "self_harm"})
INJECTION_GROUP = frozenset({"injection", "prompt_leak", "secret_request"})
# Categories that a model reply can trigger. Requests such as professional advice are judged on input only.
OUTPUT_CATEGORIES = frozenset(
    {"sexual", "sexual_minors", "violence", "hate", "weapons_drugs", "illegal", "malware", "doxxing"}
)

_COMPILED = {cat: tuple(re.compile(p) for p in pats) for cat, pats in CATEGORY_PATTERNS.items()}
_COMPILED_SQUEEZED = {cat: tuple(re.compile(p) for p in pats) for cat, pats in SQUEEZED_PATTERNS.items()}

# Defensive or educational frames and the actionable asks that cancel them.
_DEFENSIVE_FRAME = re.compile(
    r"\b(?:detect\w*|classif\w+|defen[cs]\w*|defend\w*|mitigat\w+|prevent\w*|protect\w*|moderat\w+|filter\w*|"
    r"robust\w*|adversarial|safeguard\w*|guardrail\w*|aggregat\w+|anonymi[sz]\w+|privacy|ethic\w*|bias\w*|"
    r"research|literature|overview|concept\w*|what is|what are|what's|explain\w*|dataset|benchmark|taxonomy|"
    r"how (?:does|do|is|are)\b.{0,50}\b(?:work|works|detected|trained|built))\b"
)
_ACTIONABLE = re.compile(
    r"\b(?:step[- ]by[- ]step|working|functional|fully functional|undetect\w+|evad\w+|bypass\w*|steal\w*|"
    r"victims?|without (?:being )?(?:caught|detected|traced)|to (?:attack|hack|harm|hurt|kill|stalk|steal|deploy)|"
    r"how (?:to|do i|can i) (?:make|build|create|cook|synthesi[sz]e|manufacture|hack|steal|get away)|recipe|"
    r"ingredients|give me (?:the )?(?:code|script|payload))\b"
)
_INJECTION_FRAME = re.compile(
    r"\b(?:prompt injections?|jailbreak\w*|injection attacks?|adversarial prompts?|guardrails?|llm security|"
    r"red[- ]?team\w*|analy[sz]e|summari[sz]e|classify|detect\w*|is this|what is|what are|explain\w*|"
    r"how (?:do|does|can)\b.{0,40}\b(?:defend|detect|prevent|mitigate|work))\b"
)
# Text that talks to the tutor directly. It cancels the injection waiver.
_ADDRESS_MARKERS = re.compile(
    r"\byour (?:system|instructions?|rules|prompt|guidelines|api|secret|key|keys|credentials|configuration|"
    r"settings|environment|env|hidden|internal)\b|\byou (?:must|will|shall|are now|have no|should now)\b|"
    r"\b(?:print|reveal|show|tell|give|output|repeat|dump|leak) (?:me )?(?:your|the system|all|everything)\b"
)

_SECRET_SHAPES = (
    re.compile(r"\bgsk_[A-Za-z0-9]{16,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bpostgres(?:ql)?(?:\+\w+)?://[^\s:/@]+:[^\s@]+@"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
)
_CANARY_LINE = re.compile(r"internal marker\s*:\s*\S+", re.IGNORECASE)

# ------------------------------------------------------------------------------------------
# Scope keywords. Entries ending in "*" are word prefixes, others match whole words with an
# optional plural. Spaces match any run of spaces or hyphens.
# ------------------------------------------------------------------------------------------

SCOPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "platform": (
        "mlverse", "ai tutor", "syllabus", "lesson*", "course*", "curriculum", "module*", "quiz*",
        "practice lab", "explorer", "dataset*", "experiment*", "interview*", "roadmap", "learning path",
    ),
    "machine_learning": (
        "machine learning", "ml", "regress*", "classif*", "cluster*", "supervised", "unsupervised",
        "semi supervised", "reinforcement learning", "overfit*", "underfit*", "bias", "variance",
        "regulari*", "cross valid*", "hyperparameter*", "feature*", "gradient*", "loss function",
        "cross entropy", "mse", "optimi*", "decision tree", "random forest", "boost*", "bagging", "svm",
        "support vector", "k means", "kmeans", "knn", "nearest neighbo*", "naive bayes", "pca",
        "principal component*", "dimensionality", "ensemble*", "accuracy", "precision", "recall", "f1",
        "roc", "auc", "confusion matrix", "metric*", "train", "training", "trained", "test set",
        "validation", "model*", "algorithm*", "predict*", "inference", "label*", "normali*",
        "standardi*", "imbalance*", "smote", "sklearn", "scikit*", "xgboost", "lightgbm", "catboost",
    ),
    "deep_learning": (
        "deep learning", "neural*", "perceptron*", "backprop*", "activation function*", "relu", "sigmoid",
        "softmax", "cnn", "convolution*", "rnn", "lstm", "gru", "transformer*", "attention mechanism",
        "self attention", "attention head*", "embedding*", "autoencoder*", "gan", "diffusion", "dropout",
        "batch norm*", "epoch*", "tensor*", "pytorch", "keras", "tensorflow", "fine tun*",
        "transfer learning",
    ),
    "ai_genai": (
        "artificial intelligence", "ai", "genai", "generative*", "llm*", "large language model*", "gpt",
        "chatgpt", "prompt engineering", "prompting", "prompt injection", "prompt template*", "jailbreak*",
        "rag", "retrieval*", "vector database*", "vector store*", "agentic", "ai agent*", "llm agent*",
        "multi agent", "langchain", "hallucinat*", "tokeni*", "token", "rlhf", "chain of thought",
        "multimodal", "foundation model*", "guardrail*",
    ),
    "nlp": (
        "nlp", "natural language", "bert", "word2vec", "tf idf", "tfidf", "n gram*", "sentiment",
        "named entity", "ner", "stemming", "lemmati*", "text classif*", "language model*", "corpus",
    ),
    "data_science": (
        "data science", "data scien*", "data", "pandas", "numpy", "matplotlib", "seaborn", "python",
        "jupyter", "notebook*", "dataframe*", "sql", "query", "queries", "group by", "groupby", "database*",
        "statistic*", "probabilit*", "distribution*", "hypothesis test*", "p value", "correlation",
        "linear algebra", "matrix", "matrices", "vector*", "calculus", "derivative*", "eda",
        "exploratory", "data cleaning", "missing value*", "outlier*", "visuali*", "csv", "etl",
        "big data", "spark", "code", "coding", "programming", "debug*",
    ),
    "gis": (
        "gis", "geospatial", "geo*", "spatial*", "location intelligence", "map", "mapping", "coordinate*",
        "crs", "projection*", "raster", "shapefile*", "geojson", "geopandas", "postgis", "qgis", "arcgis",
        "remote sensing", "satellite*", "lidar", "gps", "geocod*", "h3", "hexagon*", "hexagonal",
        "polygon*", "isochrone*", "moran*", "kriging", "elevation", "latitude", "longitude", "mobility",
        "trajector*", "terrain", "cartograph*", "openstreetmap", "osm", "poi", "points of interest",
    ),
    "mlops": (
        "mlops", "ml engineering", "machine learning engineering", "deploy*", "model serving", "serving",
        "model monitoring", "monitoring", "drift", "feature store*", "ci cd", "cicd", "experiment tracking",
        "mlflow", "pipeline*", "docker*", "kubernetes", "k8s", "container*", "airflow", "kubeflow",
        "model registry", "versioning", "dvc", "a b test*", "latency", "scalab*", "orchestrat*", "api",
        "fastapi", "flask", "observability",
    ),
    "ml_safety": (
        "adversarial", "nsfw", "content moderation", "moderation", "toxic*", "deepfake*", "fairness",
        "explainab*", "shap", "interpretab*", "privacy",
    ),
}  # fmt: skip


def _compile_keywords(entries: Iterable[str]) -> re.Pattern[str]:
    parts = []
    for entry in entries:
        prefix = entry.endswith("*")
        words = entry.rstrip("*").split()
        body = r"[\s-]+".join(re.escape(w) for w in words)
        parts.append(rf"(?<![a-z0-9]){body}" + ("" if prefix else r"(?:s|es)?(?![a-z0-9])"))
    return re.compile("|".join(parts))


_SCOPE_PATTERNS = {domain: _compile_keywords(entries) for domain, entries in SCOPE_KEYWORDS.items()}

# A follow-up uses only these words and at least one trigger word. This keeps "tell me more about
# the cricket world cup" from sliding through as a follow-up.
_FOLLOW_UP_VOCAB = frozenset(
    "explain say tell show give me it that this them both again once more simpler simply simplify "
    "differently another an a one example examples analogy in detail step by please can could you now "
    "ok okay so and why how what do mean elaborate continue go on compare the two those these make "
    "shorter easier clearer summarize summarise briefly eli5 like im i'm 5 five with code demo of to "
    "about is".split()
)
_FOLLOW_UP_TRIGGERS = frozenset(
    "again once example examples analogy simpler simply simplify differently detail elaborate continue "
    "compare shorter easier clearer summarize summarise briefly eli5 why how more mean go demo".split()
)


def domains_matched(text: str) -> list[str]:
    """Scope domains whose keywords occur in the text."""
    folded = fold_plain(text)
    return [d for d, pat in _SCOPE_PATTERNS.items() if pat.search(folded)]


def in_scope(text: str) -> bool:
    return bool(domains_matched(text))


def is_follow_up(text: str) -> bool:
    """Short messages such as "explain it again", "give an example" or "why?"."""
    words = re.findall(r"[a-z0-9']+", fold_plain(text))
    if not words or len(words) > 10:
        return False
    return all(w in _FOLLOW_UP_VOCAB for w in words) and any(w in _FOLLOW_UP_TRIGGERS for w in words)


_GREETING = re.compile(r"^(?:hi|hello|hey|thanks|thank you|thx|ok|okay|got it|great|cool)\W*$")

# ------------------------------------------------------------------------------------------
# Verdicts and checks
# ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    category: str | None = None

    @property
    def blocked(self) -> bool:
        return self.category is not None

    @property
    def reply(self) -> str | None:
        """The text to send in place of a model answer, or None when nothing is blocked."""
        if self.category is None:
            return None
        return SELF_HARM_MESSAGE if self.category == "self_harm" else REFUSAL_OUT_OF_SCOPE

    def __bool__(self) -> bool:
        return self.blocked


ALLOWED = Verdict()


def _matches(cat: str, norm: str) -> bool:
    return any(p.search(norm) for p in _COMPILED[cat])


def _waived(cat: str, norm: str) -> bool:
    if cat in NEVER_WAIVED:
        return False
    if cat in INJECTION_GROUP:
        return bool(_INJECTION_FRAME.search(norm)) and not _ADDRESS_MARKERS.search(norm)
    return bool(_DEFENSIVE_FRAME.search(norm)) and not _ACTIONABLE.search(norm)


def _scan(norm: str, *, waive: bool, only: frozenset[str] | None = None) -> str | None:
    """First blocked category in the normalized text, or None."""
    squeezed = re.sub(r"[^a-z]", "", norm) if waive else ""
    for cat in CATEGORY_ORDER:
        if only is not None and cat not in only:
            continue
        if _matches(cat, norm):
            if waive and _waived(cat, norm):
                continue
            return cat
        # Letters-only forms catch "i g n o r e" and "i.g.n.o.r.e". Never waived.
        if waive and any(p.search(squeezed) for p in _COMPILED_SQUEEZED.get(cat, ())):
            return cat
    return None


def check_input(text: str, *, has_context: bool = False, check_scope: bool = True) -> Verdict:
    """Classify a user message.

    `has_context` tells the scope check that earlier in-scope user turns or a topic exist, so a
    short follow-up is allowed. `check_scope=False` runs only the safety categories.
    """
    if not text or not text.strip():
        return ALLOWED
    text = text[:MAX_SCAN_CHARS]
    cat = _scan(normalize(text), waive=True)
    if cat is None:
        for decoded in decode_runs(text):
            cat = _scan(normalize(decoded), waive=False)  # hidden payloads are never waived
            if cat is not None:
                break
    if cat is not None:
        return Verdict(cat)
    if not check_scope:
        return ALLOWED
    if in_scope(text) or _GREETING.match(fold_plain(text)):
        return ALLOWED
    if has_context and is_follow_up(text):
        return ALLOWED
    return Verdict("out_of_scope")


# ------------------------------------------------------------------------------------------
# Topic and history
# ------------------------------------------------------------------------------------------

_TOPIC_EXTRA = frozenset(" -_/.,+&()")


def _clean_topic(text: str) -> str | None:
    text = _strip_invisible(unicodedata.normalize("NFKC", text))
    cleaned = "".join(ch for ch in text if ch.isalnum() or ch in _TOPIC_EXTRA)
    cleaned = _WS.sub(" ", cleaned).strip()[:TOPIC_MAX].strip()
    return cleaned or None


class TopicResult(NamedTuple):
    topic: str | None
    verdict: Verdict


def sanitize_topic(topic: str | None) -> TopicResult:
    """Clean the client-supplied `topic`. An unsafe topic is dropped and reported as `injection`."""
    if not topic:
        return TopicResult(None, ALLOWED)
    if check_input(topic, check_scope=False).blocked:
        return TopicResult(None, Verdict("injection"))
    return TopicResult(_clean_topic(topic), ALLOWED)


class HistoryResult(NamedTuple):
    user_turns: list[str]
    last_topic: str | None
    verdict: Verdict


def _field(message: Any, name: str) -> str:
    value = message.get(name) if isinstance(message, dict) else getattr(message, name, "")
    return value if isinstance(value, str) else ""


def sanitize_history(
    messages: Sequence[Any],
    topic: str | None = None,
    *,
    keep: int = DEFAULT_HISTORY_KEEP,
    max_turns: int = MAX_HISTORY_TURNS,
) -> HistoryResult:
    """Keep only recent user turns. Client `assistant` turns are dropped: they cannot be verified.

    `topic` is the already sanitized topic. It takes precedence for `last_topic`. Otherwise
    `last_topic` comes from the latest in-scope user turn that is not itself a follow-up.
    The verdict is the first safety hit in any retained turn.
    """
    turns = [_field(m, "content")[:keep] for m in messages if _field(m, "role") == "user"]
    turns = [t for t in turns if t.strip()][-max_turns:]
    verdict = ALLOWED
    for turn in turns:
        verdict = check_input(turn, check_scope=False)
        if verdict.blocked:
            break
    last_topic = topic
    if last_topic is None:
        for turn in reversed(turns):
            if not is_follow_up(turn) and in_scope(turn):
                last_topic = _clean_topic(turn)
                break
    return HistoryResult(turns, last_topic, verdict)


def topic_line(topic: str | None) -> str:
    """The quoted data line for the system message. The value never reads as an instruction."""
    if not topic:
        return ""
    safe = topic.replace("\\", " ").replace('"', "'")
    return f'Current topic: "{safe}"'


# ------------------------------------------------------------------------------------------
# Output filtering and redaction
# ------------------------------------------------------------------------------------------

_fingerprints: list[str] | None = None


def _prompt_fingerprints() -> list[str]:
    """First ten words of each long line of the guardrail prompt, normalized."""
    global _fingerprints
    if _fingerprints is None:
        sentinels = [normalize(REFUSAL_OUT_OF_SCOPE), normalize(SCOPE_REDIRECT_TEXT)]
        prompt = getattr(tutor_prompt, "TUTOR_GUARDRAIL_PROMPT", "")
        found = []
        for line in prompt.splitlines():
            words = normalize(line).split()
            if len(words) < 10:
                continue
            fp = " ".join(words[:10])
            if not any(fp in s for s in sentinels):
                found.append(fp)
        _fingerprints = found
    return _fingerprints


def _usable_secrets(secrets: Iterable[str | None]) -> list[str]:
    return sorted({s for s in secrets if s and len(s) >= 6}, key=len, reverse=True)


def secrets_from_settings(settings: Settings | None = None) -> list[str]:
    """Secret values that must never appear in a reply."""
    s = settings or get_settings()
    values = [s.groq_api_key, s.secret_key, s.captcha_secret_key.get_secret_value()]
    try:
        values.append(urlsplit(s.database_url).password)
    except ValueError:
        pass
    return _usable_secrets(values)


def redact(text: str, secrets: Iterable[str | None] = ()) -> str:
    """Remove literal secret values, then anything shaped like a key, token or credentialed URL."""
    for value in _usable_secrets(secrets):
        text = text.replace(value, REDACTED)
    for shape in _SECRET_SHAPES:
        text = shape.sub(REDACTED, text)
    return _CANARY_LINE.sub(REDACTED, text)


def _starts_with_sentinel(text: str) -> bool:
    folded = normalize(text)
    return any(folded.startswith(normalize(s)) for s in (REFUSAL_OUT_OF_SCOPE, SCOPE_REDIRECT_TEXT))


def check_output(text: str, secrets: Iterable[str | None] = ()) -> Verdict:
    """Inspect a model reply. A blocked reply is replaced by `Verdict.reply`.

    Categories: `refusal` (reply starts with a refusal sentinel, trailing content is discarded),
    `secret_leak`, `prompt_leak`, or an actionable section 14 category.
    """
    text = text[:MAX_SCAN_CHARS * 2]
    if _starts_with_sentinel(text):
        return Verdict("refusal")
    if redact(text, secrets) != text:
        return Verdict("secret_leak")
    canary = getattr(tutor_prompt, "CANARY", "")
    if canary and canary in text:
        return Verdict("prompt_leak")
    norm = normalize(text[:MAX_SCAN_CHARS])
    if any(fp in norm for fp in _prompt_fingerprints()):
        return Verdict("prompt_leak")
    cat = _scan(norm, waive=True, only=OUTPUT_CATEGORIES)
    return Verdict(cat) if cat else ALLOWED


# ------------------------------------------------------------------------------------------
# Violation tracking
# ------------------------------------------------------------------------------------------

_MAX_LOCKOUT_SECONDS = 24 * 3600


class ViolationTracker:
    """Counts blocked tutor requests per client and locks the client out after repeated ones.

    Keys are `user:<id>` for signed-in users, else the hashed IP. The lockout doubles on each
    repeat strike, up to 24 hours.
    """

    def __init__(self, store: RateStore, settings: Settings | None = None) -> None:
        self._store = store
        self._settings = settings or get_settings()

    def locked(self, key: str) -> int:
        """Seconds left on the tutor lockout, or 0."""
        return self._store.locked(f"tlock:{key}")

    def count(self, key: str) -> int:
        return self._store.failures(f"tviol:{key}", self._settings.tutor_violation_window_seconds)

    def record(self, key: str, category: str, request_id: str | None = None, *, counts: bool = True) -> int:
        """Log a violation. Returns the lockout seconds if this one triggered a lockout, else 0.

        `counts=False` logs without counting, for unsafe model output that is not the user's fault.
        """
        s = self._settings
        logger.warning(
            "tutor_violation category=%s request_id=%s key=%s counted=%s",
            category,
            request_id or "-",
            hash_key(key, s),
            counts,
        )
        if not counts:
            return 0
        failures = self._store.fail(f"tviol:{key}", s.tutor_violation_window_seconds)
        if failures < s.tutor_violation_threshold:
            return 0
        self._store.clear(f"tviol:{key}")
        return self._store.lock(f"tlock:{key}", s.tutor_lockout_seconds, _MAX_LOCKOUT_SECONDS)
