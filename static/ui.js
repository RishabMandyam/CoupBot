// Small building blocks shared by every screen.

// Every card there is. A game uses five of them; the server says which (`view.roles`).
export const ROLES = ["Duke", "Assassin", "Captain", "Ambassador", "Contessa", "Inquisitor", "Jester", "Socialist", "Bureaucrat", "Speculator"];
export const SIDES = ["Loyalist", "Reformist"];
export const PACE_LABELS = { slow: "Slow", normal: "Normal", fast: "Fast" };
const own = new Map(); // photos of the player's own cards, turned into pixels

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

export const icon = (id) => svg("svg", { viewBox: "0 0 12 12", "aria-hidden": "true" }, svg("use", { href: "./static/art/icons.svg#" + id }));
export const button = (label, onclick, cls = "", props = {}) => h("button", { class: "btn " + cls, type: "button", onclick, ...props }, label);

/** A playing card. `role` null means face down. */
export function card(role, { cls = "", onclick = null, label = null } = {}) {
  const file = role == null ? "back" : ROLES[role].toLowerCase();
  const inside = [
    h("span", { class: "art", style: `background-image:url("${own.get(file) ?? `./static/art/${file}.png`}")` }),
    role != null && [h("span", { class: "medal" }, icon("role-" + role)), h("span", { class: "label" }, ROLES[role])],
  ];
  const name = label ?? (role == null ? "Hidden card" : ROLES[role]);
  const props = { class: `card ${role == null ? "back" : "front"} ${cls}`, "data-role": role, title: name, "aria-label": name };
  return onclick ? h("button", { ...props, type: "button", onclick }, inside) : h("div", { ...props, role: "img" }, inside);
}

/** Turn a photo of a real card into a sprite: few pixels, few colours. */
export async function addOwnCard(name) {
  const photo = new Image();
  photo.src = `/cards/${name}`;
  await photo.decode();
  const [w, h] = [60, 84];
  const canvas = Object.assign(document.createElement("canvas"), { width: w, height: h });
  const pen = canvas.getContext("2d");
  const scale = Math.max(w / photo.width, h / photo.height);
  pen.imageSmoothingQuality = "high";
  pen.filter = "saturate(1.35) contrast(1.15)";
  pen.drawImage(photo, (w - photo.width * scale) / 2, (h - photo.height * scale) / 2, photo.width * scale, photo.height * scale);
  const pixels = pen.getImageData(0, 0, w, h);
  for (let i = 0; i < pixels.data.length; i++) if (i % 4 < 3) pixels.data[i] = Math.round(pixels.data[i] / 36) * 36;
  pen.putImageData(pixels, 0, 0);
  own.set(name, canvas.toDataURL());
}

/** The masked courtier in a seat. `mood` is idle, talk or shock. */
export const face = (look, mood = "idle") => h("div", { class: `face ${mood}`, style: `--look:${look}` });

/** Who looks like whom: each bot keeps its face, people take the ones left over. */
export function looks(players) {
  const bots = ["Orsino", "Lucrezia", "Cesare", "Bianca", "Vesper"];
  const taken = players.map((p) => (p.bot ? bots.indexOf(p.name) : -1));
  const free = [5, 0, 1, 2, 3, 4].filter((k) => !taken.includes(k));
  return taken.map((k) => (k >= 0 ? k : free.shift()));
}

export const chip = (role) => h("span", { class: "chip", "data-role": role }, icon("role-" + role), ROLES[role]);
export const sideChip = (side) => h("span", { class: "chip", "data-side": side }, icon(SIDES[side].toLowerCase()), SIDES[side]);
export const coins = (n) => `${n} coin${n === 1 ? "" : "s"}`;
export const a = (role) => (/^[AI]/.test(ROLES[role]) ? "an" : "a");

let timer;
export function toast(message, sticky = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  clearTimeout(timer);
  if (!sticky) timer = setTimeout(() => (el.textContent = ""), 4500);
}

