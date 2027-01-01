// The two games: what each card does, the rules dialog, and the controls for choosing.

import { button, h, icon, ROLES, sideChip } from "./ui.js";

// What each card is for, in the order of ROLES: [your turn, blocks].
const CARD_RULES = [
  ["Take 3 coins", "Foreign aid"],
  ["Pay 3 coins: a rival loses a card", "Nothing"],
  ["Steal 2 coins from a rival", "Stealing"],
  ["Draw 2 cards, put 2 back", "Stealing"],
  ["Nothing", "Assassination"],
  ["Draw a card and put one back. Or look at one of a rival's cards and, if you like, make them swap it", "Stealing"],
  ["Take a card from a rival and one from the deck, then give each of them a card back", "Stealing, the Jester"],
  ["Everyone gives you a card or a coin. Add a card of your own, keep one, and the rest are dealt back at random", "Stealing"],
  ["Take 3 coins and give one of them away", "Foreign aid"],
  ["Double your coins, up to 5 more. If you are caught, the challenger takes all of them", "Foreign aid"],
];

export const GAMES = {
  classic: { name: "Classic", about: "The original five characters", roles: [0, 1, 2, 3, 4] },
  expansion: { name: "Expansion", about: "Two sides, new characters", roles: [0, 8, 9, 1, 2, 3, 5, 6, 7, 4] },
};
// The expansion's two changing places, by role number.
const PLACES = {
  money: { label: "Instead of the Duke", roles: [8, 9, 0] },
  court: { label: "Instead of the Ambassador", roles: [5, 6, 7, 3] },
};
const key = (role) => ROLES[role].toLowerCase();
const byName = (name) => ROLES.findIndex((role) => role.toLowerCase() === name);

/** The cards in each place of the line-up: one, or every new one it could turn out to be. */
export function lineup(game, cast) {
  if (game === "classic") return GAMES.classic.roles.map((r) => [r]);
  const place = (name) => (cast[name] ? [byName(cast[name])] : PLACES[name].roles.slice(0, -1));
  return [place("money"), [1], [2], place("court"), [4]];
}

/** Two big buttons and, for the expansion, which cards to play with. */
export function gamePicker(game, cast, change) {
  const choose = (name) => {
    const { label, roles } = PLACES[name];
    return h("label", {}, label, h("select", { onchange: (e) => change(game, { ...cast, [name]: e.target.value || null }) },
      h("option", { value: "" }, "Surprise me"), roles.map((r) => h("option", { value: key(r), selected: cast[name] === key(r) }, r < 5 ? `Keep the ${ROLES[r]}` : ROLES[r]))));
  };
  return h("div", { class: "picker" },
    h("div", { class: "games", role: "group", "aria-label": "Which game" }, Object.entries(GAMES).map(([id, { name, about }]) =>
      h("button", { type: "button", class: "game-choice", "aria-pressed": String(id === game), onclick: () => id !== game && change(id, cast) }, h("b", {}, name), h("span", {}, about)))),
    game === "expansion" && h("div", { class: "cast" }, choose("money"), choose("court")),
    button("Read the rules", () => showRules(game), "plain"));
}

/** One sentence for people who cannot change the game. */
export function describeGame(game, cast) {
  if (game === "classic") return "Playing the classic game.";
  const named = (name) => (cast[name] ? `the ${ROLES[byName(cast[name])]}` : null);
  const known = [named("money"), named("court")].filter(Boolean);
  return `Playing the expansion${known.length ? ` with ${known.join(" and ")}` : ""}${known.length < 2 ? `. ${known.length ? "The other new card is" : "The new cards are"} a surprise` : ""}.`;
}

/** Open the rules. `roles` are the five cards in play, if a game is running. */
export function showRules(game, roles = GAMES[game].roles) {
  const dialog = document.getElementById("rules");
  const p = (...words) => h("p", {}, words);
  const strong = (words) => h("strong", {}, words);
  const expansion = game === "expansion";
  const money = roles.length === 5 ? ROLES[roles[0]] : "Duke, Bureaucrat or Speculator"; // whichever is in play
  const close = button("Got it", () => dialog.close(), "solid");
  dialog.replaceChildren(
    h("h2", { id: "rules-title" }, expansion ? "How to play the expansion" : "How to play"),
    p("Everyone holds two hidden cards. Lose both and you are out; the last player holding a card wins. On your turn take one action. You may claim any role, whether or not you hold it."),
    p("Anyone may challenge a claim. If it was a bluff, the bluffer loses a card. If it was true, the challenger does, and the shown card is swapped for a new one."),
    ...(expansion ? [
      p(strong("Two sides. "), "Everyone is a ", sideChip(0), " or a ", sideChip(1), ". You cannot steal from, assassinate, coup or meddle with the cards of anyone on your own side, or block their foreign aid. Once everyone left is on one side, that protection is gone."),
      p(strong("Convert: "), "pay 1 coin to change your own side, or 2 to change someone else's. Those coins go to the reserve."),
      p(strong("Embezzle: "), `take everything in the reserve by claiming you do not have the ${money}. If you are challenged and it is true, you show your cards and get new ones.`),
    ] : []),
    h("div", { class: "table-scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Claim"), h("th", {}, "Your turn"), h("th", {}, "Blocks"))),
      h("tbody", {}, roles.map((r) => h("tr", {}, h("td", { "data-role": r }, icon("role-" + r), ROLES[r]), h("td", {}, CARD_RULES[r][0]), h("td", {}, CARD_RULES[r][1])))))),
    ...(roles.length > 5 ? [p(strong("Five cards per game. "), "One of the Duke, Bureaucrat and Speculator, and one of the Ambassador, Inquisitor, Jester and Socialist, play alongside the Assassin, Captain and Contessa. There are three copies of each.")] : []),
    p(strong("No claim needed: "), `income (1 coin), foreign aid (2 coins, any ${money} can block), and a coup (7 coins, a rival loses a card, nothing stops it). With 10 or more coins you must launch a coup.`),
    h("div", {}, close));
  dialog.showModal();
  dialog.scrollTop = 0;
  close.focus({ preventScroll: true });
}
