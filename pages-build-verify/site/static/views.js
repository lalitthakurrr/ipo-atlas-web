"use strict";
function orderRows(rows) {
  const rank = { Open: 0, Upcoming: 1, Closed: 2, Listed: 3 };
  return [...rows].sort((a, b) => {
    if (S.sort === "Largest issue") return (b.size ?? -1) - (a.size ?? -1);
    if (S.sort === "Highest GMP %")
      return (premium(b) ?? -Infinity) - (premium(a) ?? -Infinity);
    if (S.sort === "Listing gain")
      return (b.gain ?? -Infinity) - (a.gain ?? -Infinity);
    if (S.sort === "Company A–Z") return a.name.localeCompare(b.name);
    return (
      rank[a.status] - rank[b.status] ||
      (a.status === "Listed"
        ? (b.listing || "").localeCompare(a.listing || "")
        : a.status === "Open"
          ? (a.close || "").localeCompare(b.close || "")
          : (a.open || "").localeCompare(b.open || "")) ||
      Number(b.board === "Mainboard") - Number(a.board === "Mainboard")
    );
  });
}
function filteredRows() {
  let arr =
    S.route === "watchlist"
      ? S.issues.filter((r) => S.watch.includes(r.id))
      : S.route === "archive"
        ? S.issues.filter((r) => r.status === "Listed")
        : S.issues;
  return orderRows(
    arr.filter(
      (r) =>
        (S.filter === "All" || r.status === S.filter) &&
        (S.board === "All" ||
          (S.board === "SME"
            ? r.board.includes("SME")
            : r.board === S.board)) &&
        `${r.name} ${r.sector || ""} ${r.symbol || ""}`
          .toLowerCase()
          .includes(S.query.toLowerCase()),
    ),
  );
}
function marketTable(rows, archive = false) {
  return `<div class="table-wrap"><table class="market-table"><thead><tr><th>Company</th><th>${archive ? "Listed on" : "Status"}</th><th>Issue size</th><th>${archive ? "Issue price" : "Price band"}</th><th>${archive ? "Listing gain" : "GMP"}</th><th>${archive ? "Subscription" : "Issue dates"}</th><th aria-label="Watchlist"></th></tr></thead><tbody>${rows.map((r) => `<tr data-row="${esc(r.id)}"><td><a class="issuer" href="#issue/${esc(r.id)}">${mark(r)}<span><strong>${esc(r.name)}</strong><small>${esc(unit(r))}</small></span></a></td><td>${archive ? dateFmt(r.listing, true) : badge(r)}</td><td>${amount(r.size)}</td><td>${archive ? rs(r.price) : band(r)}</td><td class="gmp-cell ${((archive ? r.gain : r.gmp) ?? 0) < 0 ? "negative" : ((archive ? r.gain : r.gmp) ?? 0) > 0 ? "positive" : ""}"><b>${archive ? pct(r.gain) : (S.sourceStatus?.sourceMode === "public-filings" && r.gmp == null && ["Open","Upcoming"].includes(r.status) ? '<a href="#gmp" class="text-link">Quotes</a>' : rs(r.gmp))}</b>${archive || premium(r) == null ? "" : `<small>${pct(premium(r))}</small>`}</td><td>${archive ? (r.subscription == null ? "—" : fmt(r.subscription) + "×") : `${dateFmt(r.open)} – ${dateFmt(r.close)}`}</td><td>${saveButton(r)}</td></tr>`).join("")}</tbody></table></div>`;
}
function options(values, selected) {
  return values
    .map(
      (v) =>
        `<option ${v === selected ? "selected" : ""} value="${esc(v)}">${esc(v)}</option>`,
    )
    .join("");
}
function tracker() {
  const home = S.route === "overview",
    archive = S.route === "archive",
    watch = S.route === "watchlist",
    rows = filteredRows(),
    per = home ? 5 : 12;
  S.page = Math.max(1, Math.min(S.page, Math.ceil(rows.length / per)));
  const slice = rows.slice((S.page - 1) * per, S.page * per);
  const label = home
    ? "IPO radar"
    : archive
      ? "Past listings"
      : watch
        ? "Saved companies"
        : "All public issues";
  return `<section class="panel tracker" id="tracker"><div class="section-head"><div><h2>${label}</h2>${home ? "<p>Open, upcoming, and recently listed issues.</p>" : ""}</div>${home ? `<a class="text-link" href="#explorer">Explore all ${ico("arrow-up-right")}</a>` : `${button("export", "Export CSV", "download", "small-btn")}`}</div><div class="toolbar">${archive ? `<span class="desc">${rows.length} listings in coverage</span>` : `<div class="filter-tabs">${tabButtons(["All", "Open", "Upcoming", "Closed", "Listed"], S.filter, "filter")}</div>`}${button("filters", S.board !== "All" ? "Filters · 1" : "Filters", "sliders-horizontal", "small-btn")}</div>${!home || S.filterOpen ? `<div class="filter-bar"><label class="input-icon">${ico("search")}<input id="tableQuery" class="input" placeholder="Search companies" value="${esc(S.query)}" aria-label="Search companies"></label><label>Board <select class="select" id="board">${options(["All", "Mainboard", "SME"], S.board)}</select></label><label>Sort <select class="select" id="sort">${options(["Market status", "Largest issue", "Highest GMP %", "Listing gain", "Company A–Z"], S.sort)}</select></label></div>` : ""}${slice.length ? marketTable(slice, archive) : empty(watch && !S.watch.length ? "Your watchlist is empty" : "No matching IPOs", watch && !S.watch.length ? "Save a company using the bookmark beside its name." : "Try another company name or filter.", "bookmark", watch && !S.watch.length ? '<a class="btn" href="#explorer">Explore IPOs</a>' : button("clearFilters", "Clear filters"))}<div class="table-foot"><span>${rows.length ? `${(S.page - 1) * per + 1}–${Math.min(S.page * per, rows.length)} of ${rows.length} IPOs` : "0 IPOs"} · ${archive ? "Historical issue data" : "Amounts in INR"}</span><div class="row"><button class="icon-button" data-action="page" data-delta="-1" ${S.page === 1 ? "disabled" : ""} aria-label="Previous IPOs">${ico("chevron-left")}</button><button class="icon-button" data-action="page" data-delta="1" ${S.page * per >= rows.length ? "disabled" : ""} aria-label="Next IPOs">${ico("chevron-right")}</button></div></div></section>`;
}
function pulseSeries() {
  const active = S.issues.filter(
    (r) => ["Open", "Upcoming"].includes(r.status) && r.history.length > 1,
  );
  const preferred = ["2290", "2232", "1810"]
    .map((id) => active.find((r) => r.id === id))
    .filter(Boolean);
  return [...preferred, ...active.filter((r) => !preferred.includes(r))]
    .slice(0, 3)
    .map((r, i) => ({
      name: r.name
        .replace(" Engineering", "")
        .replace(" F&B Holdings", "")
        .replace(" Rubber", ""),
      data: r.history,
      color: palette[i],
    }));
}
function pulse() {
  return `<section class="panel pulse" id="pulse"><div class="section-head"><div><h2>GMP pulse</h2><p>Unofficial grey market premiums</p></div><div class="period">${tabButtons(["7D", "14D"], S.period + "D", "period")}</div></div>${chart(pulseSeries(), { days: S.period, height: 143 })}</section>`;
}
function overview() {
  const rows = S.issues,
    open = rows.filter((r) => r.status === "Open" && !r.unconfirmed),
    next = rows.filter((r) => r.status === "Upcoming" && !r.unconfirmed),
    listed = rows
      .filter((r) => r.status === "Listed" && r.gain != null)
      .sort((a, b) => (a.listing || "").localeCompare(b.listing || ""));
  const avg = listed.length
    ? listed.reduce((s, r) => s + r.gain, 0) / listed.length
    : null;
  const dates = Array.from({ length: 12 }, (_, i) =>
    iso(
      new Date(
        new Date(dateKey() + "T12:00:00Z").getTime() + (i - 11) * 86400000,
      ),
    ),
  );
  const stats = [
    [
      "radio",
      "Open IPOs",
      fmt(open.length),
      "Accepting bids",
      dates.map((d) => rows.filter((r) => r.open <= d && r.close >= d).length),
      "#3c8a60",
      "#e4f2e7",
    ],
    [
      "calendar-clock",
      "Upcoming IPOs",
      fmt(next.length),
      "On the calendar",
      dates.map(
        (d) =>
          rows.filter(
            (r) =>
              r.open > d &&
              r.open <= iso(new Date(new Date(d).getTime() + 7 * 864e5)),
          ).length,
      ),
      "#8972b1",
      "#f0eafa",
    ],
    [
      "trending-up",
      "Avg. listing gain",
      pct(avg),
      `Across ${listed.length} listings`,
      listed
        .map(
          (_, i) =>
            listed.slice(0, i + 1).reduce((a, r) => a + r.gain, 0) / (i + 1),
        )
        .slice(-12),
      "#b58b3c",
      "#fbf1da",
    ],
    [
      "layers-3",
      "IPOs tracked",
      fmt(rows.length),
      "Mainboard & SME",
      dates.map((d) => rows.filter((r) => r.open <= d).length),
      "#5a86a1",
      "#e4eef5",
    ],
  ];
  const f = open.find((r) => r.id === "1810") || open[0] || next[0] || rows[0];
  return (
    head(
      "Market overview",
      "A research dashboard for India’s IPO market.",
      dateBtn(),
      "overview-head",
    ) +
    freshness() +
    `<div class="stats">${stats.map(([icon, title, val, detail, trend, tone, tint]) => `<article class="stat" style="--tone:${tone};--tint:${tint}"><div class="stat-top"><span class="stat-icon">${ico(icon)}</span>${title}</div><div class="stat-value">${val}</div><div class="stat-foot">${detail}</div>${spark(trend, tone)}</article>`).join("")}</div><div class="feature-grid"><article class="spotlight"><span class="feature-tag">${ico("scan-line")} IPO spotlight</span><h2>${esc(f.name)}</h2><div class="feature-meta"><span>${esc(f.sector || f.board)}</span><span class="dot"></span><span class="feature-status">${esc(f.status === "Open" ? "Open for bids" : f.status)}</span></div><div class="feature-numbers"><div><small>Price band</small><strong>${band(f)}</strong></div><div><small>Issue size</small><strong>${amount(f.size)}</strong></div></div><a class="btn mint" href="#issue/${esc(f.id)}">View research ${ico("arrow-up-right")}</a></article>${pulse()}</div>${tracker()}${marketBrief()}`
  );
}
function listingView() {
  const desc = {
    explorer:
      "Find and compare Indian public issues by status, size, and premium.",
    archive: "Review past offerings, demand, and listing-day performance.",
    watchlist: "Follow the companies you have saved for further research.",
  };
  return head(titles[S.route], desc[S.route], dateBtn()) + tracker();
}
function calendarEvents() {
  return S.issues
    .flatMap((r) =>
      [
        ["open", "Opens"],
        ["close", "Closes"],
        ["allot", "Allotment"],
        ["listing", "Listing"],
      ]
        .filter(([k]) => r[k] && !(r.scheduleNotice && ["open","close"].includes(k)))
        .map(([key, label]) => ({
          id: r.id,
          name: r.name,
          date: r[key],
          kind: key,
          label,
        })),
    )
    .sort(
      (a, b) => a.date.localeCompare(b.date) || a.name.localeCompare(b.name),
    );
}
function eventsList(items) {
  return items
    .map(
      (e) =>
        `<a class="link-row" href="#issue/${esc(e.id)}"><span class="mini-icon" style="--tint:#eef4e9;--tone:#53764e">${ico(e.kind === "listing" ? "bell-ring" : "calendar-days")}</span><div><strong>${esc(e.name)}</strong><small>${esc(e.label)} · ${dateFmt(e.date, true)}</small></div>${ico("chevron-right", "push")}</a>`,
    )
    .join("");
}
function calendarView() {
  const base = S.calMonth || dateKey().slice(0, 7),
    date = new Date(base + "-01T12:00:00Z"),
    y = date.getUTCFullYear(),
    m = date.getUTCMonth(),
    first = (date.getUTCDay() + 6) % 7,
    days = new Date(Date.UTC(y, m + 1, 0)).getUTCDate(),
    events = calendarEvents().filter(
      (e) => !S.calSaved || S.watch.includes(e.id),
    );
  const total = Math.ceil((first + days) / 7) * 7;
  return (
    head(
      "IPO calendar",
      S.sourceStatus?.sourceMode === "public-filings" ? "Filed bid windows and verified listings. Download this month’s dates for your calendar." : "Track issue openings, deadlines, allotments, and listing dates.",
      `<div class="actions"><button class="btn" data-action="calScope" aria-pressed="${S.calSaved}">${ico("bookmark")}${S.calSaved ? "Watchlist only" : "All companies"}</button>${button("exportCalendar", "Export month", "calendar-arrow-down", "btn primary")}</div>`,
    ) +
    `<section class="panel"><div class="section-head calendar-controls"><h2>${date.toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</h2><div class="row">${button("calToday", "Today", "", "small-btn")}<button class="icon-button" data-action="month" data-delta="-1" aria-label="Previous month">${ico("chevron-left")}</button><button class="icon-button" data-action="month" data-delta="1" aria-label="Next month">${ico("chevron-right")}</button></div></div><div class="calendar-outer"><div class="calendar-grid">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<div class="day-head">${d}</div>`).join("")}${Array.from(
      { length: total },
      (_, i) => {
        const day = new Date(Date.UTC(y, m, i - first + 1, 12)),
          d = iso(day),
          items = events.filter((e) => e.date === d);
        return `<div class="cal-day ${day.getUTCMonth() !== m ? "out" : ""} ${d === dateKey() ? "today" : ""}"><strong>${day.getUTCDate()}</strong>${items
          .slice(0, 2)
          .map(
            (e) =>
              `<a class="cal-event ${e.kind === "listing" ? "list" : e.kind}" href="#issue/${esc(e.id)}" title="${esc(e.name + " · " + e.label)}">${esc(e.name)} · ${e.label}</a>`,
          )
          .join(
            "",
          )}${items.length > 2 ? button("calDay", "+" + (items.length - 2) + " more", "", "cal-event", `data-date="${d}"`) : ""}</div>`;
      },
    ).join(
      "",
    )}</div></div><div class="cal-agenda">${eventsList(events.filter((e) => e.date.startsWith(base))) || empty("No scheduled events", "Choose another month or change the watchlist filter.", "calendar-days")}</div></section><p class="source-note">Dates follow the latest captured issue schedule and may change before listing.</p>`
  );
}
function gmpView() {
  const monitored = orderRows(
    S.issues.filter(
      (r) => r.status !== "Listed" && (r.gmp != null || r.history.length > 1),
    ),
  );
  return (
    head(
      "GMP tracker",
      "Follow reported grey market premiums and compare their movement.",
      dateBtn(),
    ) +
    `<div class="notice block-space">GMP is an unofficial dealer indication. Premium percentages use the upper issue price and can change before listing.</div><div class="gmp-grid">${monitored.map((r) => `<a class="panel quote-card" href="#issue/${r.id}/Market"><div class="section-head">${mark(r)}${badge(r)}</div><h3 class="space-top">${esc(r.name)}</h3><b class="quote-value">${rs(r.gmp)} <small class="${premium(r) < 0 ? "negative" : "positive"}">${pct(premium(r))}</small></b><small class="muted">Reported premium per share</small>${chart([{ name: r.name, data: r.history }], { height: 70, legend: false, compact: true })}<small class="subline">${esc(r.provider)} · ${esc(r.updated || dateFmt(S.market.asOf))}</small></a>`).join("")}</div>`
  );
}
function issueSelect(value, attrs = "") {
  return `<select class="select" ${attrs}>${[...S.issues]
    .sort((a, b) => a.name.localeCompare(b.name))
    .map(
      (r) =>
        `<option value="${esc(r.id)}" ${r.id === value ? "selected" : ""}>${esc(r.name)}</option>`,
    )
    .join("")}</select>`;
}
function lastAnnual(r, label) {
  const table = r.financials || [];
  const period = financialPeriods(table[0], true)[0];
  if (period === undefined) return null;
  if (!label) return table[0][period];
  const row = table.find((cells) => label.test(cells[0]));
  return row ? numeric(row[period]) : null;
}
function compareView() {
  if (S.compare.length < 2)
    S.compare = orderRows(S.issues)
      .slice(0, 2)
      .map((r) => r.id);
  const rows = S.compare.map(find).filter(Boolean);
  const fields = [
    ["Status", (r) => r.status],
    ["Board", (r) => r.board],
    ["Price band", band],
    ["Issue size", (r) => amount(r.size)],
    ["Fresh issue", (r) => amount(r.fresh)],
    ["Offer for sale", (r) => amount(r.ofs)],
    ["Annual figures as of", (r) => lastAnnual(r) || "—"],
    ["Annual total income", (r) => amount(lastAnnual(r, /^Total Income$/i))],
    ["Annual revenue", (r) => amount(lastAnnual(r, /^Revenue$/i))],
    [
      "Annual profit after tax",
      (r) => amount(lastAnnual(r, /^(Profit|Profit After Tax)$/i)),
    ],
    [
      "Pre-IPO P/E",
      (r) =>
        (r.valuation || []).find((row) => row[0] === "P/E (x)")?.[1] || "—",
    ],
    ["Shares per lot", (r) => fmt(r.lot)],
    [
      "Minimum bid at cap",
      (r) =>
        r.minLots && r.lot && r.price ? rs(r.minLots * r.lot * r.price) : "—",
    ],
    [
      "Subscription",
      (r) => (r.subscription == null ? "—" : fmt(r.subscription) + "×"),
    ],
    ["Reported GMP", (r) => rs(r.gmp)],
    ["GMP / issue price", (r) => pct(premium(r))],
    ["Listing gain", (r) => pct(r.gain)],
    ["Listing price", (r) => rs(r.listingPrice)],
    ["Closes", (r) => dateFmt(r.close, true)],
    ["Listing date", (r) => dateFmt(r.listing, true)],
  ];
  return (
    head(
      "Compare IPOs",
      "Review offer terms and valuation inputs side by side.",
      S.compare.length < Math.min(3, S.issues.length)
        ? button("addCompare", "Add a company", "plus")
        : "",
    ) +
    `<section class="panel pad"><div class="compare-selects">${rows.map((r, i) => `<label class="field">Company ${i + 1}${issueSelect(r.id, `data-compare="${i}"`)}</label>`).join("")}${S.compare.length > 2 ? button("removeCompare", "Remove third", "", "small-btn") : ""}</div>${dataTable([["Metric", ...rows.map((r) => r.name)], ...fields.map(([name, fn]) => [name, ...rows.map(fn)])])}<div class="actions space-top">${rows.map((r) => `<a class="btn" href="#issue/${r.id}">${esc(r.name)} ${ico("arrow-up-right")}</a>`).join("")}</div></section>`
  );
}
