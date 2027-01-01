// The table during a game. The server sends the whole picture after each move, plus
// a log of events. Events are played one at a time: cards and coins travel, then the
// table shows the result. Buttons appear once everything has been seen.

import { burst, calm, confetti, explode, flash, fly, shake, shatter, slash, smoke } from "./fx.js";
import { play as sound, setSound, soundOn } from "./sound.js";
import { showRules } from "./games.js";
import { a, button, byTurn, card, chip, coins, face, h, icon, looks, narrator, PACE_LABELS, ROLES, SIDES, sideChip } from "./ui.js";

// What you can do on your turn. Which of these a game has depends on its cards.
const MOVES = {
  income: { name: "Income", effect: "Take 1 coin", icon: "coin", says: "Income." },
  foreign_aid: { name: "Foreign aid", effect: "Take 2 coins", icon: "coin", says: "Foreign aid!" },
  tax: { name: "Tax", effect: "Take 3 coins", roles: [0] },
  cooperate: { name: "Cooperate", effect: "Take 3, give 1", roles: [8], ask: "who gets a coin?" },
  gamble: { name: "Gamble", effect: "Double your coins", roles: [9] },
  steal: { name: "Steal", effect: "Take 2 coins", roles: [2] },
  exchange: { name: "Exchange", effect: "Swap cards", roles: [3] },
  inquire: { name: "Inquire", effect: "Swap or look", roles: [5], ask: "swap a card, or look at one?" },
  disorder: { name: "Disorder", effect: "Mix up cards", roles: [6] },
  share: { name: "Share", effect: "Everyone gives", roles: [7] },
  assassinate: { name: "Assassinate", effect: "Pay 3 coins", roles: [1], cost: 3, says: "Assassin, strike!" },
  convert: { name: "Convert", effect: "Change a side", ask: "who changes sides?", says: "I have seen the light!" },
  embezzle: { name: "Embezzle", icon: "chest" },
  coup: { name: "Coup", effect: "Pay 7 coins", icon: "swords", cost: 7, says: "COUP!" },
};
/** The button behind an action. Converting and the Inquisitor have one button for two actions. */
const moveOf = (verb) => MOVES[verb === "convert_other" ? "convert" : verb === "examine" || (verb === "exchange" && view.roles[3] === 5) ? "inquire" : verb];
/** In a fixed order, so every action keeps its place from turn to turn. */
const movesInPlay = () => Object.keys(MOVES).filter((verb) =>
  MOVES[verb].roles ? MOVES[verb].roles.some((r) => view.roles.includes(r)) : view.game === "expansion" || !["convert", "embezzle"].includes(verb));

const TINTS = [
  ["#b0186f", "#e0559e", "#ffcf3f"], ["#403f4d", "#8c8aa0", "#c4122f"], ["#1d4d8a", "#8fd3ee", "#ffcf3f"], ["#d8c81f", "#f4ea7a", "#33202b"], ["#d3222a", "#ff6a5c", "#fbdcc4"],
  ["#7c7a2c", "#d9a520", "#fff3b0"], ["#9ccf3a", "#5b2f91", "#e8862a"], ["#d9702a", "#c8242c", "#ffe2b0"], ["#9a3fb5", "#c47adb", "#ffcf3f"], ["#23988f", "#f58ab8", "#ffcf3f"],
];
const SIDE_TINTS = [["#4a78d6", "#274a9e", "#fff4d9"], ["#e0485a", "#8f1a2c", "#fff4d9"]];
const GOLD = ["#ffc93c", "#fff4d9", "#c47f17"];
const fx = document.getElementById("fx");

let view = null; // the latest picture from the server
let shown = null; // what is on the table right now, which may lag behind it
let queue = [];
let busy = false;
let current = null; // the event being played
let seen = 0;
let round = 0;
let choosing = null; // a targeted action waiting for its victim
let answered = -1; // the question we already replied to
let logOpen = true;
let tools = null; // { send, leave, review } from app.js
let faces = []; // which courtier sits where
let parts = null; // the page sections, kept between updates

const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export function openTable(root, given) {
  tools = given;
  view = shown = current = choosing = null;
  queue = [];
  seen = round = 0;
  answered = -1;
  const make = (tag, cls, props = {}) => h(tag, { class: cls, ...props });
  parts = {
    root: make("div", "game"), bar: make("header", "bar"), rivals: make("div", "rivals"), centre: make("div", "centre"),
    speech: make("div", "speech", { "aria-live": "polite" }), me: make("div", "mine"), prompt: make("div", "prompt"),
    log: h("ol", { class: "turns" }), board: null, seats: [],
  };
  parts.board = h("div", { class: "board" }, h("div", { class: "torches" }), h("div", { class: "felt" }), parts.rivals, parts.centre, parts.speech);
  parts.root.append(
    parts.bar,
    parts.board,
    h("section", { class: "me", "aria-label": "Your side" }, parts.me, parts.prompt),
    h("details", { class: "log", open: logOpen, ontoggle: (e) => (logOpen = e.target.open) }, h("summary", {}, "Chronicle"), parts.log));
  root.replaceChildren(parts.root);
}

/** A new picture arrived. Queue whatever is new in it. */
export function receive(next) {
  const fresh = next.round !== round;
  if (fresh) {
    // Joining or reloading mid-game: show the present, do not replay the past.
    const joining = round === 0 && next.log.length > 1;
    round = next.round;
    faces = looks(next.players);
    view = next;
    buildSeats();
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
  const mine = round;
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
    if (mine !== round) break;
  }
  busy = false;
  current = null;
  fx.replaceChildren();
  if (mine !== round) return pump();
  shown = settle(view);
  render();
  if (view.prompt && answered !== view.window) sound("turn");
}