// --- Telling the story ---------------------------------------------------------
const BLOCKED = { foreign_aid: "foreign aid", steal: "the theft", assassinate: "the assassination", disorder: "the disorder" };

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

  const whose = (p) => (me(p) ? "your" : [who(p), "'s"]);
  /** "the Duke" if you were allowed to see it, otherwise "a card". */
  const thing = (e) => (e.role == null ? "a card" : ["the ", chip(e.role)]);

  /** One event as a sentence, with names and roles marked up. */
  function tell(e) {
    const p = e.p;
    const claims = () => [does(p, "claim the ", "claims the "), chip(e.role)];
    switch (e.t) {
      case "start": return does(p, "go first", "goes first");
      case "act": return {
        income: () => does(p, "take income", "takes income"),
        foreign_aid: () => does(p, "ask for foreign aid", "asks for foreign aid"),
        tax: () => [claims(), " to collect tax"],
        gamble: () => [claims(), ` to double ${me(p) ? "your" : "their"} coins`],
        cooperate: () => [claims(), " for 3 coins, 1 for ", who(e.target)],
        exchange: () => [claims(), e.role === 5 ? " to swap a card" : " to swap cards"],
        examine: () => [claims(), " to see one of ", whose(e.target), " cards"],
        disorder: () => [claims(), " to mix up ", whose(e.target), " cards"],
        share: () => [claims(), " to make everyone share"],
        steal: () => [claims(), " to steal from ", who(e.target)],
        assassinate: () => [does(p, "send an ", "sends an "), chip(1), " after ", who(e.target)],
        coup: () => [does(p, "launch", "launches"), " a coup against ", who(e.target)],
        convert: () => does(p, "pay 1 coin to change sides", "pays 1 coin to change sides"),
        convert_other: () => [does(p, "pay", "pays"), " 2 coins to convert ", who(e.target)],
        embezzle: () => [does(p, "embezzle", "embezzles"), ", denying the ", chip(e.role)],
      }[e.verb]();
      case "block": return [claims(), ` to block ${BLOCKED[e.verb]}`];
      case "challenge": {
        if (e.denies) {
          return e.honest
            ? [does(p, "challenge", "challenges"), " ", who(e.against), ", who really ", me(e.against) ? "have" : "has", " no ", chip(e.role)]
            : [does(p, "catch", "catches"), " ", who(e.against), " hiding the ", chip(e.role)];
        }
        return e.honest
          ? [does(p, "challenge", "challenges"), " ", who(e.against), ", but the ", chip(e.role), " was real"]
          : [does(p, "catch", "catches"), " ", who(e.against), " bluffing the ", chip(e.role)];
      }
      case "refund": return [does(p, "get", "gets"), ` ${coins(e.amount)} back`];
      case "blocked": return ["The block stands"];
      case "lose": return [does(p, "lose", "loses"), ` ${a(e.role)} `, chip(e.role)];
      case "out": return does(p, "are out of the game", "is out of the game");
      case "gain": return [does(p, "take", "takes"), ` ${coins(e.amount)}`, e.source == null ? "" : e.source === "reserve" ? " from the reserve" : [" from ", who(e.source)]];
      case "draw": return [does(p, "draw", "draws"), e.count === 1 ? " a card from the deck" : " two cards from the deck"];
      case "exchanged": return [does(p, "put", "puts"), e.count === 1 ? " a card back" : " two cards back"];
      case "gift": return [does(p, "give", "gives"), " ", who(e.to), ` ${coins(e.amount)}`];
      case "convert": return [does(e.target, "are now a ", "is now a "), sideChip(e.side)];
      case "show": return [does(p, "show", "shows"), " ", who(e.to), " ", thing(e)];
      case "returned": return [does(p, "let", "lets"), " ", who(e.against), " keep ", e.role == null ? "it" : thing(e)];
      case "replaced": return [does(p, "make", "makes"), " ", who(e.against), " swap ", e.role == null ? "it" : thing(e), " for a new card"];
      case "handed": return [does(p, "hand", "hands"), " ", who(e.to), " ", thing(e)];
      case "dealt": return [does(p, "give", "gives"), " ", who(e.to), " ", thing(e), " and ", me(p) ? "put" : "puts", " one in the deck"];
      case "donate": return [does(p, "give", "gives"), " ", who(e.to), " ", e.coin ? "a coin" : thing(e)];
      case "shared": return [does(p, "keep", "keeps"), ` one card and ${me(p) ? "deal" : "deals"} the rest back at random`];
      case "united": return [e.now ? "Everyone left is on one side, so nobody is safe" : "The table is split into two sides again"];
      case "win": return does(p, "win!", "wins!");
    }
    return [];
  }
  /** A challenge before anyone knows the answer. */
  const dares = (e) => (e.denies
    ? [does(e.p, "say", "says"), " ", who(e.against), me(e.against) ? " do have the " : " does have the ", chip(e.role)]
    : [does(e.p, "challenge", "challenges"), " ", whose(e.against), " ", chip(e.role)]);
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
