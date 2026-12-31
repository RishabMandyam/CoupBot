// The browser side. The server sends a full picture after every change ("view");
// this file turns that picture into the page and sends clicks back.

const ROLES = ["Duke", "Assassin", "Captain", "Ambassador", "Contessa"];
const RULES = [
  ["Take 3 coins", "Foreign aid"],
  ["Pay 3 coins: a rival loses a card", "Nothing"],
  ["Steal 2 coins from a rival", "Stealing"],
  ["Draw 2 cards, put 2 back", "Stealing"],
  ["Nothing", "Assassination"],
];
// In a fixed order, so every action keeps its place from turn to turn.
const TURN_ACTIONS = [
  { verb: "income", name: "Income", effect: "Take 1 coin", icon: "coin" },
  { verb: "foreign_aid", name: "Foreign aid", effect: "Take 2 coins", icon: "coin" },
  { verb: "tax", name: "Tax", effect: "Take 3 coins", role: 0 },
  { verb: "steal", name: "Steal", effect: "Take 2 from a rival", role: 2 },
  { verb: "exchange", name: "Exchange", effect: "Swap with the deck", role: 3 },
  { verb: "assassinate", name: "Assassinate", effect: "Costs 3 coins", role: 1 },
  { verb: "coup", name: "Coup", effect: "Costs 7 coins", icon: "swords" },
];

const app = document.getElementById("app");
const store = {
  get: (k) => { try { return localStorage.getItem("coupbot:" + k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem("coupbot:" + k, v); } catch { /* private window */ } },
};

let socket = null;
let view = null;
let code = null;
let choosing = null; // the targeted action whose victim is being picked
let answered = -1; // the question we already replied to
let shareOrigin = null;
let lastCoins = [];
let logOpen = window.matchMedia("(min-width: 60rem)").matches;

// --- Building elements ------------------------------------------------------
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat().filter((c) => c != null && c !== false));
  return el;
}
function icon(id) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + id);
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}
function card(role, { lost = false, onclick = null } = {}) {
  if (role == null) return h("div", { class: "card back", role: "img", "aria-label": "Hidden card" }, h("div", { class: "face" }));
  const face = h("div", { class: "face", "data-role": role }, icon("role-" + role), h("span", { class: "label" }, ROLES[role]));
  if (onclick) return h("button", { class: "card", onclick, "aria-label": `Choose ${ROLES[role]}` }, face);
  return h("div", { class: lost ? "card lost" : "card", role: "img", title: ROLES[role], "aria-label": ROLES[role] + (lost ? ", lost" : "") }, face);
}
const button = (label, onclick, cls = "", props = {}) => h("button", { class: "btn " + cls, type: "button", onclick, ...props }, label);

let toastTimer;
function toast(message, sticky = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  clearTimeout(toastTimer);
  if (!sticky) toastTimer = setTimeout(() => (el.textContent = ""), 4500);
}

// --- Words --------------------------------------------------------------------
const isMe = (p) => view.you === p;
const name = (p) => (isMe(p) ? "you" : view.players[p].name);
const Name = (p) => (isMe(p) ? "You" : view.players[p].name);
const does = (p, you, they) => `${Name(p)} ${isMe(p) ? you : they}`;
const coins = (n) => `${n} coin${n === 1 ? "" : "s"}`;
const a = (role) => (role === 1 || role === 3 ? "an " : "a ") + ROLES[role];
const BLOCKED = { foreign_aid: "foreign aid", steal: "the theft", assassinate: "the assassination" };

function list(seats) {
  const names = seats.map(name);
  return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names.at(-1);
}

function sentence(e) {
  const p = e.p;
  switch (e.t) {
    case "start": return does(p, "go first", "goes first");
    case "act": return {
      income: () => does(p, "take income", "takes income"),
      foreign_aid: () => does(p, "ask for foreign aid", "asks for foreign aid"),
      tax: () => does(p, "claim the Duke to collect tax", "claims the Duke to collect tax"),
      exchange: () => does(p, "claim the Ambassador to swap cards", "claims the Ambassador to swap cards"),
      steal: () => does(p, "claim", "claims") + ` the Captain to steal from ${name(e.target)}`,
      assassinate: () => does(p, "send", "sends") + ` an Assassin after ${name(e.target)}`,
      coup: () => does(p, "launch", "launches") + ` a coup against ${name(e.target)}`,
    }[e.verb]();
    case "block": return does(p, "claim", "claims") + ` the ${ROLES[e.role]} to block ${BLOCKED[e.verb]}`;
    case "challenge": return e.honest
      ? `${does(p, "challenge", "challenges")} ${name(e.against)}, but the ${ROLES[e.role]} was real`
      : `${does(p, "catch", "catches")} ${name(e.against)} bluffing the ${ROLES[e.role]}`;
    case "refund": return does(p, "get", "gets") + ` ${coins(e.amount)} back`;
    case "blocked": return `The block stands`;
    case "lose": return does(p, "lose", "loses") + " " + a(e.role);
    case "out": return does(p, "are out", "is out");
    case "gain": return does(p, "take", "takes") + ` ${coins(e.amount)}` + (e.source == null ? "" : ` from ${name(e.source)}`);
    case "exchanged": return does(p, "put two cards back", "puts two cards back");
    case "win": return does(p, "win the game", "wins the game");
  }
  return "";
}