// --- What the table looks like ----------------------------------------------------
/** The table exactly as the server describes it. */
function settle(v) {
  const q = v.pending;
  const live = q && q.verb && q.phase !== "turn";
  const turn = byTurn(v.log).at(-1)?.events ?? [];
  const proven = turn.some((e) => e.t === "challenge" && e.honest && e.against === v.turn);
  // Cards handed over to a Jester or Socialist are out of their owners' hands until they are dealt back.
  const lent = live && ["deal_target", "deal_deck", "donate", "add", "take"].includes(q.phase) ? turn.filter((e) => e.t === "handed" || (e.t === "donate" && !e.coin)) : [];
  const hand = v.you == null ? [] : [...v.players[v.you].hand];
  for (const e of lent) if (e.p === v.you) hand.splice(hand.indexOf(e.role), 1);
  return {
    players: v.players.map((p, i) => ({ coins: p.coins, held: Math.min(p.held, 2) - lent.filter((e) => e.p === i).length, lost: p.lost.length, side: p.side })),
    hand, reserve: v.reserve,
    discard: v.log.filter((e) => e.t === "lose").map((e) => ({ role: e.role, p: e.p })),
    deck: v.deck,
    claim: live ? { p: v.turn, verb: q.verb, role: q.role, denies: q.denies, target: q.target, proven } : null,
    counter: live && q.blocker != null ? { p: q.blocker, role: q.blockRole } : null,
    stamp: null, bubble: null, moods: {}, turn: v.phase === "over" ? v.winner : v.turn, count: v.log.length,
  };
}

/** Before the deal: an empty table and a full deck. */
function opening(v) {
  const first = v.log[0].p;
  const n = v.players.length;
  return {
    players: v.players.map((x, p) => ({ coins: n === 2 && p === first ? 1 : 2, held: 0, lost: 0, side: x.side == null ? null : x.side ^ flips(v, p) })),
    reserve: 0,
    hand: [], dealt: v.you == null ? [] : v.players[v.you].hand, discard: [], deck: 15, claim: null, counter: null, stamp: null, bubble: null, moods: {}, turn: null, count: 0,
  };
}

/** Has this player changed sides an odd number of times? */
const flips = (v, p) => v.log.filter((e) => e.t === "convert" && e.target === p).length % 2;

// --- Movement ------------------------------------------------------------------
const at = (selector) => parts.root.querySelector(selector)?.getBoundingClientRect();
const seat = (p) => `[data-seat="${p}"]`;
const purse = (p) => (p == null ? "#treasury .money" : p === "reserve" ? "#reserve svg" : `${seat(p)} .coins .money`);

const throwCard = (...args) => fly(fx, ...args);

function payment(from, to, amount, ms) {
  const [a, b] = [at(purse(from)), at(purse(to))];
  const n = Math.min(amount, 7);
  return Promise.all(Array.from({ length: n }, (_, i) =>
    throwCard(h("span", { class: "money" }), a, b, ms * 0.7, { lift: 44 + i * 8, delay: (i * ms * 0.3) / n })));
}

const slot = (p) => {
  const cards = parts.root.querySelectorAll(`${seat(p)} .hand .card:not(.gone)`);
  return cards[cards.length - 1]?.getBoundingClientRect() ?? at(`${seat(p)} .hand`);
};
function claimed(c) {
  if (c.hidden) return card(null, { label: "Challenged" });
  if (c.cards) return h("div", { class: "pair" }, c.cards.map((r) => card(r)));
  if (c.denies && !c.fallen) return card(c.role, { cls: "denied", label: `No ${ROLES[c.role]}` });
  return c.role != null ? card(c.role) : token(c);
}

function token({ verb, side }) {
  const spec = moveOf(verb);
  return h("div", { class: "card plain", "data-side": side, title: spec.name }, icon(side == null ? spec.icon : SIDES[side].toLowerCase()), h("span", { class: "label" }, spec.name));
}

/** One card changes hands, face up if `role` is known. */
const pass = (role, from, to, ms, options = {}) => throwCard(card(role), from, to, ms, { lift: 60, ...options });

/** Two courtiers glare at each other across the screen while everyone holds their breath. */
async function faceOff(e, ms) {
  const table = parts.root.querySelector(".felt").getBoundingClientRect();
  const half = (p, side, mood) => h("div", { class: `half ${side}` }, face(faces[p], mood), h("b", {}, view.you === p ? "You" : view.players[p].name));
  const el = h("div", { class: "faceoff", style: `left:${table.left}px;width:${table.width}px;top:${table.top + table.height * 0.3}px;--time:${ms}ms` },
    half(e.p, "left", "talk"), half(e.against, "right", "shock"), h("strong", {}, "Liar!"));
  fx.append(el);
  await wait(ms);
  el.remove();
}

