"use strict";
function applyWorkspace(value) {
  S.watch = value.watch;
  S.notes = value.notes;
  S.portable = value.portable;
}
async function loadWorkspace() {
  const account = await api("/api/workspace");
  applyWorkspace(account);
  const oldWatch = local("watch", []),
    oldNotes = local("notes", {});
  if (oldWatch.length || Object.keys(oldNotes).length) {
    applyWorkspace(
      await api("/api/workspace/import", {
        method: "POST",
        json: { watch: oldWatch, notes: oldNotes },
      }),
    );
    localStorage.removeItem("atlas-watch");
    localStorage.removeItem("atlas-notes");
  }
}
function workspaceDialog() {
  if (globalThis.AtlasPublic) return AtlasPublic.workspace();
  const notes = Object.values(S.notes).reduce((s, r) => s + r.length, 0);
  modal(
    "Your research workspace",
    `<div class="workspace-intro"><span class="workspace-symbol">${ico("fingerprint")}</span><div><strong>Private research desk</strong><p>Your bookmarks, research notes, and uploaded filings belong to this workspace.</p></div></div><div class="workspace-totals"><a href="#watchlist" data-action="closeNav"><b>${S.watch.length}</b> saved IPOs ${ico("arrow-up-right")}</a><span><b>${notes}</b> research notes</span></div><section class="access-section"><h3>Access on another device</h3><p class="desc">${S.portable ? "Use your saved access key to open this workspace on another device." : "Create an access key to return to this research after switching devices or clearing cookies."}</p>${button("issueWorkspaceKey", S.portable ? "Replace access key" : "Create access key", "key-round", "btn space-top")}</section><div class="actions space-top">${button("openWorkspaceForm", "Open another workspace", "folder-open", "small-btn")}${button("leaveWorkspaceForm", "Leave this workspace", "log-out", "small-btn")}</div>`,
  );
}
function keyResult(value) {
  modal(
    "Save your workspace key",
    `<p class="body-text">Keep this key in your password manager. Anyone with the key can open your private research. This is the only time the full key is displayed.</p><label class="field space-top">Workspace access key<input class="input access-key" id="newKey" readonly value="${esc(value)}" autocomplete="off" spellcheck="false"></label><div class="actions space-top">${button("copyKey", "Copy key", "copy", "btn primary")}${button("close", "Done", "", "btn")}</div>`,
  );
}
async function createWorkspaceKey(btn) {
  await busy(btn, async () => {
    const data = await api("/api/workspace/key", { method: "POST" });
    S.portable = true;
    keyResult(data.key);
  });
}
function openWorkspaceForm() {
  modal(
    "Open a workspace",
    `<form id="restoreWorkspace" class="stack"><label class="field">Workspace access key<input class="input" name="key" type="password" required autocomplete="off" placeholder="atlas_…"></label><p class="desc">This browser will switch to the workspace linked to the key. Save the current workspace’s key if you plan to return.</p><button class="btn primary">Open workspace</button></form>`,
  );
}
function sourceStatus() {
  const s = S.sourceStatus || {},
    stamp = s.lastSuccessAt || S.market?.asOf;
  if (s.sourceMode === "open-history" && !s.stale)
    return { label: "Historical listings", tone: "current" };
  if (s.outcome === "running")
    return { label: "Checking providers", tone: "working" };
  if (s.outcome === "failed" || s.stale)
    return { label: "Update delayed", tone: "delayed" };
  if (s.warnings) return { label: "Partial update", tone: "delayed" };
  return {
    label: stamp ? "Market data updated" : "Awaiting market data",
    tone: "current",
  };
}
function stampIST(value) {
  return value
    ? new Date(value).toLocaleString("en-GB", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      }) + " IST"
    : "Pending";
}
function freshness() {
  const s = S.sourceStatus || {},
    status = sourceStatus();
  if (!s.stale && s.outcome !== "failed" && !s.warnings) return "";
  const message =
    s.outcome === "failed"
      ? "The latest refresh failed."
      : s.stale
        ? "The market snapshot is delayed."
        : "Some sources returned partial data.";
  return `<div class="freshness-warning">${ico("clock-3")}<span>${message} Snapshot from ${esc(stampIST(S.market.asOf))}.</span><button class="text-link" data-action="sources">Details</button></div>`;
}
function currentDay() {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}
let statusInFlight = false,
  marketPending = false,
  lastToday = currentDay();