/** What each player has said since the current turn began. */
function speech() {
  const said = {};
  for (let i = view.log.length - 1; i >= 0; i--) {
    const e = view.log[i];
    if (!(e.p in said)) {
      if (e.t === "act") said[e.p] = e.role == null ? { text: { income: "Income", foreign_aid: "Foreign aid", coup: "Coup!" }[e.verb] } : { text: ROLES[e.role], role: e.role };
      if (e.t === "block") said[e.p] = { text: `Block: ${ROLES[e.role]}`, role: e.role };
      if (e.t === "challenge") said[e.p] = { text: "Challenge!" };
    }
    if (e.t === "act") break;
  }
  return said;
}

function headline() {
  const { pending: q, log } = view;
  if (view.phase === "over") return does(view.winner, "win!", "wins!");
  const mine = view.waiting.includes(view.you);
  if (q.phase === "turn") return isMe(q.actor) ? "Your turn" : `${Name(q.actor)} is deciding`;
  if (q.phase === "lose") return isMe(q.actor) ? "You must lose a card" : `${Name(q.actor)} must lose a card`;
  if (q.phase === "exchange") return isMe(q.actor) ? `Put ${q.toReturn === 2 ? "two cards" : "one more card"} back` : `${Name(q.actor)} is choosing cards`;
  const claim = log.findLast((e) => e.t === (q.phase === "challenge_block" ? "block" : "act"));
  if (q.phase === "block" && mine && isMe(q.target)) {
    return q.verb === "steal" ? `${Name(view.turn)} is stealing from you` : `${Name(view.turn)}'s Assassin is coming for you`;
  }
  return sentence(claim);
}

// --- Screens ------------------------------------------------------------------
function nameField() {
  const input = h("input", { type: "text", id: "name", maxlength: 16, autocomplete: "nickname", value: store.get("name") || "" });
  return [h("label", { for: "name" }, "Your name", input), () => {
    const value = input.value.trim() || "Guest";
    store.set("name", value);
    return value;
  }];
}

function stepper(value, min, max, unit, onchange) {
  const out = h("output", {});
  const less = button("−", () => set(value - 1), "", { "aria-label": `Fewer ${unit}s` });
  const more = button("+", () => set(value + 1), "", { "aria-label": `More ${unit}s` });
  const show = () => {
    out.textContent = `${value} ${unit}${value === 1 ? "" : "s"}`;
    less.disabled = value <= min;
    more.disabled = value >= max;
  };
  const set = (v) => { value = Math.max(min, Math.min(max, v)); show(); onchange(value); };
  show();
  return h("div", { class: "stepper" }, less, out, more);
}

async function createRoom() {
  const response = await fetch("/api/rooms", { method: "POST" });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error);
  return body.code;
}

