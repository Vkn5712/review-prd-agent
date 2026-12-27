import json

import numpy as np
import pandas as pd
import pytest

from reviewagent import agent, data, hours, llm, model, rank
from reviewagent.evidence import Evidence, days, rupees

THEMES = list(data.THEMES)


def test_contact_details_are_masked():
    text = data.mask("call +91 98765 43210 or a.b@mail.com, pay ravi@ybl, order 20211118123456, see https://x.in/1 , paid 1500")
    assert text == "call [number] or [email], pay [upi id], order [number], see [link] , paid 1500"


def test_no_long_number_or_address_is_in_the_published_files():
    for name in ("data/labels.csv", "out/investigation.json"):
        if name.endswith(".csv"):
            text = "\n".join(pd.read_csv(data.ROOT / name, keep_default_na=False).text)
        else:
            text = "\n".join(q["text"] for q in json.loads((data.ROOT / name).read_text(encoding="utf-8"))["quotes"].values())
        for pattern, label in data.MASKS:
            found = [m[0] for m in pattern.finditer(text) if not m[0].isspace()]
            assert not found, (name, label, found[:3])


@pytest.mark.parametrize("text, value", [("Rs 1,376/- gone", 1376), ("lost ₹80 and 200 rs", 200), ("5000 rupees", 5000), ("since 10 days", None), ("10k", None)])
def test_rupees(text, value):
    assert rupees(text) == value


@pytest.mark.parametrize("text, value", [("waiting 3 days", 3), ("one week", 7), ("6 months!", 180), ("24 hours", 1), ("10 din se", 10), ("rs 500", None)])
def test_days(text, value):
    assert days(text) == value


def test_play_console_export(tmp_path):
    f = tmp_path / "reviews.csv"
    pd.DataFrame({"Package Name": ["a"], "App Version Name": ["1.2"], "Review Submit Date and Time": ["2026-11-02T10:00:00Z"], "Star Rating": [1],
                  "Review Text": ["payment failed, call me on 9876543210"], "Review Link": ["http://play.google.com/x"]}).to_csv(f, index=False, encoding="utf-16")
    r = data.read_export(f, "Mine")
    assert list(r.text) == ["payment failed, call me on [number]"] and r.app[0] == "Mine" and r["at"][0].year == 2026
    assert len(data.complaints(r)) == 1


def test_corrected_shares_find_the_truth_that_the_small_model_misses():
    """A model that calls half of all 'support' complaints 'none' would halve its share. The correction undoes that."""
    rng, inside, raw = np.random.default_rng(0), 0, []
    for _ in range(200):
        true = pd.Series(rng.choice(["support", "none"], 5000, p=[0.3, 0.7]))
        said = true.where(~((true == "support") & (rng.random(5000) < 0.5)), "none")
        pick = rng.choice(5000, 400, replace=False)
        s = model.shares(said, true.iloc[pick].reset_index(drop=True), said.iloc[pick].reset_index(drop=True))["support"]
        inside += s["low"] <= (true == "support").mean() <= s["high"]
        raw.append((said == "support").mean())
    assert np.mean(raw) < 0.17                # what counting the model's answers would give, for a truth of 0.30
    assert inside / 200 > 0.90


def test_harm_and_reach_both_count():
    assert rank.score(0.2, 1, 0, 1) < rank.score(0.1, 3, 0, 1) < rank.score(0.2, 3, 0, 1)
    assert rank.gap(0.5, 0.0) == 2.0 and rank.gap(0.0, 0.5) == 0.5 and rank.gap(0.1, 0.1) == 1


def small_world():
    n = 400
    rng = np.random.default_rng(3)
    reviews = pd.DataFrame({"id": [f"r{i}" for i in range(n)], "app": ["Paytm"] * 300 + ["PhonePe"] * 100,
                            "at": pd.Timestamp("2021-08-02") + pd.to_timedelta(rng.integers(0, 28, n), "D"), "stars": 1, "version": "", "votes": 0,
                            "reply_hours": 0.1, "reply_reused": 150, "text": [f"money debited rs {100 + i} waiting {1 + i % 9} days please refund it" for i in range(n)]})
    complaints = reviews.assign(theme=rng.choice(["money_stuck", "rewards", "support"], n, p=[0.6, 0.2, 0.2]))
    labels = complaints.assign(predicted=complaints.theme)
    return reviews, complaints, rank.rank(complaints, labels)


GOOD = {"title": "Money arrives", "problem": "People wait.", "goal": "Nobody waits.", "not_doing": ["Rewards."], "open_questions": ["Why?"],
        "evidence": ["[[F1]] and [[F2]]", "[[F3]]", "[[Q1]]"], "requirements": [{"priority": "Must", "text": "The person sees a date."}],
        "metrics": [{"kind": "Main", "name": "Late payments", "target": "halve in 6 months"}]}


