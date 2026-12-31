// The table during a game. The server sends the whole picture after each move, plus
// a log of events. Events are played one at a time: cards and coins travel, then the
// table shows the result. Buttons appear once everything has been seen.

import { button, byTurn, card, chip, coins, h, icon, narrator, PACE_LABELS, ROLES } from "./ui.js";

// In a fixed order, so every action keeps its place from turn to turn.
const TURN_ACTIONS = [
  { verb: "income", name: "Income", effect: "Take 1 coin", icon: "coin" },
  { verb: "foreign_aid", name: "Foreign aid", effect: "Take 2 coins", icon: "coin" },
  { verb: "tax", name: "Tax", effect: "Take 3 coins", role: 0 },
  { verb: "steal", name: "Steal", effect: "Take 2 coins", role: 2 },
  { verb: "exchange", name: "Exchange", effect: "Swap cards", role: 3 },
  { verb: "assassinate", name: "Assassinate", effect: "Pay 3 coins", role: 1 },
  { verb: "coup", name: "Coup", effect: "Pay 7 coins", icon: "swords" },
];
const COST = { assassinate: 3, coup: 7 };
const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
const fx = document.getElementById("fx");

let view = null; // the latest picture from the server
let shown = null; // what is on the table right now, which may lag behind it
let queue = [];
let busy = false;
let current = null; // the event being played
let seen = 0;
let game = 0;
let choosing = null; // a targeted action waiting for its victim
let answered = -1; // the question we already replied to
let logOpen = true;
let tools = null; // { send, leave, review } from app.js
let parts = null; // the page sections, kept between updates

const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export function openTable(root, given) {
  tools = given;
  view = shown = current = choosing = null;
  queue = [];
  seen = game = 0;
  answered = -1;
  const make = (tag, cls, props = {}) => h(tag, { class: cls, ...props });
  parts = {
    root: make("div", "game"), bar: make("header", "bar"), rivals: make("div", "rivals"), centre: make("div", "centre"),
    speech: make("div", "speech", { "aria-live": "polite" }), me: make("div", "mine"), prompt: make("div", "prompt"),
    log: h("ol", { class: "turns" }), keys: {},
  };
  parts.root.append(
    parts.bar,
    h("div", { class: "board" }, h("div", { class: "felt" }), parts.rivals, parts.centre, parts.speech),
    h("section", { class: "me", "aria-label": "Your side" }, parts.me, parts.prompt),
    h("details", { class: "log", open: logOpen, ontoggle: (e) => (logOpen = e.target.open) }, h("summary", {}, "Chronicle"), parts.log));
  root.replaceChildren(parts.root);
}

/** A new picture arrived. Queue whatever is new in it. */
export function receive(next) {
  const fresh = next.game !== game;
  if (fresh) {
    // Joining or reloading mid-game: show the present, do not replay the past.
    const joining = game === 0 && next.log.length > 1;
    game = next.game;
    seen = joining || next.phase === "over" ? next.log.length : 0;
    queue = [];
    answered = -1;
    choosing = null;
    shown = seen ? settle(next) : opening(next);
  }
  if (view && next.window !== view.window) choosing = null;
  view = next;
  queue.push(...next.log.slice(seen));
  seen = next.log.length;
  pump();
}

export function retry() {
  answered = -1;
  if (view) render();
}

async function pump() {
  render();
  if (busy) return;
  busy = true;
  const mine = game;
  while (queue.length && parts) {
    const e = queue.shift();
    current = e;
    // If we fell far behind (a hidden tab, a skipped ending), catch up at once.
    const hurry = queue.length > 7 || document.hidden;
    try {
      await play(e, hurry ? 0 : e.ms * view.pace, hurry || calm.matches);
    } catch (error) {
      console.error(error); // a failed animation must never stop the game
    }
    if (mine !== game) break;
  }
  busy = false;
  current = null;
  fx.replaceChildren();
  if (mine !== game) return pump();
  shown = settle(view);
  render();
}

