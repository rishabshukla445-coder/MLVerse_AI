"""Loads structured lesson content from app/content/lessons/<slug>.json."""

import json
from functools import lru_cache
from pathlib import Path

from app.schemas.lessons import LessonContent

LESSON_DIR = Path(__file__).resolve().parent.parent / "content" / "lessons"


def has_content(slug: str) -> bool:
    return (LESSON_DIR / f"{slug}.json").is_file()


@lru_cache
def load_content(slug: str) -> LessonContent | None:
    path = LESSON_DIR / f"{slug}.json"
    if not path.is_file():
        return None
    return LessonContent.model_validate(json.loads(path.read_text(encoding="utf-8")))