@pytest.fixture
def evidence():
    reviews, complaints, ranking = small_world()
    e = Evidence(reviews, complaints, ranking, "Paytm")
    e.overview(), e.read("money_stuck")
    return e


def test_every_tool_answers_with_recorded_facts(evidence):
    for tool in agent.TOOLS:
        args = ("money_stuck", "refund") if tool in ("search", "read") else ("money_stuck",)
        assert getattr(evidence, tool)(*args)
    assert "100%" in evidence.search("money_stuck", "refund") and "0.0%" in evidence.search("money_stuck", "zebra")
    assert evidence.search("money_stuck", "a.b(") and evidence.read("money_stuck", "zebra") == "nothing found"
    assert evidence.search("money_stuck", "refund").split(" = ")[0] == evidence.search("money_stuck", "refund").split(" = ")[0]


def test_a_sound_draft_passes(evidence):
    assert agent.check(GOOD, evidence) == []


@pytest.mark.parametrize("change, problem", [
    ({"problem": "About 40% of people wait."}, "without a source"),
    ({"goal": "See [[F99]]."}, "F99 does not exist"),
    ({"evidence": ["[[F1]]", "[[F2]]", "[[F3]]"]}, "no quote"),
    ({"evidence": ["[[Q1]]"]}, "fewer than three facts"),
    ({"metrics": [{"kind": "Must not get worse", "name": "x", "target": "y"}]}, "no main metric"),
    ({"metrics": [{"kind": "Main", "name": "x", "target": "below [[F77]]"}]}, "F77 does not exist"),
    ({"goal": "word " * 600}, "words long"),
])
def test_unsound_drafts_are_sent_back(evidence, change, problem):
    assert problem in " ".join(agent.check(GOOD | change, evidence))


def test_the_writer_gets_the_problems_and_tries_again(evidence, monkeypatch):
    prompts, drafts = [], [GOOD | {"problem": "40% wait."}, GOOD, GOOD]
    claims = ["people pay twice", ""]

    def fake(system, prompt, schema, budget, effort="medium"):
        if schema is agent.SUPPORT_SCHEMA:
            return {"sentences": [{"n": 1, "sources": [], "not_in_sources": claims.pop(0)}]}
        prompts.append(prompt)
        return drafts.pop(0)
    monkeypatch.setattr(agent, "ask", fake)
    draft, rounds = agent.write(evidence, "seen", llm.Budget(1))
    assert draft == GOOD and len(rounds) == 2
    assert "without a source" in prompts[1] and 'no source says "people pay twice"' in prompts[2]


def test_the_agent_stops_after_its_last_step(evidence, monkeypatch):
    monkeypatch.setattr(agent, "ask", lambda *a, **k: {"why": "curious", "action": "trend", "theme": "rewards", "words": ""})
    _, steps = agent.investigate(evidence, "money_stuck", llm.Budget(1))
    assert len(steps) == agent.MAX_STEPS


def test_situations_must_cover_every_review(evidence, monkeypatch):
    monkeypatch.setattr(agent, "ask", lambda *a, **k: {"situations": [{"key": "a", "name": "A"}], "reviews": [{"n": 1, "key": "a"}]})
    with pytest.raises(RuntimeError, match="exactly once"):
        agent.causes(evidence, "money_stuck", llm.Budget(1))


def test_the_version_without_ai_has_facts_and_admits_its_gaps(evidence):
    d = agent.without_ai(evidence, "money_stuck")
    assert "TO DO" in d["goal"] and agent.check(d, evidence) == []


def test_budget_stops_a_run():
    b = llm.Budget(0.5)
    b.spent = 0.5
    with pytest.raises(RuntimeError, match="budget"):
        b.room()


def test_sdk_call_has_the_documented_shape(monkeypatch):
    import anthropic
    sent = {}

    class Reply:
        stop_reason, usage = "end_turn", type("U", (), {"input_tokens": 1000, "output_tokens": 100})
        content = [type("B", (), {"type": "thinking"}), type("B", (), {"type": "text", "text": '{"a": 1}'})]

    class Client:
        class beta:
            class messages:
                create = staticmethod(lambda **k: sent.update(k) or Reply)
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    answer, usd = llm._sdk("s", "p", {"type": "object"}, "low", 1)
    assert answer == {"a": 1} and usd == pytest.approx(0.006)
    assert sent["output_config"]["format"]["schema"] == {"type": "object"} and sent["fallbacks"] == "default"
    Reply.stop_reason = "refusal"
    with pytest.raises(RuntimeError, match="refusal"):
        llm._sdk("s", "p", {}, "low", 1)


