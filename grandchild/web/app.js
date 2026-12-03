/* Grandchild interface. Plain JavaScript, no build step: edit and refresh. */
"use strict";

// ---------------------------------------------------------------- bridge
function waitForPywebview(ms) {
  return new Promise((resolve) => {
    if (window.pywebview && window.pywebview.api) return resolve(true);
    const done = () => resolve(!!(window.pywebview && window.pywebview.api));
    window.addEventListener("pywebviewready", done, { once: true });
    setTimeout(done, ms);
  });
}

async function call(name, ...args) {
  if (window.GRANDCHILD_HTTP) {
    const res = await fetch("/api/" + name, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(args) });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  }
  return window.pywebview.api[name](...args);
}

// ---------------------------------------------------------------- helpers
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const pill = (status, lg) => `<span class="pill ${esc(status.level)}${lg ? " lg" : ""}">${esc(status.label)}</span>`;

const ICONS = {
  overview: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  memory: '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 17v3M12 17v3M17 17v3M7 7v3M12 7v3M17 7v3"/>',
  processor: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  storage: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  startup: '<path d="M12 3v8"/><path d="M6.4 7.4a8 8 0 1 0 11.2 0"/>',
  restart: '<path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 4v5h-5"/>',
  battery: '<rect x="2" y="7" width="17" height="10" rx="2"/><path d="M22 11v2"/>',
  ease: '<circle cx="12" cy="4.5" r="2"/><path d="M5 8.5l7 1.5 7-1.5M12 10v5M9 21l3-6 3 6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
};
const icon = (name, size = 20) => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;

const PAGES = [
  ["overview", "Overview"], ["memory", "Memory"], ["processor", "Processor"], ["storage", "Storage"],
  ["startup", "Start-up"], ["restart", "Restart & updates"], ["battery", "Battery"],
  null, ["ease", "Easier to use"], ["settings", "Settings"],
];

let shell = null;
let current = "overview";
let refreshTimer = null;

// ---------------------------------------------------------------- toast & confirm
let toastTimer = null;
function toast(message, undo) {
  if (!message) return;
  const el = $("#toast");
  $("#toast-text").textContent = message;
  const btn = $("#toast-undo");
  btn.hidden = !undo;
  btn.onclick = async () => { el.hidden = true; await undo(); };
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, undo ? 10000 : 6000);
}

function confirmDialog(title, text, yes) {
  return new Promise((resolve) => {
    const d = $("#confirm");
    $("#confirm-title").textContent = title;
    $("#confirm-text").textContent = text;
    $("#confirm-yes").textContent = yes;
    const finish = (v) => { d.close(); resolve(v); };
    $("#confirm-yes").onclick = () => finish(true);
    $("#confirm-no").onclick = () => finish(false);
    d.oncancel = () => resolve(false);
    d.showModal();
  });
}

async function act(name, args = [], opts = {}) {
  try {
    const r = await call(name, ...args);
    if (r && r.ok === false) toast(r.message || "That didn't work. Please try again.");
    else if (r && r.message) toast(r.message, opts.undo);
    await render(current, false);
    return r;
  } catch (e) {
    console.error(e);
    toast("Something went wrong. Please try again.");
  }
}

// ---------------------------------------------------------------- shell
function applyShell(s) {
  shell = s;
  if (s.theme === "system") {
    // The window follows Windows' own light/dark setting through the browser engine.
    try { s.dark = matchMedia("(prefers-color-scheme: dark)").matches || s.dark; } catch (e) {}
  }
  document.documentElement.dataset.theme = s.dark ? "dark" : "light";
  document.documentElement.classList.toggle("large-text", s.text_size === "large");
  try { localStorage.setItem("grandchild-theme", s.theme === "system" ? (s.dark ? "system-dark" : "system") : s.theme); } catch (e) {}
  renderNav();
  renderDevice(s.device);
}

function renderNav() {
  $("#nav").innerHTML = PAGES.map((p) => {
    if (!p) return '<div class="nav-gap"></div>';
    const [id, label] = p;
    if (id === "battery" && shell && !shell.has_battery) return "";
    return `<button class="nav-link" data-page="${id}" ${id === current ? 'aria-current="page"' : ""}>${icon(id)}${esc(label)}</button>`;
  }).join("");
  $("#nav").querySelectorAll("[data-page]").forEach((b) => b.addEventListener("click", () => go(b.dataset.page)));
}

function deviceDrawing(kind) {
  if (kind === "laptop") {
    return '<svg aria-hidden="true" width="64" height="44" viewBox="0 0 64 44" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"><rect x="10" y="4" width="44" height="28" rx="3"/><path d="M3 38h58l-4 4H7z"/><path d="M27 35h10" stroke-linecap="round"/></svg>';
  }
  return '<svg aria-hidden="true" width="64" height="48" viewBox="0 0 64 48" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"><rect x="6" y="3" width="52" height="32" rx="3"/><path d="M26 35l-2 8h16l-2-8M18 44h28" stroke-linecap="round"/></svg>';
}

function renderDevice(d) {
  if (!d) return;
  $("#device").innerHTML = `
    <div class="device-pic">${deviceDrawing(d.kind)}</div>
    <div class="device-name">${esc(d.name)}</div>
    <div class="device-meta">
      ${d.windows ? `<span>${esc(d.windows)}</span>` : ""}
      ${d.serial ? `<span>Serial number: ${esc(d.serial)}</span>` : ""}
      ${shell && shell.demo ? "<span>Demo mode: example data</span>" : ""}
    </div>`;
}