// --- What the table looks like ----------------------------------------------------
/** The table exactly as the server describes it. */
function settle(v) {
  const q = v.pending;
  const live = q && q.verb && q.phase !== "turn";
  const turn = byTurn(v.log).at(-1)?.events ?? [];
  const proven = turn.some((e) => e.t === "challenge" && e.honest && e.against === v.turn);
  return {
    players: v.players.map((p) => ({ coins: p.coins, held: Math.min(p.held, 2), lost: p.lost.length })),
    hand: v.you == null ? [] : v.players[v.you].hand,
    discard: v.log.filter((e) => e.t === "lose").map((e) => ({ role: e.role, p: e.p })),
    deck: v.deck,
    claim: live ? { p: v.turn, verb: q.verb, role: q.role, target: q.target, proven } : null,
    counter: live && q.blocker != null ? { p: q.blocker, role: q.blockRole } : null,
    stamp: null, turn: v.turn ?? null, count: v.log.length, pot: null,
  };
}

/** Before the deal: an empty table and a full deck. */
function opening(v) {
  const first = v.log[0].p;
  const n = v.players.length;
  return {
    players: v.players.map((_, p) => ({ coins: n === 2 && p === first ? 1 : 2, held: 0, lost: 0 })),
    hand: [], dealt: v.you == null ? [] : v.players[v.you].hand, discard: [], deck: 15, claim: null, counter: null, stamp: null, turn: first, count: 0,
  };
}

// --- Movement ------------------------------------------------------------------
const at = (selector) => parts.root.querySelector(selector)?.getBoundingClientRect();
const seat = (p) => `[data-seat="${p}"]`;
const purse = (p) => (p == null ? "#treasury svg" : `${seat(p)} .coins svg`);

/** Move something across the table. `flip` is what it turns into on the way. */
async function fly(node, from, to, ms, { flip = null, lift = 30, delay = 0, spin = 0, end = 1 } = {}) {
  if (!from || !to || ms < 60) return;
  const scale = to.width / from.width;
  const dx = to.left - from.left;
  const dy = to.top - from.top;
  const body = h("div", { class: "flier" }, h("div", { class: "side" }, node), flip && h("div", { class: "side reverse" }, flip));
  const box = h("div", { class: "flight", style: `left:${from.left}px;top:${from.top}px;--w:${from.width}px;width:${from.width}px;height:${from.height}px` }, body);
  fx.append(box);
  const timing = { duration: ms, delay, easing: "cubic-bezier(.45,.05,.25,1)", fill: "both" };
  if (flip) body.animate([{ transform: "rotateY(0)" }, { transform: "rotateY(180deg)" }], timing);
  box.animate([
    { transform: "translate(0,0) scale(1)", opacity: 1 },
    { transform: `translate(${dx * 0.5}px,${dy * 0.5 - lift}px) scale(${(1 + scale) * 0.54}) rotate(${spin / 2}deg)`, opacity: 1 },
    { transform: `translate(${dx}px,${dy}px) scale(${scale}) rotate(${spin}deg)`, opacity: end },
  ], timing);
  await wait(ms + delay);
  box.remove();
}

function payment(from, to, amount, ms) {
  const [a, b] = [at(purse(from)), at(purse(to))];
  const n = Math.min(amount, 7);
  const each = ms * 0.7;
  return Promise.all(Array.from({ length: n }, (_, i) =>
    fly(h("span", { class: "token" }, icon("coin")), a, b, each, { lift: 26 + i * 5, delay: (i * ms * 0.3) / n })));
}

const slot = (p) => {
  const cards = parts.root.querySelectorAll(`${seat(p)} .hand .card:not(.gone)`);
  return cards[cards.length - 1]?.getBoundingClientRect() ?? at(`${seat(p)} .hand`);
};
const claimed = (c) => (c.role != null ? card(c.role) : token(c.verb));

