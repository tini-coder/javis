// tini dashboard — "Bao", a small steamed-bun mascot under the chat dock's header.
//
// It floats and breathes, blinks now and then, and its eyes follow the pointer. Hover over it and it
// is petted: it squashes, squeezes its eyes into "> <", opens a big smile, blushes and sends up hearts.
// Click and it jumps.
// While Tini is answering it looks up and thinks; left alone for a while it dozes off.
// When the chat dock is hidden, Bao takes over the corner button that reopens it: click it to open the
// chat, and it hops now and then while there are unread events.
//
// The maths (gaze, spring, blink) is pure so it can be run in Node. Classic <script>, shared scope.

const BUN_REACH = 240;         // px from the bun at which its gaze is at full strength
const BUN_BLINK_MS = 150;
const BUN_SLEEP_AFTER_MS = 25000;

// ---- pure helpers ------------------------------------------------------------------------------

// Direction (unit vector) and strength (0..1) of the pointer relative to the bun.
function bunGaze(dx, dy, reach = BUN_REACH) {
  const d = Math.hypot(dx, dy);
  return d ? {x: dx / d, y: dy / d, m: Math.min(1, d / reach)} : {x: 0, y: 0, m: 0};
}
// One step of a damped spring pulling s.x towards `target`; dt is in 60 fps frames. Underdamped on purpose: it wobbles.
function bunSpring(s, target, stiffness, damping, dt) {
  s.v += (target - s.x) * stiffness * dt;
  s.v *= Math.pow(damping, dt);
  s.x += s.v * dt;
  return s.x;
}
// How open the eyelids are `elapsed` ms into a blink: 1 open, about 0.1 shut half-way through.
function bunBlinkScale(elapsed) {
  const p = Math.min(1, Math.max(0, elapsed / BUN_BLINK_MS));
  return 1 - 0.9 * Math.sin(Math.PI * p);
}
const bunClamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// ---- the drawing -------------------------------------------------------------------------------

const BUN_HEART = `<svg viewBox="0 0 24 22" width="11" height="10"><path d="M12 21S2.2 14.6 2.2 7.6C2.2 4.2 4.7 2 7.5 2c2 0 3.6 1 4.5 2.6C12.9 3 14.5 2 16.5 2c2.8 0 5.3 2.2 5.3 5.6C21.8 14.6 12 21 12 21z" fill="#ff6f8f"/></svg>`;

// Two looks, one drawing: a peach-cream dome with an orange-brown outline, or a black-and-white sticker.
// Change BUN_LOOK to switch. The hearts stay pink in both.
const BUN_LOOKS = {
  peach: {stops: ["#fdf1de", "#f9e0bd", "#f4cf9f"], outline: "#e9b87c", outlineW: 2.6, shine: "#fff", blush: "#f2706a", ink: "#3a2418", tongue: "#ff8a9b"},
  mono:  {stops: ["#ffffff", "#f8f8f9", "#e3e3e7"], outline: "#1f1f23", outlineW: 2.8, shine: "#d2d2d8", blush: "#d4d4da", ink: "#1f1f23", tongue: "#c9c9ce"},
};
const BUN_LOOK = "mono";

