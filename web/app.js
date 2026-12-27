import { drawPrd, el } from "./prd.js";
import { ranked } from "./rank.js";

const D = JSON.parse(document.getElementById("data").textContent);
const $ = (id) => document.getElementById(id);
const { run, ranking, quality, hours } = D;
const themes = ranking.themes, name = Object.fromEntries(themes.map((t) => [t.theme, t.name]));
const pct = (x) => `${(100 * x).toFixed(x < 0.095 ? 1 : 0)}%`;
const n = (x) => x.toLocaleString("en-IN");

$("title").textContent = `${n(run.complaints)} complaints, one page`;
$("lead").textContent = `An agent read what ${run.app} users wrote on Google Play from ${run.from} to ${run.to}, sorted the complaints, ranked them, and drafted this product requirements document.`;

drawPrd($("prd"), D, (f) => $("source").replaceChildren(el("b", { textContent: f.value }), el("p", { textContent: f.means })));

// Ranking, with the one judgement in it open to the reader
const common = ranked(themes, "share")[0], first = ranked(themes, "score")[0];
$("rank-p").textContent = `“${common.name}” comes up most, but “${first.name}” ranks first, because missing money hurts more than a missing reward. ` +
  `How much each problem hurts is a judgement: 3 for missing money, 2 for being unable to use the app, 1 for annoyance. Change it and see what happens.`;
