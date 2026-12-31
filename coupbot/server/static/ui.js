// Small building blocks shared by every screen.

export const ROLES = ["Duke", "Assassin", "Captain", "Ambassador", "Contessa"];
export const PACE_LABELS = { slow: "Slow", normal: "Normal", fast: "Fast" };
export const own = new Set(); // card pictures the player supplied themselves

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return el;
}

export function svg(tag, props = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) if (v != null) el.setAttribute(k, v);
  el.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return el;
}

export const icon = (id) => svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("use", { href: "#" + id }));
export const button = (label, onclick, cls = "", props = {}) => h("button", { class: "btn " + cls, type: "button", onclick, ...props }, label);

/** A playing card. `role` null means face down. */
export function card(role, { cls = "", onclick = null, label = null } = {}) {
  const file = role == null ? "back" : ROLES[role].toLowerCase();
  const mine = own.has(file);
  const art = mine ? `/cards/${file}` : role == null ? null : `/static/art/${file}.webp`;
  const inside = [
    h("span", { class: "art", style: art && `background-image:url("${art}")` }),
    role != null && !mine && [h("span", { class: "medal" }, icon("role-" + role)), h("span", { class: "label" }, ROLES[role])],
  ];
  const name = label ?? (role == null ? "Hidden card" : ROLES[role]);
  const props = { class: `card ${role == null ? "back" : "front"} ${mine ? "own" : ""} ${cls}`, "data-role": role, title: name, "aria-label": name };
  return onclick ? h("button", { ...props, type: "button", onclick }, inside) : h("div", { ...props, role: "img" }, inside);
}

export const chip = (role) => h("span", { class: "chip", "data-role": role }, icon("role-" + role), ROLES[role]);
export const coins = (n) => `${n} coin${n === 1 ? "" : "s"}`;
export const a = (role) => (role === 1 || role === 3 ? "an" : "a");

let timer;
export function toast(message, sticky = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  clearTimeout(timer);
  if (!sticky) timer = setTimeout(() => (el.textContent = ""), 4500);
}

// --- Telling the story ---------------------------------------------------------
const BLOCKED = { foreign_aid: "foreign aid", steal: "the theft", assassinate: "the assassination" };

/** Words for a game seen from one chair. `view.you` decides who "you" is. */
export function narrator(view) {
  const me = (p) => view.you === p;
  const name = (p) => (me(p) ? "you" : view.players[p].name);
  const Name = (p) => h("b", { class: me(p) ? "you" : "" }, me(p) ? "You" : view.players[p].name);
  const who = (p) => h("b", { class: me(p) ? "you" : "" }, name(p));
  const does = (p, you, they) => [Name(p), " ", me(p) ? you : they];

  const list = (seats) => {
    const names = seats.map(name);
    return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names.at(-1);
  };

  /** One event as a sentence, with names and roles marked up. */
  function tell(e) {
    const p = e.p;
    switch (e.t) {
      case "start": return does(p, "go first", "goes first");
      case "act": return {
        income: () => does(p, "take income", "takes income"),
        foreign_aid: () => does(p, "ask for foreign aid", "asks for foreign aid"),
        tax: () => [does(p, "claim the ", "claims the "), chip(0), " to collect tax"],
        exchange: () => [does(p, "claim the ", "claims the "), chip(3), " to swap cards"],
        steal: () => [does(p, "claim the ", "claims the "), chip(2), " to steal from ", who(e.target)],
        assassinate: () => [does(p, "send an ", "sends an "), chip(1), " after ", who(e.target)],
        coup: () => [does(p, "launch", "launches"), " a coup against ", who(e.target)],
      }[e.verb]();
      case "block": return [does(p, "claim the ", "claims the "), chip(e.role), ` to block ${BLOCKED[e.verb]}`];
      case "challenge": return e.honest
        ? [does(p, "challenge", "challenges"), " ", who(e.against), ", but the ", chip(e.role), " was real"]
        : [does(p, "catch", "catches"), " ", who(e.against), " bluffing the ", chip(e.role)];
      case "refund": return [does(p, "get", "gets"), ` ${coins(e.amount)} back`];
      case "blocked": return ["The block stands"];
      case "lose": return [does(p, "lose", "loses"), ` ${a(e.role)} `, chip(e.role)];
      case "out": return does(p, "are out of the game", "is out of the game");
      case "gain": return [does(p, "take", "takes"), ` ${coins(e.amount)}`, e.source == null ? "" : [" from ", who(e.source)]];
      case "draw": return [does(p, "draw", "draws"), " two cards from the deck"];
      case "exchanged": return [does(p, "put", "puts"), " two cards back"];
      case "win": return does(p, "win!", "wins!");
    }
    return [];
  }
  /** A challenge before anyone knows the answer. */
  const dares = (e) => [does(e.p, "challenge", "challenges"), " ", me(e.against) ? "your" : [who(e.against), "'s"], " ", chip(e.role)];
  return { me, name, Name, who, does, list, tell, dares };
}

/** The log cut into turns: [{ at, events }], where `at` is the first entry's place in the log. */
export function byTurn(log) {
  const turns = [];
  log.forEach((e, i) => {
    if (e.t === "act" || !turns.length) turns.push({ at: i, events: [] });
    turns.at(-1).events.push({ ...e, i });
  });
  return turns;
}
