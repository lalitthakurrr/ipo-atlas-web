"use strict";

(() => {
  const sebi = "https://www.sebi.gov.in/filings/public-issues.html";
  const nse = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo";
  const pageSize = 15;

  function archiveRows() {
    return (S.issues || [])
      .filter((row) => row.status === "Listed" && row.listing)
      .sort((a, b) => b.listing.localeCompare(a.listing) || a.name.localeCompare(b.name));
  }

  function sourceRow(url, icon, title, detail) {
    return `<a class="public-source" href="${esc(url)}" target="_blank" rel="noopener noreferrer">
      <span class="public-source-icon">${ico(icon)}</span>
      <span><strong>${esc(title)}</strong><small>${esc(detail)}</small></span>
      ${ico("arrow-up-right", "public-source-arrow")}
    </a>`;
  }

  function listings(rows) {
    return `<ul class="public-listings">${rows.map((row) => {
      const saved = S.watch.includes(row.id);
      return `<li class="public-listing">
        <a class="public-company" href="#issue/${encodeURIComponent(row.id)}">
          ${mark(row)}<span><strong>${esc(row.name)}</strong>${row.symbol ? `<small>${esc(row.symbol)}</small>` : ""}</span>
        </a>
        <time datetime="${esc(row.listing)}">${esc(dateFmt(row.listing, true))}</time>
        ${external(row.listingSource || row.source, row.listingSource ? "NSE listing" : row.provider || "Listing source", "public-record-source")}
        <button class="save-button ${saved ? "saved" : ""}" data-action="save" data-id="${esc(row.id)}"
          aria-pressed="${saved}" aria-label="${esc((saved ? "Remove " : "Save ") + row.name + (saved ? " from" : " to") + " watchlist")}">${ico("bookmark")}</button>
      </li>`;
    }).join("")}</ul>`;
  }

  function noRecords() {
    return empty("No listing records available", "You can still open a filing in Document lab or check the exchange's IPO directory.", "archive");
  }

  function archiveResults() {
    const query = (S.query || "").trim().toLocaleLowerCase();
    const rows = archiveRows().filter((row) =>
      [row.name, row.symbol, row.listing.slice(0, 4)].some((v) =>
        String(v || "").toLocaleLowerCase().includes(query)),
    );
    if (!rows.length) {
      return query ? empty("No listings match your search", "Try another company, symbol, or listing year.", "search") : noRecords();
    }
    const pages = Math.ceil(rows.length / pageSize);
    S.page = Math.min(Math.max(1, S.page || 1), pages);
    const start = (S.page - 1) * pageSize;
    const controls = pages > 1 ? `<div class="table-foot"><span>${start + 1}–${Math.min(start + pageSize, rows.length)} of ${fmt(rows.length)}</span>
      <div class="row"><button class="icon-button" data-archive-page="-1" aria-label="Previous listings" ${S.page === 1 ? "disabled" : ""}>${ico("chevron-left")}</button>
      <button class="icon-button" data-archive-page="1" aria-label="Next listings" ${S.page === pages ? "disabled" : ""}>${ico("chevron-right")}</button></div></div>` : "";
    return listings(rows.slice(start, start + pageSize)) + controls;
  }

  function refreshArchive() {
    const target = document.getElementById("publicArchiveResults");
    if (target) {
      target.innerHTML = archiveResults();
      icons();
    }
  }

  document.addEventListener("input", (event) => {
    if (event.target.id === "publicArchiveQuery") {
      S.query = event.target.value;
      S.page = 1;
      refreshArchive();
    }
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-archive-page]");
    if (button) {
      S.page += Number(button.dataset.archivePage);
      refreshArchive();
    }
  });

  function publicOverview() {
    const rows = archiveRows().slice(0, 4);
    const current = orderRows(S.issues.filter(r => ["Open","Upcoming"].includes(r.status)));
    const open = current.filter(r => r.status === "Open").length;
    const notices = S.market.announcements || [];
    const schedule = current.map(r => `<li class="public-offer"><a class="public-company" href="#issue/${encodeURIComponent(r.id)}">${mark(r)}<span><strong>${esc(r.name)}</strong><small>${esc(r.board)}${r.price ? " · " + esc(band(r)) : ""}</small></span></a>
      ${badge(r)}<span class="offer-window">${dateFmt(r.open)} – ${dateFmt(r.close)}</span></li>`).join("");

    // Competitive Insight Cards - IPOJi style metrics
    const insightIssues = current.length ? current : (S.issues || []).slice(0, 3);
    const analystRows = insightIssues.map(r => {
      const comp = r.competitive || {};
      const ratingClass = comp.rating === "Apply" || comp.rating === "Subscribe" ? "positive" : (comp.rating === "Avoid" ? "negative" : "neutral");
      return `
        <div class="public-insight-card">
          <div class="insight-header">
            <h3>${esc(r.name)}</h3>
            ${comp.rating ? `<span class="insight-rating ${ratingClass}">${esc(comp.rating)}</span>` : ""}
          </div>
          <div class="insight-metrics">
            <div class="insight-metric-item">
              <span class="metric-label">Projected Gain</span>
              <span class="metric-value positive">+${~~(comp.listing_gain || 0)}%</span>
            </div>
            <div class="insight-metric-item">
              <span class="metric-label">Subscription Rank</span>
              <span class="metric-value">#${comp.sub_rank || "—"}</span>
            </div>
          </div>
        </div>`;
    }).join("");

    return head("IPO research desk", "Indian public offerings, from the first filing to the listing.", dateBtn()) +
      `<div class="public-dashboard"><div class="public-intro">
        <section class="public-hero"><div><h2>IPO calendar</h2>
        <p><strong>${fmt(open)} open for bidding</strong> and ${fmt(current.length - open)} upcoming in the latest offer schedules.</p></div>
        <a class="btn mint" href="#calendar">${ico("calendar-days")} Open calendar ${ico("arrow-right")}</a></section>
        <section class="panel public-official"><h2>Research tools</h2>
          <a class="public-source" href="#gmp"><span class="public-source-icon">${ico("activity")}</span><span><strong>Grey market premiums</strong><small>Publisher quotes and dated market coverage</small></span>${ico("arrow-up-right", "public-source-arrow")}</a>
          <a class="public-source" href="#documents"><span class="public-source-icon">${ico("file-search")}</span><span><strong>Document lab</strong><small>Read financials and risks with page-level evidence</small></span>${ico("arrow-up-right", "public-source-arrow")}</a>
          <p class="public-coverage">Last filing check · ${esc(stampIST(S.market.delivery.checkedAt))}</p></section></div>
        <section class="panel"><div class="section-head public-panel-head"><div><h2>Open & upcoming IPOs</h2><p>Bid windows in India Standard Time.</p></div><a class="text-link" href="#explorer">Explore all ${ico("arrow-right")}</a></div>
          ${current.length ? '<ul class="public-listings">'+schedule+'</ul>' : empty("No verified bid windows", "Review the latest filing announcements below.", "calendar-days")}</section>
        <section class="panel public-official"><div class="section-head"><div><h2>Filing announcements</h2><p>Red herring prospectuses and amendments published by SEBI.</p></div>${external(sebi,"All filings","text-link")}</div>
          ${notices.length ? notices.slice(0,5).map(n => sourceRow(n.url,"file-text",n.title,dateFmt(n.date,true))).join("") : '<p class="body-text">Check the SEBI directory for the latest notices.</p>'}
          ${notices.length > 5 ? '<details class="more-notices"><summary>Earlier filings ('+(notices.length-5)+')</summary>'+notices.slice(5).map(n=>sourceRow(n.url,"file-text",n.title,dateFmt(n.date,true))).join("")+'</details>' : ""}</section>
        <section class="panel public-archive-panel"><div class="section-head public-panel-head"><div><h2>Past listings</h2><p>Verified trading admissions, most recent first.</p></div>
        <a class="text-link" href="#archive">View archive ${ico("arrow-right")}</a></div>${rows.length ? listings(rows) : noRecords()}</section>
        <section class="panel public-official"><div class="section-head"><div><h2>Competitive Insights</h2><p>Real-time analyst sentiment and listing performance metrics to help you compare IPOs.</p></div>
          ${analystRows ? `<div class="insight-grid">${analystRows}</div>` : '<p class="body-text">No competitive data available for current offers at this time.</p>'}</section></div>`;
      }

  function publicArchiveView() {
    const count = archiveRows().length;
    return head("IPO archive", "Explore historical Indian listings and check each date against its source.") +
      `<section class="panel public-archive-panel">
        <div class="public-panel-head public-archive-controls">
          <div><h2>Historical listings</h2><p>${fmt(count)} ${count === 1 ? "company" : "companies"} in coverage</p></div>
          ${count ? `<label class="input-icon">${ico("search")}<input class="input" type="search" id="publicArchiveQuery" aria-label="Search historical listings" placeholder="Company, symbol or year" value="${esc(S.query || "")}"></label>` : ""}
        </div><div id="publicArchiveResults">${archiveResults()}</div>
      </section>
      <p class="source-note public-archive-note">Dates come from the linked listing records. For current offers, consult ${external(nse, "NSE public issues")}.</p>`;
  }

  Object.assign(globalThis, { publicOverview, publicArchiveView });
})();