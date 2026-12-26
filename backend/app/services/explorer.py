"""Algorithm Explorer: real scikit-learn models fitted on small toy datasets so every
algorithm can be seen working. Results are computed, not animated."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from fastapi import HTTPException
from sklearn import datasets as skd
from sklearn.cluster import DBSCAN, AgglomerativeClustering, KMeans, MeanShift, estimate_bandwidth
from sklearn.decomposition import PCA
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.ensemble import (
    AdaBoostClassifier,
    GradientBoostingClassifier,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import ElasticNet, Lasso, LinearRegression, LogisticRegression, Ridge
from sklearn.manifold import TSNE
from sklearn.metrics import accuracy_score, mean_squared_error, r2_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from app.schemas.practice import ParamSpec


def P(name, label, type_, default, lo=None, hi=None, options=None, help_=""):
    return ParamSpec(name=name, label=label, type=type_, default=default, min=lo, max=hi,
                     options=options, help=help_)


DEPTH = P("max_depth", "Max depth", "int", 3, 1, 15, help_="Deeper trees fit finer detail and overfit more.")
NEST = P("n_estimators", "Number of estimators", "int", 50, 1, 200)
LRATE = P("learning_rate", "Learning rate", "float", 0.5, 0.01, 1.5)
DEGREE = P("degree", "Polynomial degree", "int", 9, 1, 15, help_="Higher degrees can bend to the data and overfit.")
ALPHA = P("alpha", "Alpha (penalty strength)", "float", 0.1, 0.0001, 10)


@dataclass
class Spec:
    id: str
    label: str
    kind: str  # classification | regression | clustering | projection
    description: str
    params: list[ParamSpec]
    datasets: list[str]


CLS_SETS = ["moons", "circles", "blobs", "xor", "linear"]
REG_SETS = ["sine", "linear", "quadratic", "cubic"]
CLU_SETS = ["blobs", "moons", "circles", "aniso"]
PRJ_SETS = ["iris", "wine", "digits"]

SPECS: list[Spec] = [
    Spec("logistic_regression", "Logistic Regression", "classification", "Linear decision boundary from a sigmoid of a weighted sum.",
         [P("C", "C (inverse regularisation)", "float", 1.0, 0.01, 100)], CLS_SETS),
    Spec("knn", "K-Nearest Neighbors", "classification", "Each region takes the majority class of its k nearest training points.",
         [P("n_neighbors", "Neighbors (k)", "int", 5, 1, 50)], CLS_SETS),
    Spec("naive_bayes", "Naive Bayes", "classification", "Gaussian class models combined with Bayes' theorem.", [], CLS_SETS),
    Spec("decision_tree", "Decision Tree", "classification", "Axis-aligned splits give a blocky boundary.", [DEPTH], CLS_SETS),
    Spec("random_forest", "Random Forest", "classification", "Many randomised trees vote.", [NEST, DEPTH], CLS_SETS),
    Spec("svm", "Support Vector Machine", "classification", "Widest-margin boundary, optionally bent by a kernel.",
         [P("C", "C", "float", 1.0, 0.01, 100), P("kernel", "Kernel", "choice", "rbf", options=["rbf", "linear", "poly"]),
          P("gamma", "Gamma (rbf/poly)", "float", 1.0, 0.01, 20)], CLS_SETS),
    Spec("gradient_boosting", "Gradient Boosting", "classification", "Trees added one at a time to fix earlier errors.",
         [NEST, P("learning_rate", "Learning rate", "float", 0.1, 0.01, 1.0), P("max_depth", "Max depth", "int", 2, 1, 6)], CLS_SETS),
    Spec("adaboost", "AdaBoost", "classification", "Reweights hard examples and combines weak stumps.", [NEST, LRATE], CLS_SETS),
    Spec("linear_regression", "Linear Regression", "regression", "Best straight line by least squares.", [], REG_SETS),
    Spec("polynomial", "Polynomial Regression", "regression", "Linear regression on powers of x. Raise the degree to see overfitting.", [DEGREE], REG_SETS),
    Spec("ridge", "Ridge Regression", "regression", "Polynomial fit with an L2 penalty that tames wild curves.", [DEGREE, ALPHA], REG_SETS),
    Spec("lasso", "Lasso Regression", "regression", "Polynomial fit with an L1 penalty that zeroes coefficients.", [DEGREE, ALPHA], REG_SETS),
    Spec("elastic_net", "Elastic Net", "regression", "Mix of L1 and L2 penalties.", [DEGREE, ALPHA, P("l1_ratio", "L1 ratio", "float", 0.5, 0.05, 1.0)], REG_SETS),
    Spec("decision_tree_regression", "Decision Tree Regression", "regression", "Piecewise-constant prediction.", [DEPTH], REG_SETS),
    Spec("random_forest_regression", "Random Forest Regression", "regression", "Average of many trees gives a smoother step curve.", [NEST, DEPTH], REG_SETS),
    Spec("kmeans", "K-Means", "clustering", "Groups around k centroids.", [P("n_clusters", "Clusters (k)", "int", 3, 1, 10)], CLU_SETS),
    Spec("hierarchical", "Hierarchical Clustering", "clustering", "Merges the closest groups bottom-up.",
         [P("n_clusters", "Clusters", "int", 3, 1, 10), P("linkage", "Linkage", "choice", "ward", options=["ward", "complete", "average", "single"])], CLU_SETS),
    Spec("dbscan", "DBSCAN", "clustering", "Density-based clusters. Sparse points become noise.",
         [P("eps", "Radius (eps)", "float", 0.3, 0.05, 2.0), P("min_samples", "Min samples", "int", 5, 2, 30)], CLU_SETS),
    Spec("mean_shift", "Mean Shift", "clustering", "Shifts points uphill to density peaks. The bandwidth sets cluster size.",
         [P("bandwidth_scale", "Bandwidth scale", "float", 1.0, 0.2, 3.0)], CLU_SETS),
    Spec("pca", "PCA", "projection", "Projects onto the directions of largest variance.", [], PRJ_SETS),
    Spec("lda", "LDA", "projection", "Projects onto directions that best separate known classes.", [], PRJ_SETS),
    Spec("tsne", "t-SNE", "projection", "Non-linear map that keeps neighbours close. For visualisation only.",
         [P("perplexity", "Perplexity", "int", 30, 5, 60)], PRJ_SETS),
]
BY_ID = {s.id: s for s in SPECS}


def _rng(seed):
    return np.random.default_rng(seed)


def _norm(X):
    X = np.asarray(X, float)
    return (X - X.mean(0)) / (X.std(0) + 1e-9)


def _cls_data(name, n, noise, seed):
    if name == "moons":
        X, y = skd.make_moons(n, noise=noise * 0.5, random_state=seed)
    elif name == "circles":
        X, y = skd.make_circles(n, noise=noise * 0.3, factor=0.45, random_state=seed)
    elif name == "blobs":
        X, y = skd.make_blobs(n, centers=[[-1.5, -1], [1.5, 1.2]], cluster_std=0.6 + noise * 1.5, random_state=seed)
    elif name == "linear":
        r = _rng(seed)
        X = r.normal(size=(n, 2))
        y = (X[:, 0] + 0.5 * X[:, 1] + r.normal(scale=noise * 1.5, size=n) > 0).astype(int)
    else:  # xor
        r = _rng(seed)
        X = r.uniform(-2, 2, size=(n, 2))
        y = ((X[:, 0] > 0) ^ (X[:, 1] > 0)).astype(int)
        X = X + r.normal(scale=noise * 0.6, size=X.shape)
    return _norm(X), y


def _reg_data(name, n, noise, seed):
    r = _rng(seed)
    x = np.sort(r.uniform(-3, 3, n))
    f = {"sine": lambda v: np.sin(1.5 * v), "linear": lambda v: 0.8 * v + 0.5,
         "quadratic": lambda v: 0.5 * v**2 - 1, "cubic": lambda v: 0.25 * v**3 - 0.5 * v}[name]
    y = f(x) + r.normal(scale=0.1 + noise * 1.2, size=n)
    return x, y, f


def _clu_data(name, n, noise, seed):
    if name == "blobs":
        X, y = skd.make_blobs(n, centers=4, cluster_std=0.5 + noise * 1.2, random_state=seed)
    elif name == "moons":
        X, y = skd.make_moons(n, noise=noise * 0.4, random_state=seed)
    elif name == "circles":
        X, y = skd.make_circles(n, noise=noise * 0.2, factor=0.4, random_state=seed)
    else:
        X, y = skd.make_blobs(n, centers=3, cluster_std=0.6 + noise, random_state=seed)
        X = X @ np.array([[0.6, -0.6], [-0.2, 0.9]])
    return _norm(X), y


def _validate(spec: Spec, raw: dict) -> dict:
    out: dict[str, Any] = {}
    for p in spec.params:
        v = raw.get(p.name, p.default)
        try:
            v = int(v) if p.type == "int" else float(v) if p.type == "float" else str(v)
        except (TypeError, ValueError):
            raise HTTPException(422, f"{p.label} has an invalid value.") from None
        if p.type == "choice" and v not in (p.options or []):
            raise HTTPException(422, f"{p.label} must be one of {p.options}.")
        if p.type != "choice" and ((p.min is not None and v < p.min) or (p.max is not None and v > p.max)):
            raise HTTPException(422, f"{p.label} must be between {p.min} and {p.max}.")
        out[p.name] = v
    return out


def _f(x):
    x = float(x)
    return x if np.isfinite(x) else None


def _pts(X, y, split=None):
    return [{"x": _f(a), "y": _f(b), "label": int(c), **({"split": s} if split is not None else {})}
            for (a, b), c, s in zip(X, y, split if split is not None else [None] * len(y), strict=False)]


def _classification(spec, p, ds, n, noise, seed):
    X, y = _cls_data(ds, n, noise, seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=seed, stratify=y)
    models = {
        "logistic_regression": lambda: LogisticRegression(C=p.get("C", 1), max_iter=1000),
        "knn": lambda: KNeighborsClassifier(n_neighbors=p.get("n_neighbors", 5)),
        "naive_bayes": lambda: GaussianNB(),
        "decision_tree": lambda: DecisionTreeClassifier(max_depth=p.get("max_depth"), random_state=seed),
        "random_forest": lambda: RandomForestClassifier(n_estimators=p.get("n_estimators", 50), max_depth=p.get("max_depth"), random_state=seed),
        "svm": lambda: SVC(C=p.get("C", 1), kernel=p.get("kernel", "rbf"), gamma=p.get("gamma", 1.0), random_state=seed),
        "gradient_boosting": lambda: GradientBoostingClassifier(n_estimators=p.get("n_estimators", 50), learning_rate=p.get("learning_rate", 0.1), max_depth=p.get("max_depth", 2), random_state=seed),
        "adaboost": lambda: AdaBoostClassifier(n_estimators=p.get("n_estimators", 50), learning_rate=p.get("learning_rate", 0.5), random_state=seed),
    }
    model = models[spec.id]().fit(Xtr, ytr)
    pad = 0.6
    x0, x1 = X[:, 0].min() - pad, X[:, 0].max() + pad
    y0, y1 = X[:, 1].min() - pad, X[:, 1].max() + pad
    nx = ny = 60
    gx, gy = np.meshgrid(np.linspace(x0, x1, nx), np.linspace(y0, y1, ny))
    grid = np.c_[gx.ravel(), gy.ravel()]
    labels = model.predict(grid).astype(int).tolist()
    conf = None
    if hasattr(model, "predict_proba"):
        conf = np.round(model.predict_proba(grid).max(axis=1), 2).tolist()
    split = ["train"] * len(Xtr) + ["test"] * len(Xte)
    return {
        "kind": "classification",
        "points": _pts(np.vstack([Xtr, Xte]), np.concatenate([ytr, yte]), split),
        "grid": {"x0": x0, "x1": x1, "y0": y0, "y1": y1, "nx": nx, "ny": ny, "labels": labels, "confidence": conf},
        "metrics": {"train_accuracy": _f(accuracy_score(ytr, model.predict(Xtr))),
                    "test_accuracy": _f(accuracy_score(yte, model.predict(Xte)))},
    }


def _regression(spec, p, ds, n, noise, seed):
    x, y, f = _reg_data(ds, n, noise, seed)
    X = x.reshape(-1, 1)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=seed)
    deg = p.get("degree", 1)
    poly = lambda est: make_pipeline(PolynomialFeatures(deg, include_bias=False), StandardScaler(), est)  # noqa: E731
    models = {
        "linear_regression": lambda: LinearRegression(),
        "polynomial": lambda: poly(LinearRegression()),
        "ridge": lambda: poly(Ridge(alpha=p.get("alpha", 0.1))),
        "lasso": lambda: poly(Lasso(alpha=p.get("alpha", 0.1), max_iter=200000)),
        "elastic_net": lambda: poly(ElasticNet(alpha=p.get("alpha", 0.1), l1_ratio=p.get("l1_ratio", 0.5), max_iter=200000)),
        "decision_tree_regression": lambda: DecisionTreeRegressor(max_depth=p.get("max_depth"), random_state=seed),
        "random_forest_regression": lambda: RandomForestRegressor(n_estimators=p.get("n_estimators", 50), max_depth=p.get("max_depth"), random_state=seed),
    }
    model = models[spec.id]().fit(Xtr, ytr)
    gx = np.linspace(-3.2, 3.2, 160)
    curve = model.predict(gx.reshape(-1, 1))
    out = {
        "kind": "regression",
        "points": [{"x": _f(a), "y": _f(b), "split": s} for a, b, s in
                   [(a, b, "train") for a, b in zip(Xtr[:, 0], ytr, strict=True)] + [(a, b, "test") for a, b in zip(Xte[:, 0], yte, strict=True)]],
        "curve": [{"x": _f(a), "y": _f(max(-6, min(6, b)))} for a, b in zip(gx, curve, strict=True)],
        "truth": [{"x": _f(a), "y": _f(f(a))} for a in gx],
        "metrics": {"train_rmse": _f(np.sqrt(mean_squared_error(ytr, model.predict(Xtr)))),
                    "test_rmse": _f(np.sqrt(mean_squared_error(yte, model.predict(Xte)))),
                    "train_r2": _f(r2_score(ytr, model.predict(Xtr))),
                    "test_r2": _f(r2_score(yte, model.predict(Xte)))},
    }
    est = model[-1] if hasattr(model, "steps") else model
    if hasattr(est, "coef_") and spec.id in ("polynomial", "ridge", "lasso", "elastic_net"):
        coef = np.ravel(est.coef_)
        out["coefficients"] = [{"name": f"x^{i + 1}", "value": _f(c)} for i, c in enumerate(coef)]
        out["metrics"]["zero_coefficients"] = int(np.sum(np.abs(coef) < 1e-8))
    return out


def _clustering(spec, p, ds, n, noise, seed):
    X, _ = _clu_data(ds, n, noise, seed)
    centers = None
    if spec.id == "kmeans":
        m = KMeans(n_clusters=p["n_clusters"], n_init=10, random_state=seed).fit(X)
        labels, centers = m.labels_, m.cluster_centers_
    elif spec.id == "hierarchical":
        labels = AgglomerativeClustering(n_clusters=p["n_clusters"], linkage=p["linkage"]).fit_predict(X)
    elif spec.id == "dbscan":
        labels = DBSCAN(eps=p["eps"], min_samples=p["min_samples"]).fit_predict(X)
    else:
        bw = max(0.05, estimate_bandwidth(X, quantile=0.2, random_state=seed) * p["bandwidth_scale"])
        m = MeanShift(bandwidth=bw, bin_seeding=True).fit(X)
        labels, centers = m.labels_, m.cluster_centers_
    real = labels >= 0
    k = len(set(labels[real].tolist()))
    sil = _f(silhouette_score(X[real], labels[real])) if k >= 2 and real.sum() > k else None
    return {
        "kind": "clustering",
        "points": _pts(X, labels),
        "centroids": None if centers is None else [{"x": _f(c[0]), "y": _f(c[1])} for c in centers],
        "metrics": {"clusters_found": k, "noise_points": int((~real).sum()), "silhouette": sil},
    }


def _projection(spec, p, ds, n, noise, seed):
    data = {"iris": skd.load_iris, "wine": skd.load_wine, "digits": skd.load_digits}[ds]()
    X, y = data.data, data.target
    if ds == "digits":
        idx = _rng(seed).permutation(len(X))[:400]
        X, y = X[idx], y[idx]
    Xs = StandardScaler().fit_transform(X)
    metrics: dict[str, Any] = {"original_dimensions": int(X.shape[1])}
    extra: dict[str, Any] = {}
    if spec.id == "pca":
        m = PCA(n_components=2, random_state=seed).fit(Xs)
        Z = m.transform(Xs)
        metrics["explained_variance"] = [_f(v) for v in m.explained_variance_ratio_]
        metrics["total_explained"] = _f(m.explained_variance_ratio_.sum())
        names = getattr(data, "feature_names", [f"pixel {i}" for i in range(X.shape[1])])
        top = np.argsort(-np.abs(m.components_[0]))[:6]
        extra["loadings"] = [{"feature": str(names[i]), "pc1": _f(m.components_[0][i]), "pc2": _f(m.components_[1][i])} for i in top]
    elif spec.id == "lda":
        m = LinearDiscriminantAnalysis(n_components=2).fit(Xs, y)
        Z = m.transform(Xs)
        metrics["explained_variance"] = [_f(v) for v in m.explained_variance_ratio_[:2]]
    else:
        m = TSNE(n_components=2, perplexity=min(p["perplexity"], len(Xs) - 1), random_state=seed, init="pca")
        Z = m.fit_transform(Xs)
        metrics["kl_divergence"] = _f(m.kl_divergence_)
    return {"kind": "projection", "points": _pts(Z, y), "metrics": metrics, **extra}


def run(algorithm: str, dataset: str, params: dict, seed: int, noise: float, n: int) -> dict:
    spec = BY_ID.get(algorithm)
    if spec is None:
        raise HTTPException(404, "Unknown explorer algorithm.")
    if dataset not in spec.datasets:
        raise HTTPException(422, f"Dataset must be one of {spec.datasets}.")
    p = _validate(spec, params)
    n = max(40, min(n, 600))
    noise = max(0.0, min(noise, 1.0))
    fn = {"classification": _classification, "regression": _regression,
          "clustering": _clustering, "projection": _projection}[spec.kind]
    try:
        result = fn(spec, p, dataset, n, noise, seed)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, f"This setting could not be fitted: {exc}") from exc
    return {"algorithm": spec.id, "dataset": dataset, "params": p, **result}