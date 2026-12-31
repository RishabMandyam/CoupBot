// After the game: every hand, every lie, and where the bot would have played differently.

import { button, byTurn, card, chip, face, h, icon, looks, narrator, ROLES, svg } from "./ui.js";

const LINES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23"];
const percent = (x) => `${Math.round(x * 100)}%`;
let filter = "all";

export function openReview(root, view, { back, again }) {
  const say = narrator(view);
  const r = view.review;
  const turns = byTurn(view.log).filter((t) => t.events[0].t === "act");
  root.replaceChildren(h("div", { class: "review" },
    h("header", {},
      h("h1", {}, "How it played out"),
      h("div", { class: "result" }, button("Back to the table", back), again && button("Play again", again, "solid"))),
    h("section", {}, h("h2", {}, "The hands"), hands(view, say, turns)),
    r.judged && h("section", {}, h("h2", {}, "Who was ahead"),
      h("p", { class: "muted" }, "Each player's chance of winning after every turn, as judged by a network that sees all the cards."), chart(view, say, turns)),
    h("section", {}, h("h2", {}, "Turn by turn"), story(view, say, turns))));
  window.scrollTo(0, 0);
}

const ordered = (view) => {
  const n = view.players.length;
  return Array.from({ length: n }, (_, k) => ((view.you ?? 0) + k) % n);
};

function hands(view, say, turns) {
  const { deal, stats } = view.review;
  const faces = looks(view.players);
  const exit = (p) => turns.findIndex((t) => t.events.some((e) => e.t === "out" && e.p === p));
  return h("div", { class: "dossiers" }, ordered(view).map((p) => {
    const s = stats[p];
    const gone = exit(p);
    const row = (label, value, note) => h("div", {}, h("dt", {}, label), h("dd", {}, value, note && h("small", {}, `(${note})`)));
    return h("article", { class: view.winner === p ? "dossier won" : "dossier" },
      h("div", { class: "hand" }, deal[p].map((role) => card(role))),
      h("div", {},
        h("h3", {}, face(faces[p], view.winner === p ? "talk" : "idle"), say.me(p) ? "You" : view.players[p].name),
        h("p", { class: "muted" }, view.winner === p ? "Won the game" : `Out on turn ${gone + 1}`),
        h("dl", {},
          row("Claims", s.claims),
          row("Bluffs", s.bluffs, s.bluffs ? (s.caught ? `${s.caught} caught` : "never caught") : null),
          row("Challenges", s.challenges, s.challenges ? `${s.right} right` : null))));
  }));
}