function showHome(joinCode = null) {
  document.title = "CoupBot";
  const [field, saveName] = nameField();
  let bots = Number(store.get("bots")) || 1;

  const open = (then) => async () => {
    saveName();
    try {
      code = await createRoom();
      history.pushState(null, "", "/r/" + code);
      connect(then);
    } catch (error) {
      toast(error.message || "The server did not answer. Is it still running?");
    }
  };
  const join = (target) => {
    const wanted = target.trim().toUpperCase();
    if (!/^[A-Z]{4}$/.test(wanted)) return toast("Table codes are four letters.");
    saveName();
    code = wanted;
    history.pushState(null, "", "/r/" + code);
    connect();
  };

  const codeInput = h("input", { type: "text", maxlength: 4, placeholder: "Table code", "aria-label": "Table code", autocomplete: "off", autocapitalize: "characters" });
  const choices = joinCode
    ? h("form", { class: "choices", onsubmit: (e) => { e.preventDefault(); join(joinCode); } },
        h("section", {}, h("h2", {}, `Join table ${joinCode}`), field, h("button", { class: "btn solid" }, "Take a seat")))
    : h("div", { class: "choices" },
        field,
        h("section", {},
          h("h2", {}, "Play the bot"),
          h("div", { class: "row" },
            stepper(bots, 1, 5, "bot", (v) => { bots = v; store.set("bots", v); }),
            button("Deal me in", open(() => { send({ type: "bots", count: bots }); send({ type: "start" }); }), "solid"))),
        h("section", {},
          h("h2", {}, "Play with friends"),
          button("Open a table", open(() => send({ type: "bots", count: 1 }))),
          h("form", { class: "join-row", onsubmit: (e) => { e.preventDefault(); join(codeInput.value); } }, codeInput, h("button", { class: "btn" }, "Join"))));

  app.replaceChildren(h("div", { class: "home" },
    h("div", {},
      h("h1", {}, "CoupBot"),
      h("p", { class: "intro" }, "Bluff against a bot that taught itself to play Coup by playing itself millions of times."),
      h("div", { class: "fan", "aria-hidden": "true" }, ROLES.map((_, r) => card(r)))),
    choices));
}

function showLobby() {
  document.title = `Table ${view.code} · CoupBot`;
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  const origin = local ? shareOrigin : location.origin;
  const link = origin && `${origin}/r/${view.code}`;
  const people = view.members.filter((m) => !m.bot).length;
  const bots = view.members.length - people;
  app.replaceChildren(h("div", { class: "lobby" },
    h("div", {}, h("h1", {}, "Your table"), h("p", { class: "code", "aria-label": `Table code ${[...view.code].join(" ")}` }, view.code)),
    link
      ? h("div", { class: "link" }, h("code", {}, link), button("Copy link", async () => {
          try { await navigator.clipboard.writeText(link); toast("Link copied"); } catch { toast("Could not copy. Select the link instead."); }
        }))
      : h("p", { class: "muted" }, "Only this computer can join. To let friends in, stop the server and start it again with --share."),
    h("ul", { class: "members" }, view.members.map((m) => h("li", {}, m.name, h("span", { class: "note" }, m.me ? "you" : m.bot ? "bot" : m.here ? "" : "away")))),
    view.host
      ? [h("div", { class: "row" }, h("span", {}, "Bots at the table"), stepper(bots, 0, 6 - people, "bot", (count) => send({ type: "bots", count }))),
         h("div", { class: "row start" }, button("Start the game", () => send({ type: "start" }), "solid", { disabled: view.members.length < 2 }), button("Leave", leave, "plain"))]
      : [h("p", { class: "muted" }, "Waiting for the host to start."), h("div", {}, button("Leave", leave, "plain"))]));
}

function rival(p, said, targets) {
  const player = view.players[p];
  const out = player.held === 0;
  const says = said[p];
  const waiting = view.waiting.includes(p) && view.pending;
  const target = targets?.find((o) => o.target === p);
  const shown = [
    ...(player.hand ? player.hand.map((r) => card(r)) : Array.from({ length: Math.min(player.held, 2) }, () => card(null))),
    ...player.lost.map((r) => card(r, { lost: true })),
  ];
  const bumped = lastCoins[p] !== undefined && lastCoins[p] !== player.coins;
  return h(target ? "button" : "div", {
    class: `rival${view.turn === p && view.phase === "playing" ? " turn" : ""}${out ? " out" : ""}`,
    onclick: target && (() => act(target.id)),
  },
    h("span", { class: "says" + (says ? "" : " empty"), "data-role": says?.role }, says?.text ?? "…"),
    h("div", { class: "hand" }, shown),
    h("div", { class: "who" }, player.name, h("small", {}, out ? "out" : waiting ? "thinking" : player.away ? "bot filling in" : player.bot ? "bot" : "")),
    h("span", { class: "coins" + (bumped ? " bump" : ""), "aria-label": coins(player.coins) }, icon("coin"), player.coins));
}

function actionButton({ name: label, effect, role, icon: glyph, advice, favourite, disabled, onclick }) {
  return h("button", { class: "action" + (favourite ? " favourite" : ""), type: "button", disabled, onclick },
    h("span", { class: "icon", "data-role": role }, icon(role == null ? glyph : "role-" + role)),
    h("span", { class: "what" }, h("b", {}, label), h("span", {}, effect)),
    advice != null && h("span", { class: "advice", "aria-label": `The bot would do this ${Math.round(advice * 100)}% of the time` }, `${Math.round(advice * 100)}%`));
}

