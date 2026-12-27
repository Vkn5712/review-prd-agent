import { drawPrd, el } from "./prd.js";

const D = JSON.parse(document.getElementById("data").textContent);
const $ = (id) => document.getElementById(id);
const KEYS = "1234567890qwe", KEY = "review-prd-agent-session", CAP = 90;
const fresh = () => ({ tags: [], partial: 0, review_seconds: 0, notes: "", done: false });
let s = fresh(), since = null, shown = "intro";
try { s = { ...fresh(), ...JSON.parse(localStorage.getItem(KEY)) }; } catch { /* start fresh */ }
const store = () => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* private window: the session still works */ } };

// The clock runs only while a task is on screen and the tab is visible.
const running = () => (shown === "tagging" || shown === "checking") && !document.hidden && !$("pause").dataset.on;
function tick() {
  const now = performance.now();
  if (since !== null) s[shown === "checking" ? "review_seconds" : "partial"] += (now - since) / 1000;
  since = running() ? now : null;
}
setInterval(() => { tick(); store(); }, 1000);
document.addEventListener("visibilitychange", tick);

function show(id) {
  tick();
  shown = id;
  for (const x of ["intro", "tagging", "checking", "result"]) $(x).hidden = x !== id;
  since = running() ? performance.now() : null;
}

const buttons = Object.entries(D.themes).map(([k, t], i) => {
  const b = el("button", { type: "button", title: t.means }, el("kbd", { textContent: KEYS[i] }), t.name);
  b.onclick = () => tag(k);
  return b;
});
$("themes").append(...buttons);

function draw() {
  const i = s.tags.length;
  if (i === D.reviews.length) return s.done ? result() : check();
  if (shown !== "tagging") show("tagging");
  $("count").textContent = `Review ${i + 1} of ${D.reviews.length}`;
  $("bar").value = i;
  $("stars").textContent = `${D.reviews[i].stars} ${D.reviews[i].stars === 1 ? "star" : "stars"}`;
  $("text").textContent = D.reviews[i].text;
  $("back").disabled = !i;
}
function tag(theme) {
  if (shown !== "tagging" || $("pause").dataset.on) return;
  tick();
  s.tags.push({ id: D.reviews[s.tags.length].id, theme, seconds: Math.round(s.partial * 10) / 10 });
  s.partial = 0;
  store();
  draw();
}
$("back").onclick = () => { tick(); s.partial += s.tags.pop().seconds; store(); draw(); };   // time spent on it still counts
function pause(on) {
  tick();
  if (on) $("pause").dataset.on = "1"; else delete $("pause").dataset.on;
  $("pause").textContent = on ? "Carry on" : "Pause";
  $("text").style.visibility = on ? "hidden" : "";
  buttons.forEach((b) => { b.disabled = on; });
  since = running() ? performance.now() : null;
}
$("pause").onclick = () => pause(!$("pause").dataset.on);
addEventListener("keydown", (e) => {
  if (shown !== "tagging" || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
  const i = KEYS.indexOf(e.key.toLowerCase());
  if (i >= 0 && e.key.length === 1) tag(Object.keys(D.themes)[i]);
});

drawPrd($("prd"), D);
function check() { show("checking"); $("notes").value = s.notes; $("check-h").focus(); scrollTo(0, 0); }
$("notes").oninput = () => { s.notes = $("notes").value; };
$("done").onclick = () => { tick(); s.done = true; store(); result(); };

function result() {
  show("result");
  const mean = s.tags.reduce((a, t) => a + Math.min(t.seconds, CAP), 0) / s.tags.length;
  const manual = (D.weekly * mean) / 3600, checking = s.review_seconds / 3600;
  const differ = s.tags.filter((t) => D.answers[t.id] !== t.theme);
  $("figures").replaceChildren(...[[`${manual.toFixed(1)} h`, `to tag ${D.weekly} reviews by hand at your pace of ${mean.toFixed(1)} seconds each`],
    [`${(checking * 60).toFixed(1)} min`, "to check the agent's draft"], [`${Math.round(100 * (1 - differ.length / s.tags.length))}%`, "of reviews where you and the agent chose the same problem"]]
    .map(([v, t]) => el("div", {}, el("b", { textContent: v }), t)));
  const saved = manual - checking;
  $("explain").textContent = `${saved > 0 ? `That is ${saved.toFixed(1)} hours saved` : "That saves no time"} per report. Counting, ranking and writing by hand would come on top. Save the file and put it in the project to record it.`;
  const text = Object.fromEntries(D.reviews.map((r) => [r.id, r.text]));
  $("diff").replaceChildren(el("thead", {}, el("tr", {}, ...["Review", "You", "Agent"].map((h) => el("th", { textContent: h, scope: "col" })))),
    el("tbody", {}, ...differ.map((t) => el("tr", {}, ...[text[t.id], D.themes[t.theme].name, D.themes[D.answers[t.id]].name].map((v) => { const c = el("td", { textContent: v }); c.style.textAlign = "left"; return c; })))));
  $("result-h").focus();
}
$("save").onclick = () => {
  const out = { date: new Date().toISOString().slice(0, 10), tags: s.tags, review_seconds: Math.round(s.review_seconds), notes: s.notes };
  const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: "application/json" })), download: "session.json" });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("again").onclick = () => { if (confirm("Delete this session and start over?")) { s = fresh(); store(); show("intro"); } };
$("start").onclick = draw;
if (s.tags.length) $("start").textContent = `Carry on at ${Math.min(s.tags.length + 1, D.reviews.length)}`;
