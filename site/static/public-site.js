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
    if (parts[1] === "market") return snapshot();
    if (parts[1] === "status") {
      const m = await snapshot(), d = m.delivery;
      return { sourceMode: d.mode, outcome: "ok", autoRefresh: true, intervalMinutes: 60,
        asOf: m.asOf, lastSuccessAt: d.checkedAt, nextAttemptAt: d.nextCheckAt,
        stale: Date.now() - Date.parse(d.checkedAt) > 3 * 3600000,
        warnings: m.warnings.length, count: m.issues.length, version: d.version,
        canRefresh: false, newsEnabled: false, pricesEnabled: false };
    }
    if (parts[1] === "news")
      return {items: [], unconfirmed: [], message: "Press coverage needs a connected news source. You can save source-linked notes below."};
    if (parts[1] === "technicals")
      return {available: false, reason: "A post-listing price feed has yet to be connected for this edition."};
    throw new Error("This operation is unavailable on the public site.");
  }
  function sources() {
    const s = S.sourceStatus, historical = s.sourceMode === "open-history";
    const info = historical
      ? "This directory covers selected historical Indian listings from openly reusable structured data. Current issue schedules and unofficial GMP need a provider with public redistribution rights."
      : "The directory, calendar and reported premiums are supplied by the configured market feed. Each quote follows its publisher’s own update times.";
    modal("Market data & sources",
      `<p class="body-text">${info}</p><div class="status-details"><div><small>Last successful check</small><strong>${esc(stampIST(s.lastSuccessAt))}</strong></div><div><small>Scheduled checks</small><strong>Hourly · GitHub Actions</strong></div><div><small>Latest published snapshot</small><strong>${esc(stampIST(s.asOf))}</strong></div><div><small>Issues in coverage</small><strong>${fmt(s.count)}</strong></div></div><p class="source-note">GitHub runs the check independently of visitors. A failed retrieval keeps the previous release online. Open tabs check for a newer release once a minute.</p><div class="actions space-top">${external(S.market.source, historical ? "Historical source" : "Feed publisher", "btn")}${external("https://github.com/lalitthakurrr/ipo-atlas-web/actions/workflows/publish.yml","Refresh history","btn")}</div>`);
  }
  function workspace() {
    modal("Your research workspace", `<h3>Saved in this browser</h3><p class="body-text space-top">Your watchlist, notes and analyzed filings are stored on this device. Clearing this site’s browser data removes them.</p><div class="workspace-totals"><a href="#watchlist" data-action="closeNav">${fmt(S.watch.length)} saved IPOs ${ico("arrow-up-right")}</a><a href="#documents" data-action="closeNav">Document lab ${ico("arrow-up-right")}</a></div>`);
  }
  function gmpView() {
    return head("GMP tracker","Unofficial grey market premiums for Indian issues.") +
      `<section class="panel pad"><h2>Awaiting a GMP source</h2><p class="body-text">The historical directory does not publish dealer quotes. GMP values and dated observations will appear here when an authorized feed supplies them.</p>${button("sources","View data sources","database","btn space-top")}</section>`;
  }
  globalThis.AtlasPublic = {request, sources, workspace, gmpView};
})();
