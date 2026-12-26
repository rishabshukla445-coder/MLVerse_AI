from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

from app.core.errors import get_request_id
from app.schemas.common import Envelope
from app.schemas.practice import (
    AlgorithmInfo,
    CompareOut,
    CompareRequest,
    CompareRow,
    DatasetSummary,
    DeleteOut,
    DeleteRequest,
    ExperimentOut,
    ExperimentRequest,
    PredictOut,
    PredictRequest,
    SampleInfo,
    SearchOut,
    SearchRequest,
)
from app.services import datasets, training
from app.services.algorithms import list_algorithms
from app.services.ownership import get_owner
from app.services.ratelimit import rate_limit

router = APIRouter(tags=["practice-lab"])


def _wrap(data, request: Request):
    return Envelope(data=data, request_id=get_request_id(request))


@router.get("/datasets/samples", response_model=Envelope[list[SampleInfo]])
def sample_datasets(request: Request):
    return _wrap(datasets.list_samples(), request)


@router.post("/datasets/samples/{key}", response_model=Envelope[DatasetSummary], dependencies=[Depends(rate_limit("upload"))])
def load_sample(key: str, request: Request, owner: str = Depends(get_owner)):
    return _wrap(datasets.summarize(datasets.load_sample(key, owner)), request)


@router.post("/datasets", response_model=Envelope[DatasetSummary], dependencies=[Depends(rate_limit("upload"))])
async def upload_dataset(request: Request, file: UploadFile = File(...), owner: str = Depends(get_owner)):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="Only .csv files are supported.")
    limit = datasets.get_settings().max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    ds = datasets.parse_csv(raw, file.filename or "uploaded.csv", owner)
    return _wrap(datasets.summarize(ds), request)


@router.get("/datasets/{dataset_id}", response_model=Envelope[DatasetSummary])
def get_dataset(dataset_id: str, request: Request, owner: str = Depends(get_owner)):
    return _wrap(datasets.summarize(datasets.get_dataset(dataset_id, owner)), request)


@router.get("/algorithms", response_model=Envelope[list[AlgorithmInfo]])
def algorithms(request: Request):
    return _wrap(list_algorithms(), request)


@router.post("/experiments", response_model=Envelope[ExperimentOut], dependencies=[Depends(rate_limit("train"))])
def create_experiment(body: ExperimentRequest, request: Request, owner: str = Depends(get_owner)):
    ds = datasets.get_dataset(body.dataset_id, owner)
    return _wrap(training.run_experiment(ds, body, owner), request)


@router.post("/experiments/search", response_model=Envelope[SearchOut], dependencies=[Depends(rate_limit("train"))])
def search_experiment(body: SearchRequest, request: Request, owner: str = Depends(get_owner)):
    ds = datasets.get_dataset(body.dataset_id, owner)
    return _wrap(training.run_search(ds, body, owner), request)


@router.post("/experiments/delete", response_model=Envelope[DeleteOut], dependencies=[Depends(rate_limit("default"))])
def delete_experiments(body: DeleteRequest, request: Request, owner: str = Depends(get_owner)):
    """Delete your own experiments. IDs that are not yours are ignored."""
    return _wrap(DeleteOut(deleted=training.delete_experiments(body.experiment_ids, owner)), request)


@router.get("/experiments/{experiment_id}/model")
def download_model(experiment_id: str, owner: str = Depends(get_owner)):
    """Download the fitted scikit-learn pipeline (preprocessing and model) as a joblib file."""
    data = training.export_model(experiment_id, owner)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="mlverse-model-{experiment_id}.joblib"'},
    )


@router.get("/experiments", response_model=Envelope[list[ExperimentOut]])
def experiments(request: Request, owner: str = Depends(get_owner)):
    return _wrap(training.list_experiments(owner), request)


@router.get("/experiments/{experiment_id}", response_model=Envelope[ExperimentOut])
def experiment(experiment_id: str, request: Request, owner: str = Depends(get_owner)):
    return _wrap(training.get_record(experiment_id, owner).out, request)


@router.delete("/experiments/{experiment_id}", response_model=Envelope[DeleteOut])
def delete_experiment(experiment_id: str, request: Request, owner: str = Depends(get_owner)):
    deleted = training.delete_experiments([experiment_id], owner)
    if not deleted:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    return _wrap(DeleteOut(deleted=deleted), request)


@router.post("/experiments/{experiment_id}/predict", response_model=Envelope[PredictOut], dependencies=[Depends(rate_limit("train"))])
def predict(experiment_id: str, body: PredictRequest, request: Request, owner: str = Depends(get_owner)):
    pred, probs = training.predict(experiment_id, body.values, owner)
    return _wrap(PredictOut(prediction=pred, probabilities=probs), request)


@router.post("/compare", response_model=Envelope[CompareOut], dependencies=[Depends(rate_limit("train"))])
def compare(body: CompareRequest, request: Request, owner: str = Depends(get_owner)):
    recs, problems, directions, best = training.compare(body.experiment_ids, owner)
    rows = [
        CompareRow(
            id=r.id,
            algorithm_label=r.algorithm_label,
            params=r.params,
            metrics={m: r.metrics.get(m) for m in directions},
            duration_seconds=r.duration_seconds,
        )
        for r in recs
    ]
    return _wrap(
        CompareOut(
            compatible=not problems,
            problems=problems,
            task=recs[0].task,
            metric_directions=directions,
            best=best,
            rows=rows,
        ),
        request,
    )