function token(verb) {
  const spec = TURN_ACTIONS.find((x) => x.verb === verb);
  return h("div", { class: "card plain", title: spec.name }, icon(verb === "coup" ? "swords" : "coin"), h("span", { class: "label" }, spec.name));
}

/** Play one event: change `shown` step by step and animate the difference. */
async function play(e, ms, still) {
  const s = shown;
  const p = s.players[e.p];
  const move = still ? 0 : ms; // reduced motion keeps the pauses but not the travel
  const rest = async (part) => { render(); await wait(ms * part); };
  if (e.t !== "challenge") s.count += 1; // a challenge enters the log once its answer is known

  switch (e.t) {
    case "start": {
      render();
      const n = s.players.length;
      const deals = [];
      for (let i = 0; i < 2 * n; i++) {
        const to = (e.p + i) % n;
        deals.push(fly(card(null), at("#deck .card"), at(`${seat(to)} .hand .card:nth-child(${1 + Math.floor(i / n)})`), move * 0.3, { delay: (move * 0.6 * i) / (2 * n) }));
      }
      await Promise.all(deals);
      s.players.forEach((x) => (x.held = 2));
      s.deck -= 2 * n;
      s.hand = s.dealt;
      return rest(still ? 1 : 0.1);
    }
    case "act": {
      Object.assign(s, { claim: null, counter: null, stamp: null, turn: e.p });
      render();
      const from = slot(e.p);
      const claim = { p: e.p, verb: e.verb, role: e.role, target: e.target };
      const cost = COST[e.verb];
      if (cost) { p.coins -= cost; render(); }
      await Promise.all([fly(claimed(claim), from, at("#claim"), move * 0.5), cost && payment(e.p, null, cost, move * 0.6)]);
      s.claim = claim;
      return rest(still ? 1 : 0.4);
    }
    case "block": {
      const from = slot(e.p);
      s.stamp = null;
      render();
      await fly(card(e.role), from, at("#counter"), move * 0.5);
      s.counter = { p: e.p, role: e.role };
      return rest(still ? 1 : 0.5);
    }
    case "challenge": {
      const where = s.counter ? "counter" : "claim";
      s.stamp = { where, text: "Challenge!", kind: "call" };
      await rest(0.33);
      s.count += 1;
      s.stamp = { where, text: e.honest ? "It was real" : "Bluff!", kind: e.honest ? "true" : "false" };
      await rest(0.33);
      if (e.honest) {
        // The shown card goes into the deck and a new one comes out.
        s.stamp = null;
        render();
        const from = at("#" + where);
        await fly(card(e.role), from, at("#deck .card"), move * 0.16, { flip: card(null) });
        await fly(card(null), at("#deck .card"), slot(e.against), move * 0.16);
        if (where === "claim") s.claim.proven = true;
        else s.counter.proven = true;
      } else {
        await wait(ms * 0.3);
        if (where === "counter") s.counter = null;
        else s.claim.fallen = true;
        s.stamp = null;
      }
      return render();
    }
    case "refund":
    case "gain":
      await payment(e.t === "gain" ? e.source : null, e.p, e.amount, move * 0.75);
      if (e.source != null) s.players[e.source].coins -= e.amount;
      p.coins += e.amount;
      return rest(still ? 1 : 0.25);
    case "blocked":
      s.stamp = { where: "claim", text: "Blocked", kind: "false" };
      return rest(1);
    case "lose": {
      const mine = view.you === e.p;
      const spot = mine ? s.hand.indexOf(e.role) : -1;
      const from = spot >= 0 ? at(`${seat(e.p)} .hand .card:nth-child(${spot + 1})`) : slot(e.p);
      if (spot >= 0) s.hand = s.hand.filter((_, i) => i !== spot);
      p.held -= 1;
      p.lost += 1;
      render();
      await fly(mine ? card(e.role) : card(null), from, at("#discard .next"), move * 0.6, { flip: mine ? null : card(e.role), lift: 60 });
      s.discard = [...s.discard, { role: e.role, p: e.p }];
      return rest(still ? 1 : 0.4);
    }
    case "out":
      p.coins = 0;
      return rest(1);
    case "draw":
    case "exchanged": {
      const out = e.t === "draw";
      const [deck, hand] = [at("#deck .card"), slot(e.p)];
      const [from, to] = out ? [deck, hand] : [hand, deck];
      if (out) s.deck -= 2;
      render();
      await Promise.all([0, 0.18].map((late) => fly(card(null), from, to, move * 0.65, { delay: move * late })));
      if (!out) s.deck += 2;
      return rest(still ? 1 : 0.15);
    }
    case "win":
      Object.assign(s, { claim: null, counter: null, stamp: null, turn: e.p });
      return rest(1);
  }
}

