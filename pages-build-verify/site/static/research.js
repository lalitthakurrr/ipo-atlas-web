"use strict";
function numeric(value) {
  if (value == null || value === "") return null;
  const n = Number(String(value).replaceAll(",", ""));
  return Number.isFinite(n) ? n : null;
}
function financialPeriods(headings = [], annualOnly = false) {
  const pattern = annualOnly ? /^31 Mar \d{4}$/ : /^\d{1,2} [A-Z][a-z]{2} \d{4}$/;
  return headings
    .map((value, index) => ({
      index,
      date: pattern.test(value) ? Date.parse(value + " 00:00 GMT") : NaN,
    }))
    .filter((period) => Number.isFinite(period.date))
    .sort((a, b) => b.date - a.date)
    .map((period) => period.index);
}
function findings(r) {
  const key = [],
    risk = [];
  const fin = r.financials || [],
    annual = financialPeriods(fin[0], true);
  const income = fin.find((f) => /^(Total Income|Revenue)$/i.test(f[0])),
    profit = fin.find((f) => /^(Profit After Tax|Profit)$/i.test(f[0]));
  if (annual.length >= 2 && income && !r.mixedBasis) {
    const a = numeric(income[annual[0]]),
      b = numeric(income[annual[1]]);
    if (a != null && b > 0) {
      const change = (a / b - 1) * 100;
      key.push(
        `${income[0]} ${change >= 0 ? "rose" : "fell"} ${fmt(Math.abs(change), 1)}% to ${amount(a)} in the year ended ${fin[0][annual[0]]}.`,
      );
      if (change < 0)
        risk.push(
          `Annual income declined compared with the year ended ${fin[0][annual[1]]}.`,
        );
    }
  }
  if (annual.length && profit) {
    const val = numeric(profit[annual[0]]);
    if (val != null)
      key.push(
        `The company reported ${val < 0 ? "a net loss" : "a net profit"} of ${amount(Math.abs(val))} for the year ended ${fin[0][annual[0]]}.`,
      );
  }
  if (r.mixedBasis) risk.push("The source includes standalone and consolidated periods. Check the reporting basis before comparing years.");
  if (r.open && r.close && r.filingDate && !r.scheduleNotice) key.push(`The filed bid window runs from ${dateFmt(r.open, true)} to ${dateFmt(r.close, true)}.`);
  const latest = financialPeriods(fin[0])[0];
  if (profit && numeric(profit[latest]) < 0)
    risk.push(
      `The most recent reported period, ended ${fin[0][latest]}, recorded a ${amount(Math.abs(numeric(profit[latest])))} net loss.`,
    );
  if (r.ofs != null && r.size > 0)
    key.push(
      `The offer for sale accounts for ${fmt((r.ofs / r.size) * 100, 1)}% of the issue. These proceeds go to selling shareholders.`,
    );
  if (r.subscription != null)
    key.push(
      `Reported demand is ${fmt(r.subscription)} times the shares on offer.`,
    );
  if (r.history?.length > 1) {
    const vs = r.history.map((x) => x.value);
    if (Math.max(...vs) > Math.min(...vs))
      risk.push(
        `Unofficial premiums ranged from ${rs(Math.min(...vs))} to ${rs(Math.max(...vs))} across the captured observations.`,
      );
  }
  for (const point of (r.risks || []).slice(0, 2)) risk.push(point);
  if (r.fresh === 0 || (r.ofs === r.size && r.size > 0))
    risk.push(
      "The offer is entirely a sale by existing shareholders. The company receives no fresh issue proceeds.",
    );
  return { key, risk };
}
const points = (arr, symbol) =>
  arr
    .map((p) => `<div class="point">${ico(symbol)}<span>${esc(p)}</span></div>`)
    .join("");
