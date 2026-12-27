"""What the agent may look at. Every answer is computed from the reviews and recorded as a numbered fact.

The draft refers to facts by number and never writes a figure itself, so a figure in the PRD always has a source.
"""
import re

import pandas as pd

from .data import THEMES
from .rank import weekly

RUPEES = re.compile(r"(?:₹|\brs\.?|\binr|\brupees?)\s*([\d,]+)|([\d,]+)\s*(?:/-|₹|rs\b|rupees?|rupay|rupaye)", re.I)
WAITED = re.compile(r"\b(\d{1,3}|one|two|three|four|five|six|seven|ten)\s*(?:\+\s*)?(day|din|week|hafte|month|mahine|mahina|hour|hr|ghante)s?\b", re.I)
NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}
DAYS = {"day": 1, "din": 1, "week": 7, "hafte": 7, "month": 30, "mahine": 30, "mahina": 30, "hour": 1 / 24, "hr": 1 / 24, "ghante": 1 / 24}


def rupees(text: str) -> float | None:
    found = [float(x) for m in RUPEES.finditer(text) if (x := (m[1] or m[2]).replace(",", "")) and x.isdigit()]
    return max((x for x in found if 1 <= x <= 1_000_000), default=None)


def days(text: str) -> float | None:
    found = [(NUMBER.get(m[1].lower()) or int(m[1])) * DAYS[m[2].lower()] for m in WAITED.finditer(text)
             if m[1].lower() in NUMBER or m[1].isdigit()]
    return max((x for x in found if 0 < x <= 365), default=None)


class Evidence:
    def __init__(self, reviews: pd.DataFrame, complaints: pd.DataFrame, ranking: pd.DataFrame, app: str):
        self.reviews, self.app, self.ranking = reviews, app, ranking
        self.complaints = complaints
        self.mine = complaints[complaints.app == app]
        self.facts: dict[str, dict] = {}
        self.quotes: dict[str, dict] = {}
        self.seen: dict[tuple, str] = {}

    def fact(self, value: str, means: str) -> str:
        """Records a figure and returns the line that the model reads."""
        if (value, means) not in self.seen:
            self.seen[value, means] = f"F{len(self.facts) + 1}"
            self.facts[self.seen[value, means]] = {"value": value, "means": means}
        return f"{self.seen[value, means]} = {value}: {means}"

    # -- what the model can ask for ------------------------------------------------------------------------------

    def overview(self) -> str:
        r = self.reviews[self.reviews.app == self.app]
        lines = [self.fact(f"{len(r):,}", f"{self.app} reviews read, {r['at'].min():%d %b %Y} to {r['at'].max():%d %b %Y}"),
                 self.fact(f"{len(self.mine):,}", f"of them have 1 to 3 stars and at least five words ('complaints')")]
        for i, t in self.ranking.iterrows():
            lines.append(self.fact(_pct(t.share), f"share of complaints with a named problem that are about '{t['name']}' "
                                                  f"[{t.theme}], priority rank {i + 1}, 95% interval {_pct(t.low)} to {_pct(t.high)}"))
        return "\n".join(lines)

    def rivals(self, theme: str) -> str:
        t = self.ranking.set_index("theme").loc[theme]
        if "share_PhonePe" not in t:
            return "there are no reviews of a rival to compare with"
        return self.fact(_pct(t["share_PhonePe"]), f"share of PhonePe's complaints with a named problem that are about "
                                                   f"'{t['name']}' (10 to 18 Nov 2021, a smaller sample)")

    def trend(self, theme: str) -> str:
        w = weekly(self.reviews, self.complaints, self.app)[theme]
        top, usual = w.idxmax(), w.median()
        name = THEMES[theme]["name"]
        return "\n".join([self.fact(f"{usual:.0f}", f"'{name}' complaints per 1,000 reviews in a usual week (median)"),
                          self.fact(f"{w.max():.0f}", f"'{name}' complaints per 1,000 reviews in the worst week, starting {top:%d %b %Y}"),
                          "weekly: " + ", ".join(f"{d:%d %b} {v:.0f}" for d, v in w.items())])

    def money(self, theme: str) -> str:
        d = self.mine[self.mine.theme == theme].text.map(rupees).dropna()
        if len(d) < 30:
            return "too few reviews of this theme name an amount"
        return "\n".join([self.fact(f"{len(d):,}", f"'{THEMES[theme]['name']}' reviews that name an amount in rupees"),
                          self.fact(f"₹{d.median():,.0f}", "median amount they name (as people write it, not checked)")])

    def waiting(self, theme: str) -> str:
        d = self.mine[self.mine.theme == theme].text.map(days).dropna()
        if len(d) < 30:
            return "too few reviews of this theme name a waiting time"
        return "\n".join([self.fact(f"{len(d):,}", f"'{THEMES[theme]['name']}' reviews that name a length of time"),
                          self.fact(_days(d.median()), "median length of time they name"),
                          self.fact(_pct((d >= 7).mean()), "of those that name a length of time say a week or longer")])

    def replies(self, theme: str) -> str:
        d = self.mine[self.mine.theme == theme]
        hours, answered = d.reply_hours[d.reply_hours >= 0], d[d.reply_hours.notna()]
        lines = [self.fact(_pct(len(answered) / max(len(d), 1)), f"of '{THEMES[theme]['name']}' reviews got a public reply from {self.app}")]
        if len(hours) >= 30:
            lines += [self.fact(_wait(hours.median()), "median time until that reply"),
                      self.fact(_pct((answered.reply_reused > 100).mean()), "of those replies open with the same sentence as at least a hundred other replies")]
        return "\n".join(lines)

    def search(self, theme: str, words: str) -> str:
        """Counts the reviews of a theme that contain any of the words. Words are separated by commas."""
        parts = [re.escape(w.strip()) for w in words.split(",") if w.strip()]
        if not parts:
            return "no words given"
        d = self.mine[self.mine.theme == theme]
        hit = d[d.text.str.contains("|".join(parts), case=False)]
        return self.fact(_pct(len(hit) / max(len(d), 1)), f"of '{THEMES[theme]['name']}' reviews contain any of: {words}")

    def read(self, theme: str, words: str = "") -> str:
        """Ten reviews to read and quote: the ones that other people voted helpful, then the longest."""
        d = self.mine[(self.mine.theme == theme) & self.mine.text.str.len().between(40, 320)]
        parts = [re.escape(w.strip()) for w in words.split(",") if w.strip()]
        if parts:
            d = d[d.text.str.contains("|".join(parts), case=False)]
        lines = []
        for r in d.sort_values(["votes", "stars"], ascending=[False, True]).head(10).itertuples():
            q = next((k for k, v in self.quotes.items() if v["id"] == r.id), None) or f"Q{len(self.quotes) + 1}"
            self.quotes[q] = {"id": r.id, "text": r.text, "stars": int(r.stars), "at": f"{r.at:%d %b %Y}"}
            lines.append(f'{q} ({r.stars} stars, {r.votes} votes): "{r.text}"')
        return "\n".join(lines) or "nothing found"


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%" if x >= 0.095 else f"{100 * x:.1f}%"


def _wait(hours: float) -> str:
    return f"{hours:.0f} hours" if hours >= 2 else f"{max(hours * 60, 1):.0f} minutes"


def _days(x: float) -> str:
    return f"{x:.0f} days" if x >= 1.5 else ("1 day" if x >= 1 else f"{x * 24:.0f} hours")