function chart(view, say, turns) {
  // Drawn at the size it is shown, so the text stays readable on a phone.
  const W = Math.max(300, Math.min(940, window.innerWidth - 74)), H = 260, left = 40, right = W < 600 ? 14 : 100, top = 26, bottom = 28;
  const n = view.players.length;
  const steps = turns.map((t) => view.review.chance[t.events.at(-1).i]);
  steps.unshift(Array(n).fill(1 / n));
  const x = (i) => left + (i * (W - left - right)) / Math.max(1, steps.length - 1);
  const y = (v) => top + (1 - v) * (H - top - bottom);
  const label = (p) => (say.me(p) ? "You" : view.players[p].name);
  const marks = [1, 2, 5, 10, 20, 50].find((m) => (x(m) - x(0)) >= 28) ?? 100;
  const guide = svg("line", { y1: top, y2: H - bottom, class: "guide", visibility: "hidden" });
  const tip = h("div", { class: "tip-box", hidden: true });

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": "Line chart of each player's chance of winning after every turn" },
    [0, 0.25, 0.5, 0.75, 1].map((v) => [svg("line", { x1: left, x2: W - right, y1: y(v), y2: y(v), class: "grid" }), svg("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, percent(v))]),
    steps.map((_, i) => i > 0 && i % marks === 0 && svg("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, String(i))),
    guide,
    view.players.map((_, p) => svg("polyline", { points: steps.map((s, i) => `${x(i)},${y(s[p])}`).join(" "), stroke: LINES[p], class: "line" })),
    svg("circle", { cx: x(steps.length - 1), cy: y(1), r: 5, fill: LINES[view.winner], class: "end" }),
    W < 600 ? svg("text", { x: W - right + 6, y: 12, class: "name", "text-anchor": "end" }, `${label(view.winner)} won`)
      : svg("text", { x: W - right + 12, y: y(1) + 5, class: "name" }, `${label(view.winner)} won`));

  const wrap = h("div", { class: "chart-wrap" }, root, tip);
  const point = (event) => {
    const box = root.getBoundingClientRect();
    const px = ((event.clientX - box.left) / box.width) * W;
    const i = Math.max(0, Math.min(steps.length - 1, Math.round(((px - left) / (W - left - right)) * (steps.length - 1))));
    guide.setAttribute("x1", x(i));
    guide.setAttribute("x2", x(i));
    guide.setAttribute("visibility", "visible");
    tip.hidden = false;
    tip.style.left = `${Math.min((x(i) / W) * box.width + 12, box.width - 190)}px`;
    tip.replaceChildren(h("b", {}, i === 0 ? "Before the first turn" : `After turn ${i}`),
      ...steps[i].map((v, p) => [v, p]).sort((a, b) => b[0] - a[0]).map(([v, p]) => h("div", {}, h("i", { style: `background:${LINES[p]}` }), label(p), h("span", {}, percent(v)))));
  };
  wrap.addEventListener("pointermove", point);
  wrap.addEventListener("pointerdown", point);
  wrap.addEventListener("pointerleave", () => { tip.hidden = true; guide.setAttribute("visibility", "hidden"); });
  return h("figure", {}, h("figcaption", { class: "legend" }, ordered(view).map((p) => h("span", {}, h("i", { style: `background:${LINES[p]}` }), label(p)))), wrap,
    h("p", { class: "axis muted" }, "Turn"));
}

/** What the bot would have done, as words that follow "The bot would have". */
function instead(best, view, say) {
  const target = best.target == null ? "" : say.name(best.target);
  return {
    income: "taken income", foreign_aid: "asked for foreign aid", tax: "claimed the Duke for tax", exchange: "claimed the Ambassador to swap cards",
    steal: `claimed the Captain to steal from ${target}`, assassinate: `sent an Assassin after ${target}`, coup: `launched a coup against ${target}`,
    pass: "let it go", challenge: "challenged", block: `blocked as ${ROLES[best.role]}`, give_up: `given up the ${ROLES[best.role]}`,
  }[best.verb];
}

const did = (m) => ({ pass: "You let it go.", challenge: "You challenged.", block: `You blocked as ${ROLES[m.role]}.`, give_up: `You gave up the ${ROLES[m.role]}.` })[m.verb] ?? "";

function story(view, say, turns) {
  const { bluff, moves } = view.review;
  // A move of yours counts as different only if the bot would rarely have made it
  // and clearly preferred something else. Close calls are not mistakes.
  const differs = (m) => m.p === view.you && m.chance < 0.1 && m.best.chance >= 0.5;
  const rows = turns.map((turn, i) => {
    const decisions = moves.filter((m) => m.turn === view.log[turn.at].turn);
    return { turn, i, lies: turn.events.filter((e) => bluff[e.i]), advice: decisions.filter(differs) };
  });
  const lieCount = rows.filter((x) => x.lies.length).length;
  const adviceCount = rows.filter((x) => x.advice.length).length;
  const list = h("ol", { class: "story" });
  const tabs = h("div", { class: "tabs", role: "group", "aria-label": "Show" });
  const draw = () => {
    const options = [["all", "Every turn", rows.length], ["lies", "Bluffs", lieCount], view.you != null && ["advice", "Where the bot would differ", adviceCount]].filter(Boolean);
    tabs.replaceChildren(...options.map(([key, text, count]) => h("button", { type: "button", "aria-pressed": String(filter === key), onclick: () => { filter = key; draw(); } }, text, h("span", {}, count))));
    const wanted = rows.filter((x) => filter === "all" || (filter === "lies" ? x.lies.length : x.advice.length));
    list.replaceChildren(...(wanted.length ? wanted.map((x) => chapter(x)) : [h("li", { class: "muted" }, filter === "lies" ? "Nobody bluffed." : "The bot would have played your hand much the same way.")]));
  };

  // What they held when they made the claim, not before some earlier loss that turn.
  const holding = (p, turnNumber) => moves.find((m) => m.p === p && m.turn === turnNumber && m.bluff != null)?.hand;
  const truth = (e, turn) => {
    if (e.t === "exchanged") {
      const back = moves.filter((m) => m.p === e.p && m.turn === view.log[turn.at].turn && m.verb === "give_up");
      return h("div", { class: "truth-row" }, h("span", { class: "held" }, "Put back ", back.map((m) => chip(m.role))));
    }
    if (bluff[e.i] == null) return null;
    const held = holding(e.p, view.log[turn.at].turn);
    const called = turn.events.some((x) => x.t === "challenge" && x.against === e.p && x.role === e.role);
    return h("div", { class: "truth-row" },
      h("span", { class: "tag " + (bluff[e.i] ? "false" : "true") }, bluff[e.i] ? "Bluff" : "True"),
      held && h("span", { class: "held" }, say.me(e.p) ? "You held " : "Held ", held.slice(0, 2).map((role) => chip(role))),
      bluff[e.i] && !called && h("span", { class: "muted" }, "Nobody called it"));
  };

  const chapter = ({ turn, i, advice }) => h("li", {},
    h("span", { class: "number" }, i + 1),
    h("div", {},
      turn.events.map((e, k) => h("div", { class: `line ${e.t}` },
        h("p", { class: k === 0 || e.t === "act" ? "main" : "" }, say.tell(e)), truth(e, turn))),
      advice.map((m) => h("div", { class: "coach" }, icon("bulb"), h("p", {}, did(m), ` The bot would have ${instead(m.best, view, say)} `, h("b", {}, `${percent(m.best.chance)} of the time`), ".")))));
  draw();
  return [tabs, list];
}