/** Play one event: change `shown` step by step and animate the difference. */
async function play(e, ms, still) {
  const s = shown;
  const p = s.players[e.p];
  const move = still ? 0 : ms; // reduced motion keeps the pauses but not the travel
  const loud = !still && !document.hidden;
  const rest = async (part) => { render(); await wait(ms * part); };
  const cry = (name) => loud && sound(name);
  if (e.t !== "challenge") s.count += 1; // a challenge enters the log once its answer is known

  switch (e.t) {
    case "start": {
      render();
      cry("deal");
      const n = s.players.length;
      const deals = [];
      for (let i = 0; i < 2 * n; i++) {
        const to = (e.p + i) % n;
        deals.push(throwCard(card(null), at("#deck .card"), at(`${seat(to)} .hand .card:nth-child(${1 + Math.floor(i / n)})`), move * 0.3, { delay: (move * 0.6 * i) / (2 * n) }));
      }
      await Promise.all(deals);
      s.players.forEach((x) => (x.held = 2));
      s.deck -= 2 * n;
      s.hand = s.dealt;
      s.turn = e.p;
      return rest(still ? 1 : 0.1);
    }
    case "act": {
      Object.assign(s, { claim: null, counter: null, stamp: null, turn: e.p, bubble: { p: e.p, text: moveOf(e.verb).says ?? (e.denies ? `No ${ROLES[e.role]} here!` : `I'm the ${ROLES[e.role]}!`) }, moods: { [e.p]: "talk" } });
      if (e.verb === "convert_other") s.bubble.text = "Repent!";
      render();
      cry(e.role == null ? "card" : "claim");
      const from = slot(e.p);
      const changing = e.verb === "convert" ? e.p : e.verb === "convert_other" ? e.target : null;
      const claim = { p: e.p, verb: e.verb, role: e.role, denies: e.denies, target: e.target, side: changing == null ? undefined : 1 - s.players[changing].side };
      const cost = moveOf(e.verb).cost;
      if (cost) { p.coins -= cost; render(); }
      await Promise.all([throwCard(claimed(claim), from, at("#claim"), move * 0.45), cost && payment(e.p, null, cost, move * 0.55)]);
      s.claim = claim;
      if (loud) burst(at("#claim"), e.role == null ? GOLD : TINTS[e.role], { n: 16, speed: 55, life: 0.4 });
      await rest(still ? 1 : 0.45);
      s.moods = {};
      return render();
    }
    case "block": {
      const from = slot(e.p);
      Object.assign(s, { stamp: null, bubble: { p: e.p, text: `I'm the ${ROLES[e.role]}!` }, moods: { [e.p]: "talk" } });
      s.counter = { p: e.p, role: e.role, coming: !still }; // makes room for the second card
      render();
      await throwCard(card(e.role), from, at("#counter"), move * 0.4);
      s.counter = { p: e.p, role: e.role };
      cry("block");
      if (loud) {
        burst(at("#counter"), TINTS[e.role], { n: 22, speed: 70, life: 0.45 });
        shake(parts.root.querySelector("#claim"), 2, 260);
      }
      await rest(still ? 1 : 0.55);
      s.moods = {};
      return render();
    }
    case "challenge": {
      const where = s.counter ? "counter" : "claim";
      const card_ = s.counter ?? s.claim;
      Object.assign(s, { bubble: null, moods: { [e.p]: "talk", [e.against]: "shock" }, stamp: { where, text: "Liar?", kind: "call" } });
      card_.hidden = true; // turned face down until we know
      render();
      cry("challenge");
      if (loud) {
        await faceOff(e, ms * 0.4);
        shake(parts.root.querySelector("#" + where), 1.5, ms * 0.13);
        await wait(ms * 0.13);
      } else await wait(ms * 0.45);
      s.count += 1;
      s.stamp = { where, text: e.honest ? "True!" : "Bluff!", kind: e.honest ? "true" : "false" };
      s.moods = e.honest ? { [e.p]: "shock", [e.against]: "talk" } : { [e.against]: "shock" };
      s.bubble = { p: e.against, text: e.honest ? "Told you so." : "Curses!" };
      if (e.honest) card_.hidden = false;
      if (e.cards) card_.cards = e.cards; // swearing you lack a card is proved by showing all you have
      render();
      cry(e.honest ? "honest" : "bluff");
      if (loud) {
        burst(at("#" + where), e.honest ? ["#57c26b", "#a6e8b0", "#fff4d9"] : ["#e0393e", "#ff9b80", "#fff4d9"], { n: 34, speed: 100, life: 0.6 });
        shake(parts.board, e.honest ? 1 : 2, 260);
      }
      await wait(ms * (still ? 0.55 : 0.25));
      s.stamp = null;
      if (e.honest) {
        // The shown card goes into the deck and a new one comes out.
        render();
        const from = at(`#${where} .card`);
        const swapped = e.cards ?? [e.role];
        await Promise.all(swapped.map((r, i) => throwCard(card(r), from, at("#deck .card"), move * 0.12, { flip: card(null), delay: i * move * 0.04 })));
        await Promise.all(swapped.map((_, i) => throwCard(card(null), at("#deck .card"), slot(e.against), move * 0.1, { delay: i * move * 0.04 })));
        card_.proven = true;
        delete card_.cards;
      } else {
        if (loud) shatter(at(`#${where} .card`), ["#1d2f66", "#2c4590", "#ffc93c", "#fff4d9", "#7c1530"]);
        if (where === "counter") s.counter = null;
        else Object.assign(s.claim, { fallen: true, hidden: false });
        render();
        await wait(move * 0.2);
      }
      s.moods = {};
      s.bubble = null;
      return render();
    }
    case "refund":
    case "gain":
      if (e.source != null) { s.moods = { [e.source]: "shock" }; render(); }
      await payment(e.t === "gain" ? e.source : null, e.p, e.amount, move * 0.75);
      if (e.source === "reserve") s.reserve -= e.amount;
      else if (e.source != null) s.players[e.source].coins -= e.amount;
      p.coins += e.amount;
      s.moods = {};
      cry("coin");
      if (loud) burst(at(purse(e.p)), GOLD, { n: 12, speed: 45, life: 0.45, size: 2 });
      return rest(still ? 1 : 0.25);
    case "blocked":
      s.stamp = { where: "claim", text: "Blocked", kind: "false" };
      cry("block");
      return rest(1);
    case "lose": {
      const mine = view.you === e.p;
      const spot = mine ? s.hand.indexOf(e.role) : -1;
      const from = spot >= 0 ? at(`${seat(e.p)} .hand .card:nth-child(${spot + 1})`) : slot(e.p);
      const hit = s.claim && !s.claim.fallen && s.claim.target === e.p && !s.counter?.proven ? s.claim.verb : null;
      s.moods = { [e.p]: "shock" };
      s.bubble = null;
      render();
      if (loud) {
        if (hit === "assassinate") { cry("slash"); slash(from); flash("#e0393e", 0.25); }
        else if (hit === "coup") { cry("boom"); explode(from); flash("#fff4d9"); shake(parts.root, 3, 420); }
        else cry("lose");
        shake(parts.root.querySelector(`${seat(e.p)} .hand`), 1.5, 240);
        await wait(ms * 0.22);
      }
      if (spot >= 0) s.hand = s.hand.filter((_, i) => i !== spot);
      p.held -= 1;
      p.lost += 1;
      render();
      await throwCard(mine ? card(e.role) : card(null), from, at("#discard .next"), move * 0.42, { flip: mine ? null : card(e.role), lift: 70 });
      s.discard = [...s.discard, { role: e.role, p: e.p }];
      render();
      if (loud) smoke(at("#discard .card:nth-last-child(2)"));
      await wait(ms * (still ? 1 : 0.34));
      s.moods = {};
      return render();
    }
    case "out":
      p.coins = 0;
      cry("out");
      if (loud) smoke(at(`${seat(e.p)} .face`));
      return rest(1);
    case "draw":
    case "exchanged": {
      const out = e.t === "draw";
      const [deck, hand] = [at("#deck .card"), slot(e.p)];
      const [from, to] = out ? [deck, hand] : [hand, deck];
      if (out) s.deck -= e.count;
      render();
      cry("card");
      await Promise.all([0, 0.18].slice(0, e.count).map((late) => throwCard(card(null), from, to, move * 0.6, { delay: move * late })));
      if (!out) s.deck += e.count;
      return rest(still ? 1 : 0.2);
    }
    case "gift":
      await payment(e.p, e.to, e.amount, move * 0.75);
      p.coins -= e.amount;
      s.players[e.to].coins += e.amount;
      cry("coin");
      if (loud) burst(at(purse(e.to)), GOLD, { n: 12, speed: 45, life: 0.45, size: 2 });
      return rest(still ? 1 : 0.25);
    case "convert": {
      const x = s.players[e.target];
      render();
      await payment(e.p, "reserve", e.amount, move * 0.45);
      p.coins -= e.amount;
      s.reserve += e.amount;
      x.side = e.side;
      s.moods = { [e.target]: e.target === e.p ? "talk" : "shock" };
      s.bubble = { p: e.target, text: e.side ? "Down with the crown!" : "Long live the crown!" };
      render();
      cry("honest");
      if (loud) burst(at(`${seat(e.target)} .allegiance`), SIDE_TINTS[e.side], { n: 30, speed: 80, life: 0.6 });
      await wait(ms * (still ? 1 : 0.5));
      Object.assign(s, { moods: {}, bubble: null });
      return render();
    }
    // Cards passing between players. Their faces show only to those who may see them.
    case "show":
      s.moods = { [e.p]: "shock" };
      render();
      cry("card");
      await pass(e.role, slot(e.p), at(`${seat(e.to)} .face`), move * 0.55);
      s.moods = {};
      return rest(still ? 1 : 0.35);
    case "returned":
      render();
      cry("card");
      await pass(e.role, at(`${seat(e.p)} .face`), slot(e.against), move * 0.55);
      return rest(still ? 1 : 0.35);
    case "replaced":
      s.moods = { [e.against]: "shock" };
      render();
      cry("card");
      await pass(e.role, at(`${seat(e.p)} .face`), at("#deck .card"), move * 0.35);
      await pass(null, at("#deck .card"), slot(e.against), move * 0.35);
      s.moods = {};
      return rest(still ? 1 : 0.3);
    case "handed":
    case "donate": {
      if (e.coin) {
        await payment(e.p, e.to, 1, move * 0.7);
        p.coins -= 1;
        s.players[e.to].coins += 1;
        cry("coin");
        return rest(still ? 1 : 0.3);
      }
      const from = slot(e.p);
      if (view.you === e.p) {
        const gone = s.hand.indexOf(e.role);
        s.hand = s.hand.filter((_, i) => i !== gone);
      }
      p.held -= 1;
      render();
      cry("card");
      await pass(e.role, from, at(`${seat(e.to)} .face`), move * 0.6);
      return rest(still ? 1 : 0.25);
    }
    case "dealt":
    case "shared": {
      const takers = e.t === "dealt" ? [e.to] : e.to;
      const from = at(`${seat(e.p)} .face`);
      render();
      cry("deal");
      if (e.t === "shared") await pass(null, at("#deck .card"), from, move * 0.2);
      const space = (q) => at(`${seat(q)} .hand .gone`) ?? slot(q);
      await Promise.all([...takers.map((q, i) => pass(e.role, from, space(q), move * 0.45, { delay: i * move * 0.08 })), pass(null, from, at("#deck .card"), move * 0.45, { delay: takers.length * move * 0.08 })]);
      for (const q of takers) {
        s.players[q].held += 1;
        if (q === view.you && e.role != null) s.hand = [...s.hand, e.role];
      }
      if (e.t === "dealt") s.deck += 1;
      return rest(still ? 1 : 0.2);
    }
    case "united":
      s.united = e.now;
      cry("blocked");
      if (loud) shake(parts.rivals, 1.5, 300);
      return rest(1);
    case "win": {
      Object.assign(s, { claim: null, counter: null, stamp: null, turn: e.p, bubble: null, moods: { [e.p]: "talk" } });
      const glory = view.you == null || view.you === e.p;
      cry(glory ? "win" : "defeat");
      render();
      if (loud) {
        if (glory) confetti();
        const table = parts.root.querySelector(".felt").getBoundingClientRect();
        const banner = h("div", { class: "fanfare", style: `left:${table.left}px;width:${table.width}px;top:${table.top + table.height * 0.34}px` },
          icon("role-0"), h("strong", {}, view.you === e.p ? "Victory!" : `${view.players[e.p].name} wins`));
        fx.append(banner);
      }
      return wait(ms);
    }
  }
}