// --- Drawing ----------------------------------------------------------------------
/** Rebuild a section only if something in it changed, so buttons never move under a click. */
function section(name, key, build) {
  const now = JSON.stringify(key);
  if (parts.keys[name] === now) return false;
  parts.keys[name] = now;
  parts[name].replaceChildren(...[build()].flat(Infinity).filter(Boolean));
  return true;
}

function render() {
  if (!parts || !view || !shown) return;
  const idle = !busy && !queue.length;
  const say = narrator(view);
  document.title = idle && view.prompt && answered !== view.window ? "Your move · CoupBot" : "CoupBot";
  drawBar(idle);
  drawRivals(idle, say);
  drawCentre(say);
  drawSpeech(idle, say);
  drawMe(idle);
  drawPrompt(idle, say);
  drawLog(say);
}

function drawBar() {
  section("bar", [view.canAdvise, view.advice, view.speed, view.host], () => [
    h("h1", {}, "CoupBot"),
    view.canAdvise && button("Advice", () => tools.send({ type: "advice", on: !view.advice }), "plain", { "aria-pressed": String(view.advice), title: "Show how often the bot would make each move in your place" }),
    view.host && h("label", { class: "speed" }, "Speed", h("select", { onchange: (e) => tools.send({ type: "speed", to: e.target.value }) },
      Object.entries(PACE_LABELS).map(([k, v]) => h("option", { value: k, selected: k === view.speed }, v)))),
    button("Rules", () => document.getElementById("rules").showModal(), "plain"),
    button("Leave", tools.leave, "plain")]);
}

function drawRivals(idle, say) {
  const n = view.players.length;
  const start = view.you ?? 0;
  const seats = Array.from({ length: n }, (_, k) => (start + k) % n).filter((p) => p !== view.you);
  const targets = idle && choosing ? view.prompt?.actions.filter((o) => o.verb === choosing) : null;
  const over = view.phase === "over" && idle;
  const asking = idle && ["challenge", "block", "challenge_block"].includes(view.pending?.phase);
  const status = (p) => {
    const player = view.players[p];
    if (shown.players[p].held === 0 && shown.count > 1) return over && view.winner === p ? "winner" : "out";
    if (over) return view.winner === p ? "winner" : "";
    if (idle && view.waiting.includes(p)) return "thinking";
    const claimant = view.pending?.phase === "challenge_block" ? view.pending.blocker : view.turn;
    if (asking && p !== claimant && (view.pending.phase !== "block" || view.pending.verb === "foreign_aid")) return "answered";
    return player.away ? "bot filling in" : player.bot ? "bot" : "";
  };
  const data = seats.map((p) => ({ p, ...shown.players[p], status: status(p), hand: over ? view.players[p].hand : null, target: targets?.find((o) => o.target === p)?.id, turn: shown.turn === p, aimed: shown.claim?.target === p }));
  parts.rivals.className = `rivals n${seats.length}`;
  section("rivals", data, () => data.map((d) => {
    const cards = d.hand ? d.hand.map((r) => card(r)) : Array.from({ length: d.held }, () => card(null));
    const gone = Array.from({ length: Math.max(0, 2 - cards.length) }, () => h("div", { class: "card gone" }));
    return h(d.target != null ? "button" : "div", {
      class: `rival ${d.turn ? "turn" : ""} ${d.status === "out" ? "out" : ""} ${d.aimed ? "aimed" : ""} ${d.status === "winner" ? "winner" : ""}`,
      "data-seat": d.p, onclick: d.target != null && (() => act(d.target)),
    },
      h("div", { class: "hand" }, cards, gone),
      h("div", { class: "plate" }, h("b", {}, view.players[d.p].name), purseOf(d.coins)),
      h("small", { class: d.status }, d.status || " "));
  }));
}

