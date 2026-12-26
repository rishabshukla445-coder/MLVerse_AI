from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.core.errors import get_request_id
from app.schemas.common import Envelope
from app.schemas.practice import ParamSpec
from app.services import explorer
from app.services.ratelimit import rate_limit

router = APIRouter(tags=["explorer"])


class ExplorerInfo(BaseModel):
    id: str
    label: str
    kind: str
    description: str
    params: list[ParamSpec]
    datasets: list[str]


class ExplorerRequest(BaseModel):
    algorithm: str
    dataset: str
    params: dict[str, float | int | str] = {}
    seed: int = Field(default=7, ge=0, le=10_000)
    noise: float = Field(default=0.3, ge=0, le=1)
    n_samples: int = Field(default=200, ge=40, le=600)


@router.get("/explorer/algorithms", response_model=Envelope[list[ExplorerInfo]])
def algorithms(request: Request):
    data = [ExplorerInfo(id=s.id, label=s.label, kind=s.kind, description=s.description,
                         params=s.params, datasets=s.datasets) for s in explorer.SPECS]
    return Envelope(data=data, request_id=get_request_id(request))


@router.post("/explorer/run", response_model=Envelope[dict[str, Any]], dependencies=[Depends(rate_limit("explorer"))])
def run(body: ExplorerRequest, request: Request):
    result = explorer.run(body.algorithm, body.dataset, body.params, body.seed, body.noise, body.n_samples)
    return Envelope(data=result, request_id=get_request_id(request))