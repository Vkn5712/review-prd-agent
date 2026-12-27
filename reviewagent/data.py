"""Loading reviews. Names and pictures are dropped and contact details masked before anything else sees the text."""
import hashlib
import io
import re
import tomllib
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
THEMES = tomllib.loads((ROOT / "themes.toml").read_text(encoding="utf-8"))
SPECIFIC = [t for t in THEMES if t != "none"]

URL = "https://www.kaggle.com/api/v1/datasets/download/komalkhetlani/upi-payment-apps-review-google-play-store"
FILES = {"PaytmIndia.csv": "Paytm", "PhonePayIndia.csv": "PhonePe", "GooglePayIndia.csv": "Google Pay"}
RAW = ROOT / "data" / "raw"

MIN_WORDS = 5    # shorter ones ("very bad app") hardly ever name a problem
MAX_STARS = 3

MASKS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"\b[\w.-]{2,}@[a-z]{2,}\b", re.I), "[upi id]"),
    (re.compile(r"(?:https?://|www\.)\S+", re.I), "[link]"),
    # Phone, account and transaction numbers: seven digits or more, also with spaces or dashes between them.
    (re.compile(r"\+?\d(?:[\s-]?\d){6,}"), "[number]"),
]


def mask(text: str) -> str:
    for pattern, name in MASKS:
        text = pattern.sub(name, text)
    return re.sub(r"\s+", " ", text).strip()


def download() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    if all((RAW / f).exists() for f in FILES):
        return
    with urllib.request.urlopen(URL, timeout=120) as r:
        archive = zipfile.ZipFile(io.BytesIO(r.read()))
    for f in FILES:
        (RAW / f).write_bytes(archive.read(f))


def read_export(path, app: str) -> pd.DataFrame:
    """Reads the open dataset or a Play Console export into: id, app, at, stars, version, votes, replies, text."""
    head = Path(path).read_bytes()[:2]
    d = pd.read_csv(path, encoding="utf-16" if head in (b"\xff\xfe", b"\xfe\xff") else "utf-8")
    if "Review Text" in d:                                     # Play Console: Download reports > Reviews
        d = d.rename(columns={"Review Text": "content", "Star Rating": "score", "Review Submit Date and Time": "at",
                              "App Version Name": "reviewCreatedVersion", "Developer Reply Date and Time": "repliedAt",
                              "Developer Reply Text": "replyContent"})
        d["reviewId"] = d["Review Link"].astype("string").fillna("") + d["at"].astype(str) + d["content"].fillna("")
        d["thumbsUpCount"] = 0
    out = pd.DataFrame({
        "id": [hashlib.sha256(str(i).encode()).hexdigest()[:12] for i in d["reviewId"]],
        "app": app,
        "at": pd.to_datetime(d["at"], utc=True, format="mixed").dt.tz_localize(None),
        "stars": d["score"].astype(int),
        "version": d["reviewCreatedVersion"].fillna("").astype(str),
        "votes": d["thumbsUpCount"].fillna(0).astype(int),
        "reply_hours": _reply_hours(d),
        "reply_reused": _reply_reused(d),
        "text": d["content"].fillna("").astype(str).map(mask),
    })
    return out.drop_duplicates("id").reset_index(drop=True)


def _reply_hours(d: pd.DataFrame) -> pd.Series:
    """Hours until the company answered; empty if it did not. Below zero if the person changed the review after the answer."""
    if "repliedAt" not in d:
        return pd.Series(float("nan"), index=d.index)
    when = [pd.to_datetime(d[c], utc=True, format="mixed") for c in ("repliedAt", "at")]
    return (when[0] - when[1]).dt.total_seconds() / 3600


def _reply_reused(d: pd.DataFrame) -> pd.Series:
    """How many reviews got an answer that starts the same way. Names and links are left out of the comparison."""
    if "replyContent" not in d:
        return pd.Series(float("nan"), index=d.index)
    start = d["replyContent"].str.lower().str.replace(r"^(?:hi|hello|hey|dear)\b[^,!.]*[,!.]", "", regex=True).str.replace(r"[^a-z]", "", regex=True).str[:60]
    return start.map(start.value_counts())


def load() -> pd.DataFrame:
    """The open dataset, all three apps."""
    download()
    return pd.concat([read_export(RAW / f, app) for f, app in FILES.items()], ignore_index=True)


def complaints(reviews: pd.DataFrame) -> pd.DataFrame:
    """Low ratings with enough words to say what is wrong. Repeats of the same long text by the same app count once."""
    d = reviews[(reviews.stars <= MAX_STARS) & (reviews.text.str.split().str.len() >= MIN_WORDS)]
    return d[~d.assign(key=d.text.str.lower()).duplicated(["app", "key"])].reset_index(drop=True)
