// Every number comes from data.js, which `pa export` writes from the warehouse.
const D = window.DATA, A = D.analysis, REPO = "https://github.com/DatasciencewithSai/Product_analytics/blob/main/";
const pct = (x, d = 0) => (x * 100).toFixed(d) + "%";
const num = (x) => Math.round(x).toLocaleString("en-US");
const usd = (x) => (x < 0 ? "-$" : "$") + num(Math.abs(x));
const signed = (x, f) => (x > 0 ? "+" : "") + f(x);
const day = (s) => new Date(s + "T00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const month = (s) => new Date(s + "T00:00Z").toLocaleDateString("en-US", { month: "short", timeZone: "UTC" });
const NAMES = { ios: "iOS", android: "Android", web: "Web", all: "All", organic: "Organic", paid_search: "Paid search", paid_social: "Paid social (campaign)", referral: "Referral", invite: "Invite" };
const STEPS = { app_opened: "Open app", items_added: "Add items", list_created: "Create list", paywall_viewed: "See paywall", share_tapped: "Tap Share", invite_sent: "Send invite", invite_opened: "Open invite", invite_accepted: "Join list", signup_started: "Start signup", signup_completed: "Finish signup", end: "Leave" };
const weeks = [...new Set(D.growth.map((r) => r.week))];
const LAUNCH = "2026-04-06";

let platform = "all", telemetry = "raw", jobs = [], uid = 0;
const later = (draw) => { const id = "p" + uid++; jobs.push([id, draw]); return `<div id="${id}"></div>`; };
const key = (items) => `<div class="key">${items.map(([n, c]) => `<span><i style="background:${c}"></i>${n}</span>`).join("")}</div>`;
const table = (head, rows) => `<div class="scroll"><table><tr>${head.map((h, i) => `<th${i ? ' class="n"' : ""}>${h}</th>`).join("")}</tr>${rows.map((r) => `<tr>${r.map((c, i) => `<td${i ? ' class="n"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</table></div>`;
const numbers = (head, rows) => `<details><summary>See the numbers</summary>${table(head, rows)}</details>`;
const chart = (title, sub, body, wide) => `<section${wide ? ' class="wide"' : ""}><h2>${title}</h2><p class="sub">${sub}</p>${body}</section>`;
const tipAttr = (html) => ` data-tip="${html.replace(/"/g, "&quot;")}"`;

function ticks(lo, hi, n = 4) {
  const raw = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].find((m) => m * p >= raw) * p, out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step / 1e6; v += step) out.push(+v.toPrecision(10));
  return out;
}
const frame = (w, h, l, y, ts, fmt) => ts.map((t) => `<line x1="${l}" x2="${w}" y1="${y(t)}" y2="${y(t)}" stroke="var(--line)"/><text x="${l - 8}" y="${y(t) + 4}" text-anchor="end">${fmt(t)}</text>`).join("");

// series: [{name, color, points: [y or null], dash}] over shared x labels. marks: [[index, label]]
function lines(el, { x, series, fmt, max, marks = [], h = 240, label = day }) {
  const w = el.clientWidth, l = 46, r = 14, b = 24, t = 20;
  const top = max ?? Math.max(...series.flatMap((s) => s.points.filter((v) => v != null))) * 1.08;
  const X = (i) => l + (i / Math.max(1, x.length - 1)) * (w - l - r), Y = (v) => t + (1 - v / top) * (h - t - b);
  const every = Math.ceil(x.length / (w / 90));
  let s = frame(w, h, l, Y, ticks(0, top), fmt);
  x.forEach((d, i) => { if (i % every === 0) s += `<text x="${X(i)}" y="${h - 4}" text-anchor="${i === 0 ? "start" : i === x.length - 1 ? "end" : "middle"}">${label(d)}</text>`; });
  for (const [i, text] of marks) s += `<line x1="${X(i)}" x2="${X(i)}" y1="${t - 4}" y2="${h - b}" stroke="var(--grey)"/><text x="${X(i) + (i > x.length * 0.6 ? -6 : 6)}" y="${w < 520 && marks.findIndex((m) => m[0] === i) % 2 ? t + 8 : t - 8}" text-anchor="${i > x.length * 0.6 ? "end" : "start"}">${text}</text>`;
  for (const q of series) {
    let d = "", pen = false;
    q.points.forEach((v, i) => { if (v == null) pen = false; else { d += `${pen ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true; } });
    s += `<path d="${d}" fill="none" stroke="${q.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"${q.dash ? ' stroke-dasharray="2 5"' : ""}/>`;
  }
  const bw = (w - l - r) / Math.max(1, x.length - 1);
  x.forEach((d, i) => {
    const got = series.filter((q) => q.points[i] != null);
    if (got.length) s += `<g class="hit"${tipAttr(`<b>${label(d)}</b><br>` + got.map((q) => `${q.name}: ${fmt(q.points[i])}`).join("<br>"))}><rect x="${X(i) - bw / 2}" y="${t}" width="${bw}" height="${h - t - b}" fill="transparent"/>${got.map((q) => `<circle class="dot" cx="${X(i)}" cy="${Y(q.points[i])}" r="4.5" fill="${q.color}" stroke="var(--bg)" stroke-width="2" opacity="0"/>`).join("")}</g>`;
  });
  el.innerHTML = `<svg height="${h}" viewBox="0 0 ${w} ${h}" role="img">${s}</svg>`;
}

// Stacked columns. Parts may be negative and go below zero.
function columns(el, { x, parts, fmt, h = 250, label = day, net }) {
  const w = el.clientWidth, l = 52, b = 24, t = 12;
  const up = x.map((_, i) => parts.reduce((a, p) => a + Math.max(0, p.points[i]), 0)), down = x.map((_, i) => parts.reduce((a, p) => a + Math.min(0, p.points[i]), 0));
  const hi = Math.max(...up) * 1.05, lo = Math.min(...down) * 1.05, Y = (v) => t + ((hi - v) / (hi - lo)) * (h - t - b), bw = (w - l) / x.length, every = Math.ceil(x.length / (w / 80));
  let s = frame(w, h, l, Y, ticks(lo, hi), fmt);
  x.forEach((d, i) => {
    let a = 0, z = 0;
    const cx = l + i * bw, pad = Math.min(bw * 0.18, 26);
    let g = `<rect x="${cx}" y="${t}" width="${bw}" height="${h - t - b}" fill="transparent"/>`;
    for (const p of parts) {
      const v = p.points[i], from = v >= 0 ? a : z, to = from + v;
      if (v >= 0) a = to; else z = to;
      const y = Math.min(Y(from), Y(to)), height = Math.max(0, Math.abs(Y(from) - Y(to)) - 1.5);
      g += `<rect x="${cx + pad}" y="${y}" width="${Math.max(1, bw - 2 * pad)}" height="${height}" rx="2" fill="${p.color}"/>`;
    }
    s += `<g${tipAttr(`<b>${label(d)}</b><br>${parts.map((p) => `${p.name}: ${signed(p.points[i], fmt)}`).join("<br>")}${net ? `<br>${net}: ${signed(up[i] + down[i], fmt)}` : ""}`)}>${g}</g>`;
    if (i % every === 0) s += `<text x="${cx + bw / 2}" y="${h - 4}" text-anchor="middle">${label(d)}</text>`;
  });
  s += `<line x1="${l}" x2="${w}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--grey)"/>`;
  el.innerHTML = `<svg height="${h}" viewBox="0 0 ${w} ${h}" role="img">${s}</svg>`;
}

// Horizontal bars. rows: [{name, value, text, color, tip}]
function bars(el, { rows, max }) {
  const w = el.clientWidth, narrow = w < 460, l = narrow ? 0 : Math.min(210, w * 0.36), row = narrow ? 50 : 38, h = rows.length * row, end = 104;
  const top = max ?? Math.max(...rows.map((r) => r.value)), W = (v) => Math.max(2, (v / top) * (w - l - end));
  el.innerHTML = `<svg height="${h}" viewBox="0 0 ${w} ${h}" role="img">${rows.map((r, i) => {
    const y = i * row + (narrow ? 22 : 9);
    return `<g${tipAttr(r.tip || `<b>${r.name}</b><br>${r.text}`)}><rect x="0" y="${i * row}" width="${w}" height="${row}" fill="transparent"/><text x="${narrow ? 0 : l - 12}" y="${narrow ? y - 7 : y + 15}" text-anchor="${narrow ? "start" : "end"}">${r.name}</text><rect x="${l}" y="${y}" width="${W(r.value)}" height="20" rx="4" fill="${r.color || "var(--c1)"}"/><text class="k" x="${l + W(r.value) + 8}" y="${y + 15}">${r.text}</text></g>`;
  }).join("")}</svg>`;
}

// What people do in a session: four columns of steps, links sized by sessions. Sharing is highlighted.
function sankey(el) {
  const w = Math.max(el.clientWidth, 680), h = 380, gap = 14, bw = 10, links = D.journeys.filter((r) => r.from_step !== "end");
  const total = links.filter((r) => r.step === 1).reduce((a, r) => a + r.sessions, 0), keep = links.filter((r) => r.sessions > total * 0.004);
  const nodes = {};
  const node = (c, n) => (nodes[c + n] ??= { c, n, in: 0, out: 0, inY: 0, outY: 0 });
  for (const r of keep) { node(r.step, r.from_step).out += r.sessions; node(r.step + 1, r.to_step).in += r.sessions; }
  const cols = [1, 2, 3, 4].map((c) => Object.values(nodes).filter((n) => n.c === c).sort((a, b) => Math.max(b.in, b.out) - Math.max(a.in, a.out)));
  const k = Math.min(...cols.map((c) => (h - gap * (c.length - 1) - 20) / c.reduce((a, n) => a + Math.max(n.in, n.out), 0)));
  cols.forEach((c, i) => { let y = 16; for (const n of c) { n.x = (i * (w - 130)) / 3; n.y = y; n.h = Math.max(2, Math.max(n.in, n.out) * k); y += n.h + gap; } });
  const share = (r) => ["share_tapped", "invite_sent"].includes(r.to_step) || (r.from_step === "share_tapped" && r.to_step !== "end");
  let s = "";
  for (const r of [...keep].sort((a, b) => share(a) - share(b))) {
    const a = nodes[r.step + r.from_step], b = nodes[r.step + 1 + r.to_step], t = r.sessions * k, y1 = a.y + a.outY + t / 2, y2 = b.y + b.inY + t / 2, x1 = a.x + bw, x2 = b.x, m = (x1 + x2) / 2;
    a.outY += t; b.inY += t;
    s += `<path d="M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x2} ${y2}" fill="none" stroke="${share(r) ? "var(--c2)" : "var(--c1)"}" stroke-width="${Math.max(1, t)}" opacity="${share(r) ? 0.75 : 0.22}"${tipAttr(`<b>${STEPS[r.from_step]} → ${STEPS[r.to_step]}</b><br>${num(r.sessions)} sessions`)}/>`;
  }
  for (const n of Object.values(nodes)) s += `<rect x="${n.x}" y="${n.y}" width="${bw}" height="${n.h}" rx="2" fill="var(--ink)"/><text x="${n.x + bw + 6}" y="${n.y + Math.min(n.h / 2, 60) + 4}">${STEPS[n.n]}</text>`;
  el.innerHTML = `<div class="scroll"><svg style="width:${w}px" height="${h}" viewBox="0 0 ${w} ${h}" role="img">${s}</svg></div>`;
}

const pick = (state, options) => `<div class="seg" role="group">${options.map(([v, n]) => `<button data-set="${state}:${v}" aria-pressed="${(state === "platform" ? platform : telemetry) === v}">${n}</button>`).join("")}</div>`;
const metric = (name, p = platform) => D.metrics[name].series[p] || [];

function overview() {
  const tile = (name, title, fmt, points) => {
    const s = metric(name), [now, was] = [s.at(-1), s.at(-2)], c = points ? `${signed((now[1] - was[1]) * 100, (v) => v.toFixed(1))} points` : signed(now[1] / was[1] - 1, (v) => pct(v, 1));
    return `<div class="tile" title="${D.metrics[name].description}"><span>${title}</span><strong>${fmt(now[1])}</strong><em>${c} vs week before</em></div>`;
  };
  const rows = weeks.map((w) => D.growth.filter((r) => r.week === w && (platform === "all" || r.signup_platform === platform))), sum = (k) => rows.map((r) => r.reduce((a, q) => a + q[k], 0));
  const active = sum("active_users"), f = A.forecast, all = platform === "all";
  const future = f.forecast.map((_, i) => new Date(Date.parse(weeks.at(-1)) + (i + 1) * 6048e5).toISOString().slice(0, 10)), x = all ? [...weeks, ...future] : weeks;
  const net = active.at(-1) - active.at(-2);
  return `<h1>Active users are growing, but nearly as many stop as start</h1><p class="lead">Week of ${day(weeks.at(-1))}. Someone is active if they added an item to a list. Opening the app doesn't count.</p>
  ${pick("platform", [["all", "All"], ["ios", "iOS"], ["android", "Android"], ["web", "Web"]])}
  <div class="tiles">${tile("weekly_active_users", "Weekly active users", num)}${tile("new_accounts", "New accounts", num)}${tile("activation_rate", "Activation (week before)", (v) => pct(v, 1), true)}${tile("sharing_adoption", "Active users who invited someone", (v) => pct(v, 1), true)}</div>
  <div class="grid">${chart("Weekly active users", all ? `The forecast adds up what each signup week usually keeps. On four weeks it hadn't seen, it was off by ${pct(f.error_cohort, 1)}; "same as last week" was off by ${pct(f.error_same, 1)}.` : "By the platform people signed up on.", (all ? key([["Actual", "var(--c1)"], ["Forecast (dotted)", "var(--c2)"]]) : "") + later((el) => lines(el, { x, fmt: num, h: 270, marks: [[weeks.indexOf(LAUNCH), "Shared lists launch"], [20, "Campaign"]], series: [{ name: "Actual", color: "var(--c1)", points: x.map((_, i) => active[i] ?? null) }, ...(all ? [{ name: "Forecast", color: "var(--c2)", dash: true, points: x.map((_, i) => (i < weeks.length - 1 ? null : i === weeks.length - 1 ? active.at(-1) : f.forecast[i - weeks.length])) }] : [])] })) + numbers(["Week", "Active users"], x.map((w, i) => [day(w), i < weeks.length ? num(active[i]) : num(f.forecast[i - weeks.length]) + " (forecast)"])), true)}
  ${chart("Why it moved", `Last week, ${num(sum("new_users").at(-1) + sum("returned_users").at(-1))} people were new or came back and ${num(sum("lost_users").at(-1))} stopped, for a net ${signed(net, num)}.`, key([["New", "var(--c1)"], ["Came back", "var(--c3)"], ["Stopped", "var(--c2)"]]) + later((el) => columns(el, { x: weeks.slice(1), fmt: num, net: "Net", parts: [["New", "new_users", "var(--c1)", 1], ["Came back", "returned_users", "var(--c3)", 1], ["Stopped", "lost_users", "var(--c2)", -1]].map(([name, k, color, z]) => ({ name, color, points: sum(k).slice(1).map((v) => v * z) })) })) + numbers(["Week", "New", "Came back", "Stopped"], weeks.map((w, i) => [day(w), ...["new_users", "returned_users", "lost_users"].map((k) => num(sum(k)[i]))])), true)}</div>`;
}

function trust() {
  const tw = [...new Set(D.telemetry.map((r) => r.week))], field = { raw: "raw_events", clean: "clean_events", backend: "backend_invites" }[telemetry], f = A.false_alarm;
  const series = [["ios", 1], ["android", 2], ["web", 3]].map(([p, c]) => ({ name: NAMES[p], color: `var(--c${c})`, points: tw.map((w) => D.telemetry.find((r) => r.week === w && r.platform === p)[field]) }));
  const say = { raw: `Android invites seem to triple. In total, invites look up ${pct(f.raw_change)} in the week of May 4.`, clean: "The tracking plan says one share can be sent once, so repeats are dropped. The jump is gone, but web is still too low.", backend: "The backend records every invite. This is the number the dashboard uses." }[telemetry];
  return `<h1>Invites didn't jump in May. The tracking broke.</h1><p class="lead">An Android release sent each invite event three times for two weeks. Three ways of counting the same invites show it. <a href="../xray/">See it event by event</a></p>
  ${pick("telemetry", [["raw", "Raw events"], ["clean", "After cleaning"], ["backend", "Backend"]])}
  <div class="grid">${chart("Invites sent a week", say, key(series.map((s) => [s.name, s.color])) + later((el) => lines(el, { x: tw, series, fmt: num, max: Math.max(...D.telemetry.map((r) => r.raw_events)) * 1.05, h: 280, marks: [[4, "Android 5.2.0"], [6, "Fixed"]] })) + numbers(["Week", ...series.map((s) => s.name)], tw.map((w, i) => [day(w), ...series.map((s) => num(s.points[i]))])), true)}
  ${chart("Web users we can't see", "Share of backend invites that also arrived as events. Ad blockers stop the rest, so people with no events are left out of rates instead of counted as inactive.", later((el) => bars(el, { max: 1, rows: ["ios", "android", "web"].map((p) => { const q = D.telemetry.filter((r) => r.platform === p), s = (k) => q.reduce((a, r) => a + r[k], 0); return { name: NAMES[p], value: s("clean_events") / s("backend_invites"), text: pct(s("clean_events") / s("backend_invites")) }; }) })))}
  ${chart("Events that broke the tracking plan", `${num(f.quarantined)} of ${num(f.events)} events were set aside with a reason, not deleted. That made it possible to repair them three weeks later. <a href="../backfill/">See what that changed</a>`, table(["Reason", "App", "Events", "Repaired"], D.quarantine.map((r) => [r.reason, `${NAMES[r.platform]} ${r.app_version}`, num(r.events), num(r.released)])))}</div>`;
}

function feature() {
  const f = A.funnel, sa = metric("sharing_adoption", "all").filter((r) => r[0] >= LAUNCH), ar = metric("invite_acceptance_rate", "all");
  const row = (name, value, base, of) => ({ name, value, text: `${num(value)}${base ? ` · ${pct(value / base)}` : ""}`, tip: `<b>${name}</b><br>${num(value)}${base ? `<br>${pct(value / base)} of ${of}` : ""}`, color: name === "Finish signup" ? "var(--c2)" : undefined });
  return `<h1>Invites get opened. Signup is where people give up.</h1><p class="lead">Only ${pct(f.finish_rate)} of invited people who start signing up finish. Everyone else finishes the same form ${pct(f.usual_finish_rate)} of the time.</p>
  <div class="grid">${chart("Invited people who are new", `${num(f.sent)} tracked invites. Percentages are of the step before.`, later((el) => bars(el, { rows: [row("Open invite", f.opened_new), row("Start signup", f.started, f.opened_new, "people who opened"), row("Finish signup", f.finished, f.started, "people who started")] })))}
  ${chart("Invited people who have the app", "They skip signup, and nearly all of them join.", later((el) => bars(el, { max: f.opened_new, rows: [row("Open invite", f.opened_existing), row("Join list", f.accepted_existing, f.opened_existing, "people who opened")] })))}
  ${chart("Active users who sent an invite", "Highest at launch, when the feature was new, then steady.", later((el) => lines(el, { x: sa.map((r) => r[0]), fmt: (v) => pct(v), series: [{ name: "Sent an invite", color: "var(--c1)", points: sa.map((r) => r[1]) }] })) + numbers(["Week", "Share"], sa.map((r) => [day(r[0]), pct(r[1], 1)])))}
  ${chart("Invites accepted within 7 days", "Flat since launch. Nothing about joining has improved yet.", later((el) => lines(el, { x: ar.map((r) => r[0]), fmt: (v) => pct(v), max: 0.5, series: [{ name: "Accepted", color: "var(--c1)", points: ar.map((r) => r[1]) }] })) + numbers(["Week", "Accepted"], ar.map((r) => [day(r[0]), pct(r[1], 1)])))}
  ${chart("What people do in a session", "The first four steps since launch. Orange is sharing: most people share after adding items, not as soon as they open the app.", later(sankey) + numbers(["From → to", "Step", "Sessions"], D.journeys.slice(0, 40).map((r) => [`${STEPS[r.from_step]} → ${STEPS[r.to_step]}`, r.step, num(r.sessions)])), true)}</div>`;
}

function activation() {
  const a = A.activation, s = metric("activation_rate", "all"), rows = [...a.channels].sort((p, q) => q.r1 - p.r1), social = rows.find((r) => r.channel === "paid_social"), pts = (v) => signed(v * 100, (q) => q.toFixed(1));
  return `<h1>Activation fell because of who signed up, not the product</h1><p class="lead">It dropped from ${pct(a.before)} to ${pct(a.after)} during a paid campaign. People from the campaign activate ${pct(social.r1)} of the time. Every other channel stayed about where it was.</p>
  <div class="grid">${chart("New accounts that activate", "They added items on 2 or more days in their first 7.", later((el) => lines(el, { x: s.map((r) => r[0]), fmt: (v) => pct(v), max: 0.8, h: 250, marks: [[20, "Campaign starts"], [23, "Ends"]], series: [{ name: "Activated", color: "var(--c1)", points: s.map((r) => r[1]) }] })) + numbers(["Signup week", "Activated"], s.map((r) => [day(r[0]), pct(r[1], 1)])), true)}
  ${chart("Before and during the campaign", "Activation by channel: the three weeks before, and the three campaign weeks.", table(["Channel", "Before", "During", "Signups during"], rows.map((r) => [NAMES[r.channel], r.n0 ? pct(r.r0) : "none", pct(r.r1), num(r.n1)])))}
  ${chart("What explains the drop", `Of the ${((a.before - a.after) * 100).toFixed(1)}-point drop, in points:`, table(["Cause", "Points"], [["Different mix of people signing up", pts(a.mix)], ["Channels behaving differently", pts(a.rate)]]) + `<p class="sub" style="margin-top:14px">So the question is whether the campaign is worth its cost, not what broke in the app.</p>`)}</div>`;
}

function retention() {
  const c = D.retention_channels, ages = [...new Set(c.map((r) => r.week_number))].sort((a, b) => a - b).filter((a) => a <= 16), h = D.retention_cohorts.filter((r) => r.week_number <= 16), cohorts = [...new Set(h.map((r) => r.cohort))], s = A.sharers;
  const at = (ch, w) => c.find((r) => r.channel === ch && r.week_number === w)?.rate ?? null;
  const cell = (r) => r ? `<td style="background:color-mix(in oklab,var(--c1) ${Math.round(r.rate * 85)}%,var(--bg));color:${r.rate > 0.62 ? "light-dark(#191919,#fff)" : "var(--ink)"}"${tipAttr(`<b>Joined in ${month(r.cohort)}, week ${r.week_number}</b><br>${pct(r.rate, 1)} of ${num(r.users)} people`)}>${Math.round(r.rate * 100)}</td>` : "<td></td>";
  return `<h1>Most people who leave do it in the first two weeks</h1><p class="lead">After that the curve flattens. ${pct(at("organic", 12))} of organic signups are still active in week 12.</p>
  <div class="grid">${chart("Still active, by channel", "Share of signups that added an item in each week after joining. A line stops when too few people are old enough.", key([["Organic", "var(--c1)"], ["Paid social (campaign)", "var(--c2)"], ["Invite", "var(--c3)"]]) + later((el) => lines(el, { x: ages, label: (a) => "Wk " + a, fmt: (v) => pct(v), max: 1, h: 270, series: [["organic", 1], ["paid_social", 2], ["invite", 3]].map(([k, i]) => ({ name: NAMES[k], color: `var(--c${i})`, points: ages.map((w) => at(k, w)) })) })) + numbers(["Week", "Organic", "Paid social", "Invite"], ages.map((w) => [w, ...["organic", "paid_social", "invite"].map((k) => (at(k, w) == null ? "" : pct(at(k, w), 1)))])), true)}
  ${chart("Still active, by month joined", "Percent of people active in each week after joining.", `<div class="scroll"><table class="heat"><tr><th>Joined</th>${ages.map((w) => `<th>${w}</th>`).join("")}</tr>${cohorts.map((k) => `<tr><th>${month(k)}</th>${ages.map((w) => cell(h.find((r) => r.cohort === k && r.week_number === w))).join("")}</tr>`).join("")}</table></div>`, true)}
  <p class="note wide"><b>Do shared lists keep people? Not proven.</b> People on a shared list stay ${(s.naive_gap * 100).toFixed(1)} points more often. But they were more active to begin with. Among equally active people the gap is ${(s.adjusted_gap * 100).toFixed(1)} points, give or take ${(1.96 * s.adjusted_se * 100).toFixed(1)}, so it could be zero.</p></div>`;
}

function revenue() {
  const m = D.mrr, last = m.at(-1), june = m.at(-2), lab = (d) => month(d) + (d === last.month ? " 1–5" : "");
  const parts = [["New", "new_mrr", "var(--c1)"], ["Upgrades", "expansion_mrr", "var(--c3)"], ["Cancelled", "churned_mrr", "var(--c2)"]].map(([name, k, color]) => ({ name, color, points: m.map((r) => r[k]) }));
  const t = metric("trials_started", "all");
  return `<h1>Revenue is growing. New subscribers do nearly all of it.</h1><p class="lead">Monthly recurring revenue ended June at ${usd(june.end_mrr)}. Upgrades to the family plan, which shared lists make useful, added ${usd(june.expansion_mrr)} that month.</p>
  <div class="grid">${chart("What changed each month", "Monthly recurring revenue gained and lost.", key(parts.map((p) => [p.name, p.color])) + later((el) => columns(el, { x: m.map((r) => r.month), parts, fmt: usd, label: lab, net: "Net", h: 280 })), true)}
  ${chart("How each month adds up", "Start, plus new and upgrades, minus cancelled, gives the end. A pipeline test checks this against live subscriptions.", table(["Month", "New", "Upgrades", "Cancelled", "End"], m.map((r) => [lab(r.month), usd(r.new_mrr), usd(r.expansion_mrr), usd(r.churned_mrr), usd(r.end_mrr)])))}
  ${chart("Trials started a week", "Trials are 14 days, so today's trials are revenue two weeks from now.", later((el) => lines(el, { x: t.map((r) => r[0]), fmt: num, series: [{ name: "Trials", color: "var(--c1)", points: t.map((r) => r[1]) }] })) + numbers(["Week", "Trials"], t.map((r) => [day(r[0]), num(r[1])])))}</div>`;
}

function decision() {
  const o = A.options, f = A.funnel, z = D.sizing;
  return `<h1>Fix invite signup before promoting the Share button</h1><p class="lead">More invites would send more people into a form that most of them abandon. Fixing the form first helps every invite, now and later.</p>
  <div class="grid">${chart("Extra people joining a week", `On top of ${num(o.joins_per_week)} now.`, later((el) => bars(el, { rows: [{ name: "Fix invite signup", value: o.fix_joins, text: "+" + num(o.fix_joins) }, { name: "Promote Share", value: o.promote_joins, text: "+" + num(o.promote_joins), color: "var(--grey)" }] })) + `<p class="sub" style="margin-top:12px">The fix assumes we close half the gap, from ${pct(f.finish_rate)} to ${pct(o.target_finish_rate)}. Promoting assumes 30% more invites.</p>`)}
  ${chart("What could change this", "The choice depends on how well the fix works.", table(["Question", "Answer"], [["How good must the fix be to win?", `Finish rate over ${pct(o.break_even_finish_rate)}`], ["How do we find out?", "A/B test on invites"], ["People needed", `${num(o.test_per_arm)} an arm, to find +5 points`], ["Time needed", `About ${Math.ceil(o.test_weeks)} weeks`], ["Stop if", `Activation of invited people clearly drops (now ${pct(o.invite_activation)})`]]))}
  ${chart("Was the sizing right?", `A real team can't check. Here, the simulated world was rerun ${z.seeds.length} times with each option in place from launch.`, table(["Option", "We estimated", "It gave"], [["Fix invite signup", signed(o.fix_lift, pct), `${signed(z.fix_lift, pct)} (± ${(1.96 * z.fix_lift_se * 100).toFixed(0)} points)`], ["Promote Share", "+30%", `${signed(z.promote_lift, pct)} (± ${(1.96 * z.promote_lift_se * 100).toFixed(0)} points)`]]) + `<p class="sub" style="margin-top:14px">The order was right. Both gave more than estimated, because people who join send invites too. <a href="${REPO}docs/DECISION.md">Read the full memo</a></p>`, true)}</div>`;
}

function built() {
  const steps = [["Feature brief", "What we're building and what we need to learn.", "docs/FEATURE_BRIEF.md"], ["Tracking plan", "Events, owners and rules, agreed before launch.", "tracking/plan.yml"], ["Collection", "The app sends events. The backend keeps its own records.", "src/product_analytics/simulate.py"], ["Loading", "New days only. Events that break the plan are set aside.", "src/product_analytics/load.py"], ["Modeling", "dbt cleans, joins and tests the data in four layers.", "docs/ARCHITECTURE.md"], ["Metrics", "One definition for each number, used everywhere.", "metrics/metrics.yml"], ["Analysis", "Growth, funnels, retention, causes, forecast, sizing.", "src/product_analytics/analysis.py"], ["Decision", "Options, risks and a test plan on one page.", "docs/DECISION.md"]];
  const s = D.scale, big = s.at(-1), secs = (x) => (x < 100 ? Math.round(x) + " s" : (x / 60).toFixed(1) + " min"), mil = (r) => Math.round(r.events / 1e6) + " million events";
  const speed = s.flatMap((r) => [{ name: mil(r) + ", before", value: r.before_day, text: secs(r.before_day), color: "var(--grey)" }, { name: mil(r) + ", after", value: r.after_day, text: secs(r.after_day) }]);
  return `<h1>From a feature to a decision, in eight steps</h1><p class="lead">Each step is real code or a real document in the repo.</p><ol class="flow">${steps.map(([n, d, p]) => `<li><b>${n}</b><p>${d}</p><a href="${REPO}${p}">${p.split("/").pop()}</a></li>`).join("")}</ol>
  <div class="grid" style="margin-top:48px">${chart("Time to add one day of data", `The first version recalculated everything, every day. Now a run rewrites only the sessions that new events can change. With ${mil(big)}, that takes ${secs(big.after_day)} instead of ${secs(big.before_day)}. <a href="${REPO}docs/SCALE.md">How, and what it costs</a>`, later((el) => bars(el, { rows: speed })), true)}
  ${chart("What each metric means", "", table(["Metric", "Definition"], Object.entries(D.metrics).map(([k, m]) => [k, m.description])).replaceAll('class="n"', ""), true)}
  ${chart("Why each event is collected", "An event that answers no question doesn't get built.", table(["Event", "Question it answers", "Owner"], D.events.map((e) => [e.event, e.question, e.owner])).replaceAll('class="n"', ""), true)}</div>`;
}

const PAGES = { overview: ["Overview", overview], trust: ["Data quality", trust], feature: ["Shared lists", feature], activation: ["Activation", activation], retention: ["Retention", retention], revenue: ["Revenue", revenue], decision: ["Decision", decision], built: ["How it's built", built] };
const main = document.querySelector("main"), nav = document.querySelector("nav"), tip = document.getElementById("tip");
const here = () => (PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "overview");
const draw = () => jobs.forEach(([id, f]) => f(document.getElementById(id)));
function show(moved) {
  jobs = []; tip.className = "";
  main.innerHTML = PAGES[here()][1]();
  const kept = nav.scrollLeft;
  nav.innerHTML = Object.entries(PAGES).map(([k, [n]]) => `<a href="#${k}"${k === here() ? ' aria-current="page"' : ""}>${n}</a>`).join("");
  draw();
  if (moved) { scrollTo(0, 0); const t = main.querySelector("h1"); t.tabIndex = -1; t.focus({ preventScroll: true }); }
  nav.scrollLeft = moved ? nav.querySelector("[aria-current]").offsetLeft - nav.offsetLeft - 40 : kept;
}
addEventListener("hashchange", () => show(true));
let width = innerWidth;
addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; draw(); } });
main.addEventListener("click", (e) => {
  const b = e.target.closest("[data-set]");
  if (!b) return;
  const [k, v] = b.dataset.set.split(":");
  if (k === "platform") platform = v; else telemetry = v;
  show();
  main.querySelector(`[data-set="${k}:${v}"]`).focus({ preventScroll: true });
});
let on = null;
function hover(e) {
  const g = e.target.closest?.("[data-tip]");
  if (on !== g) { on?.querySelectorAll(".dot").forEach((d) => d.setAttribute("opacity", 0)); on = g; g?.querySelectorAll(".dot").forEach((d) => d.setAttribute("opacity", 1)); if (g) tip.innerHTML = g.dataset.tip; tip.className = g ? "on" : ""; }
  if (g) { const r = tip.getBoundingClientRect(); tip.style.left = Math.max(8, Math.min(e.clientX + 14, innerWidth - r.width - 8)) + "px"; tip.style.top = (e.clientY - r.height - 12 < 8 ? e.clientY + 18 : e.clientY - r.height - 12) + "px"; }
}
document.addEventListener("pointermove", hover);
document.addEventListener("pointerdown", hover);
show();
nav.scrollLeft = nav.querySelector("[aria-current]").offsetLeft - nav.offsetLeft - 40;
