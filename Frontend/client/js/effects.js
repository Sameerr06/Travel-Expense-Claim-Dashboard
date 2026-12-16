// Visual effects only: no data, no behaviour changes. Loaded on every page.
//
// Plain-JS versions of effects in the style of React Bits:
//   click sparks  - short lines burst from the point where a control is clicked
//   magnet        - primary buttons lean a little toward the pointer
//   spotlight     - cards light up softly under the pointer
//   tilt          - the sign-in choice cards tilt in 3D under the pointer
//   animated list - claim rows fade and rise in, one after another
//   aurora        - slow, soft colour fields behind the page
//
// Everything is decorative (aria-hidden, pointer-events: none) and is switched
// off when the user asks for reduced motion. Magnet and tilt need a mouse.

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");

const CLICKABLE = "button, .btn, .role-choice a, .segment__item";
const PRIMARY = ".btn:not(.btn-secondary):not(.btn-ghost), button:not(.btn-secondary):not(.btn-ghost):not(.link-button):not(.segment__item)";
const SPOTLIGHT = ".card, .role-choice a";

// ---------- Aurora background ----------
function addAurora() {
  const aurora = document.createElement("div");
  aurora.className = "fx-aurora";
  aurora.setAttribute("aria-hidden", "true");
  aurora.innerHTML = "<span></span><span></span><span></span>";
  document.body.prepend(aurora);
}

// ---------- Click sparks ----------
function addClickSparks() {
  const canvas = document.createElement("canvas");
  canvas.className = "fx-sparks";
  canvas.setAttribute("aria-hidden", "true");
  document.body.appendChild(canvas);
  const ctx = canvas.getContext("2d");
  const sparks = [];
  let frame = 0;

  const resize = () => {
    const dpr = window.devicePixelRatio || 1;
    canvas.width = window.innerWidth * dpr;
    canvas.height = window.innerHeight * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  resize();
  window.addEventListener("resize", resize);

  const draw = (now) => {
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    for (let i = sparks.length - 1; i >= 0; i -= 1) {
      const s = sparks[i];
      const p = (now - s.start) / 420;
      if (p >= 1) { sparks.splice(i, 1); continue; }
      const eased = p * (2 - p);
      const dist = eased * 22;
      const len = 9 * (1 - eased);
      const x1 = s.x + dist * Math.cos(s.angle);
      const y1 = s.y + dist * Math.sin(s.angle);
      ctx.strokeStyle = s.color;
      ctx.globalAlpha = 1 - p;
      ctx.lineWidth = 2;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x1 + len * Math.cos(s.angle), y1 + len * Math.sin(s.angle));
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    frame = sparks.length ? requestAnimationFrame(draw) : 0;
  };

  document.addEventListener("pointerdown", (e) => {
    if (reduceMotion.matches || e.button !== 0) return;
    const target = e.target.closest(CLICKABLE);
    if (!target || target.disabled) return;
    const color = getComputedStyle(document.documentElement).getPropertyValue("--fx-spark").trim() || "#2453d6";
    const start = performance.now();
    for (let i = 0; i < 8; i += 1) {
      sparks.push({ x: e.clientX, y: e.clientY, angle: (Math.PI * 2 * i) / 8, start, color });
    }
    if (!frame) frame = requestAnimationFrame(draw);
  });
}

// ---------- Magnet ----------
function bindMagnet(el) {
  if (el.dataset.fxMagnet !== undefined) return;
  el.dataset.fxMagnet = "";
  const PAD = 40;
  const STRENGTH = 6;
  let active = false;

  document.addEventListener("pointermove", (e) => {
    if (reduceMotion.matches || !finePointer.matches || el.disabled) return;
    const r = el.getBoundingClientRect();
    if (!r.width) return;
    const inside = e.clientX > r.left - PAD && e.clientX < r.right + PAD
      && e.clientY > r.top - PAD && e.clientY < r.bottom + PAD;
    if (inside) {
      const dx = (e.clientX - (r.left + r.width / 2)) / STRENGTH;
      const dy = (e.clientY - (r.top + r.height / 2)) / STRENGTH;
      el.style.setProperty("--fx-mx", `${Math.max(-8, Math.min(8, dx))}px`);
      el.style.setProperty("--fx-my", `${Math.max(-6, Math.min(6, dy))}px`);
      if (!active) { active = true; el.classList.add("fx-magnet-on"); }
    } else if (active) {
      active = false;
      el.classList.remove("fx-magnet-on");
      el.style.removeProperty("--fx-mx");
      el.style.removeProperty("--fx-my");
    }
  }, { passive: true });
}

// ---------- Spotlight cards and tilt ----------
function bindPointerGlow() {
  document.addEventListener("pointermove", (e) => {
    if (reduceMotion.matches || !finePointer.matches) return;
    const card = e.target.closest(SPOTLIGHT);
    if (!card) return;
    const r = card.getBoundingClientRect();
    card.style.setProperty("--fx-x", `${e.clientX - r.left}px`);
    card.style.setProperty("--fx-y", `${e.clientY - r.top}px`);
    if (card.matches(".role-choice a")) {
      const rx = ((e.clientY - r.top) / r.height - 0.5) * -8;
      const ry = ((e.clientX - r.left) / r.width - 0.5) * 8;
      card.style.setProperty("--fx-rx", `${rx}deg`);
      card.style.setProperty("--fx-ry", `${ry}deg`);
    }
  }, { passive: true });

  document.addEventListener("pointerout", (e) => {
    const card = e.target.closest(".role-choice a");
    if (card && !card.contains(e.relatedTarget)) {
      card.style.removeProperty("--fx-rx");
      card.style.removeProperty("--fx-ry");
    }
  });
}

// ---------- Animated list ----------
function staggerRows(container) {
  const rows = Array.from(container.children);
  rows.forEach((row, i) => {
    row.style.setProperty("--fx-i", String(Math.min(i, 12)));
    row.classList.remove("fx-rise");
    void row.offsetWidth; // restart the animation for re-used rows
    row.classList.add("fx-rise");
  });
}

function watchLists() {
  document.querySelectorAll("#claims-tbody, #history-list").forEach((list) => {
    let queued = false;
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; staggerRows(list); });
    }).observe(list, { childList: true });
  });
}

// ---------- Start ----------
function bindNewPrimaryButtons(root = document) {
  root.querySelectorAll(PRIMARY).forEach(bindMagnet);
}

addAurora();
addClickSparks();
bindPointerGlow();
bindNewPrimaryButtons();
watchLists();
document.documentElement.classList.add("fx-ready");
