// Counts and events come from data.js, which `pa export` writes from the warehouse. This file only draws them.
const X = window.XRAY, REPO = "https://github.com/DatasciencewithSai/Product_analytics/blob/main/";
const $ = (s) => document.querySelector(s), num = (x) => x.toLocaleString("en-US");
const rise = (x) => (x < 0 ? "-" : "+") + Math.abs(x * 100).toFixed(0) + "%";
const PLATFORMS = ["ios", "android", "web"], NAMES = ["iOS", "Android", "Web"];
const dots = X.dots.map((d) => Object.fromEntries(X.columns.map((c, i) => [c, d[i]])));
const byId = new Map(dots.filter((d) => d.kind !== "retry" && d.event_id).map((d) => [d.event_id, d]));
const still = matchMedia("(prefers-reduced-motion: reduce)");
let on = [false, false, false, false], picked = null;

// Where a dot belongs: "board", or the number of the step holding it. tests/test_xray.py checks this same rule.
function place(d) {
  if (d.kind === "hidden") return on[3] ? "board" : 3;
  if (on[0] && d.kind === "retry") return 0;
  if (on[1] && d.kind !== "good") return 1;
  return (on[2] ? d.this_week : d.device_says_this_week) ? "board" : 2;
}

const STEPS = [
  ["Drop network retries", (n) => [`Some events were delivered twice.`, `${n} second deliveries taken out.`]],
  ["Count each invite once", (n) => [`An invite can only be sent once. Some events say otherwise.`, `${n} repeats taken out.`]],
  ["Fix wrong phone clocks", (n) => [`${n} events from this week are dated to another week.`, `${n} events moved to the week they really happened.`]],
  ["Add what ad blockers hid", (n) => [`The backend recorded ${n} invites that sent no event.`, `Added from the backend.`]],
];
$("#gates").innerHTML = STEPS.map(([name], i) => `<div class="gate"><button role="switch" data-i="${i}"><span><b>${name}</b><small></small></span><i></i></button><div class="tray"></div></div>`).join("");

// ---- layout: every dot gets a target, in the board columns or in a step's tray
const canvas = $("canvas"), ctx = canvas.getContext("2d"), stage = $(".stage");
let W, H, pitch, columns, dpr;
const most = [0, 1, 2, 3].map((i) => dots.filter((d) => [d.kind === "retry", d.kind === "repeat" || d.kind === "retry", d.this_week !== d.device_says_this_week, d.kind === "hidden"][i]).length);
const tallest = Math.max(...Object.values(X.counts).flatMap((c) => PLATFORMS.map((p) => c[p])));

function layout() {
  W = stage.clientWidth;
  pitch = W < 520 ? 5 : 7;
  const cw = (W - 28) / 3, per = Math.floor(cw / pitch);
  columns = [0, 1, 2].map((i) => ({ x: i * (cw + 14) + (cw - per * pitch) / 2, w: per * pitch, per }));
  document.querySelectorAll(".tray").forEach((t, i) => (t.style.height = Math.ceil(most[i] / Math.floor(W / pitch)) * pitch + 6 + "px"));
  $(".board").style.height = Math.ceil(tallest / per) * pitch + 24 + "px";
  H = stage.clientHeight;
  dpr = devicePixelRatio || 1;
  canvas.width = W * dpr;
  canvas.height = H * dpr;
}

function aim() {
  const board = $(".board"), base = board.offsetTop + board.offsetHeight, trays = [...document.querySelectorAll(".tray")].map((t) => t.offsetTop);
  const inCol = [0, 0, 0], inTray = [0, 0, 0, 0], perTray = Math.floor(W / pitch);
  // Real invites fill a column from the bottom, so what doesn't belong sits on top.
  const rank = { good: 0, hidden: 1, repeat: 2, retry: 3 };
  for (const d of [...dots].sort((a, b) => rank[a.kind] - rank[b.kind])) {
    const at = place(d), p = PLATFORMS.indexOf(d.platform);
    d.at = at;
    if (at === "board") {
      const n = inCol[p]++, c = columns[p];
      d.tx = c.x + (n % c.per) * pitch + pitch / 2;
      d.ty = base - Math.floor(n / c.per) * pitch - pitch / 2;
    } else {
      const n = inTray[at]++;
      d.tx = (n % perTray) * pitch + pitch / 2;
      d.ty = trays[at] + Math.floor(n / perTray) * pitch + pitch / 2 + 2;
    }
  }
  return inTray;
}

