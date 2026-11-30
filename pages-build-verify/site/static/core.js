"use strict";
const $ = (q, root = document) => root.querySelector(q);
const $$ = (q, root = document) => [...root.querySelectorAll(q)];
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
function local(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem("atlas-" + key)) ?? fallback;
  } catch {
    return fallback;
  }
}
function saveLocal(key, value) {
  localStorage.setItem("atlas-" + key, JSON.stringify(value));
}
const S = {
  market: null,
  issues: [],
  route: "overview",
  id: "",
  tab: "Overview",
  filter: "All",
  board: "All",
  query: "",
  sort: "Market status",
  page: 1,
  period: 7,
  filterOpen: false,
  watch: [],
  portable: false,
  sourceStatus: null,
  calSaved: false,
  notes: {},
  library: [],
  doc: null,
  docPage: 1,
  docTopic: "All",
  docQuery: "",
  calMonth: null,
  compare: [],
  activeToken: 0,
  tech: {},
  news: {},
  eventRead: local("eventRead", ""),
};
const navGroups = [
  [
    "Workspace",
    [
      ["overview", "Market overview", "layout-dashboard"],
      ["explorer", "IPO explorer", "compass"],
      ["calendar", "IPO calendar", "calendar-days"],
      ["watchlist", "Watchlist", "bookmark"],
    ],
  ],
  [
    "Research tools",
    [
      ["documents", "Document lab", "file-scan"],
      ["gmp", "GMP tracker", "activity"],
      ["compare", "Compare IPOs", "columns-3"],
      ["archive", "IPO archive", "archive"],
    ],
  ],
];
const titles = Object.fromEntries(
  navGroups.flatMap((g) => g[1].map((n) => [n[0], n[1]])),
);
const fmt = (v, d = 2) =>
  v == null || !Number.isFinite(Number(v))
    ? "—"
    : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d });
const rs = (v) => (v == null ? "—" : "₹" + fmt(v));
const pct = (v) => (v == null ? "—" : (v > 0 ? "+" : "") + fmt(v) + "%");
const premium = (r) =>
  r.gmp != null && r.price ? (100 * r.gmp) / r.price : null;
const amount = (v) => (v == null ? "—" : rs(v) + " Cr");
const ico = (name, cls = "") =>
  `<i data-lucide="${esc(name)}" class="${esc(cls)}" aria-hidden="true"></i>`;
const unit = (r) => (r.board === "Mainboard" ? "Mainboard" : r.board);
const band = (r) =>
  r.low && r.price && r.low !== r.price
    ? rs(r.low) + "–" + rs(r.price)
    : rs(r.price);
const find = (id) => S.issues.find((r) => r.id === id);
const dateOf = (d) => new Date(d.length === 10 ? d + "T12:00:00+05:30" : d);
const dateFmt = (s, year = false) =>
  s
    ? dateOf(s).toLocaleDateString("en-GB", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        ...(year ? { year: "numeric" } : {}),
      })
    : "—";
const iso = (d) => new Date(d).toISOString().slice(0, 10);
const dateKey = () => currentDay();
function external(url, label, cls = "source-link") {
  try {
    const u = new URL(url);
    if (!["https:", "http:"].includes(u.protocol)) return "";
    return `<a class="${cls}" href="${esc(u.href)}" target="_blank" rel="noopener noreferrer">${esc(label)} ${ico("arrow-up-right")}</a>`;
  } catch {
    return "";
  }
}
const button = (action, label, icon = "", cls = "btn", data = "") =>
  `<button class="${cls}" data-action="${action}" ${data}>${icon ? ico(icon) : ""}${esc(label)}</button>`;
const empty = (title, desc, icon = "inbox", action = "") =>
  `<div class="empty">${ico(icon)}<h3>${esc(title)}</h3><p>${esc(desc)}</p>${action}</div>`;
const sourceLine = (r) =>
  `<p class="source-note">Source · ${external(r.source, r.provider)}${r.researchAt ? " · Retrieved " + dateFmt(r.researchAt, true) : ""}</p>`;
const badge = (r) =>
  `<span class="badge ${r.status.toLowerCase()}">${esc(r.unconfirmed ? "Last reported " + r.status.toLowerCase() : r.status)}</span>`;