async function checkStatus() {
  if (statusInFlight || document.hidden || !S.market) return;
  statusInFlight = true;
  try {
    const status = await api("/api/status"),
      previous = S.sourceStatus || {};
    const changed = previous.version !== status.version,
      today = currentDay(),
      dateChanged = today !== lastToday;
    lastToday = today;
    if (changed) {
      renderMarket(await api("/api/market"));
      marketPending = true;
    }
    S.sourceStatus = status;
    const editing =
      $("dialog[open]") ||
      document.activeElement?.closest("input,textarea,select");
    const refreshable = [
      "overview",
      "explorer",
      "calendar",
      "watchlist",
      "gmp",
      "archive",
      "compare",
      "issue",
    ].includes(S.route);
    if (
      !editing &&
      refreshable &&
      (marketPending ||
        dateChanged ||
        status.outcome !== previous.outcome ||
        status.stale !== previous.stale)
    ) {
      render();
      marketPending = false;
    } else {
      nav();
      icons();
    }
  } catch {
    /* Keep the displayed snapshot available while the connection recovers. */
  } finally {
    statusInFlight = false;
  }
}
function issueChanges() {
  if (S.market.changes?.length)
    return S.market.changes.filter((c) => find(c.id)).slice(0, 4);
  return S.issues
    .filter((r) => r.status !== "Listed" && r.history?.length >= 2)
    .map((r) => {
      const [a, b] = r.history.slice(-2);
      return {
        id: r.id,
        field: "GMP",
        before: a.value,
        after: b.value,
        date: b.date,
      };
    })
    .filter((c) => c.before !== c.after)
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 4);
}
function marketBrief() {
  const changes = issueChanges(),
    upcoming = calendarEvents()
      .filter((e) => e.date >= currentDay())
      .slice(0, 4);
  function change(c) {
    const fmtVal = (v) =>
      c.field === "GMP"
        ? rs(v)
        : c.field.includes("date")
          ? dateFmt(v)
          : String(v ?? "");
    return `<a class="link-row" href="#issue/${esc(c.id)}${c.field === "GMP" ? "/Market" : ""}">${mark(find(c.id))}<div><strong>${esc(find(c.id).name)}</strong><small>${esc(c.field)} · ${dateFmt(c.date)}</small></div><span class="change-value">${c.before == null ? "Added" : esc(fmtVal(c.before)) + " → " + esc(fmtVal(c.after))}</span></a>`;
  }
  return `<div class="grid2 space-top"><section class="panel pad"><div class="section-head"><h2>Market changes</h2>${ico("activity")}</div>${changes.length ? changes.map(change).join("") : '<p class="desc space-top">The next reported change to a premium, status, or deadline will appear here.</p>'}</section><section class="panel pad"><div class="section-head"><h2>Coming up</h2><a class="text-link" href="#calendar">Calendar ${ico("arrow-up-right")}</a></div>${upcoming.length ? eventsList(upcoming) : '<p class="desc space-top">No future dates are available in the latest schedule.</p>'}</section></div>`;
}
function calendarFile() {
  const month = S.calMonth || currentDay().slice(0, 7);
  const records = calendarEvents().filter(
    (e) => e.date.startsWith(month) && (!S.calSaved || S.watch.includes(e.id)),
  );
  if (!records.length) {
    toast("No events in this calendar selection");
    return;
  }
  const escapeICS = (s) =>
    String(s)
      .replaceAll("\\", "\\\\")
      .replaceAll("\r", "")
      .replaceAll("\n", "\\n")
      .replaceAll(",", "\\,")
      .replaceAll(";", "\\;");
  const stamp = new Date()
    .toISOString()
    .replace(/[-:]/g, "")
    .replace(/\.\d+Z/, "Z");
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//IPO Atlas//Indian IPO calendar//EN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
  ];
  for (const event of records) {
    const end = new Date(event.date + "T12:00:00Z");
    end.setUTCDate(end.getUTCDate() + 1);
    lines.push(
      "BEGIN:VEVENT",
      `UID:${event.id}-${event.kind}@ipoatlas.calendar`,
      `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${event.date.replaceAll("-", "")}`,
      `DTEND;VALUE=DATE:${iso(end).replaceAll("-", "")}`,
      `SUMMARY:${escapeICS(event.name + " · " + event.label)}`,
      `DESCRIPTION:${escapeICS("Source: " + find(event.id).source)}`,
      "END:VEVENT",
    );
  }
  lines.push("END:VCALENDAR");
  const encoder = new TextEncoder();
  function fold(line) {
    let result = "",
      bytes = 0;
    for (const char of line) {
      const size = encoder.encode(char).length;
      if (bytes + size > 75) {
        result += "\r\n ";
        bytes = 1;
      }
      result += char;
      bytes += size;
    }
    return result;
  }
  download(
    `ipo-atlas-${month}.ics`,
    lines.map(fold).join("\r\n") + "\r\n",
    "text/calendar;charset=utf-8",
  );
  toast("Calendar file exported");
}
