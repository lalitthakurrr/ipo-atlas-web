"use strict";
const appleKeyboard = /mac|iphone|ipad|ipod/i.test(
  navigator.userAgentData?.platform || navigator.platform,
);
$(".search-trigger kbd").textContent = appleKeyboard ? "⌘ K" : "Ctrl K";

function setMenu(open) {
  const trigger = $(".mobile-menu");
  const wasOpen = document.body.classList.contains("menu-open");
  document.body.classList.toggle("menu-open", open);
  trigger.setAttribute("aria-expanded", String(open));
  trigger.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
  if (open) $('#navigation [aria-current="page"]')?.focus();
  else if (wasOpen && trigger.getClientRects().length) trigger.focus();
}
window.matchMedia("(max-width: 850px)").addEventListener("change", () => setMenu(false));

const renderers = {
  overview,
  explorer: listingView,
  archive: listingView,
  watchlist: listingView,
  calendar: calendarView,
  gmp: gmpView,
  compare: compareView,
  documents: documentView,
  issue: companyView,
  reader: readerView,
};
function render() {
  if (!S.market) return;
  const needsMarket = [
    "overview",
    "explorer",
    "issue",
    "compare",
    "gmp",
    "archive",
  ].includes(S.route);
  const publicArchive = globalThis.AtlasPublic && ["open-history", "public-filings"].includes(S.sourceStatus?.sourceMode);
  if (publicArchive && S.route === "overview") $("#main").innerHTML = publicOverview();
  else if (publicArchive && S.route === "archive") $("#main").innerHTML = publicArchiveView();
  else if (publicArchive && S.route === "gmp") $("#main").innerHTML = AtlasPublic.gmpView();
  else $("#main").innerHTML =
    needsMarket && !S.issues.length
      ? empty(
          "Waiting for market data",
          "The collector will publish the first usable snapshot here. Open Data sources to check its status.",
          "activity",
          button("sources", "Data sources", "database"),
        )
      : (renderers[S.route] || overview)();
  nav();
  icons();
}
function updateTable() {
  const t = $("#tracker");
  if (t) {
    t.outerHTML = tracker();
    icons();
  }
}
function renderMarket(payload) {
  S.market = payload;
  S.issues = payload.issues;
}
async function route() {
  let parts = location.hash
    .slice(1)
    .split("/")
    .map((v) => {
      try {
        return decodeURIComponent(v);
      } catch {
        return v;
      }
    });
  const next = parts[0] || "overview";
  const old = S.route + S.id,
    token = ++S.activeToken;
  S.route = Object.hasOwn(renderers, next) ? next : "overview";
  S.id = parts[1] || "";
  S.tab = parts[2] || "Overview";
  if (old !== S.route + S.id) {
    S.filter = "All";
    S.board = "All";
    S.query = "";
    S.sort = "Market status";
    S.filterOpen = false;
    S.page = 1;
    S.docPage = 1;
    S.docTopic = "All";
    S.docQuery = "";
    window.scrollTo(0, 0);
  }
  closeModal();
  setMenu(false);
  render();
  try {
    if (S.route === "issue" && find(S.id)?.needsDetails) {
      try {
        const row = await api("/api/archive/" + encodeURIComponent(S.id), {
          method: "POST",
        });
        const index = S.issues.findIndex((r) => r.id === row.id);
        S.issues[index] = row;
        if (token === S.activeToken) render();
      } catch (err) {
        if (token === S.activeToken)
          toast(
            "Showing the captured listing record. Full research is unavailable from the publisher.",
          );
      }
    }
    if (
      S.route === "documents" ||
      (S.route === "issue" && ["Overview", "Filings"].includes(S.tab))
    ) {
      const docs = await api("/api/documents");
      if (token === S.activeToken) {
        S.library = docs;
        if ($("#libraryItems"))
          $("#libraryItems").innerHTML = libraryItems(docs);
        if ($("#issuerLibrary"))
          $("#issuerLibrary").innerHTML = libraryItems(
            docs.filter((d) => d.issue === S.id),
            true,
          );
        if ($("#filingEvidence") && find(S.id))
          $("#filingEvidence").innerHTML = filingEvidence(find(S.id));
        icons();
      }
    }
    if (S.route === "reader") {
      const doc = await api("/api/documents/" + encodeURIComponent(S.id));
      if (token === S.activeToken) {
        S.doc = doc;
        const linkedPage = Number(parts[2]);
        if (
          Number.isInteger(linkedPage) &&
          linkedPage >= 1 &&
          linkedPage <= doc.pageCount
        )
          S.docPage = linkedPage;
        render();
        await loadDocPage(S.docPage);
      }
    }
    if (S.route === "issue" && find(S.id)) {
      const id = S.id;
      if (S.tab === "Market" && find(id).status === "Listed" && !S.tech[id]) {
        try {
          S.tech[id] = await api("/api/technicals/" + id);
        } catch (e) {
          S.tech[id] = { reason: e.message };
        }
        if (token === S.activeToken) render();
      }
      if (S.tab === "News & rumours" && !S.news[id]) {
        try {
          S.news[id] = await api("/api/news/" + id);
        } catch (e) {
          S.news[id] = { error: e.message };
        }
        if (token === S.activeToken) render();
      }
    }
  } catch (e) {
    if (token === S.activeToken)
      $("#main").innerHTML = empty(
        "Unable to open this resource",
        e.message,
        "circle-alert",
        '<a class="btn" href="#overview">Market overview</a>',
      );
    icons();
  }
}
function download(name, body, type) {
  const url = URL.createObjectURL(new Blob([body], { type })),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function exportRows() {
  const fields = [
    "Company",
    "Board",
    "Status",
    "Issue size (INR crore)",
    "Lower price (INR)",
    "Upper price (INR)",
    "GMP (INR)",
    "Subscription (x)",
    "Listing gain (%)",
    "Opens",
    "Closes",
    "Lists",
    "Source",
  ];
  const values = filteredRows().map((r) => [
    r.name,
    r.board,
    r.status,
    r.size,
    r.low,
    r.price,
    r.gmp,
    r.subscription,
    r.gain,
    r.open,
    r.close,
    r.listing,
    r.source,
  ]);
  const cell = (v) =>
    '"' +
    String(v ?? "")
      .replace(/^[=+@]/, "'$&")
      .replaceAll('"', '""') +
    '"';
  download(
    "ipo-atlas-" + S.route + ".csv",
    "\ufeff" +
      [fields, ...values].map((r) => r.map(cell).join(",")).join("\r\n"),
    "text/csv;charset=utf-8",
  );
}
function downloadBrief() {
  const r = find(S.id),
    info = findings(r);
  const content = [
    r.name + " | IPO research brief",
    "Snapshot " + dateFmt(S.market.asOf, true),
    "",
    r.about || "",
    "",
    `Board: ${r.board} | Status: ${r.status}`,
    `Price band: ${band(r)} | Issue size: ${amount(r.size)} | Lot: ${fmt(r.lot)} shares`,
    `Issue period: ${dateFmt(r.open, true)} – ${dateFmt(r.close, true)}`,
    `Reported GMP: ${rs(r.gmp)} | Subscription: ${r.subscription == null ? "—" : fmt(r.subscription) + "×"}`,
    "",
    "KEY RESEARCH POINTS",
    ...info.key.map((x) => "- " + x),
    "",
    "RISKS TO EXAMINE",
    ...info.risk.map((x) => "- " + x),
    "",
    "REPORTED FINANCIALS (INR CRORE)",
    ...(r.financials || []).map((x) => x.join(" | ")),
    "",
    "OBJECTS OF THE ISSUE",
    ...(r.objects || []).map(([s, v]) => s + (v ? " — ₹" + v + " Cr" : "")),
    "",
    "PRIMARY DOCUMENTS",
    ...(r.docs || []).map((d) => d.label + " — " + d.url),
    "",
    "Sources",
    r.source,
    r.secondarySource || "",
    r.gmpSource || "",
  ].join("\n");
  download(
    r.name.replace(/[\\/:*?"<>|]/g, "") + " - research brief.txt",
    content,
    "text/plain;charset=utf-8",
  );
}
function searchResults(q = "") {
  const records = orderRows(S.issues).filter((r) =>
    (r.name + " " + r.board + " " + (r.symbol || ""))
      .toLowerCase()
      .includes(q.toLowerCase()),
  );
  $("#searchResults").innerHTML =
    records
      .slice(0, 15)
      .map(
        (r) =>
          `<a class="link-row" href="#issue/${r.id}" data-action="closeNav">${mark(r)}<div><strong>${esc(r.name)}</strong><small>${esc(r.board)} · ${r.status}</small></div>${ico("arrow-up-right", "push")}</a>`,
      )
      .join("") ||
    empty(
      "No companies found",
      "Try a shorter name or browse the IPO explorer.",
      "search",
    );
  icons();
}
function openSearch() {
  modal(
    "Search IPOs",
    `<label class="input-icon">${ico("search")}<input class="input" id="globalQuery" autofocus placeholder="Search by company, board, or symbol" aria-label="Search IPOs"></label><div class="results" id="searchResults"></div>`,
  );
  searchResults();
  $("#globalQuery").focus();
}
function sources() {
  if (globalThis.AtlasPublic) return AtlasPublic.sources();
  const s = S.sourceStatus || {},
    state = sourceStatus();
  const publisher = S.market.source
    ? external(
        S.market.source,
        s.sourceMode === "feed" ? "Market feed publisher" : "InvestorGain",
        "text-link push",
      )
    : "";
  modal(
    "Market data & sources",
    `<div class="feed-status ${esc(state.tone)}"><span class="status-orb"></span><strong>${esc(state.label)}</strong></div><div class="status-details"><div><small>Market snapshot</small><strong>${esc(stampIST(S.market.asOf))}</strong></div><div><small>Last successful retrieval</small><strong>${esc(stampIST(s.lastSuccessAt))}</strong></div><div><small>Update schedule</small><strong>${s.autoRefresh ? "Every " + fmt(s.intervalMinutes) + " minutes" : "Manual"}</strong></div><div><small>Next scheduled check</small><strong>${s.autoRefresh ? esc(stampIST(s.nextAttemptAt)) : "Manual"}</strong></div></div>${s.outcome === "failed" ? '<p class="notice">The provider check failed. The last usable snapshot is still available.</p>' : ""}<div class="link-row"><div><strong>Offer terms & GMP</strong><small>GMP is an unofficial dealer indication. Quote timestamps come from the publisher.</small></div>${publisher}</div><div class="link-row"><div><strong>Issuer filings</strong><small>Original prospectuses and issue documents.</small></div>${external("https://www.sebi.gov.in/filings/public-issues.html", "SEBI", "text-link push")}</div><p class="source-note">${fmt(S.issues.length)} issues in coverage. ${s.pricesEnabled ? "Daily prices use Yahoo Finance." : ""} ${s.newsEnabled ? "Press links use Google News." : ""}${s.sourceMode === "publishers" ? " Historical listing records also use Groww." : ""}</p>${S.market.warnings?.length ? `<details class="source-note"><summary>${S.market.warnings.length} source updates need attention</summary><ul>${S.market.warnings.map((x) => "<li>" + esc(x) + "</li>").join("")}</ul></details>` : ""}${s.canRefresh ? button("refresh", "Check providers now", "refresh-cw", "btn space-top") : ""}`,
  );
}
function notifyDates() {
  const events = calendarEvents()
    .filter((e) => e.date >= dateKey())
    .slice(0, 8);
  S.eventRead = dateKey();
  saveLocal("eventRead", S.eventRead);
  $(".bell b").hidden = true;
  modal(
    "Upcoming market events",
    `<div class="results">${eventsList(events) || empty("No upcoming events", "Check the calendar for past dates.", "calendar")}</div><a class="btn space-top" href="#calendar" data-action="closeNav">Open calendar ${ico("arrow-right")}</a>`,
  );
}
async function action(a, b) {
  const v = b.dataset.value,
    r = b.dataset.id ? find(b.dataset.id) : find(S.id);
  switch (a) {
    case "menu":
      setMenu(!document.body.classList.contains("menu-open"));
      break;
    case "close":
    case "closeNav":
      closeModal();
      break;
    case "search":
      openSearch();
      break;
    case "events":
      notifyDates();
      break;
    case "sources":
      sources();
      break;
    case "workspace":
      workspaceDialog();
      break;
    case "issueWorkspaceKey":
      if (S.portable) {
        modal(
          "Replace workspace key",
          `<p class="body-text">Creating a new key expires the previous key. Devices already using this workspace stay connected.</p><div class="actions space-top">${button("confirmWorkspaceKey", "Replace key", "key-round", "btn primary")}${button("workspace", "Cancel", "", "btn")}</div>`,
        );
      } else await createWorkspaceKey(b);
      break;
    case "confirmWorkspaceKey":
      await createWorkspaceKey(b);
      break;
    case "copyKey": {
      const input = $("#newKey");
      try {
        await navigator.clipboard.writeText(input.value);
        toast("Workspace key copied");
      } catch {
        input.select();
        toast("Copy the selected key");
      }
      break;
    }
    case "openWorkspaceForm":
      openWorkspaceForm();
      break;
    case "leaveWorkspaceForm":
      modal(
        "Leave this workspace",
        `<p class="body-text">This browser will start a new private workspace. Keep your current access key to reopen your saved research.</p><div class="actions space-top">${button("leaveWorkspace", "Leave workspace", "log-out", "btn primary")}${button("workspace", "Go back", "", "btn")}</div>`,
      );
      break;
    case "leaveWorkspace":
      await busy(b, async () => {
        await api("/api/workspace/leave", { method: "POST" });
        location.hash = "overview";
        location.reload();
      });
      break;
    case "deleteDocForm":
      modal(
        "Remove this document",
        `<p class="body-text">Remove ${esc(S.doc?.name)} and its extracted text from this workspace?</p><div class="actions space-top">${button("deleteDoc", "Remove document", "trash-2", "btn primary")}${button("close", "Cancel", "", "btn")}</div>`,
      );
      break;
    case "deleteDoc":
      await busy(b, async () => {
        await api("/api/documents/" + encodeURIComponent(S.id), {
          method: "DELETE",
        });
        S.doc = null;
        location.hash = "documents";
      });
      break;
    case "exportCalendar":
      calendarFile();
      break;
    case "calScope":
      S.calSaved = !S.calSaved;
      render();
      break;
    case "refresh":
      await busy(b, async () => {
        await api("/api/refresh", { method: "POST" });
        closeModal();
        toast("Provider check requested");
        await checkStatus();
      });
      break;
    case "filter":
      S.filter = v;
      S.page = 1;
      updateTable();
      break;
    case "filters":
      if (S.route === "overview") {
        S.filterOpen = !S.filterOpen;
        updateTable();
      } else {
        modal(
          "Filter IPOs",
          `<div class="stack"><label class="field">Board<select id="modalBoard" class="select">${options(["All", "Mainboard", "SME"], S.board)}</select></label><label class="field">Sort by<select id="modalSort" class="select">${options(["Market status", "Largest issue", "Highest GMP %", "Listing gain", "Company A–Z"], S.sort)}</select></label>${button("applyFilters", "Apply filters", "check", "btn primary")}</div>`,
        );
      }
      break;
    case "applyFilters":
      S.board = $("#modalBoard").value;
      S.sort = $("#modalSort").value;
      S.page = 1;
      closeModal();
      updateTable();
      break;
    case "clearFilters":
      S.board = S.filter = "All";
      S.query = "";
      S.page = 1;
      updateTable();
      break;
    case "page":
      S.page += Number(b.dataset.delta);
      updateTable();
      break;
    case "period":
      S.period = parseInt(v, 10);
      $("#pulse").outerHTML = pulse();
      icons();
      break;
    case "save": {
      if (!r) break;
      const added = !S.watch.includes(r.id);
      b.disabled = true;
      try {
        applyWorkspace(
          await api("/api/workspace/watch/" + encodeURIComponent(r.id), {
            method: added ? "PUT" : "DELETE",
          }),
        );
      } finally {
        b.disabled = false;
      }
      render();
      toast(added ? "Saved to your watchlist" : "Removed from watchlist");
      break;
    }
    case "detailTab":
      location.hash = "issue/" + S.id + "/" + encodeURIComponent(v);
      break;
    case "export":
      exportRows();
      break;
    case "downloadBrief":
      downloadBrief();
      break;
    case "compareThis":
      S.compare = [
        S.id,
        ...orderRows(S.issues)
          .filter((x) => x.id !== S.id)
          .slice(0, 1)
          .map((x) => x.id),
      ];
      location.hash = "compare";
      break;
    case "addCompare":
      if (S.compare.length < Math.min(3, S.issues.length)) {
        S.compare.push(S.issues.find((x) => !S.compare.includes(x.id)).id);
        render();
      }
      break;
    case "removeCompare":
      S.compare.pop();
      render();
      break;
    case "calToday":
      S.calMonth = dateKey().slice(0, 7);
      render();
      break;
    case "month": {
      const dt = new Date(
        (S.calMonth || dateKey().slice(0, 7)) + "-01T12:00:00Z",
      );
      dt.setUTCMonth(dt.getUTCMonth() + Number(b.dataset.delta));
      S.calMonth = iso(dt).slice(0, 7);
      render();
      break;
    }
    case "calDay":
      modal(
        dateFmt(b.dataset.date, true),
        eventsList(
          calendarEvents().filter(
            (e) =>
              e.date === b.dataset.date &&
              (!S.calSaved || S.watch.includes(e.id)),
          ),
        ),
      );
      break;
    case "importDoc":
      await busy(b, async () => {
        const doc = await api(
          `/api/documents/import/${b.dataset.id}/${b.dataset.index}`,
          { method: "POST" },
        );
        S.doc = doc;
        if (b.isConnected) location.hash = "reader/" + doc.id;
      });
      break;
    case "docPage":
      await loadDocPage(Number(b.dataset.page), !b.closest("#docReader"));
      break;
    case "removeNote":
      {
        const note = S.notes[S.id]?.[Number(b.dataset.index)];
        if (note)
          applyWorkspace(
            await api("/api/workspace/notes/" + encodeURIComponent(note.id), {
              method: "DELETE",
            }),
          );
      }

      render();
      break;
    case "retryNews":
      delete S.news[S.id];
      await route();
      break;
  }
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-action]");
  if (b) {
    try {
      await action(b.dataset.action, b);
    } catch (err) {
      toast(err.message);
    }
    return;
  }
  const row = e.target.closest("[data-row]");
  if (row && !e.target.closest("a,button"))
    location.hash = "issue/" + row.dataset.row;
  if (e.target.id === "mobileScrim" || e.target.closest("#sidebar a"))
    setMenu(false);
});
$("#dialog").addEventListener("click", (e) => {
  if (e.target !== $("#dialog")) return;
  const r = e.target.getBoundingClientRect();
  if (
    e.clientX < r.left ||
    e.clientX > r.right ||
    e.clientY < r.top ||
    e.clientY > r.bottom
  )
    closeModal();
});
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.id === "globalQuery") searchResults(el.value);
  if (el.id === "tableQuery") {
    S.query = el.value;
    S.page = 1;
    const pos = el.selectionStart;
    updateTable();
    $("#tableQuery").focus();
    $("#tableQuery").setSelectionRange(pos, pos);
  }
  if (el.id === "lots") {
    const r = find(S.id),
      n = Number(el.value);
    $("#calcResult").innerHTML =
      Number.isInteger(n) && n >= (r.minLots || 1) && n <= 100000
        ? calcResult(r, n)
        : `<small>Enter a whole number from ${r.minLots || 1} to 100,000.</small>`;
  }
});
document.addEventListener("change", async (e) => {
  const el = e.target;
  try {
    if (["board", "sort"].includes(el.id)) {
      S[el.id] = el.value;
      S.page = 1;
      updateTable();
    }
    if (el.dataset.compare != null) {
      if (S.compare.includes(el.value)) {
        toast("Choose a different company for each column");
      } else {
        S.compare[Number(el.dataset.compare)] = el.value;
      }
      render();
    }
    if (el.id === "fileUpload") await uploadDoc(el.files[0]);
    if (el.id === "pageNumber") {
      await loadDocPage(Number(el.value));
      el.value = S.docPage;
    }
    if (el.id === "docTopic") {
      S.docTopic = el.value;
      render();
      await loadDocPage(S.docPage);
      if (S.docQuery) await searchDoc();
    }
  } catch (err) {
    toast(err.message);
  }
});
document.addEventListener("submit", async (e) => {
  if (e.target.id === "restoreWorkspace") {
    e.preventDefault();
    const form = e.target;
    await busy(form.querySelector("button"), async () => {
      await api("/api/workspace/open", {
        method: "POST",
        json: { key: new FormData(form).get("key") },
      });
      location.hash = "watchlist";
      location.reload();
    });
    return;
  }
  if (e.target.id === "docSearchForm") {
    e.preventDefault();
    try {
      await searchDoc();
    } catch (err) {
      toast(err.message);
    }
    return;
  }
  if (e.target.id === "noteForm") {
    e.preventDefault();
    const form = new FormData(e.target),
      url = new URL(form.get("source")),
      claim = String(form.get("claim")).trim();
    if (!claim || !["http:", "https:"].includes(url.protocol)) {
      toast("Enter a claim and a valid source link");
      return;
    }
    try {
      applyWorkspace(
        await api("/api/workspace/notes/" + encodeURIComponent(S.id), {
          method: "POST",
          json: { text: claim, url: url.href },
        }),
      );
      render();
    } catch (err) {
      toast(err.message);
      return;
    }
    toast("Claim saved with its source");
  }
});
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (S.market) openSearch();
  }
  if (e.key === "Escape" && !$("#dialog").open) setMenu(false);
  if (e.key === "Enter" && e.target.id === "globalQuery")
    $("#searchResults a")?.click();
  if ((e.key === "Enter" || e.key === " ") && e.target.id === "dropZone") {
    e.preventDefault();
    $("#fileUpload").click();
  }
});
for (const name of ["dragover", "dragleave", "drop"]) {
  document.addEventListener(name, (e) => {
    const zone = e.target.closest("#dropZone");
    if (!zone) return;
    e.preventDefault();
    zone.classList.toggle("drag", name === "dragover");
    if (name === "drop") uploadDoc(e.dataTransfer.files[0]);
  });
}
document.addEventListener("pointerover", (e) => {
  const t = e.target.closest("[data-tip]");
  if (!t) return;
  const host = t.closest(".chart-host"),
    box = host.getBoundingClientRect(),
    node = document.createElement("div");
  host.querySelector(".chart-tooltip")?.remove();
  node.className = "chart-tooltip";
  node.textContent = t.dataset.tip;
  node.style.left =
    Math.max(0, Math.min(e.clientX - box.left + 7, box.width - 115)) + "px";
  node.style.top = "8px";
  host.appendChild(node);
});
document.addEventListener("pointerout", (e) => {
  if (e.target.closest("[data-tip]"))
    e.target.closest(".chart-host")?.querySelector(".chart-tooltip")?.remove();
});
window.addEventListener("hashchange", route);
(async () => {
  try {
    const [marketData, status] = await Promise.all([
      api("/api/market"),
      api("/api/status"),
      loadWorkspace(),
    ]);
    renderMarket(marketData);
    S.sourceStatus = status;
    await route();
    window.setInterval(checkStatus, 60000);
    document.addEventListener("visibilitychange", checkStatus);
    window.addEventListener("focus", checkStatus);
  } catch (e) {
    $("#main").innerHTML = empty(
      "Market data unavailable",
      e.message,
      "circle-alert",
    );
    icons();
  }
})();