const purseOf = (n) => h("span", { class: "coins", "aria-label": coins(n) }, icon("coin"), h("span", {}, n));

function drawCentre(say) {
  const s = shown;
  const stamp = (where) => s.stamp?.where === where && h("span", { class: "stamp " + s.stamp.kind }, s.stamp.text);
  const spot = (id, c, who) => h("div", { class: "spot", id },
    c && [h("div", { class: `played ${c.fallen ? "fallen" : ""} ${c.proven ? "proven" : ""}` }, claimed(c), stamp(id)), h("small", {}, who)]);
  section("centre", [s.deck, s.discard, s.claim, s.counter, s.stamp], () => [
    h("div", { class: "supply" },
      h("div", { id: "deck", title: `${s.deck} cards in the deck` }, h("div", { class: "pile" }, card(null, { label: "The deck" })), h("small", {}, `Deck · ${s.deck}`)),
      h("div", { id: "treasury" }, h("div", { class: "heap" }, Array.from({ length: 5 }, () => icon("coin"))), h("small", {}, "Treasury"))),
    h("div", { class: "spotlight" + (s.counter ? " two" : "") },
      spot("claim", s.claim, s.claim && (s.claim.role == null ? say.Name(s.claim.p) : say.does(s.claim.p, ...(s.claim.proven ? ["had it", "had it"] : ["claim", "claims"])))),
      spot("counter", s.counter, s.counter && (say.does(s.counter.p, ...(s.counter.proven ? ["had it", "had it"] : ["block", "blocks"]))))),
    h("div", { id: "discard" },
      h("div", { class: "spread", style: `--n:${s.discard.length}` },
        s.discard.map((d) => card(d.role, { label: `${ROLES[d.role]}, lost by ${say.name(d.p)}` })), h("div", { class: "card next" })),
      h("small", {}, s.discard.length ? `Discarded · ${s.discard.length}` : "Discarded"))]);
}

function drawSpeech(idle, say) {
  const q = view.pending;
  const others = view.waiting.filter((p) => !say.me(p));
  const over = view.phase === "over" && idle;
  section("speech", [idle, idle ? [view.window, others, over] : [current, shown.stamp, shown.count]], () => {
    if (!idle) return h("h2", {}, !current ? "" : shown.stamp?.kind === "call" ? say.dares(current) : say.tell(current));
    if (over) return h("h2", {}, say.does(view.winner, "win!", "wins!"));
    const mine = q.actor === view.you;
    const claim = view.log.findLast((e) => e.t === (q.phase === "challenge_block" ? "block" : "act"));
    const line = {
      turn: () => (mine ? "Your turn" : [say.Name(q.actor), " is deciding"]),
      lose: () => (mine ? "Choose a card to lose" : [say.Name(q.actor), " must lose a card"]),
      exchange: () => (mine ? `Put ${q.toReturn === 2 ? "two cards" : "one more card"} back` : [say.Name(q.actor), " is choosing cards"]),
    }[q.phase] ?? (() => say.tell(claim));
    return [h("h2", {}, line()),
      others.length > 0 && q.phase !== "turn" && h("p", { class: "muted" }, `Waiting for ${say.list(others)}`)];
  });
}

