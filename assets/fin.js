/* Financials & Filings tab: 10 years of SEC XBRL financials (Yahoo fills gaps), searchable SEC filings,
   income-statement flow for any quarter, valuation history, short interest (FINRA), 13F holders (SEC data sets),
   earnings surprises, and a one-click share card for any number, chart or filing.
   Data: data/sec/{summary,universe}.json and data/sec/{fin,filings,yf,short,13f}/<T>.json (built by sec_engine.py,
   short_engine.py and f13_engine.py in GitHub Actions). */
"use strict";
const FIN = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const D = {}; const charts = {};
  let SUM = null, UNI = null, sym = null, view = "screen", freq = "q", yoy = false, rowSel = {}, uf = "all", usort = { k: "mcap", dir: -1 }, built = false;
  let flt = { form: "all", q: "", year: "all", show: 200 };
  const VIEWS = [["report", "Report"], ["overview", "Overview"], ["an", "Analytics"], ["is", "Income statement"], ["bs", "Balance sheet"], ["cf", "Cash flow"], ["stats", "Valuation"],
    ["flow", "Income flow"], ["filings", "Filings"], ["short", "Short interest"], ["own", "13F holders"], ["earn", "Earnings"]];
  const COL = { blue: "#5AA9E6", green: "#34C289", red: "#E06A50", gold: "#D2A93F", violet: "#8C7BE0", teal: "#2FA36B", grey: "#8A9A92", grid: "rgba(255,255,255,.05)", tick: "#5F7169" };

  /* ---------- formatting */
  const CUR = { USD: "$", EUR: "€", GBP: "£", JPY: "¥", CNY: "¥", TWD: "NT$", DKK: "kr ", CHF: "CHF ", CAD: "C$", INR: "₹", KRW: "₩", AUD: "A$", BRL: "R$", HKD: "HK$" };
  const sym$ = c => CUR[c] ?? (c ? c + " " : "$");
  function big(v, c) {
    if (v == null || !Number.isFinite(v)) return "—";
    const a = Math.abs(v), s = v < 0 ? "−" : "", p = c === null ? "" : sym$(c || "USD");
    const f = a >= 1e12 ? (a / 1e12).toFixed(2) + "T" : a >= 1e9 ? (a / 1e9).toFixed(2) + "B" : a >= 1e6 ? (a / 1e6).toFixed(1) + "M" : a >= 1e3 ? (a / 1e3).toFixed(1) + "K" : a.toFixed(2);
    return s + p + f;
  }
  const pct = (v, d = 1) => v == null || !Number.isFinite(v) ? "—" : (v * 100).toFixed(d) + "%";
  const num = (v, d = 2) => v == null || !Number.isFinite(v) ? "—" : v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
  const cls = v => v == null || !Number.isFinite(v) ? "flat" : v > 0 ? "pos" : v < 0 ? "neg" : "flat";
  const sgnPct = v => v == null || !Number.isFinite(v) ? "—" : (v > 0 ? "+" : "") + (v * 100).toFixed(1) + "%";

  async function J(p) { try { return await BMR.json(p); } catch (e) { return null; } }
  async function loadCo(t) {
    if (D[t]) return D[t];
    const [fin, fil, yf, sh, own, an, rep] = await Promise.all([J(`data/sec/fin/${t}.json`), J(`data/sec/filings/${t}.json`), J(`data/sec/yf/${t}.json`),
      J(`data/sec/short/${t}.json`), J(`data/sec/13f/${t}.json`), J(`data/sec/an/${t}.json`), J(`data/sec/rep/${t}.json`)]);
    D[t] = { fin, fil, yf, sh, own, an, rep };
    return D[t];
  }

  /* ---------- statement row definitions */
  const ROWS = {
    is: [["rev", "Revenue", "m"], ["revg", "Revenue growth YoY", "g:rev"], ["cogs", "Cost of revenue", "m"], ["gp", "Gross profit", "m"], ["gm", "Gross margin", "r:gp/rev"],
      ["rnd", "Research & development", "m"], ["sga", "Selling, general & admin", "m"], ["opex", "Operating expenses", "m"], ["opi", "Operating income", "m"],
      ["om", "Operating margin", "r:opi/rev"], ["ebitda", "EBITDA", "c:ebitda"], ["intexp", "Interest expense", "m"], ["pti", "Pretax income", "m"],
      ["tax", "Income tax", "m"], ["ni", "Net income", "m"], ["nm", "Net margin", "r:ni/rev"], ["eps", "EPS basic", "ps"], ["epsd", "EPS diluted", "ps"],
      ["epsg", "EPS growth YoY", "g:epsd"], ["shd", "Diluted shares", "sh"], ["sbc", "Stock-based comp", "m"]],
    bs: [["cash", "Cash & equivalents", "m"], ["sti", "Short-term investments", "m"], ["recv", "Receivables", "m"], ["inv", "Inventory", "m"],
      ["ca", "Current assets", "m"], ["ppe", "Property, plant & equipment", "m"], ["gw", "Goodwill", "m"], ["ta", "Total assets", "m"],
      ["cl", "Current liabilities", "m"], ["std", "Short-term debt", "m"], ["ltd", "Long-term debt", "m"], ["tl", "Total liabilities", "m"],
      ["eq", "Shareholders' equity", "m"], ["netcash", "Net cash (debt)", "c:netcash"], ["de", "Debt / equity", "c:de"], ["cr", "Current ratio", "c:cr"],
      ["so", "Shares outstanding", "sh"], ["bvps", "Book value per share", "c:bvps"]],
    cf: [["ocf", "Operating cash flow", "m"], ["capex", "Capital expenditure", "m"], ["fcf", "Free cash flow", "c:fcf"], ["fcfm", "FCF margin", "c:fcfm"],
      ["da", "Depreciation & amortization", "m"], ["sbc", "Stock-based comp", "m"], ["acq", "Acquisitions", "m"], ["icf", "Investing cash flow", "m"],
      ["bb", "Share buybacks", "m"], ["div", "Dividends paid", "m"], ["ret", "Returned to shareholders", "c:ret"], ["debtiss", "Debt issued", "m"],
      ["debtrep", "Debt repaid", "m"], ["fcf_fin", "Financing cash flow", "m"], ["dps", "Dividend per share", "ps"]],
  };
  const LABEL = {}; Object.values(ROWS).flat().forEach(r => LABEL[r[0]] = r[1]);
  const PCT_ROWS = new Set(["revg", "gm", "om", "nm", "epsg", "fcfm"]);
  const RATIO_ROWS = new Set(["de", "cr"]);

  function block(fin, f) { return (fin || {})[f === "a" ? "annual" : "quarterly"] || { p: [], m: {} }; }
  function series(fin, f, key) {
    const B = block(fin, f), M = B.m || {}, n = (B.p || []).length, z = () => new Array(n).fill(null);
    const g = k => M[k] || z();
    const lag = f === "a" ? 1 : 4;
    switch (key) {
      case "revg": case "epsg": { const s = g(key === "revg" ? "rev" : "epsd"); return s.map((v, i) => i >= lag && v != null && s[i - lag] ? v / Math.abs(s[i - lag]) - 1 : null); }
      case "gm": return g("gp").map((v, i) => v != null && g("rev")[i] ? v / g("rev")[i] : null);
      case "om": return g("opi").map((v, i) => v != null && g("rev")[i] ? v / g("rev")[i] : null);
      case "nm": return g("ni").map((v, i) => v != null && g("rev")[i] ? v / g("rev")[i] : null);
      case "ebitda": return g("opi").map((v, i) => v != null && g("da")[i] != null ? v + g("da")[i] : null);
      case "fcf": return g("ocf").map((v, i) => v != null && g("capex")[i] != null ? v - g("capex")[i] : null);
      case "fcfm": { const f2 = series(fin, f, "fcf"); return f2.map((v, i) => v != null && g("rev")[i] ? v / g("rev")[i] : null); }
      case "ret": return g("bb").map((v, i) => v == null && g("div")[i] == null ? null : (v || 0) + (g("div")[i] || 0));
      case "netcash": return g("cash").map((v, i) => v == null ? null : v + (g("sti")[i] || 0) - (g("std")[i] || 0) - (g("ltd")[i] || 0));
      case "de": return g("eq").map((v, i) => v ? ((g("std")[i] || 0) + (g("ltd")[i] || 0)) / v : null);
      case "cr": return g("ca").map((v, i) => v != null && g("cl")[i] ? v / g("cl")[i] : null);
      case "bvps": return g("eq").map((v, i) => { const so = g("so")[i] || g("shd")[i]; return v != null && so ? v / so : null; });
      default: return g(key);
    }
  }
  function fmtCell(key, v, cur) {
    if (PCT_ROWS.has(key)) return pct(v);
    if (RATIO_ROWS.has(key)) return num(v, 2);
    if (["eps", "epsd", "dps", "bvps"].includes(key)) return v == null ? "—" : sym$(cur) + num(v, 2);
    if (["shd", "so"].includes(key)) return big(v, null);
    return big(v, cur);
  }

  /* ---------- page skeleton */
  function build() {
    if (built) return; built = true;
    $("tab-fin").innerHTML = `
      <div class="ctrls">
        <button class="chip" id="fnAll">All companies</button><button class="chip" id="fnSec">Sectors</button>
        <input id="fnSearch" class="pc-in" list="fnList" placeholder="Company or ticker, e.g. NVDA">
        <datalist id="fnList"></datalist>
        <span class="srcbadge" id="fnCap" style="margin-left:auto"></span>
      </div>
      <div id="fnHead"></div>
      <div class="ctrls" id="fnViews" style="display:none"></div>
      <div id="fnBody"></div>
      <div id="fnModal" style="display:none;position:fixed;inset:0;background:rgba(5,10,8,.78);z-index:100;align-items:center;justify-content:center;padding:20px">
        <div class="panel" style="max-width:980px;width:100%;margin:0">
          <div class="ctrls"><h2 style="margin:0">Share card</h2><span class="pc-sp" style="flex:1"></span>
            <button class="chip" id="fnDl">Download PNG</button><button class="chip" id="fnCopy">Copy image</button><button class="chip" id="fnLink">Copy link</button><button class="chip" id="fnClose">Close</button></div>
          <canvas id="fnCard" width="1200" height="630" style="width:100%;height:auto;border-radius:10px;border:1px solid var(--line)"></canvas>
          <p class="note" id="fnCardNote"></p>
        </div>
      </div>`;
    $("fnAll").onclick = () => go(null, "screen");
    $("fnSec").onclick = () => go(null, "sectors");
    $("fnSearch").onchange = e => { const v = e.target.value.trim().toUpperCase().split(/\s|·/)[0]; if (v) go(v, view === "screen" || view === "sectors" ? "report" : view); e.target.value = ""; };
    $("fnClose").onclick = () => $("fnModal").style.display = "none";
    $("fnModal").onclick = e => { if (e.target.id === "fnModal") $("fnModal").style.display = "none"; };
    $("fnDl").onclick = () => { const a = document.createElement("a"); a.download = CARD.file || "bmr-card.png"; a.href = $("fnCard").toDataURL("image/png"); a.click(); };
    $("fnCopy").onclick = async () => {
      try { const b = await new Promise(r => $("fnCard").toBlob(r, "image/png")); await navigator.clipboard.write([new ClipboardItem({ "image/png": b })]); note("Image copied."); }
      catch (e) { note("This browser does not allow copying images. Use Download PNG."); }
    };
    $("fnLink").onclick = async () => { try { await navigator.clipboard.writeText(CARD.link || location.href); note("Link copied."); } catch (e) { note(CARD.link || location.href); } };
  }
  const note = s => $("fnCardNote").textContent = s;

  function setHash() {
    const h = "#fin" + (sym ? "/" + sym + (view !== "report" ? "/" + view : "") : (view === "sectors" ? "/sectors" : ""));
    if (location.hash !== h) history.replaceState(null, "", h);
  }
  async function go(t, v) {
    if (t) { sym = t.toUpperCase(); }
    view = v || view;
    if (!t && (v === "screen" || v === "sectors")) sym = null;
    setHash();
    await render();
    window.scrollTo(0, 0);
  }

  let RIDX = {};
  async function loadSum() {
    if (!SUM) {
      let ri; [SUM, UNI, ri] = await Promise.all([J("data/sec/summary.json"), J("data/sec/universe.json"), J("data/sec/rep/index.json")]);
      ((ri && ri.rows) || []).forEach(r => RIDX[r.t] = r);
    }
    return SUM;
  }
  async function covered(t) { await loadSum(); return ((SUM && SUM.rows) || []).some(r => r.t === t); }
  let shown = false;
  async function show() {
    build();
    if (!shown) {
      shown = true; await loadSum();
      const rows = (SUM && SUM.rows) || [];
      $("fnList").innerHTML = rows.map(r => `<option value="${esc(r.t)}">${esc(r.n || "")}</option>`).join("");
      $("fnCap").textContent = SUM ? `${rows.length} companies · data as of ${String(SUM.updated || "").slice(0, 10)}` : "Data is building in GitHub Actions";
      const hm = location.hash.slice(1).split("/");
      if (hm[0] === "fin" && hm[1] === "sectors") { sym = null; view = "sectors"; }
      else if (hm[0] === "fin" && hm[1]) { sym = decodeURIComponent(hm[1]).toUpperCase(); view = hm[2] || "report"; }
    }
    await render();
  }

  window.addEventListener("hashchange", () => {
    const hm = location.hash.slice(1).split("/");
    if (hm[0] !== "fin") return;
    const nv = hm[1] === "sectors" ? "sectors" : hm[1] ? (hm[2] || "report") : "screen";
    const ns = hm[1] && hm[1] !== "sectors" ? decodeURIComponent(hm[1]).toUpperCase() : null;
    if (shown && nv === view && ns === sym) return;
    sym = ns; view = nv;
    const btn = document.querySelector('nav button[data-tab="fin"]');
    if (btn && !btn.classList.contains("on") && !btn.classList.contains("active")) { btn.click(); }
    else if (shown) render();
  });

  async function render() {
    if (view === "sectors") { sym = null; $("fnHead").innerHTML = ""; $("fnViews").style.display = "none"; return sectorsView(); }
    if (!sym || view === "screen") { view = "screen"; $("fnHead").innerHTML = ""; $("fnViews").style.display = "none"; return screener(); }
    const d = await loadCo(sym);
    header(d);
    $("fnViews").style.display = "flex";
    $("fnViews").innerHTML = VIEWS.map(([k, l]) => `<span class="chip ${k === view ? "on" : ""}" data-fv="${k}">${l}</span>`).join("");
    $("fnViews").querySelectorAll("[data-fv]").forEach(c => c.onclick = () => go(sym, c.dataset.fv));
    Object.values(charts).forEach(c => { try { c.destroy(); } catch (e) { } }); for (const k in charts) delete charts[k];
    const body = $("fnBody");
    if (!d.fin && !d.fil && !d.yf) { body.innerHTML = `<div class="panel"><p class="cap">No data for ${esc(sym)} yet. The list covers AI-sector names and every US-listed company above $100bn; data builds in GitHub Actions each weekday evening.</p></div>`; return; }
    try {
      if (view === "report") REPORT.render($("fnBody"), { rep: d.rep, an: d.an, d, sym, h: HELP, state: RSTATE });
      else if (view === "overview") overview(d);
      else if (["is", "bs", "cf"].includes(view)) statement(d, view);
      else if (view === "stats") await valuation(d);
      else if (view === "flow") flow(d);
      else if (view === "filings") filings(d);
      else if (view === "short") shortView(d);
      else if (view === "own") ownView(d);
      else if (view === "earn") earnView(d);
      else if (view === "an") analyticsView(d);
    } catch (e) { console.error(e); body.innerHTML = `<div class="panel"><p class="cap">Could not draw this view: ${esc(e.message)}</p></div>`; }
  }

  /* ---------- screener (all companies) */
  const SCOLS = [["t", "Ticker"], ["n", "Company"], ["mcap", "Mkt cap"], ["rev", "Revenue TTM"], ["revg", "Rev growth"], ["gm", "Gross m."], ["om", "Op. m."],
    ["nm", "Net m."], ["fcf", "FCF TTM"], ["bb", "Buybacks TTM"], ["pe", "P/E"], ["fpe", "Fwd P/E"], ["ps", "P/S"], ["upside", "DCF upside"], ["stars", "Valuation"], ["si", "Short % float"], ["inst", "Inst. %"],
    ["nextEarn", "Next earnings"], ["last10", "Latest 10-K/Q"]];
  function screener() {
    const rows = ((SUM && SUM.rows) || []).filter(r => uf === "all" || (uf === "ai" ? r.ai : (r.mcap || 0) >= 100e9))
      .map(r => Object.assign({}, r, { upside: (RIDX[r.t] || {}).upside, stars: (RIDX[r.t] || {}).stars }));
    const q = (($("fnScrQ") || {}).value || "").toUpperCase();
    const list = rows.filter(r => !q || r.t.includes(q) || (r.n || "").toUpperCase().includes(q) || (r.ind || "").toUpperCase().includes(q));
    const k = usort.k;
    list.sort((a, b) => { const x = a[k], y = b[k]; if (x == null) return 1; if (y == null) return -1; return (typeof x === "string" ? x.localeCompare(y) : x - y) * usort.dir; });
    const cell = (r, k) => {
      const v = r[k], c = r.usdFin === false ? r.cur : "USD";
      if (k === "t") return `<td><b>${esc(v)}</b>${r.ai ? ' <span class="tag2 c">AI</span>' : ""}</td>`;
      if (k === "n") return `<td style="text-align:left;max-width:220px;overflow:hidden;text-overflow:ellipsis" title="${esc(r.ind || "")}">${esc(v || "")}</td>`;
      if (["revg", "gm", "om", "nm", "si", "inst"].includes(k)) return `<td class="${k === "revg" ? cls(v) : ""}">${pct(v)}</td>`;
      if (["pe", "fpe", "ps"].includes(k)) return `<td>${v != null && v > 0 ? num(v, 1) : "—"}</td>`;
      if (k === "mcap") return `<td>${big(v, "USD")}</td>`;
      if (k === "upside") return `<td class="${cls(v)}">${v == null ? "—" : sgnPct(v)}</td>`;
      if (k === "stars") return `<td style="white-space:nowrap">${v == null ? '<span class="flat">—</span>' : [1, 2, 3, 4, 5].map(i => `<span style="color:${i <= v ? (v >= 4 ? COL.green : v === 3 ? COL.gold : COL.red) : "#22302A"}">●</span>`).join("")}</td>`;
      if (k === "nextEarn") return `<td class="flat">${esc(v || "—")}</td>`;
      if (k === "last10") return `<td class="flat">${v ? esc(v[1] + " " + v[0]) : "—"}</td>`;
      return `<td>${big(v, c)}</td>`;
    };
    $("fnBody").innerHTML = `
      <div class="ctrls"><span class="chip ${uf === "all" ? "on" : ""}" data-uf="all">All</span><span class="chip ${uf === "ai" ? "on" : ""}" data-uf="ai">AI sector</span>
        <span class="chip ${uf === "big" ? "on" : ""}" data-uf="big">Above $100bn</span>
        <input id="fnScrQ" class="pc-in" placeholder="filter name, ticker or industry" value="${esc(q)}" style="width:240px">
        <span class="srcbadge" style="margin-left:auto">${list.length} shown · click a row to open the company</span></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto;max-height:76vh"><table id="fnScr">
        <thead><tr>${SCOLS.map(([k, l]) => `<th data-k="${k}" style="cursor:pointer;position:sticky;top:0;background:var(--panel)">${l}${usort.k === k ? (usort.dir < 0 ? " ▾" : " ▴") : ""}</th>`).join("")}</tr></thead>
        <tbody>${list.map(r => `<tr data-t="${esc(r.t)}" style="cursor:pointer">${SCOLS.map(([k]) => cell(r, k)).join("")}</tr>`).join("")}</tbody></table></div></div>
      <p class="note">Revenue, margins, FCF and buybacks are trailing four quarters from SEC filings (latest fiscal year for companies that file annually). Foreign filers report in their own currency. P/E, P/S, short interest and institutional ownership are Yahoo Finance snapshots. DCF upside and the valuation rating come from each company's report (base-case fair value against the price; five dots = well below fair value).</p>`;
    $("fnBody").querySelectorAll("[data-uf]").forEach(c => c.onclick = () => { uf = c.dataset.uf; screener(); });
    $("fnScrQ").oninput = () => { const p = $("fnScrQ").selectionStart; screener(); const i = $("fnScrQ"); i.focus(); i.setSelectionRange(p, p); };
    $("fnScr").querySelectorAll("th").forEach(th => th.onclick = () => { const k2 = th.dataset.k; usort = { k: k2, dir: usort.k === k2 ? -usort.dir : (["t", "n", "nextEarn"].includes(k2) ? 1 : -1) }; screener(); });
    $("fnScr").querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => go(tr.dataset.t, "report"));
  }

  /* ---------- company header */
  function header(d) {
    const i = (d.yf && d.yf.info) || {}, fin = d.fin || {}, fil = d.fil || {};
    const r = ((SUM && SUM.rows) || []).find(x => x.t === sym) || {};
    const cik = fin.cik || fil.cik;
    const cur = fin.cur || "USD";
    $("fnHead").innerHTML = `<div class="panel" style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">
      <div><div style="font-size:20px;font-weight:600">${esc(i.longName || fin.n || fil.n || sym)} <span class="flat num" style="font-size:14px">${esc(sym)}</span>
        ${r.ai || fin.ai ? '<span class="tag2 c" style="font-size:11px">AI sector</span>' : ""}</div>
        <div class="cap" style="margin:2px 0 0">${esc([i.sector, i.industry, fil.sic].filter(Boolean).join(" · "))}${cur !== "USD" ? ` · financials in ${esc(cur)}` : ""}</div></div>
      <div class="num" style="margin-left:auto;text-align:right"><div style="font-size:18px;font-weight:600">${i.currentPrice ? "$" + num(i.currentPrice) : ""}</div>
        <div class="cap" style="margin:0">Mkt cap ${big(i.marketCap || r.mcap, "USD")}</div></div>
      <div class="cap" style="margin:0">${cik ? `<a style="color:var(--blue)" target="_blank" rel="noopener" href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}&owner=include&count=40">SEC EDGAR ↗</a>` : ""}</div>
    </div>`;
  }

  /* ---------- share card */
  const CARD = {};
  function card(o) {
    // o: {title, metric, value, period, change, spark:[{l,v}], fmt, source, link, file, lines:[]}
    const c = $("fnCard"), x = c.getContext("2d"), W = 1200, H = 630;
    CARD.link = o.link || location.href; CARD.file = o.file || `${sym || "bmr"}-card.png`;
    x.fillStyle = "#0E1512"; x.fillRect(0, 0, W, H);
    const g = x.createLinearGradient(0, 0, W, H); g.addColorStop(0, "rgba(47,163,107,.16)"); g.addColorStop(1, "rgba(47,163,107,0)"); x.fillStyle = g; x.fillRect(0, 0, W, H);
    x.strokeStyle = "#22302A"; x.lineWidth = 2; x.strokeRect(1, 1, W - 2, H - 2);
    x.fillStyle = "#2FA36B"; x.fillRect(56, 56, 8, 44);
    x.font = "600 34px Inter, system-ui, sans-serif"; x.fillStyle = "#E7EDE9"; x.fillText(o.title || sym, 80, 90);
    x.font = "400 22px Inter, system-ui, sans-serif"; x.fillStyle = "#8A9A92"; x.fillText(o.sub || "", 80, 124);
    x.font = "600 22px Inter, system-ui, sans-serif"; x.fillStyle = "#8A9A92"; x.fillText((o.metric || "").toUpperCase(), 80, 200);
    x.font = "700 86px ui-monospace, Menlo, monospace"; x.fillStyle = "#E7EDE9"; x.fillText(o.value || "", 76, 290);
    x.font = "400 26px Inter, system-ui, sans-serif"; x.fillStyle = "#8A9A92"; x.fillText(o.period || "", 80, 336);
    if (o.change) { x.font = "600 28px ui-monospace, Menlo, monospace"; x.fillStyle = o.changeUp ? "#34C289" : o.changeUp === false ? "#E06A50" : "#D2A93F"; x.fillText(o.change, 80, 384); }
    (o.lines || []).forEach((l, i) => { x.font = "400 22px Inter, system-ui, sans-serif"; x.fillStyle = "#C9D3CE"; wrap(x, l, 80, 430 + i * 34, 560); });
    if (o.spark && o.spark.length) {
      const sp = o.spark.filter(p => p.v != null && Number.isFinite(p.v)), X0 = 680, Y0 = 170, SW = 460, SH = 300;
      if (sp.length) {
        const mx = Math.max(...sp.map(p => p.v), 0), mn = Math.min(...sp.map(p => p.v), 0), rng = (mx - mn) || 1, bw = SW / sp.length;
        const zero = Y0 + SH * (mx / rng);
        sp.forEach((p, i) => {
          const h = SH * Math.abs(p.v) / rng, y = p.v >= 0 ? zero - h : zero;
          x.fillStyle = i === sp.length - 1 ? "#2FA36B" : (p.v >= 0 ? "rgba(90,169,230,.55)" : "rgba(224,106,80,.6)");
          x.fillRect(X0 + i * bw + bw * .14, y, bw * .72, Math.max(h, 1.5));
        });
        x.strokeStyle = "#22302A"; x.beginPath(); x.moveTo(X0, zero); x.lineTo(X0 + SW, zero); x.stroke();
        x.font = "400 15px ui-monospace, Menlo, monospace"; x.fillStyle = "#5F7169";
        x.fillText(sp[0].l || "", X0, Y0 + SH + 26); const lt = sp[sp.length - 1].l || ""; x.fillText(lt, X0 + SW - x.measureText(lt).width, Y0 + SH + 26);
      }
    }
    if (o.image) { try { x.drawImage(o.image, 60, 150, 1080, 390); } catch (e) { } }
    x.font = "400 18px Inter, system-ui, sans-serif"; x.fillStyle = "#5F7169";
    x.fillText(o.source || "Source: SEC filings", 80, H - 46);
    const br = "BMR-Com · Signal Terminal"; x.font = "600 18px Inter, system-ui, sans-serif"; x.fillStyle = "#2FA36B"; x.fillText(br, W - 56 - x.measureText(br).width, H - 46);
    $("fnModal").style.display = "flex"; note("");
  }
  function wrap(x, text, X, Y, w) { const words = String(text).split(" "); let line = "", y = Y; for (const wd of words) { const t = line ? line + " " + wd : wd; if (x.measureText(t).width > w && line) { x.fillText(line, X, y); line = wd; y += 28; } else line = t; } if (line) x.fillText(line, X, y); }
  function linkFor(v, extra) { return location.origin + location.pathname + "#fin/" + sym + "/" + v + (extra ? "/" + extra : ""); }
  function metricCard(d, f, key, idx) {
    const fin = d.fin, B = block(fin, f), s = series(fin, f, key), P = B.p || [];
    if (idx == null) { idx = s.length - 1; while (idx > 0 && s[idx] == null) idx--; }
    const v = s[idx], lag = f === "a" ? 1 : 4, prev = idx >= lag ? s[idx - lag] : null;
    let change = "", up = null;
    if (PCT_ROWS.has(key)) { if (prev != null && v != null) { const dd = (v - prev) * 100; change = `${dd >= 0 ? "+" : ""}${dd.toFixed(1)} pts vs ${P[idx - lag].label}`; up = dd >= 0; } }
    else if (prev != null && v != null && prev !== 0) { const gr = v / Math.abs(prev) - 1; change = `${gr >= 0 ? "+" : ""}${(gr * 100).toFixed(1)}% vs ${P[idx - lag].label}`; up = gr >= 0; }
    const i = (d.yf && d.yf.info) || {};
    const fil = periodFiling(d, P[idx]);
    card({
      title: `${i.longName || fin.n || sym} (${sym})`, sub: f === "a" ? "Annual" : "Quarterly", metric: LABEL[key] || key, value: fmtCell(key, v, fin.cur),
      period: `${P[idx] ? P[idx].label : ""} · period ended ${P[idx] ? P[idx].end : ""}`, change, changeUp: up,
      spark: s.slice(Math.max(0, idx - 11), idx + 1).map((v2, j) => ({ v: v2, l: P[Math.max(0, idx - 11) + j].label })),
      source: fil ? `Source: SEC ${fil[1]} filed ${fil[0]}` : `Source: ${fin.src || "SEC filings"}`,
      link: linkFor(f === "a" ? view : view, ""), file: `${sym}-${key}-${P[idx] ? P[idx].label.replace(/\s/g, "") : ""}.png`
    });
  }
  function periodFiling(d, p) {
    if (!p || !d.fil) return null;
    return (d.fil.f || []).filter(r => ["10-K", "10-Q", "20-F", "40-F", "10-K/A", "10-Q/A"].includes(r[1]) && r[6] && Math.abs(new Date(r[6]) - new Date(p.end)) < 12 * 864e5).pop() || null;
  }

  /* ---------- Chart.js helpers */
  function bar(id, labels, sets, opt = {}) {
    const el = $(id); if (!el) return;
    if (charts[id]) { try { charts[id].destroy(); } catch (e) { } }
    charts[id] = new Chart(el, {
      type: "bar", data: { labels, datasets: sets },
      options: Object.assign({
        responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { color: "#8A9A92", boxWidth: 10, font: { size: 11 } } },
          tooltip: { callbacks: { label: c => `${c.dataset.label}: ${c.dataset.fmt ? c.dataset.fmt(c.raw) : c.formattedValue}` } } },
        scales: { x: { ticks: { color: COL.tick, maxRotation: 0, autoSkip: true, font: { size: 10 } }, grid: { color: COL.grid } },
          y: { ticks: { color: COL.tick, font: { size: 10 }, callback: opt.yfmt || (v => big(v, null)) }, grid: { color: COL.grid } },
          ...(opt.y2 ? { y2: { position: "right", ticks: { color: COL.tick, font: { size: 10 }, callback: opt.y2 }, grid: { display: false } } } : {}) },
        onClick: opt.onClick
      }, opt.extra || {})
    });
  }
  const ds = (label, data, color, extra = {}) => Object.assign({ label, data, backgroundColor: color, borderColor: color, borderWidth: extra.type === "line" ? 2 : 0, pointRadius: 0 }, extra);

  /* ---------- overview */
  function overview(d) {
    const fin = d.fin, i = (d.yf && d.yf.info) || {}, r = ((SUM && SUM.rows) || []).find(x => x.t === sym) || {};
    const cur = (fin && fin.cur) || "USD";
    const tiles = [["Revenue TTM", big(r.rev, cur)], ["Revenue growth", sgnPct(r.revg)], ["Gross margin", pct(r.gm)], ["Operating margin", pct(r.om)],
      ["Net margin", pct(r.nm)], ["Free cash flow TTM", big(r.fcf, cur)], ["Buybacks TTM", big(r.bb, cur)], ["Dividends TTM", big(r.div, cur)],
      ["P/E (trailing)", i.trailingPE ? num(i.trailingPE, 1) : "—"], ["P/E (forward)", i.forwardPE ? num(i.forwardPE, 1) : "—"], ["EV / EBITDA", i.enterpriseToEbitda ? num(i.enterpriseToEbitda, 1) : "—"],
      ["Short % of float", pct(i.shortPercentOfFloat)], ["Held by institutions", pct(i.heldPercentInstitutions)], ["Analyst target", i.targetMeanPrice ? "$" + num(i.targetMeanPrice) : "—"],
      ["Next earnings", i.earningsTimestampStart || i.earningsTimestamp || "—"], ["Employees", i.fullTimeEmployees ? i.fullTimeEmployees.toLocaleString() : "—"]];
    $("fnBody").innerHTML = `
      <div class="fgrid" style="grid-template-columns:repeat(8,1fr);margin-bottom:12px">${tiles.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:14px">${esc(v)}</div></div>`).join("")}</div>
      <div class="ctrls"><div class="seg sm"><button data-fq="q" class="${freq === "q" ? "on" : ""}">Quarterly</button><button data-fq="a" class="${freq === "a" ? "on" : ""}">Annual</button></div>
        <span class="cap" style="margin:0">Click any bar for a share card.</span></div>
      <div class="two">
        <div class="panel"><h2>Revenue and net income</h2><div class="chartbox lg"><canvas id="fnC1"></canvas></div></div>
        <div class="panel"><h2>Margins</h2><div class="chartbox lg"><canvas id="fnC2"></canvas></div></div>
      </div><div class="two">
        <div class="panel"><h2>EPS (diluted)</h2><div class="chartbox lg"><canvas id="fnC3"></canvas></div></div>
        <div class="panel"><h2>Cash flow, buybacks and dividends</h2><div class="chartbox lg"><canvas id="fnC4"></canvas></div></div>
      </div>
      ${i.summary ? `<div class="panel"><h2>Business</h2><p class="cap" style="margin:0;line-height:1.55">${esc(i.summary)}</p></div>` : ""}
      ${fin && fin.yahoo_only ? `<p class="note">SEC XBRL financials are not available for this filer, so these figures come from Yahoo Finance (about 4 years).</p>` : ""}
      ${fin && fin.q_src ? `<p class="note">Quarterly figures: ${esc(fin.q_src)}. Annual figures come from the SEC filings.</p>` : ""}
      ${fin && fin.yahoo_filled ? `<p class="note">Lines SEC XBRL did not carry were filled from Yahoo Finance: ${esc(fin.yahoo_filled.join(", "))}.</p>` : ""}`;
    $("fnBody").querySelectorAll("[data-fq]").forEach(b => b.onclick = () => { freq = b.dataset.fq; render(); });
    if (!fin) return;
    const P = block(fin, freq).p || [], L = P.map(p => p.label), n = freq === "a" ? 11 : 20, sl = a => a.slice(-n), Ls = sl(L), off = Math.max(0, L.length - n);
    const click = keys => (e, el) => { if (el && el.length) { const k = keys[el[0].datasetIndex]; metricCard(d, freq, k, off + el[0].index); } };
    bar("fnC1", Ls, [ds("Revenue", sl(series(fin, freq, "rev")), COL.blue), ds("Net income", sl(series(fin, freq, "ni")), COL.green)], { onClick: click(["rev", "ni"]) });
    bar("fnC2", Ls, [ds("Gross", sl(series(fin, freq, "gm")), COL.blue, { type: "line" }), ds("Operating", sl(series(fin, freq, "om")), COL.gold, { type: "line" }),
      ds("Net", sl(series(fin, freq, "nm")), COL.green, { type: "line" })], { yfmt: v => (v * 100).toFixed(0) + "%", onClick: click(["gm", "om", "nm"]) });
    bar("fnC3", Ls, [ds("EPS diluted", sl(series(fin, freq, "epsd")), COL.violet, { fmt: v => num(v, 2) })], { yfmt: v => num(v, 2), onClick: click(["epsd"]) });
    bar("fnC4", Ls, [ds("Operating CF", sl(series(fin, freq, "ocf")), COL.blue), ds("Free CF", sl(series(fin, freq, "fcf")), COL.green),
      ds("Buybacks", sl(series(fin, freq, "bb")), COL.gold), ds("Dividends", sl(series(fin, freq, "div")), COL.violet)], { onClick: click(["ocf", "fcf", "bb", "div"]) });
  }

  /* ---------- statements */
  function statement(d, kind) {
    const fin = d.fin;
    if (!fin) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">No financial statements for ${esc(sym)} yet.</p></div>`; return; }
    const B = block(fin, freq), P = B.p || [], der = (B.derived) || {};
    const rows = ROWS[kind].map(([k, l, t]) => ({ k, l, s: series(fin, freq, k) })).filter(r => r.s.some(v => v != null));
    if (!rowSel[kind] || !rows.find(r => r.k === rowSel[kind])) rowSel[kind] = rows[0] ? rows[0].k : null;
    const lag = freq === "a" ? 1 : 4;
    const head = `<tr><th style="position:sticky;left:0;background:var(--panel);z-index:2">${freq === "a" ? "Fiscal year" : "Fiscal quarter"}</th>${P.map(p => `<th title="Period ended ${p.end}">${esc(p.label)}</th>`).join("")}</tr>`;
    const body = rows.map(r => `<tr class="${r.k === rowSel[kind] ? "fnSel" : ""}"><td data-row="${r.k}" style="position:sticky;left:0;background:var(--panel);cursor:pointer;z-index:1;${PCT_ROWS.has(r.k) || RATIO_ROWS.has(r.k) ? "color:var(--muted);font-style:italic" : ""}">${esc(r.l)}</td>` +
      r.s.map((v, i) => {
        const dv = der[r.k] && der[r.k][i] ? `<span title="Derived: full year minus the first three quarters" style="color:var(--gold)">*</span>` : "";
        const g = yoy && !PCT_ROWS.has(r.k) && !RATIO_ROWS.has(r.k) && i >= lag && v != null && r.s[i - lag] ? v / Math.abs(r.s[i - lag]) - 1 : null;
        return `<td data-c="${r.k}:${i}" style="cursor:pointer" class="${v != null && v < 0 ? "neg" : ""}">${fmtCell(r.k, v, fin.cur)}${dv}${yoy && g != null ? `<div class="${cls(g)}" style="font-size:9.5px">${sgnPct(g)}</div>` : ""}</td>`;
      }).join("") + `</tr>`).join("");
    $("fnBody").innerHTML = `
      <div class="ctrls"><div class="seg sm"><button data-fq="q" class="${freq === "q" ? "on" : ""}">Quarterly</button><button data-fq="a" class="${freq === "a" ? "on" : ""}">Annual</button></div>
        <span class="chip ${yoy ? "on" : ""}" id="fnYoy">Show YoY %</span>
        <span class="cap" style="margin:0">Click a line name to chart it, or a number for a share card. Figures in ${esc(fin.cur || "USD")}.</span>
        <span class="srcbadge" style="margin-left:auto">${esc(freq === "q" && fin.q_src ? fin.q_src : fin.src || "")} · ${P.length} periods</span></div>
      <div class="panel"><h2 id="fnRowT"></h2><div class="chartbox"><canvas id="fnRowC"></canvas></div></div>
      <div class="panel" style="padding:0;overflow:hidden"><div id="fnTblWrap" style="overflow:auto;max-height:64vh"><table id="fnTbl"><thead>${head}</thead><tbody>${body}</tbody></table></div></div>
      <p class="note">Quarterly cash-flow lines and fourth quarters come from year-to-date figures in the 10-Q and 10-K (marked *). Banks and insurers do not report gross profit or capex the same way, so some lines stay blank.</p>
      <style>.fnSel td{background:#15201A}</style>`;
    const w = $("fnTblWrap"); w.scrollLeft = w.scrollWidth;
    $("fnBody").querySelectorAll("[data-fq]").forEach(b => b.onclick = () => { freq = b.dataset.fq; render(); });
    $("fnYoy").onclick = () => { yoy = !yoy; statement(d, kind); };
    $("fnTbl").querySelectorAll("[data-row]").forEach(td => td.onclick = () => { rowSel[kind] = td.dataset.row; statement(d, kind); });
    $("fnTbl").querySelectorAll("[data-c]").forEach(td => td.onclick = () => { const [k, i] = td.dataset.c.split(":"); metricCard(d, freq, k, +i); });
    const k = rowSel[kind]; if (!k) return;
    const s = series(fin, freq, k);
    $("fnRowT").textContent = `${LABEL[k]} · ${freq === "a" ? "annual" : "quarterly"}`;
    const isPct = PCT_ROWS.has(k) || RATIO_ROWS.has(k);
    const gr = isPct ? null : s.map((v, i) => i >= lag && v != null && s[i - lag] ? v / Math.abs(s[i - lag]) - 1 : null);
    const sets = [ds(LABEL[k], s, s.map(v => v != null && v < 0 ? COL.red : COL.blue), { fmt: v => fmtCell(k, v, fin.cur) })];
    if (gr) sets.push(ds("YoY growth", gr, COL.gold, { type: "line", yAxisID: "y2", fmt: v => sgnPct(v) }));
    bar("fnRowC", P.map(p => p.label), sets, { yfmt: isPct ? (PCT_ROWS.has(k) ? v => (v * 100).toFixed(0) + "%" : v => num(v, 1)) : (["eps", "epsd", "dps", "bvps"].includes(k) ? v => num(v, 2) : v => big(v, null)),
      y2: gr ? v => (v * 100).toFixed(0) + "%" : null, onClick: (e, el) => { if (el && el.length) metricCard(d, freq, k, el[0].index); } });
  }

  /* ---------- valuation history (price from the site's own price files) */
  async function valuation(d) {
    const fin = d.fin;
    $("fnBody").innerHTML = `<div class="panel"><p class="cap">Loading prices…</p></div>`;
    let px = null;
    try { await BMR.index(); px = await BMR.series(sym); } catch (e) { px = null; }
    if (!fin || !px || !px.t.length) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">Valuation history needs both financials and a daily price history for ${esc(sym)}. The price file is not on the site for this ticker yet.</p></div>`; return; }
    if ((fin.cur || "USD") !== "USD") { $("fnBody").innerHTML = `<div class="panel"><p class="cap">${esc(sym)} reports in ${esc(fin.cur)}, so price multiples from its US-listed shares are not comparable here. Yahoo's current multiples are on the Overview.</p></div>`; return; }
    const Q = block(fin, "q"), P = Q.p || [], g = k => series(fin, "q", k);
    const priceAt = e => { let lo = 0, hi = px.t.length - 1, ans = null; while (lo <= hi) { const m = (lo + hi) >> 1; if (px.t[m] <= e) { ans = m; lo = m + 1; } else hi = m - 1; } return ans == null ? null : px.c[ans]; };
    const ttm = (s, i) => i >= 3 && s.slice(i - 3, i + 1).every(v => v != null) ? s.slice(i - 3, i + 1).reduce((a, b) => a + b, 0) : null;
    const rev = g("rev"), ni = g("ni"), eps = g("epsd"), ebitda = series(fin, "q", "ebitda"), fcf = series(fin, "q", "fcf"), so = g("so"), shd = g("shd");
    const cash = g("cash"), sti = g("sti"), std = g("std"), ltd = g("ltd"), ret = series(fin, "q", "ret");
    const rows = P.map((p, i) => {
      const pr = priceAt(p.end); const sh = so[i] || shd[i]; const mc = pr && sh ? pr * sh : null;
      const ev = mc != null ? mc + (std[i] || 0) + (ltd[i] || 0) - (cash[i] || 0) - (sti[i] || 0) : null;
      const te = ttm(eps, i), tr = ttm(rev, i), teb = ttm(ebitda, i), tf = ttm(fcf, i), tret = ttm(ret, i);
      return { l: p.label, end: p.end, pr, mc, pe: pr && te > 0 ? pr / te : null, ps: mc && tr ? mc / tr : null, ev: ev, evebitda: ev && teb > 0 ? ev / teb : null,
        fcfy: mc && tf != null ? tf / mc : null, shy: mc && tret != null ? tret / mc : null };
    }).filter(r => r.pr != null);
    const cols = [["l", "Quarter"], ["pr", "Price"], ["mc", "Mkt cap"], ["pe", "P/E TTM"], ["ps", "P/S TTM"], ["evebitda", "EV/EBITDA"], ["fcfy", "FCF yield"], ["shy", "Shareholder yield"]];
    const f = (k, v) => k === "l" ? esc(v) : k === "pr" ? "$" + num(v) : k === "mc" ? big(v, "USD") : ["fcfy", "shy"].includes(k) ? pct(v) : (v != null && v > 0 ? num(v, 1) : "—");
    $("fnBody").innerHTML = `
      <div class="two"><div class="panel"><h2>P/E and P/S (trailing twelve months)</h2><div class="chartbox lg"><canvas id="fnV1"></canvas></div></div>
      <div class="panel"><h2>FCF yield and shareholder yield</h2><div class="chartbox lg"><canvas id="fnV2"></canvas></div></div></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto;max-height:50vh"><table><thead><tr>${cols.map(c => `<th>${c[1]}</th>`).join("")}</tr></thead>
      <tbody>${rows.slice().reverse().map(r => `<tr>${cols.map(([k]) => `<td>${f(k, r[k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div>
      <p class="note">Price at each quarter end from the site's daily price files (${esc(px.src)}); share count from the filing. Shareholder yield is buybacks plus dividends over market cap.</p>`;
    const L = rows.map(r => r.l);
    bar("fnV1", L, [ds("P/E", rows.map(r => r.pe), COL.blue, { type: "line" }), ds("P/S", rows.map(r => r.ps), COL.gold, { type: "line", yAxisID: "y2" })], { yfmt: v => num(v, 0), y2: v => num(v, 1) });
    bar("fnV2", L, [ds("FCF yield", rows.map(r => r.fcfy), COL.green, { type: "line" }), ds("Shareholder yield", rows.map(r => r.shy), COL.violet, { type: "line" })], { yfmt: v => (v * 100).toFixed(1) + "%" });
  }

  /* ---------- income-statement flow (Sankey) */
  let flowIdx = {};
  function flow(d) {
    const fin = d.fin;
    if (!fin) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">No income statement for ${esc(sym)} yet.</p></div>`; return; }
    const B = block(fin, freq), P = B.p || [];
    const ok = i => series(fin, freq, "rev")[i] != null && (series(fin, freq, "ni")[i] != null || series(fin, freq, "opi")[i] != null);
    let idx = flowIdx[sym + freq]; if (idx == null || !P[idx]) { idx = P.length - 1; while (idx > 0 && !ok(idx)) idx--; }
    $("fnBody").innerHTML = `
      <div class="ctrls"><div class="seg sm"><button data-fq="q" class="${freq === "q" ? "on" : ""}">Quarterly</button><button data-fq="a" class="${freq === "a" ? "on" : ""}">Annual</button></div>
        <select id="fnFlowP">${P.map((p, i) => ok(i) ? `<option value="${i}" ${i === idx ? "selected" : ""}>${esc(p.label)} · ended ${p.end}</option>` : "").join("")}</select>
        <button class="chip" id="fnFlowShare">Share card</button><span class="srcbadge" style="margin-left:auto">Figures in ${esc(fin.cur || "USD")}</span></div>
      <div class="panel"><div id="fnFlow" style="width:100%;overflow-x:auto"></div><p class="note" id="fnFlowNote"></p></div>`;
    $("fnBody").querySelectorAll("[data-fq]").forEach(b => b.onclick = () => { freq = b.dataset.fq; render(); });
    $("fnFlowP").onchange = e => { flowIdx[sym + freq] = +e.target.value; flow(d); };
    const svg = sankey(fin, idx);
    $("fnFlow").innerHTML = svg.html; $("fnFlowNote").textContent = svg.note;
    $("fnFlowShare").onclick = () => {
      const img = new Image(); const blob = new Blob([svg.html], { type: "image/svg+xml" }); const u = URL.createObjectURL(blob);
      img.onload = () => { const i2 = (d.yf && d.yf.info) || {}; card({ title: `${i2.longName || fin.n || sym} (${sym})`, sub: `Income statement · ${P[idx].label} (ended ${P[idx].end})`, image: img, source: `Source: ${periodFiling(d, P[idx]) ? "SEC " + periodFiling(d, P[idx])[1] + " filed " + periodFiling(d, P[idx])[0] : fin.src}`, link: linkFor("flow"), file: `${sym}-income-flow-${P[idx].label.replace(/\s/g, "")}.png` }); URL.revokeObjectURL(u); };
      img.src = u;
    };
  }
  function sankey(fin, i) {
    const g = k => { const v = series(fin, freq, k)[i]; return v == null ? null : v; };
    const lag = freq === "a" ? 1 : 4, prevOf = k => { const s = series(fin, freq, k); return i >= lag ? s[i - lag] : null; };
    const rev = g("rev"), cur = fin.cur || "USD";
    let gp = g("gp"), cogs = g("cogs"), opi = g("opi"), ni = g("ni"), tax = g("tax"), rnd = g("rnd"), sga = g("sga");
    if (gp == null && cogs != null) gp = rev - cogs; if (cogs == null && gp != null) cogs = rev - gp;
    const notes = [];
    // nodes: [id, label, value, column, color, key]
    const N = [], Lk = [];
    const add = (id, label, v, col, color, key) => { if (v != null && v > 0) N.push({ id, label, v, col, color, key }); };
    const link = (a, b, v, color) => { if (v != null && v > 0 && N.find(n => n.id === a) && N.find(n => n.id === b)) Lk.push({ a, b, v, color }); };
    add("rev", "Revenue", rev, 0, COL.blue, "rev");
    if (gp != null && gp > 0 && cogs > 0) { add("cogs", "Cost of revenue", cogs, 1, COL.red, "cogs"); add("gp", "Gross profit", gp, 1, COL.green, "gp"); link("rev", "cogs", cogs, COL.red); link("rev", "gp", gp, COL.green); }
    const top = N.find(n => n.id === "gp") ? "gp" : "rev", topV = top === "gp" ? gp : rev, c2 = top === "gp" ? 2 : 1;
    if (opi != null && opi > 0) {
      const opexTot = topV - opi; let rest = opexTot;
      add("opi", "Operating income", opi, c2, COL.green, "opi"); link(top, "opi", opi, COL.green);
      if (rnd > 0 && rnd < rest + 1) { add("rnd", "R&D", rnd, c2, COL.red, "rnd"); link(top, "rnd", rnd, COL.red); rest -= rnd; }
      if (sga > 0 && sga < rest + 1) { add("sga", "SG&A", sga, c2, COL.red, "sga"); link(top, "sga", sga, COL.red); rest -= sga; }
      if (rest > topV * 0.002) { add("oth", top === "gp" ? "Other operating costs" : "Operating expenses", rest, c2, COL.red, null); link(top, "oth", rest, COL.red); }
      if (ni != null) {
        const t = tax != null && tax > 0 ? tax : 0, other = ni - (opi - t);
        if (ni > 0) {
          add("ni", "Net income", ni, c2 + 1, COL.green, "ni");
          if (other < 0) { link("opi", "ni", ni, COL.green); if (t > 0) { add("tax", "Tax", t, c2 + 1, COL.red, "tax"); link("opi", "tax", t, COL.red); }
            if (-other > opi * 0.002) { add("io", "Interest & other", -other, c2 + 1, COL.red, null); link("opi", "io", -other, COL.red); } }
          else { link("opi", "ni", opi - t, COL.green); if (t > 0) { add("tax", "Tax", t, c2 + 1, COL.red, "tax"); link("opi", "tax", t, COL.red); }
            if (other > opi * 0.002) { add("oi", "Other income", other, c2, COL.gold, null); link("oi", "ni", other, COL.gold); } }
        } else { if (t > 0) { add("tax", "Tax", t, c2 + 1, COL.red, "tax"); link("opi", "tax", t, COL.red); } add("nl", "Net loss", -ni, c2 + 1, COL.red, null); link("opi", "nl", Math.min(opi - t, opi), COL.red); notes.push("Net result is a loss."); }
      }
    } else if (opi != null) {
      notes.push("Operating loss in this period: costs exceeded " + (top === "gp" ? "gross profit" : "revenue") + ".");
      add("opx", "Operating expenses", topV - opi, c2, COL.red, null); link(top, "opx", topV, COL.red);
    }
    // layout
    const W = 1080, H = 430, padT = 30, cols = Math.max(...N.map(n => n.col)) + 1, nodeW = 14, colX = c => 20 + c * ((W - 280) / Math.max(cols - 1, 1));
    const scale = (H - padT * 2 - 60) / rev;
    const byCol = {}; N.forEach(n => (byCol[n.col] = byCol[n.col] || []).push(n));
    Object.values(byCol).forEach(list => {
      const tot = list.reduce((a, n) => a + n.v * scale, 0), gap = list.length > 1 ? Math.min(40, (H - padT * 2 - tot) / (list.length - 1)) : 0;
      let y = padT + (list.length === 1 ? (H - padT * 2 - tot) / 2 : 0);
      list.forEach(n => { n.x = colX(n.col); n.y = y; n.h = Math.max(n.v * scale, 2); n.oo = 0; n.io = 0; y += n.h + Math.max(gap, 8); });
    });
    const fmt = v => big(v, cur);
    let paths = "";
    Lk.forEach(l => {
      const a = N.find(n => n.id === l.a), b = N.find(n => n.id === l.b), h = l.v * scale;
      const y0 = a.y + a.oo, y1 = b.y + b.io; a.oo += h; b.io += h;
      const x0 = a.x + nodeW, x1 = b.x, xm = (x0 + x1) / 2;
      paths += `<path d="M${x0},${y0} C${xm},${y0} ${xm},${y1} ${x1},${y1} L${x1},${y1 + h} C${xm},${y1 + h} ${xm},${y0 + h} ${x0},${y0 + h} Z" fill="${l.color}" fill-opacity=".28"/>`;
    });
    const nodes = N.map(n => {
      const pv = n.key ? prevOf(n.key) : null;
      const yoyTxt = n.key && pv ? ` · ${sgnPct(n.v / Math.abs(pv) - 1)} YoY` : "";
      const marg = n.id !== "rev" ? ` · ${(n.v / rev * 100).toFixed(1)}% of revenue` : "";
      const tx = n.x + nodeW + 8, ty = n.y + n.h / 2;
      return `<rect x="${n.x}" y="${n.y}" width="${nodeW}" height="${n.h}" fill="${n.color}" rx="2"/>
        <text x="${tx}" y="${ty - 4}" fill="#E7EDE9" font-family="Inter,system-ui,sans-serif" font-size="13" font-weight="600">${esc(n.label)} ${esc(fmt(n.v))}</text>
        <text x="${tx}" y="${ty + 12}" fill="#8A9A92" font-family="Inter,system-ui,sans-serif" font-size="11">${esc((marg + yoyTxt).replace(/^ · /, ""))}</text>`;
    }).join("");
    const html = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto;background:#0F1713;border-radius:8px">${paths}${nodes}</svg>`;
    if (!N.find(n => n.id === "gp") && rev) notes.push("No gross-profit line in the filing (typical for banks, insurers and some service companies).");
    return { html, note: notes.join(" ") + " YoY compares with the same " + (freq === "a" ? "period a year earlier" : "quarter a year earlier") + "." };
  }

  /* ---------- filings */
  const ITEMS = { "1.01": "Material agreement", "1.02": "Agreement ended", "1.03": "Bankruptcy", "1.05": "Cybersecurity incident", "2.01": "Acquisition / disposal",
    "2.02": "Earnings release", "2.03": "New debt", "2.04": "Debt acceleration", "2.05": "Restructuring costs", "2.06": "Impairment", "3.01": "Listing notice",
    "3.02": "Unregistered share sale", "3.03": "Holders' rights change", "4.01": "Auditor change", "4.02": "Non-reliance on financials", "5.01": "Change in control",
    "5.02": "Officer / director change", "5.03": "Bylaws / fiscal year", "5.05": "Code of ethics", "5.07": "Shareholder vote", "5.08": "Director nominations",
    "7.01": "Reg FD disclosure", "8.01": "Other events", "9.01": "Exhibits" };
  const FORMS = { all: () => true, annual: f => /^(10-K|20-F|40-F|10-KT|ARS)/.test(f), q: f => /^10-Q/.test(f), k8: f => /^8-K/.test(f), earn: (f, it) => /^8-K/.test(f) && it.includes("2.02"),
    k6: f => /^6-K/.test(f), proxy: f => /14[AC]/.test(f), insider: f => ["3", "4", "5", "144"].includes(f), own: f => /13[DG]/.test(f),
    reg: f => /^(S-|F-|424)/.test(f) };
  const FORM_CH = [["all", "All"], ["annual", "10-K / 20-F"], ["q", "10-Q"], ["k8", "8-K"], ["earn", "Earnings 8-K"], ["k6", "6-K"], ["proxy", "Proxy"], ["insider", "Insider (3/4/5/144)"], ["own", "13D / 13G"], ["reg", "Registration"]];
  function filings(d) {
    const F = (d.fil && d.fil.f) || [], cik = d.fil && d.fil.cik;
    if (!F.length) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">No SEC filings list for ${esc(sym)} yet.</p></div>`; return; }
    const years = [...new Set(F.map(r => r[0].slice(0, 4)))];
    const q = flt.q.toLowerCase();
    const itemTxt = it => (it || "").split(",").filter(Boolean).map(x => ITEMS[x.trim()] || x).join(", ");
    const list = F.filter(r => FORMS[flt.form](r[1], r[3] || "") && (flt.year === "all" || r[0].startsWith(flt.year)) &&
      (!q || (r[0] + " " + r[1] + " " + r[2] + " " + itemTxt(r[3]) + " " + r[6]).toLowerCase().includes(q)));
    const url = r => `https://www.sec.gov/Archives/edgar/data/${cik}/${r[4].replace(/-/g, "")}/${r[5]}`;
    const idx = r => `https://www.sec.gov/Archives/edgar/data/${cik}/${r[4].replace(/-/g, "")}/${r[4]}-index.htm`;
    $("fnBody").innerHTML = `
      <div class="ctrls">${FORM_CH.map(([k, l]) => `<span class="chip ${flt.form === k ? "on" : ""}" data-ff="${k}">${l}</span>`).join("")}</div>
      <div class="ctrls"><input id="fnFq" class="pc-in" placeholder="search form, date, description or 8-K item (e.g. earnings, officer, debt)" value="${esc(flt.q)}" style="width:380px">
        <select id="fnFy"><option value="all">All years</option>${years.map(y => `<option ${flt.year === y ? "selected" : ""}>${y}</option>`).join("")}</select>
        <span class="srcbadge" style="margin-left:auto">${list.length} of ${F.length} filings · SEC EDGAR, updated ${esc(String(d.fil.updated || "").slice(0, 10))}</span></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto;max-height:66vh"><table><thead><tr><th>Filed</th><th>Form</th><th style="text-align:left">Description</th><th>Period</th><th>Size</th><th>Links</th><th></th></tr></thead>
      <tbody>${list.slice(0, flt.show).map((r, i) => `<tr><td>${r[0]}</td><td><b>${esc(r[1])}</b></td>
        <td style="text-align:left;white-space:normal;min-width:280px">${esc(r[2] || "")}${r[3] ? `<div class="flat" style="font-size:10.5px">${esc(itemTxt(r[3]))}</div>` : ""}</td>
        <td class="flat">${esc(r[6] || "")}</td><td class="flat">${r[7] ? (r[7] >= 1e6 ? (r[7] / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(r[7] / 1e3)) + " KB") : ""}</td>
        <td><a style="color:var(--blue)" target="_blank" rel="noopener" href="${url(r)}">Document ↗</a> · <a style="color:var(--blue)" target="_blank" rel="noopener" href="${idx(r)}">All files ↗</a></td>
        <td><span class="chip" data-share="${i}" style="padding:2px 8px">Share</span></td></tr>`).join("")}</tbody></table></div></div>
      ${list.length > flt.show ? `<div class="ctrls"><button class="chip" id="fnMore">Show ${Math.min(200, list.length - flt.show)} more</button></div>` : ""}
      <div class="panel"><h2>Search inside the filings text</h2><p class="cap">Full-text search across ${esc(sym)}'s filings on SEC EDGAR (opens sec.gov).</p>
        <div class="ctrls"><input id="fnFts" class="pc-in" placeholder='e.g. "data center" capacity' style="width:340px"><button class="chip" id="fnFtsGo">Search EDGAR</button></div></div>`;
    $("fnBody").querySelectorAll("[data-ff]").forEach(c => c.onclick = () => { flt.form = c.dataset.ff; flt.show = 200; filings(d); });
    $("fnFq").oninput = e => { flt.q = e.target.value; flt.show = 200; const p = e.target.selectionStart; filings(d); const el = $("fnFq"); el.focus(); el.setSelectionRange(p, p); };
    $("fnFy").onchange = e => { flt.year = e.target.value; filings(d); };
    if ($("fnMore")) $("fnMore").onclick = () => { flt.show += 200; filings(d); };
    const fts = () => { const t = $("fnFts").value.trim(); if (!t) return; window.open(`https://www.sec.gov/edgar/search/#/q=${encodeURIComponent(t)}&ciks=${String(cik).padStart(10, "0")}`, "_blank", "noopener"); };
    $("fnFtsGo").onclick = fts; $("fnFts").onkeydown = e => { if (e.key === "Enter") fts(); };
    $("fnBody").querySelectorAll("[data-share]").forEach(c => c.onclick = () => {
      const r = list[+c.dataset.share], i2 = (d.yf && d.yf.info) || {};
      card({ title: `${i2.longName || d.fil.n || sym} (${sym})`, sub: "SEC filing", metric: "Form", value: r[1], period: `Filed ${r[0]}${r[6] ? " · period " + r[6] : ""}`,
        lines: [r[2] || "", itemTxt(r[3])].filter(Boolean), source: url(r).replace("https://", ""), link: url(r), file: `${sym}-${r[1].replace(/\W/g, "")}-${r[0]}.png` });
    });
  }

  /* ---------- short interest */
  function shortView(d) {
    const s = d.sh || {}, si = s.si || [], sv = s.sv || [], i = (d.yf && d.yf.info) || {}, yh = (d.yf && d.yf.si_hist) || [];
    const last = si[si.length - 1], prev = si[si.length - 2];
    const fl = i.floatShares;
    const tiles = [["Shares short", last ? big(last.s, null) : big(i.sharesShort, null)], ["Settlement date", last ? last.d : (i.dateShortInterest || "—")],
      ["Change vs prior", last && prev && prev.s ? sgnPct(last.s / prev.s - 1) : (i.sharesShort && i.sharesShortPriorMonth ? sgnPct(i.sharesShort / i.sharesShortPriorMonth - 1) : "—")],
      ["Days to cover", last && last.adv > 0 ? num(last.s / last.adv, 2) : (i.shortRatio ? num(i.shortRatio, 1) : "—")],
      ["Short % of float", last && fl ? pct(last.s / fl) : pct(i.shortPercentOfFloat)], ["Float", big(fl, null)]];
    const svr = sv.map(r => r[2] ? r[1] / r[2] : null), ma = svr.map((_, k) => { const w = svr.slice(Math.max(0, k - 19), k + 1).filter(v => v != null); return w.length ? w.reduce((a, b) => a + b, 0) / w.length : null; });
    // FINRA rounds days to cover to whole days; work it out from shares short over average daily volume instead
    const hist = si.length ? si.map(r => Object.assign({}, r, { dtc: r.adv > 0 && r.s != null ? r.s / r.adv : r.dtc })) : yh.map(h => ({ d: h.d, s: h.s, dtc: h.dtc }));
    $("fnBody").innerHTML = `
      <div class="fgrid" style="grid-template-columns:repeat(6,1fr);margin-bottom:12px">${tiles.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:15px">${esc(v)}</div></div>`).join("")}</div>
      <div class="two"><div class="panel"><h2>Short interest and days to cover</h2><p class="cap">${si.length ? "FINRA consolidated short interest, reported twice a month." : "Yahoo Finance snapshots; the FINRA history fills in after the next data run."}</p><div class="chartbox lg"><canvas id="fnS1"></canvas></div></div>
      <div class="panel"><h2>Daily short-sale volume ratio</h2><p class="cap">FINRA Reg SHO: short sales as a share of off-exchange (TRF) volume. Not short interest; most market makers' trades count as short.</p><div class="chartbox lg"><canvas id="fnS2"></canvas></div></div></div>
      <div class="panel" style="padding:0;overflow:hidden"><table><thead><tr><th>Settlement</th><th>Shares short</th><th>Change</th><th>Avg daily volume</th><th>Days to cover</th></tr></thead>
      <tbody>${hist.slice().reverse().slice(0, 24).map((r, k, a) => { const p = a[k + 1]; return `<tr><td>${r.d}</td><td>${big(r.s, null)}</td><td class="${p && p.s ? cls(r.s / p.s - 1) : ""}">${p && p.s ? sgnPct(r.s / p.s - 1) : "—"}</td><td>${r.adv ? big(+r.adv, null) : "—"}</td><td>${r.dtc != null ? num(+r.dtc, 2) : "—"}</td></tr>`; }).join("")}</tbody></table></div>
      <div class="ctrls"><button class="chip" id="fnSiShare">Share card</button></div>`;
    bar("fnS1", hist.map(r => r.d), [ds("Shares short", hist.map(r => r.s), COL.red), ds("Days to cover", hist.map(r => r.dtc != null ? +r.dtc : null), COL.gold, { type: "line", yAxisID: "y2", fmt: v => num(v, 1) })], { y2: v => num(v, 1) });
    bar("fnS2", sv.map(r => r[0]), [ds("Short volume ratio", svr, "rgba(224,106,80,.45)", { type: "line", borderWidth: 1 }), ds("20-day average", ma, COL.gold, { type: "line" })], { yfmt: v => (v * 100).toFixed(0) + "%" });
    $("fnSiShare").onclick = () => card({ title: `${i.longName || sym} (${sym})`, sub: "Short interest", metric: "Shares sold short", value: tiles[0][1], period: `Settlement ${tiles[1][1]}`,
      change: `${tiles[2][1]} vs prior · ${tiles[3][1]} days to cover · ${tiles[4][1]} of float`, spark: hist.slice(-12).map(r => ({ v: r.s, l: r.d })),
      source: si.length ? "Source: FINRA consolidated short interest" : "Source: Yahoo Finance", link: linkFor("short") });
  }

  /* ---------- 13F holders */
  function ownView(d) {
    const o = d.own, fin = d.fin || {}, i = (d.yf && d.yf.info) || {};
    if (!o) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">13F holdings for ${esc(sym)} are not built yet. They come from SEC's quarterly 13F data sets and update when SEC publishes the next set.</p></div>`; return; }
    const so = (fin.so && fin.so.val) || i.sharesOutstanding;
    const tiles = [["Quarter", o.period], ["13F holders", (o.holders || 0).toLocaleString()], ["Institutional shares", big(o.sh, null)], ["% of shares out", so ? pct(o.sh / so) : "—"],
      ["Value reported", big(o.val, "USD")], ["New positions", String(o.new_n ?? "—")], ["Closed positions", String(o.out_n ?? "—")]];
    const h = o.hist || [];
    const tr = (r) => `<tr><td style="text-align:left;white-space:normal">${esc(r.n || r.cik)}</td><td>${big(r.sh, null)}</td><td>${so ? pct(r.sh / so, 2) : "—"}</td><td>${big(r.val, "USD")}</td>
      <td class="${cls(r.chg)}">${r.out ? "Sold out" : r.new ? "New" : r.chg == null ? "—" : (r.chg > 0 ? "+" : "") + big(r.chg, null)}</td><td class="${cls(r.chg)}">${r.chg != null && !r.new && !r.out && r.sh - r.chg ? sgnPct(r.chg / (r.sh - r.chg)) : ""}</td></tr>`;
    const th = `<thead><tr><th style="text-align:left">Manager</th><th>Shares</th><th>% out</th><th>Value</th><th>Change (shares)</th><th>Change</th></tr></thead>`;
    $("fnBody").innerHTML = `
      <div class="fgrid" style="grid-template-columns:repeat(7,1fr);margin-bottom:12px">${tiles.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:15px">${esc(v)}</div></div>`).join("")}</div>
      <div class="panel"><h2>Holders and institutional shares by quarter</h2><div class="chartbox"><canvas id="fnO1"></canvas></div></div>
      <div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">Top holders · ${esc(o.period)} vs ${esc(o.prior || "—")}</h2><div style="overflow:auto;max-height:56vh"><table>${th}<tbody>${(o.top || []).map(tr).join("")}</tbody></table></div></div>
      <div class="two"><div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">Biggest buyers</h2><table>${th}<tbody>${(o.buyers || []).map(tr).join("")}</tbody></table></div>
      <div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">Biggest sellers</h2><table>${th}<tbody>${(o.sellers || []).map(tr).join("")}</tbody></table></div></div>
      <div class="ctrls"><button class="chip" id="fnOShare">Share card</button></div>
      <p class="note">From SEC Form 13F data sets: long share positions of managers with over $100M in US equities, filed up to 45 days after quarter end. Options and short positions are not in 13F.</p>`;
    bar("fnO1", h.map(x => x.p), [ds("Institutional shares", h.map(x => x.sh), COL.blue, { fmt: v => big(v, null) }), ds("Holders", h.map(x => x.holders), COL.gold, { type: "line", yAxisID: "y2", fmt: v => v.toLocaleString() })], { y2: v => v.toLocaleString() });
    $("fnOShare").onclick = () => card({ title: `${i.longName || fin.n || sym} (${sym})`, sub: "13F institutional ownership", metric: "Institutional shares", value: big(o.sh, null),
      period: `Quarter ended ${o.period} · ${(o.holders || 0).toLocaleString()} holders`, change: so ? `${pct(o.sh / so)} of shares outstanding` : "",
      lines: (o.buyers || []).slice(0, 3).map(r => `Bought: ${r.n} +${big(r.chg, null)}`), spark: h.slice(-12).map(x => ({ v: x.sh, l: x.p })), source: "Source: SEC Form 13F data sets", link: linkFor("own") });
  }

  /* ---------- earnings */
  function earnView(d) {
    const y = d.yf || {}, i = y.info || {}, E = (y.earnings || []).filter(r => r.act != null || r.est != null);
    const past = E.filter(r => r.act != null), next = E.find(r => r.act == null && r.d >= new Date().toISOString().slice(0, 10));
    const beats = past.filter(r => r.est != null && r.act >= r.est).length;
    const tiles = [["Next earnings", next ? next.d : (i.earningsTimestampStart || i.earningsTimestamp || "—")], ["Next EPS estimate", next && next.est != null ? num(next.est) : "—"],
      ["Beat rate", past.length ? `${beats} of ${past.filter(r => r.est != null).length}` : "—"], ["Analyst target (mean)", i.targetMeanPrice ? "$" + num(i.targetMeanPrice) : "—"],
      ["Target range", i.targetLowPrice ? `$${num(i.targetLowPrice, 0)} – $${num(i.targetHighPrice, 0)}` : "—"], ["Rating", (i.recommendationKey || "—").replace("_", " ")],
      ["Analysts", i.numberOfAnalystOpinions || "—"], ["Upside to target", i.targetMeanPrice && i.currentPrice ? sgnPct(i.targetMeanPrice / i.currentPrice - 1) : "—"]];
    $("fnBody").innerHTML = `
      <div class="fgrid" style="grid-template-columns:repeat(8,1fr);margin-bottom:12px">${tiles.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:14px">${esc(v)}</div></div>`).join("")}</div>
      <div class="panel"><h2>EPS: estimate vs reported</h2><div class="chartbox lg"><canvas id="fnE1"></canvas></div></div>
      <div class="panel" style="padding:0;overflow:hidden"><table><thead><tr><th>Date</th><th>EPS estimate</th><th>Reported</th><th>Surprise</th></tr></thead>
      <tbody>${E.slice().reverse().map(r => `<tr><td>${r.d}</td><td>${r.est != null ? num(r.est) : "—"}</td><td>${r.act != null ? num(r.act) : "—"}</td><td class="${cls(r.sur)}">${r.sur != null ? (r.sur > 0 ? "+" : "") + num(r.sur, 1) + "%" : ""}</td></tr>`).join("")}</tbody></table></div>
      <p class="note">Estimates and reported (adjusted) EPS from Yahoo Finance; GAAP EPS from the filings is on the Income statement.</p>`;
    bar("fnE1", past.map(r => r.d), [ds("Estimate", past.map(r => r.est), "rgba(138,154,146,.6)", { fmt: v => num(v) }), ds("Reported", past.map(r => r.act), past.map(r => r.est != null && r.act < r.est ? COL.red : COL.green), { fmt: v => num(v) })], { yfmt: v => num(v, 2) });
  }


  /* ---------- analytics (data/sec/an/<T>.json, built by the analytics job) */
  const fk = (kind, v, c) => v == null || !Number.isFinite(v) ? "—" : kind === "pct" ? pct(v) : kind === "days" ? Math.round(v) + "d" : num(v, kind === "x" ? 2 : 2) + (kind === "x" ? "x" : "");
  const SEVC = { high: COL.red, med: COL.gold, low: COL.grey };
  const ord = n => n + ((n % 100 >= 11 && n % 100 <= 13) ? "th" : ({1: "st", 2: "nd", 3: "rd"}[n % 10] || "th"));
  const TONE = { red: COL.red, amber: COL.gold, green: COL.green };
  const RSTATE = {};
  const HELP = { esc, big, pct, num, sgnPct, card: o => card(o), linkFor: (v, e) => linkFor(v, e), charts, go: (t, v) => go(t, v) };
  const LOWER_BETTER = new Set(["dio", "dso", "sbci", "ndebitda", "ndadj", "capexi", "dil", "gwta", "capexda"]);
  function spark(vals, w = 120, h = 28, color = COL.blue) {
    const v = (vals || []).map(x => x == null || !Number.isFinite(x) ? null : x), ok = v.filter(x => x != null);
    if (ok.length < 2) return "";
    const mn = Math.min(...ok), mx = Math.max(...ok), r = (mx - mn) || 1, step = w / (v.length - 1);
    let d = "", pen = false;
    v.forEach((x, i) => { if (x == null) { pen = false; return; } const X = (i * step).toFixed(1), Y = (h - 3 - (x - mn) / r * (h - 6)).toFixed(1); d += (pen ? "L" : "M") + X + "," + Y; pen = true; });
    const li = v.length - 1 - [...v].reverse().findIndex(x => x != null);
    return `<svg width="${w}" height="${h}" style="vertical-align:middle"><path d="${d}" fill="none" stroke="${color}" stroke-width="1.6"/><circle cx="${(li * step).toFixed(1)}" cy="${(h - 3 - (v[li] - mn) / r * (h - 6)).toFixed(1)}" r="2.4" fill="${color}"/></svg>`;
  }
  function arrow(k, now, then) {
    if (now == null || then == null) return "";
    const up = now > then, good = LOWER_BETTER.has(k) ? !up : up, same = Math.abs(now - then) < Math.abs(then || 1) * 0.02;
    return same ? `<span class="flat">→</span>` : `<span style="color:${good ? COL.green : COL.red}">${up ? "▲" : "▼"}</span>`;
  }
  const badge = (txt, color) => `<span style="display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;background:${color}22;color:${color};border:1px solid ${color}55">${esc(txt)}</span>`;

  function analyticsView(d) {
    const a = d.an;
    if (!a) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">Analytics for ${esc(sym)} are built after its SEC financials load.</p></div>`; return; }
    const cur = a.cur || "USD", m = a.moat || {}, cy = a.cycle || {}, g = a.mgmt || {}, F = a.flags || [];
    const nHigh = F.filter(f => f.sev === "high").length, nMed = F.filter(f => f.sev === "med").length;
    const tiles = [
      ["Sector group", esc(a.grpLabel)],
      ["Moat", m.score != null ? `${Math.round(m.score)}/100 ${m.trend ? badge(m.trend, m.trend === "widening" ? COL.green : m.trend === "narrowing" ? COL.red : COL.grey) : ""}` : "—"],
      ["Capital cycle", cy.phase ? badge(cy.phase.split(":")[0], TONE[cy.tone] || COL.grey) : "—"],
      ["Red flags", `${nHigh ? badge(nHigh + " high", COL.red) : ""} ${nMed ? badge(nMed + " medium", COL.gold) : ""}${!nHigh && !nMed ? badge("none major", COL.green) : ""}`],
      ["Piotroski F", a.piotroski ? `${a.piotroski.score} of ${a.piotroski.of}` : "—"],
      ["Beneish M", a.beneish ? num(a.beneish.m, 2) : "—"],
      ["Altman Z", a.altman ? num(a.altman.z, 2) : "—"],
      ["Incremental ROIC (5y)", g.incremental_roic_5y != null ? pct(g.incremental_roic_5y) : "—"]];
    const K = a.kpis || [], med = a.sectorMed || {};
    const kRows = K.map(k => `<tr><td>${esc(k.l)}</td><td><b>${fk(k.kind, k.v)}</b> <span class="flat" style="font-size:10px">${esc(k.asof)}${k.src === "ttm" ? " TTM" : ""}</span></td>
      <td>${fk(k.kind, k.y1)} ${arrow(k.k, k.v, k.y1)}</td><td>${fk(k.kind, k.y3)} ${arrow(k.k, k.v, k.y3)}</td><td>${spark(k.spark)}</td>
      <td>${k.pctl10y != null ? ord(Math.round(k.pctl10y * 100)) : "—"}</td><td class="flat">${med[k.k] != null ? fk(k.kind, med[k.k]) : "—"}</td>
      <td><span class="chip" data-kc="${esc(k.k)}" style="padding:2px 8px">Share</span></td></tr>`).join("");
    const flagRows = F.length ? F.map(f => `<div style="display:flex;gap:10px;padding:7px 0;border-bottom:1px solid var(--line-soft)"><span style="width:9px;height:9px;border-radius:50%;margin-top:5px;flex:none;background:${SEVC[f.sev]}"></span>
      <div><div style="font-size:12.5px">${esc(f.msg)}</div><div class="flat" style="font-size:10.5px">${esc(f.area)} · ${f.sev === "high" ? "high" : f.sev === "med" ? "medium" : "low"}</div></div></div>`).join("")
      : `<p class="cap">No accounting or filing warnings on the latest annual data.</p>`;
    const pio = a.piotroski ? Object.entries(a.piotroski.tests).map(([k, v]) => `<span style="margin-right:10px;font-size:11.5px;white-space:nowrap">${v == null ? '<span class="flat">–</span>' : v ? `<span class="pos">✓</span>` : `<span class="neg">✗</span>`} ${esc(k)}</span>`).join("") : "";
    const ben = a.beneish ? Object.entries(a.beneish.parts).map(([k, v]) => `<span style="margin-right:10px;font-size:11.5px">${k} ${v == null ? "—" : num(v, 2)}</span>`).join("") : "";
    const I = a.inflections || [];
    const iRows = I.length ? I.map(x => `<tr><td>${esc(x.q)}</td><td class="flat">${esc(x.area)}</td><td style="text-align:left;white-space:normal">${x.dir === "up" ? '<span class="pos">▲</span>' : x.dir === "down" ? '<span class="neg">▼</span>' : '<span style="color:var(--gold)">●</span>'} ${esc(x.msg)}</td></tr>`).join("")
      : `<tr><td class="flat" style="padding:14px">No turns in the last 12 quarters.</td></tr>`;
    const P = a.porter || {}, FO = a.forces || {};
    const fNames = [["rivalry", "Rivalry"], ["entry", "Threat of new entrants"], ["suppliers", "Supplier power"], ["buyers", "Buyer power"], ["substitutes", "Substitutes"]];
    const fRows = fNames.map(([k, l]) => { const x = FO[k] || {}; const isPct = ["suppliers", "rivalry", "entry", "substitutes"].includes(k);
      return `<tr><td style="vertical-align:top"><b>${l}</b></td><td style="text-align:left;white-space:normal;font-family:var(--ui);font-size:11.5px">${esc(P[k] || "")}</td>
      <td style="text-align:left;white-space:normal;font-family:var(--ui);font-size:11.5px">${x.v != null ? `${isPct ? pct(x.v) : Math.round(x.v) + "d"}${x.chg != null ? ` (${isPct ? (x.chg >= 0 ? "+" : "") + (x.chg * 100).toFixed(1) + " pts" : (x.chg >= 0 ? "+" : "") + Math.round(x.chg) + "d"})` : ""}<div class="flat" style="font-size:10.5px">${esc(x.proxy || "")}${x.read ? ": " + esc(x.read) : ""}</div>` : '<span class="flat">—</span>'}</td></tr>`; }).join("");
    const mg = [["Incremental ROIC, 5 years", g.incremental_roic_5y != null ? pct(g.incremental_roic_5y) : "—", "Extra operating profit after tax per dollar of extra capital"],
      ["Invested capital added, 5 years", big(g.invested_capital_change_5y, cur), ""],
      ["Buybacks, 5 years", big(g.buybacks_5y, cur), ""],
      ["Share count change, 5 years", g.share_change_5y != null ? sgnPct(g.share_change_5y) : "—", "Split-adjusted"],
      ["Average buyback price (implied)", g.implied_buyback_price ? "$" + num(g.implied_buyback_price) : "—", g.buyback_value_vs_now != null ? `Shares bought back are worth ${sgnPct(g.buyback_value_vs_now)} vs that price today` : ""],
      ["Stock pay vs buybacks, 5 years", g.sbc_offset_share != null ? pct(g.sbc_offset_share) : "—", "Share of buyback spend that only offset stock pay"],
      ["Earnings beat rate", g.beat_rate != null ? `${Math.round(g.beat_rate * 100)}% of ${g.beats_n}` : "—", g.median_surprise_pct != null ? `Median surprise ${num(g.median_surprise_pct, 1)}%` : ""],
      ["Acquisitions, 5 years", big(g.acquisitions_5y, cur), g.goodwill_impairments_5y ? `Goodwill written off ${big(g.goodwill_impairments_5y, cur)}` : "No goodwill write-offs"],
      ["Officer / director change filings, 2 years", g.officer_changes_2y != null ? String(g.officer_changes_2y) : "—", "8-K item 5.02"]];
    const peers = (a.peers || []);
    $("fnBody").innerHTML = `
      <div class="fgrid" style="grid-template-columns:repeat(8,1fr);margin-bottom:12px">${tiles.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:13px">${v}</div></div>`).join("")}</div>
      <div class="panel"><h2>Key metrics for ${esc(a.grpLabel.toLowerCase())}</h2>
        <p class="cap">Trailing twelve months where quarterly filings allow, otherwise the latest fiscal year. Chips show the change over one and three years: green when the move is good for the business. The bar shows where today sits in the company's own 10-year range.</p>
        ${REPORT.metricCards(K, med, fk, HELP)}</div>
      <div class="two">
        <div class="panel"><h2>Accounting and filing checks</h2>${flagRows}
          ${a.piotroski ? `<div class="sechead">Piotroski F-score ${a.piotroski.score} of ${a.piotroski.of} · ${esc(a.piotroski.fy)}</div><div>${pio}</div>` : ""}
          ${a.beneish ? `<div class="sechead">Beneish M-score ${num(a.beneish.m, 2)} · ${esc(a.beneish.fy)} (above −1.78 is a warning)</div><div class="flat">${ben}</div>` : ""}
          ${a.altman ? `<div class="sechead">Altman Z ${num(a.altman.z, 2)} · ${esc(a.altman.fy)}</div><p class="cap">Below 1.81 distress, above 2.99 safe${a.altman.market_value ? "" : "; book equity used in place of market value"}.</p>` : ""}</div>
        <div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">Inflections from the 10-Q and 10-K data</h2><p class="cap" style="padding:0 14px">Turns in growth, margins, cash flow, investment and capital return over the last 12 quarters, newest first.</p>
          <div style="max-height:420px;overflow:auto"><table><tbody>${iRows}</tbody></table></div></div>
      </div>
      <div class="two">
        <div class="panel"><h2>Moat ${m.trend ? badge(m.trend, m.trend === "widening" ? COL.green : m.trend === "narrowing" ? COL.red : COL.grey) : ""}</h2>
          <p class="cap">Return on capital, its stability, gross margin and share of sector revenue, latest 3 years against the 3 before.</p>
          <div class="fgrid" style="grid-template-columns:repeat(4,1fr);margin-bottom:10px">
            ${[["Score now", m.score != null ? Math.round(m.score) : "—"], ["3 years ago", m.score_3y_ago != null ? Math.round(m.score_3y_ago) : "—"],
              [a.grp === "financials" ? "ROE (3y avg)" : "ROIC (3y avg)", pct(m.roic_avg3)], ["Prior 3 years", pct(m.roic_avg_prior3)], ["Gross margin (3y)", pct(m.gm_avg3)], ["Prior 3 years", pct(m.gm_avg_prior3)],
              ["Sector revenue share", pct(m.share_now)], ["3 years ago", pct(m.share_3y_ago)]].map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:13px">${v}</div></div>`).join("")}</div>
          <div class="chartbox"><canvas id="fnM1"></canvas></div></div>
        <div class="panel"><h2>Capital cycle ${cy.phase ? badge(cy.phase.split(":")[0], TONE[cy.tone] || COL.grey) : ""}</h2>
          <p class="cap">${esc(cy.phase || "Not enough history.")} Supply follows capital: heavy spending when returns are high tends to bring returns down later.</p>
          <div class="fgrid" style="grid-template-columns:repeat(4,1fr);margin-bottom:10px">
            ${[["Capex / revenue", pct(cy.capexi)], ["Own 10y median", pct(cy.capexi_median)], ["Capex / D&A", cy.capexda != null ? num(cy.capexda, 1) + "x" : "—"], ["Asset growth (3y/yr)", pct(cy.asset_growth_3y)],
              ["Capex growth (3y/yr)", pct(cy.capex_growth_3y)], ["ROIC now", pct(cy.roic_now)], ["ROIC 3y ago", pct(cy.roic_3y_ago)], ["Fiscal year", esc(cy.fy || "—")]].map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v" style="font-size:13px">${v}</div></div>`).join("")}</div>
          <div class="chartbox"><canvas id="fnM2"></canvas></div></div>
      </div>
      <div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">Porter's five forces</h2><p class="cap" style="padding:0 14px">Industry read for ${esc(a.grpLabel.toLowerCase())}, beside what ${esc(sym)}'s own numbers show.</p>
        <table><thead><tr><th style="text-align:left">Force</th><th style="text-align:left">Industry</th><th style="text-align:left">${esc(sym)}'s numbers</th></tr></thead><tbody>${fRows}</tbody></table></div>
      <div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">Management and capital allocation record</h2>
        <table><tbody>${mg.map(r => `<tr><td>${r[0]}</td><td><b>${r[1]}</b></td><td class="flat" style="text-align:left;white-space:normal">${esc(r[2])}</td></tr>`).join("")}</tbody></table>
        <p class="note" style="padding:0 14px 10px">Guidance accuracy needs the numbers in each earnings release and is not tracked yet.</p></div>
      <div class="panel" style="padding:0;overflow:hidden"><h2 style="padding:12px 14px 0">How ${esc(sym)} compares with ${esc(a.grpLabel.toLowerCase())} peers</h2>
        <div style="overflow:auto;max-height:60vh"><table id="fnPeer"><thead><tr><th>Ticker</th><th>Mkt cap</th><th>Rev growth</th><th>Gross m.</th><th>Op. m.</th><th>ROIC</th><th>FCF m.</th><th>Fwd P/E</th><th>Moat</th><th>Cycle</th><th>Flags</th><th>F-score</th></tr></thead>
        <tbody>${peers.map(r => `<tr data-t="${esc(r.t)}" style="cursor:pointer;${r.t === sym ? "background:#15201A" : ""}"><td><b>${esc(r.t)}</b></td><td>${big(r.mcap, "USD")}</td><td class="${cls(r.revg)}">${pct(r.revg)}</td><td>${pct(r.gm)}</td><td>${pct(r.om)}</td><td>${pct(r.roic)}</td><td>${pct(r.fcfm)}</td>
          <td>${r.fpe && r.fpe > 0 ? num(r.fpe, 1) : "—"}</td><td>${r.moat != null ? Math.round(r.moat) : "—"} ${r.moatTrend === "widening" ? '<span class="pos">▲</span>' : r.moatTrend === "narrowing" ? '<span class="neg">▼</span>' : ""}</td>
          <td>${r.cycle ? `<span style="color:${TONE[r.cycle]}">●</span>` : ""}</td><td>${r.flagsHigh ? `<span class="neg">${r.flagsHigh}</span>` : ""}${r.flagsMed ? ` <span style="color:var(--gold)">${r.flagsMed}</span>` : ""}${!r.flagsHigh && !r.flagsMed ? '<span class="flat">0</span>' : ""}</td><td>${r.fscore ?? "—"}</td></tr>`).join("")}</tbody></table></div></div>
      <p class="note">Built from the SEC filings each evening. Variables used: revenue, cost of revenue, gross profit, R&amp;D, SG&amp;A, operating income, pretax income, tax, net income, D&amp;A, stock pay, operating cash flow, capex, acquisitions, buybacks, dividends, debt issued and repaid, cash, short-term investments, receivables, inventory, current assets and liabilities, PP&amp;E, goodwill and impairments, total assets and liabilities, retained earnings, equity, deferred revenue, diluted and outstanding shares, filing types and 8-K items, Yahoo market cap and earnings estimates.</p>`;
    $("fnBody").querySelectorAll("[data-kc]").forEach(b => b.onclick = () => {
      const k = K.find(x => x.k === b.dataset.kc), i2 = (d.yf && d.yf.info) || {};
      card({ title: `${i2.longName || a.n || sym} (${sym})`, sub: a.grpLabel + " · key metric", metric: k.l, value: fk(k.kind, k.v), period: `${k.asof}${k.src === "ttm" ? " trailing 12 months" : ""}`,
        change: k.y1 != null ? `${fk(k.kind, k.y1)} a year earlier` + (k.y3 != null ? ` · ${fk(k.kind, k.y3)} three years earlier` : "") : "", changeUp: null,
        spark: (k.spark || []).map((v, j) => ({ v, l: (k.sparkL || [])[j] })), source: "Source: SEC filings", link: linkFor("an") });
    });
    $("fnPeer").querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => go(tr.dataset.t, "an"));
    const AN = a.annual || {};
    bar("fnM1", AN.labels || [], [ds(a.grp === "financials" ? "ROE" : "ROIC", AN.roic || [], COL.green, { type: "line" }), ds("Gross margin", AN.gm || [], COL.blue, { type: "line" }), ds("Operating margin", AN.om || [], COL.gold, { type: "line" })], { yfmt: v => (v * 100).toFixed(0) + "%" });
    bar("fnM2", AN.labels || [], [ds("Capex / revenue", AN.capexi || [], "rgba(90,169,230,.7)"), ds(a.grp === "financials" ? "ROE" : "ROIC", AN.roic || [], COL.green, { type: "line", yAxisID: "y2" })], { yfmt: v => (v * 100).toFixed(0) + "%", y2: v => (v * 100).toFixed(0) + "%" });
  }

  /* ---------- sectors page */
  let SECT = null, secOpen = null;
  function valBar(members) {
    const st = (members || []).map(r => (RIDX[r.t] || {}).stars).filter(v => v != null);
    if (!st.length) return "";
    const n = st.length, u = st.filter(v => v >= 4).length, f = st.filter(v => v === 3).length, o = n - u - f;
    return `<div style="display:flex;height:6px;border-radius:3px;overflow:hidden;margin-top:7px" title="${u} below fair value · ${f} near · ${o} above">
      <span style="width:${u / n * 100}%;background:${COL.green}"></span><span style="width:${f / n * 100}%;background:${COL.gold}"></span><span style="width:${o / n * 100}%;background:${COL.red}"></span></div>
      <div style="font-size:10px;color:var(--faint);margin-top:3px">${u} cheap · ${f} fair · ${o} rich (DCF)</div>`;
  }
  const upCol = u => u == null ? "rgba(138,154,146,.55)" : u > 0.15 ? "rgba(52,194,137,.7)" : u < -0.15 ? "rgba(224,106,80,.7)" : "rgba(210,169,63,.7)";
  const labelPlugin = { id: "lbl", afterDatasetsDraw(ch) { const x = ch.ctx; x.save(); x.font = "600 10.5px Inter, system-ui"; x.fillStyle = "#E7EDE9";
    ch.data.datasets.forEach((d, i) => ch.getDatasetMeta(i).data.forEach((pt, j) => { const r = d.data[j]; if (r && r.t) x.fillText(r.t, pt.x + (pt.options.radius || 4) + 3, pt.y + 3); })); x.restore(); } };
  function heatCell(v, med, lowerBetter) {
    if (v == null || med == null) return "";
    const d = lowerBetter ? med - v : v - med, a = Math.min(Math.abs(d) / Math.max(Math.abs(med), 0.05), 1);
    return `background:${d >= 0 ? `rgba(52,194,137,${0.08 + a * 0.3})` : `rgba(224,106,80,${0.08 + a * 0.3})`}`;
  }
  function secVal(s) {
    const rows = s.members.map(r => Object.assign({}, r, RIDX[r.t] || {})).filter(r => r.upside != null);
    if (!rows.length) return '<p class="cap">Valuations are built in the evening data run.</p>';
    const med = rows.map(r => r.upside).sort((a, b) => a - b)[Math.floor(rows.length / 2)];
    const cheap = [...rows].sort((a, b) => b.upside - a.upside).slice(0, 5), rich = [...rows].sort((a, b) => a.upside - b.upside).slice(0, 5);
    const cnt = [5, 4, 3, 2, 1].map(k => rows.filter(r => r.stars === k).length), mx = Math.max(...cnt, 1);
    const lab = { 5: "Well below fair value", 4: "Below", 3: "Near fair value", 2: "Above", 1: "Well above" };
    const li = (r, c) => `<div data-t="${esc(r.t)}" style="display:flex;justify-content:space-between;padding:4px 0;cursor:pointer;border-bottom:1px solid var(--line-soft)"><b>${esc(r.t)}</b><span class="num" style="color:${c}">${sgnPct(r.upside)}</span></div>`;
    return `<p class="cap">Median gap between our base-case fair value and the price: <b class="${cls(med)}" style="font-size:14px">${sgnPct(med)}</b> across ${rows.length} companies.</p>
      ${[5, 4, 3, 2, 1].map((k, i) => `<div style="display:flex;align-items:center;gap:8px;margin:4px 0"><span style="width:130px;font-size:11.5px;color:var(--muted)">${lab[k]}</span>
        <div style="flex:1;height:12px;background:#1A2620;border-radius:6px;overflow:hidden"><div style="width:${cnt[i] / mx * 100}%;height:100%;background:${k >= 4 ? COL.green : k === 3 ? COL.gold : COL.red}"></div></div><span class="num" style="width:24px;text-align:right">${cnt[i]}</span></div>`).join("")}
      <div class="two" style="margin-top:10px"><div><div class="sechead">Most upside</div>${cheap.map(r => li(r, COL.green)).join("")}</div><div><div class="sechead">Most downside</div>${rich.map(r => li(r, COL.red)).join("")}</div></div>`;
  }
  async function sectorsView() {
    if (!SECT) SECT = await J("data/sec/an/sectors.json");
    if (!SECT) { $("fnBody").innerHTML = `<div class="panel"><p class="cap">Sector analytics are built after the SEC financials load.</p></div>`; return; }
    const G = SECT.groups || [];
    if (!secOpen) secOpen = G[0] && G[0].g;
    const s = G.find(x => x.g === secOpen) || G[0];
    const tone = p => !p ? COL.grey : /^Late/.test(p) ? COL.red : /^Capital discipline|returns rising/.test(p) ? COL.green : COL.gold;
    const cards = G.map(x => `<div class="stat" data-sg="${x.g}" style="cursor:pointer;${x.g === s.g ? "border-color:var(--brand)" : ""}"><div class="k">${esc(x.label)} · ${x.n}</div>
      <div style="margin:6px 0">${x.phase ? badge(x.phase.split(":")[0], tone(x.phase)) : '<span class="flat">—</span>'}</div>
      <div class="num" style="font-size:11px;color:var(--muted)">Growth ${pct(x.med.revg)} · Op. m. ${pct(x.med.om)} · ROIC ${pct(x.med.roic)}</div>${valBar(x.members)}</div>`).join("");
    const P = s.porter || {};
    $("fnBody").innerHTML = `
      <div class="fgrid" style="grid-template-columns:repeat(5,1fr);margin-bottom:12px">${cards}</div>
      <div class="panel"><h2>${esc(s.label)} ${s.phase ? badge(s.phase, tone(s.phase)) : ""}</h2>
        <p class="cap">Medians across ${s.n} companies: revenue growth ${pct(s.med.revg)}, gross margin ${pct(s.med.gm)}, operating margin ${pct(s.med.om)}, ROIC ${pct(s.med.roic)}, FCF margin ${pct(s.med.fcfm)}. Key metrics tracked: ${esc((s.kpis || []).join(", ").toLowerCase())}.</p>
        <div class="two"><div><div class="sechead">Capital cycle: sector capex / revenue and ROIC</div><div class="chartbox lg"><canvas id="fnS9"></canvas></div></div>
        <div><div class="sechead">Five forces</div>${[["Rivalry", "rivalry"], ["New entrants", "entry"], ["Suppliers", "suppliers"], ["Buyers", "buyers"], ["Substitutes", "substitutes"]].map(([l, k]) => `<p class="cap" style="margin:0 0 7px"><b style="color:var(--txt)">${l}:</b> ${esc(P[k] || "")}</p>`).join("")}
          <div class="sechead">Moats widening</div><p class="cap">${s.widening.length ? s.widening.map(esc).join(", ") : "None"}</p>
          <div class="sechead">Moats narrowing</div><p class="cap">${s.narrowing.length ? s.narrowing.map(esc).join(", ") : "None"}</p>
          <div class="sechead">Most accounting flags</div><p class="cap">${s.mostFlags.length ? s.mostFlags.map(esc).join(", ") : "None"}</p></div></div></div>
      <div class="two"><div class="panel"><h2>Growth against profitability</h2><p class="cap">Each bubble is a company: across is revenue growth, up is operating margin, size is market cap. Green bubbles trade below our fair value, red above, amber near it.</p><div class="chartbox" style="height:340px"><canvas id="fnSecB"></canvas></div></div>
        <div class="panel"><h2>Valuation snapshot</h2>${secVal(s)}</div></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto;max-height:70vh"><table id="fnSecT"><thead><tr><th>Ticker</th><th>Company</th><th>Mkt cap</th><th>Rev growth</th><th>Gross m.</th><th>Op. m.</th><th>ROIC</th><th>FCF m.</th><th>Fwd P/E</th><th>DCF upside</th><th>Valuation</th><th>Moat</th><th>Cycle</th><th>Flags</th><th>F-score</th><th>M-score</th><th>Z</th></tr></thead>
        <tbody>${s.members.map(r => `<tr data-t="${esc(r.t)}" style="cursor:pointer"><td><b>${esc(r.t)}</b>${r.ai ? ' <span class="tag2 c">AI</span>' : ""}</td><td style="text-align:left;max-width:200px;overflow:hidden;text-overflow:ellipsis">${esc(r.n || "")}</td>
          <td>${big(r.mcap, "USD")}</td><td style="${heatCell(r.revg, s.med.revg)}">${pct(r.revg)}</td><td style="${heatCell(r.gm, s.med.gm)}">${pct(r.gm)}</td><td style="${heatCell(r.om, s.med.om)}">${pct(r.om)}</td><td style="${heatCell(r.roic, s.med.roic)}">${pct(r.roic)}</td><td style="${heatCell(r.fcfm, s.med.fcfm)}">${pct(r.fcfm)}</td><td>${r.fpe && r.fpe > 0 ? num(r.fpe, 1) : "—"}</td>
          <td class="${cls((RIDX[r.t] || {}).upside)}">${(RIDX[r.t] || {}).upside == null ? "—" : sgnPct(RIDX[r.t].upside)}</td><td style="white-space:nowrap">${(() => { const v = (RIDX[r.t] || {}).stars; return v == null ? '<span class="flat">—</span>' : [1, 2, 3, 4, 5].map(i => `<span style="color:${i <= v ? (v >= 4 ? COL.green : v === 3 ? COL.gold : COL.red) : "#22302A"}">●</span>`).join(""); })()}</td>
          <td>${r.moat != null ? Math.round(r.moat) : "—"} ${r.moatTrend === "widening" ? '<span class="pos">▲</span>' : r.moatTrend === "narrowing" ? '<span class="neg">▼</span>' : ""}</td>
          <td>${r.cycle ? `<span style="color:${TONE[r.cycle]}">●</span>` : ""}</td><td>${r.flagsHigh ? `<span class="neg">${r.flagsHigh}</span>` : ""}${r.flagsMed ? ` <span style="color:var(--gold)">${r.flagsMed}</span>` : ""}${!r.flagsHigh && !r.flagsMed ? '<span class="flat">0</span>' : ""}</td>
          <td>${r.fscore ?? "—"}</td><td class="${r.mscore != null && r.mscore > -1.78 ? "neg" : ""}">${r.mscore != null ? num(r.mscore, 2) : "—"}</td><td class="${r.z != null && r.z < 1.81 ? "neg" : ""}">${r.z != null ? num(r.z, 1) : "—"}</td></tr>`).join("")}</tbody></table></div></div>
      <p class="note">Sector groups use Yahoo's industry tags, with power and AI-cloud names grouped by business. Moat ▲▼ is the direction over 3 years; cycle dot is green for capital discipline, amber for heavy investment, red for a late investment boom. Red numbers in flags are high-severity accounting or filing warnings, amber medium. Updated ${esc(String(SECT.updated || "").slice(0, 10))}.</p>`;
    $("fnBody").querySelectorAll("[data-sg]").forEach(c => c.onclick = () => { secOpen = c.dataset.sg; sectorsView(); });
    $("fnBody").querySelectorAll("div[data-t]").forEach(c => c.onclick = () => go(c.dataset.t, "report"));
    $("fnSecT").querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => go(tr.dataset.t, "report"));
    const pts = s.members.filter(r => r.revg != null && r.om != null && r.mcap).map(r => ({ x: Math.max(-40, Math.min(r.revg * 100, 120)), y: Math.max(-60, Math.min(r.om * 100, 80)), r: Math.max(4, Math.min(28, Math.sqrt(r.mcap / 1e9) * 0.55)), t: r.t, up: (RIDX[r.t] || {}).upside }));
    if (charts.fnSecB) { try { charts.fnSecB.destroy(); } catch (e) { } }
    if ($("fnSecB")) charts.fnSecB = new Chart($("fnSecB"), { type: "bubble", data: { datasets: [{ data: pts, backgroundColor: pts.map(p => upCol(p.up)), borderColor: "rgba(255,255,255,.25)", borderWidth: 1 }] }, plugins: [labelPlugin],
      options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => `${c.raw.t}: growth ${c.raw.x.toFixed(1)}%, margin ${c.raw.y.toFixed(1)}%${c.raw.up != null ? ", DCF upside " + (c.raw.up * 100).toFixed(0) + "%" : ""}` } } },
        onClick: (e, el) => { if (el.length) go(pts[el[0].index].t, "report"); },
        scales: { x: { title: { display: true, text: "Revenue growth, %", color: COL.tick }, ticks: { color: COL.tick }, grid: { color: COL.grid } }, y: { title: { display: true, text: "Operating margin, %", color: COL.tick }, ticks: { color: COL.tick }, grid: { color: COL.grid } } } } });
    const H = s.cycle || [];
    bar("fnS9", H.map(h => String(h.y)), [ds("Capex / revenue", H.map(h => h.capexi), "rgba(90,169,230,.7)"), ds("ROIC", H.map(h => h.roic), COL.green, { type: "line", yAxisID: "y2" })], { yfmt: v => (v * 100).toFixed(0) + "%", y2: v => (v * 100).toFixed(0) + "%" });
  }

  return { show, go, covered };
})();
