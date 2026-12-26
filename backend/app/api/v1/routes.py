from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.api.v1 import captcha as captcha_api
from app.core.config import Settings, get_settings
from app.core.errors import get_request_id
from app.db.session import get_db
from app.models import Module, Section
from app.schemas.common import (
    Envelope,
    HealthStatus,
    LessonOut,
    ModuleOut,
    ReadyStatus,
    SectionOut,
    SyllabusOut,
)

router = APIRouter()
router.include_router(captcha_api.router)


@router.get("/health", response_model=Envelope[HealthStatus], tags=["system"])
def health(request: Request, settings: Settings = Depends(get_settings)):
    """Liveness check. Does not touch the database."""
    return Envelope(
        data=HealthStatus(status="ok", app=settings.app_name),
        request_id=get_request_id(request),
    )


@router.get("/ready", response_model=Envelope[ReadyStatus], tags=["system"])
def ready(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Readiness check. Verifies database connectivity."""
    request_id = get_request_id(request)
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "error": {"code": "database_unavailable", "message": "Database is not reachable."},
                "request_id": request_id,
            },
        )
    return Envelope(
        data=ReadyStatus(
            status="ready", database="ok", ai_tutor_enabled=settings.ai_tutor_enabled
        ),
        request_id=request_id,
    )


@router.get("/syllabus", response_model=Envelope[SyllabusOut], tags=["learn"])
def syllabus(request: Request, db: Session = Depends(get_db)):
    """The learning syllabus: sections, modules and lesson metadata."""
    sections = db.scalars(
        select(Section)
        .options(selectinload(Section.modules).selectinload(Module.lessons))
        .order_by(Section.position)
    ).all()

    def module_out(m: Module) -> ModuleOut:
        return ModuleOut(
            slug=m.slug,
            title=m.title,
            difficulty=m.difficulty,
            lesson_count=len(m.lessons),
            lessons=[
                LessonOut(
                    slug=lesson.slug,
                    title=lesson.title,
                    difficulty=lesson.difficulty,
                    estimated_minutes=lesson.estimated_minutes,
                    status=lesson.status,
                )
                for lesson in m.lessons
            ],
        )

    out = []
    for s in sections:
        modules = [module_out(m) for m in s.modules]
        out.append(
            SectionOut(
                slug=s.slug,
                title=s.title,
                description=s.description,
                module_count=len(modules),
                lesson_count=sum(m.lesson_count for m in modules),
                modules=modules,
            )
        )
    return Envelope(data=SyllabusOut(sections=out), request_id=get_request_id(request))

