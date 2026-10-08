// tini dashboard — "Bao", a steamed-bun mascot under the chat dock's header.
//
// It floats and breathes, blinks now and then, and its eyes follow the pointer. Hover over it and it
// is petted: it squashes, closes its eyes in a smile, blushes and sends up hearts. Click and it jumps.
// While Tini is answering it looks up and thinks; left alone for a while it dozes off.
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

const BUN_HEART = `<svg viewBox="0 0 24 22" width="16" height="15"><path d="M12 21S2.2 14.6 2.2 7.6C2.2 4.2 4.7 2 7.5 2c2 0 3.6 1 4.5 2.6C12.9 3 14.5 2 16.5 2c2.8 0 5.3 2.2 5.3 5.6C21.8 14.6 12 21 12 21z" fill="#ff6f8f"/></svg>`;

const BUN_SVG = `<svg viewBox="0 0 120 116" role="img" aria-label="Bao, chú bánh bao linh vật">
  <defs><radialGradient id="bun-g" cx=".38" cy=".3" r=".85"><stop offset="0" stop-color="#fffdf8"/><stop offset=".55" stop-color="#f8ead3"/><stop offset="1" stop-color="#e6cca1"/></radialGradient></defs>
  <ellipse id="bun-shadow" cx="60" cy="110" rx="30" ry="4.5" fill="#000" opacity=".16"/>
  <g class="bun-steam"><path d="M46 24q-4-5 0-9t0-8"/><path d="M60 22q-4-5 0-9t0-8"/><path d="M74 24q-4-5 0-9t0-8"/></g>
  <g id="bun-body">
    <path class="bun-hit" d="M14 74C14 46 36 28 60 28s46 18 46 46c0 20-18 30-46 30S14 94 14 74z" fill="url(#bun-g)" stroke="#dcbf8e" stroke-width="1.6"/>
    <g fill="none" stroke="#dcbf8e" stroke-width="1.8" stroke-linecap="round" opacity=".9">
      <path d="M60 30C52 33 46 39 44 47"/><path d="M60 30C56 35 54 41 54 49"/><path d="M60 30C64 35 66 41 66 49"/><path d="M60 30C68 33 74 39 76 47"/>
    </g>
    <circle cx="60" cy="30" r="3.4" fill="#f4dfb8" stroke="#dcbf8e" stroke-width="1.5"/>
    <ellipse cx="37" cy="52" rx="13" ry="7" transform="rotate(-28 37 52)" fill="#fff" opacity=".55" pointer-events="none"/>
    <g id="bun-face" pointer-events="none">
      <ellipse class="bun-blush" cx="32" cy="87" rx="7" ry="4" fill="#ff9fa8"/><ellipse class="bun-blush" cx="88" cy="87" rx="7" ry="4" fill="#ff9fa8"/>
      <g id="bun-eyeL" transform="translate(44 77)"><g class="bun-gaze"><g class="bun-lid"><ellipse rx="6.4" ry="7.8" fill="#2a2030"/><circle cx="-2" cy="-3" r="2.3" fill="#fff"/><circle cx="2.4" cy="3" r="1.05" fill="#fff" opacity=".9"/></g></g>
        <path class="bun-arc" d="M-6.5 3Q0-6 6.5 3" fill="none" stroke="#2a2030" stroke-width="2.6" stroke-linecap="round"/></g>
      <g id="bun-eyeR" transform="translate(76 77)"><g class="bun-gaze"><g class="bun-lid"><ellipse rx="6.4" ry="7.8" fill="#2a2030"/><circle cx="-2" cy="-3" r="2.3" fill="#fff"/><circle cx="2.4" cy="3" r="1.05" fill="#fff" opacity=".9"/></g></g>
        <path class="bun-arc" d="M-6.5 3Q0-6 6.5 3" fill="none" stroke="#2a2030" stroke-width="2.6" stroke-linecap="round"/></g>
      <path class="bun-mouth-smile" d="M54 87Q60 92.5 66 87" fill="none" stroke="#8f4a3a" stroke-width="2.2" stroke-linecap="round"/>
      <path class="bun-mouth-open" d="M53 85Q60 99 67 85z" fill="#c4535f" stroke="#8f4a3a" stroke-width="1.4" stroke-linejoin="round"/>
    </g>
  </g>
</svg>`;

function bunEnsureStyle() {
  if (document.getElementById("bun-style")) return;
  const el = document.createElement("style");
  el.id = "bun-style";
  el.textContent = `
.bun-stage{display:flex;flex-direction:column;align-items:center;padding:14px 0 6px;border-bottom:1px solid var(--line);user-select:none}
.bun-wrap{position:relative;width:112px;height:108px}
.bun-wrap svg{width:100%;height:100%;overflow:visible;display:block;pointer-events:none}
.bun-hit{cursor:pointer;pointer-events:all}
.bun-label{display:flex;flex-direction:column;align-items:center;line-height:1.25;margin-top:2px}
.bun-label b{font-size:13px;font-weight:650}.bun-label span{font-size:11px;color:var(--ink3)}
.bun-steam path{fill:none;stroke:var(--ink3);stroke-width:2.2;stroke-linecap:round;opacity:0;transform-box:fill-box;transform-origin:center;animation:bun-steam 3.2s ease-in-out infinite}
.bun-steam path:nth-child(2){animation-delay:1.1s}.bun-steam path:nth-child(3){animation-delay:2.1s}
@keyframes bun-steam{0%{opacity:0;transform:translateY(6px)}25%{opacity:.42}100%{opacity:0;transform:translateY(-10px)}}
.bun-heart{position:absolute;pointer-events:none;animation:bun-heart 1.15s ease-out forwards}
@keyframes bun-heart{0%{opacity:0;transform:translateY(10px) scale(.5)}20%{opacity:1}100%{opacity:0;transform:translateY(-48px) scale(1) rotate(var(--r,8deg))}}
.bun-arc,.bun-mouth-open{display:none}
.bun-stage.happy .bun-lid{display:none}.bun-stage.happy .bun-arc{display:inline}
.bun-stage.happy .bun-mouth-smile{display:none}.bun-stage.happy .bun-mouth-open{display:inline}
.bun-blush{opacity:.5;transition:opacity .2s}.bun-stage.happy .bun-blush{opacity:.95}
@media (max-height:700px){.bun-label{display:none}.bun-wrap{width:90px;height:87px}.bun-stage{padding-top:10px}}
@media (prefers-reduced-motion:reduce){.bun-steam path,.bun-heart{animation:none}}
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
  heart.style.left = (46 + (Math.random() - 0.5) * (burst ? 70 : 44)) + "px";
  heart.style.top = (burst ? 10 : 20) + "px";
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
  if (s.reduced) return;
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
    `translate(${body.x.toFixed(2)} ${body.y.toFixed(2)}) rotate(${body.rot.toFixed(2)} 60 104) translate(60 104) scale(${body.sx.toFixed(3)} ${body.sy.toFixed(3)}) translate(-60 -104)`);
  svg.querySelector("#bun-shadow").setAttribute("transform", `translate(60 110) scale(${shadow.toFixed(3)} 1) translate(-60 -110)`);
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
  if (s.reduced) return;                                           // no animation loop: a still bun that still smiles when petted
  const frame = now => { bunTick(now); requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
}
bunMount();
