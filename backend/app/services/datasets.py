"""In-memory dataset store with TTL. Uploaded data is not persisted to disk."""

import hashlib
import io
import threading
import time
import uuid
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sklearn import datasets as skd

from app.core.config import get_settings
from app.schemas.practice import ColumnInfo, DatasetSummary, SampleInfo

MAX_STORED = 300  # across all users
MAX_PER_OWNER = 20

SAMPLES: dict[str, dict] = {
    "iris": {
        "title": "Iris flowers",
        "task": "classification",
        "target": "species",
        "loader": skd.load_iris,
        "description": "150 flowers, 4 measurements, 3 species.",
    },
    "wine": {
        "title": "Wine recognition",
        "task": "classification",
        "target": "cultivar",
        "loader": skd.load_wine,
        "description": "178 wines, 13 chemical measurements, 3 cultivars.",
    },
    "breast_cancer": {
        "title": "Breast cancer diagnosis",
        "task": "classification",
        "target": "diagnosis",
        "loader": skd.load_breast_cancer,
        "description": "569 tumours, 30 measurements, malignant or benign.",
    },
    "diabetes": {
        "title": "Diabetes progression",
        "task": "regression",
        "target": "progression",
        "loader": skd.load_diabetes,
        "description": "442 patients, 10 baseline variables, disease progression after a year.",
    },
}


@dataclass
class StoredDataset:
    id: str
    name: str
    df: pd.DataFrame
    owner: str = ""
    key: str = ""  # identifies the data itself: "sample:<name>" or "csv:<sha256>"
    created: float = field(default_factory=time.time)
    suggested_task: str | None = None
    suggested_target: str | None = None


_lock = threading.Lock()
_store: dict[str, StoredDataset] = {}


def list_samples() -> list[SampleInfo]:
    return [
        SampleInfo(key=k, title=v["title"], task=v["task"], description=v["description"])
        for k, v in SAMPLES.items()
    ]


def _purge() -> None:
    ttl = get_settings().dataset_ttl_hours * 3600
    now = time.time()
    for key in [k for k, v in _store.items() if now - v.created > ttl]:
        del _store[key]
    while len(_store) > MAX_STORED:
        del _store[min(_store, key=lambda k: _store[k].created)]


def _kind(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    return "numeric" if pd.api.types.is_numeric_dtype(series) else "categorical"


def _clean(value):
    if value is None:
        return None
    if isinstance(value, float | np.floating):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if pd.isna(value):
        return None
    return value if isinstance(value, int | str | bool) else str(value)


def summarize(ds: StoredDataset) -> DatasetSummary:
    df = ds.df
    columns = [
        ColumnInfo(
            name=str(c),
            kind=_kind(df[c]),
            missing=int(df[c].isna().sum()),
            unique=int(df[c].nunique(dropna=True)),
        )
        for c in df.columns
    ]
    preview = [{str(k): _clean(v) for k, v in row.items()} for row in df.head(10).to_dict("records")]
    return DatasetSummary(
        id=ds.id,
        name=ds.name,
        rows=len(df),
        columns=columns,
        preview=preview,
        suggested_task=ds.suggested_task,
        suggested_target=ds.suggested_target,
    )


def _register(ds: StoredDataset) -> StoredDataset:
    with _lock:
        _purge()
        _store[ds.id] = ds
        mine = sorted((d for d in _store.values() if d.owner == ds.owner), key=lambda d: d.created)
        for old in mine[:-MAX_PER_OWNER]:
            del _store[old.id]
    return ds


def transfer(from_owner: str, to_owner: str) -> None:
    with _lock:
        for d in _store.values():
            if d.owner == from_owner:
                d.owner = to_owner


def get_dataset(dataset_id: str, owner: str) -> StoredDataset:
    with _lock:
        _purge()
        ds = _store.get(dataset_id)
    if ds is None or ds.owner != owner:
        raise HTTPException(
            status_code=404,
            detail="Dataset not found. It may have expired. Load or upload it again.",
        )
    return ds


def load_sample(key: str, owner: str) -> StoredDataset:
    spec = SAMPLES.get(key)
    if spec is None:
        raise HTTPException(status_code=404, detail="Unknown sample dataset.")
    bunch = spec["loader"](as_frame=True)
    df = bunch.frame.copy()
    target_col = bunch.target.name if hasattr(bunch.target, "name") else "target"
    if hasattr(bunch, "target_names") and spec["task"] == "classification":
        names = list(bunch.target_names)
        df[target_col] = df[target_col].map(lambda i: str(names[int(i)]))
    df = df.rename(columns={target_col: spec["target"]})
    df.columns = [str(c).replace(" (cm)", "").strip() for c in df.columns]
    return _register(
        StoredDataset(
            id=uuid.uuid4().hex[:12],
            name=spec["title"],
            df=df,
            owner=owner,
            key=f"sample:{key}",
            suggested_task=spec["task"],
            suggested_target=spec["target"],
        )
    )


def parse_csv(raw: bytes, filename: str, owner: str) -> StoredDataset:
    settings = get_settings()
    if len(raw) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413, detail=f"File is larger than {settings.max_upload_mb} MB."
        )
    if not raw.strip():
        raise HTTPException(status_code=422, detail="The file is empty.")
    df = None
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=encoding, sep=None, engine="python")
            break
        except UnicodeDecodeError:
            continue
        except Exception as exc:
            raise HTTPException(
                status_code=422, detail="Could not read the file as CSV."
            ) from exc
    if df is None:
        raise HTTPException(status_code=422, detail="Could not decode the file.")

    df.columns = [str(c).strip() for c in df.columns]
    if df.columns.duplicated().any():
        raise HTTPException(status_code=422, detail="Column names must be unique.")
    if df.shape[1] < 2:
        raise HTTPException(status_code=422, detail="The dataset needs at least 2 columns.")
    if len(df) < 10:
        raise HTTPException(status_code=422, detail="The dataset needs at least 10 rows.")
    if len(df) > settings.max_dataset_rows or df.shape[1] > settings.max_dataset_columns:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Dataset exceeds the limit of {settings.max_dataset_rows} rows "
                f"and {settings.max_dataset_columns} columns."
            ),
        )
    name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] or "uploaded.csv"
    key = "csv:" + hashlib.sha256(raw).hexdigest()[:24]
    return _register(StoredDataset(id=uuid.uuid4().hex[:12], name=name, df=df, owner=owner, key=key))