def session(labels, seconds, wrong=0):
    themes = [("none" if t != "none" else "other") if i < wrong else t for i, t in enumerate(labels.theme)]
    return {"tags": [{"id": i, "theme": t, "seconds": seconds} for i, t in zip(labels.id, themes)], "review_seconds": 360, "date": "2026-12-27"}


def test_hours_are_worked_out_from_the_clock():
    labels = pd.DataFrame({"id": [f"r{i}" for i in range(60)], "theme": ["kyc", "fees", "none"] * 20, "text": "x", "predicted": "kyc"})
    h = hours.measured(session(labels, 12, wrong=6), labels)
    assert h["manual_hours"] == pytest.approx(385 * 12 / 3600, abs=0.01) and h["checking_hours"] == 0.1
    assert h["saved_hours"] == pytest.approx(1.18, abs=0.01) and h["agreement"] == 0.9 and len(h["differences"]) == 6
    assert hours.measured(session(labels, 4000), labels)["seconds_per_review"] == 90       # a break is not reading
    with pytest.raises(ValueError, match="too few"):
        hours.measured(session(labels.head(10), 12), labels)


def test_the_published_draft_still_passes_its_checks():
    found = json.loads((data.ROOT / "out/investigation.json").read_text(encoding="utf-8"))
    e = Evidence.__new__(Evidence)
    e.facts, e.quotes = found["facts"], found["quotes"]
    assert agent.check(json.loads((data.ROOT / "out/prd.json").read_text(encoding="utf-8")), e) == []


def test_replies_dated_before_an_edited_review_do_not_count_as_speed(tmp_path):
    f = tmp_path / "r.csv"
    pd.DataFrame({"reviewId": list("abc"), "score": 1, "content": "money is gone please help me", "reviewCreatedVersion": "1", "thumbsUpCount": 0,
                  "at": "2021-08-02 10:00:00", "repliedAt": ["2021-08-02 10:30:00", "2021-08-01 10:00:00", None],
                  "replyContent": ["Hi Asha, please raise a ticket", "Hi! Please raise a ticket", None]}).to_csv(f, index=False)
    r = data.read_export(f, "Paytm")
    assert list(r.reply_hours[:2]) == [0.5, -24] and np.isnan(r.reply_hours[2]) and list(r.reply_reused[:2]) == [2, 2]


def test_your_own_app_can_be_ranked_without_ai(tmp_path, monkeypatch):
    from reviewagent import __main__ as cli
    f, texts = tmp_path / "own.csv", pd.read_csv(data.ROOT / "data/labels.csv", keep_default_na=False).text[:400]
    pd.DataFrame({"Review Submit Date and Time": pd.date_range("2026-10-05", periods=400, freq="2h").strftime("%Y-%m-%dT%H:%M:%SZ"), "Star Rating": 1,
                  "App Version Name": "1", "Review Text": texts, "Review Link": ""}).to_csv(f, index=False, encoding="utf-16")
    cli.run(data.read_export(f, "Mine"), "Mine", 0, False, tmp_path / "out")
    ranking = json.loads((tmp_path / "out/ranking.json").read_text(encoding="utf-8"))["themes"]
    assert len(ranking) == len(data.SPECIFIC) and all(t["gap"] == 1 for t in ranking)
    assert "Draft PRD for Mine" in (tmp_path / "out/PRD.md").read_text(encoding="utf-8")


def test_a_cached_answer_is_free_but_still_reports_its_cost(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE", tmp_path)
    monkeypatch.setenv("REVIEW_AGENT_BACKEND", "sdk")
    monkeypatch.setattr(llm, "_sdk", lambda *a: ({"x": 1}, 0.2))
    first, again = llm.Budget(1), llm.Budget(1)
    assert llm.ask("s", "p", {}, first) == llm.ask("s", "p", {}, again) == {"x": 1}
    assert (first.spent, again.spent) == (0.2, 0) and first.usd == again.usd == 0.2 and again.calls == 1


def test_an_estimate_is_never_logged_as_timed(tmp_path):
    e = hours.estimated(pd.DataFrame({"text": ["word " * 238]}))
    assert e["seconds_per_review"] == 61.6 and e["saved_hours"] == pytest.approx(385 * 61.63 / 3600 - 1 / 6, abs=0.01)
    run = {"complaints": 1, "machine_minutes": 1, "usd": 1, "estimate": e}
    hours.log(run, None, tmp_path / "h.csv"), hours.log(run, e | {"saved_hours": 2}, tmp_path / "h.csv")
    assert list(pd.read_csv(tmp_path / "h.csv").basis) == ["estimate", "timed"]