function drawMe(idle) {
  if (view.you == null) return section("me", "watching", () => []);
  const me = shown.players[view.you];
  const choose = idle && view.prompt && answered !== view.window && ["lose", "exchange"].includes(view.pending?.phase);
  const hand = shown.hand;
  const tip = choose && view.advice ? view.prompt.actions.reduce((x, y) => (y.advice > x.advice ? y : x)).role : null;
  section("me", [me, hand, choose, tip, view.window * choose, shown.turn === view.you, shown.claim?.target], () => {
    const cards = hand.map((r) => card(r, choose ? { onclick: () => act(view.prompt.actions.find((o) => o.role === r).id), cls: r === tip ? "tip" : "" } : {}));
    const gone = Array.from({ length: Math.max(0, 2 - cards.length) }, () => h("div", { class: "card gone" }));
    return h("div", { class: `seat ${shown.claim?.target === view.you ? "aimed" : ""}`, "data-seat": view.you },
      h("div", { class: "hand" + (hand.length > 2 ? " four" : "") }, cards, gone),
      h("div", { class: "plate" }, h("b", { class: "you" }, view.players[view.you].name), purseOf(me.coins)));
  });
}

function actionButton({ name: label, effect, role, icon: glyph, truth, advice, favourite, disabled, onclick }) {
  return h("button", { class: `action ${favourite ? "favourite" : ""}`, type: "button", disabled, onclick },
    h("span", { class: "emblem", "data-role": role }, icon(role == null ? glyph : "role-" + role)),
    h("span", { class: "what" }, h("b", {}, label), h("span", {}, effect)),
    truth != null && h("span", { class: "truth " + (truth ? "yes" : "no") }, truth ? "You have it" : "Bluff"),
    advice != null && h("span", { class: "advice", "aria-label": `The bot would do this ${Math.round(advice * 100)}% of the time` }, `${Math.round(advice * 100)}%`));
}

function drawPrompt(idle, say) {
  const open = idle && view.prompt && answered !== view.window;
  const over = view.phase === "over";
  const out = view.you != null && !over && shown.players[view.you].held === 0 && shown.count > 1;
  section("prompt", out ? "out" + (view.canSkip && view.host) : [idle, open, view.window, choosing, view.advice, over, view.host], () => {
    if (out) {
      return [h("p", { class: "muted" }, "You are out. The others are playing on."),
        view.canSkip && view.host && h("div", {}, button("Skip to the end", () => tools.send({ type: "skip" })))];
    }
    if (!idle) return [];
    if (over) {
      return h("div", { class: "result" }, button("See how it played out", tools.review, "solid"),
        view.host ? [button("Play again", () => tools.send({ type: "start" })), button("Change the table", () => tools.send({ type: "lobby" }), "plain")]
          : h("p", { class: "muted" }, "Waiting for the host to deal again."));
    }
    if (view.you == null) return h("p", { class: "muted" }, "You are watching. You will be dealt in next game.");
    if (!open) return [];
    return choices(say);
  });
}

