// Every number comes from data.js, which `pa export` writes from the published versions in the warehouse.
const F = window.FIXES[0], C = F.correction, REPO = "https://github.com/DatasciencewithSai/Product_analytics/blob/main/";
const $ = (s) => document.querySelector(s), num = (x) => Math.round(x).toLocaleString("en-US");
const day = (s) => new Date(s + "T00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const NAMES = { weekly_active_users: "Weekly active users", activation_rate: "Activation", sharing_adoption: "Active users who invited someone", new_accounts: "New accounts", invites_sent: "Invites sent", invite_acceptance_rate: "Invites accepted within 7 days", trials_started: "Trials started" };
const WHO = { all: "All", ios: "iOS", android: "Android", web: "Web" };
const isShare = (m) => F.metrics[m].startsWith("Share of");
const show = (m, v) => (v == null ? "none" : isShare(m) ? (v * 100).toFixed(1) + "%" : num(v));
const moved = (r) => Math.abs((r.after ?? 0) - (r.before ?? 0)) > 1e-9;
const weeks = [...new Set(F.values.map((r) => r.week))].sort(), LAUNCH = "2026-04-06", BEFORE = "2026-03-30";
const at = (m, p, w) => F.values.find((r) => r.metric === m && r.platform === p && r.week === w);
const changed = F.values.filter(moved);
let metric = "weekly_active_users", picked = at(metric, "ios", LAUNCH);

const a = at("weekly_active_users", "ios", BEFORE), b = at("weekly_active_users", "ios", LAUNCH);
const pc = (x) => (x < 0 ? "-" : "+") + Math.abs(x * 100).toFixed(0) + "%";
$("h1").textContent = "We said iOS users fell. They didn't.";
$(".lead").textContent = `The week shared lists launched, the dashboard showed iOS active users at ${pc(b.before / a.before - 1)}. A tracking bug was hiding people. The real change was ${pc(b.after / a.after - 1)}. It took three weeks to notice.`;

const main = Object.keys(C.may_change.metrics);
$(".seg").innerHTML = main.map((m) => `<button data-m="${m}">${{ sharing_adoption: "Inviting" }[m] || NAMES[m]}</button>`).join("");

function chart() {
  const el = $("#chart"), w = el.clientWidth, h = 270, l = 46, r = 12, t = 24, bot = 26;
  const from = weeks.filter((x) => x >= (metric === "sharing_adoption" ? LAUNCH : "2026-02-16")), rows = from.map((x) => at(metric, "ios", x)).filter(Boolean);
  const top = Math.max(...rows.flatMap((x) => [x.before, x.after])) * 1.12, X = (i) => l + (i / (rows.length - 1)) * (w - l - r), Y = (v) => t + (1 - v / top) * (h - t - bot);
  const step = [0.1, 0.2, 500, 1000].find((s) => top / s <= 5);
  let s = "";
  for (let v = 0; v <= top; v += step) s += `<line x1="${l}" x2="${w}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${l - 8}" y="${Y(v) + 4}" text-anchor="end">${isShare(metric) ? Math.round(v * 100) + "%" : num(v)}</text>`;
  const every = Math.ceil(rows.length / (w / 80));
  rows.forEach((x, i) => { if (i % every === 0 || i === rows.length - 1) s += `<text x="${X(i)}" y="${h - 5}" text-anchor="${i === rows.length - 1 ? "end" : i ? "middle" : "start"}">${i % every === 0 && rows.length - 1 - i < every && i !== rows.length - 1 ? "" : day(x.week)}</text>`; });
  const go = rows.findIndex((x) => x.week === LAUNCH);
  s += `<line x1="${X(go)}" x2="${X(go)}" y1="${t - 6}" y2="${h - bot}" stroke="var(--grey)"/><text x="${go ? X(go) - 6 : X(go) + 6}" y="${t - 9}" text-anchor="${go ? "end" : "start"}">Shared lists launch</text>`;
  const line = (k) => rows.map((x, i) => `${i ? "L" : "M"}${X(i)} ${Y(x[k])}`).join("");
  s += `<path d="${line("after")}L${[...rows].reverse().map((x, i) => `${X(rows.length - 1 - i)} ${Y(x.before)}`).join("L")}Z" fill="var(--c1)" opacity=".13"/>`;
  s += `<path d="${line("before")}" fill="none" stroke="var(--grey)" stroke-width="2.5"/><path d="${line("after")}" fill="none" stroke="var(--c1)" stroke-width="2.5"/>`;
  for (const [i, x] of rows.entries()) if (moved(x)) s += `<circle cx="${X(i)}" cy="${Y(x.before)}" r="4" fill="var(--grey)"/><circle cx="${X(i)}" cy="${Y(x.after)}" r="4" fill="var(--c1)"/>`;
  el.innerHTML = `<svg height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${NAMES[metric]} on iOS by week, as published and after the correction">${s}</svg>`;
  const x = at(metric, "ios", LAUNCH), y = at(metric, "ios", BEFORE);
  $(".say").textContent = {
    weekly_active_users: `In launch week we published ${show(metric, x.before)} active iOS users. There were ${show(metric, x.after)}. Someone could have pulled the feature from iOS over a drop that never happened.`,
    activation_rate: `We said iOS activation fell from ${show(metric, y?.before)} to ${show(metric, x.before)} in launch week. It was ${show(metric, y?.after)}, then ${show(metric, x.after)}.`,
    sharing_adoption: `This one was too high, not too low: ${show(metric, x.before)} instead of ${show(metric, x.after)}. Inviting was tracked correctly, but it was divided by too few active users.`,
  }[metric];
  document.querySelectorAll("[data-m]").forEach((q) => q.setAttribute("aria-pressed", q.dataset.m === metric));
}

function grid() {
  const g = $(".grid"), narrow = innerWidth < 700;
  g.style.gridTemplateColumns = `${narrow ? 56 : 76}px repeat(${weeks.length}, minmax(0, 1fr))`;
  let s = "";
  for (const m of Object.keys(F.metrics)) {
    s += `<b>${NAMES[m]}</b>`;
    for (const p of ["all", "ios", "android", "web"]) {
      s += `<span>${WHO[p]}</span>`;
      for (const w of weeks) {
        const r = at(m, p, w);
        s += r ? `<button class="c${moved(r) ? " m" : ""}" data-r="${F.values.indexOf(r)}" aria-pressed="${r === picked}" aria-label="${NAMES[m]}, ${WHO[p]}, week of ${day(w)}, ${moved(r) ? "moved" : "didn't move"}"${moved(r) || r === picked ? "" : ' tabindex="-1"'}></button>` : `<i class="c x"></i>`;
      }
    }
  }
  g.innerHTML = s + `<span></span><span style="grid-column:2/span 6">${day(weeks[0])}</span><span style="grid-column:-7/-1;text-align:right">${day(weeks.at(-1))}</span>`;
  const r = picked;
  $(".pick").innerHTML = `<b>${NAMES[r.metric]}, ${WHO[r.platform]}, week of ${day(r.week)}</b>` + (moved(r) ? `We published ${show(r.metric, r.before)}. The corrected number is ${show(r.metric, r.after)}.` : `${show(r.metric, r.after)} before and after. The correction didn't touch it.`);
}

$("section h2").textContent = `${changed.length} of ${F.values.length} published numbers moved`;
$("#why").textContent = `Each square is one metric for one week. The correction had to say in advance which numbers it might change. If any other number moves, the run stops. Tap a square to see it.`;
$(".note").innerHTML = `<p><b>${C.headline}</b></p><p>${C.problem}</p><p><b>Fixed:</b> ${C.repair} That released ${num(F.released)} events from ${num(F.people)} people.</p><p><b>Can't be fixed:</b> ${C.not_repaired}</p><p><a href="${REPO}docs/corrections/${C.name}.md">Read the full notice</a></p>`;
$(".steps").innerHTML = [
  `<b>Nothing was deleted.</b> Events that broke the tracking plan waited in quarantine with a reason, so they could be repaired.`,
  `<b>The fix is a file.</b> <a href="${REPO}tracking/corrections/${C.name}.yml">${C.name}.yml</a> says what was wrong, which events to release, and which numbers may move.`,
  `<b>A backfill is just very late data.</b> Released events go through the same incremental models as any late event, so only the days they touch are rebuilt.`,
  `<b>Old numbers are kept.</b> Each publish adds a version, so you can always see what people saw at the time.`,
  `<b>We know it's right.</b> A test reruns the simulated world without the bug. Every corrected metric matches it exactly.`,
].map((x) => `<li>${x}</li>`).join("");

$(".seg").onclick = (e) => { const q = e.target.closest("[data-m]"); if (q) { metric = q.dataset.m; chart(); } };
$(".grid").onclick = (e) => { const q = e.target.closest("[data-r]"); if (q) { picked = F.values[q.dataset.r]; grid(); $(`[data-r="${q.dataset.r}"]`).focus({ preventScroll: true }); } };
let width = innerWidth;
addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; chart(); grid(); } });
chart();
grid();
