"use strict";

globalThis.LocalWorkspace = (() => {
  const prefix = "/api/workspace";
  // Pages projects can share an origin but deploy under different directories.
  const databaseName = "ipo-atlas-workspace:" + new URL(".", document.baseURI).pathname;
  let connection;

  function database() {
    if (!connection) {
      connection = new Promise((resolve, reject) => {
        const open = indexedDB.open(databaseName, 1);
        open.onupgradeneeded = () => open.result.createObjectStore("workspace");
        open.onsuccess = () => {
          const db = open.result;
          db.onversionchange = () => {
            db.close();
            connection = undefined;
          };
          resolve(db);
        };
        open.onerror = () => reject(open.error);
      }).catch((error) => {
        connection = undefined;
        throw error;
      });
    }
    return connection;
  }

  function state(saved) {
    return {
      watch: saved?.watch || [],
      notes: Object.assign(Object.create(null), saved?.notes),
      portable: false,
    };
  }

  function issue(value) {
    if (typeof value !== "string" || !/^[a-zA-Z0-9_-]{1,140}$/.test(value)) {
      throw new Error("Invalid issuer.");
    }
    return value;
  }

  function noteFields(note) {
    const text = typeof note?.text === "string" ? note.text.trim() : "";
    if (!text || text.length > 1500) throw new Error("Enter a claim of up to 1,500 characters.");
    try {
      const url = new URL(note.url);
      if (typeof note.url === "string" && note.url.length <= 2048 && url.hostname &&
          ["http:", "https:"].includes(url.protocol)) {
        return { text, url: note.url };
      }
    } catch {
      // Show the same validation message for incomplete and unsupported links.
    }
    throw new Error("Enter an HTTP or HTTPS source link.");
  }

  function importRecords(current, payload) {
    const { watch = [], notes = {} } = payload;
    if (!Array.isArray(watch) || watch.length > 2000 || !notes || typeof notes !== "object" ||
        Array.isArray(notes) || Object.keys(notes).length > 2000) {
      throw new Error("Invalid browser workspace.");
    }
    current.watch = [...new Set([...current.watch, ...watch.map(issue)])];
    for (const [id, records] of Object.entries(notes)) {
      issue(id);
      if (!Array.isArray(records)) throw new Error("Invalid saved notes.");
      const group = current.notes[id] ||= [];
      const identity = (note) => JSON.stringify([note.text, note.url, note.date]);
      const known = new Set(group.map(identity));
      for (const old of records) {
        const fields = noteFields(old);
        const created = typeof old.date === "string" ? Date.parse(old.date) : NaN;
        if (!Number.isFinite(created)) throw new Error("Invalid saved note date.");
        const note = { ...fields, date: new Date(created).toISOString() };
        const key = identity(note);
        if (!known.has(key)) {
          group.push({ ...note, id: crypto.randomUUID() });
          known.add(key);
        }
      }
      group.sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));
    }
  }

  function edit(current, route, method, options) {
    const [section, id, ...rest] = route.split("/");
    if (rest.length) throw new Error("Unknown workspace action.");
    const payload = options.json ?? (options.body ? JSON.parse(options.body) : {});
    if (section === "import" && !id && method === "POST") {
      importRecords(current, payload);
      return;
    }
    if (section === "watch" && ["PUT", "DELETE"].includes(method)) {
      issue(id);
      if (method === "DELETE") current.watch = current.watch.filter((key) => key !== id);
      else if (!current.watch.includes(id)) current.watch.push(id);
      return;
    }
    if (section === "notes" && method === "POST") {
      issue(id);
      const fields = noteFields(payload);
      (current.notes[id] ||= []).unshift({
        ...fields, id: crypto.randomUUID(), date: new Date().toISOString(),
      });
      return;
    }
    if (section === "notes" && id && method === "DELETE") {
      for (const [issuer, rows] of Object.entries(current.notes)) {
        const remaining = rows.filter((note) => note.id !== id);
        if (remaining.length) current.notes[issuer] = remaining;
        else delete current.notes[issuer];
      }
      return;
    }
    if (["key", "open", "leave"].includes(section)) {
      throw new Error("This edition saves your workspace in the current browser.");
    }
    throw new Error("Unknown workspace action.");
  }

  async function request(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const read = path === prefix && method === "GET";
    if (!read && (!path.startsWith(prefix + "/") || method === "GET")) {
      throw new Error("Unknown workspace action.");
    }
    let db;
    try {
      db = await database();
    } catch {
      if (read) return state();
      throw new Error("Allow site storage in this browser to save IPOs and notes.");
    }
    return new Promise((resolve, reject) => {
      // One transaction covers the entire change, including legacy imports.
      const transaction = db.transaction("workspace", read ? "readonly" : "readwrite");
      const store = transaction.objectStore("workspace");
      const get = store.get("current");
      let current;
      get.onsuccess = () => {
        try {
          current = state(get.result);
          if (!read) {
            edit(current, path.slice(prefix.length + 1), method, options);
            store.put(current, "current");
          }
        } catch (error) {
          transaction.abort();
          reject(error);
        }
      };
      transaction.oncomplete = () => resolve(current);
      transaction.onabort = () => reject(new Error("The browser could not access workspace storage."));
    });
  }

  return { request };
})();
