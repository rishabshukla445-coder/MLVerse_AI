from pydantic import BaseModel


class MathBlock(BaseModel):
    title: str
    latex: str
    explanation: str


class InterviewQuestion(BaseModel):
    level: str
    q: str
    a: str


class QuizQuestion(BaseModel):
    q: str
    options: list[str]
    answer: int
    explanation: str


class LessonContent(BaseModel):
    summary: str
    why: str
    intuition: str
    math: list[MathBlock] = []
    steps: list[str] = []
    assumptions: list[str] = []
    advantages: list[str] = []
    limitations: list[str] = []
    use_cases: list[str] = []
    example: str = ""
    code: str = ""
    mistakes: list[str] = []
    visualizer: str | None = None
    explorer: str | None = None
    interview: list[InterviewQuestion] = []
    quiz: list[QuizQuestion] = []
    ai_generated: bool = False


class LessonDetail(BaseModel):
    slug: str
    title: str
    difficulty: str
    estimated_minutes: int
    status: str
    section_slug: str
    section_title: str
    module_slug: str
    module_title: str
    content: LessonContent | None


class InterviewItem(BaseModel):
    lesson_slug: str
    lesson_title: str
    section_slug: str
    module_title: str
    level: str
    q: str
    a: str

class QuizItem(BaseModel):
    lesson_slug: str
    lesson_title: str
    section_slug: str
    q: str
    options: list[str]
    answer: int
    explanation: str