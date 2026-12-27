"""One way to ask Claude for JSON, over the official SDK, or over the Claude Code CLI for people who only have that.

Every answer is cached under out/cache by its exact input, so a rerun costs nothing and gives the same result. Its cost
and time are kept with it, so that a rerun still reports what the work takes from scratch.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .data import ROOT

MODEL = os.environ.get("REVIEW_AGENT_MODEL", "claude-opus-5-6")
USD_PER_MTOK = {"claude-opus-5-6": (4.0, 20.0)}
CACHE = ROOT / "out" / "cache"


class Unavailable(RuntimeError):
    """No way to reach Claude. Everything except the written draft still works."""


class Budget:
    """Stops before a run costs more than agreed. Costs are at API list prices."""

    def __init__(self, usd: float):
        self.limit, self.spent = usd, 0.0                      # this time
        self.calls, self.usd, self.cached = 0, 0.0, 0.0        # from scratch: `cached` is the seconds that the cache saved

    def add(self, saved: dict) -> dict:
        self.calls, self.usd = self.calls + 1, self.usd + saved["usd"]
        return saved["answer"]

    def room(self) -> float:
        left = self.limit - self.spent
        if left <= 0:
            raise RuntimeError(f"stopped: this run reached its budget of ${self.limit:.2f}")
        return left


def backend() -> str:
    chosen = os.environ.get("REVIEW_AGENT_BACKEND")
    if chosen:
        return chosen
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or _profile():
        return "sdk"
    return "cli" if shutil.which("claude") else "none"


def _profile() -> bool:
    return bool(os.environ.get("ANTHROPIC_PROFILE")) or (Path.home() / ".config" / "anthropic").exists()


def ask(system: str, prompt: str, schema: dict, budget: Budget, effort: str = "medium") -> dict:
    kind = backend()
    key = hashlib.sha256(json.dumps([MODEL, effort, system, prompt, schema], sort_keys=True).encode()).hexdigest()[:24]
    saved = CACHE / f"{key}.json"
    if saved.exists():
        old = json.loads(saved.read_text(encoding="utf-8"))
        budget.cached += old["seconds"]
        return budget.add(old)
    if kind == "none":
        raise Unavailable("no Claude credentials found")
    room, start = budget.room(), time.perf_counter()
    answer, usd = (_sdk if kind == "sdk" else _cli)(system, prompt, schema, effort, room)
    budget.spent += usd
    new = {"usd": usd, "seconds": round(time.perf_counter() - start, 1), "answer": answer}
    CACHE.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
    return budget.add(new)


def _sdk(system, prompt, schema, effort, room):
    import anthropic
    client = anthropic.Anthropic()
    for attempt in (1, 2):
        r = client.beta.messages.create(
            model=MODEL, max_tokens=16000, system=system, messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        if r.stop_reason != "schema_enforcement_failed" or attempt == 2:
            break
    if r.stop_reason != "end_turn":
        raise RuntimeError(f"no usable answer: {r.stop_reason}")
    into, out = USD_PER_MTOK.get(MODEL, (0, 0))
    text = next(b.text for b in reversed(r.content) if b.type == "text")
    return json.loads(text), (r.usage.input_tokens * into + r.usage.output_tokens * out) / 1e6


def _cli(system, prompt, schema, effort, room):
    # Started bare on purpose. Without these flags the CLI loads every connector and skill of its owner, which
    # made a one-word question cost 300,000 tokens when this was built.
    cmd = [shutil.which("claude"), "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence", "--model", MODEL,
           "--effort", effort, "--max-budget-usd", f"{room:.2f}", "--system-prompt", system, "--json-schema", json.dumps(schema)]
    with tempfile.TemporaryDirectory() as empty:
        done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=empty, timeout=600)
    try:
        r = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"the Claude CLI failed: {(done.stderr or done.stdout)[:300]}") from None
    if r.get("is_error") or not isinstance(r.get("structured_output"), dict):
        raise RuntimeError(f"no usable answer: {r.get('subtype')} {str(r.get('result'))[:200]}")
    return r["structured_output"], float(r.get("total_cost_usd") or 0)