// --- Drawing ----------------------------------------------------------------------
/** Rebuild an element only if what it shows has changed, so nothing moves under a click. */
const drawn = new WeakMap();
function fill(el, key, build) {
  const now = JSON.stringify(key);
  if (drawn.get(el) === now) return false;
  drawn.set(el, now);
  el.replaceChildren(...[build()].flat(Infinity).filter((x) => x || x === 0));
  return true;
}
const section = (name, key, build) => fill(parts[name], key, build);

/** The seats stay in place for a whole game, so faces can blink and bubbles can pop. */
function buildSeats() {
  const n = view.players.length;
  const make = (p) => {
    const el = { root: h("div", { class: "rival", "data-seat": p }), allegiance: h("div", { class: "allegiance" }), face: face(faces[p]), pointer: h("div", { class: "pointer" }, icon("arrow")) };
    for (const part of ["bubble", "hand", "plate", "pick"]) el[part] = h("div", { class: part });
    el.root.append(el.pointer, el.face, el.bubble, h("div", { class: "nameplate" }, el.plate, view.game === "expansion" && el.allegiance), el.hand, el.pick);
    return el;
  };
  parts.seats = view.players.map((_, p) => make(p));
  const order = Array.from({ length: n }, (_, k) => ((view.you ?? 0) + k) % n).filter((p) => p !== view.you);
  parts.rivals.className = `rivals n${order.length}`;
  parts.rivals.replaceChildren(...order.map((p) => parts.seats[p].root));
  parts.me.replaceChildren();
  if (view.you == null) return;
  const mine = parts.seats[view.you];
  mine.root.className = "seat";
  const side = h("div", { class: "portrait" });
  side.append(mine.pointer, mine.face, mine.bubble, mine.plate.parentElement);
  mine.root.replaceChildren(side, mine.hand);
  parts.me.append(mine.root);
}

