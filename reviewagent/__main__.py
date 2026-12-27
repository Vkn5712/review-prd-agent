"""python -m reviewagent label | run | csv <file> | time <session.json> | site"""
import argparse
import json
import shutil
import sys
import time

import pandas as pd

from . import agent, data, hours, label, llm, model, rank, site
from .evidence import Evidence

OUT = data.ROOT / "out"
OWN = data.ROOT / "out-own"        # results for your own app stay out of git


def save(name: str, thing, out=OUT) -> None:
    text = thing if isinstance(thing, str) else json.dumps(thing, indent=1, ensure_ascii=False)
    out.mkdir(exist_ok=True)
    (out / name).write_text(text + "\n", encoding="utf-8", newline="\n")


def markdown(d: dict, e: Evidence, app: str) -> str:
    f = lambda s: agent.fill(s, e)
    lines = [f"# {f(d['title'])}", f"*Draft PRD for {app}, written by an agent from public reviews. A person has to approve it.*", "",
             f"**Problem.** {f(d['problem'])}", "", "**Evidence**", *(f"- {f(x)}" for x in d["evidence"]), "",
             f"**Goal.** {f(d['goal'])}", "", "**Requirements**",
             *(f"{i}. **{r['priority']}:** {f(r['text'])}" for i, r in enumerate(d["requirements"], 1)), "", "**How we will know**",
             *(f"- {m['kind']}: {f(m['name']).rstrip('.')}. Proposed target: {f(m['target'])}" for m in d["metrics"]), "",
             "**Not doing**", *(f"- {f(x)}" for x in d["not_doing"]), "", "**Open questions**", *(f"- {f(x)}" for x in d["open_questions"])]
    return "\n".join(lines)


def labels(more: pd.DataFrame | None = None) -> pd.DataFrame:
    d = pd.concat([pd.read_csv(label.FILE, keep_default_na=False), more], ignore_index=True)
    d["predicted"] = model.held_out(d)
    return d


def run(reviews: pd.DataFrame, app: str, usd: float, ai: bool, out=OUT) -> None:
    start, budget = time.perf_counter(), llm.Budget(usd)
    ai = ai and llm.backend() != "none"
    complaints = data.complaints(reviews)
    if len(complaints) < 200:
        raise SystemExit(f"{len(complaints)} complaints with at least {data.MIN_WORDS} words are too few to rank; read them yourself")
    known = labels(label.own(complaints, budget) if ai and app not in label.SAMPLE else None)
    complaints["theme"] = model.new_model().fit(known.text, known.theme).predict(complaints.text)
    ranking = rank.rank(complaints, known, app)
    e, top = Evidence(reviews, complaints, ranking, app), ranking.theme[0]
    if ai:
        situations = agent.causes(e, top, budget)
        seen, steps = agent.investigate(e, top, budget)
        draft, rounds = agent.write(e, seen, budget)
    else:
        situations, steps, rounds, draft = [], [], [], agent.without_ai(e, top)
    mine = complaints[complaints.app == app]
    info = {"app": app, "reviews": int((reviews.app == app).sum()), "complaints": len(mine),
            "all_reviews": len(reviews), "from": f"{reviews[reviews.app == app]['at'].min():%d %b %Y}", "to": f"{reviews[reviews.app == app]['at'].max():%d %b %Y}",
            "ai": ai, "model": llm.MODEL if ai else None, "calls": budget.calls, "usd": round(budget.usd, 2),
            "machine_minutes": round((time.perf_counter() - start + budget.cached) / 60, 1), "words": agent.words(draft, e), "rounds": rounds,
            "reading_hours": round(hours.reading_hours(mine), 1), "estimate": hours.estimated(mine)}
    if budget.spent:                                          # a rerun from the cache is not another report
        hours.log(info, hours.load(known), out / "hours.csv")
    weeks = rank.weekly(reviews, complaints, app).round(2)
    save("run.json", info, out)
    save("ranking.json", {"themes": ranking.round(5).to_dict("records"), "sensitivity": rank.sensitivity(ranking),
                          "weeks": [f"{d:%Y-%m-%d}" for d in weeks.index], "weekly": {t: weeks[t].tolist() for t in weeks}}, out)
    save("quality.json", (json.loads((out / "quality.json").read_text(encoding="utf-8")) if (out / "quality.json").exists() else {})
         | {"small_model": model.quality(known, known.predicted.to_numpy())}, out)
    save("investigation.json", {"situations": [{k: v for k, v in s.items() if k != "ids"} for s in situations], "steps": steps,
                                "facts": e.facts, "quotes": e.quotes}, out)
    save("prd.json", draft, out)
    save("PRD.md", markdown(draft, e, app), out)
    print(markdown(draft, e, app))
    print(f"\n{info}")


def repeat(usd: float) -> None:
    """Asks Claude again about 300 of the same reviews in another order. Nothing can agree with it better than it does itself."""
    known = pd.read_csv(label.FILE, keep_default_na=False)
    again, budget = known.sample(300, random_state=99).reset_index(drop=True), llm.Budget(usd)
    second = [t for i in range(0, 300, label.BATCH) for t in label.label_batch(again.iloc[i:i + label.BATCH], budget)]
    q = {"claude_with_itself": {"reviews": 300, "agreement": round(float((again.theme == pd.Series(second)).mean()), 3)}}
    old = json.loads((OUT / "quality.json").read_text(encoding="utf-8")) if (OUT / "quality.json").exists() else {}
    save("quality.json", old | q)
    print(q, f"${budget.spent:.2f}")


def main() -> None:
    p = argparse.ArgumentParser(prog="reviewagent", description=__doc__)
    s = p.add_subparsers(dest="do", required=True)
    for name, text in [("label", "have Claude label the random sample again"), ("repeat", "check how steady those labels are"),
                       ("run", "rank Paytm's complaints and draft the PRD"), ("csv", "the same for your own Play Console export"),
                       ("time", "record a timed session"), ("site", "build the page")]:
        c = s.add_parser(name, help=text)
        if name in ("label", "repeat", "run", "csv"):
            c.add_argument("--budget", type=float, default=2.0, help="stop at this many US dollars at API prices")
        if name in ("run", "csv"):
            c.add_argument("--no-ai", action="store_true", help="rank only, and leave the thinking to you")
        if name in ("csv", "time"):
            c.add_argument("file")
        if name == "csv":
            c.add_argument("--app", required=True, help="the name of your app")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")      # a Windows console cannot print ₹ otherwise
    if a.do == "label":
        b = llm.Budget(a.budget)
        print(len(label.run(data.complaints(data.load()), b)), "labels,", f"${b.spent:.2f}")
    elif a.do == "repeat":
        repeat(a.budget)
    elif a.do == "run":
        run(data.load(), "Paytm", a.budget, not a.no_ai)
    elif a.do == "csv":
        run(data.read_export(a.file, a.app), a.app, a.budget, not a.no_ai, OWN)
    elif a.do == "time":
        shutil.copyfile(a.file, hours.SESSION)
        result = hours.load(labels())
        save("hours.json", result)
        print({k: v for k, v in result.items() if k != "differences"})
    else:
        site.build()


if __name__ == "__main__":
    main()