function promptPanel() {
  if (view.phase === "over") return null;
  if (view.you == null) return h("p", { class: "muted" }, "You are watching. You will be dealt in next game.");
  if (view.players[view.you].held === 0) return h("p", { class: "muted" }, "You are out. The others are playing on.");
  if (!view.prompt || answered === view.window) {
    return h("p", { class: "muted" }, answered === view.window && view.waiting.length ? `Waiting for ${list(view.waiting.filter((p) => !isMe(p))) || "the table"}.` : "");
  }

  const options = view.prompt.actions;
  const hand = view.players[view.you].hand;
  const have = (role) => hand.includes(role);
  const best = Math.max(...options.map((o) => o.advice ?? -1));
  const honesty = (role) => (have(role) ? "You have it" : "Bluff");
  const q = view.pending;

  if (q.phase === "lose" || q.phase === "exchange") {
    const tip = view.advice && options.find((o) => o.advice === best);
    return h("p", {}, q.phase === "lose" ? "Choose the card you will turn face up." : "Choose from your cards. The rest stay in your hand.", tip ? ` The bot would pick the ${ROLES[tip.role]}.` : "");
  }

  if (q.phase === "turn") {
    if (choosing) {
      const targets = options.filter((o) => o.verb === choosing);
      const spec = TURN_ACTIONS.find((x) => x.verb === choosing);
      return [
        h("h3", {}, `${spec.name}: choose a rival`),
        h("div", { class: "actions" },
          targets.map((o) => actionButton({ name: view.players[o.target].name, effect: coins(view.players[o.target].coins), role: spec.role, icon: spec.icon, advice: o.advice, onclick: () => act(o.id) }))),
        h("div", {}, button("Back", () => { choosing = null; render(); })),
      ];
    }
    const grouped = TURN_ACTIONS.map((spec) => {
      const matching = options.filter((o) => o.verb === spec.verb);
      const advice = matching.length && matching[0].advice != null ? matching.reduce((sum, o) => sum + o.advice, 0) : null;
      return { spec, matching, advice };
    });
    const top = Math.max(...grouped.map((x) => x.advice ?? -1));
    return h("div", { class: "actions" }, grouped.map(({ spec, matching, advice }) => actionButton({
      ...spec,
      effect: spec.role == null ? spec.effect : `${spec.effect} · ${honesty(spec.role)}`,
      advice, favourite: advice != null && advice === top, disabled: !matching.length,
      onclick: () => {
        if (matching.length === 1) return act(matching[0].id);
        choosing = spec.verb;
        render();
      },
    })));
  }

  const claimRole = q.phase === "challenge_block" ? q.blockRole : q.role;
  const claimant = q.phase === "challenge_block" ? q.blocker : view.turn;
  return h("div", { class: "actions" }, options.map((o) => {
    const extra = { advice: o.advice, favourite: view.advice && o.advice === best, onclick: () => act(o.id) };
    if (o.verb === "pass") return actionButton({ name: "Let it go", effect: q.phase === "challenge_block" ? "Accept the block" : "Do nothing", icon: "coin", ...extra });
    if (o.verb === "challenge") return actionButton({ name: "Challenge", effect: `Say ${name(claimant)} has no ${ROLES[claimRole]}`, icon: "swords", ...extra });
    return actionButton({ name: `Block as ${ROLES[o.role]}`, effect: honesty(o.role), role: o.role, ...extra });
  }));
}