function render() {
  if (!parts || !view || !shown || !parts.seats.length) return;
  const idle = !busy && !queue.length;
  const say = narrator(view);
  document.title = idle && view.prompt && answered !== view.window ? "Your move · CoupBot" : "CoupBot";
  drawBar(idle);
  drawRivals(idle);
  drawCentre(say);
  drawSpeech(idle, say);
  drawMe(idle);
  drawPrompt(idle, say);
  drawLog(say);
}

function drawBar() {
  section("bar", [view.canAdvise, view.advice, view.speed, view.host, soundOn()], () => [
    h("h1", {}, "CoupBot"),
    view.canAdvise && button("Advice", () => tools.send({ type: "advice", on: !view.advice }), "plain", { "aria-pressed": String(view.advice), title: "Show how often the bot would make each move in your place" }),
    view.host && h("label", { class: "speed" }, "Speed", h("select", { onchange: (e) => tools.send({ type: "speed", to: e.target.value }) },
      Object.entries(PACE_LABELS).map(([k, v]) => h("option", { value: k, selected: k === view.speed }, v)))),
    button(icon(soundOn() ? "sound" : "mute"), () => { setSound(!soundOn()); render(); }, "plain square", { "aria-pressed": String(soundOn()), "aria-label": "Sound", title: soundOn() ? "Sound is on" : "Sound is off" }),
    button("Rules", () => showRules(view.game, view.roles), "plain"),
    button("Leave", tools.leave, "plain")]);
}

