// Draws the draft. Every figure and quote is a button that shows where it comes from.
export const el = (tag, props = {}, ...children) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...children);
  return n;
};

export function drawPrd(root, { prd, facts, quotes }, onPick) {
  const inline = (text) => text.split(/(\[\[[FQ]\d+\]\])/).map((part) => {
    const id = /^\[\[([FQ]\d+)\]\]$/.exec(part)?.[1];
    if (!id) return part;
    if (id[0] === "Q") return el("q", { textContent: quotes[id].text });
    if (!onPick) return el("b", { textContent: facts[id].value });
    const b = el("button", { className: "ref", type: "button", textContent: facts[id].value, title: "Where is this from?" });
    b.setAttribute("aria-pressed", "false");
    b.onclick = () => {
      root.querySelectorAll(".ref").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      onPick(facts[id]);
    };
    return b;
  });
  const list = (tag, items) => el(tag, {}, ...items.map((i) => el("li", {}, ...[i].flat())));
  root.append(
    el("h2", {}, ...inline(prd.title)),
    el("p", { className: "soft small", textContent: "Draft for Paytm, written by an agent from public reviews. A person has to approve it." }),
    el("h3", { textContent: "Problem" }), el("p", {}, ...inline(prd.problem)),
    el("h3", { textContent: "Evidence" }), list("ul", prd.evidence.map(inline)),
    el("h3", { textContent: "Goal" }), el("p", {}, ...inline(prd.goal)),
    el("h3", { textContent: "Requirements" }), list("ol", prd.requirements.map((r) => [el("strong", { textContent: `${r.priority}: ` }), ...inline(r.text)])),
    el("h3", { textContent: "How we will know" }),
    list("ul", prd.metrics.map((m) => [el("strong", { textContent: `${m.kind}: ` }), ...inline(m.name.replace(/\.$/, "")), ". Proposed target: ", ...inline(m.target)])),
    el("h3", { textContent: "Not doing" }), list("ul", prd.not_doing.map(inline)),
    el("h3", { textContent: "Open questions" }), list("ul", prd.open_questions.map(inline)),
  );
}
