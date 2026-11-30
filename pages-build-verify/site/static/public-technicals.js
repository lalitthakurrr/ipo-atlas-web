"use strict";
(() => {
  const tables = new Map();
  const months = ["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"];
  function columns(line) {
    return (line.match(/(?:"(?:[^"]|"")*"|[^,]*)(?:,|$)/g) || [])
      .filter(Boolean).map(cell => cell.replace(/,$/,"").trim().replace(/^"(.*)"$/,"$1").replaceAll('""','"').trim());
  }
  function tradingDay(value) {
    let year, month, day;
    const isoDate = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
    const nseDate = /^(\d{1,2})[- /]([A-Za-z]{3}|\d{1,2})[- /](\d{4})$/.exec(value);
    if (isoDate) [,year,month,day] = isoDate;
    else if (nseDate) {
      [,day,month,year] = nseDate;
      if (/^[A-Za-z]/.test(month)) month = months.indexOf(month.toLowerCase()) + 1;
    } else return null;
    const date = new Date(Date.UTC(+year,+month-1,+day));
    return date.getUTCFullYear() === +year && date.getUTCMonth() === +month-1 && date.getUTCDate() === +day ? date.toISOString().slice(0,10) : null;
  }
  function prices(text, symbol) {
    const [first,...rows] = text.trim().replace(/^\uFEFF/,"").split(/\r?\n/);
    const header = columns(first).map(v => v.toLowerCase().replace(/[\s_]+/g,""));
    const dateCol = header.findIndex(h=>["date","timestamp","chtimestamp"].includes(h));
    const closeCol = header.findIndex(h=>["close","closingprice","closeprice","chclosingprice"].includes(h));
    const symbolCol = header.findIndex(h=>["symbol","chsymbol"].includes(h));
    if (dateCol < 0 || closeCol < 0) throw Error("Include Date and Close columns from the same security.");
    const values = new Map(), today = currentDay();
    for (const row of rows.filter(s=>s.trim())) {
      const fields = columns(row);
      if (symbolCol >= 0 && symbol && fields[symbolCol]?.toUpperCase() !== symbol) continue;
      const date = tradingDay(fields[dateCol] || ""), raw = (fields[closeCol] || "").replaceAll(",","");
      const value = Number(raw);
      if (!date || date > today || !Number.isFinite(value) || value <= 0) throw Error("Check the dates and positive closing prices in the file.");
      if (values.has(date) && values.get(date) !== value) throw Error("Two different closing prices appear for the same date.");
      values.set(date,value);
    }
    const series = [...values].sort(([a],[b])=>a.localeCompare(b)).map(([date,value])=>({date,value}));
    if (series.length < 2) throw Error("Include at least two daily closes for this security.");
    const average = n => series.length<n ? null : series.slice(-n).reduce((sum,p)=>sum+p.value,0)/n;
    let volatility = null;
    if (series.length >= 21) {
      const window = series.slice(-21), returns = window.slice(1).map((p,i)=>Math.log(p.value/window[i].value));
      const mean = returns.reduce((a,b)=>a+b,0)/returns.length;
      volatility = Math.sqrt(252 * returns.reduce((s,r)=>s+(r-mean)**2,0)/(returns.length-1))*100;
    }
    return {series,sma20:average(20),sma50:average(50),volatility};
  }
  function panel(row) {
    const data = tables.get(row.id);
    return '<div class="space-top"><h3>Analyze daily closes</h3><p class="desc">Open a daily price CSV with Date and Close columns. Calculations run in this tab. Moving averages require 20 or 50 sessions.</p>' +
      '<label class="btn space-top">Choose price CSV<input type="file" class="sr-only" id="priceFile" accept=".csv,text/csv"></label><p id="priceMessage" role="status" class="source-note"></p>' +
      (data ? '<p class="desc">'+fmt(data.series.length)+' sessions through '+dateFmt(data.series.at(-1).date,true)+'</p><div class="metric-grid space-top">'+metric("Latest close",rs(data.series.at(-1).value))+metric("20-day SMA",rs(data.sma20))+metric("50-day SMA",rs(data.sma50))+metric("20-day annualized volatility",data.volatility == null ? "—" : fmt(data.volatility)+"%")+'</div>'+chart([{name:row.symbol||row.name,data:data.series.slice(-180)}],{legend:false,days:3650}) : '')+'</div>';
  }
  document.addEventListener("change", async event => {
    if (event.target.id !== "priceFile") return;
    const row = find(S.id), file = event.target.files[0];
    if (!row || !file) return;
    try {
      if (file.size > 2_000_000) throw Error("Choose a CSV smaller than 2 MB.");
      tables.set(row.id,prices(await file.text(),row.symbol));
      if (S.id === row.id && S.tab === "Market") render();
    } catch (err) {
      if (S.id === row.id && $("#priceMessage")) $("#priceMessage").textContent = err.message;
    }
  });
  globalThis.PublicTechnicals = {panel};
})();