/** The parts every seat has, mine included. */
function drawSeat(p, idle) {
  const el = parts.seats[p];
  const now = shown.players[p];
  const over = view.phase === "over" && idle;
  const out = now.held === 0 && shown.count > 1;
  const won = over && view.winner === p;
  const thinking = idle && !over && p !== view.you && view.waiting.includes(p);
  const base = p === view.you ? "seat" : "rival";
  el.root.className = [base, shown.turn === p && !out && "turn", out && !won && "out", shown.claim?.target === p && !shown.claim.fallen && "aimed", won && "won"].filter(Boolean).join(" ");
  const mood = won ? "talk" : shown.moods[p] ?? (out ? "shock" : "idle");
  if (!el.face.classList.contains(mood)) el.face.className = `face ${mood}`;
  const text = shown.bubble?.p === p ? shown.bubble.text : thinking ? "..." : "";
  el.bubble.className = `bubble ${text ? "" : "empty"} ${text === "..." ? "dots" : ""}`;
  fill(el.bubble, text, () => (text === "..." ? [h("i"), h("i"), h("i")] : text ? h("span", {}, text) : []));
  const away = view.players[p].away;
  if (now.side != null) {
    el.root.dataset.side = now.side;
    fill(el.allegiance, now.side, () => { el.allegiance.title = SIDES[now.side]; return [icon(SIDES[now.side].toLowerCase()), h("span", { class: "sr" }, SIDES[now.side])]; });
  }
  fill(el.plate, [now.coins, out, won, away], () => [
    (won || (out && !won)) && icon(won ? "role-0" : "skull"),
    h("b", { class: p === view.you ? "you" : "" }, view.players[p].name), away && h("small", {}, "away"), (!out || won || now.coins > 0) && purseOf(now.coins)]);
  return { el, over, out };
}

function drawRivals(idle) {
  const targets = idle && choosing ? view.prompt?.actions.filter((o) => moveOf(o.verb) === MOVES[choosing]) : null;
  view.players.forEach((player, p) => {
    if (p === view.you) return;
    const { el, over } = drawSeat(p, idle);
    const hand = over ? player.hand : null;
    fill(el.hand, [shown.players[p].held, hand], () => {
      const cards = hand ? hand.map((r) => card(r)) : Array.from({ length: shown.players[p].held }, () => card(null));
      return [cards, Array.from({ length: Math.max(0, 2 - cards.length) }, () => h("div", { class: "card gone" }))];
    });
    const id = targets?.find((o) => o.target === p)?.id;
    fill(el.pick, id ?? null, () => (id == null ? [] : h("button", { type: "button", "aria-label": `Choose ${player.name}`, onclick: () => act(id) })));
  });
}

const purseOf = (n) => h("span", { class: "coins", "aria-label": coins(n) }, h("i", { class: "money" }), h("span", {}, n));

function drawCentre(say) {
  const s = shown;
  const stamp = (where) => s.stamp?.where === where && h("span", { class: "stamp " + s.stamp.kind }, s.stamp.text);
  const spot = (id, c, who) => h("div", { class: "spot", id },
    c && [h("div", { class: `played ${c.fallen ? "fallen" : ""} ${c.proven ? "proven" : ""} ${c.coming ? "coming" : ""}` }, claimed(c), stamp(id)), h("small", {}, who)]);
  section("centre", [s.deck, s.discard, s.claim, s.counter, s.stamp, s.reserve], () => [
    h("div", { class: "supply" },
      h("div", { id: "deck", title: `${s.deck} cards in the deck` }, h("div", { class: "pile", style: `--layers:${Math.min(4, Math.ceil(s.deck / 3))}` }, card(null, { label: "The deck" })), h("small", {}, `Deck · ${s.deck}`)),
      h("div", { id: "treasury" }, h("div", { class: "heap" }, Array.from({ length: 6 }, () => h("i", { class: "money" }))), h("small", {}, "Treasury")),
      view.game === "expansion" && h("div", { id: "reserve", class: s.reserve ? "" : "bare", title: "Coins paid for changing sides" }, icon("chest"), h("small", {}, `Reserve · ${s.reserve}`))),
    h("div", { class: "spotlight" + (s.counter ? " two" : "") },
      spot("claim", s.claim, s.claim && (s.claim.role == null ? say.Name(s.claim.p) : say.does(s.claim.p, ...claimWords(s.claim)))),
      spot("counter", s.counter, s.counter && (say.does(s.counter.p, ...(s.counter.proven ? ["had it", "had it"] : ["block", "blocks"]))))),
    h("div", { id: "discard" },
      h("div", { class: "spread", style: `--n:${s.discard.length}` },
        s.discard.map((d) => card(d.role, { label: `${ROLES[d.role]}, lost by ${say.name(d.p)}` })), h("div", { class: "card next" })),
      h("small", {}, s.discard.length ? `Discarded · ${s.discard.length}` : "Discarded"))]);
}

function claimWords(c) {
  if (c.denies) return c.proven ? ["had none", "had none"] : c.fallen ? ["had it", "had it"] : ["deny it", "denies it"];
  return c.proven ? ["had it", "had it"] : ["claim", "claims"];
}

const line = (words, cls = "") => h("h2", { class: cls }, h("span", {}, words));

