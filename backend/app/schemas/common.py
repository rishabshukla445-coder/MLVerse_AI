from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    """Standard success response."""

    data: T
    request_id: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None


class ErrorEnvelope(BaseModel):
    """Standard error response."""

    error: ErrorBody
    request_id: str


class HealthStatus(BaseModel):
    status: str
    app: str


class ReadyStatus(BaseModel):
    status: str
    database: str
    ai_tutor_enabled: bool


class LessonOut(BaseModel):
    slug: str
    title: str
    difficulty: str
    estimated_minutes: int
    status: str


class ModuleOut(BaseModel):
    slug: str
    title: str
    difficulty: str
    lesson_count: int
    lessons: list[LessonOut]


class SectionOut(BaseModel):
    slug: str
    title: str
    description: str
    module_count: int
    lesson_count: int
    modules: list[ModuleOut]


class SyllabusOut(BaseModel):
    sections: list[SectionOut]