// Resting face: round eyes that look about, a small smile. Petted face: "> <" eyes and a big open smile with a tongue.
function bunSvg(name) {
  const c = BUN_LOOKS[name] || BUN_LOOKS.peach;
  const eye = `<ellipse rx="5.3" ry="6.5" fill="${c.ink}"/><circle cx="-1.7" cy="-2.4" r="1.9" fill="#fff"/><circle cx="1.9" cy="2.4" r=".9" fill="#fff" opacity=".9"/>`;
  return `<svg viewBox="0 0 120 108" role="img" aria-label="Bao, chú bánh bao linh vật">
  <defs><linearGradient id="bun-g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c.stops[0]}"/><stop offset=".6" stop-color="${c.stops[1]}"/><stop offset="1" stop-color="${c.stops[2]}"/></linearGradient></defs>
  <ellipse id="bun-shadow" cx="60" cy="106" rx="34" ry="4" fill="#000" opacity=".14"/>
  <g id="bun-body">
    <path class="bun-hit" d="M9 72C9 38 31 14 60 14s51 24 51 58c0 20-18 28-51 28S9 92 9 72z" fill="url(#bun-g)" stroke="${c.outline}" stroke-width="${c.outlineW}" stroke-linejoin="round"/>
    <g pointer-events="none" fill="none" stroke="${c.shine}" stroke-linecap="round">
      <path d="M24 56C22 42 31 29 46 24" stroke-width="6" opacity=".85"/>
      <circle cx="90" cy="46" r="2.6" fill="${c.shine}" stroke="none" opacity=".85"/><circle cx="94" cy="55" r="1.4" fill="${c.shine}" stroke="none" opacity=".85"/>
    </g>
    <g id="bun-face" pointer-events="none">
      <ellipse class="bun-blush" cx="25" cy="79" rx="8" ry="4.8" fill="${c.blush}"/><ellipse class="bun-blush" cx="95" cy="79" rx="8" ry="4.8" fill="${c.blush}"/>
      <g id="bun-eyeL" transform="translate(41 66)"><g class="bun-gaze"><g class="bun-lid">${eye}</g></g>
        <path class="bun-arc" d="M-8-8L7 0L-8 8" fill="none" stroke="${c.ink}" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/></g>
      <g id="bun-eyeR" transform="translate(79 66)"><g class="bun-gaze"><g class="bun-lid">${eye}</g></g>
        <path class="bun-arc" d="M8-8L-7 0L8 8" fill="none" stroke="${c.ink}" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/></g>
      <path class="bun-mouth-smile" d="M53 82Q60 88 67 82" fill="none" stroke="${c.ink}" stroke-width="2.6" stroke-linecap="round"/>
      <g class="bun-mouth-open"><path d="M49 76H71Q71 93 60 93Q49 93 49 76z" fill="${c.ink}" stroke="${c.ink}" stroke-width="2" stroke-linejoin="round"/><path d="M54 90Q60 82 66 90Q60 94 54 90z" fill="${c.tongue}"/></g>
    </g>
  </g>
</svg>`;
}
const BUN_SVG = bunSvg(BUN_LOOK);

function bunEnsureStyle() {
  if (document.getElementById("bun-style")) return;
  const el = document.createElement("style");
  el.id = "bun-style";
  el.textContent = `
.bun-stage{display:flex;flex-direction:column;align-items:center;padding:10px 0 0px; user-select:none; margin-bottom: -16px}
.bun-wrap{position:relative;width:46px;height:41px}
.bun-wrap svg{width:100%;height:100%;overflow:visible;display:block;pointer-events:none}
.bun-hit{cursor:pointer;pointer-events:all}
.bun-label{display:flex;flex-direction:column;align-items:center;line-height:1.2;margin-top:1px}
.bun-label b{font-size:11.5px;font-weight:650}.bun-label span{font-size:10px;color:var(--ink3)}
.bun-heart{position:absolute;pointer-events:none;animation:bun-heart 1.1s ease-out forwards}
@keyframes bun-heart{0%{opacity:0;transform:translateY(5px) scale(.5)}20%{opacity:1}100%{opacity:0;transform:translateY(-22px) scale(1) rotate(var(--r,8deg))}}
#dock-reopen.bun-on{background:transparent;box-shadow:none;border:0;padding:0;min-height:0;gap:0;animation:none!important;width:46px;height:41px;align-items:flex-start}
#dock-reopen.bun-on .dock-reopen-text{display:none}
#dock-reopen.bun-on .bun-stage{padding:0;border:0}
#dock-reopen.bun-on .bun-label{display:none}
#dock-reopen.bun-on .dock-reopen-badge{position:absolute;top:-6px;right:-6px}
.bun-arc,.bun-mouth-open{display:none}
.bun-stage.happy .bun-lid{display:none}.bun-stage.happy .bun-arc{display:inline}
.bun-stage.happy .bun-mouth-smile{display:none}.bun-stage.happy .bun-mouth-open{display:inline}
.bun-blush{opacity:.55;transition:opacity .2s}.bun-stage.happy .bun-blush{opacity:.95}
@media (max-height:700px){.bun-label{display:none}.bun-wrap{width:38px;height:34px}.bun-stage{padding-top:6px}}
@media (prefers-reduced-motion:reduce){.bun-heart{animation:none}}
`;
  document.head.appendChild(el);
}

// ---- behaviour ---------------------------------------------------------------------------------

const bunState = {
  stage: null, svg: null, pointer: null, last: 0, happy: false, sleepy: false, thinking: false,
  lastMove: 0, nextBlink: 0, blinkAt: -1e9, heartTimer: 0, reduced: false,
  squash: {x: 0, v: 0}, lean: {x: 0, v: 0}, jump: {y: 0, v: 0}, look: {x: 0, v: 0}, lookY: {x: 0, v: 0},
};

