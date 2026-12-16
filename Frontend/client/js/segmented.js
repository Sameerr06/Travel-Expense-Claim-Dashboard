// Segmented control with a sliding, stretchy thumb, built from an existing <select>.
//
// The <select> stays in the page (hidden) and remains the source of truth, so
// the list script still reads select.value and listens for "change". Setting
// select.value from code moves the thumb without animation.
//
// Keyboard: arrow keys, Home and End move the selection (radio group pattern).
// Pointer: click a segment, or drag the thumb and release (a quick flick
// carries it on to the next segment).

const EASE_OUT = (p) => 1 - Math.pow(1 - p, 5);
const SPRING_UI = { duration: 0.3, bounce: 0 };
const SPRING_MOMENTUM = { duration: 0.4, bounce: 0.2 };
const SPRING_RELAX = { duration: 0.16, bounce: 0 };
const DILATE = 0.19;
const HANDOFF = 0.105;
const FLICK = 110;
const MAX_VELOCITY = 2000;
const DEADZONE = 4;
const SLOP = 10;
const RUBBER = 0.55;
const STRETCH = 100;
const SQUASH = 3;
const GLIDE = 75;

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const rubber = (over, dim) => (over * dim * RUBBER) / (dim + RUBBER * Math.abs(over));
const project = (v) => {
  const d = 1 - 0.1 * Math.pow(0.05, GLIDE / 100);
  return ((v / 1000) * d) / (1 - d);
};
const velocityOf = (hist, now) => {
  const recent = hist.filter(([t]) => now - t <= 100);
  if (recent.length < 2) return 0;
  const [t0, x0] = recent[0];
  const [t1, x1] = recent[recent.length - 1];
  return t1 - t0 >= 8 ? ((x1 - x0) / (t1 - t0)) * 1000 : 0;
};
const nearestSlot = (slots, x) => {
  let best = 0;
  for (let i = 1; i < slots.length; i += 1) {
    const mid = (slots[i].l + slots[i].r) / 2;
    const bestMid = (slots[best].l + slots[best].r) / 2;
    if (Math.abs(mid - x) < Math.abs(bestMid - x)) best = i;
  }
  return best;
};

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const nativeValue = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
const nativeIndex = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "selectedIndex");

// One animated number: a spring (with velocity) or an ease-out tween.
class Motion {
  constructor(onFrame) {
    this.value = 0;
    this.velocity = 0;
    this.onFrame = onFrame;
    this.frame = 0;
    this.lastSet = 0;
  }

  stop() {
    cancelAnimationFrame(this.frame);
    this.frame = 0;
  }

  jump(value) {
    this.stop();
    this.value = value;
    this.velocity = 0;
    this.onFrame();
  }

  set(value) {
    this.stop();
    const now = performance.now();
    const dt = now - this.lastSet;
    this.velocity = dt > 0 && dt < 100 ? ((value - this.value) / dt) * 1000 : 0;
    this.lastSet = now;
    this.value = value;
    this.onFrame();
  }

  tween(to, seconds) {
    this.stop();
    const from = this.value;
    const start = performance.now();
    return new Promise((resolve) => {
      const step = (now) => {
        const p = Math.min(1, (now - start) / (seconds * 1000));
        const next = from + (to - from) * EASE_OUT(p);
        this.velocity = ((next - this.value) / 16) * 1000;
        this.value = next;
        this.onFrame();
        if (p < 1) this.frame = requestAnimationFrame(step);
        else { this.frame = 0; this.velocity = 0; resolve(); }
      };
      this.frame = requestAnimationFrame(step);
    });
  }

  spring(to, { duration, bounce }, velocity = this.velocity) {
    this.stop();
    const omega = 6.6 / duration;
    const zeta = 1 - bounce;
    let last = performance.now();
    this.velocity = velocity;
    return new Promise((resolve) => {
      const step = (now) => {
        let left = Math.min(64, now - last) / 1000;
        last = now;
        while (left > 0) {
          const h = Math.min(left, 0.002);
          const accel = -omega * omega * (this.value - to) - 2 * zeta * omega * this.velocity;
          this.velocity += accel * h;
          this.value += this.velocity * h;
          left -= h;
        }
        this.onFrame();
        if (Math.abs(this.value - to) < 0.05 && Math.abs(this.velocity) < 5) {
          this.value = to;
          this.velocity = 0;
          this.onFrame();
          this.frame = 0;
          resolve();
        } else {
          this.frame = requestAnimationFrame(step);
        }
      };
      this.frame = requestAnimationFrame(step);
    });
  }
}