const head = (title, desc = "", right = "", cls = "") =>
  `<div class="head-row ${cls}"><div><h1>${esc(title)}</h1>${desc ? `<p>${esc(desc)}</p>` : ""}</div>${right}</div>`;
const dateBtn = () =>
  `<a class="date-btn" href="#calendar">${ico("calendar-days")}${dateFmt(currentDay(), true)}</a>`;
const icons = () => window.lucide?.createIcons();
const stamps = {
  1810: ["utensils", "#ece4d9", "#85603f"],
  2316: ["cpu", "#e3edf6", "#496f9c"],
  2232: ["settings-2", "#e3e8f7", "#52669c"],
  2340: ["flower-2", "#f8e5ed", "#ab5e80"],
  2290: ["circle-dot", "#e2eadf", "#597450"],
  2247: ["package", "#eae8f7", "#756897"],
  2384: ["leaf", "#e5eedb", "#758957"],
  2029: ["heart-pulse", "#dcefeb", "#458779"],
  2401: ["mountain", "#e4e9e5", "#4d6252"],
  "swiggy-ipo": ["bike", "#fff0e1", "#d97c29"],
  "hyundai-motor-ipo": ["car-front", "#e5edf6", "#46688d"],
};
function mark(r) {
  const n = [...r.id].reduce((s, c) => s + c.charCodeAt(0), 0) % 4;
  const fallback = [
    ["building-2", "#e4eaf2", "#5a758a"],
    ["layers-3", "#ece6f0", "#7b6387"],
    ["hexagon", "#e6efe4", "#61825a"],
    ["box", "#f4ebdb", "#8d754a"],
  ][n];
  const [symbol, tint, tone] = stamps[r.id] || fallback;
  return `<span class="company-mark" style="--tint:${tint};--tone:${tone}">${ico(symbol)}</span>`;
}
function nav() {
  const active =
    S.route === "issue"
      ? "explorer"
      : S.route === "reader"
        ? "documents"
        : S.route;
  $("#navigation").innerHTML = navGroups
    .map(
      ([title, links]) =>
        `<div class="nav-label">${title.toUpperCase()}</div>${links.map(([id, label, icon]) => `<a class="nav-item ${active === id ? "active" : ""}" ${active === id ? 'aria-current="page"' : ""} href="#${id}">${ico(icon)}<span>${label}</span>${id === "watchlist" && S.watch.length ? `<span class="nav-count">${S.watch.length}</span>` : ""}</a>`).join("")}`,
    )
    .join("");
  $("#breadcrumb").textContent =
    S.route === "issue"
      ? "Company research"
      : S.route === "reader"
        ? "Document reader"
        : S.route === "overview"
          ? "Overview"
          : titles[S.route] || "Overview";
  document.title = "IPO Atlas · " + $("#breadcrumb").textContent;
  const indicator = sourceStatus();
  $(".source-state").dataset.state = indicator.tone;
  $(".source-state strong").textContent = indicator.label;
  $("#snapshot-side").textContent = stampIST(S.market.asOf);
  $(".source-state").title = "Market snapshot · " + stampIST(S.market.asOf);
  $(".bell b").hidden = S.eventRead === dateKey();
}
function toast(message) {
  let t = $("#toast");
  t.textContent = message;
  t.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("show"), 3300);
}
function modal(title, html) {
  const d = $("#dialog");
  $("#dialogContent").innerHTML =
    `<div class="dialog-head"><h2>${esc(title)}</h2><button class="icon-button" data-action="close" aria-label="Close dialog">${ico("x")}</button></div><div class="dialog-body">${html}</div>`;
  if (!d.open) d.showModal();
  d.setAttribute("aria-label", title);
  icons();
}
function closeModal() {
  if ($("#dialog").open) $("#dialog").close();
}
async function api(url, options) {
  if (globalThis.AtlasPublic) return AtlasPublic.request(url, options);
  options = { ...options, headers: { ...options?.headers } };
  if (options.method && options.method !== "GET")
    options.headers["X-IPO-Atlas"] = "1";
  if (Object.hasOwn(options, "json")) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.json);
    delete options.json;
  }
  const res = await fetch(url, options);
  if (res.status === 204) return null;
  if (!res.headers.get("Content-Type")?.includes("application/json"))
    throw new Error(
      "The service could not finish this request. Try again shortly.",
    );
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Unable to load this resource.");
  return data;
}
async function busy(btn, work) {
  const old = btn?.innerHTML;
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Working…';
  }
  try {
    return await work();
  } catch (e) {
    toast(e.message);
    if (btn?.isConnected) {
      const host =
        btn.closest(".dialog-body,.pad,.tracker") || btn.parentElement;
      if (host) {
        host.querySelector(".request-error")?.remove();
        host.insertAdjacentHTML(
          "beforeend",
          `<p role="alert" class="notice danger space-top request-error">${esc(e.message)}</p>`,
        );
      }
    }
  } finally {
    if (btn?.isConnected) {
      btn.disabled = false;
      btn.innerHTML = old;
      icons();
    }
  }
}
function saveButton(r) {
  const saved = S.watch.includes(r.id);
  return `<button class="save-button ${saved ? "saved" : ""}" data-action="save" data-id="${esc(r.id)}" aria-label="${saved ? "Remove from" : "Add to"} watchlist: ${esc(r.name)}" aria-pressed="${saved}">${ico("bookmark")}</button>`;
}
function metric(label, val) {
  return `<div class="metric-box"><small>${esc(label)}</small><strong>${esc(val)}</strong></div>`;
}
function tabButtons(tabs, current, action) {
  return tabs
    .map(
      (t) =>
        `<button data-action="${action}" data-value="${esc(t)}" class="${t === current ? "selected" : ""}" aria-pressed="${t === current}">${esc(t)}</button>`,
    )
    .join("");
}
function dataTable(rows) {
  if (!rows?.length)
    return '<p class="desc">No figures published in this source.</p>';
  return `<div class="table-wrap"><table class="data-table"><thead><tr>${rows[0].map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows
    .slice(1)
    .filter((r) => r.length > 1)
    .map(
      (r) => `<tr>${r.map((v) => `<td>${esc(v ?? "—")}</td>`).join("")}</tr>`,
    )
    .join("")}</tbody></table></div>`;
}
let chartSerial = 0;
function linePath(pts) {
  return pts
    .map(([x, y], i) =>
      i
        ? `L${x.toFixed(2)},${y.toFixed(2)}`
        : `M${x.toFixed(2)},${y.toFixed(2)}`,
    )
    .join(" ");
}
function spark(values, color) {
  if (!values.length) return "";
  const lo = Math.min(...values),
    hi = Math.max(...values),
    n = values.length;
  const points = values.map((v, i) => [
    (i * 80) / Math.max(1, n - 1) + 1,
    32 - ((v - lo) / (hi - lo || 1)) * 25,
  ]);
  const d = linePath(points);
  const id = "s" + ++chartSerial;
  return `<svg class="spark" viewBox="0 0 82 38" aria-hidden="true"><defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".2"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${d} L81,38 L1,38 Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}
const palette = ["#438963", "#9a84c2", "#e3a258", "#5f91b2"];
function chart(
  series,
  {
    days = 0,
    unit = "₹",
    legend = true,
    height = 145,
    width = 430,
    compact = false,
  } = {},
) {
  series = series.filter((s) => s.data?.length);
  if (!series.length)
    return empty(
      "No price history",
      "A reported series will appear here.",
      "activity",
    );
  let dates = [
    ...new Set(series.flatMap((s) => s.data.map((p) => p.date))),
  ].sort();
  if (days) {
    const cutoff = new Date(dates.at(-1) + "T12:00:00Z");
    cutoff.setUTCDate(cutoff.getUTCDate() - days + 1);
    dates = dates.filter((d) => d >= iso(cutoff));
  }
  const pos = new Map(dates.map((d, i) => [d, i]));
  const visible = series.flatMap((s) =>
    s.data.filter((p) => pos.has(p.date)).map((p) => p.value),
  );
  const rawMax = Math.max(...visible, 1),
    rawMin = Math.min(...visible, 0);
  const pow = 10 ** Math.floor(Math.log10((rawMax - rawMin) / 3 || 1)),
    step = Math.ceil((rawMax - rawMin) / 3 / pow) * pow;
  const hi = Math.ceil(rawMax / step) * step,
    lo = Math.floor(rawMin / step) * step;
  const left = compact ? 2 : 35,
    right = compact ? 2 : 12,
    top = 9,
    bottom = compact ? 4 : 23,
    w = width - left - right,
    h = height - top - bottom;
  const x = (i) =>
    left + (dates.length === 1 ? w / 2 : (i * w) / (dates.length - 1));
  const y = (v) => top + h - ((v - lo) / (hi - lo || 1)) * h;
  const id = "chart" + ++chartSerial;
  let grid = "",
    paths = "",
    dots = "";
  if (!compact) {
    for (let v = lo; v <= hi + step / 100; v += step) {
      grid += `<line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}" stroke="#e0e6df" stroke-dasharray="3 4"/><text class="chart-label" x="${left - 8}" y="${y(v) + 3}" text-anchor="end">${unit === "₹" ? "₹" : ""}${fmt(v)}${unit === "%" ? "%" : ""}</text>`;
    }
    const labels = [
      ...new Set(
        Array.from({ length: Math.min(5, dates.length) }, (_, i) =>
          Math.round(
            (i * (dates.length - 1)) / (Math.min(5, dates.length) - 1 || 1),
          ),
        ),
      ),
    ];
    for (const i of labels) {
      grid += `<text class="chart-label" x="${x(i)}" y="${height - 3}" text-anchor="${i === 0 ? "start" : i === dates.length - 1 ? "end" : "middle"}">${dateFmt(dates[i])}</text>`;
    }
  }
  series.forEach((s, i) => {
    const c = s.color || palette[i % palette.length],
      ps = s.data.filter((p) => pos.has(p.date));
    if (!ps.length) return;
    const pts = ps.map((p) => [x(pos.get(p.date)), y(p.value)]);
    const d = linePath(pts);
    if (i === 0)
      paths += `<path d="${d} L${pts.at(-1)[0]},${y(lo)} L${pts[0][0]},${y(lo)} Z" fill="url(#${id})"/>`;
    paths += `<path d="${d}" fill="none" stroke="${c}" stroke-width="${compact ? 2 : 2.3}" stroke-linejoin="round" stroke-linecap="round"/>`;
    if (!compact) {
      pts.forEach(([cx, cy], n) => {
        dots += `<circle cx="${cx}" cy="${cy}" r="${n === pts.length - 1 ? 3.4 : 2}" fill="${c}" stroke="white" stroke-width="1"/>`;
      });
    }
  });
  const hit = compact
    ? ""
    : dates
        .map((d, i) => {
          const tooltip =
            dateFmt(d) +
            "\n" +
            series
              .map((s) => {
                const p = s.data.find((p) => p.date === d);
                return p
                  ? s.name +
                      "  " +
                      (unit === "₹" ? rs(p.value) : fmt(p.value) + unit)
                  : "";
              })
              .filter(Boolean)
              .join("\n");
          const localWidth = w / Math.max(1, dates.length - 1);
          return `<rect x="${Math.max(left, x(i) - localWidth / 2)}" y="${top}" width="${Math.min(localWidth, width - right - Math.max(left, x(i) - localWidth / 2))}" height="${h}" fill="transparent" data-tip="${esc(tooltip)}"><title>${esc(tooltip)}</title></rect>`;
        })
        .join("");
  return `<div class="chart-host"><svg role="img" aria-label="${esc(series.map((s) => s.name).join(", ") + " history from " + dateFmt(dates[0]) + " to " + dateFmt(dates.at(-1)))}" class="chart-svg" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${series[0].color || palette[0]}" stop-opacity=".14"/><stop offset="1" stop-color="${series[0].color || palette[0]}" stop-opacity=".01"/></linearGradient></defs>${grid}${paths}${dots}${hit}</svg>${legend ? `<div class="legend">${series.map((s, i) => `<span><i style="background:${s.color || palette[i % 4]}"></i>${esc(s.name)}</span>`).join("")}</div>` : ""}</div>`;
}
