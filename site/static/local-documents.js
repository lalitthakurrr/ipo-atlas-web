"use strict";

window.LocalFilings = (() => {
  const script = new URL(document.currentScript.src);
  const pdfAssets = new URL("assets/pdfjs/", script);
  const dbName = "ipo-atlas-filings:" + new URL(".", script).pathname;
  const maxChars = 12_000_000;
  const maxPages = 1800;
  const topics = {
    "Business model": ["our business model", "we operate", "we provide", "we manufacture", "we offer", "our company operates", "our business comprises"],
    "Financial performance": ["profit after tax", "total income", "revenue from operations", "net profit", "net loss", "operating cash flow"],
    "Risk factors": ["adversely affect", "material adverse", "we depend", "unable to", "we rely", "concentration", "adversely impact"],
    "Use of proceeds": ["net proceeds", "objects of the offer", "repayment of", "capital expenditure", "funding of capital", "propose to utilise"],
    "Debt & liquidity": ["outstanding borrowings", "debt obligations", "working capital", "indebtedness", "liquidity", "cash flows from"],
    "Governance & litigation": ["legal proceedings", "related party transactions", "material litigation", "promoters", "regulatory proceedings"],
  };
  let database;
  let processing = false;

  function openDatabase() {
    if (database) return database;
    database = new Promise((resolve, reject) => {
      const request = indexedDB.open(dbName, 1);
      request.onupgradeneeded = () => {
        request.result.createObjectStore("documents", { keyPath: "id" });
        request.result.createObjectStore("pages");
      };
      request.onerror = () => reject(new Error("Local document storage is unavailable in this browser."));
      request.onsuccess = () => {
        const db = request.result;
        db.onversionchange = () => {
          db.close();
          database = undefined;
        };
        resolve(db);
      };
    }).catch((error) => {
      database = undefined;
      throw error;
    });
    return database;
  }

  function readRequest(request) {
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  function commit(transaction) {
    return new Promise((resolve, reject) => {
      transaction.oncomplete = resolve;
      transaction.onabort = () => reject(
        new Error(transaction.error?.name === "QuotaExceededError"
          ? "Browser storage is full. Remove a document or free storage and try again."
          : "The browser could not save the library change. Try again."),
      );
    });
  }

  async function get(id) {
    const db = await openDatabase();
    const doc = await readRequest(db.transaction("documents").objectStore("documents").get(id));
    if (!doc) throw new Error("This document is unavailable in this browser.");
    return doc;
  }

  async function list() {
    const db = await openDatabase();
    const rows = await readRequest(db.transaction("documents").objectStore("documents").getAll());
    return rows.sort((a, b) => b.created.localeCompare(a.created)).map((doc) => ({
      id: doc.id, name: doc.name, issue: doc.issue, source: doc.source, created: doc.created,
      pageCount: doc.pageCount, private: true,
      evidence: doc.highlights.find((item) => item.topic === "Risk factors") || null,
    }));
  }

  const pageRange = (id) => IDBKeyRange.bound([id, 1], [id, maxPages]);

  async function remove(id) {
    const db = await openDatabase();
    const tx = db.transaction(["documents", "pages"], "readwrite");
    const done = commit(tx);
    tx.objectStore("documents").delete(id);
    tx.objectStore("pages").delete(pageRange(id));
    await done;
  }

  const flatten = (text) => text.replace(/\s+/g, " ").trim();

  async function pages(id, params = new URLSearchParams()) {
    const doc = await get(id);
    const query = flatten(params.get("q") || "");
    const db = await openDatabase();
    const store = db.transaction("pages").objectStore("pages");
    if (!query) {
      const page = Number(params.get("page") || 1);
      if (!Number.isInteger(page) || page < 1 || page > doc.pageCount)
        throw new Error("Page number is outside the document.");
      const text = await readRequest(store.get([id, page]));
      if (text === undefined) throw new Error("This document is unavailable in this browser.");
      return { page, text };
    }
    if (query.length > 200) throw new Error("Use a search phrase under 200 characters.");
    const needle = query.toLowerCase();
    return new Promise((resolve, reject) => {
      const results = [];
      let total = 0;
      const cursor = store.openCursor(pageRange(id));
      cursor.onerror = () => reject(cursor.error);
      cursor.onsuccess = () => {
        const item = cursor.result;
        if (!item) return resolve({ total, results });
        const line = flatten(item.value);
        const hit = line.toLowerCase().indexOf(needle);
        if (hit !== -1) {
          total++;
          if (results.length < 100) results.push({
            page: item.key[1], text: line.slice(Math.max(0, hit - 95), hit + needle.length + 165),
          });
        }
        item.continue();
      };
    });
  }

  function splitText(bytes) {
    const text = new TextDecoder().decode(bytes).trim();
    if (text.length > maxChars) throw new Error("Split this document into smaller volumes.");
    if (text.includes("\f")) return text.split("\f");
    const chunks = [];
    for (let start = 0; start < text.length; start += 6400) chunks.push(text.slice(start, start + 6400));
    return chunks;
  }

  async function readPdf(bytes) {
    const pdfjs = await import(new URL("pdf.min.mjs", pdfAssets).href);
    pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdf.worker.min.mjs", pdfAssets).href;
    const task = pdfjs.getDocument({
      data: bytes, disableWorkerRendering: true, enableXfa: false, useWasm: false, verbosity: 0,
    });
    let timer;
    async function extract() {
      const pdf = await task.promise;
      if (pdf.numPages > maxPages) throw new Error("Split documents longer than 1,800 pages into volumes.");
      const result = [];
      let chars = 0;
      for (let number = 1; number <= pdf.numPages; number++) {
        const page = await pdf.getPage(number);
        const reader = page.streamTextContent().getReader();
        const parts = [];
        try {
          while (true) {
            const chunk = await reader.read();
            if (chunk.done) break;
            for (const item of chunk.value.items) {
              if (typeof item.str !== "string") continue;
              chars += item.str.length + 1;
              if (chars > maxChars) throw new Error("Split this filing into smaller volumes.");
              parts.push(item.str, item.hasEOL ? "\n" : " ");
            }
          }
        } finally {
          reader.releaseLock();
          page.cleanup();
        }
        result.push(parts.join("").trim());
      }
      return result;
    }
    try {
      return await Promise.race([extract(), new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error("Reading timed out. Try a smaller volume.")), 120_000);
      })]);
    } catch (error) {
      if (error.name === "PasswordException") throw new Error("Unlock the PDF before adding it.");
      if (error.name === "InvalidPDFException") throw new Error("This PDF could not be read. Try another copy.");
      throw error;
    } finally {
      clearTimeout(timer);
      await task.destroy();
    }
  }

  function scorePassages(text, page, picks) {
    const best = new Map();
    for (const sentence of text.split(/(?<=[.!?])\s+(?=[A-Z₹“(\d])/u)) {
      if (sentence.length < 45 || sentence.length > 690 || sentence.includes("..")) continue;
      const lower = sentence.toLowerCase();
      if (/refer to the section|following table|as defined|table below|is defined as/.test(lower)) continue;
      for (const [topic, terms] of Object.entries(topics)) {
        const hits = terms.filter((term) => lower.includes(term)).length;
        if (!hits) continue;
        let score = hits * 3;
        if (/^(We |Our |The [Cc]ompany |If we |As of )/.test(sentence)) score += 2;
        if (sentence.length >= 80 && sentence.length <= 460) score++;
        if (topic === "Financial performance" && /\d/.test(sentence)) score += 3;
        if (!best.has(topic) || score > best.get(topic).score)
          best.set(topic, { topic, page, text: sentence, score });
      }
    }
    for (const [topic, candidate] of best) picks.get(topic).push(candidate);
  }

  async function summarize(textPages) {
    let words = 0, readable = 0;
    const picks = new Map(Object.keys(topics).map((key) => [key, []]));
    for (let i = 0; i < textPages.length; i++) {
      const text = flatten(textPages[i]);
      if (text) words += text.split(" ").length;
      if (text.length > 30) readable++;
      scorePassages(text, i + 1, picks);
      if (i && i % 32 === 0) await new Promise((resolve) => setTimeout(resolve, 0));
    }
    if (!readable) throw new Error("No readable text was found. Choose a searchable or OCR-processed copy.");
    const highlights = [];
    for (const candidates of picks.values()) {
      const seen = new Set();
      candidates.sort((a, b) => b.score - a.score || a.page - b.page);
      for (const { topic, page, text } of candidates) {
        const key = text.slice(0, 80).toLowerCase();
        if (seen.has(key)) continue;
        seen.add(key);
        highlights.push({ topic, page, text });
        if (seen.size === 3) break;
      }
    }
    return { pageCount: textPages.length, words, readable, highlights };
  }

  async function digest(data) {
    return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", data)),
      (byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  async function upload(file, issue = null) {
    if (!(file instanceof Blob) || !file.name) throw new Error("Choose a PDF or a UTF-8 text file.");
    if (file.size > 60 * 1024 * 1024) throw new Error("Choose a document under 60 MB.");
    if (processing) throw new Error("A filing is being read. Try again when it finishes.");
    processing = true;
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      const signature = await digest(bytes);
      const id = (await digest(new TextEncoder().encode(signature + "\0" + (issue || "")))).slice(0, 32);
      const db = await openDatabase();
      const previous = await readRequest(db.transaction("documents").objectStore("documents").get(id));
      if (previous) return previous;
      const txt = /\.txt$/i.test(file.name);
      if (!txt && !new TextDecoder().decode(bytes.subarray(0, 1024)).trimStart().startsWith("%PDF-"))
        throw new Error("Choose a PDF or a UTF-8 text file.");
      const textPages = txt ? splitText(bytes) : await readPdf(bytes);
      if (textPages.length > maxPages) throw new Error("Split documents longer than 1,800 pages into volumes.");
      const summary = await summarize(textPages);
      const doc = {
        id, name: file.name, issue: issue || null, source: null, created: new Date().toISOString(),
        private: true, unit: txt ? "section" : "page", ...summary,
      };
      const tx = db.transaction(["documents", "pages"], "readwrite");
      const done = commit(tx);
      const docs = tx.objectStore("documents");
      const existing = docs.get(id);
      existing.onsuccess = () => {
        if (existing.result) return;
        const pageStore = tx.objectStore("pages");
        textPages.forEach((text, i) => pageStore.put(text, [id, i + 1]));
        docs.put(doc);
      };
      await done;
      return existing.result || doc;
    } finally {
      processing = false;
    }
  }

  return Object.freeze({ list, get, pages, remove, upload });
})();
