"""Registry of supported algorithms with validated parameters."""

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sklearn.cluster import KMeans
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression, Ridge
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from app.schemas.practice import AlgorithmInfo, ParamSpec


def _p(name, label, type_, default, min_=None, max_=None, options=None, help_=""):
    return ParamSpec(
        name=name, label=label, type=type_, default=default, min=min_, max=max_,
        options=options, help=help_,
    )


MAX_DEPTH = _p("max_depth", "Max depth", "int", 5, 0, 30, help_="Tree depth limit. 0 means unlimited.")
N_EST = _p("n_estimators", "Number of trees", "int", 100, 10, 300, help_="More trees are slower but more stable.")
LR = _p("learning_rate", "Learning rate", "float", 0.1, 0.01, 1.0, help_="Contribution of each tree.")


@dataclass
class Algo:
    id: str
    label: str
    task: str
    description: str
    params: list[ParamSpec]
    build: Any  # callable(params: dict, seed: int) -> estimator


def _depth(v):
    return None if int(v) == 0 else int(v)


ALGOS: list[Algo] = [
    Algo("linear_regression", "Linear Regression", "regression",
         "Fits a linear combination of the features by least squares.", [],
         lambda p, s: LinearRegression()),
    Algo("ridge", "Ridge Regression", "regression",
         "Linear regression with an L2 penalty that shrinks coefficients.",
         [_p("alpha", "Alpha", "float", 1.0, 0.001, 100, help_="Regularisation strength.")],
         lambda p, s: Ridge(alpha=p["alpha"])),
    Algo("lasso", "Lasso Regression", "regression",
         "Linear regression with an L1 penalty that can set coefficients to zero.",
         [_p("alpha", "Alpha", "float", 0.1, 0.001, 100, help_="Regularisation strength.")],
         lambda p, s: Lasso(alpha=p["alpha"], max_iter=10000)),
    Algo("decision_tree_regressor", "Decision Tree Regressor", "regression",
         "Splits the data into regions and predicts the mean in each.", [MAX_DEPTH],
         lambda p, s: DecisionTreeRegressor(max_depth=_depth(p["max_depth"]), random_state=s)),
    Algo("random_forest_regressor", "Random Forest Regressor", "regression",
         "Averages many decision trees trained on random samples.", [N_EST, MAX_DEPTH],
         lambda p, s: RandomForestRegressor(
             n_estimators=p["n_estimators"], max_depth=_depth(p["max_depth"]),
             random_state=s, n_jobs=1)),
    Algo("gradient_boosting_regressor", "Gradient Boosting Regressor", "regression",
         "Builds trees sequentially, each correcting the previous errors.",
         [N_EST, LR, _p("max_depth", "Max depth", "int", 3, 1, 10)],
         lambda p, s: GradientBoostingRegressor(
             n_estimators=p["n_estimators"], learning_rate=p["learning_rate"],
             max_depth=p["max_depth"], random_state=s)),
    Algo("logistic_regression", "Logistic Regression", "classification",
         "Models class probability with a sigmoid of a linear score.",
         [_p("C", "C (inverse regularisation)", "float", 1.0, 0.001, 100, help_="Smaller means stronger regularisation.")],
         lambda p, s: LogisticRegression(C=p["C"], max_iter=2000)),
    Algo("knn", "K-Nearest Neighbors", "classification",
         "Predicts the majority class among the k closest training points.",
         [_p("n_neighbors", "Neighbors (k)", "int", 5, 1, 50)],
         lambda p, s: KNeighborsClassifier(n_neighbors=p["n_neighbors"])),
    Algo("naive_bayes", "Gaussian Naive Bayes", "classification",
         "Applies Bayes' theorem assuming independent, normally distributed features.", [],
         lambda p, s: GaussianNB()),
    Algo("decision_tree_classifier", "Decision Tree", "classification",
         "Asks a sequence of feature-threshold questions.", [MAX_DEPTH],
         lambda p, s: DecisionTreeClassifier(max_depth=_depth(p["max_depth"]), random_state=s)),
    Algo("random_forest_classifier", "Random Forest", "classification",
         "Votes across many decision trees trained on random samples.", [N_EST, MAX_DEPTH],
         lambda p, s: RandomForestClassifier(
             n_estimators=p["n_estimators"], max_depth=_depth(p["max_depth"]),
             random_state=s, n_jobs=1)),
    Algo("svm", "Support Vector Machine", "classification",
         "Finds the boundary with the widest margin between classes.",
         [_p("C", "C", "float", 1.0, 0.01, 100), _p("kernel", "Kernel", "choice", "rbf", options=["rbf", "linear"])],
         lambda p, s: SVC(C=p["C"], kernel=p["kernel"], probability=True, random_state=s)),
    Algo("gradient_boosting_classifier", "Gradient Boosting", "classification",
         "Builds trees sequentially, each correcting the previous errors.",
         [N_EST, LR, _p("max_depth", "Max depth", "int", 3, 1, 10)],
         lambda p, s: GradientBoostingClassifier(
             n_estimators=p["n_estimators"], learning_rate=p["learning_rate"],
             max_depth=p["max_depth"], random_state=s)),
    Algo("kmeans", "K-Means", "clustering",
         "Groups points around k centroids by minimising within-cluster distance.",
         [_p("n_clusters", "Number of clusters (k)", "int", 3, 2, 12)],
         lambda p, s: KMeans(n_clusters=p["n_clusters"], n_init=10, random_state=s)),
]