function choices(say) {
  const options = view.prompt.actions;
  const have = (role) => (role == null ? null : view.players[view.you].hand.includes(role));
  const q = view.pending;
  if (q.phase === "lose" || q.phase === "exchange") {
    return h("p", { class: "muted" }, q.phase === "lose" ? "Pick one of your cards. Everyone will see it." : "Pick from your cards. The others stay in your hand.");
  }
  if (q.phase === "turn") {
    if (choosing) {
      const spec = TURN_ACTIONS.find((x) => x.verb === choosing);
      return [h("h3", {}, `${spec.name}: choose a rival`),
        h("div", { class: "actions" }, options.filter((o) => o.verb === choosing).map((o) =>
          actionButton({ name: view.players[o.target].name, effect: `${coins(view.players[o.target].coins)}, ${view.players[o.target].held} card${view.players[o.target].held === 1 ? "" : "s"}`, role: spec.role, icon: spec.icon, advice: o.advice, onclick: () => act(o.id) }))),
        h("div", {}, button("Back", () => { choosing = null; render(); }))];
    }
    const grouped = TURN_ACTIONS.map((spec) => {
      const matching = options.filter((o) => o.verb === spec.verb);
      return { spec, matching, advice: matching[0]?.advice != null ? matching.reduce((sum, o) => sum + o.advice, 0) : null };
    });
    const top = Math.max(...grouped.map((x) => x.advice ?? -1));
    return h("div", { class: "actions" }, grouped.map(({ spec, matching, advice }) => actionButton({
      ...spec, truth: have(spec.role), advice, favourite: advice != null && advice === top, disabled: !matching.length,
      onclick: () => {
        if (matching.length === 1) return act(matching[0].id);
        choosing = spec.verb;
        render();
      },
    })));
  }
  const role = q.phase === "challenge_block" ? q.blockRole : q.role;
  const claimant = q.phase === "challenge_block" ? q.blocker : view.turn;
  const best = Math.max(...options.map((o) => o.advice ?? -1));
  return h("div", { class: "actions few" }, options.map((o) => {
    const extra = { advice: o.advice, favourite: view.advice && o.advice === best, onclick: () => act(o.id) };
    if (o.verb === "pass") return actionButton({ name: "Let it go", effect: q.phase === "challenge_block" ? "Accept the block" : "Do nothing", icon: "hand", ...extra });
    if (o.verb === "challenge") return actionButton({ name: "Challenge", effect: `Say ${say.name(claimant)} has no ${ROLES[role]}`, icon: "swords", ...extra });
    return actionButton({ name: `Block as ${ROLES[o.role]}`, effect: "Stop it", role: o.role, truth: have(o.role), ...extra });
  }));
}

const MARKS = { block: "shield", challenge: "swords", refund: "coin", gain: "coin", blocked: "shield", lose: "cards", out: "cross", draw: "cards", exchanged: "cards", win: "role-0", start: "cards" };

/** The chronicle: one block per turn, each event with its own mark. */
function drawLog(say) {
  const changed = section("log", [view.game, shown.count], () => byTurn(view.log.slice(0, shown.count)).map((turn, i, all) => {
    const [first, ...rest] = turn.events;
    const latest = i === all.length - 1;
    const failed = rest.some((e) => e.t === "blocked" || (e.t === "challenge" && !e.honest && e.against === first.p && !rest.some((x) => x.t === "block" && x.p === first.p)));
    const head = first.t === "act"
      ? h("div", { class: "head" }, h("span", { class: "emblem", "data-role": first.role }, icon(first.role != null ? "role-" + first.role : first.verb === "coup" ? "swords" : "coin")), h("p", {}, say.tell(first)))
      : h("div", { class: "head" }, h("p", { class: "muted" }, say.tell(first)));
    return h("li", { class: `entry ${latest ? "latest" : ""} ${failed ? "failed" : ""}` }, head,
      rest.length > 0 && h("ul", {}, rest.map((e) => h("li", { class: `note ${e.t}` }, icon(MARKS[e.t]), h("p", {}, say.tell(e)),
        e.t === "challenge" && h("span", { class: "tag " + (e.honest ? "true" : "false") }, e.honest ? "True" : "Bluff"),
        (e.t === "gain" || e.t === "refund") && h("span", { class: "tag gold" }, `+${e.amount}`)))));
  }));
  if (changed) parts.log.scrollTop = parts.log.scrollHeight;
}

function act(id) {
  answered = view.window;
  choosing = null;
  tools.send({ type: "act", action: id, window: view.window });
  render();
}

export function closeTable() {
  parts = null;
  queue = [];
  fx.replaceChildren();
}
