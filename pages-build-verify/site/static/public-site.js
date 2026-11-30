"use strict";
(() => {
  let cached, pending, checked = 0;
  const root = new URL("../", document.currentScript.src);
  async function snapshot() {
    if (cached && Date.now() - checked < 5000) return cached;
    if (!pending) {
      pending = (async () => {
        const response = await fetch(new URL("data/market.json", root), {cache: "no-cache"});
        if (!response.ok) throw new Error("The published directory is temporarily unavailable.");
        const data = await response.json();
        if (!Array.isArray(data.issues) || !data.delivery)
          throw new Error("The published directory could not be read.");
        cached = data;
        checked = Date.now();
        return data;
      })().finally(() => { pending = null; });
    }
    return pending;
  }
  async function request(path, options = {}) {
    const url = new URL(path, root);
    const parts = url.pathname.split("/").filter(Boolean);
    const method = options.method || "GET";
    if (parts[1] === "workspace") return LocalWorkspace.request(path, options);
    if (parts[1] === "documents") {
      const id = parts[2];
      if (id === "import") throw new Error("Download the original filing, then open it in Document lab.");
      if (id && parts[3] === "pages") return LocalFilings.pages(id, url.searchParams);
      if (id && method === "DELETE") return LocalFilings.remove(id);
      if (id) return LocalFilings.get(id);
      if (method === "POST") return LocalFilings.upload(options.body.get("file"), options.body.get("issue"));
      return LocalFilings.list();
    }
    if (parts[1] === "market") {
      const data = await snapshot(), day = currentDay();
      if (data.delivery.mode !== "public-filings") return data;
      const issues = data.issues.map(row => {
        if (!row.open || row.listing || row.scheduleNotice) return row;
        return {...row, status: day < row.open ? "Upcoming" : day <= row.close ? "Open" : "Closed"};
      });
      return {...data, issues};
    }
    if (parts[1] === "status") {
      const m = await snapshot(), d = m.delivery;
      return { sourceMode: d.mode, outcome: "ok", autoRefresh: true, intervalMinutes: 60,
        asOf: m.asOf, lastSuccessAt: d.checkedAt, nextAttemptAt: d.nextCheckAt,
        stale: Date.now() - Date.parse(d.checkedAt) > 3 * 3600000,
        warnings: m.warnings.length, count: m.issues.length, version: d.mode === "public-filings" ? d.version + currentDay() : d.version,
        canRefresh: false, newsEnabled: false, pricesEnabled: false };
    }
    if (parts[1] === "news") {
      const data = await snapshot(), entry = data.press?.[parts[2]];
      if (!entry) return {items:[], unconfirmed:[], message:"Coverage for this issuer is available through the news search below."};
      const items = entry.items;
      return {items, checkedAt:entry.checkedAt, delayed:entry.delayed, unconfirmed:items.filter(h => /\b(rumours?|rumors?|speculation|reportedly|unconfirmed)\b/i.test(h.title))};
    }
    if (parts[1] === "technicals") {
      const data = await snapshot();
      const row = data.issues.find((r) => r.id === parts[2]);
      if (!row || !row.symbol || row.exchange !== "NSE") {
        return {
          available: false,
          reason: "No exchange symbol linked for this issuer.",
        };
      }
      try {
        const yahooUrl =
          "https://query1.finance.yahoo.com/v8/finance/chart/" +
          encodeURIComponent(row.symbol + ".NS") +
          "?interval=1d&range=6mo";
        const response = await fetch(yahooUrl, {
          headers: {"User-Agent": "Mozilla/5.0"},
        });
        if (!response.ok) throw new Error("Yahoo Finance unavailable");
        const json = await response.json();
        const result = json.chart.result[0];
        const closes = result.indicators.quote[0].close;
        const points = [];
        for (let i = 0; i < result.timestamp.length; i++) {
          const v = closes[i];
          if (v != null && Number.isFinite(v)) {
            points.push({
              date: new Date(result.timestamp[i] * 1000)
                .toISOString()
                .slice(0, 10),
              value: Math.round(v * 100) / 100,
            });
          }
        }
        if (!points.length) {
          return {
            available: false,
            reason: "No daily closing prices are available.",
          };
        }
        const values = points.map((p) => p.value);
        const avg = (n) =>
          values.length >= n
            ? Math.round((values.slice(-n).reduce((a, b) => a + b, 0) / n) * 100) / 100
            : null;
        const returns = [];
        for (let i = 1; i < values.length; i++) {
          if (values[i - 1]) returns.push(values[i] / values[i - 1] - 1);
        }
        let volatility = null;
        if (returns.length >= 20) {
          const recent = returns.slice(-20);
          const mean =
            recent.reduce((a, b) => a + b, 0) / recent.length;
          const variance =
            recent.reduce((s, r) => s + (r - mean) ** 2, 0) / (recent.length - 1);
          volatility =
            Math.round(Math.sqrt(252 * variance) * 100 * 100) / 100;
        }
        return {
          available: true,
          series: points,
          symbol: row.symbol + ".NS",
          sma20: avg(20),
          sma50: avg(50),
          volatility: volatility,
          source:
            "https://finance.yahoo.com/quote/" +
            encodeURIComponent(row.symbol + ".NS") +
            "/history/",
        };
      } catch (e) {
        return {available: false, reason: e.message};
      }
    }
    throw new Error("This operation is unavailable on the public site.");
  }
  function sources() {
    const s = S.sourceStatus, filings = s.sourceMode === "public-filings";
    const info = filings
      ? "Bid windows come from prospectuses and NSE schedules. Company financials link to the PDF page. NSE admissions and Wikidata supply historical listing dates. The GMP widget follows its publisher’s update time."
      : "Each market record links to its source. Premiums follow the reporting publisher’s update time.";
    modal("Market data & sources",
      `<p class="body-text">${info}</p><div class="status-details"><div><small>Last successful check</small><strong>${esc(stampIST(s.lastSuccessAt))}</strong></div><div><small>Scheduled checks</small><strong>Hourly · GitHub Actions</strong></div><div><small>Latest published snapshot</small><strong>${esc(stampIST(s.asOf))}</strong></div><div><small>Issues in coverage</small><strong>${fmt(s.count)}</strong></div></div><p class="source-note">GitHub runs the check independently of visitors. When a source is delayed, its last verified records stay available. Open tabs check for a newer release once a minute.</p>${S.market.warnings?.length ? `<p class="source-note">${esc([...new Set(S.market.warnings)].join(" · "))}</p>` : ""}<div class="actions space-top">${external(S.market.source, filings ? "SEBI filings" : "Market source", "btn")}${external("https://github.com/lalitthakurrr/ipo-atlas-web/actions/workflows/publish.yml","Refresh history","btn")}</div>`);
  }
  function workspace() {
    modal("Your research workspace", `<h3>Saved in this browser</h3><p class="body-text space-top">Your watchlist, notes and analyzed filings are stored on this device. Clearing this site’s browser data removes them.</p><div class="workspace-totals"><a href="#watchlist" data-action="closeNav">${fmt(S.watch.length)} saved IPOs ${ico("arrow-up-right")}</a><a href="#documents" data-action="closeNav">Document lab ${ico("arrow-up-right")}</a></div>`);
  }
  function gmpView() {
    const reports = Object.values(S.market.press || {}).flatMap(n=>n.items)
      .filter(h=>/\bGMP\b|grey market premium/i.test(h.title))
      .sort((a,b)=>b.date.localeCompare(a.date));
    const numeric = reports.filter(h => /(?:GMP|grey market premium)\s+(?:(?:at|of|is|was|hits|reaches)\s+)?(?:₹|Rs\.?\s*|[\d.]+%)/i.test(h.title));
    const selected = [...new Map([...numeric,...reports].map(h=>[h.link,h])).values()].slice(0,6);
    const notes = (S.market.marketNotes || []).filter(n => ["Open","Upcoming"].includes(find(n.issue)?.status)).slice(0,8);
    return head("GMP tracker","Unofficial indications in rupees per share. Each publisher sets its own update time.") +
      `<div class="stack"><section class="panel pad public-widget"><div class="section-head"><div><h2>Publisher quotes</h2><p>A dash means the publisher has no quote. ₹0 is a reported zero premium.</p></div></div>
      <div class="actions space-top">${external("https://www.investorgain.com/report/ipo-gmp-live/331/","Check InvestorGain quotes","btn primary")}${external("https://www.gmpipowatch.in/","Live data powered by GMP IPO Watch","btn")}</div>
      ${notes.length ? `<h3 class="space-top">Dated observations</h3><div class="dated-quotes">${notes.map(n=>`<article><a class="text-link" href="#issue/${encodeURIComponent(n.issue)}">${esc(n.name)}</a><strong>${n.unit === "%" ? esc(fmt(n.value)) + "%" : rs(n.value)} <small>${n.unit === "%" ? "reported premium" : "/ share"}</small></strong><span>Reported ${esc(dateFmt(n.publishedAt,true))} · ${esc(stampIST(n.publishedAt).split(", ").pop())}</span>${external(n.url,n.publisher + " report")}</article>`).join("")}</div>` : ""}
      <iframe title="Current IPO grey market quotes from GMP IPO Watch" class="widget-frame space-top" src="https://www.gmpipowatch.in/embed/gmp?rows=8" referrerpolicy="strict-origin-when-cross-origin"></iframe>
      <p class="source-note">If the embedded table is unavailable, open either publisher above. Grey market trades are unofficial. A premium cannot predict a listing price.</p></section>
      ${selected.length ? '<section class="panel pad"><h2>GMP in the press</h2><p class="desc">Reports are dated. A quoted percentage refers to the issue covered by its headline.</p>'+selected.map(n=>`<a class="headline" href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)} ${ico("arrow-up-right")}<small>${esc(n.publisher)} · ${dateFmt(n.date,true)}</small></a>`).join("")+'</section>' : ""}</div>`;

  }
  function issuerMarket(row) {
    const nse = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo";
    const quotes = row.symbol && row.exchange === "NSE" && /^[A-Z0-9&.-]+$/.test(row.symbol) ? "NSE:" + row.symbol : "";
    const m = S.tech[row.id];
    let technicals;
    if (row.status !== "Listed") {
      technicals =
        '<p class="body-text">Exchange trading begins on listing day. Pre-listing research uses the issue price, subscription book, and reported grey market activity.</p>';
    } else if (m && m.available) {
      const latest = m.series.at(-1);
      technicals =
        '<div class="metric-grid space-top">' +
        metric("Latest close", rs(latest.value)) +
        metric("20-day SMA", rs(m.sma20)) +
        metric("50-day SMA", rs(m.sma50)) +
        metric(
          "20-day annualized volatility",
          m.volatility == null ? "—" : fmt(m.volatility) + "%"
        ) +
        '</div><div class="wide-chart">' +
        chart([{name: row.symbol || row.name, data: m.series}], {
          legend: false,
          width: 750,
          height: 180,
        }) +
        '</div><p class="source-note">Daily closes through ' +
        dateFmt(latest.date, true) +
        ". " +
        (m.source ? 'Source · ' + external(m.source, "Yahoo Finance", "text-link") : "") +
        '</p><div class="actions space-top">' +
        external(
          "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(quotes),
          "View " + quotes + " chart",
          "btn"
        ) +
        external(
          "https://www.nseindia.com/get-quotes/equity?symbol=" +
            encodeURIComponent(row.symbol),
          "NSE prices & history",
          "btn"
        ) +
        "</div>";
    } else {
      technicals =
        '<p class="body-text">Open a chart to inspect daily prices, moving averages and oscillators.</p>' +
        (quotes
          ? '<div class="actions space-top">' +
            external(
              "https://www.tradingview.com/chart/?symbol=" +
                encodeURIComponent(quotes),
              "View " + quotes + " chart",
              "btn"
            ) +
            external(
              "https://www.nseindia.com/get-quotes/equity?symbol=" +
                encodeURIComponent(row.symbol),
              "NSE prices & history",
              "btn"
            ) +
            "</div>"
          : external("https://www.bseindia.com/", "Find the security on BSE", "btn space-top"));
    }
    if (row.status === "Listed") technicals += PublicTechnicals.panel(row);
    return `<div class="stack"><div class="grid2">${(row.status === "Open" || row.status === "Upcoming") && row.gmp != null ? `<section class="panel pad"><div class="section-head"><div><h2>Grey market premium (GMP)</h2><p>Unofficial dealer indication · ${esc(row.provider || "Publisher")} · Updated ${esc(row.updated || dateFmt(row.researchAt || "", true))}</p></div></div><div class="metric-grid space-top">${metric("Reported GMP", rs(row.gmp))}${metric("Premium / issue price", pct((row.gmp != null && row.price) ? (100 * row.gmp) / row.price : null))}${metric("Implied listing price", rs(row.price && row.gmp != null ? row.price + row.gmp : null))}</div><p class="source-note">GMP is an unofficial dealer indication, not an exchange price. A premium cannot predict the listing price. ${row.gmpSource ? external(row.gmpSource, "Source", "text-link") : ""}</p></section>` : row.status === "Listed" && row.listingPrice && row.gmp != null ? `<section class="panel pad"><div class="section-head"><div><h2>GMP vs actual listing</h2><p>Reported grey market premium compared with the exchange listing outcome.</p></div></div><div class="metric-grid space-top">${metric("Reported GMP", rs(row.gmp))}${metric("Implied listing", rs(row.price && row.gmp != null ? row.price + row.gmp : null))}${metric("Actual listing price", rs(row.listingPrice))}${metric("Actual listing gain", pct(row.gain))}${metric("GMP accuracy", row.price && row.gmp != null && row.listingPrice ? pct(((row.listingPrice - (row.price + row.gmp)) / (row.price + row.gmp)) * 100) : "—")}</div><p class="source-note">GMP is unofficial. The implied listing is issue price + reported GMP. Accuracy compares the implied price with the actual exchange listing price.</p></section>` : `<section class="panel pad"><h2>Grey market premiums</h2><p class="body-text">Check the reporting time beside the issuer's quote. The tracker includes a second publisher and dated press coverage.</p><a class="btn space-top" href="#gmp">Open GMP tracker ${ico("arrow-right")}</a></section>`}<section class="panel pad"><h2>Subscription demand</h2><p class="body-text">Check current bid totals and demand by investor category at the exchange.</p>${external(nse, "NSE public issues", "btn space-top")}${external("https://www.bseindia.com/markets/publicIssues/IPOIssues_new.aspx", "BSE public issues", "btn space-top")}</section></div><section class="panel pad"><h2>Exchange technicals</h2>${technicals}</section></div>`;
  }
  globalThis.AtlasPublic = {request, sources, workspace, gmpView, issuerMarket};
})();
