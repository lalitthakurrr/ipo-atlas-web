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
        ${external(row.source, row.provider || "Listing source", "public-record-source")}
        <button class="save-button ${saved ? "saved" : ""}" data-action="save" data-id="${esc(row.id)}"
          aria-pressed="${saved}" aria-label="${esc((saved ? "Remove " : "Save ") + row.name + (saved ? " from" : " to") + " watchlist")}">${ico("bookmark")}</button>
      </li>`;
    }).join("")}</ul>`;
  }

  function noRecords() {
    return empty("No listing records available", "You can still open a filing in Document lab or check the exchange’s IPO directory.", "archive");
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
    return head("IPO research desk", "Research Indian public offerings through company filings and past listings.") +
      `<div class="public-dashboard">
        <div class="public-intro">
          <section class="public-hero" aria-labelledby="filingPitch">
            <div><h2 id="filingPitch">Read an IPO prospectus</h2>
            <p>Find the issuer’s risk factors, financial disclosures and use of proceeds. Follow each excerpt to its page in the filing.</p></div>
            <a class="btn mint" href="#documents">${ico("file-search")} Open Document lab ${ico("arrow-right")}</a>
          </section>
          <section class="panel public-official">
            <h2>Official sources</h2>
            ${sourceRow(sebi, "files", "SEBI filings", "Prospectuses and public issue documents")}
            ${sourceRow(nse, "calendar-days", "NSE public issues", "Current issue dates and exchange notices")}
            <p class="public-coverage">This edition covers past listings. Live GMP and the current IPO calendar are unavailable here.</p>
          </section>
        </div>
        <section class="panel public-archive-panel">
          <div class="section-head public-panel-head"><div><h2>Selected past listings</h2><p>Listing dates and the source for each company.</p></div>
            <a class="text-link" href="#archive">View archive ${ico("arrow-right")}</a></div>
          ${rows.length ? listings(rows) : noRecords()}
        </section>
      </div>`;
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
