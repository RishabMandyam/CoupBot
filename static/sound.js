// Chiptune sound effects, made on the spot. Off until the player turns them on.

let audio = null;
let on = false;
try { on = localStorage.getItem("coupbot:sound") === "on"; } catch { /* private window */ }

export const soundOn = () => on;
export function setSound(value) {
  on = value;
  try { localStorage.setItem("coupbot:sound", on ? "on" : "off"); } catch { /* private window */ }
  play("coin");
}

function tone(start, from, length, { to = from, type = "square", volume = 0.05 } = {}) {
  const wave = audio.createOscillator();
  const gain = audio.createGain();
  const at = audio.currentTime + start;
  wave.type = type;
  wave.frequency.setValueAtTime(from, at);
  if (to !== from) wave.frequency.exponentialRampToValueAtTime(to, at + length);
  gain.gain.setValueAtTime(volume, at);
  gain.gain.exponentialRampToValueAtTime(0.0005, at + length);
  wave.connect(gain).connect(audio.destination);
  wave.start(at);
  wave.stop(at + length);
}

function noise(start, length, { volume = 0.08, pitch = 1 } = {}) {
  const buffer = audio.createBuffer(1, Math.ceil(audio.sampleRate * length), audio.sampleRate);
  const data = buffer.getChannelData(0);
  const hold = Math.round(6 / pitch); // repeating samples is what makes it sound 8-bit
  for (let i = 0; i < data.length; i++) data[i] = i % hold ? data[i - 1] : (Math.random() * 2 - 1) * (1 - i / data.length) ** 2;
  const source = audio.createBufferSource();
  const gain = audio.createGain();
  source.buffer = buffer;
  gain.gain.value = volume;
  source.connect(gain).connect(audio.destination);
  source.start(audio.currentTime + start);
}

const run = (notes, step, length, options) => notes.forEach((f, i) => tone(i * step, f, length, options));
const EFFECTS = {
  click: () => tone(0, 520, 0.05, { volume: 0.03 }),
  deal: () => [0, 1, 2, 3, 4, 5].forEach((i) => noise(i * 0.09, 0.05, { volume: 0.04, pitch: 3 })),
  card: () => noise(0, 0.07, { volume: 0.05, pitch: 3 }),
  coin: () => { tone(0, 988, 0.08); tone(0.08, 1319, 0.22); },
  claim: () => run([330, 440], 0.07, 0.1, { type: "triangle", volume: 0.09 }),
  block: () => { noise(0, 0.08, { pitch: 2 }); tone(0, 196, 0.16, { to: 147 }); },
  challenge: () => { run([220, 220, 220, 330], 0.09, 0.09, { volume: 0.06 }); noise(0.3, 0.12); },
  honest: () => run([523, 659, 784, 1047], 0.06, 0.14),
  bluff: () => { noise(0, 0.25); tone(0, 392, 0.5, { to: 82 }); },
  slash: () => { noise(0, 0.12, { pitch: 5, volume: 0.09 }); tone(0.02, 1400, 0.14, { to: 200, type: "sawtooth" }); },
  boom: () => { noise(0, 0.7, { volume: 0.18, pitch: 0.35 }); tone(0, 130, 0.5, { to: 35, volume: 0.09 }); },
  lose: () => tone(0, 330, 0.3, { to: 110, type: "triangle", volume: 0.1 }),
  out: () => run([330, 294, 247, 165], 0.1, 0.16),
  turn: () => run([659, 880], 0.08, 0.1),
  win: () => run([523, 523, 523, 698, 880, 784, 880, 1047], 0.12, 0.2),
  defeat: () => run([392, 370, 349, 262], 0.16, 0.26, { type: "triangle", volume: 0.1 }),
};

export function play(name) {
  if (!on || document.hidden) return;
  audio ??= new AudioContext();
  if (audio.state === "suspended") audio.resume();
  EFFECTS[name]();
}
