// The same formula as reviewagent/rank.py; tests/test_site.py compares the two.
export const score = (t, harm = t.harm) => 100 * t.share * harm * (1 + t.leaving) * t.gap;
export const ranked = (themes, by, harm = {}) =>
  [...themes].map((t) => ({ ...t, value: by === "share" ? 100 * t.share : score(t, harm[t.theme] ?? t.harm) })).sort((a, b) => b.value - a.value);