function bunSpawnHeart(burst) {
  const wrap = bunState.stage && bunState.stage.querySelector(".bun-wrap");
  if (!wrap || bunState.reduced || wrap.querySelectorAll(".bun-heart").length > 6) return;
  const heart = document.createElement("span");
  heart.className = "bun-heart";
  heart.innerHTML = BUN_HEART;
  const w = wrap.clientWidth, h = wrap.clientHeight;
  heart.style.left = (w / 2 - 5 + (Math.random() - 0.5) * w * (burst ? 0.64 : 0.4)) + "px";
  heart.style.top = (h * (burst ? 0.06 : 0.16)) + "px";
  heart.style.setProperty("--r", ((Math.random() - 0.5) * 30).toFixed(0) + "deg");
  heart.addEventListener("animationend", () => heart.remove());
  wrap.appendChild(heart);
}

function bunSetHappy(on) {
  if (bunState.happy === on) return;
  bunState.happy = on;
  bunState.stage.classList.toggle("happy", on);
  clearInterval(bunState.heartTimer);
  if (on) {
    bunState.squash.v += 0.28;                 // the squash wobbles on the way in
    bunSpawnHeart(false);
    bunState.heartTimer = setInterval(() => bunSpawnHeart(false), 420);
  }
}
function bunPoke() {                            // a click: hop, squash on landing, a few hearts
  const s = bunState;
  if (s.reduced || document.body.classList.contains("dock-closed")) return;   // in the corner a click opens the chat instead
  if (s.jump.y === 0) s.jump.v = -4.6;
  [0, 90, 180].forEach(ms => setTimeout(() => bunSpawnHeart(true), ms));
}

function bunApply(t, eyes, face, body, shadow, blinkScale) {
  const s = bunState, svg = s.svg;
  const eyeL = svg.querySelector("#bun-eyeL"), eyeR = svg.querySelector("#bun-eyeR");
  [eyeL, eyeR].forEach(eye => {
    eye.querySelector(".bun-gaze").setAttribute("transform", `translate(${eyes.x.toFixed(2)} ${eyes.y.toFixed(2)})`);
    eye.querySelector(".bun-lid").setAttribute("transform", `scale(1 ${blinkScale.toFixed(3)})`);
  });
  svg.querySelector("#bun-face").setAttribute("transform", `translate(${face.x.toFixed(2)} ${face.y.toFixed(2)})`);
  svg.querySelector("#bun-body").setAttribute("transform",
    `translate(${body.x.toFixed(2)} ${body.y.toFixed(2)}) rotate(${body.rot.toFixed(2)} 60 100) translate(60 100) scale(${body.sx.toFixed(3)} ${body.sy.toFixed(3)}) translate(-60 -100)`);
  svg.querySelector("#bun-shadow").setAttribute("transform", `translate(60 106) scale(${shadow.toFixed(3)} 1) translate(-60 -106)`);
}