let by = "score", harm = {};
function drawBars() {
  const rows = ranked(themes, by, harm), max = rows[0].value;
  const focus = document.activeElement?.dataset?.theme;
  $("bars").replaceChildren(...rows.map((t) => {
    const pick = el("select", {}, ...[0, 1, 2, 3].map((v) => el("option", { value: v, textContent: v, selected: v === (harm[t.theme] ?? t.harm) })));
    pick.dataset.theme = t.theme;
    pick.setAttribute("aria-label", `Harm of: ${t.name}`);
    pick.onchange = () => { harm[t.theme] = Number(pick.value); by = "score"; drawBars(); };
    const bar = el("div", { className: "bar" });
    bar.style.width = `${Math.max(78 * t.value / (max || 1), 0)}%`;
    const li = el("li", { title: `${pct(t.share)} of complaints that name a problem (${pct(t.low)} to ${pct(t.high)}); ${pct(t.share_PhonePe)} at PhonePe` },
      el("span", { textContent: t.name }),
      el("div", { className: "plot" }, bar, el("span", { className: "value", textContent: by === "share" ? pct(t.share) : t.value.toFixed(0) })),
      el("label", {}, "Harm", pick));
    li.classList.toggle("top", t.theme === first.theme);
    return li;
  }));
  document.querySelectorAll("[data-by]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.by === by)));
  if (focus) $("bars").querySelector(`[data-theme="${focus}"]`).focus();
  $("reset").hidden = !Object.keys(harm).length;
  const s = ranking.sensitivity[first.theme];
  $("verdict").textContent = Object.keys(harm).length
    ? `With your judgement, “${ranked(themes, "score", harm)[0].name}” comes first.`
    : `Priority is reach × harm, raised when people say they are leaving and when PhonePe has less of the same problem. With all of these redrawn at random 5,000 times, “${first.name}” stayed first in ${pct(s.first)} and in the top three in ${pct(s.top3)}.`;
}
document.querySelectorAll("[data-by]").forEach((b) => { b.onclick = () => { by = b.dataset.by; drawBars(); }; });
$("reset").onclick = () => { harm = {}; drawBars(); document.querySelector('[data-by="score"]').focus(); };
drawBars();
$("table").append(
  el("thead", {}, el("tr", {}, ...["Problem", "Share", "95% interval", "PhonePe", "Harm", "Talk of leaving", "Priority"].map((h) => el("th", { textContent: h, scope: "col" })))),
  el("tbody", {}, ...themes.map((t) => el("tr", {}, ...[t.name, pct(t.share), `${pct(t.low)} to ${pct(t.high)}`, pct(t.share_PhonePe), t.harm, pct(t.leaving), t.score.toFixed(0)].map((v) => el("td", { textContent: v }))))));

// Two lines: the first by priority and the first by count
{
  const pair = [[first.theme, "--one"], [common.theme, "--two"]], days = ranking.weeks.map((w) => new Date(`${w}T00:00Z`));
  const day = (d) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
  const peak = (t) => { const v = ranking.weekly[t], i = v.indexOf(Math.max(...v)); return { i, v: v[i], usual: [...v].sort((a, b) => a - b)[Math.floor(v.length / 2)] }; };
  const [a, b] = pair.map(([t]) => peak(t));
  $("week-p").textContent = `In the week of ${day(days[a.i])}, reviews about missing money rose to ${a.v.toFixed(0)} per 1,000, against ${a.usual.toFixed(0)} in a usual week. A week later rewards jumped to ${b.v.toFixed(0)}, against ${b.usual.toFixed(0)}. Reviews do not say what caused it. A product manager would now ask what was released, and check it against payment data.`;
  const small = innerWidth < 700, W = small ? 380 : 1000, H = small ? 300 : 340, L = 34, R = small ? 12 : 180, T = 26, B = 34, top = 35;
  const x = (i) => L + (i * (W - L - R)) / (days.length - 1), y = (v) => H - B - (v * (H - T - B)) / top;
  const S = (tag, at, text) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in at) e.setAttribute(k, at[k]); if (text != null) e.textContent = text; return e; };
  const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": $("week-p").textContent });
  for (const v of [0, 10, 20, 30]) svg.append(S("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)" }), S("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, v));
  days.forEach((d, i) => { if (i % (small ? 5 : 2) === 0) svg.append(S("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, day(d))); });
  svg.append(S("text", { x: L, y: 12 }, "Complaints per 1,000 reviews"));
  const short = { money_stuck: "Money missing", rewards: "Rewards" };
  for (const [t, c] of pair) {
    const v = ranking.weekly[t], e = v.length - 1;
    svg.append(S("polyline", { points: v.map((q, i) => `${x(i)},${y(q)}`).join(" "), fill: "none", stroke: `var(${c})`, "stroke-width": 2.5, "stroke-linejoin": "round" }));
    if (!small) svg.append(S("circle", { cx: x(e), cy: y(v[e]), r: 4, fill: `var(${c})` }), S("text", { x: x(e) + 12, y: y(v[e]) + (v[e] >= ranking.weekly[pair.find((p) => p[0] !== t)[0]][e] ? -1 : 9), class: "name" }, short[t] ?? name[t]));
  }
  const hair = S("line", { y1: T, y2: H - B, stroke: "var(--soft)", visibility: "hidden" }), tip = el("div", { className: "tip", hidden: true }), box = $("weeks");
  svg.append(hair);
  const key = (t, c) => { const i = el("i"); i.style.background = `var(${c})`; return el("span", { style: "margin-right:18px" }, i, short[t] ?? name[t]); };
  const legend = el("p", { className: "small" }, ...pair.map(([t, c]) => { const k = key(t, c); k.firstChild.style.cssText += ";display:inline-block;width:16px;height:3px;margin-right:6px;vertical-align:middle"; return k; }));
  box.append(legend, svg, tip);
  svg.onpointermove = (ev) => {
    const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(days.length - 1, Math.round(((ev.clientX - r.left) * W / r.width - L) / ((W - L - R) / (days.length - 1)))));
    hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i)); hair.setAttribute("visibility", "visible");
    tip.replaceChildren(`Week of ${day(days[i])}`, ...pair.flatMap(([t, c]) => { const k = el("i"); k.style.background = `var(${c})`; return [el("br"), k, el("strong", { textContent: ranking.weekly[t][i].toFixed(1) }), ` ${short[t] ?? name[t]}`]; }));
    tip.hidden = false;
    const at = svg.offsetLeft + x(i) * r.width / W;
    tip.style.left = `${at + 14 + tip.offsetWidth > box.clientWidth ? at - 14 - tip.offsetWidth : at + 14}px`;
    tip.style.top = `${svg.offsetTop + 30}px`;
  };
  svg.onpointerleave = () => { tip.hidden = true; hair.setAttribute("visibility", "hidden"); };
}

const TOOL = { read: "Read ten reviews", search: "Counted words", waiting: "Checked how long people wait", money: "Checked how much money", trend: "Looked at the weeks", rivals: "Compared with PhonePe", replies: "Checked the company's replies", write: "Decided to write" };
$("steps").append(...D.steps.map((s) => el("li", {}, el("strong", { textContent: TOOL[s.action] + (s.words ? ` (${s.words})` : "") }), el("br"), el("span", { className: "soft", textContent: s.why }))));

const q = quality.small_model, back = run.rounds.length;
$("trust").append(
  el("p", {}, el("strong", { textContent: "Figures: " }), "none can be invented, because code fills them in."),
  el("p", {}, el("strong", { textContent: "Claims: " }), "a second pass looks for a source for each sentence about what happened. " +
    (back ? `It sent this draft back ${back === 1 ? "once" : `${back} times`}.` : "It found nothing to send back this time.")),
  el("p", {}, el("strong", { textContent: "Sorting: " }), `Claude sorted ${n(q.reviews)} random reviews. Asked again in another order, it agreed with itself ${pct(quality.claude_with_itself.agreement)} of the time. ` +
    `A small free model learned from those and sorted the rest. It agrees with Claude only ${pct(q.agreement)} of the time, so shares are corrected with the random sample.`),
  el("p", {}, el("strong", { textContent: "Against a person: " }), hours
    ? `on ${hours.tagged} reviews tagged blind, person and agent chose the same theme ${pct(hours.agreement)} of the time (95% interval ${pct(hours.agreement_low)} to ${pct(hours.agreement_high)}).`
    : "not measured yet. The timed session below will show it."));

if (hours) {
  $("hours").append(el("div", { className: "figures" },
    ...[[`${hours.manual_hours.toFixed(1)} h`, `by hand: tagging 385 reviews at ${hours.seconds_per_review} seconds each, measured on ${hours.tagged}`],
      [`${(hours.checking_hours * 60).toFixed(0)} min`, "with the agent: a person reads and corrects the draft"],
      [`${hours.saved_hours.toFixed(1)} h`, "saved per report"]].map(([v, t]) => el("div", {}, el("b", { textContent: v }), t))),
    el("p", { className: "soft", textContent: "Timed with one person. Writing the document by hand would come on top and is not counted." }));
} else {
  const e = run.estimate, min = (h) => `${Math.round(60 * h)} min`;
  $("hours").append(
    el("p", {}, el("strong", { textContent: "An estimate. Nobody has been timed yet." })),
    el("div", { className: "figures" }, ...[[min(e.manual_hours), `by hand: tagging 385 random reviews at ${e.seconds_per_review} seconds each`],
      [min(e.checking_hours), "with the agent: a person checks the draft (my assumption)"], [min(e.saved_hours), "saved per report"]]
      .map(([v, t]) => el("div", {}, el("b", { textContent: v }), t))),
    el("p", { textContent: `The pace comes from published speeds: ${e.words_per_review} words read at 238 a minute, one decision and one key press. Choosing among 13 themes probably takes longer. Counting, ranking and writing by hand are not included.` }),
    el("p", { textContent: `The agent's own side is measured: ${run.machine_minutes} minutes and $${run.usd.toFixed(2)} of Claude at list prices. The timed session replaces the estimate with a person's real pace, and shows how often they agree with the agent.` }));
}
$("hours").append(el("a", { className: "button main", href: "time.html", textContent: hours ? "Try the timed session" : "Start the timed session" }));