// ---- motion
let raf = 0, t0 = 0;
function go(intro) {
  dots.forEach((d, i) => {
    if (intro) {
      const c = columns[PLATFORMS.indexOf(d.platform)];
      d.x = d.at === "board" ? c.x + ((i * 37) % 100) / 100 * c.w : d.tx;
      d.y = d.at === "board" ? 34 : d.ty;
    }
    d.fx = d.x; d.fy = d.y;
    const moves = Math.abs(d.x - d.tx) + Math.abs(d.y - d.ty) > 0.5;
    d.delay = !moves ? 0 : intro ? (i / dots.length) * 2400 : ((i * 61) % 100) * 5;
    d.dur = !moves ? 0 : intro ? 900 : 750;
  });
  t0 = performance.now();
  cancelAnimationFrame(raf);
  if (still.matches) { dots.forEach((d) => { d.x = d.tx; d.y = d.ty; }); return paint(); }
  raf = requestAnimationFrame(tick);
}
function tick(now) {
  let busy = false;
  for (const d of dots) {
    const k = d.dur ? Math.min(1, Math.max(0, (now - t0 - d.delay) / d.dur)) : 1, e = k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) * (1 - k);
    d.x = d.fx + (d.tx - d.fx) * e;
    d.y = d.fy + (d.ty - d.fy) * e;
    busy ||= k < 1;
  }
  paint();
  if (busy) raf = requestAnimationFrame(tick);
}
const probe = document.createElement("span");
probe.hidden = true;
document.body.append(probe);
const color = (v) => { probe.style.color = `var(${v})`; return getComputedStyle(probe).color; };

function paint() {
  const r = pitch * 0.4, ink = color("--ink"), paints = ["--c1", "--c2", "--c3"].map(color);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  PLATFORMS.forEach((p, i) => {
    for (const hollow of [false, true]) {
      ctx.beginPath();
      for (const d of dots) if (d.platform === p && (d.kind === "hidden") === hollow) { ctx.moveTo(d.x + r, d.y); ctx.arc(d.x, d.y, hollow ? r - 0.4 : r, 0, 7); }
      ctx.fillStyle = ctx.strokeStyle = paints[i];
      ctx.lineWidth = 1;
      if (hollow) ctx.stroke(); else ctx.fill();
    }
  });
  // What was really sent, as a line across each column.
  const board = $(".board"), base = board.offsetTop + board.offsetHeight;
  ctx.strokeStyle = ink;
  ctx.lineWidth = 2;
  PLATFORMS.forEach((p, i) => { const c = columns[i], y = base - Math.ceil(X.truth[p] / c.per) * pitch; ctx.beginPath(); ctx.moveTo(c.x - 4, y); ctx.lineTo(c.x + c.w + 4, y); ctx.stroke(); });
  if (picked) {
    const same = dots.filter((d) => d.share_id === picked.share_id);
    ctx.lineWidth = 1.5;
    for (const d of same) { ctx.beginPath(); ctx.moveTo(picked.x, picked.y); ctx.lineTo(d.x, d.y); ctx.stroke(); }
    for (const d of same) { ctx.beginPath(); ctx.arc(d.x, d.y, d === picked ? 8 : 5.5, 0, 7); ctx.fillStyle = paints[PLATFORMS.indexOf(d.platform)]; ctx.fill(); ctx.stroke(); }
  }
}

// ---- words
function verdict(c) {
  const trend = Math.abs(c.change - X.truth.change), total = c.total / X.truth.total - 1;
  if (trend > 0.02) return ["bad", "Don't act on this. Most of the rise isn't real."];
  if (Math.abs(total) > 0.01) return ["mid", `Fine for the trend. The total is ${Math.abs(total * 100).toFixed(0)}% too ${total < 0 ? "low" : "high"}.`];
  return ["good", c.total === X.truth.total ? "You can use this. It matches the backend." : "You can use this. It's within 1% of the truth."];
}
function say(held) {
  const c = X.counts[on.map(Number).join("")], [v, text] = verdict(c);
  $(".score").dataset.v = v;
  $(".score strong").textContent = rise(c.change);
  $(".score b").textContent = text;
  $(".score span").textContent = `${num(c.total)} invites counted, ${num(X.truth.total)} really sent`;
  $(".names").innerHTML = PLATFORMS.map((p) => `<span><b>${num(c[p])}</b>really ${num(X.truth[p])}</span>`).join("");
  document.querySelectorAll("[role=switch]").forEach((b, i) => {
    b.setAttribute("aria-checked", on[i]);
    b.querySelector("small").textContent = STEPS[i][1](num(held[i]))[+on[i]];
  });
  $("#all").disabled = on.every(Boolean);
  $("#all").style.opacity = on.every(Boolean) ? 0.4 : 1;
  canvas.setAttribute("aria-label", `Dots for each invite event. ${NAMES.map((n, i) => `${n}: ${c[PLATFORMS[i]]} counted, ${X.truth[PLATFORMS[i]]} really sent`).join(". ")}.`);
}
const clock = (s) => new Date(s.replace(" ", "T") + "Z").toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", timeZone: "UTC" });
function card() {
  const d = picked, el = $("#card");
  el.className = d ? "open" : "";
  if (!d) { el.innerHTML = `<h2>One dot, one event</h2><p style="margin:0">Tap a dot to see what the phone sent and why it counts or doesn't. The line across each column marks how many invites were really sent.</p>`; return; }
  const kept = byId.get(d.kept);
  const why = {
    good: "This is the first report of this invite, so it counts once.",
    repeat: `The app reported this invite again under a new event ID. ${kept ? `Event ${kept.event_id} got here first, so that one counts.` : "Another event got here first, so that one counts."}`,
    retry: "The network delivered the same event twice. The event ID is the same, so the second one is easy to spot.",
    hidden: "No event ever arrived. An ad blocker stopped it, and only the backend knows about this invite.",
  }[d.kind];
  const moved = d.kind !== "hidden" && d.this_week !== d.device_says_this_week ? " The phone's clock was wrong, so it was dated to the wrong week." : "";
  const status = d.at === "board" ? "Counted right now" : d.at === 3 ? "Missing right now" : d.at === 2 && !on[2] ? "In the wrong week right now" : `Taken out by "${STEPS[d.at][0]}"`;
  const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
  el.innerHTML = `<button id="close">Close</button><h2>${status}</h2><p>${why}${moved}</p><dl>${row("Invite", d.share_id)}${row("Event ID", d.event_id)}${row("App", `${NAMES[PLATFORMS.indexOf(d.platform)]} ${d.app_version || ""}`)}${row("Phone said", d.client_ts && clock(d.client_ts))}${row("Really sent", clock(d.event_ts))}${row("Arrived", d.received_ts && clock(d.received_ts))}</dl><span style="font-size:13px;color:var(--soft)">Times are UTC.</span>`;
}

