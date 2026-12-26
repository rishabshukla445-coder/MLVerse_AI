"""Idempotent syllabus seeding from app/seed_data/syllabus.json."""

import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Lesson, Module, Section
from app.services.content import has_content

SYLLABUS_PATH = Path(__file__).resolve().parent.parent / "seed_data" / "syllabus.json"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "lesson"


def seed_syllabus(db: Session, path: Path = SYLLABUS_PATH) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))

    for s_pos, s in enumerate(data["sections"]):
        section = db.scalar(select(Section).where(Section.slug == s["slug"]))
        if section is None:
            section = Section(slug=s["slug"])
            db.add(section)
        section.title = s["title"]
        section.description = s.get("description", "")
        section.position = s_pos
        db.flush()

        for m_pos, m in enumerate(s["modules"]):
            module = db.scalar(
                select(Module).where(Module.section_id == section.id, Module.slug == m["slug"])
            )
            if module is None:
                module = Module(section_id=section.id, slug=m["slug"])
                db.add(module)
            module.title = m["title"]
            module.difficulty = m.get("difficulty", "beginner")
            module.position = m_pos
            db.flush()

            for l_pos, title in enumerate(m["lessons"]):
                slug = slugify(title)
                lesson = db.scalar(
                    select(Lesson).where(Lesson.module_id == module.id, Lesson.slug == slug)
                )
                if lesson is None:
                    lesson = Lesson(module_id=module.id, slug=slug)
                    db.add(lesson)
                lesson.title = title
                lesson.difficulty = module.difficulty
                lesson.position = l_pos
                lesson.status = "published" if has_content(slug) else "planned"
    db.commit()


if __name__ == "__main__":
    from app.db.session import get_session_factory

    with get_session_factory()() as session:
        seed_syllabus(session)
    print("Syllabus seeded.")