function go(page) {
  current = page;
  if (location.hash !== "#" + page) history.replaceState(null, "", "#" + page);
  renderNav();
  render(page, true);
  $("#main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

async function render(page, fresh) {
  clearTimeout(refreshTimer);
  const main = $("#main");
  if (fresh) main.innerHTML = '<p class="loading">Checking…</p>';
  try {
    main.innerHTML = await VIEWS[page]();
    bind(main);
  } catch (e) {
    console.error(e);
    main.innerHTML = `<div class="page"><h1>Something went wrong</h1><p class="intro">Grandchild couldn't read this information just now. Please try again in a moment.</p></div>`;
  }
  if (page === "processor" || page === "memory") refreshTimer = setTimeout(() => current === page && render(page, false), page === "processor" ? 2000 : 6000);
}

// Buttons declare what they do with data-* attributes; one handler wires them all up.
function bind(root) {
  root.querySelectorAll("[data-go]").forEach((el) => el.addEventListener("click", () => go(el.dataset.go)));
  root.querySelectorAll("[data-act]").forEach((el) => el.addEventListener("click", () => HANDLERS[el.dataset.act](el)));
}

// ---------------------------------------------------------------- charts
function gauge(score) {
  const cx = 130, cy = 120, r = 100;
  const pt = (pct, rad = r) => {
    const a = Math.PI * (1 - pct / 100);
    return [(cx + rad * Math.cos(a)).toFixed(1), (cy - rad * Math.sin(a)).toFixed(1)];
  };
  const arc = (from, to, colour) => {
    const [x1, y1] = pt(from + 0.8), [x2, y2] = pt(to - 0.8);
    return `<path d="M${x1} ${y1} A${r} ${r} 0 0 1 ${x2} ${y2}" fill="none" stroke="${colour}" stroke-width="20"/>`;
  };
  const [nx, ny] = pt(Math.max(2, Math.min(98, score)), 78);
  const zone = score >= 75 ? "Fast" : score >= 40 ? "Okay" : "Slow";
  return `<svg role="img" aria-label="Speed score ${score} out of 100, in the ${zone} zone" width="260" height="140" viewBox="0 0 260 140">
    ${arc(0, 40, "#F04438")}${arc(40, 75, "#FDB022")}${arc(75, 100, "#17B26A")}
    <line x1="${cx}" y1="${cy}" x2="${nx}" y2="${ny}" stroke="var(--text)" stroke-width="5" stroke-linecap="round"/>
    <circle cx="${cx}" cy="${cy}" r="10" fill="var(--text)"/>
    <text x="22" y="138" font-size="12" fill="var(--muted)">Slow</text><text x="214" y="138" font-size="12" fill="var(--muted)">Fast</text>
  </svg>`;
}

function donut(segments, size, hole, centre, label) {
  let at = 0;
  const stops = segments.map((s) => { const from = at; at += s.pct; return `${s.colour} ${from.toFixed(2)}% ${at.toFixed(2)}%`; });
  stops.push(`var(--track) ${at.toFixed(2)}% 100%`);
  return `<div class="donut" role="img" aria-label="${esc(label)}" style="width:${size}px;height:${size}px;background:conic-gradient(${stops.join(",")})">
    <div class="donut-hole" style="width:${hole}px;height:${hole}px">${centre}</div></div>`;
}

function lineChart(values, height, label) {
  const w = 600, n = Math.max(values.length, 2);
  const pts = values.map((v, i) => [(i / (n - 1)) * w, height - (Math.min(100, v) / 100) * (height - 6) - 3]);
  if (pts.length === 1) pts.push([w, pts[0][1]]);
  const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  return `<svg role="img" aria-label="${esc(label)}" width="100%" height="${height}" viewBox="0 0 ${w} ${height}" preserveAspectRatio="none">
    <line x1="0" y1="${height / 2}" x2="${w}" y2="${height / 2}" stroke="var(--border)" stroke-dasharray="4 4"/>
    <path d="${line} L${w} ${height} L0 ${height} Z" fill="var(--good-fill)"/>
    <path d="${line}" fill="none" stroke="var(--good)" stroke-width="3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}

function stacked(segments, label, height = 40) {
  return `<div class="stacked" role="img" aria-label="${esc(label)}" style="height:${height}px;--bar-h:${height}px">${segments.map((s) =>
    `<div title="${esc(s.title || "")}" style="flex:${s.weight} 1 0;background:${s.colour};color:${s.text || "#fff"}">${esc(s.label || "")}</div>`).join("")}</div>`;
}

const legend = (items) => `<div class="legend">${items.map((i) => `<span><span class="swatch" style="background:${i.colour}${i.border ? ";border:1px solid var(--btn-border)" : ""}"></span>${esc(i.label)}</span>`).join("")}</div>`;

function batteryPicture(pct, colour, w = 180, h = 72) {
  return `<div role="img" aria-label="Battery ${pct}%" style="display:flex;align-items:center">
    <div style="width:${w}px;height:${h}px;border:4px solid var(--nav-text);border-radius:14px;padding:6px;display:flex">
      <div style="width:${pct}%;background:${colour};border-radius:6px"></div></div>
    <div style="width:8px;height:${Math.round(h * 0.36)}px;background:var(--nav-text);border-radius:0 4px 4px 0"></div></div>`;
}

const sw = (on, act, label, extra = "", disabled = false) =>
  `<button class="switch" role="switch" aria-checked="${on}" aria-label="${esc(label)}" data-act="${act}" ${extra} ${disabled ? "disabled" : ""}><span class="track"><span class="knob"></span></span></button>`;

// ---------------------------------------------------------------- views
const VIEWS = {
  async overview() {
    const o = await call("get_overview");
    const m = o.memory, c = o.processor, s = o.storage, st = o.startup, r = o.restart, b = o.battery;
    const fixes = o.easy_fixes.length ? `
      <ul class="fix-list">${o.easy_fixes.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
      <div class="actions"><button class="btn primary" data-act="fixEasy">Fix the easy things</button><span class="small">Nothing personal is deleted. Start-up changes can be undone.</span></div>` : "";
    const memSegs = m.apps.filter((a) => !a.closed).map((a) => ({ pct: a.percent_of_total, colour: a.system ? "#98A2B3" : "var(--warn)" }));
    return `<div class="page">
      ${shell.demo ? '<div class="demo-banner">Demo mode: this shows example data, not your computer. Nothing you click changes anything.</div>' : ""}
      <div class="page-head"><div><h1>Overview</h1><p class="small">Checked just now</p></div>
        <button class="btn" data-act="refresh">Check again</button></div>
      <section class="card hero">
        <div class="gauge">${gauge(o.score)}<span class="big-number">${o.score}<span class="small"> / 100</span></span></div>
        <div class="hero-text">
          <span>${pill(o.status, true)}</span>
          <h2>${esc(o.headline)}</h2>
          <p>${esc(o.summary)}</p>
          ${fixes}
        </div>
      </section>
      <div class="tiles">
        <button class="tile side" data-go="memory">
          ${donut([{ pct: m.percent, colour: m.status.level === "good" ? "var(--good)" : "var(--warn)" }], 104, 76, `<b style="font-size:1.38rem">${m.percent}%</b>`, `Memory ${m.percent}% in use`)}
          <div class="stack" style="gap:6px;min-width:0">
            <div class="tile-title">Memory ${pill(m.status)}</div>
            <span class="row-note">${m.top_name ? `${esc(m.top_name)} is using the most.` : "Nothing unusual is open."}</span>
            <span class="tile-link">See the breakdown</span>
          </div>
        </button>
        <button class="tile" data-go="processor">
          <div class="tile-head"><div class="tile-title">Processor ${pill(c.status)}</div><span class="tile-value">${c.percent}%</span></div>
          ${lineChart(c.history, 64, "Processor use over the last minute")}
          <span class="row-note">Last minute. ${esc(c.note)}</span>
        </button>
        <button class="tile" data-go="storage">
          <div class="tile-head"><div class="tile-title">Storage ${pill(s.status)}</div><span class="tile-value">${esc(s.free)} free</span></div>
          ${stacked([{ weight: s.total_bytes - s.free_bytes - s.clearable_bytes, colour: "#98A2B3" }, { weight: s.clearable_bytes, colour: "var(--warn)" }, { weight: s.free_bytes, colour: "var(--track)" }], `Storage ${s.used_percent}% used`, 28)}
          ${legend([{ colour: "#98A2B3", label: "Your files and programs" }, { colour: "var(--warn)", label: `Safe to clear ${s.clearable}` }])}
        </button>
        <button class="tile" data-go="startup">
          <div class="tile-head"><div class="tile-title">Start-up ${pill(st.status)}</div><span class="tile-value">${esc(st.duration || st.enabled_count + " programs")}</span></div>
          ${stacked(st.segments.map((g) => ({ weight: g.weight, colour: g.colour })), st.time_text, 28)}
          ${legend([{ colour: "#6172F3", label: "Recommended" }, { colour: "#F79009", label: `Optional: ${st.optional_on}` }])}
        </button>
        <button class="tile side" data-go="restart">
          <div role="img" aria-label="${r.days} days since last restart" style="width:88px;height:88px;flex:none;border-radius:18px;background:var(--${r.status.level === "good" ? "good" : "warn"}-bg);color:var(--${r.status.level === "good" ? "good" : "warn"}-text);display:flex;flex-direction:column;align-items:center;justify-content:center">
            <span style="font-size:2rem;font-weight:700;line-height:1">${r.days}</span><span style="font-size:.81rem;font-weight:600">${r.days === 1 ? "day" : "days"}</span></div>
          <div class="stack" style="gap:6px;min-width:0">
            <div class="tile-title">Restart and updates ${pill(r.status)}</div>
            <span class="row-note">Since the last restart.${r.updates_waiting ? ` ${r.updates_waiting === 1 ? "An update is" : r.updates_waiting + " updates are"} waiting for one.` : ""}</span>
          </div>
        </button>
        ${b.present ? `<button class="tile side" data-go="battery">
          ${batteryPicture(b.health ?? b.charge, b.status.level === "good" ? "var(--good)" : "var(--warn)", 96, 48)}
          <div class="stack" style="gap:6px;min-width:0">
            <div class="tile-title">Battery ${b.health != null ? `health ${b.health}%` : ""} ${pill(b.status)}</div>
            <span class="row-note">Charged to ${b.charge}% right now.</span>
          </div></button>` : ""}
      </div>
    </div>`;
  },

  async memory() {
    const m = await call("get_memory");
    const live = m.apps.filter((a) => !a.closed);
    const segs = live.map((a) => ({ pct: a.percent_of_total, colour: a.colour }));
    const biggest = Math.max(...live.map((a) => a.bytes), 1);
    return `<div class="page">
      <div class="page-head"><div><h1>Memory (RAM)</h1>
        <p class="intro">Memory holds the programs and browser tabs you have open. When it's nearly full, Windows has to keep moving things in and out of storage, which slows everything down. Closing programs you aren't using frees it up straight away.</p></div></div>
      <div class="split">
        <section class="card" style="flex:1 1 300px;display:flex;flex-direction:column;align-items:center;gap:18px">
          ${donut(segs, 220, 168, `<span style="font-size:2.25rem;font-weight:700">${m.percent}%</span><span class="small">${esc(m.used)} of ${esc(m.total)}</span>`, `Memory ${m.percent}% in use, broken down by program`)}
          ${pill(m.status, true)}
        </section>
        <section class="card list" style="flex:2 1 420px">
          ${m.apps.map((a) => `<div class="row" style="flex-wrap:nowrap">
            <span class="tile-initial" style="background:${a.colour}">${esc(a.initial)}</span>
            <div class="row-main" style="gap:6px">
              <div class="between" style="font-size:1rem"><span style="font-weight:600">${esc(a.name)}</span><span class="muted">${esc(a.size)}</span></div>
              ${a.closed ? "" : `<div class="bar"><div style="width:${(a.bytes / biggest) * 100}%;background:${a.colour}"></div></div>`}
              <span class="row-note">${esc(a.note)}</span>
            </div>
            ${a.closed ? `<button class="btn soft" data-act="reopen" data-key="${esc(a.key)}">Reopen</button>`
              : a.can_close ? `<button class="btn" data-act="closeApp" data-key="${esc(a.key)}" aria-label="Close ${esc(a.name)}">Close</button>`
              : `<span class="small" style="min-width:76px;text-align:center">${a.system ? "Needed" : ""}</span>`}
          </div>`).join("")}
        </section>
      </div>
      <p class="small">Closing a program here works the same as clicking its X, so you'll be asked to save anything unsaved first. Programs that Windows relies on are never offered for closing.</p>
    </div>`;
  },

  async processor() {
    const c = await call("get_processor");
    const top = Math.max(...c.top.map((t) => t.percent), 10);
    return `<div class="page">
      <div class="page-head"><div><h1>Processor (CPU)</h1>
        <p class="intro">The processor does the computer's actual work. It's normal for it to jump up for a moment when you open something. It only causes slowness if it stays high for a long time.</p></div></div>
      <section class="card stack">
        <div class="between"><span class="big-number">${c.percent}% busy right now</span>${pill(c.status, true)}</div>
        <div style="display:flex;gap:12px">
          <div class="small" style="display:flex;flex-direction:column;justify-content:space-between;text-align:right;padding-bottom:22px;font-size:.81rem"><span>100%</span><span>50%</span><span>0%</span></div>
          <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:6px">
            ${lineChart(c.history, 200, `Processor use over the last minute. Highest point ${c.peak}%.`)}
            <div class="between small" style="font-size:.81rem"><span>1 minute ago</span><span>Now</span></div>
          </div>
        </div>
        <p class="small">${esc(c.note)}</p>
      </section>
      <section class="card list">
        <div class="list-head">Busiest right now</div>
        ${c.top.length ? c.top.map((t) => `<div class="row" style="flex-wrap:nowrap">
          <span class="tile-initial" style="background:${t.colour}">${esc(t.name[0] || "?")}</span>
          <div class="row-main" style="gap:6px"><div class="between"><span style="font-weight:600">${esc(t.name)}</span><span class="muted">${t.percent}%</span></div>
          <div class="bar"><div style="width:${(t.percent / top) * 100}%;background:${t.colour}"></div></div></div></div>`).join("")
          : '<div class="row"><span class="row-note">Measuring… this fills in after a few seconds.</span></div>'}
      </section>
    </div>`;
  },

  async storage() {
    const s = await call("get_storage");
    const segs = s.categories.map((c) => ({ weight: c.bytes, colour: c.colour, title: c.label }));
    segs.push({ weight: s.free_bytes, colour: "var(--track)", title: "Free" });
    const rb = s.recycle_bin;
    return `<div class="page">
      <div class="page-head"><div><h1>Storage</h1>
        <p class="intro">Storage is where your files, photos and programs are kept. Windows needs some free space to work smoothly, so when the drive is almost full, everything slows down.</p></div></div>
      <section class="card stack">
        <div class="between"><span class="big-number">${esc(s.free)} free of ${esc(s.total)}</span>${pill(s.status, true)}</div>
        ${stacked(segs, `${s.used_percent}% of storage used`)}
        ${legend(s.categories.map((c) => ({ colour: c.colour, label: `${c.label} ${c.size}` })).concat([{ colour: "var(--track)", label: `Free ${s.free}`, border: true }]))}
        ${s.still_measuring ? '<p class="small">Still measuring your folders. The figures will fill in shortly.</p>' : ""}
      </section>
      <section class="card list">
        <div class="list-head">Safe ways to free up space</div>
        <div class="row">
          <div class="row-main"><span class="row-title">Empty the Recycle Bin <span class="muted" style="font-weight:500">${esc(rb.size)}</span></span>
            <span class="row-note">${rb.bytes ? `Files you've already deleted are kept here until the bin is emptied. ${rb.count} ${rb.count === 1 ? "item" : "items"}. Emptying can't be undone, so have a quick look first if you're unsure.` : "The Recycle Bin is already empty."}</span></div>
          <div class="actions">${rb.bytes ? '<button class="btn" data-act="openFolder" data-which="recyclebin">Have a look</button><button class="btn" data-act="emptyBin">Empty</button>' : ""}</div>
        </div>
        <div class="row">
          <div class="row-main"><span class="row-title">Clear old temporary files <span class="muted" style="font-weight:500">${esc(s.temp_size)}</span></span>
            <span class="row-note">Leftovers that programs made while working and no longer need. Only files more than a week old are cleared, and anything in use is skipped.</span></div>
          <div class="actions">${s.temp_bytes ? '<button class="btn" data-act="clearTemp">Clear</button>' : '<span class="small">Nothing to clear</span>'}</div>
        </div>
        <div class="row">
          <div class="row-main"><span class="row-title">Look through Downloads <span class="muted" style="font-weight:500">${esc(s.downloads_size)}</span></span>
            <span class="row-note">Downloads often fill up with installers and attachments you only needed once. We'll open the folder so you can decide what to keep.</span></div>
          <div class="actions"><button class="btn" data-act="openFolder" data-which="downloads">Open folder</button></div>
        </div>
      </section>
      <p class="small">Grandchild never deletes your documents, photos or downloads. For those, it only opens the folder so you can decide.</p>
    </div>`;
  },

  async startup() {
    const s = await call("get_startup");
    const segs = s.segments.map((g) => ({ weight: g.weight, colour: g.colour, text: g.keep ? "#fff" : "#101828", label: g.weight >= 10 ? g.label : "", title: g.label }));
    return `<div class="page">
      <div class="page-head"><div><h1>Start-up programs</h1>
        <p class="intro">These programs launch automatically every time Windows starts. Switching off the optional ones gets you to your desktop sooner, and they'll still open as normal whenever you click on them.</p></div></div>
      <section class="card stack">
        <div class="between"><span class="big-number">${esc(s.time_text)}</span>${pill(s.status, true)}</div>
        ${segs.length ? stacked(segs, s.time_text, 44) : ""}
        ${legend([...(s.segments.some((g) => g.label === "Windows") ? [{ colour: "#3B5BDB", label: "Windows itself" }] : []), { colour: "#6172F3", label: "Recommended programs" }, { colour: "#F79009", label: "Optional programs" }])}
        <p class="small">${s.optional_on ? `${s.optional_on} of these ${s.optional_on === 1 ? "is" : "are"} optional and could be switched off.` : "Only recommended programs start with Windows. Nice and tidy."}${s.measured ? "" : " The bar shows each program's share as an estimate."}</p>
      </section>
      <section class="card list">
        ${s.items.length ? s.items.map((i) => `<div class="row">
          <div class="row-main"><div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px"><span class="row-title">${esc(i.name)}</span>
            <span class="pill ${i.keep ? "good" : "neutral"}">${i.keep ? "Recommended" : i.known ? "Optional" : "Not sure"}</span></div>
            <span class="row-note">${esc(i.note)}${i.can_change ? "" : " Changing this one needs administrator permission."}</span></div>
          <div style="display:flex;align-items:center;gap:12px"><span class="small" style="width:28px;text-align:right">${i.enabled ? "On" : "Off"}</span>
          ${sw(i.enabled, "toggleStartup", `${i.name} starts with Windows`, `data-id="${esc(i.id)}" data-on="${i.enabled}"`, !i.can_change)}</div>
        </div>`).join("") : '<div class="row"><span class="row-note">Nothing starts automatically. Your computer is as quick to start as it can be.</span></div>'}
      </section>
      <div class="actions">
        ${s.optional_on ? '<button class="btn primary" data-act="applyStartup">Apply recommendations</button>' : ""}
        ${s.can_restore ? '<button class="btn" data-act="restoreStartup">Restore original settings</button>' : ""}
      </div>
    </div>`;
  },

  async restart() {
    const r = await call("get_restart");
    const cal = calendar(r.boot_time_ms, r.now_ms);
    const scheduleBlock = r.scheduled ? `
      <div class="actions"><span style="font-weight:600;color:var(--good-text)">Restart scheduled for ${esc(r.scheduled_text)}. Leave the computer switched on and plugged in.</span>
      <button class="btn" data-act="cancelRestart">Cancel</button></div>` : `
      <div class="actions"><button class="btn primary" data-act="restartNow">Restart now</button>
      <button class="btn" data-act="restartTonight">Restart tonight at 3 AM</button>
      <span class="small">Save any open work first.</span></div>`;
    return `<div class="page">
      <div class="page-head"><div><h1>Restart and updates</h1>
        <p class="intro">Closing the lid or pressing Shut down doesn't fully restart a computer. A proper restart clears out memory and lets Windows finish installing updates. Once a week is a good habit.</p></div></div>
      <section class="card stack">
        <div class="between"><span class="big-number">Last restarted ${esc(r.since_text)}</span>${pill(r.status, true)}</div>
        ${cal}
        ${legend([{ colour: "#3B5BDB", label: "Restarted" }, { colour: "var(--running)", label: "Running without a restart", border: true }])}
        ${scheduleBlock}
      </section>
      <section class="card list">
        <div class="list-head"><span>Windows Update</span><span style="font-weight:500">${esc(r.checked_text)}</span></div>
        ${r.updates ? r.updates.map((u) => `<div class="row">
          <span style="width:40px;height:40px;flex:none;border-radius:50%;background:var(--${u.state}-bg);color:var(--${u.state}-text);display:flex;align-items:center;justify-content:center">
            ${u.state === "good" ? '<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5 9-10"/></svg>' : icon("restart")}</span>
          <div class="row-main"><span class="row-title">${esc(u.title)}</span><span class="row-note">${esc(u.note)}</span></div>
          <span class="pill ${u.state}">${esc(u.label)}</span></div>`).join("")
          : '<div class="row"><span class="row-note">Asking Windows Update what\'s waiting. This can take a minute.</span></div>'}
      </section>
      <section class="card tight" style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px 24px">
        <div class="row-main"><span class="row-title">Weekly restart reminder</span><span class="row-note">A gentle reminder if it's been more than 7 days.</span></div>
        ${sw(!!r.reminder, "toggleSetting", "Weekly restart reminder", `data-key="restart_reminder" data-on="${!!r.reminder}"`)}
      </section>
    </div>`;
  },

  async battery() {
    const b = await call("get_battery");
    if (!b.present) return `<div class="page"><h1>Battery</h1><p class="intro">This computer doesn't have a battery, so there's nothing to show here.</p></div>`;
    const saverOn = b.saver_threshold != null && b.saver_threshold >= 30;
    return `<div class="page">
      <h1>Battery</h1>
      <div class="grid-2">
        <section class="card stack" style="gap:12px">
          <span class="row-title muted">Charge</span><span class="big-number">${b.charge}%</span>
          ${batteryPicture(b.charge, "var(--primary)")}
          <span class="row-note">${esc(b.time_text)}</span>
        </section>
        <section class="card stack" style="gap:12px">
          <div class="between"><span class="row-title muted">Health</span>${pill(b.status)}</div>
          <span class="big-number">${b.health != null ? b.health + "%" : "Unknown"}</span>
          ${b.health != null ? `<div role="img" aria-label="Holds ${b.health}% of its original charge" class="stack" style="gap:8px">
            <div style="display:flex;align-items:center;gap:12px" class="small"><span style="width:72px">When new</span><div class="bar" style="flex:1;height:14px"><div style="width:100%;background:var(--btn-border)"></div></div></div>
            <div style="display:flex;align-items:center;gap:12px" class="small"><span style="width:72px">Now</span><div class="bar" style="flex:1;height:14px"><div style="width:${b.health}%;background:var(--good)"></div></div></div></div>` : ""}
          <span class="row-note">${esc(b.health_note)}</span>
        </section>
      </div>
      <section class="card list">
        <div class="list-head">Ways to get more from each charge</div>
        <div class="row"><div class="row-main"><span class="row-title">Battery saver at 30%</span>
          <span class="row-note">Windows dims the screen slightly and pauses background tasks when the battery is running low.${b.saver_threshold != null ? ` It currently switches on at ${b.saver_threshold}%.` : ""}</span></div>
          ${saverOn ? '<span class="pill good">On</span>' : '<button class="btn" data-act="saver">Switch on at 30%</button>'}</div>
        ${b.brightness != null ? `<div class="row"><div class="row-main"><span class="row-title">Screen brightness</span>
          <span class="row-note">It's at ${b.brightness}%. The screen uses more power than anything else, and 70% is comfortable for most indoor use.</span></div>
          ${b.brightness > 75 ? '<button class="btn" data-act="brightness">Set to 70%</button>' : '<span class="pill good">Good</span>'}</div>` : ""}
        <div class="row"><div class="row-main"><span class="row-title">Unplug now and then</span>
          <span class="row-note">Batteries kept at 100% all day wear out sooner. Many laptops also have a setting that stops charging at 80%.</span></div></div>
      </section>
    </div>`;
  },

  async ease() {
    const e = await call("get_ease");
    const seg = (act, values, labels, currentValue) => `<div class="segmented" role="group">${values.map((v, i) =>
      `<button data-act="${act}" data-value="${v}" aria-pressed="${String(v) === String(currentValue)}">${labels[i]}</button>`).join("")}</div>`;
    const pointerPx = { standard: 28, large: 48, xlarge: 72 }[e.pointer_size] || 28;
    return `<div class="page">
      <div class="page-head"><div><h1>Make it easier to use</h1>
        <p class="intro">Useful Windows settings that are normally several menus deep, all in one place. Changes apply to the whole computer, not just Grandchild, and you can switch them back here at any time.</p></div></div>
      <div class="grid-2" style="grid-template-columns:repeat(auto-fit,minmax(360px,1fr))">
        <section class="card stack">
          <div><h2>Make text bigger</h2><p class="small">Enlarges text across Windows and most programs.</p></div>
          <div style="height:96px;border-radius:12px;background:var(--subtle);border:1px solid var(--border);display:flex;align-items:center;padding:0 20px;overflow:hidden">
            <span style="font-size:${Math.round(18 * e.text_scale / 100)}px;white-space:nowrap">Dear Margaret, thank you for</span></div>
          ${seg("textScale", [100, 125, 150, 175], ["100%", "125%", "150%", "175%"], e.text_scale)}
        </section>
        <section class="card stack">
          <div><h2>Easier-to-see mouse pointer</h2><p class="small">A bigger pointer is much easier to find on the screen.</p></div>
          <div style="height:96px;border-radius:12px;background:var(--subtle);border:1px solid var(--border);display:flex;align-items:center;justify-content:center">
            <svg role="img" aria-label="${esc(e.pointer_size)} mouse pointer" width="${pointerPx}" height="${pointerPx}" viewBox="0 0 24 24"><path d="M4 2 L4 19 L8.5 14.8 L11.6 21.5 L14.4 20.2 L11.4 13.7 L17.5 13.7 Z" fill="#fff" stroke="#101828" stroke-width="1.2" stroke-linejoin="round"/></svg></div>
          ${seg("pointer", ["standard", "large", "xlarge"], ["Standard", "Large", "Extra large"], e.pointer_size)}
        </section>
        <section class="card stack">
          <div><h2>Calmer screen</h2><p class="small">Fewer interruptions, and easier on the eyes in the evening.</p></div>
          <div class="between" style="align-items:center"><div class="row-main"><span class="row-title" style="font-size:1rem">Tips and suggestions from Windows</span><span class="row-note">Pop-ups advertising features and apps.</span></div>
            ${sw(e.tips_enabled, "tips", "Tips and suggestions from Windows", `data-on="${e.tips_enabled}"`)}</div>
          <div class="between" style="align-items:center"><div class="row-main"><span class="row-title" style="font-size:1rem">Night light</span><span class="row-note">Warmer colours from sunset to sunrise.</span></div>
            <button class="btn" data-act="openSetting" data-name="nightlight">Set up</button></div>
          <div class="between" style="align-items:center"><div class="row-main"><span class="row-title" style="font-size:1rem">Quiet hours</span><span class="row-note">Hold notifications overnight.</span></div>
            <button class="btn" data-act="openSetting" data-name="quiet">Set up</button></div>
        </section>
        <section class="card stack">
          <div><h2>Ready for video calls</h2><p class="small">Check you can hear and be heard before a call starts.</p></div>
          <div class="between" style="align-items:center"><div class="row-main"><span class="row-title" style="font-size:1rem">Speakers</span><span class="row-note">Plays a short chime.</span></div>
            <button class="btn" data-act="testSound">Play a test sound</button></div>
          <div class="between" style="align-items:center"><div class="row-main"><span class="row-title" style="font-size:1rem">Microphone</span><span class="row-note">Opens Windows' sound settings, where a bar moves as you speak.</span></div>
            <button class="btn" data-act="openSetting" data-name="sound">Test microphone</button></div>
        </section>
      </div>
    </div>`;
  },

  async settings() {
    const s = await call("get_settings");
    const theme = (id, label, bg, bar, card) => `<button class="tile" data-act="theme" data-value="${id}" aria-pressed="${s.theme === id}" style="padding:12px;gap:12px;border:2px solid ${s.theme === id ? "var(--active-text)" : "var(--border)"}">
      <span style="display:block;position:relative;height:72px;border-radius:8px;overflow:hidden;border:1px solid var(--border);background:${bg}">
        <span style="position:absolute;left:0;top:0;bottom:0;width:28%;background:${bar}"></span>
        <span style="position:absolute;left:36%;top:14px;right:10%;height:22px;border-radius:4px;background:${card}"></span></span>
      <span style="display:flex;align-items:center;gap:8px;font-weight:600"><span style="width:16px;height:16px;border-radius:50%;border:${s.theme === id ? "5px solid var(--active-text)" : "2px solid var(--muted)"}"></span>${label}</span></button>`;
    return `<div class="page" style="max-width:760px">
      <h1>Settings</h1>
      <section class="card stack">
        <div><h2>Appearance</h2><p class="small">${s.theme === "system" ? `Matches your Windows setting, which is currently ${shell.dark ? "dark" : "light"}. It changes automatically if you switch Windows between light and dark.` : `Grandchild will always use the ${s.theme} theme, whatever Windows is set to.`}</p></div>
        <div role="group" aria-label="Appearance" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px">
          ${theme("light", "Light", "#F6F7F9", "#FFFFFF", "#E4E7EC")}${theme("dark", "Dark", "#0F1115", "#171A21", "#262B36")}${theme("system", "System", "linear-gradient(135deg,#F6F7F9 50%,#0F1115 50%)", "transparent", "transparent")}
        </div>
      </section>
      <section class="card list">
        <div class="row"><div class="row-main"><span class="row-title">Text size in Grandchild</span><span class="row-note">Makes everything in this app easier to read.</span></div>
          <div class="segmented"><button data-act="textSize" data-value="standard" aria-pressed="${s.text_size === "standard"}">Standard</button><button data-act="textSize" data-value="large" aria-pressed="${s.text_size === "large"}">Large</button></div></div>
        <div class="row"><div class="row-main"><span class="row-title">Weekly check-up</span><span class="row-note">Runs a quick check once a week and opens Grandchild if anything needs attention.</span></div>
          ${sw(!!s.weekly_checkup, "toggleSetting", "Weekly check-up", `data-key="weekly_checkup" data-on="${!!s.weekly_checkup}"`)}</div>
        <div class="row"><div class="row-main"><span class="row-title">Weekly restart reminder</span><span class="row-note">A gentle reminder if it's been more than 7 days since a restart.</span></div>
          ${sw(!!s.restart_reminder, "toggleSetting", "Weekly restart reminder", `data-key="restart_reminder" data-on="${!!s.restart_reminder}"`)}</div>
      </section>
      <p class="small">Grandchild ${esc(shell.version)}. Free and open source.</p>
    </div>`;
  },
};

function calendar(bootMs, nowMs) {
  const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const today = day(new Date(nowMs));
  const boot = day(new Date(bootMs));
  const monday = (d) => { const x = new Date(d); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
  const weeksBack = Math.round((monday(today) - monday(boot)) / (7 * 864e5));
  const weeks = Math.max(4, Math.min(6, weeksBack + 1));
  const start = monday(today); start.setDate(start.getDate() - (weeks - 1) * 7);
  const cells = [];
  for (let i = 0; i < weeks * 7; i++) {
    const d = new Date(start); d.setDate(start.getDate() + i);
    const t = d.getTime();
    let cls = "", tag = "";
    if (t === boot.getTime()) { cls = "restart"; tag = "Restarted"; }
    else if (t > boot.getTime() && t <= today.getTime()) cls = "running";
    else if (t > today.getTime()) cls = "future";
    if (t === today.getTime()) { cls += " today"; tag = tag || "Today"; }
    const n = d.getDate() === 1 ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : d.getDate();
    cells.push(`<div class="day ${cls}"><span class="n">${n}</span><span class="t">${tag}</span></div>`);
  }
  const end = new Date(start); end.setDate(start.getDate() + weeks * 7 - 1);
  const month = (d) => d.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  const title = month(start) === month(end) ? month(start) : `${start.toLocaleDateString("en-GB", { month: "long" })} and ${month(end)}`;
  const older = boot < start ? `<p class="small">The last restart was before this calendar starts, on ${boot.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}.</p>` : "";
  const label = `Calendar. Last restarted on ${boot.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}. Today is ${today.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}.`;
  return `<div role="img" aria-label="${esc(label)}" class="stack" style="gap:10px"><span class="row-title" style="font-size:.94rem">${esc(title)}</span>
    <div class="calendar">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<span class="dow">${d}</span>`).join("")}${cells.join("")}</div>${older}</div>`;
}

// ---------------------------------------------------------------- actions
const HANDLERS = {
  refresh: () => render(current, true),
  fixEasy: async () => {
    const r = await call("fix_easy_things");
    toast(r.message, r.can_undo ? () => act("undo_easy_fix") : null);
    render(current, false);
  },
  closeApp: (el) => act("close_app", [el.dataset.key]),
  reopen: (el) => act("reopen_app", [el.dataset.key]),
  emptyBin: async () => {
    if (await confirmDialog("Empty the Recycle Bin?", "Everything in it will be permanently deleted. This can't be undone.", "Empty Recycle Bin")) act("empty_recycle_bin");
  },
  clearTemp: () => act("clear_temp"),
  openFolder: (el) => act("open_folder", [el.dataset.which]),
  toggleStartup: (el) => {
    const on = el.dataset.on !== "true";
    act("set_startup", [el.dataset.id, on]);
  },
  applyStartup: () => act("apply_startup_recommendations", [], { undo: () => act("restore_startup") }),
  restoreStartup: () => act("restore_startup"),
  restartNow: async () => {
    if (await confirmDialog("Restart now?", "Your computer will restart in one minute. Save any open work first. You can cancel if you change your mind.", "Restart in 1 minute")) act("restart_now");
  },
  restartTonight: () => act("restart_tonight"),
  cancelRestart: () => act("cancel_restart"),
  saver: () => act("set_battery_saver", [30]),
  brightness: () => act("set_brightness", [70]),
  textScale: (el) => act("set_text_scale", [Number(el.dataset.value)]),
  pointer: (el) => act("set_pointer_size", [el.dataset.value]),
  tips: (el) => act("set_tips", [el.dataset.on !== "true"]),
  openSetting: (el) => act("open_windows_setting", [el.dataset.name]),
  testSound: () => act("play_test_sound"),
  toggleSetting: (el) => act("set_setting", [el.dataset.key, el.dataset.on !== "true"]),
  theme: async (el) => { const r = await call("set_setting", "theme", el.dataset.value); applyShell(r.shell); render(current, false); },
  textSize: async (el) => { const r = await call("set_setting", "text_size", el.dataset.value); applyShell(r.shell); render(current, false); },
};

// ---------------------------------------------------------------- start
async function start() {
  if (!window.GRANDCHILD_HTTP) await waitForPywebview(5000);
  applyShell(await call("get_shell"));
  const wanted = (location.hash || "").slice(1);
  go(VIEWS[wanted] ? wanted : "overview");
  window.addEventListener("hashchange", () => {
    const page = location.hash.slice(1);
    if (VIEWS[page] && page !== current) go(page);
  });
  // Follow Windows if it switches between light and dark while the app is open.
  try {
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", async () => {
      if (shell.theme === "system") { applyShell(await call("get_shell")); render(current, false); }
    });
  } catch (e) {}
}

start();