export function segmentedFromSelect(select) {
  const label = document.querySelector(`label[for="${select.id}"]`);
  const options = Array.from(select.options);

  const track = document.createElement("div");
  track.className = "segment";
  track.setAttribute("role", "radiogroup");
  if (label) {
    label.id = label.id || `${select.id}-label`;
    label.removeAttribute("for");
    track.setAttribute("aria-labelledby", label.id);
  }

  const thumb = document.createElement("div");
  thumb.className = "segment__thumb";
  thumb.setAttribute("aria-hidden", "true");

  const items = options.map((option) => {
    const text = option.dataset.label || option.textContent;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "segment__item";
    button.setAttribute("role", "radio");
    button.textContent = text;
    if (text !== option.textContent) button.setAttribute("aria-label", option.textContent);
    track.appendChild(button);

    const copy = document.createElement("span");
    copy.className = "segment__item segment__copy";
    copy.textContent = text;
    thumb.appendChild(copy);
    return button;
  });
  track.appendChild(thumb);

  select.hidden = true;
  select.tabIndex = -1;
  select.after(track);

  let inset = 4;
  let innerW = 0;
  let slots = [];
  let box = null;
  let committed = Math.max(0, select.selectedIndex);
  let handoff = 0;
  let gen = 0;
  let drag = null;

  const render = () => {
    const right = Math.max(0, innerW - edgeR.value);
    const left = Math.max(0, edgeL.value);
    thumb.style.clipPath = `inset(0 ${right}px 0 ${left}px round var(--seg-thumb-radius))`;
  };
  const edgeL = new Motion(render);
  const edgeR = new Motion(render);

  const paintSelection = () => {
    items.forEach((button, i) => {
      const on = i === committed;
      button.setAttribute("aria-checked", on ? "true" : "false");
      button.tabIndex = on ? 0 : -1;
    });
  };

  const jumpTo = (i) => {
    const s = slots[i];
    if (!s) return;
    clearTimeout(handoff);
    gen += 1;
    edgeL.jump(s.l);
    edgeR.jump(s.r);
  };

  const measure = () => {
    const rect = track.getBoundingClientRect();
    if (!rect.width) return;
    inset = parseFloat(getComputedStyle(track).paddingLeft) || 0;
    box = rect;
    slots = items.map((el) => {
      const r = el.getBoundingClientRect();
      return { l: r.left - rect.left - inset, r: r.right - rect.left - inset };
    });
    innerW = rect.width - inset * 2;
    jumpTo(committed);
  };

  const land = (to, v, flick, withSquash) => {
    const b = slots[to];
    if (!b) return;
    const g = ++gen;
    const dir = Math.sign((b.l + b.r) / 2 - (edgeL.value + edgeR.value) / 2) || 1;
    const [lead, leadTo, trail, trailTo] = dir > 0 ? [edgeR, b.r, edgeL, b.l] : [edgeL, b.l, edgeR, b.r];
    const velocityFor = (m) => clamp(v === null ? m.velocity : v, -MAX_VELOCITY, MAX_VELOCITY);
    lead.spring(leadTo, flick ? SPRING_MOMENTUM : SPRING_UI, velocityFor(lead));
    const trailVelocity = velocityFor(trail);
    if (!withSquash) {
      trail.spring(trailTo, SPRING_UI, trailVelocity);
      return;
    }
    trail.spring(trailTo + dir * SQUASH, SPRING_UI, trailVelocity).then(() => {
      if (gen === g) trail.spring(trailTo, SPRING_RELAX, 0);
    });
  };

  const travel = (from, to) => {
    const a = slots[from];
    const b = slots[to];
    if (!a || !b) return;
    clearTimeout(handoff);
    gen += 1;
    if (reduceMotion.matches) {
      edgeL.jump(b.l);
      edgeR.jump(b.r);
      return;
    }
    const u = STRETCH / (100 * Math.sqrt(Math.abs(to - from) || 1));
    edgeL.tween(b.l + (Math.min(a.l, b.l) - b.l) * u, DILATE);
    edgeR.tween(b.r + (Math.max(a.r, b.r) - b.r) * u, DILATE);
    handoff = setTimeout(() => land(to, null, false, true), HANDOFF * 1000);
  };

  // Choose a segment: update the hidden select and tell the page.
  const commit = (i) => {
    const changed = i !== committed;
    committed = i;
    paintSelection();
    if (!changed) return;
    nativeValue.set.call(select, options[i].value);
    select.dispatchEvent(new Event("change", { bubbles: true }));
  };

  // A value set from code (URL, "Clear all") moves the thumb straight there.
  const syncFromSelect = () => {
    const i = Math.max(0, nativeIndex.get.call(select));
    if (i === committed) return;
    committed = i;
    paintSelection();
    if (!drag) jumpTo(i);
  };
  Object.defineProperty(select, "value", {
    configurable: true,
    get: () => nativeValue.get.call(select),
    set: (v) => { nativeValue.set.call(select, v); syncFromSelect(); },
  });
  Object.defineProperty(select, "selectedIndex", {
    configurable: true,
    get: () => nativeIndex.get.call(select),
    set: (v) => { nativeIndex.set.call(select, v); syncFromSelect(); },
  });

  const localX = (e) => e.clientX - (box ? box.left : 0) - inset;

  items.forEach((button, i) => {
    button.addEventListener("pointerdown", (e) => {
      if (drag || e.button !== 0) return;
      box = track.getBoundingClientRect();
      try { button.setPointerCapture(e.pointerId); } catch { /* not supported */ }
      const x = localX(e);
      const onThumb = x >= edgeL.value && x <= edgeR.value;
      drag = { id: e.pointerId, x0: x, slot: i, onThumb, live: false, offset: 0, w: 0, hist: [[e.timeStamp, x]] };
      if (onThumb) {
        clearTimeout(handoff);
        gen += 1;
        edgeL.stop();
        edgeR.stop();
      } else if (!reduceMotion.matches) {
        button.dataset.pressed = "";
      }
    });

    // Keyboard and assistive tech "click" (detail 0); pointer clicks are handled on release.
    button.addEventListener("click", (e) => {
      if (e.detail !== 0 || i === committed) return;
      const from = committed;
      commit(i);
      travel(from, i);
    });

    button.addEventListener("keydown", (e) => {
      const last = items.length - 1;
      let next = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") next = clamp(committed + 1, 0, last);
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = clamp(committed - 1, 0, last);
      else if (e.key === "Home") next = 0;
      else if (e.key === "End") next = last;
      if (next === null) return;
      e.preventDefault();
      if (next === committed) return;
      const from = committed;
      commit(next);
      travel(from, next);
      items[next].focus();
    });
  });

  const release = () => {
    const d = drag;
    drag = null;
    delete track.dataset.held;
    delete items[d.slot].dataset.pressed;
    return d;
  };

  track.addEventListener("pointermove", (e) => {
    const d = drag;
    if (!d || e.pointerId !== d.id || !d.onThumb) return;
    const x = localX(e);
    d.hist.push([e.timeStamp, x]);
    if (d.hist.length > 8) d.hist.shift();
    if (!d.live) {
      if (Math.abs(x - d.x0) < DEADZONE) return;
      d.live = true;
      d.offset = d.x0 - edgeL.value;
      d.w = edgeR.value - edgeL.value;
      track.dataset.held = "";
    }
    const l = x - d.offset;
    const maxL = innerW - d.w;
    if (reduceMotion.matches) {
      const c = clamp(l, 0, maxL);
      edgeL.set(c);
      edgeR.set(c + d.w);
    } else if (l < 0) {
      edgeL.set(0);
      edgeR.set(d.w - rubber(-l, d.w));
    } else if (l > maxL) {
      edgeR.set(innerW);
      edgeL.set(maxL + rubber(l - maxL, d.w));
    } else {
      edgeL.set(l);
      edgeR.set(l + d.w);
    }
  });

  track.addEventListener("pointerup", (e) => {
    const d = drag;
    if (!d || e.pointerId !== d.id) return;
    release();
    const x = localX(e);
    if (!d.live) {
      if (Math.abs(x - d.x0) <= SLOP && d.slot !== committed) {
        const from = committed;
        commit(d.slot);
        travel(from, d.slot);
      } else if (d.onThumb) {
        if (reduceMotion.matches) jumpTo(committed);
        else land(committed, null, false, false);
      }
      return;
    }
    const v = velocityOf(d.hist, e.timeStamp);
    const flick = Math.abs(v) > FLICK;
    let to = nearestSlot(slots, (edgeL.value + edgeR.value) / 2 + project(v));
    if (flick && to === committed) to = clamp(to + Math.sign(v), 0, items.length - 1);
    commit(to);
    if (reduceMotion.matches) jumpTo(to);
    else land(to, v, flick, flick);
  });

  const cancel = (e) => {
    const d = drag;
    if (!d || e.pointerId !== d.id) return;
    release();
    if (!d.onThumb) return;
    if (reduceMotion.matches) jumpTo(committed);
    else land(committed, null, false, false);
  };
  track.addEventListener("pointercancel", cancel);
  track.addEventListener("lostpointercapture", cancel);

  paintSelection();
  new ResizeObserver(measure).observe(track);
  if (document.fonts) document.fonts.ready.then(measure);
  measure();
  return track;
}
