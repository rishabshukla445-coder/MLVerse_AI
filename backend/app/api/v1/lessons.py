from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import get_request_id
from app.db.session import get_db
from app.models import Lesson, Module
from app.schemas.common import Envelope
from app.schemas.lessons import InterviewItem, LessonDetail, QuizItem
from app.services.content import load_content

router = APIRouter(tags=["learn"])


@router.get("/lessons/{slug}", response_model=Envelope[LessonDetail])
def get_lesson(slug: str, request: Request, db: Session = Depends(get_db)):
    lesson = db.scalar(
        select(Lesson)
        .where(Lesson.slug == slug)
        .options(joinedload(Lesson.module).joinedload(Module.section))
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    module = lesson.module
    return Envelope(
        data=LessonDetail(
            slug=lesson.slug,
            title=lesson.title,
            difficulty=lesson.difficulty,
            estimated_minutes=lesson.estimated_minutes,
            status=lesson.status,
            section_slug=module.section.slug,
            section_title=module.section.title,
            module_slug=module.slug,
            module_title=module.title,
            content=load_content(lesson.slug),
        ),
        request_id=get_request_id(request),
    )


@router.get("/interview", response_model=Envelope[list[InterviewItem]])
def interview_questions(request: Request, db: Session = Depends(get_db)):
    """All interview questions from published lessons."""
    lessons = db.scalars(
        select(Lesson)
        .where(Lesson.status == "published")
        .options(joinedload(Lesson.module).joinedload(Module.section))
    ).all()
    items: list[InterviewItem] = []
    for lesson in lessons:
        content = load_content(lesson.slug)
        if content is None:
            continue
        for q in content.interview:
            items.append(
                InterviewItem(
                    lesson_slug=lesson.slug,
                    lesson_title=lesson.title,
                    section_slug=lesson.module.section.slug,
                    module_title=lesson.module.title,
                    level=q.level,
                    q=q.q,
                    a=q.a,
                )
            )
    return Envelope(data=items, request_id=get_request_id(request))

@router.get("/quiz", response_model=Envelope[list[QuizItem]])
def quiz_questions(request: Request, db: Session = Depends(get_db)):
    """All multiple-choice questions from published lessons."""
    lessons = db.scalars(
        select(Lesson)
        .where(Lesson.status == "published")
        .options(joinedload(Lesson.module).joinedload(Module.section))
    ).all()
    items: list[QuizItem] = []
    for lesson in lessons:
        content = load_content(lesson.slug)
        if content is None:
            continue
        for q in content.quiz:
            items.append(
                QuizItem(
                    lesson_slug=lesson.slug,
                    lesson_title=lesson.title,
                    section_slug=lesson.module.section.slug,
                    q=q.q,
                    options=q.options,
                    answer=q.answer,
                    explanation=q.explanation,
                )
            )
    return Envelope(data=items, request_id=get_request_id(request))