function calcResult(r, lots) {
  const shares = lots * r.lot;
  return `<div class="cal-result"><small>Capital at upper band</small><strong>${rs(shares * r.price)}</strong></div><div><strong>${fmt(shares)}</strong><small class="subline">shares</small></div>`;
}
function filingEvidence(r) {
  const records = S.library
    .filter((d) => d.issue === r.id && d.evidence)
    .slice(0, 1);
  if (!records.length) return "";
  return records
    .map(
      (d) =>
        `<section class="panel pad"><div class="section-head"><h2>Evidence from the filing</h2><span class="pill">Risk factors</span></div><div class="passage">${esc(d.evidence.text)}</div><a class="text-link space-top" href="#reader/${esc(d.id)}/${d.evidence.page}">${esc(d.name)} · Page ${d.evidence.page} ${ico("arrow-up-right")}</a></section>`,
    )
    .join("");
}
function overviewResearch(r) {
  const { key, risk } = findings(r);
  const gmpBox = (r.status === "Open" || r.status === "Upcoming") && r.gmp != null ? `<section class="panel pad gmp-snapshot"><div class="section-head"><div><h2>Grey market premium (GMP)</h2><p>Unofficial dealer indication · ${esc(r.provider || "Publisher")} · Updated ${esc(r.updated || dateFmt(r.researchAt || "", true))}</p></div></div><div class="metric-grid space-top">${metric("Reported GMP", rs(r.gmp))}${metric("Premium / issue price", pct(premium(r)))}${metric("Implied listing price", r.price && r.gmp != null ? rs(r.price + r.gmp) : "—")}</div><p class="source-note">GMP is an unofficial dealer indication, not an exchange price. A premium cannot predict the listing price. ${r.gmpSource ? external(r.gmpSource, "Source", "text-link") : ""}</p></section>` : "";
  return `<div class="stack"><div class="grid2"><section class="panel pad"><span class="eyebrow">Company profile</span><h2 class="space-top">Business overview</h2><p class="body-text">${esc(r.about || "Read the linked offer documents for the issuer’s business description.")}</p>${sourceLine(r)}${r.scheduleNotice ? external(r.scheduleNotice,"Review the subsequent SEBI notice","text-link") : ""}</section><section class="panel pad offer-panel"><h2>Offer snapshot</h2><div class="metric-grid space-top">${metric("Price band", band(r))}${metric("Issue size", amount(r.size))}${metric("Shares per lot", fmt(r.lot))}${metric("Closes", dateFmt(r.close, true))}${metric("Listing date", dateFmt(r.listing, true))}${metric("Subscription", r.subscription == null ? "—" : fmt(r.subscription) + "×")}</div>${r.offerSource ? `<p class="source-note">${external(r.offerSource,"Exchange offer terms")} · ${esc(stampIST(r.offerCheckedAt))}</p>` : ""}${r.listingSource ? `<p class="source-note">${external(r.listingSource,"Exchange listing record")}</p>` : ""}</section>${gmpBox}</div><div class="grid2"><section class="panel pad"><h2>Key research points</h2>${key.length ? points(key, "circle-check") : empty("No figures available", "Review the offer documents for more details.", "file-text")}${sourceLine(r)}</section><section class="panel pad"><h2>Risks to examine</h2>${risk.length ? points(risk, "circle-alert") : '<p class="body-text">Review the risk factors in the issuer’s prospectus.</p>'}<button class="text-link space-top" data-action="detailTab" data-value="Filings">Review offer documents ${ico("arrow-right")}</button>${r.secondarySource ? `<p class="source-note">Additional company analysis · ${external(r.secondarySource, new URL(r.secondarySource).hostname)}</p>` : ""}</section></div><div id="filingEvidence">${filingEvidence(r)}</div>${r.strengths?.length ? `<section class="panel pad"><h2>Business strengths to assess</h2>${points(r.strengths.slice(0, 3), "circle-check")}<p class="source-note">Source · ${external(r.secondarySource || r.source, r.secondarySource ? new URL(r.secondarySource).hostname : r.provider)}</p></section>` : ""}${r.price && r.lot ? `<section class="panel pad"><h2>Application calculator</h2><p class="desc">Estimate the bid amount using the upper price band.</p><div class="calculator space-top"><label class="field">Number of lots<input id="lots" class="input" type="number" step="1" min="${r.minLots || 1}" max="100000" value="${r.minLots || 1}"></label><div class="calculator" id="calcResult">${calcResult(r, r.minLots || 1)}</div></div><p class="source-note">${r.minLots ? `Published minimum · ${fmt(r.minLots)} lot${r.minLots === 1 ? "" : "s"}` : "Confirm the minimum bid in the prospectus."} · ${fmt(r.lot)} shares per lot</p></section>` : ""}</div>`;
}
function financialResearch(r) {
  const objs = r.objects || [];
  return `<div class="stack"><section class="panel pad"><div class="section-head"><div><h2>Financial performance</h2><p>Reported periods · ₹ crore</p></div>${ico("chart-no-axes-combined")}</div><div class="space-top">${dataTable(r.financials)}</div>${r.financialSource ? `<p class="source-note">${external(r.financialSource, "Financial statements · PDF page " + r.financialPage)}${r.mixedBasis ? " · Reporting basis varies by year." : ""}</p>` : sourceLine(r)}</section><div class="grid2"><section class="panel pad"><h2>Valuation & ownership</h2>${dataTable(r.valuation)}${sourceLine(r)}</section><section class="panel pad"><h2>Use of proceeds</h2>${objs.length ? objs.map(([s, v]) => `<div class="point">${ico("circle-dot")}<div>${esc(s)}${v ? `<strong class="subline">${esc(v)} Cr</strong>` : ""}</div></div>`) : '<p class="body-text">The issue source has no itemized proceeds table. See the offer document for the objects of the issue.</p>'}<div class="metric-grid space-top">${metric("Fresh issue", amount(r.fresh))}${metric("Offer for sale", amount(r.ofs))}</div></section></div>${r.peers?.length ? `<section class="panel pad"><h2>Published peer comparison</h2>${dataTable(r.peers)}</section>` : ""}</div>`;
}
function marketResearch(r) {
  if (globalThis.AtlasPublic && S.sourceStatus?.sourceMode === "public-filings") return AtlasPublic.issuerMarket(r);
  const hist = r.history || [];
  const m = S.tech[r.id];
  return `<div class="stack"><section class="panel pad"><div class="section-head"><div><h2>Grey market history</h2><p>Unofficial dealer indications in rupees per share</p></div>${r.gmpSource ? external(r.gmpSource, "Source", "text-link") : ""}</div><div class="metric-grid space-top">${metric("Latest reported GMP", rs(r.gmp))}${metric("Premium / issue price", pct(premium(r)))}${metric("Price + premium", r.price && r.gmp != null ? rs(r.price + r.gmp) : "—")}</div><div class="wide-chart">${chart([{ name: r.name, data: hist }], { legend: false, width: 750, height: 180 })}</div><p class="source-note">${r.updated ? "Publisher update · " + esc(r.updated) + ". " : ""}${r.quoteFetchedAt ? "Retrieved " + esc(stampIST(r.quoteFetchedAt)) + ". " : ""}Price plus premium is an arithmetic illustration. Actual listing prices depend on exchange trading.</p></section>${r.status === "Listed" && r.listingPrice && r.gmp != null ? `<section class="panel pad"><h2>GMP vs actual listing</h2><p class="desc">Reported grey market premium compared with the exchange listing outcome.</p><div class="metric-grid space-top">${metric("Reported GMP", rs(r.gmp))}${metric("Implied listing", rs(r.price && r.gmp != null ? r.price + r.gmp : null))}${metric("Actual listing price", rs(r.listingPrice))}${metric("Actual listing gain", pct(r.gain))}${metric("GMP accuracy", r.price && r.gmp != null && r.listingPrice ? pct(((r.listingPrice - (r.price + r.gmp)) / (r.price + r.gmp)) * 100) : "—")}</div><p class="source-note">GMP is unofficial. The implied listing is issue price + reported GMP. Accuracy compares the implied price with the actual exchange listing price.</p></section>` : ""}<div class="grid2"><section class="panel pad"><h2>Subscription demand</h2>${Object.keys(r.subscriptions || {}).length ? dataTable([["Category", "Subscribed"], ...Object.entries(r.subscriptions).map(([c, v]) => [c, v == null ? "—" : fmt(v) + "×"])]) : `<div class="metric-grid">${metric("Total demand", r.subscription == null ? "Awaiting bids" : fmt(r.subscription) + "×")}</div>`}${r.secondarySource && Object.keys(r.subscriptions || {}).length ? `<p class="source-note">Category figures · ${external(r.secondarySource, new URL(r.secondarySource).hostname)}${r.subUpdated ? " · " + dateFmt(r.subUpdated, true) : ""}</p>` : sourceLine(r)}</section><section class="panel pad"><h2>Exchange technicals</h2>${r.status !== "Listed" ? '<p class="body-text">Exchange trading begins on listing day. Pre-listing research uses the issue price, subscription book, and reported grey market activity.</p>' : m?.available ? `<p class="desc">${esc(m.symbol)} · Daily closes through ${dateFmt(m.series.at(-1).date, true)}</p><div class="metric-grid space-top">${metric("Latest close", rs(m.series.at(-1).value))}${metric("20-day SMA", rs(m.sma20))}${metric("50-day SMA", rs(m.sma50))}${metric("20-day annualized volatility", m.volatility == null ? "—" : fmt(m.volatility) + "%")}</div>${chart([{ name: m.symbol, data: m.series }], { legend: false, days: 95 })}<p class="source-note">${external(m.source, "Yahoo Finance daily prices")}</p>` : m?.reason ? `<p class="body-text">${esc(m.reason)}</p>` : `<div class="loading"><span class="spinner"></span>Retrieving daily prices…</div>`}</section></div></div>`;
}
function filingsResearch(r) {
  const library = S.library.filter((d) => d.issue === r.id);
  return `<div class="stack"><section class="panel pad"><h2>Company filings</h2><p class="desc block-space">Open the original document or extract a page-cited brief.</p>${(r.docs || []).map((d, i) => `<div class="filing"><span class="mini-icon" style="--tint:#e9f2e7;--tone:#57845d">${ico("file-text")}</span><div><strong>${esc(d.label)}</strong><small class="subline">${esc(new URL(d.url).hostname)}</small></div><div class="actions">${external(d.url, "Original", "small-btn")}${globalThis.AtlasPublic ? '<a class="small-btn" href="#documents">Upload a copy</a>' : button("importDoc", "Analyze", "scan-text", "small-btn", `data-id="${r.id}" data-index="${i}"`)}</div></div>`).join("") || '<p class="body-text">Upload a company filing to analyze it here.</p>'}${sourceLine(r)}</section><section class="panel pad"><div class="section-head"><h2>Research library</h2><a class="text-link" href="#documents">Document lab ${ico("arrow-up-right")}</a></div><div id="issuerLibrary">${libraryItems(library, true)}</div></section></div>`;
}
function chatterResearch(r) {
  const result = S.news[r.id],
    notes = S.notes[r.id] || [];
  return `<div class="grid2"><section class="panel pad"><h2>Press coverage</h2><p class="desc">Recent headlines mentioning this issuer and its IPO.</p>${globalThis.AtlasPublic ? external("https://news.google.com/search?q="+encodeURIComponent('"'+r.name.replace(/\s+(limited|ltd)\.?$/i,"")+'" IPO')+"&hl=en-IN&gl=IN&ceid=IN:en","Search current news","text-link space-top") : ""}${result?.checkedAt ? `<p class="source-note">Last checked · ${esc(stampIST(result.checkedAt))}${result.delayed ? " · Update delayed" : ""}</p>` : ""}${result?.error ? `<p class="notice space-top">${esc(result.error)}</p>${button("retryNews", "Try again", "refresh-cw", "small-btn space-top")}` : result?.message ? `<p class="notice space-top">${esc(result.message)}</p>` : result ? result.items.map((n) => `<a class="headline" href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)} ${ico("arrow-up-right")}<small>${esc(n.publisher)} · ${dateFmt(n.date, true)}</small></a>`).join("") || '<p class="body-text space-top">No indexed headlines found.</p>' : '<div class="loading"><span class="spinner"></span>Finding coverage…</div>'}${result && !result.message && !result.error ? '<p class="source-note">Source · Google News RSS. Headlines reflect publisher reporting.</p>' : ""}</section><section class="panel pad"><h2>Rumour watch</h2><p class="desc">Unconfirmed reports and source-linked research notes.</p>${result && !result.message && !result.error ? (result.unconfirmed || []).map((n) => `<div class="passage"><span class="pill">Unconfirmed press report</span><p class="space-top">${esc(n.title)}</p><small>${external(n.link, n.publisher)} · ${dateFmt(n.date, true)}</small></div>`).join("") || '<p class="notice space-top">No speculative headlines matched in the latest coverage.</p>' : ""}<h3 class="space-top">Add a research note</h3><form id="noteForm" class="note-form space-top"><label class="field">Claim<textarea name="claim" maxlength="1500" required placeholder="What is being reported?"></textarea></label><label class="field">Source URL<input class="input" name="source" type="url" required placeholder="https://…"></label><button class="btn primary">Save unverified claim</button></form>${notes.map((n, i) => `<article class="passage"><div class="section-head"><span class="pill">Unverified claim</span><button class="icon-button" data-action="removeNote" data-index="${i}" aria-label="Delete claim">${ico("trash-2")}</button></div><p>${esc(n.text)}</p><small class="source-note">${external(n.url, "Source")} · ${dateFmt(n.date, true)}</small></article>`).join("")}</section></div>`;
}
function companyView() {
  const r = find(S.id);
  if (!r)
    return empty(
      "Company not found",
      "Return to the explorer to select an issuer.",
      "search",
      '<a class="btn" href="#explorer">IPO explorer</a>',
    );
  const tabs = [
    "Overview",
    "Financials",
    "Market",
    "Filings",
    "News & rumours",
  ];
  if (!tabs.includes(S.tab)) S.tab = "Overview";
  return `<a class="crumb-back" href="#explorer">${ico("arrow-left")} IPO explorer</a><div class="head-row"><div class="issue-title">${mark(r)}<div><h1>${esc(r.name)}</h1><p>${esc(r.sector ? r.sector + " · " : "")}${esc(r.board)} &nbsp; ${badge(r)}</p></div></div><div class="actions">${button("save", S.watch.includes(r.id) ? "Saved" : "Watchlist", "bookmark", "btn", `data-id="${esc(r.id)}"`)}${button("compareThis", "Compare", "columns-3", "btn")}${button("downloadBrief", "Export brief", "download", "btn primary")}</div></div><div class="detail-tabs">${tabs.map((t) => `<button class="${S.tab === t ? "active" : ""}" data-action="detailTab" data-value="${esc(t)}">${esc(t)}</button>`).join("")}</div>${{ Overview: overviewResearch, Financials: financialResearch, Market: marketResearch, Filings: filingsResearch, "News & rumours": chatterResearch }[S.tab](r)}`;
}
function docRow(d) {
  return `<a href="#reader/${esc(d.id)}" class="link-row"><span class="mini-icon" style="--tint:#eaf1e7;--tone:#52784e">${ico("file-text")}</span><div><strong>${esc(d.name)}</strong><small>${fmt(d.pageCount)} ${d.name.toLowerCase().endsWith(".txt") ? "text sections" : "pages"} · ${esc(find(d.issue)?.name || "Research document")} · ${d.private ? "Private" : "Public filing"}</small></div>${ico("chevron-right", "push")}</a>`;
}
function libraryItems(rows, company = false) {
  if (rows.length) return rows.map(docRow).join("");
  return company
    ? '<p class="body-text space-top">Analyzed filings linked to this issuer will appear here.</p>'
    : empty(
        "No documents yet",
        "Upload a filing to start your library.",
        "files",
      );
}
function documentView() {
  return (
    head(
      "Document lab",
      "Analyze company filings and trace every extracted passage to its source.",
    ) +
    `<div class="grid2 library-grid"><section class="panel pad"><h2>Analyze a document</h2><p class="desc block-space">Upload a searchable PDF or a plain-text research paper.</p><label class="document-drop" id="dropZone" tabindex="0" for="fileUpload"><span class="mini-icon">${ico("upload-cloud")}</span><strong>Choose a file or drop it here</strong><small>PDF or TXT · Up to 60 MB</small></label><input type="file" accept=".pdf,.txt" id="fileUpload" class="file-input"><label class="field space-top">Link to a company<select class="select" id="uploadIssue"><option value="">Personal research</option>${S.issues.map((r) => `<option value="${r.id}">${esc(r.name)}</option>`).join("")}</select></label><div id="uploadStatus" aria-live="polite"></div><p class="source-note">${globalThis.AtlasPublic ? "Your filings are analyzed and saved in this browser." : "Your uploads are processed on the server and saved to your private workspace."} Scans need a searchable text layer.</p></section><section class="panel pad"><h2>Document library</h2><p class="desc">Full-text research with page-level evidence.</p><div id="libraryItems">${libraryItems(S.library)}</div></section></div>`
  );
}
function readerView() {
  const d = S.doc;
  if (!d || d.id !== S.id)
    return '<div class="loading"><span class="spinner"></span>Opening document…</div>';
  const topics = ["All", ...new Set(d.highlights.map((p) => p.topic))];
  const unitName = d.unit === "section" ? "Section" : "Page";
  return `<a class="crumb-back" href="#documents">${ico("arrow-left")} Document lab</a>${head(d.name, `${fmt(d.pageCount)} ${d.unit}s · ${fmt(d.words)} extracted words · ${fmt(d.readable)} readable ${d.unit}s`, `<div class="actions">${d.source ? external(d.source, "Original PDF", "btn") : ""}${d.private ? button("deleteDocForm", "Remove", "trash-2", "small-btn") : ""}</div>`)}<div class="doc-grid"><section class="panel pad"><div class="section-head"><h2>Research brief</h2><select class="select" id="docTopic" aria-label="Filter research topic">${options(topics, S.docTopic)}</select></div><p class="desc">Selected passages from the full document.</p>${
    d.highlights
      .filter((h) => S.docTopic === "All" || h.topic === S.docTopic)
      .map(
        (h) =>
          `<div class="passage"><strong class="pill">${esc(h.topic)}</strong><p class="space-top">${esc(h.text)}</p>${button("docPage", unitName + " " + h.page, "book-open", "small-btn", `data-page="${h.page}"`)}</div>`,
      )
      .join("") ||
    empty(
      "No thematic passages matched",
      "Search the complete document in the reader.",
      "scan-text",
    )
  }</section><section class="panel pad" id="docReader"><h2>Full-text reader</h2><form id="docSearchForm" class="row space-top"><input class="input" id="docQuery" value="${esc(S.docQuery)}" placeholder="Search the full document" aria-label="Search the full document"><button class="btn" aria-label="Search document">${ico("search")}</button></form><div id="docResults"></div><div class="read-controls"><button class="icon-button" data-action="docPage" data-page="${S.docPage - 1}" ${S.docPage === 1 ? "disabled" : ""} aria-label="Previous page">${ico("chevron-left")}</button><label>${unitName} <input class="input" id="pageNumber" style="width:67px;padding:4px 6px" type="number" min="1" max="${d.pageCount}" value="${S.docPage}"> of ${d.pageCount}</label><button class="icon-button" data-action="docPage" data-page="${S.docPage + 1}" ${S.docPage === d.pageCount ? "disabled" : ""} aria-label="Next page">${ico("chevron-right")}</button></div><div class="reader" id="pageText" aria-live="polite">Loading text…</div></section></div>`;
}
async function loadDocPage(page, scroll = false) {
  const d = S.doc;
  if (!d || page < 1 || page > d.pageCount || !Number.isInteger(page)) return;
  S.docPage = page;
  const res = await api(`/api/documents/${d.id}/pages?page=${page}`);
  if (S.route !== "reader" || S.id !== d.id || S.docPage !== page) return;
  $("#pageText").textContent = res.text || "This page has no extractable text.";
  $("#pageNumber").value = page;
  const b = $$(".read-controls button");
  b[0].dataset.page = page - 1;
  b[0].disabled = page === 1;
  b[1].dataset.page = page + 1;
  b[1].disabled = page === d.pageCount;
  if (scroll)
    $("#docReader").scrollIntoView({ block: "start", behavior: "smooth" });
}
async function searchDoc() {
  const q = $("#docQuery").value.trim(),
    id = S.id;
  S.docQuery = q;
  const target = $("#docResults");
  if (!q) {
    target.innerHTML = "";
    return;
  }
  target.innerHTML =
    '<div class="loading"><span class="spinner"></span>Searching…</div>';
  const res = await api(
    `/api/documents/${id}/pages?q=${encodeURIComponent(q)}`,
  );
  if (S.id !== id || q !== S.docQuery || !target.isConnected) return;
  target.innerHTML = `<div class="results"><p class="source-note">${res.total} matching ${S.doc.unit}${res.total === 1 ? "" : "s"}${res.total > 100 ? " · First 100 shown" : ""}</p>${res.results.map((p) => `<button class="link-row" data-action="docPage" data-page="${p.page}"><div><strong>${S.doc.unit === "section" ? "Section" : "Page"} ${p.page}</strong><small>${esc(p.text)}</small></div></button>`).join("")}</div>`;
}
async function uploadDoc(file) {
  if (!file) return;
  const target = $("#uploadStatus"),
    routeToken = S.activeToken;
  if (file.size > 60 * 1024 * 1024) {
    target.innerHTML =
      '<p class="notice danger space-top">Choose a document under 60 MB.</p>';
    return;
  }
  const body = new FormData();
  body.append("file", file);
  body.append("issue", $("#uploadIssue").value);
  target.innerHTML =
    '<div class="loading"><span class="spinner"></span>Reading and analyzing the full document…</div>';
  try {
    const doc = await api("/api/documents", { method: "POST", body });
    S.library = await api("/api/documents");
    if (S.route === "documents" && S.activeToken === routeToken) {
      S.doc = doc;
      location.hash = "reader/" + doc.id;
    }
  } catch (e) {
    target.innerHTML = `<p class="notice danger space-top">${esc(e.message)}</p>`;
  } finally {
    const input = $("#fileUpload");
    if (input) input.value = "";
  }
}