function update(intro) {
  say(aim());
  layout(); // the words may have changed the height
  aim();
  card();
  go(intro);
}
function pick(d) { picked = d; card(); paint(); }

// ---- the part below the demo: each step on its own, straight from the counts
(() => {
  const off = X.counts["0000"], fixed = X.counts["0101"];
  $("h1").textContent = `Invites rose ${rise(off.change).slice(1)}. Would you believe it?`;
  const rows = [["Nothing switched on", off], ...STEPS.map(([name], i) => [`Only: ${name.toLowerCase()}`, X.counts[[0, 1, 2, 3].map((j) => +(i === j)).join("")]]), ["All four", X.counts["1111"]]];
  $(".after").innerHTML = `<h2>Two steps do nearly all the work</h2><p>An Android release sent every invite event three times. Counting each invite once fixes the trend. Adding the invites that ad blockers hid fixes the total. With just those two, the count is ${num(fixed.total)}, against ${num(X.truth.total)} really sent. Retries and wrong clocks are real problems, but this week they barely matter.</p>
  <div class="scroll"><table><tr><th>Cleaning</th><th class="n">Invites</th><th class="n">Change from the week before</th></tr>${rows.map(([n, c]) => `<tr><td>${n}</td><td class="n">${num(c.total)}</td><td class="n">${rise(c.change)}</td></tr>`).join("")}</table></div>
  <p>That is the order to work in: find the fault that would change the decision, and fix that one first.</p>
  <h2 style="margin-top:32px">How it works</h2><p>The pipeline counts invites under all 16 combinations of the switches, and a test checks that the dots add up to every one of them. The rules are the ones the dashboard uses: <a href="${REPO}tracking/plan.yml">one invite, one event</a> is in the tracking plan, <a href="${REPO}warehouse/models/staging/stg_events.sql">clocks</a> are fixed in staging, and <a href="${REPO}src/product_analytics/xray.py">xray.py</a> does the counting.</p>`;
  const show = [["repeat", "Show me an invite counted three times"], ["retry", "Show me a network retry"], ["hidden", "Show me an invite nobody saw"]];
  for (const [kind, text] of show) {
    const b = document.createElement("button");
    b.textContent = text;
    b.onclick = () => {
      const all = dots.filter((d) => d.kind === kind && d.this_week && d.device_says_this_week);
      pick(all.find((d) => kind !== "repeat" || dots.filter((q) => q.share_id === d.share_id).length === 3) || all[0]);
      canvas.scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" });
    };
    $(".ex").append(b);
  }
})();

$("#gates").onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) { on[b.dataset.i] = !on[b.dataset.i]; update(); } };
$("#all").onclick = () => { on = [true, true, true, true]; update(); };
$("#reset").onclick = () => { on = [false, false, false, false]; picked = null; update(true); };
$("#card").onclick = (e) => { if (e.target.id === "close") pick(null); };
addEventListener("keydown", (e) => { if (e.key === "Escape" && picked) pick(null); });
canvas.onclick = (e) => {
  let best = null, near = 18;
  for (const d of dots) { const g = Math.hypot(d.x - e.offsetX, d.y - e.offsetY); if (g < near) { near = g; best = d; } }
  pick(best);
};
const settle = () => { say(aim()); layout(); aim(); dots.forEach((d) => { d.x = d.tx; d.y = d.ty; d.dur = 0; }); paint(); };
let width = innerWidth;
addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; settle(); } });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
say([0, 0, 0, 0]);
layout();
update(true);
document.fonts?.ready.then(() => { if (stage.clientHeight !== H) update(true); });
