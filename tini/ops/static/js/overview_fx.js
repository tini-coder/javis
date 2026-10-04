// tini dashboard — CRM overview effects (#crm/overview).
// Loading: skeleton cards and ghost funnel bands, no numbers yet; the right column waits.
// First visit with data: numbers count up 0,1,2,... (expo-out), funnel bands open
// outward in sequence with a glow, and the right column's cards rise out of depth at
// different speeds with their contents trailing (a parallax reveal).
// After that first play the page renders final values with no motion, so the 5s
// poll and later visits never replay it. prefers-reduced-motion skips all of it.
// Classic <script>, shared scope; views.js decides what to render, this file plays it.

const FX_REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

(function injectOverviewFxStyle(){
  const css = `
.fx-num{font-variant-numeric:tabular-nums}
.fx-counting{color:var(--accent) !important;text-shadow:0 0 12px color-mix(in srgb,var(--accent) 55%,transparent)}
.fx-settle{animation:fxSettle .9s ease-out}
@keyframes fxSettle{from{text-shadow:0 0 18px var(--accent)}to{text-shadow:0 0 0 transparent}}
/* The skeleton holds placeholder text of the final size (transparent), so the card is the
   same height loading and loaded and nothing jumps when the numbers arrive. */
.fx-skel{display:inline-block;border-radius:6px;vertical-align:middle;color:transparent !important;user-select:none;
  background:linear-gradient(100deg,var(--line) 30%,var(--accent-soft) 50%,var(--line) 70%);
  background-size:220% 100%;animation:fxShimmer 1.3s linear infinite}
.fx-skel.sm{border-radius:4px}
@keyframes fxShimmer{from{background-position:130% 0}to{background-position:-90% 0}}
.fx-card{animation:fxCardIn .55s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i) * 80ms)}
@keyframes fxCardIn{from{opacity:0;transform:translateY(10px) scale(.97)}to{opacity:1;transform:none}}
.fx-band{transform-box:fill-box;transform-origin:50% 50%;animation:fxBandIn .8s cubic-bezier(.16,1,.3,1) both;
  animation-delay:calc(var(--i) * 130ms)}
@keyframes fxBandIn{0%{opacity:0;transform:scaleX(.06)}45%{opacity:1}100%{opacity:1;transform:scaleX(1)}}
.fx-band polygon{animation:fxBandGlow 1.2s ease-out both;animation-delay:calc(var(--i) * 130ms + 350ms)}
@keyframes fxBandGlow{0%{filter:brightness(1.45) drop-shadow(0 0 7px var(--c))}100%{filter:none}}
.fx-ghost{fill:url(#fxSweep)}
/* Right column parallax. Each card enters from a different depth (--dz): the lower the card,
   the farther it travels. The card's contents use the same --dz at half distance and arrive
   later, so the layers separate in flight and settle together. */
.fx-par-wait > .ov-card{opacity:0}
.ov-col.fx-par{perspective:900px}
.fx-par > .ov-card{--k:0;--dz:40px;transform-origin:50% 0;
  animation:fxParCard 1s cubic-bezier(.16,1,.3,1) both;animation-delay:calc(var(--k) * 160ms + 120ms)}
.fx-par > .ov-card:nth-child(2){--k:1;--dz:76px}
.fx-par > .ov-card:nth-child(3){--k:2;--dz:112px}
@keyframes fxParCard{
  from{opacity:0;transform:translate3d(30px,var(--dz),-70px) rotateX(7deg);filter:blur(6px)}
  to{opacity:1;transform:none;filter:blur(0)}}
.fx-par .ov-card-head,.fx-par .ov-item,.fx-par .ov-empty,.fx-par .ov-foot{
  animation:fxParInner .9s cubic-bezier(.16,1,.3,1) both;animation-delay:calc(var(--k) * 160ms + 420ms)}
.fx-par .ov-item:nth-child(2){animation-delay:calc(var(--k) * 160ms + 500ms)}
.fx-par .ov-item:nth-child(3){animation-delay:calc(var(--k) * 160ms + 580ms)}
.fx-par .ov-item:nth-child(4){animation-delay:calc(var(--k) * 160ms + 660ms)}
.fx-par .ov-item:nth-child(n+5){animation-delay:calc(var(--k) * 160ms + 740ms)}
.fx-par .ov-foot{animation-delay:calc(var(--k) * 160ms + 700ms)}
@keyframes fxParInner{
  from{opacity:0;transform:translate3d(16px,calc(var(--dz) * .5),0)}
  to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){
  .fx-skel,.fx-card,.fx-band,.fx-band polygon,.fx-settle,
  .fx-par > .ov-card,.fx-par .ov-card-head,.fx-par .ov-item,.fx-par .ov-empty,.fx-par .ov-foot{animation:none !important}
  .fx-par-wait > .ov-card{opacity:1}
}`;
  const el = document.createElement("style");
  el.id = "overview-fx-style";
  el.textContent = css;
  document.head.appendChild(el);
})();

// Count one element up to its data-to. Digits step through integers, fast at first and
// settling, so small numbers visibly go 0,1,2,... and large ones blur upward.
function fxCountUp(el){
  const to = Number(el.dataset.to) || 0;
  const prefix = el.dataset.prefix || "";
  const delay = Number(el.dataset.delay) || 0;
  const show = n => { el.textContent = prefix + n.toLocaleString(); };
  show(0);
  if (FX_REDUCED || !to){ show(to); return; }
  const duration = Math.min(1700, 750 + Math.log10(to + 1) * 380);
  const norm = 1 - Math.pow(2, -10);
  setTimeout(() => {
    el.classList.add("fx-counting");
    const t0 = performance.now();
    const tick = now => {
      const t = Math.min(1, (now - t0) / duration);
      show(t >= 1 ? to : Math.floor(to * (1 - Math.pow(2, -10 * t)) / norm));
      if (t < 1) return requestAnimationFrame(tick);
      el.classList.remove("fx-counting");
      el.classList.add("fx-settle");
      setTimeout(() => el.classList.remove("fx-settle"), 950);
    };
    requestAnimationFrame(tick);
  }, delay);
}

// Called once the overview is in the DOM with data. Plays at most once per page load.
function fxPlayOverview(){
  if (!crmStatsLoaded) return;
  const root = document.getElementById("crm-overview-container");
  if (!root) return;
  root.querySelector(".ov-col")?.classList.remove("fx-par-wait");
  if (crmOverviewPlayed) return;
  crmOverviewPlayed = true;
  const col = root.querySelector(".ov-col");
  if (col){
    col.classList.add("fx-par");
    setTimeout(() => col.classList.remove("fx-par"), 3400);   // later list repaints must not replay it
  }
  root.querySelectorAll(".fx-num[data-to]").forEach(fxCountUp);
}
