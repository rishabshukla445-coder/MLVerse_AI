"""Real model training, evaluation and prediction. Nothing here is simulated."""

import itertools
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    davies_bouldin_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.core.config import get_settings
from app.schemas.practice import (
    Candidate,
    ExperimentOut,
    ExperimentRequest,
    InputField,
    SearchOut,
    SearchRequest,
)
from app.services.algorithms import SEARCH_SPACES, resolve
from app.services.datasets import StoredDataset

MAX_EXPERIMENTS = 500  # across all users
MAX_PER_OWNER = 50
_executor = ThreadPoolExecutor(max_workers=2)
_lock = threading.Lock()


@dataclass
class Record:
    out: ExperimentOut
    model: Pipeline
    owner: str
    features: list[str]
    numeric: list[str]


_experiments: dict[str, Record] = {}


def _f(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def _clean_name(n: str) -> str:
    for prefix in ("num__", "cat__"):
        if n.startswith(prefix):
            return n[len(prefix):]
    return n


def _kind_numeric(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def _build_preprocessor(X: pd.DataFrame, req: ExperimentRequest):
    numeric = [c for c in X.columns if _kind_numeric(X[c])]
    categorical = [c for c in X.columns if c not in numeric]
    parts = []
    if numeric:
        strategy = "median" if req.missing_numeric == "median" else "mean"
        steps = [("impute", SimpleImputer(strategy=strategy))]
        if req.scale:
            steps.append(("scale", StandardScaler()))
        parts.append(("num", Pipeline(steps), numeric))
    if categorical:
        parts.append((
            "cat",
            Pipeline([
                ("impute", SimpleImputer(strategy="most_frequent")),
                ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]),
            categorical,
        ))
    return ColumnTransformer(parts), numeric, categorical


def _input_schema(X: pd.DataFrame, numeric: list[str], categorical: list[str]) -> list[InputField]:
    fields = []
    for c in X.columns:
        if c in numeric:
            col = X[c].dropna()
            fields.append(InputField(
                name=c, kind="numeric",
                default=_f(col.median()) if len(col) else 0.0,
                min=_f(col.min()) if len(col) else None,
                max=_f(col.max()) if len(col) else None,
            ))
        else:
            col = X[c].dropna().astype(str)
            options = col.value_counts().index.tolist()[:50]
            fields.append(InputField(
                name=c, kind="categorical", default=options[0] if options else "", options=options
            ))
    return fields


def _importances(model: Pipeline) -> dict[str, Any] | None:
    est = model.named_steps["model"]
    try:
        names = [_clean_name(n) for n in model.named_steps["pre"].get_feature_names_out()]
    except Exception:
        return None
    if hasattr(est, "feature_importances_"):
        vals, kind = np.asarray(est.feature_importances_), "importance"
    elif hasattr(est, "coef_"):
        coef = np.asarray(est.coef_)
        vals = coef.ravel() if coef.ndim == 1 or coef.shape[0] == 1 else np.abs(coef).mean(axis=0)
        kind = "coefficient" if coef.ndim == 1 or coef.shape[0] == 1 else "mean |coefficient|"
    else:
        return None
    if len(vals) != len(names):
        return None
    order = np.argsort(-np.abs(vals))[:15]
    return {"kind": kind, "items": [{"name": names[i], "value": _f(vals[i])} for i in order]}


def _validate(df: pd.DataFrame, req: ExperimentRequest):
    missing = [c for c in req.features if c not in df.columns]
    if missing:
        raise HTTPException(status_code=422, detail=f"Unknown feature column(s): {missing}.")
    if len(set(req.features)) != len(req.features):
        raise HTTPException(status_code=422, detail="Feature columns must be unique.")
    if req.task != "clustering":
        if not req.target or req.target not in df.columns:
            raise HTTPException(status_code=422, detail="Choose a valid target column.")
        if req.target in req.features:
            raise HTTPException(
                status_code=422, detail="The target column cannot also be a feature."
            )
    elif req.target:
        raise HTTPException(status_code=422, detail="Clustering does not use a target column.")


def _fit_and_evaluate(ds: StoredDataset, req: ExperimentRequest, owner: str) -> Record:
    df = ds.df
    _validate(df, req)
    algo, params = resolve(req.algorithm, req.task, req.params)
    warnings: list[str] = []

    cols = req.features + ([req.target] if req.target else [])
    data = df[cols].copy()
    if req.task != "clustering":
        before = len(data)
        data = data[data[req.target].notna()]
        if len(data) < before:
            warnings.append(f"Dropped {before - len(data)} rows with a missing target.")
    if req.missing_numeric == "drop":
        num_cols = [c for c in req.features if _kind_numeric(data[c])]
        before = len(data)
        data = data.dropna(subset=num_cols)
        if len(data) < before:
            warnings.append(f"Dropped {before - len(data)} rows with missing numeric values.")
    if len(data) < 10:
        raise HTTPException(status_code=422, detail="Fewer than 10 usable rows remain.")

    X = data[req.features]
    pre, numeric, categorical = _build_preprocessor(X, req)
    schema = _input_schema(X, numeric, categorical)
    estimator = algo.build(params, req.seed)
    model = Pipeline([("pre", pre), ("model", estimator)])
    started = time.perf_counter()
    metrics: dict[str, Any] = {}
    details: dict[str, Any] = {}

    if req.task == "clustering":
        if params["n_clusters"] >= len(X):
            raise HTTPException(status_code=422, detail="k must be smaller than the number of rows.")
        model.fit(X)
        Z = model.named_steps["pre"].transform(X)
        labels = model.named_steps["model"].labels_
        metrics = {
            "inertia": _f(model.named_steps["model"].inertia_),
            "silhouette": _f(silhouette_score(Z, labels)) if len(set(labels)) > 1 else None,
            "davies_bouldin": _f(davies_bouldin_score(Z, labels)) if len(set(labels)) > 1 else None,
        }
        n_comp = min(2, Z.shape[1])
        pca = PCA(n_components=n_comp, random_state=req.seed).fit(Z)
        proj = pca.transform(Z)
        if n_comp == 1:
            proj = np.c_[proj, np.zeros(len(proj))]
        idx = np.random.default_rng(req.seed).permutation(len(proj))[:500]
        cent = pca.transform(model.named_steps["model"].cluster_centers_)
        if n_comp == 1:
            cent = np.c_[cent, np.zeros(len(cent))]
        details = {
            "cluster_sizes": {str(k): int(v) for k, v in zip(*np.unique(labels, return_counts=True))},
            "points": [{"x": _f(proj[i, 0]), "y": _f(proj[i, 1]), "cluster": int(labels[i])} for i in idx],
            "centroids": [{"x": _f(c[0]), "y": _f(c[1]), "cluster": i} for i, c in enumerate(cent)],
            "explained_variance": [_f(v) for v in pca.explained_variance_ratio_],
        }
        n_train, n_test = len(X), 0
    else:
        y = data[req.target]
        stratify = None
        if req.task == "regression":
            if not _kind_numeric(y):
                raise HTTPException(
                    status_code=422,
                    detail="Regression needs a numeric target. Choose another target or a classification algorithm.",
                )
        else:
            counts = y.astype(str).value_counts()
            if len(counts) < 2:
                raise HTTPException(status_code=422, detail="The target has only one class.")
            if len(counts) > 50:
                raise HTTPException(
                    status_code=422,
                    detail=f"The target has {len(counts)} distinct values, which is too many for classification.",
                )
            y = y.astype(str)
            if counts.min() >= 2:
                stratify = y
            else:
                warnings.append("Some classes have a single row, so the split is not stratified.")
        try:
            X_tr, X_te, y_tr, y_te = train_test_split(
                X, y, test_size=req.test_size, random_state=req.seed, stratify=stratify
            )
        except ValueError:
            X_tr, X_te, y_tr, y_te = train_test_split(
                X, y, test_size=req.test_size, random_state=req.seed
            )
            warnings.append("Could not stratify the split; used a random split.")
        model.fit(X_tr, y_tr)
        pred = model.predict(X_te)
        n_train, n_test = len(X_tr), len(X_te)
        if req.task == "regression":
            mse = mean_squared_error(y_te, pred)
            metrics = {
                "mae": _f(mean_absolute_error(y_te, pred)),
                "mse": _f(mse),
                "rmse": _f(np.sqrt(mse)),
                "r2": _f(r2_score(y_te, pred)),
                "train_r2": _f(r2_score(y_tr, model.predict(X_tr))),
            }
            sample = list(zip(y_te.tolist(), pred.tolist()))[:30]
            details = {"predictions": [{"actual": _f(a), "predicted": _f(p)} for a, p in sample]}
        else:
            classes = [str(c) for c in model.named_steps["model"].classes_]
            binary = len(classes) == 2
            avg = "binary" if binary else "weighted"
            kw = {"pos_label": classes[1]} if binary else {}
            metrics = {
                "accuracy": _f(accuracy_score(y_te, pred)),
                "precision": _f(precision_score(y_te, pred, average=avg, zero_division=0, **kw)),
                "recall": _f(recall_score(y_te, pred, average=avg, zero_division=0, **kw)),
                "f1": _f(f1_score(y_te, pred, average=avg, zero_division=0, **kw)),
                "train_accuracy": _f(accuracy_score(y_tr, model.predict(X_tr))),
                "roc_auc": None,
            }
            try:
                proba = model.predict_proba(X_te)
                if binary:
                    metrics["roc_auc"] = _f(roc_auc_score(y_te == classes[1], proba[:, 1]))
                else:
                    metrics["roc_auc"] = _f(roc_auc_score(y_te, proba, multi_class="ovr", average="weighted", labels=classes))
            except Exception:
                warnings.append("ROC-AUC could not be computed for this split.")
            cm = confusion_matrix(y_te, pred, labels=classes)
            details = {
                "classes": classes,
                "confusion_matrix": cm.tolist(),
                "average": avg + (f" (positive class: {classes[1]})" if binary else ""),
                "class_counts": {k: int(v) for k, v in y.value_counts().items()},
            }
            if len(set(y_te)) < 2:
                warnings.append("The test set contains one class only; some metrics are unreliable.")

    if req.task == "classification":
        counts = details.get("class_counts", {})
        if counts and max(counts.values()) / sum(counts.values()) > 0.8:
            warnings.append(
                "The classes are imbalanced. Accuracy can be misleading; check precision, recall and F1."
            )
    imp = _importances(model)
    if imp:
        details["importances"] = imp

    out = ExperimentOut(
        id=uuid.uuid4().hex[:10],
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        dataset_id=ds.id,
        dataset_key=ds.key or ds.id,
        dataset_name=ds.name,
        task=req.task,
        algorithm=algo.id,
        algorithm_label=algo.label,
        target=req.target,
        features=req.features,
        params=params,
        test_size=None if req.task == "clustering" else req.test_size,
        seed=req.seed,
        missing_numeric=req.missing_numeric,
        scale=req.scale,
        n_train=n_train,
        n_test=n_test,
        duration_seconds=round(time.perf_counter() - started, 3),
        metrics=metrics,
        details=details,
        input_schema=schema,
        warnings=warnings,
    )
    return Record(out=out, model=model, owner=owner, features=req.features, numeric=numeric)


def run_experiment(ds: StoredDataset, req: ExperimentRequest, owner: str) -> ExperimentOut:
    timeout = get_settings().max_training_seconds
    future = _executor.submit(_fit_and_evaluate, ds, req, owner)
    try:
        record = future.result(timeout=timeout)
    except FutureTimeout:
        future.cancel()
        raise HTTPException(
            status_code=408,
            detail=f"Training took longer than {timeout} seconds. Try fewer rows, fewer features or a simpler model.",
        ) from None
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Training failed: {exc}") from exc
    with _lock:
        _experiments[record.out.id] = record
        mine = [k for k, r in _experiments.items() if r.owner == owner]
        for k in mine[:-MAX_PER_OWNER]:
            del _experiments[k]
        while len(_experiments) > MAX_EXPERIMENTS:
            del _experiments[next(iter(_experiments))]
    return record.out


def list_experiments(owner: str) -> list[ExperimentOut]:
    with _lock:
        return [r.out for r in reversed(list(_experiments.values())) if r.owner == owner]


def transfer(from_owner: str, to_owner: str) -> None:
    with _lock:
        for r in _experiments.values():
            if r.owner == from_owner:
                r.owner = to_owner


def delete_experiments(ids: list[str], owner: str) -> int:
    with _lock:
        gone = [i for i in ids if i in _experiments and _experiments[i].owner == owner]
        for i in gone:
            del _experiments[i]
    return len(gone)


def get_record(experiment_id: str, owner: str) -> Record:
    with _lock:
        rec = _experiments.get(experiment_id)
    if rec is None or rec.owner != owner:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    return rec


def predict(experiment_id: str, values: dict[str, Any], owner: str):
    rec = get_record(experiment_id, owner)
    row: dict[str, Any] = {}
    for f in rec.out.input_schema:
        v = values.get(f.name)
        if v is None or v == "":
            row[f.name] = np.nan if f.kind == "numeric" else None
        elif f.kind == "numeric":
            try:
                row[f.name] = float(v)
            except (TypeError, ValueError):
                raise HTTPException(status_code=422, detail=f"'{f.name}' must be a number.") from None
        else:
            row[f.name] = str(v)
    frame = pd.DataFrame([row], columns=rec.features)
    for c in rec.numeric:
        frame[c] = frame[c].astype(float)
    pipe = rec.model
    pred = pipe.predict(frame)[0]
    probs = None
    if rec.out.task == "classification" and hasattr(pipe, "predict_proba"):
        classes = [str(c) for c in pipe.named_steps["model"].classes_]
        probs = {c: float(p) for c, p in zip(classes, pipe.predict_proba(frame)[0])}
    if rec.out.task == "regression":
        pred = float(pred)
    elif rec.out.task == "clustering":
        pred = int(pred)
    else:
        pred = str(pred)
    return pred, probs


HIGHER = {
    "regression": {"r2": "higher", "rmse": "lower", "mae": "lower"},
    "classification": {
        "accuracy": "higher", "precision": "higher", "recall": "higher", "f1": "higher", "roc_auc": "higher",
    },
    "clustering": {"silhouette": "higher", "davies_bouldin": "lower", "inertia": "lower"},
}


def compare(ids: list[str], owner: str):
    recs = [get_record(i, owner).out for i in ids]
    problems: list[str] = []
    if len({r.task for r in recs}) > 1:
        problems.append("The experiments use different task types.")
    first = recs[0]
    if len({r.dataset_key for r in recs}) > 1:
        problems.append("The experiments use different datasets.")
    if len({r.target for r in recs}) > 1:
        problems.append("The experiments use different target columns.")
    if first.task != "clustering" and (
        len({r.test_size for r in recs}) > 1 or len({r.seed for r in recs}) > 1
    ):
        problems.append("The experiments use different split ratios or random seeds.")
    if len({tuple(sorted(r.features)) for r in recs}) > 1:
        problems.append("The experiments use different feature sets, so results are not like-for-like.")
    directions = HIGHER.get(first.task, {})
    best: dict[str, str] = {}
    if not problems:
        for metric, d in directions.items():
            vals = [(r.metrics.get(metric), r.id) for r in recs if r.metrics.get(metric) is not None]
            if vals:
                best[metric] = (max if d == "higher" else min)(vals)[1]
    return recs, problems, directions, best

def _search_work(ds: StoredDataset, req: SearchRequest):
    df = ds.df
    _validate(df, req)
    algo, defaults = resolve(req.algorithm, req.task, req.params)
    space = SEARCH_SPACES.get(algo.id)
    if not space:
        raise HTTPException(
            status_code=422, detail=f"{algo.label} has no tunable parameters in the search presets."
        )
    combos = [dict(zip(space, vals)) for vals in itertools.product(*space.values())]
    notes: list[str] = []
    if req.method == "grid":
        if len(combos) > 60:
            raise HTTPException(status_code=422, detail=f"Grid search would try {len(combos)} combinations. Use random search.")
    elif len(combos) > req.n_iter:
        combos = random.Random(req.seed).sample(combos, req.n_iter)
    else:
        notes.append("The preset space is small, so every combination was tried.")

    cols = req.features + ([req.target] if req.target else [])
    data = df[cols].copy()
    if req.task != "clustering":
        data = data[data[req.target].notna()]
    if req.missing_numeric == "drop":
        data = data.dropna(subset=[c for c in req.features if _kind_numeric(data[c])])
    if len(data) < 20:
        raise HTTPException(status_code=422, detail="At least 20 usable rows are needed for a search.")
    X = data[req.features]
    pre, _, _ = _build_preprocessor(X, req)

    if req.task == "clustering":
        metric, direction = "silhouette", "higher"
        Z = pre.fit_transform(X)
        rows = []
        for c in combos:
            k = c["n_clusters"]
            if k >= len(X):
                continue
            labels = algo.build({**defaults, **c}, req.seed).fit(Z).labels_
            score = _f(silhouette_score(Z, labels)) if len(set(labels)) > 1 else None
            rows.append((c, score, 0.0))
        notes.append("Clustering is scored with the silhouette score on all rows (no labels to hold out).")
        default_score = next((s for c, s, _ in rows if c["n_clusters"] == defaults["n_clusters"]), None)
    else:
        y = data[req.target]
        stratify = None
        if req.task == "classification":
            y = y.astype(str)
            if y.value_counts().min() >= 2:
                stratify = y
        elif not _kind_numeric(y):
            raise HTTPException(status_code=422, detail="Regression needs a numeric target.")
        try:
            X_tr, _, y_tr, _ = train_test_split(X, y, test_size=req.test_size, random_state=req.seed, stratify=stratify)
        except ValueError:
            X_tr, _, y_tr, _ = train_test_split(X, y, test_size=req.test_size, random_state=req.seed)
        if req.task == "regression":
            scoring, metric, direction, sign = "neg_root_mean_squared_error", "rmse", "lower", -1
            cv = KFold(req.cv, shuffle=True, random_state=req.seed)
        else:
            scoring, metric, direction, sign = "f1_weighted", "f1 (weighted)", "higher", 1
            cv = StratifiedKFold(req.cv, shuffle=True, random_state=req.seed) if y_tr.value_counts().min() >= req.cv else KFold(req.cv, shuffle=True, random_state=req.seed)
            if not isinstance(cv, StratifiedKFold):
                notes.append("Some classes are too small for stratified folds; used plain folds.")
        rows = []

        def evaluate(params: dict):
            pipe = Pipeline([("pre", _build_preprocessor(X_tr, req)[0]), ("model", algo.build({**defaults, **params}, req.seed))])
            scores = cross_val_score(pipe, X_tr, y_tr, cv=cv, scoring=scoring, error_score="raise")
            return float(sign * scores.mean()), float(scores.std())

        for c in combos:
            m, sd = evaluate(c)
            rows.append((c, m, sd))
        default_score = evaluate({k: defaults[k] for k in space if k in defaults})[0]
        notes.append(f"Scores are {req.cv}-fold cross-validation on the training split only. The test split stays untouched.")

    valid = [r for r in rows if r[1] is not None]
    if not valid:
        raise HTTPException(status_code=422, detail="No candidate could be scored.")
    valid.sort(key=lambda r: r[1], reverse=(direction == "higher"))
    best = valid[0][0]
    cands = [Candidate(rank=i + 1, params=c, mean_score=_f(m), std_score=_f(sd)) for i, (c, m, sd) in enumerate(valid)]
    final_req = req.model_copy(update={"params": {**req.params, **best}})
    return cands, best, metric, direction, default_score, final_req, notes, len(rows)


def run_search(ds: StoredDataset, req: SearchRequest, owner: str) -> SearchOut:
    timeout = get_settings().max_training_seconds
    future = _executor.submit(_search_work, ds, req)
    try:
        cands, best, metric, direction, default_score, final_req, notes, n = future.result(timeout=timeout)
    except FutureTimeout:
        raise HTTPException(status_code=408, detail=f"The search took longer than {timeout} seconds. Reduce iterations or folds.") from None
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Search failed: {exc}") from exc
    exp = run_experiment(ds, ExperimentRequest.model_validate(final_req.model_dump(exclude={"method", "n_iter", "cv"})), owner)
    return SearchOut(method=req.method, cv=req.cv, metric=metric, direction=direction, n_candidates=n,
                     candidates=cands[:15], best_params=best, default_score=_f(default_score) if default_score is not None else None,
                     experiment=exp, notes=notes)


def export_model(experiment_id: str, owner: str) -> bytes:
    import io

    import joblib

    rec = get_record(experiment_id, owner)
    buf = io.BytesIO()
    joblib.dump(rec.model, buf, compress=3)
    return buf.getvalue()