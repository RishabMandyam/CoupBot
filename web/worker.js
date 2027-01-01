// A single seat and one game per worker. Leaving terminates the worker and
// releases the interpreter, the networks and all private state.
import { loadPyodide } from "./runtime/pyodide.mjs";

const progress = (message, progress) => postMessage({ type: "progress", message, progress });
let dispatch, timer;
let seen = 0;
let shownUntil = 0;

async function download(file) {
  const response = await fetch(file);
  if (!response.ok) throw new Error(`${file}: HTTP ${response.status}`);
  return response.arrayBuffer();
}

async function init(settings) {
  progress("Loading the game…", 0.08);
  const game = settings.game === "classic" ? "classic" : "expansion";
  const [py, rules, weights] = await Promise.all([
    loadPyodide({ indexURL: new URL("./runtime/", self.location.href).href, packages: ["numpy"] }),
    download("rules.zip"),
    download(game + ".zip"),
  ]);
  progress("Loading the bot…", 0.50);
  py.unpackArchive(rules, "zip");
  py.unpackArchive(weights, "zip");
  progress("Shuffling the deck…", 0.93);
  const connect = py.runPython("from solo import connect\nconnect");
  dispatch = connect(JSON.stringify(settings));
  connect.destroy();
  step({ type: "start" });
}

function step(message) {
  const view = JSON.parse(dispatch(JSON.stringify(message)));
  postMessage(view);
  if (view.type !== "view") return;
  clearTimeout(timer);
  if (message.type === "start") seen = shownUntil = 0;

  // Preserve the time needed to show previous moves, including simultaneous
  // challenge windows and settings changes that arrive between bot moves.
  for (const event of view.log.slice(seen)) {
    shownUntil = Math.max(shownUntil, performance.now()) + event.ms * view.pace;
  }
  seen = view.log.length;
  if (view.phase === "playing" && view.players[view.pending.actor].bot) {
    const think = view.pending.phase === "turn" ? 700 : 300;
    const delay = Math.max(shownUntil - performance.now(), 0) + think * view.pace;
    timer = setTimeout(() => handle({ type: "bot" }), delay);
  }
}

async function handle(message) {
  try {
    if (message.type === "init") await init(message);
    else step(message);
  } catch (error) {
    console.error(error);
    clearTimeout(timer);
    postMessage({ type: "fatal", message: dispatch
      ? "The game stopped. Please start a new table."
      : "Couldn’t load the game. Check your connection and try again." });
  }
}

self.onmessage = ({ data }) => handle(data);
