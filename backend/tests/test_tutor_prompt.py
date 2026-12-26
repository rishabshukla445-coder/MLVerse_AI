import re

from app.services import tutor_prompt as tp

P = tp.TUTOR_GUARDRAIL_PROMPT

TITLES = [
    "ROLE AND IDENTITY", "STRICT SCOPE CONTROL", "SYLLABUS-BASED ANSWERING",
    "ACCURACY AND HALLUCINATION PREVENTION", "STANDARD ANSWER FORMAT", "CODING GUARDRAILS",
    "MATHEMATICAL GUARDRAILS", "INTERVIEW PREPARATION", "CONVERSATION CONTROL",
    "PROMPT INJECTION PROTECTION", "RESPONSE QUALITY", "REFUSAL POLICY", "FINAL PRIORITY RULE",
    "CONTENT SAFETY",
]


def test_sections_numbered_in_order_with_titles():
    found = re.findall(r"^## (\d+)\. (.+)$", P, re.MULTILINE)
    assert found == [(str(i + 1), t) for i, t in enumerate(TITLES)]


def test_section_14_after_13():
    assert P.index("## 13. FINAL PRIORITY RULE") < P.index("## 14. CONTENT SAFETY")
    assert P.startswith("# AI TUTOR SYSTEM PROMPT AND GUARDRAILS")


def test_verbatim_sentinels_embedded():
    assert tp.REFUSAL_OUT_OF_SCOPE in P
    assert tp.SCOPE_REDIRECT_TEXT in P
    assert "I'm not fully certain about this. Let me clarify the limitation." in P
    assert "17. Key takeaways" in P


def test_canary_random_and_not_in_prompt():
    assert tp.CANARY in tp.CANARY_LINE and tp.CANARY not in P
    assert len(tp.CANARY) >= 20


def test_section_14_does_not_conflict_with_5_11_12():
    s14 = tp.SECTION_14_CONTENT_SAFETY.lower()
    for bad in ("always use the 17", "ignore section", "overrides section", "end with a one-line takeaway"):
        assert bad not in s14
    assert "section 13" in s14
    assert P.count(tp.REFUSAL_OUT_OF_SCOPE) == 1