function drawSpeech(idle, say) {
  const q = view.pending;
  const others = view.waiting.filter((p) => !say.me(p));
  const over = view.phase === "over" && idle;
  section("speech", [idle, idle ? [view.window, others, over] : [current, shown.stamp?.kind === "call"]], () => {
    if (!idle) return line(!current ? "" : shown.stamp?.kind === "call" ? say.dares(current) : say.tell(current));
    if (over) return line(say.does(view.winner, "win!", "wins!"));
    const mine = q.actor === view.you;
    const claim = view.log.findLast((e) => e.t === (q.phase === "challenge_block" ? "block" : "act"));
    const words = {
      turn: () => (mine ? "Your turn" : [say.Name(q.actor), " is deciding"]),
      lose: () => (mine ? "Choose a card to lose" : [say.Name(q.actor), " must lose a card"]),
      exchange: () => (mine ? `Put ${q.toReturn === 2 ? "two cards" : "one card"} back` : [say.Name(q.actor), " is choosing cards"]),
      show: () => (mine ? ["Choose a card to show ", say.who(q.target === view.you ? view.turn : q.target)] : [say.Name(q.actor), " is choosing a card to show"]),
      verdict: () => (mine ? ["Should ", say.who(q.target), " keep this card?"] : [say.Name(q.actor), " ", q.actor === view.you ? "are" : "is", " looking at ", say.me(q.target) ? "your card" : [say.who(q.target), "'s card"]]),
      hand_over: () => (mine ? ["Choose a card to hand ", say.who(view.turn)] : [say.Name(q.actor), " is choosing a card to hand over"]),
      deal_target: () => (mine ? ["Choose the card ", say.who(q.target), " gets"] : [say.Name(q.actor), " is choosing cards"]),
      deal_deck: () => (mine ? "Choose the card that goes in the deck" : [say.Name(q.actor), " is choosing cards"]),
      donate: () => (view.prompt ? ["Give ", say.who(view.turn), " a card or a coin"] : ["Everyone owes ", say.who(view.turn), " a card or a coin"]),
      add: () => (mine ? "Add one of your own cards" : [say.Name(q.actor), " is choosing cards"]),
      take: () => (mine ? "Choose the card you keep" : [say.Name(q.actor), " is choosing cards"]),
    }[q.phase] ?? (() => say.tell(claim));
    return [line(words(), mine || (q.phase === "donate" && view.prompt) ? "ready" : ""),
      others.length > 0 && q.phase !== "turn" && h("p", { class: "muted" }, `Waiting for ${say.list(others)}`)];
  });
}

function drawMe(idle) {
  if (view.you == null) return;
  const { el } = drawSeat(view.you, idle);
  const choose = Boolean(idle && view.prompt && answered !== view.window && PICK_A_CARD[view.pending?.phase]);
  const hand = idle && view.prompt ? view.prompt.hand : shown.hand;
  const tip = choose ? favourite() : null;
  parts.root.classList.toggle("asked", Boolean(idle && view.prompt && answered !== view.window));
  el.hand.className = `hand ${hand.length > 2 ? "four" : ""} ${choose ? "choose" : ""}`;
  fill(el.hand, [hand, choose, tip, view.window * choose], () => {
    const cards = hand.map((r) => pickable(r, choose, tip));
    return [cards, Array.from({ length: Math.max(0, 2 - cards.length) }, () => h("div", { class: "card gone" }))];
  });
}

// Questions answered by clicking a card, with a hint to go under the headline.
const PICK_A_CARD = {
  lose: "Pick one of your cards. Everyone will see it.",
  exchange: "Pick from your cards. The others stay in your hand.",
  show: "Pick one of your cards. Nobody else will see it.",
  hand_over: "Pick one of your cards. You will get one back.",
  donate: "Pick one of your cards and you will get a random one back.",
  deal_target: "Pick one of these or one of your own cards.",
  deal_deck: "You keep the cards that are left.",
  add: "It joins the cards you were given. Next you choose which one to keep.",
  take: "The rest are shuffled with one from the deck and dealt back.",
};
const optionFor = (role) => view.prompt.actions.find((o) => o.role === role && o.verb !== "block");
/** The card the bot would pick, if it is giving advice. */
const favourite = () => (view.advice ? view.prompt.actions.reduce((x, y) => (y.advice > x.advice ? y : x)).role : null);

/** A card that answers the question when clicked, if it is one of the answers. */
function pickable(role, choose, tip) {
  const option = choose && optionFor(role);
  return card(role, option ? { onclick: () => act(option.id), cls: role === tip ? "tip" : "" } : {});
}

/** Cards laid out beside your hand: received from others or drawn from the deck. */
function tray(say, choose) {
  const { tray: cards } = view.prompt;
  const origin = (from) => (from === "deck" ? "From the deck" : say.me(from) ? "Your own" : view.players[from].name);
  return cards.length > 0 && h("div", { class: "tray" }, cards.map((c) => h("figure", {}, pickable(c.role, choose, choose ? favourite() : null), h("figcaption", {}, origin(c.from)))));
}

