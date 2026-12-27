"""A small, free model that learns Claude's labels and applies them to every complaint.

It is good enough to find examples and follow trends, not to count: its mistakes lean towards some themes. So shares
are corrected with the labelled random sample (prediction-powered inference), which removes that lean.
"""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline, make_union

from .data import SPECIFIC, THEMES


def new_model():
    words = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
    letters = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, sublinear_tf=True)   # survives misspelling
    return make_pipeline(make_union(words, letters), LogisticRegression(alpha=1 / 6, max_iter=2000, class_weight="balanced"))


def held_out(labels: pd.DataFrame) -> np.ndarray:
    """For each labelled review, what a model says that has never seen it."""
    return cross_val_predict(new_model(), labels.text, labels.theme, cv=StratifiedKFold(5, shuffle=True, random_state=1))


def quality(labels: pd.DataFrame, predicted: np.ndarray) -> dict:
    hit = labels.theme.to_numpy() == predicted
    themes = {}
    for t in THEMES:
        said, true = predicted == t, (labels.theme == t).to_numpy()
        themes[t] = {"labelled": int(true.sum()), "precision": _ratio((said & true).sum(), said.sum()),
                     "recall": _ratio((said & true).sum(), true.sum())}
    return {"reviews": len(labels), "agreement": round(float(hit.mean()), 3),
            "always_the_commonest": round(float(labels.theme.value_counts(normalize=True).iloc[0]), 3), "themes": themes}


def _ratio(a, b):
    return round(float(a / b), 2) if b else None


def shares(all_predicted: pd.Series, sample_theme: pd.Series, sample_predicted: pd.Series) -> dict:
    """Share of each theme with a 95% interval: the model's count over all complaints, plus its average error in the sample."""
    out = {}
    for t in THEMES:
        every = (all_predicted == t).to_numpy(float)
        error = (sample_theme == t).to_numpy(float) - (sample_predicted == t).to_numpy(float)
        value = every.mean() + error.mean()
        half = 1.96 * np.sqrt(every.var() / len(every) + error.var(ddof=1) / len(error))
        out[t] = {"share": max(value, 0.0), "low": max(value - half, 0.0), "high": value + half}
    return out


def specific_only(s: dict) -> dict:
    """The same shares among complaints that name a problem."""
    named = sum(s[t]["share"] for t in SPECIFIC)
    return {t: {k: v / named for k, v in s[t].items()} for t in SPECIFIC}
