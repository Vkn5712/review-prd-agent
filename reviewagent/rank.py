"""Ranks the themes, and shows how much the order depends on judgement."""
import re

import numpy as np
import pandas as pd

from .data import SPECIFIC, THEMES
from .model import shares, specific_only

LEAVING = re.compile(r"uninstall|un install|delet(?:e|ing) (?:this|the|my|it|app)|switch(?:ed|ing)? to|mov(?:ed|ing) to|"
                     r"(?:use|using|prefer|better) (?:is |than )?(?:phone ?pe|google ?pay|g ?pay|bhim|amazon ?pay)|"
                     r"(?:phone ?pe|google ?pay|g ?pay|bhim|amazon ?pay) (?:is|are) (?:the |much |far |way )?(?:best|better)|"
                     r"(?:don'?t|dont|do not|never|stop|not) (?:use|using|install|download)", re.I)


# The Google Pay file covers two years in an order that is not by date, so its mix cannot be compared fairly. It is
# shown and not scored. The PhonePe and Paytm files are both newest first.
COMPARABLE = ("PhonePe",)


def score(share: float, harm: float, leaving: float, gap: float) -> float:
    """reach x harm, raised when people talk of leaving and when rivals have less of it."""
    return 100 * share * harm * (1 + leaving) * gap


def gap(ours: float, rivals: float) -> float:
    """How much more of this we have than rivals, kept between a half and two so that it cannot drown the rest."""
    return float(np.clip((ours + 0.01) / (rivals + 0.01), 0.5, 2.0))


def rank(complaints: pd.DataFrame, labels: pd.DataFrame, app: str = "Paytm") -> pd.DataFrame:
    """`complaints` has the model's `theme`; `labels` has Claude's `theme` and the held-out `predicted`."""
    by_app = {}
    for a in complaints.app.unique():
        l = labels[labels.app == a]
        l = l if len(l) else labels                  # an app of your own that Claude has not sampled: a weaker correction
        by_app[a] = specific_only(shares(complaints[complaints.app == a].theme, l.theme, l.predicted))
    ours, rivals = by_app[app], [by_app[a] for a in by_app if a != app and a in COMPARABLE]
    mine = complaints[complaints.app == app]
    rows = []
    for t in SPECIFIC:
        d = mine[mine.theme == t]
        leaving = float(d.text.str.contains(LEAVING).mean()) if len(d) else 0.0
        other = float(np.mean([r[t]["share"] for r in rivals])) if rivals else ours[t]["share"]
        harm, share = THEMES[t]["harm"], ours[t]["share"]
        rows.append({"theme": t, "name": THEMES[t]["name"], "share": share, "low": ours[t]["low"], "high": ours[t]["high"],
                     "harm": harm, "leaving": leaving, "rivals": other, "gap": gap(share, other),
                     "found": len(d), "one_star": float((d.stars == 1).mean()) if len(d) else 0.0,
                     "score": score(share, harm, leaving, gap(share, other)),
                     **{f"share_{a}": by_app[a][t]["share"] for a in by_app}})
    return pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)


def sensitivity(ranking: pd.DataFrame, tries: int = 5000, seed: int = 1) -> dict:
    """Redraws every uncertain input: shares inside their interval, harm up to one step off, extra factors on or off."""
    rng = np.random.default_rng(seed)
    r, n = ranking, len(ranking)
    sd = ((r.high - r.low) / 3.92).to_numpy()
    share = np.clip(rng.normal(r.share, sd, (tries, n)), 0, None)
    harm = np.clip(r.harm.to_numpy() + rng.uniform(-1, 1, (tries, n)), 0.5, None)
    leaving = np.where(rng.random((tries, 1)) < 0.5, 1 + r.leaving.to_numpy(), 1)
    rel = np.where(rng.random((tries, 1)) < 0.5, r.gap.to_numpy(), 1)
    place = (-(share * harm * leaving * rel)).argsort(1).argsort(1)
    return {t: {"first": round(float((place[:, i] == 0).mean()), 3), "top3": round(float((place[:, i] < 3).mean()), 3)}
            for i, t in enumerate(r.theme)}


def weekly(reviews: pd.DataFrame, complaints: pd.DataFrame, app: str = "Paytm") -> pd.DataFrame:
    """Complaints per 1,000 reviews by theme and week, full weeks only."""
    r, c = reviews[reviews.app == app], complaints[complaints.app == app]
    week = lambda s: s.dt.to_period("W-SUN").dt.start_time
    total = r.groupby(week(r["at"])).size()
    days = r.groupby(week(r["at"]))["at"].agg(lambda s: s.dt.date.nunique())
    table = c.groupby([week(c["at"]), "theme"]).size().unstack(fill_value=0).reindex(total.index, fill_value=0)
    return table.div(total, axis=0).mul(1000)[days == 7]
