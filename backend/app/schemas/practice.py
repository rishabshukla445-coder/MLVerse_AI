from typing import Any, Literal

from pydantic import BaseModel, Field

Task = Literal["regression", "classification", "clustering"]


class ColumnInfo(BaseModel):
    name: str
    kind: Literal["numeric", "categorical"]
    missing: int
    unique: int


class DatasetSummary(BaseModel):
    id: str
    name: str
    rows: int
    columns: list[ColumnInfo]
    preview: list[dict[str, Any]]
    suggested_task: Task | None = None
    suggested_target: str | None = None


class SampleInfo(BaseModel):
    key: str
    title: str
    task: Task
    description: str


class ParamSpec(BaseModel):
    name: str
    label: str
    type: Literal["int", "float", "choice"]
    default: float | int | str
    min: float | None = None
    max: float | None = None
    options: list[str] | None = None
    help: str = ""


class AlgorithmInfo(BaseModel):
    id: str
    label: str
    task: Task
    description: str
    params: list[ParamSpec]


class ExperimentRequest(BaseModel):
    dataset_id: str
    task: Task
    algorithm: str
    features: list[str] = Field(min_length=1)
    target: str | None = None
    params: dict[str, float | int | str] = {}
    test_size: float = Field(default=0.2, ge=0.1, le=0.5)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    missing_numeric: Literal["mean", "median", "drop"] = "mean"
    scale: bool = True


class InputField(BaseModel):
    name: str
    kind: Literal["numeric", "categorical"]
    default: float | str | None = None
    min: float | None = None
    max: float | None = None
    options: list[str] | None = None


class ExperimentOut(BaseModel):
    id: str
    created_at: str
    dataset_id: str
    dataset_key: str
    dataset_name: str
    task: Task
    algorithm: str
    algorithm_label: str
    target: str | None
    features: list[str]
    params: dict[str, Any]
    test_size: float | None
    seed: int
    missing_numeric: str
    scale: bool
    n_train: int
    n_test: int
    duration_seconds: float
    metrics: dict[str, Any]
    details: dict[str, Any]
    input_schema: list[InputField]
    warnings: list[str] = []


class PredictRequest(BaseModel):
    values: dict[str, Any]


class PredictOut(BaseModel):
    prediction: Any
    probabilities: dict[str, float] | None = None


class DeleteRequest(BaseModel):
    experiment_ids: list[str] = Field(min_length=1, max_length=100)


class DeleteOut(BaseModel):
    deleted: int


class CompareRequest(BaseModel):
    experiment_ids: list[str] = Field(min_length=2, max_length=10)


class CompareRow(BaseModel):
    id: str
    algorithm_label: str
    params: dict[str, Any]
    metrics: dict[str, float | None]
    duration_seconds: float


class CompareOut(BaseModel):
    compatible: bool
    problems: list[str]
    task: Task | None
    metric_directions: dict[str, Literal["higher", "lower"]]
    best: dict[str, str]
    rows: list[CompareRow]

class SearchRequest(ExperimentRequest):
    method: Literal["grid", "random"] = "random"
    n_iter: int = Field(default=12, ge=2, le=30)
    cv: int = Field(default=3, ge=2, le=5)


class Candidate(BaseModel):
    rank: int
    params: dict[str, Any]
    mean_score: float | None
    std_score: float | None


class SearchOut(BaseModel):
    method: str
    cv: int
    metric: str
    direction: Literal["higher", "lower"]
    n_candidates: int
    candidates: list[Candidate]
    best_params: dict[str, Any]
    default_score: float | None
    experiment: ExperimentOut
    notes: list[str]