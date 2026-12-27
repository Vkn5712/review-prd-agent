"""How much time does it save? Timed with a person, or until then estimated from published speeds and called an estimate.

The manual job this replaces: read a random sample of 385 complaints (enough for shares within 5 points), tag each one,
count, and rank. A person does part of that on the page `time.html`, blind, against the clock. The same session gives
the quality check: how often the person and the agent pick the same theme.
"""
import json
from datetime import date

import pandas as pd

from .data import ROOT

SAMPLE = 385
WORDS_PER_MINUTE = 238       # silent reading of English non-fiction: Brysbaert 2019, a review of 190 studies
DECIDE, PRESS = 1.35, 0.28    # seconds for one decision and one key: keystroke-level model, Card, Moran and Newell 1980
CHECKING_MINUTES = 10        # an assumption: to check the draft and its sources
SESSION = ROOT / "data" / "session.json"
LOG = ROOT / "out" / "hours.csv"


def reading_hours(complaints: pd.DataFrame) -> float:
    """Only to read every complaint once, without a pause, a tag or a note. Not a saving: nobody would do this."""
    return float(complaints.text.str.split().str.len().sum() / WORDS_PER_MINUTE / 60)


def estimated(complaints: pd.DataFrame) -> dict:
    """What tagging the sample takes at published speeds, if every tag needs a single decision. Nobody was timed."""
    words = float(complaints.text.str.split().str.len().mean())
    seconds = words / WORDS_PER_MINUTE * 60 + DECIDE + PRESS
    manual, checking = SAMPLE * seconds / 3600, CHECKING_MINUTES / 60
    return {"words_per_review": round(words, 1), "seconds_per_review": round(seconds, 1), "manual_hours": round(manual, 2),
            "checking_hours": round(checking, 2), "saved_hours": round(manual - checking, 2)}


def measured(session: dict, labels: pd.DataFrame) -> dict:
    """`session` is the file that time.html saves."""
    tags = pd.DataFrame(session["tags"]).drop_duplicates("id")
    both = tags.merge(labels, on="id", suffixes=("_person", ""))
    if len(both) < 30:
        raise ValueError(f"{len(both)} tagged reviews are too few to say anything; tag at least 30")
    seconds = both.seconds.clip(upper=90)                     # longer than that is a break, not reading
    manual = SAMPLE * seconds.mean() / 3600
    checking = session["review_seconds"] / 3600
    n, agree = len(both), float((both.theme_person == both.theme).mean())
    chance = sum((both.theme_person == t).mean() * (both.theme == t).mean() for t in set(both.theme) | set(both.theme_person))
    half = 1.96 * (agree * (1 - agree) / n) ** 0.5
    return {
        "date": session.get("date", str(date.today())), "tagged": n, "seconds_per_review": round(float(seconds.mean()), 1),
        "manual_hours": round(manual, 2), "checking_hours": round(checking, 2), "saved_hours": round(manual - checking, 2),
        "agreement": round(agree, 3), "agreement_low": round(max(agree - half, 0), 3), "agreement_high": round(min(agree + half, 1), 3),
        "kappa": round((agree - chance) / (1 - chance), 3),
        "agreement_small_model": round(float((both.theme_person == both.predicted).mean()), 3),
        "differences": [{"text": r.text, "person": r.theme_person, "agent": r.theme} for r in both[both.theme_person != both.theme].itertuples()],
    }


def log(run: dict, saved: dict | None, file=LOG) -> None:
    """One line per run, so that the savings of a weekly job add up from a record and not from memory."""
    basis = "timed" if saved else "estimate"
    saved = saved or run["estimate"]
    new = pd.DataFrame([{"date": str(date.today()), "complaints": run["complaints"], "machine_minutes": run["machine_minutes"],
                         "usd": run["usd"], "manual_hours": saved["manual_hours"],
                         "checking_hours": saved["checking_hours"], "saved_hours": saved["saved_hours"], "basis": basis}])
    old = pd.read_csv(file) if file.exists() else None
    (pd.concat([old, new]) if old is not None and len(old) else new).to_csv(file, index=False)


def load(labels: pd.DataFrame) -> dict | None:
    return measured(json.loads(SESSION.read_text(encoding="utf-8")), labels) if SESSION.exists() else None
