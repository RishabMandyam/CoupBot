// Everything that sparkles, breaks or explodes. Drawn on one canvas whose pixels are
// four screen pixels wide, so effects match the art. Positions are in canvas pixels.

export const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
let P = 4; // smaller on phones, where everything else is smaller too
const canvas = document.getElementById("pixels");
const pen = canvas.getContext("2d");
const INK = "#0b0f1e";
let things = [];
let running = false;
let last = 0;

const small = window.matchMedia("(max-width: 46rem)");
const resize = () => (P = small.matches ? 2 : 4);
small.addEventListener("change", resize);
resize();

const random = (a, b) => a + Math.random() * (b - a);
const pick = (list) => list[Math.floor(Math.random() * list.length)];
const middle = (r) => [(r.left + r.width / 2) / P, (r.top + r.height / 2) / P];
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

function add(...more) {
  if (calm.matches || document.hidden) return;
  things.push(...more);
  if (running) return;
  running = true;
  canvas.width = Math.ceil(innerWidth / P);
  canvas.height = Math.ceil(innerHeight / P);
  last = performance.now();
  requestAnimationFrame(tick);
}

function tick(now) {
  const dt = Math.min(now - last, 50) / 1000;
  last = now;
  pen.clearRect(0, 0, canvas.width, canvas.height);
  things = things.filter((t) => (t.age += dt) < t.life);
  for (const t of things) if (t.age >= 0) t.draw(t.age / t.life, dt);
  running = things.length > 0;
  if (running) requestAnimationFrame(tick);
}

const square = (x, y, size) => pen.fillRect(Math.round(x - size / 2), Math.round(y - size / 2), size, size);

/** One loose pixel, with a speed and a weight. */
function mote(x, y, { colors, speed = 60, angle = random(0, 2 * Math.PI), gravity = 160, life = 0.7, size = 2, delay = 0 }) {
  let [vx, vy] = [Math.cos(angle) * speed, Math.sin(angle) * speed];
  const color = pick(colors);
  return {
    age: -delay, life,
    draw(k, dt) {
      vy += gravity * dt;
      x += vx * dt;
      y += vy * dt;
      pen.fillStyle = color;
      square(x, y, Math.max(1, Math.round(size * (1 - k * 0.7))));
    },
  };
}

export function burst(rect, colors, { n = 26, speed = 70, gravity = 170, life = 0.7, size = 3 } = {}) {
  if (!rect) return;
  const [x, y] = middle(rect);
  add(...Array.from({ length: n }, () => mote(x, y, { colors, speed: random(speed * 0.3, speed), gravity, life: random(life * 0.5, life), size: Math.ceil(random(1, size)) })));
}

/** Break something into the pixels it was made of. */
export function shatter(rect, colors) {
  if (!rect) return;
  const [cx, cy] = middle(rect);
  const bits = [];
  for (let x = rect.left / P; x < rect.right / P; x += 3) {
    for (let y = rect.top / P; y < rect.bottom / P; y += 3) {
      bits.push(mote(x, y, { colors, angle: Math.atan2(y - cy, x - cx) + random(-0.4, 0.4), speed: random(15, 75), gravity: 210, life: random(0.45, 0.95), size: 3 }));
    }
  }
  add(...bits);
}

export function smoke(rect) {
  if (!rect) return;
  const [x, y] = middle(rect);
  add(...Array.from({ length: 16 }, (_, i) => mote(x + random(-9, 9), y + random(-4, 8), { colors: ["#a9b8dc", "#6f82b8", "#46588a"], angle: random(-2.2, -0.9), speed: random(8, 26), gravity: -14, life: random(0.5, 1.1), size: 5, delay: i * 0.012 })));
}

/** A blade across a card: two strokes that widen, then vanish. */
export function slash(rect) {
  if (!rect) return;
  const box = [rect.left, rect.top, rect.width, rect.height].map((v) => v / P);
  const stroke = (delay, flip) => ({
    age: -delay, life: 0.26,
    draw(k) {
      const steps = Math.ceil(box[3] * 1.5);
      const reach = Math.min(1, k * 2.4);
      for (let i = 0; i < steps * reach; i++) {
        const t = i / steps;
        const thick = Math.max(1, Math.round((1 - Math.abs(2 * t - 1)) * 4 * (1 - k)));
        const x = box[0] + (flip ? 1.25 - 1.5 * t : -0.25 + 1.5 * t) * box[2];
        pen.fillStyle = k > 0.6 ? "#e0393e" : "#ffffff";
        square(x, box[1] + (1.2 * t - 0.1) * box[3], thick);
      }
    },
  });
  add(stroke(0, false), stroke(0.1, true));
}