function showGame() {
  document.title = view.waiting.includes(view.you) && answered !== view.window ? "Your move · CoupBot" : "CoupBot";
  const said = speech();
  const n = view.players.length;
  const start = view.you ?? 0;
  const rivals = Array.from({ length: n }, (_, k) => (start + k) % n).filter((p) => p !== view.you);
  const targets = choosing && view.prompt?.actions.filter((o) => o.verb === choosing);
  const me = view.you == null ? null : view.players[view.you];

  // Outcomes of the latest exchange, so a quick reveal is not missed.
  const recent = view.log.slice(-4).filter((e) => !["act", "start", "block", "win"].includes(e.t)).slice(-3);
  const others = view.waiting.filter((p) => !isMe(p));
  const wait = view.phase === "playing" && others.length && view.pending.phase !== "turn" ? `Waiting for ${list(others)}` : "";

  const over = view.phase === "over" && h("div", { class: "result" }, view.host
    ? [button("Play again", () => send({ type: "start" }), "solid"), button("Change the table", () => send({ type: "lobby" }))]
    : h("p", { class: "muted" }, "Waiting for the host to deal again."));

  const choosingCard = view.prompt && answered !== view.window && ["lose", "exchange"].includes(view.pending?.phase);
  const pick = (role) => choosingCard && (() => act(view.prompt.actions.find((o) => o.role === role).id));
  const bumped = me && lastCoins[view.you] !== undefined && lastCoins[view.you] !== me.coins;

  const entries = view.log.map((e) => h("li", { class: e.t === "act" || e.t === "win" ? "turn" : "" }, sentence(e)));
  const log = h("ol", {}, entries);
  const details = h("details", { class: "log", open: logOpen, ontoggle: (e) => (logOpen = e.target.open) }, h("summary", {}, "What happened"), log);

  app.replaceChildren(h("div", { class: "game" },
    h("header", { class: "bar" },
      h("h1", {}, "CoupBot"),
      view.canAdvise && button("Advice", () => send({ type: "advice", on: !view.advice }), "plain", { "aria-pressed": String(view.advice), title: "Show how often the bot would make each move in your place" }),
      button("Rules", () => document.getElementById("rules").showModal(), "plain"),
      button("Leave", leave, "plain")),
    h("div", { class: "board" },
      h("div", { class: "rivals" + (rivals.length === 4 ? " four" : "") }, rivals.map((p) => rival(p, said, targets))),
      h("div", { class: "stage", "aria-live": "polite" },
        h("h2", {}, headline()),
        h("p", { class: "wait" }, wait),
        recent.length > 0 && h("ol", {}, recent.map((e) => h("li", {}, sentence(e)))),
        over)),
    h("section", { class: "me", "aria-label": "Your side" },
      me && h("div", { class: "mine" },
        h("div", { class: "status" }, h("span", {}, me.name), h("span", { class: "coins" + (bumped ? " bump" : ""), "aria-label": coins(me.coins) }, icon("coin"), me.coins)),
        h("div", { class: "hand" + (me.hand.length > 2 ? " four" : "") },
          me.hand.map((r) => card(r, { onclick: pick(r) })), me.lost.map((r) => card(r, { lost: true })))),
      h("div", { class: "prompt" }, promptPanel())),
    details));
  log.scrollTop = log.scrollHeight;
  lastCoins = view.players.map((p) => p.coins);
}

function render() {
  if (!view) return;
  if (view.phase === "lobby") showLobby();
  else showGame();
}

// --- Talking to the server ------------------------------------------------------
const send = (message) => socket?.readyState === WebSocket.OPEN && socket.send(JSON.stringify(message));

function act(id) {
  answered = view.window;
  choosing = null;
  send({ type: "act", action: id, window: view.window });
  render();
}

function leave() {
  send({ type: "leave" });
  const old = socket;
  socket = null;
  old?.close();
  view = code = null;
  lastCoins = [];
  history.pushState(null, "", "/");
  showHome();
}

function connect(onReady) {
  const params = new URLSearchParams({ name: store.get("name") || "Guest", token: store.get("seat:" + code) || "" });
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/${code}?${params}`);
  socket = ws;
  ws.onmessage = ({ data }) => {
    if (socket !== ws) return;
    const message = JSON.parse(data);
    if (message.type === "hello") {
      store.set("seat:" + code, message.token);
      toast("");
      onReady?.();
      onReady = null;
    } else if (message.type === "view") {
      if (view && message.window !== view.window) choosing = null;
      if (view && message.phase === "playing" && view.phase !== "playing") { lastCoins = []; answered = -1; }
      view = message;
      render();
    } else if (message.type === "error") {
      answered = -1;
      toast(message.message);
      render();
    } else if (message.type === "gone") {
      socket = null;
      view = code = null;
      history.replaceState(null, "", "/");
      showHome();
      toast(message.message);
    }
  };
  ws.onclose = () => {
    if (socket !== ws) return; // we left on purpose
    toast("Connection lost. Reconnecting…", true);
    answered = -1;
    setTimeout(() => socket === ws && connect(), 1500);
  };
}

function route() {
  const match = location.pathname.match(/^\/r\/([a-z]{4})$/i);
  if (!match) {
    if (socket) return leave();
    return showHome();
  }
  code = match[1].toUpperCase();
  if (store.get("seat:" + code)) connect();
  else showHome(code);
}

document.getElementById("rules-roles").append(...ROLES.map((role, r) =>
  h("tr", {}, h("td", { "data-role": r }, icon("role-" + r), role), h("td", {}, RULES[r][0]), h("td", {}, RULES[r][1]))));
window.addEventListener("popstate", route);
fetch("/api/share").then((r) => r.json()).then((r) => { shareOrigin = r.origin; if (view?.phase === "lobby") render(); }).catch(() => {});
route();
