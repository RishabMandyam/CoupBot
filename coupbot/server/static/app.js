// The browser side. The server sends a full picture after every change ("view"); this
// file handles the home page, the lobby and the connection, and hands games to table.js.

import { reveal } from "./fx.js";
import { play } from "./sound.js";
import { addOwnCard, button, card, h, toast } from "./ui.js";
import { describeGame, gamePicker, lineup } from "./games.js";
import { closeTable, openTable, receive, retry } from "./table.js";
import { openReview } from "./review.js";

const app = document.getElementById("app");
const store = {
  get: (k) => { try { return localStorage.getItem("coupbot:" + k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem("coupbot:" + k, v); } catch { /* private window */ } },
};

let socket = null;
let view = null;
let code = null;
let shareOrigin = null;
let screen = "home"; // home, lobby, table or review
let parade = null; // the timer that shows off surprise cards on the title screen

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

async function createRoom(wanted) {
  const response = await fetch("/api/rooms", { method: "POST", body: JSON.stringify(wanted) });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error);
  return body.code;
}

/** Everything on screen takes on the look of the chosen game. */
const dress = (game) => (document.body.dataset.game = game);

/** The cards of a game fanned out. Places still open take turns showing what might fill them. */
function fanOut(fan, game, cast) {
  clearInterval(parade);
  const places = lineup(game, cast);
  const draw = (turn) => places.forEach((options, i) => {
    if (turn === 0 || options.length > 1) fan.children[i].replaceChildren(card(options[turn % options.length], { cls: turn ? "turned" : "" }));
  });
  let turn = 0;
  draw(0);
  if (places.some((options) => options.length > 1)) parade = setInterval(() => (fan.isConnected ? draw(++turn) : clearInterval(parade)), 2000);
}

function showHome(joinCode = null) {
  document.title = "CoupBot";
  screen = "home";
  reveal();
  const [field, saveName] = nameField();
  let bots = Number(store.get("bots")) || 1;
  let game = store.get("game") === "expansion" ? "expansion" : "classic";
  let cast = { money: store.get("money") || null, court: store.get("court") || null };
  const fan = h("div", { class: "fan", "aria-hidden": "true" }, Array.from({ length: 5 }, () => h("div")));
  const choice = h("section");
  const pick = (nextGame, nextCast) => {
    const focus = choice.contains(document.activeElement) ? [...choice.querySelectorAll("button, select")].indexOf(document.activeElement) : -1;
    [game, cast] = [nextGame, nextCast];
    store.set("game", game);
    for (const place of ["money", "court"]) store.set(place, cast[place] ?? "");
    dress(game);
    fanOut(fan, game, cast);
    choice.replaceChildren(h("h2", {}, "Choose a game"), gamePicker(game, cast, pick));
    choice.querySelectorAll("button, select")[focus]?.focus();
  };
  pick(game, cast);

  const open = (then) => async () => {
    saveName();
    try {
      code = await createRoom({ game, cast });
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
        choice,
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
    h("div", { class: "scene", "aria-hidden": "true" }, h("div", { class: "clouds" }), h("div", { class: "castle" }), h("div", { class: "ground" })),
    h("div", { class: "title" },
      h("h1", {}, "CoupBot"),
      h("p", { class: "intro" }, "Bluff against a bot that taught itself to play Coup by playing itself millions of times."),
      fan),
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
      ? [gamePicker(view.game, view.cast, (game, cast) => send({ type: "game", game, cast })),
         h("div", { class: "row" }, h("span", {}, "Bots at the table"), stepper(bots, 0, 6 - people, "bot", (count) => send({ type: "bots", count }))),
         h("div", { class: "row start" }, button("Start the game", () => send({ type: "start" }), "solid", { disabled: view.members.length < 2 }), button("Leave", leave, "plain"))]
      : [h("p", {}, describeGame(view.game, view.cast)), h("p", { class: "muted" }, "Waiting for the host to start."), h("div", {}, button("Leave", leave, "plain"))]));
}

function show(next) {
  // These pages are read fresh on every visit, but a running server keeps its old code.
  if (next.round === undefined) return toast("CoupBot has been updated. Stop the server with Ctrl-C, start it again, then reload this page.", true);
  const before = view;
  view = next;
  dress(view.game);
  if (view.phase === "lobby") {
    if (screen === "table") closeTable();
    if (screen !== "lobby") reveal();
    screen = "lobby";
    return showLobby();
  }
  // Stay on the review while others decide, but follow them into a new game.
  if (screen === "review" && before?.round === view.round && view.phase === "over") return;
  if (screen !== "table") {
    screen = "table";
    reveal();
    openTable(app, { send, leave, review });
  }
  receive(view);
}

function review() {
  closeTable();
  screen = "review";
  reveal();
  document.title = "How it played out · CoupBot";
  openReview(app, view, {
    back: () => { screen = ""; show(view); },
    again: view.host && (() => send({ type: "start" })),
  });
}

// --- Talking to the server ------------------------------------------------------
const send = (message) => socket?.readyState === WebSocket.OPEN && socket.send(JSON.stringify(message));

function leave() {
  send({ type: "leave" });
  const old = socket;
  socket = null;
  old?.close();
  view = code = null;
  closeTable();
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
      show(message);
    } else if (message.type === "error") {
      toast(message.message);
      retry();
    } else if (message.type === "gone") {
      socket = null;
      view = code = null;
      closeTable();
      history.replaceState(null, "", "/");
      showHome();
      toast(message.message);
    }
  };
  ws.onclose = () => {
    if (socket !== ws) return; // we left on purpose
    toast("Connection lost. Reconnecting…", true);
    retry();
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

window.addEventListener("popstate", route);
document.addEventListener("click", (e) => e.target.closest("button") && play("click"));
fetch("/api/share").then((r) => r.json()).then((r) => { shareOrigin = r.origin; if (view?.phase === "lobby") showLobby(); }).catch(() => {});
fetch("/api/cards").then((r) => r.json()).then((names) => Promise.all(names.map(addOwnCard))).catch(() => {}).finally(route);