export function explode(rect) {
  if (!rect) return;
  const [x, y] = middle(rect);
  const ball = (color, size, delay) => ({
    age: -delay, life: 0.42,
    draw(k) {
      const r = size * Math.sqrt(Math.min(1, k * 1.8));
      pen.fillStyle = color;
      for (let j = -Math.ceil(r); j <= r; j += 2) {
        for (let i = -Math.ceil(r); i <= r; i += 2) {
          const d = Math.hypot(i, j) / r;
          if (d < 1 && d > k * 1.15 - 0.2 && (k < 0.45 || ((i + j) / 2) % 2 === 0)) square(x + i, y + j, 2);
        }
      }
    },
  });
  add(ball("#e0393e", 30, 0), ball("#f0702a", 24, 0.03), ball("#ffc93c", 17, 0.06), ball("#fff4d9", 9, 0.08));
  burst(rect, ["#ffc93c", "#f0702a", "#e0393e", INK], { n: 40, speed: 130, life: 0.9 });
}

export function flash(color, strength = 0.35) {
  add({ age: 0, life: 0.16, draw(k) { pen.globalAlpha = strength * (1 - k); pen.fillStyle = color; pen.fillRect(0, 0, canvas.width, canvas.height); pen.globalAlpha = 1; } });
}

export function confetti() {
  const colors = ["#ffc93c", "#e0393e", "#57c26b", "#58b8e6", "#e0559e", "#fff4d9"];
  add(...Array.from({ length: 130 }, () => {
    let [x, y, drift] = [random(0, innerWidth / P), random(-40, -2), random(-10, 10)];
    const [fall, color, phase] = [random(28, 60), pick(colors), random(0, 6)];
    return {
      age: -random(0, 1.1), life: 4,
      draw(k, dt) {
        x += (drift + Math.sin(this.age * 4 + phase) * 14) * dt;
        y += fall * dt;
        pen.fillStyle = color;
        const wide = Math.sin(this.age * 9 + phase) > 0;
        pen.fillRect(Math.round(x), Math.round(y), wide ? 3 : 1, wide ? 2 : 3);
      },
    };
  }));
}

/** The new screen appears out of darkness, block by block, from the middle. */
export function reveal() {
  const [w, h, block] = [innerWidth / P, innerHeight / P, 10];
  const far = Math.hypot(w, h) / 2;
  const blocks = [];
  for (let x = 0; x < w; x += block) for (let y = 0; y < h; y += block) blocks.push([x, y, 0.15 + 0.7 * (Math.hypot(x - w / 2, y - h / 2) / far) + random(0, 0.15)]);
  things = []; // whatever was flying about belongs to the old screen
  add({ age: 0, life: 0.6, draw(k) { pen.fillStyle = INK; for (const [x, y, end] of blocks) if (k < end) pen.fillRect(x, y, block, block); } });
}

export function shake(el, power = 2, ms = 320) {
  if (calm.matches || !el) return;
  const steps = Math.ceil(ms / 40);
  el.animate(Array.from({ length: steps + 1 }, (_, i) => {
    const left = power * P * (1 - i / steps);
    return { transform: `translate(${Math.round(random(-left, left) / 2) * 2}px, ${Math.round(random(-left, left) / 2) * 2}px)`, easing: "steps(1)" };
  }), { duration: ms });
}

/**
 * Move `node` between two places in short hops, like a sprite. It follows a small arc,
 * and if `flip` is given it turns over on the way and lands as that instead.
 */
export async function fly(layer, node, from, to, ms, { flip = null, lift = 36, delay = 0 } = {}) {
  if (!from || !to || ms < 60) return;
  const side = (what, back) => {
    const el = document.createElement("div");
    el.className = "side";
    el.append(what);
    if (back) el.style.opacity = 0;
    return el;
  };
  const box = document.createElement("div");
  box.className = "flight";
  box.style.cssText = `left:${from.left}px;top:${from.top}px;--w:${from.width}px;width:${from.width}px;height:${from.height}px`;
  const sides = flip ? [side(node), side(flip, true)] : [side(node)];
  box.append(...sides);
  layer.append(box);
  const hops = Math.max(4, Math.round(ms / 34));
  const path = Array.from({ length: hops + 1 }, (_, i) => {
    const t = i / hops;
    const k = t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2;
    const snap = (v) => Math.round(v / 2) * 2;
    const x = snap((to.left - from.left) * k);
    const y = snap((to.top - from.top) * k - lift * Math.sin(Math.PI * k));
    const scale = 1 + (to.width / from.width - 1) * k;
    const turn = flip ? Math.max(0.06, Math.abs(Math.cos(Math.PI * k))) : 1;
    return { transform: `translate(${x + (from.width * scale * (1 - turn)) / 2}px,${y}px) scale(${scale * turn},${scale})`, easing: "steps(1)" };
  });
  const timing = { duration: ms, delay, fill: "both" };
  box.animate(path, timing);
  if (flip) {
    sides[0].animate([{ opacity: 1, easing: "steps(1)" }, { opacity: 0, offset: 0.5 }, { opacity: 0 }], timing);
    sides[1].animate([{ opacity: 0, easing: "steps(1)" }, { opacity: 1, offset: 0.5 }, { opacity: 1 }], timing);
  }
  await wait(ms + delay);
  box.remove();
}
