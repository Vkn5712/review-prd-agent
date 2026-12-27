"""Builds the page from out/. No server and no framework: the results are put into the HTML as JSON."""
import json
import shutil

import pandas as pd

from . import hours
from .data import ROOT, THEMES

WEB, SITE, OUT = ROOT / "web", ROOT / "site", ROOT / "out"
TIMED = 60


def _read(name):
    p = OUT / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def build() -> None:
    SITE.mkdir(exist_ok=True)
    for f in WEB.iterdir():
        shutil.copyfile(f, SITE / f.name)
    themes = {k: {"name": v["name"], "means": v["means"]} for k, v in THEMES.items()}
    found = _read("investigation.json")
    result = {"run": _read("run.json"), "ranking": _read("ranking.json"), "quality": _read("quality.json"), "prd": _read("prd.json"),
              "hours": _read("hours.json"), "facts": found["facts"], "quotes": found["quotes"], "situations": found["situations"],
              "steps": [{k: s.get(k) for k in ("action", "words", "why")} for s in found["steps"]]}
    # A plain random sample, not a selection, or the person's pace and agreement would not carry over to the rest.
    known = pd.read_csv(ROOT / "data" / "labels.csv", keep_default_na=False)
    timed = known[known.app == "Paytm"].sample(TIMED, random_state=2026)
    session = {"themes": themes, "prd": result["prd"], "facts": result["facts"], "quotes": result["quotes"], "weekly": hours.SAMPLE,
               "reviews": [{"id": r.id, "stars": int(r.stars), "text": r.text} for r in timed.itertuples()],
               "answers": dict(zip(timed.id, timed.theme))}
    for page, content in (("index.html", result), ("time.html", session)):
        text = json.dumps(content, ensure_ascii=False).replace("</", "<\\/")
        html = (WEB / page).read_text(encoding="utf-8")
        assert html.count("/*DATA*/") == 1
        (SITE / page).write_text(html.replace("/*DATA*/", text), encoding="utf-8", newline="\n")
    print(f"built {SITE}")