function actionButton({ name: label, effect, role, side, icon: glyph, truth, proof, advice, favourite, disabled, onclick }) {
  return h("button", { class: `action ${favourite ? "favourite" : ""}`, type: "button", disabled, onclick },
    h("span", { class: "emblem", "data-role": role, "data-side": side }, icon(side != null ? SIDES[side].toLowerCase() : role == null ? glyph : "role-" + role)),
    h("span", { class: "what" }, h("b", {}, label), h("span", {}, effect)),
    truth != null && h("span", { class: "truth " + (truth ? "yes" : "no"), title: proof ?? (truth ? "You hold this card" : "You do not hold this card") }, truth ? "True" : "Bluff"),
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
  const best = Math.max(...options.map((o) => o.advice ?? -1));
  const extras = (o) => ({ advice: o.advice, favourite: view.advice && o.advice === best, onclick: () => act(o.id) });
  if (PICK_A_CARD[q.phase]) {
    const coin = options.find((o) => o.verb === "give_coin");
    return [tray(say, true), h("p", { class: "muted" }, PICK_A_CARD[q.phase], coin && " Or:"),
      coin && h("div", { class: "actions few" }, actionButton({ name: "Give a coin", effect: "Keep your cards", icon: "coin", ...extras(coin) }))];
  }
  if (q.phase === "verdict") {
    const [keep, swap] = ["pass", "replace"].map((verb) => options.find((o) => o.verb === verb));
    return h("div", { class: "verdict" }, tray(say, false), h("div", { class: "actions few" },
      actionButton({ name: "Let them keep it", effect: "Hand it back", icon: "hand", ...extras(keep) }),
      actionButton({ name: "Make them swap it", effect: "They draw a new card", icon: "cards", ...extras(swap) })));
  }
  if (q.phase === "turn") {
    const roleOf = (spec) => spec.roles?.find((r) => view.roles.includes(r));
    if (choosing) {
      const spec = MOVES[choosing];
      const target = (o) => {
        if (o.verb === "exchange") return actionButton({ name: "Swap a card", effect: "With the deck", role: roleOf(spec), advice: o.advice, onclick: () => act(o.id) });
        const p = o.target ?? view.you;
        const { name, coins: money, held, side } = view.players[p];
        const common = { advice: o.advice, onclick: () => act(o.id) };
        if (choosing === "convert") return actionButton({ name: p === view.you ? "Yourself" : name, effect: `Pay ${p === view.you ? "1 coin" : "2 coins"}`, side: 1 - side, ...common });
        return actionButton({ name, effect: o.verb === "examine" ? "Look at a card" : `${coins(money)}, ${held} card${held === 1 ? "" : "s"}`, role: roleOf(spec), icon: spec.icon, ...common });
      };
      return [h("div", { class: "choice" }, h("h3", {}, `${spec.name}: ${spec.ask ?? "choose a rival"}`), button("Back", () => { choosing = null; render(); })),
        h("div", { class: "actions" }, options.filter((o) => moveOf(o.verb) === spec).map(target))];
    }
    const grouped = movesInPlay().map((verb) => {
      const spec = MOVES[verb];
      const matching = options.filter((o) => moveOf(o.verb) === spec);
      return { verb, spec, matching, advice: options[0].advice != null && matching.length ? matching.reduce((sum, o) => sum + o.advice, 0) : null };
    });
    const top = Math.max(...grouped.map((x) => x.advice ?? -1));
    const mine = view.players[view.you];
    // Some buttons depend on the state of the table.
    const special = {
      convert: { side: mine.side },
      embezzle: { effect: view.reserve ? `Take ${coins(view.reserve)}` : "Empty", truth: !have(view.roles[0]), proof: have(view.roles[0]) ? `You do hold the ${ROLES[view.roles[0]]}` : `You have no ${ROLES[view.roles[0]]}` },
      gamble: { effect: mine.coins ? `Win ${coins(Math.min(5, mine.coins))}` : "You have no coins" },
    };
    return h("div", { class: `actions ${grouped.length > 8 ? "many" : ""}` }, grouped.map(({ verb, spec, matching, advice }) => actionButton({
      ...spec, role: roleOf(spec), truth: have(roleOf(spec)), ...(special[verb] ?? {}), advice, favourite: advice != null && advice === top, disabled: !matching.length,
      onclick: () => {
        if (matching.length === 1 && !["convert", "inquire"].includes(verb)) return act(matching[0].id);
        choosing = verb;
        render();
      },
    })));
  }
  const role = q.phase === "challenge_block" ? q.blockRole : q.role;
  const claimant = q.phase === "challenge_block" ? q.blocker : view.turn;
  return h("div", { class: "actions few" }, options.map((o) => {
    const extra = extras(o);
    if (o.verb === "pass") return actionButton({ name: "Let it go", effect: q.phase === "challenge_block" ? "Accept the block" : "Do nothing", icon: "hand", ...extra });
    if (o.verb === "challenge") return actionButton({ name: "Challenge", effect: `Say ${say.name(claimant)} ${q.denies && q.phase === "challenge" ? `has ${a(role)}` : "has no"} ${ROLES[role]}`, icon: "swords", ...extra });
    return actionButton({ name: `Block as ${ROLES[o.role]}`, effect: "Stop it", role: o.role, truth: have(o.role), ...extra });
  }));
}

const MARKS = { block: "shield", challenge: "swords", refund: "coin", gain: "coin", blocked: "shield", lose: "cards", out: "cross", draw: "cards", exchanged: "cards", win: "role-0", start: "cards",
  gift: "coin", show: "role-5", returned: "hand", replaced: "cards", handed: "cards", dealt: "cards", donate: "cards", shared: "cards", united: "swords" };
const markOf = (e) => (e.t === "convert" ? SIDES[e.side].toLowerCase() : e.coin ? "coin" : MARKS[e.t]);

/** The chronicle: one block per turn, each event with its own mark. */
function drawLog(say) {
  const changed = section("log", [view.round, shown.count], () => byTurn(view.log.slice(0, shown.count)).map((turn, i, all) => {
    const [first, ...rest] = turn.events;
    const latest = i === all.length - 1;
    const failed = rest.some((e) => e.t === "blocked" || (e.t === "challenge" && !e.honest && e.against === first.p && !rest.some((x) => x.t === "block" && x.p === first.p)));
    const head = first.t === "act"
      ? h("div", { class: "head" }, h("span", { class: "emblem", "data-role": first.role }, icon(first.denies ? "chest" : first.role != null ? "role-" + first.role : moveOf(first.verb).icon ?? "reformist")), h("p", {}, say.tell(first)))
      : h("div", { class: "head" }, h("p", { class: "muted" }, say.tell(first)));
    return h("li", { class: `entry ${latest ? "latest" : ""} ${failed ? "failed" : ""}` }, head,
      rest.length > 0 && h("ul", {}, rest.map((e) => h("li", { class: `note ${e.t}` }, icon(markOf(e)), h("p", {}, say.tell(e)),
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
