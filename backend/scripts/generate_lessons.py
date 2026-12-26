"""Drafts lesson content and MCQ quizzes with the Groq model, then validates them.

Usage (from backend/):  uv run python scripts/generate_lessons.py [--force] [--only slug,slug]
Existing hand-written lessons only receive a quiz and an explorer link; their text is kept.
Generated lessons are flagged ai_generated=true and shown with a review notice in the app.
"""

import argparse
import json
import re
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import truststore

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.seed import SYLLABUS_PATH, slugify  # noqa: E402
from app.schemas.lessons import LessonContent, QuizQuestion  # noqa: E402

OUT = ROOT / "app" / "content" / "lessons"
URL = "https://api.groq.com/openai/v1/chat/completions"
CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

EXPLORER = {
    "simple-linear-regression": "linear_regression", "multiple-linear-regression": "linear_regression",
    "polynomial-regression": "polynomial", "ridge-regression": "ridge", "lasso-regression": "lasso",
    "elastic-net": "elastic_net", "decision-tree-regression": "decision_tree_regression",
    "random-forest-regression": "random_forest_regression", "logistic-regression": "logistic_regression",
    "k-nearest-neighbors": "knn", "naive-bayes": "naive_bayes", "decision-tree": "decision_tree",
    "random-forest": "random_forest", "support-vector-machine": "svm", "k-means": "kmeans",
    "hierarchical-clustering": "hierarchical", "dbscan": "dbscan", "mean-shift": "mean_shift",
    "principal-component-analysis-pca": "pca", "linear-discriminant-analysis-lda": "lda", "t-sne": "tsne",
    "adaboost": "adaboost", "gradient-boosting": "gradient_boosting", "xgboost": "gradient_boosting",
    "boosting": "adaboost", "bagging": "random_forest", "bias-and-variance": "polynomial",
    "overfitting-and-underfitting": "polynomial", "regularization": "ridge",
}
VISUALIZER = {
    "simple-linear-regression": "linear-regression", "logistic-regression": "classification-threshold",
    "classification-metrics": "classification-threshold", "k-means": "kmeans", "gradient-descent": "gradient-descent",
}

SYSTEM = (
    "You are an expert machine learning educator writing accurate, clear course material. "
    "Return ONLY one JSON object, no markdown fences. Never invent facts, library functions or results. "
    "In JSON strings write LaTeX with doubled backslashes (for example \\\\frac{a}{b}). "
    "Keep LaTeX valid for KaTeX. Python code must be short, correct and runnable."
)

LESSON_SPEC = """Write a lesson on "{title}" (section: {section}, module: {module}, level: {difficulty}).
JSON keys:
- summary: 1-2 sentences.
- why: short paragraph on why it matters.
- intuition: short paragraph using an everyday analogy.
- math: list of 2-5 objects {{title, latex, explanation}} with key formulas (empty list if the topic has no real math).
- steps: 5-8 strings explaining how it works step by step.
- assumptions, advantages, limitations, use_cases, mistakes: lists of 3-5 short strings each.
- example: a small worked example with concrete numbers you have verified by hand.
- code: a short runnable Python snippet (scikit-learn, or PyTorch/Keras/Hugging Face for deep learning and NLP topics, or plain Python for agent topics).
- interview: exactly 6 objects {{level, q, a}}: 2 "beginner", 2 "intermediate", 2 "advanced", with correct concise answers.
- quiz: exactly 5 multiple-choice objects {{q, options, answer, explanation}} with 4 options each, answer = zero-based index of the correct option, and the correct option position varied across questions.
"""

QUIZ_SPEC = """Write 5 multiple-choice questions to test understanding of the lesson "{title}".
Lesson summary: {summary}
Return JSON: {{"quiz": [{{"q": str, "options": [4 strings], "answer": zero-based index, "explanation": str}}]}}.
Vary the position of the correct option. Questions must have exactly one correct answer."""


def call(user: str) -> dict:
    s = get_settings()
    body = {
        "model": s.groq_model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
        "temperature": 0.3,
        "max_completion_tokens": 7000,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
    }
    for attempt in range(6):
        try:
            r = httpx.post(URL, json=body, headers={"Authorization": f"Bearer {s.groq_api_key}"}, timeout=180, verify=CTX)
        except httpx.HTTPError as e:
            print("  network error, retrying:", e, flush=True)
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 429:
            wait = float(r.headers.get("retry-after", 20)) + 2
            print(f"  rate limited, sleeping {wait:.0f}s", flush=True)
            time.sleep(wait)
            continue
        if r.status_code >= 400:
            print("  API error", r.status_code, r.text[:200], flush=True)
            time.sleep(5)
            continue
        text = r.json()["choices"][0]["message"]["content"] or ""
        text = text.replace("\u2011", "-").replace("\u202f", " ").replace("\u00a0", " ")
        text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            print("  invalid JSON, retrying:", e, flush=True)
    raise RuntimeError("no valid response")


def valid_quiz(items: list[dict]) -> list[QuizQuestion]:
    quiz = [QuizQuestion.model_validate(i) for i in items]
    for q in quiz:
        if len(q.options) != 4 or not 0 <= q.answer < 4 or len(set(q.options)) != 4:
            raise ValueError("bad quiz item")
    if len(quiz) < 3:
        raise ValueError("too few quiz items")
    return quiz


def process(item: dict, force: bool) -> str:
    slug = item["slug"]
    path = OUT / f"{slug}.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    explorer = EXPLORER.get(slug)
    try:
        if existing and not existing.get("ai_generated"):
            if existing.get("quiz") and not force:
                return f"skip {slug}"
            data = call(QUIZ_SPEC.format(title=item["title"], summary=existing["summary"]))
            existing["quiz"] = [q.model_dump() for q in valid_quiz(data["quiz"])]
            if explorer:
                existing["explorer"] = explorer
            path.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
            return f"quiz  {slug}"
        if existing and not force:
            return f"skip {slug}"
        for attempt in range(3):
            try:
                data = call(LESSON_SPEC.format(**{k: item[k] for k in ("title", "section", "module", "difficulty")}))
                data["quiz"] = [q.model_dump() for q in valid_quiz(data.get("quiz", []))]
                data["ai_generated"] = True
                data["explorer"] = explorer
                data["visualizer"] = VISUALIZER.get(slug)
                LessonContent.model_validate(data)
                path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                return f"lesson {slug}"
            except Exception as e:  # noqa: BLE001
                print(f"  {slug}: validation failed ({e}); retry {attempt + 1}", flush=True)
        return f"FAILED {slug}"
    except Exception as e:  # noqa: BLE001
        return f"FAILED {slug}: {e}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    if not get_settings().groq_api_key:
        sys.exit("GROQ_API_KEY is not set.")
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.loads(SYLLABUS_PATH.read_text(encoding="utf-8"))
    items = []
    for s in data["sections"]:
        for m in s["modules"]:
            for title in m["lessons"]:
                items.append({"slug": slugify(title), "title": title, "section": s["title"],
                              "module": m["title"], "difficulty": m.get("difficulty", "beginner")})
    only = {x for x in args.only.split(",") if x}
    if only:
        items = [i for i in items if i["slug"] in only]
    print(f"{len(items)} lessons to process", flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for result in ex.map(lambda i: process(i, args.force), items):
            done += 1
            print(f"[{done}/{len(items)}] {result}", flush=True)


if __name__ == "__main__":
    main()