// One animation frame. `now` in ms. Exposed so a test can step it by hand.
function bunTick(now) {
  const s = bunState;
  if (!s.stage || !s.stage.offsetParent) { s.last = now; return; }          // dock closed or hidden
  const dt = Math.min(3, (now - (s.last || now)) / 16.667 || 1);
  s.last = now;
  const t = now / 1000;
  if (!s.sleepy && !s.thinking && now - s.lastMove > BUN_SLEEP_AFTER_MS) s.sleepy = true;   // nobody about: doze off

  // where it is looking: at the pointer, up and to the side while thinking, a little down when alone
  const r = s.svg.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height * 0.66;
  let g = s.pointer ? bunGaze(s.pointer.x - cx, s.pointer.y - cy) : {x: 0, y: 0.25, m: 0.5};
  if (s.thinking) g = {x: 0.7, y: -0.7, m: 1};
  if (s.sleepy) g = {x: 0, y: 0.6, m: 0.6};
  bunSpring(s.look, g.x * g.m, 0.18, 0.7, dt);
  bunSpring(s.lookY, g.y * g.m, 0.18, 0.7, dt);
  const lx = s.look.x, ly = s.lookY.x;

  // body: squash while petted, lean towards the pointer, hop, bob and breathe
  bunSpring(s.squash, s.happy ? 1 : 0, 0.22, 0.82, dt);
  bunSpring(s.lean, bunClamp(lx * 5, -5, 5) + (s.happy ? Math.sin(t * 13) * 1.6 : 0), 0.14, 0.78, dt);
  let jumpY = s.jump.y;
  if (s.jump.v !== 0 || jumpY < 0) {
    s.jump.v += 0.5 * dt; jumpY += s.jump.v * dt;
    if (jumpY >= 0) { jumpY = 0; if (s.jump.v > 1) s.squash.v += 0.35; s.jump.v = 0; }
    s.jump.y = jumpY;
  }
  const bob = Math.sin(t * (s.sleepy ? 1.1 : 2.1)) * (s.sleepy ? 1.2 : 2.0);
  const breathe = 1 + Math.sin(t * 2.1 + 0.5) * 0.012;
  const sq = s.squash.x;

  // blinking: every few seconds; eyes droop when asleep
  if (now > s.nextBlink) { s.blinkAt = now; s.nextBlink = now + 2500 + Math.random() * 3000; }
  let lid = bunBlinkScale(now - s.blinkAt);
  if (s.sleepy) lid = Math.min(lid, 0.4);

  bunApply(t, {x: lx * 2.6, y: ly * 2.2}, {x: lx * 3.2, y: ly * 2.2},
           {x: lx * 3, y: bob + jumpY, rot: s.lean.x, sx: (1 + 0.06 * sq) * breathe, sy: (1 - 0.07 * sq) * (2 - breathe)},
           bunClamp(1 + bob * 0.02 - jumpY * 0.02, 0.6, 1.2), lid);

  // in the corner with unread events: a little hop now and then
  const reopen = document.getElementById("dock-reopen");
  if (reopen && reopen.classList.contains("bun-on") && reopen.classList.contains("has-badge") && now > (s.attentionAt || 0)) {
    s.attentionAt = now + 4500;
    if (s.jump.y === 0 && s.jump.v === 0) s.jump.v = -4.6;
  }

  // reflect what Tini is doing in the label
  if (Math.floor(now / 300) !== s.statusTick) {
    s.statusTick = Math.floor(now / 300);
    const working = typeof CHAT !== "undefined" && CHAT.some(m => m.pending);
    if (working !== s.thinking) {
      s.thinking = working;
      if (working) { s.sleepy = false; s.lastMove = now; }        // work to do: wake up and look busy
      const label = document.getElementById("bun-status");
      if (label) label.textContent = working ? "Đang nghĩ..." : "Sẵn sàng";
    }
  }
}

// Where Bao lives: under the dock header while the chat is open, in the reopen button while it is hidden.
function bunPlace() {
  const s = bunState, reopen = document.getElementById("dock-reopen"), head = document.querySelector("#dock .dockhead");
  if (!s.stage || !reopen || !head) return;
  if (document.body.classList.contains("dock-closed")) {
    if (s.stage.parentElement !== reopen) reopen.insertBefore(s.stage, reopen.firstChild);
    reopen.classList.add("bun-on");
    reopen.setAttribute("aria-label", "Mở chat");
    bunSetHappy(false);
  } else {
    reopen.classList.remove("bun-on");
    reopen.removeAttribute("aria-label");
    if (s.stage.previousElementSibling !== head) head.insertAdjacentElement("afterend", s.stage);
  }
}

function bunMount() {
  const dock = document.getElementById("dock"), head = dock && dock.querySelector(".dockhead");
  if (!head || document.getElementById("bun-stage")) return;
  bunEnsureStyle();
  const stage = document.createElement("div");
  stage.id = "bun-stage"; stage.className = "bun-stage";
  stage.innerHTML = `<div class="bun-wrap">${BUN_SVG}</div><div class="bun-label"><b>Bao</b><span id="bun-status">Sẵn sàng</span></div>`;
  head.insertAdjacentElement("afterend", stage);
  const s = bunState;
  s.stage = stage; s.svg = stage.querySelector("svg");
  s.reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  s.lastMove = performance.now(); s.nextBlink = s.lastMove + 2000;
  const hit = stage.querySelector(".bun-hit");
  hit.addEventListener("mouseenter", () => bunSetHappy(true));
  hit.addEventListener("mouseleave", () => bunSetHappy(false));
  hit.addEventListener("click", bunPoke);
  window.addEventListener("pointermove", e => {
    s.pointer = {x: e.clientX, y: e.clientY}; s.lastMove = performance.now();
    if (s.sleepy) { s.sleepy = false; s.squash.v += 0.2; }        // woken up: a little start
  });
  document.documentElement.addEventListener("mouseleave", () => { s.pointer = null; });
  new MutationObserver(bunPlace).observe(document.body, {attributes: true, attributeFilter: ["class"]});
  bunPlace();
  if (s.reduced) return;                                           // no animation loop: a still bun that still smiles when petted
  const frame = now => { bunTick(now); requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
}
bunMount();