BY_ID = {a.id: a for a in ALGOS}


def list_algorithms() -> list[AlgorithmInfo]:
    return [
        AlgorithmInfo(id=a.id, label=a.label, task=a.task, description=a.description, params=a.params)
        for a in ALGOS
    ]


def resolve(algorithm: str, task: str, raw: dict) -> tuple[Algo, dict]:
    algo = BY_ID.get(algorithm)
    if algo is None:
        raise HTTPException(status_code=422, detail=f"Unknown algorithm '{algorithm}'.")
    if algo.task != task:
        raise HTTPException(
            status_code=422, detail=f"{algo.label} cannot be used for {task}."
        )
    params: dict = {}
    for spec in algo.params:
        value = raw.get(spec.name, spec.default)
        try:
            if spec.type == "int":
                value = int(value)
            elif spec.type == "float":
                value = float(value)
            else:
                value = str(value)
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail=f"{spec.label} must be a number.") from None
        if spec.type == "choice" and value not in (spec.options or []):
            raise HTTPException(status_code=422, detail=f"{spec.label} must be one of {spec.options}.")
        if spec.type != "choice":
            if (spec.min is not None and value < spec.min) or (spec.max is not None and value > spec.max):
                raise HTTPException(
                    status_code=422,
                    detail=f"{spec.label} must be between {spec.min} and {spec.max}.",
                )
        params[spec.name] = value
    return algo, params

SEARCH_SPACES: dict[str, dict[str, list]] = {
    "ridge": {"alpha": [0.01, 0.1, 1.0, 10.0, 100.0]},
    "lasso": {"alpha": [0.001, 0.01, 0.1, 1.0]},
    "decision_tree_regressor": {"max_depth": [2, 3, 5, 8, 12, 0]},
    "random_forest_regressor": {"n_estimators": [50, 100, 200], "max_depth": [3, 6, 10, 0]},
    "gradient_boosting_regressor": {"n_estimators": [50, 100, 200], "learning_rate": [0.03, 0.1, 0.3], "max_depth": [2, 3, 4]},
    "logistic_regression": {"C": [0.01, 0.1, 1.0, 10.0, 100.0]},
    "knn": {"n_neighbors": [1, 3, 5, 9, 15, 25]},
    "decision_tree_classifier": {"max_depth": [2, 3, 5, 8, 12, 0]},
    "random_forest_classifier": {"n_estimators": [50, 100, 200], "max_depth": [3, 6, 10, 0]},
    "svm": {"C": [0.1, 1.0, 10.0], "kernel": ["rbf", "linear"]},
    "gradient_boosting_classifier": {"n_estimators": [50, 100, 200], "learning_rate": [0.03, 0.1, 0.3], "max_depth": [2, 3, 4]},
    "kmeans": {"n_clusters": [2, 3, 4, 5, 6, 7, 8]},
}