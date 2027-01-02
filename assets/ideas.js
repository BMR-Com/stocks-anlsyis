/* 2027 Irrational Ideas tab: the 76-name list with one-page notes, and a reckoner of
   Irrational Analysis's published work by theme and by stock (our own summaries, with links).
   Static text: data/ideas/list|themes|stocks|past|log.json. Nightly prices: live.json, px.json (ideas_engine.py). */
"use strict";
const IDEAS = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const pc = (v, d = 0) => !ok(v) ? `<span class="flat">—</span>` : `<span class="${v >= 0 ? "pos" : "neg"}">${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(d)}%</span>`;
  const cp = v => pc(v).replace(/class="(pos|neg)"/, (m, c) => `class="${c === "pos" ? "neg" : "pos"}"`);   // colors reversed: a rise is bad for a short
  const SUB = "https://irrationalanalysis.substack.com/p/";
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const day = d => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(d || ""); return m ? `${+m[3]} ${MON[m[2] - 1]} ${m[1]}` : esc(d || "—"); };
  const CUR = { USD: "$", EUR: "€", GBP: "£", JPY: "¥", TWD: "NT$", CNY: "CNY ", CHF: "CHF ", SGD: "S$", KRW: "₩" };
  const money = (v, c) => !ok(v) ? "—" : (CUR[c] ?? (c ? c + " " : "")) + (v >= 1000 ? Math.round(v).toLocaleString("en-US") : (+v).toFixed(2));
  const big = v => !ok(v) ? "—" : v >= 1e12 ? (v / 1e12).toFixed(2) + "T" : v >= 1e9 ? (v / 1e9).toFixed(1) + "B" : (v / 1e6).toFixed(0) + "M";
  const VT = { "Attractive": "g", "Wait for lower": "y", "Neutral": "", "Speculative": "v", "Avoid here": "r" };
  const SC = { "Bullish": "g", "Bearish": "r", "Mixed": "y", "Cautious": "y", "Cautious bull": "g" };
  const VO = ["Attractive", "Wait for lower", "Neutral", "Speculative", "Avoid here", "Cannot buy", "Not listed yet"];
  const vt = v => `<span class="id-t ${VT[v] || ""}">${esc(v)}</span>`, st = v => `<span class="id-t ${SC[v] || ""}">${esc(v)}</span>`;
  const dots = (n, w) => !ok(n) ? `<span class="flat">—</span>` : `<span class="id-dots" role="img" aria-label="${w} ${n} of 5" title="${w} ${n} of 5">${"●".repeat(n)}<i>${"●".repeat(5 - n)}</i></span>`;
  const J = {}, get = async f => { if (J[f]) return J[f]; const r = await fetch(`data/ideas/${f}.json`, { cache: "no-cache" }); if (!r.ok) throw new Error(f); return J[f] = await r.json(); };
  let built = false, view = "list", cur = null, open = null, chart = null;
  let q = "", vf = "all", pf = "all", hf = "all", sort = { k: "n", dir: 1 }, sq = "", ar = "all", lid = null;

  const key = r => r.t || String(r.n);
  const lv = r => ((J.live || {}).px || {})[r.t] || {};
  const px = r => lv(r).px ?? r.px0;
  const up = (r, k) => r[k] && ok(px(r)) ? r[k].p / px(r) - 1 : null;
  const yr = () => ((J.live || {}).asOf || "").slice(0, 4) || "Year";
  const moved = () => J.live && J.live.asOf > J.list.added;               // true once a trading day has passed since the list
  const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
  const RK = ["Zero", "Very low", "Low", "Medium-low", "Medium", "Medium-high", "High", "Very high", "Extreme"];
  const his = r => [r.top ? "top pick" : "", r.side && r.side !== "long" ? r.side : "", r.hr ? r.hr.toLowerCase() + " risk" : "", r.hw ? r.hw.toLowerCase() + " reward" : "", r.hp ? "would he buy: " + r.hp.toLowerCase() : ""].filter(Boolean).join(" · ");
  const hasStock = t => J.stocks && J.stocks.rows.some(s => s.t === t);

  function shell() {
    $("tab-ideas").innerHTML = `<div id="idRoot"><div class="ctrls" id="idTabs"></div><div id="idBody"></div></div><div id="idPrint"></div>`;
    window.addEventListener("hashchange", () => { if (location.hash.startsWith("#ideas") && $("tab-ideas").classList.contains("on")) { route(); draw(true); } });
  }
  function route() {
    const p = location.hash.slice(1).split("/").slice(1).map(decodeURIComponent);
    cur = null; open = p[1] || null;
    if (!p[0]) view = "list";
    else if (["picks", "themes", "stocks", "lists"].includes(p[0])) view = p[0];
    else { cur = J.list.rows.find(r => key(r) === p[0] || String(r.n) === p[0]); view = cur ? "note" : "list"; }
  }
  function tabs() {
    const T = [["", "2027 list"], ["picks", "Max upside picks"], ["themes", "By theme"], ["stocks", "By stock"], ["lists", "Past lists and holdings"]];
    const on = view === "note" || view === "list" ? "" : view;
    $("idTabs").innerHTML = T.map(([k, l]) => `<a class="chip ${k === on ? "on" : ""}" href="#ideas${k ? "/" + k : ""}">${l}</a>`).join("") +
      `<span class="srcbadge">${J.live && J.live.asOf ? `Prices to ${day(J.live.asOf)}` : ""}</span>`;
  }

  /* ---------- list ---------- */
  function score() {                                                       // how the list and our views have done since the list came out
    if (!moved()) return "";
    const R = J.list.rows.filter(r => !r.out && ok(lv(r).since)), g = f => avg(R.filter(f).map(r => lv(r).since)), b = J.live.bench || {};
    const by = VO.filter(v => R.some(r => r.v === v)).map(v => `${esc(v)} ${pc(g(r => r.v === v), 1)}`).join(" · ");
    return `<p class="id-intro" style="margin-top:8px"><b>Since the list (${day(J.list.added)}):</b> the average name ${pc(g(() => true), 1)}, chip fund SMH ${pc((b.SMH || {}).since, 1)}, S&amp;P 500 fund SPY ${pc((b.SPY || {}).since, 1)}.<br><b>By our view:</b> ${by}${R.some(r => r.top) ? `<br><b>By his rating:</b> top picks ${pc(g(r => r.top), 1)} · names he would short or avoid ${pc(g(r => r.side && r.side !== "long"), 1)}` : ""}</p>`;
  }
  function list() {
    const L = J.list, cats = [...new Set(L.rows.map(r => r.p))], rated = L.rows.some(r => r.hp || r.top || r.hr);
    const cnt = v => L.rows.filter(r => r.v === v).length;
    $("idBody").innerHTML = `
      <div class="panel"><h2>${esc(L.title)}</h2>
        <p class="id-intro">The ${L.rows.length} names on the 2027 list by <a href="${esc(L.url)}" target="_blank" rel="noopener">${esc(L.src)}</a>, an engineer's newsletter on chip stocks that publishes every position. Open a name for its one-page note. <b>The views, scores and price cases are ours, not his.</b> ${esc(L.status || "")}</p>${score()}</div>
      ${(L.take || []).length ? `<div class="panel"><h2>The final list between the lines</h2><div class="id-take">${L.take.map(x => `<div><h3>${esc(x[0])}</h3><p>${esc(x[1])}</p></div>`).join("")}</div></div>` : ""}
      <div class="ctrls"><input class="id-in" id="idQ" placeholder="Search name or ticker" aria-label="Search name or ticker" value="${esc(q)}">
        <span id="idV" style="display:flex;gap:6px;flex-wrap:wrap">${["all", ...VO.filter(cnt)].map(v => `<button class="chip ${v === vf ? "on" : ""}" data-v="${esc(v)}">${v === "all" ? "All" : esc(v) + " " + cnt(v)}</button>`).join("")}</span>
        <select id="idP" aria-label="Category"><option value="all">All categories</option>${cats.map(c => `<option ${c === pf ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>
        ${rated ? `<select id="idH" aria-label="His rating">${[["all", "His rating: all"], ["top", "His top picks"], ["Yes", "He would buy"], ["Maybe", "Maybe or probably"], ["Unlikely", "Unlikely to buy"], ["No", "He would not buy"], ["short", "He would short or avoid"], ["inv", "His risk above reward"]].map(([k, l]) => `<option value="${k}" ${k === hf ? "selected" : ""}>${l}</option>`).join("")}</select>` : ""}</div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto"><table id="idTbl"></table></div></div>
      ${guide()}`;
    $("idQ").oninput = e => { q = e.target.value; table(); };
    $("idP").onchange = e => { pf = e.target.value; table(); };
    if ($("idH")) $("idH").onchange = e => { hf = e.target.value; table(); };
    $("idV").querySelectorAll("[data-v]").forEach(b => b.onclick = () => { vf = b.dataset.v; $("idV").querySelectorAll("[data-v]").forEach(x => x.classList.toggle("on", x === b)); table(); });
    table();
  }
  const COL = {
    n: r => r.n, name: r => r.name.toLowerCase(), p: r => r.p, v: r => VO.indexOf(r.v), r: r => r.r, w: r => r.w, px: r => px(r),
    m1: r => lv(r).m1, m3: r => lv(r).m3, since: r => lv(r).since, ytd: r => lv(r).ytd, h52: r => lv(r).h52, fpe: r => lv(r).fpe, good: r => up(r, "good"), bad: r => up(r, "bad"), need: r => r.need && r.need.g,
  };
  function table() {
    const s = q.trim().toLowerCase();
    const rows = J.list.rows.filter(r => (vf === "all" || r.v === vf) && (pf === "all" || r.p === pf) && (hf === "all" || (hf === "top" ? r.top : hf === "short" ? r.side && r.side !== "long" : hf === "inv" ? RK.indexOf(r.hr) > RK.indexOf(r.hw) && r.hw : hf === "Maybe" ? ["Maybe", "Probably"].includes(r.hp) : r.hp === hf)) && (!s || (r.name + " " + (r.t || "") + " " + r.x + " " + (r.s || "")).toLowerCase().includes(s)));
    const g = COL[sort.k];
    rows.sort((a, b) => { const x = g(a), y = g(b); if (x == null) return 1; if (y == null) return -1; return sort.dir * (typeof x === "string" ? x.localeCompare(y) : x - y) || a.n - b.n; });
    const th = (k, l, c = "", tip = "") => `<th data-k="${k}" class="${c}" ${tip ? `title="${esc(tip)}"` : ""}>${l}${sort.k === k ? (sort.dir < 0 ? " ▼" : " ▲") : ""}</th>`;
    $("idTbl").innerHTML = `<thead><tr>${th("n", "#", "hs")}${th("name", "Name", "l")}${th("p", "Category", "l hm")}${th("v", "Our view", "l hs")}${th("r", "Risk", "l hm")}${th("w", "Reward", "l hm")}${th("px", "Last")}${th("m1", "1M", "hs")}${th("m3", "3M", "hm")}${moved() ? th("since", "Since list", "hm", "Return since " + day(J.list.added)) : ""}${th("ytd", yr(), "hm", "Return in the current calendar year")}${th("h52", "From high", "hm", "Distance to the 52-week high")}${th("fpe", "Fwd P/E", "hm", "Price divided by next year's expected earnings (Yahoo)")}${th("good", "Good case")}${th("bad", "Bad case")}${th("need", "Growth needed", "hm", "Yearly sales growth for five years that the price needs for a 10% yearly return")}</tr></thead><tbody>` +
      (rows.map(r => { const l = lv(r); return `<tr><td class="flat hs">${r.n}</td><td class="nm l"><a href="#ideas/${encodeURIComponent(key(r))}">${esc(r.name)}</a><span class="sm">${esc(r.x)}</span><span class="vm">${vt(r.v)}</span>${r.out ? `<span class="sm">${esc(r.out)}</span>` : ""}</td><td class="l flat hm" style="font-family:var(--ui);white-space:normal">${esc(r.p)}${his(r) ? `<span class="sm" style="display:block">His: ${esc(his(r))}</span>` : ""}</td><td class="l hs">${vt(r.v)}</td><td class="l hm">${dots(r.r, "Risk")}</td><td class="l hm">${dots(r.w, "Reward")}</td>
        <td>${money(px(r), r.cur || l.cur)}</td><td class="hs">${pc(l.m1)}</td><td class="hm">${pc(l.m3)}</td>${moved() ? `<td class="hm">${pc(l.since)}</td>` : ""}<td class="hm">${pc(l.ytd)}</td><td class="hm">${pc(l.h52)}</td><td class="hm">${ok(l.fpe) && l.fpe > 0 ? l.fpe.toFixed(1) : "—"}</td><td>${pc(up(r, "good"))}</td><td>${pc(up(r, "bad"))}</td><td class="hm">${r.need ? Math.round(r.need.g * 100) + "%" : "—"}</td></tr>`; }).join("") || `<tr><td colspan="16" class="flat" style="padding:18px;text-align:left">No name matches this filter.</td></tr>`) + "</tbody>";
    $("idTbl").querySelectorAll("th[data-k]").forEach(x => x.onclick = () => { const k = x.dataset.k; if (sort.k === k) sort.dir *= -1; else sort = { k, dir: ["n", "name", "p", "v", "r"].includes(k) ? 1 : -1 }; table(); });
  }
  const guide = () => `<div class="panel"><h2>How to read it</h2><div class="id-w" style="max-width:980px">
      <span>${vt("Attractive")}</span><span>The good case outweighs the bad one at today's price, and the business backs it up.</span>
      <span>${vt("Wait for lower")}</span><span>A strong company whose price already assumes most of the good news.</span>
      <span>${vt("Neutral")}</span><span>Good and bad roughly balance.</span>
      <span>${vt("Speculative")}</span><span>Could pay well, and could lose half or more. Small positions only.</span>
      <span>${vt("Avoid here")}</span><span>The price or the risks outweigh what we can see.</span></div>
      <p class="id-intro" style="margin-top:12px"><b>Good and bad case</b> are 12 to 18 month values: a multiple on the highest or lowest analyst estimate, stated in each note. They are not forecasts, and the share can move outside them. <b>Growth needed</b> is the yearly sales growth over five years that a buyer needs at today's price to earn 10% a year. Prices, estimates and valuation come from Yahoo Finance; company facts from filings, results calls and news to 31 December 2026. Research, not investment advice.</p>
      ${log()}</div>`;
  const log = () => J.log && J.log.rows ? `<p class="id-links" style="margin-top:8px">${J.log.rows.slice(0, 6).map(e => `${day(e.d)}: ${esc(e.x)}`).join("<br>")}</p>` : "";

  /* ---------- one-page note ---------- */
  function noteHTML(r, print) {
    const l = lv(r), p = px(r), c = r.cur || l.cur, G = up(r, "good"), B = up(r, "bad");
    const pos = r.good && r.bad && ok(p) ? Math.max(3, Math.min(97, (p - r.bad.p) / (r.good.p - r.bad.p) * 100)) : null;
    const li = a => `<ul>${a.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`;
    return `<article class="panel id-note"><div class="id-h"><h1>${esc(r.name)}<small>${esc(r.x)}</small></h1><span class="flat" style="font-size:12.5px">${esc(r.p)}${r.s ? " · " + esc(r.s) : ""} · ${r.n} of ${J.list.rows.length}</span></div>
      <p class="id-call">${esc(r.call)}</p>
      <div class="id-cols"><div>
        <h3>What it does</h3><p>${esc(r.what)}</p><h3>Where it stands</h3><p>${esc(r.now)}</p>
        <div class="id-pc"><div><h3>For</h3>${li(r.pro)}</div><div><h3>Against</h3>${li(r.con)}</div></div>
        <h3>Dates to watch</h3><div class="id-w">${r.watch.map(w => `<b>${esc(w[0])}</b><span>${esc(w[1])}</span>`).join("")}</div>
        <h3>What would change our view</h3><p>${esc(r.flip)}</p>
        <div class="id-box"><h3>What Irrational Analysis says</h3>${his(r) ? `<p style="margin-bottom:4px"><b>His rating: ${esc(his(r))}.</b></p>` : ""}${r.out ? `<p style="margin-bottom:4px"><b>${esc(r.out)}</b></p>` : ""}<p>${esc(r.ia)}</p>${!print && hasStock(r.t || r.name) ? `<p style="margin-top:6px"><a href="#ideas/stocks/${encodeURIComponent(r.t || r.name)}">His full record on this stock</a></p>` : ""}</div>
      </div><div class="id-side">
        <div class="id-kv" style="align-items:center;margin-bottom:10px"><span>Our view</span><b>${vt(r.v)}</b><span>Risk</span><b>${dots(r.r, "Risk")}</b><span>Reward</span><b>${dots(r.w, "Reward")}</b></div>
        ${ok(p) ? `<div class="id-px">${money(p, c)}</div><div class="flat" style="font-size:11.5px">${day(l.asOf || r.d0)} close${ok(l.since) && l.asOf > J.list.added ? ` · ${pc(l.since)} since the list` : ""}</div>` : `<div class="flat" style="font-size:12.5px">No listed price.</div>`}
        ${!print && J.px && J.px.c[r.t] ? `<div class="id-chart"><canvas id="idChart" role="img" aria-label="Share price of ${esc(r.name)}"></canvas></div>` : ""}
        ${ok(p) ? `<div class="id-kv"><span>1 month</span><b>${pc(l.m1)}</b><span>3 months</span><b>${pc(l.m3)}</b><span>${yr()}</span><b>${pc(l.ytd)}</b><span>From 52-week high</span><b>${pc(l.h52)}</b>
          ${ok(l.mc) ? `<span>Market value</span><b>${(CUR[c] || c + " ") + big(l.mc)}</b>` : ""}${ok(l.fpe) && l.fpe > 0 ? `<span>Price / next year's earnings</span><b>${l.fpe.toFixed(1)}</b>` : ""}${ok(l.tgt) ? `<span>Average analyst target</span><b>${money(l.tgt, c)}${ok(l.na) ? ` (${Math.round(l.na)})` : ""}</b>` : ""}</div>` : ""}
        ${r.good && r.bad && ok(p) ? `<h3>Price cases, 12 to 18 months</h3><div class="id-bar"><i style="left:${pos}%"></i><em style="left:${Math.max(12, Math.min(88, pos))}%">now ${money(p, c)}</em></div>
          <div class="id-bl"><div><b>${money(r.bad.p, c)} ${pc(B)}</b>${esc(r.bad.l)}</div><div><b>${money(r.good.p, c)} ${pc(G)}</b>${esc(r.good.l)}</div></div>` : ""}
        ${r.need ? `<p style="font-size:12.5px;margin-top:12px;color:var(--muted)">To earn 10% a year for five years, sales must grow about <b style="color:var(--txt)">${Math.round(r.need.g * 100)}% a year</b>. This assumes a ${Math.round(r.need.nm * 100)}% net margin and a sale at ${r.need.pe} times earnings.</p>` : ""}
        <p class="flat" style="font-size:11px;margin-top:12px">Note written ${day(r.asof)}. Research, not advice.</p>
      </div></div></article>`;
  }
  function note() {
    const R = J.list.rows, i = R.indexOf(cur), a = R[(i + R.length - 1) % R.length], b = R[(i + 1) % R.length];
    const lk = (r, t) => `<a class="chip" href="#ideas/${encodeURIComponent(key(r))}">${t}</a>`;
    $("idBody").innerHTML = `<div class="id-note id-nav"><a class="chip" href="#ideas">All ${R.length} names</a>${lk(a, "← " + esc(a.name))}${lk(b, esc(b.name) + " →")}
        <span style="margin-left:auto;display:flex;gap:7px;flex-wrap:wrap">${cur.us ? `<button class="chip" id="idCh">Full chart</button><button class="chip" id="idFin">Filings report</button>` : ""}<button class="chip" id="idPr">Print this page</button><button class="chip" id="idPa">Print all ${R.length}</button></span></div>${noteHTML(cur)}`;
    if ($("idCh")) $("idCh").onclick = () => window.BMR_OPEN("chart", cur.t);
    if ($("idFin")) $("idFin").onclick = () => window.BMR_FIN && window.BMR_FIN(cur.t);
    $("idPr").onclick = () => print([cur]); $("idPa").onclick = () => print(R);
    draw1(cur);
  }
  function print(rows) {
    $("idPrint").innerHTML = rows.map(r => noteHTML(r, true)).join("");
    document.body.classList.add("id-print");
    const done = () => { document.body.classList.remove("id-print"); $("idPrint").innerHTML = ""; window.removeEventListener("afterprint", done); };
    window.addEventListener("afterprint", done); setTimeout(() => window.print(), 60);
  }
  function draw1(r) {
    if (chart) { chart.destroy(); chart = null; }
    const el = $("idChart"); if (!el || !window.Chart) return;
    const c = J.px.c[r.t], i0 = c.findIndex(ok), v = c.filter(ok), last = v.at(-1), lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * .06, col = last >= c[i0] ? "#34C289" : "#E06A50";
    chart = new Chart(el, { type: "line", data: { labels: J.px.d.slice(i0), datasets: [{ data: c.slice(i0), borderColor: col, borderWidth: 1.6, pointRadius: 0, spanGaps: true, fill: { target: "start", above: col + "1f" } }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false }, plugins: { legend: { display: false }, tooltip: { displayColors: false, callbacks: { title: a => day(a[0].label), label: a => money(a.parsed.y, r.cur) } } },
        scales: { x: { ticks: { color: "#8A9A92", maxTicksLimit: 4, maxRotation: 0, font: { size: 10 }, callback(v) { const d = this.getLabelForValue(v); return MON[+d.slice(5, 7) - 1]; } }, grid: { display: false } }, y: { position: "right", min: lo - pad, max: hi + pad, ticks: { color: "#8A9A92", maxTicksLimit: 5, includeBounds: false, font: { size: 10 } }, grid: { color: "rgba(255,255,255,.05)" } } } } });
  }

  /* ---------- by theme ---------- */
  const art = (s, more) => s.length ? `<p class="id-links"><span style="margin-right:8px">His articles:</span>${s.map(([d, u]) => `<a href="${SUB}${esc(u)}" target="_blank" rel="noopener">${day(d)}</a>`).join(" ")} ${more > s.length ? `<span>and ${more - s.length} older</span>` : ""}</p>` : "";
  function nameLink(t) {
    const n = (J.themes.names || {})[t] || t, inList = J.list.rows.find(r => r.t === t);
    if (hasStock(t)) return `<a class="chip" href="#ideas/stocks/${encodeURIComponent(t)}">${esc(n)}</a>`;
    return inList ? `<a class="chip" href="#ideas/${encodeURIComponent(t)}">${esc(n)}</a>` : `<span class="chip" style="cursor:default">${esc(n)}</span>`;
  }
  function themes() {
    const T = J.themes;
    $("idBody").innerHTML = `<div class="panel"><h2>His views by theme</h2><p class="id-intro">What ${T.read} articles say, from his first post in August 2023 to ${day(T.upto)}, put together by theme rather than by article. Each entry gives his position now, when he changed his mind, who gains and loses, and a reality check of ours.</p></div>
      <div class="panel" style="padding:0;overflow:hidden">${T.rows.map(t => `<details class="id-d" id="th-${esc(t.id)}" ${open === t.id ? "open" : ""}><summary><b>${esc(t.name)}</b><span>${st(t.st)}</span><span class="one">${esc(t.one)}</span></summary>
        <div class="id-db"><div><h3>Where he stands</h3><ul>${t.now.map(x => `<li>${esc(x)}</li>`).join("")}</ul>${art(t.src, t.nsrc)}</div>
        <div>${t.turn.length ? `<h3>How his view changed</h3><div class="id-w" style="color:var(--muted)">${t.turn.map(x => `<b style="color:var(--txt)">${esc(x[0])}</b><span>${esc(x[1])}</span>`).join("")}</div>` : ""}
          ${t.win.length ? `<h3>Who gains, in his view</h3><div class="ctrls">${t.win.map(nameLink).join("")}</div>` : ""}${t.lose.length ? `<h3>Who loses</h3><div class="ctrls">${t.lose.map(nameLink).join("")}</div>` : ""}
          <div class="id-box"><h3>Reality check</h3><p style="margin:0">${esc(t.check)}</p></div></div></div></details>`).join("")}</div>`;
    if (open && $("th-" + open)) setTimeout(() => $("th-" + open).scrollIntoView({ block: "start" }), 30);
  }

  /* ---------- by stock ---------- */
  function stocks() {
    const S = J.stocks, areas = [...new Set(S.rows.map(r => r.area))];
    if (open) { sq = ""; ar = "all"; }
    $("idBody").innerHTML = `<div class="panel"><h2>His views by stock</h2><p class="id-intro">One summary for each of the ${S.rows.length} companies he has covered in some depth: what he thinks now, what he did, and how it turned out. "How it changed" lists the turning points, each linked to his article.</p></div>
      <div class="ctrls"><input class="id-in" id="idSq" placeholder="Search name or ticker" aria-label="Search name or ticker" value="${esc(sq)}"><span id="idA" style="display:flex;gap:6px;flex-wrap:wrap">${["all", ...areas].map(a => `<button class="chip ${a === ar ? "on" : ""}" data-a="${esc(a)}">${a === "all" ? "All" : esc(a)}</button>`).join("")}</span></div>
      <div class="panel" style="padding:0;overflow:hidden" id="idS"></div>`;
    $("idSq").oninput = e => { sq = e.target.value; rowsS(); };
    $("idA").querySelectorAll("[data-a]").forEach(b => b.onclick = () => { ar = b.dataset.a; $("idA").querySelectorAll("[data-a]").forEach(x => x.classList.toggle("on", x === b)); rowsS(); });
    rowsS();
    if (open) setTimeout(() => { const e = document.getElementById("st-" + open); if (e) { e.classList.add("hit"); const d = e.querySelector("details"); if (d) d.open = true; e.scrollIntoView({ block: "center" }); } }, 30);
  }
  function rowsS() {
    const s = sq.trim().toLowerCase();
    const R = J.stocks.rows.filter(r => (ar === "all" || r.area === ar) && (!s || (r.name + " " + r.t).toLowerCase().includes(s)));
    $("idS").innerHTML = R.map(r => `<div class="id-row" id="st-${esc(r.t)}"><div class="nm"><b>${esc(r.name)}</b><small>${esc(r.t)}${r.t === r.name ? "" : ""}</small>${st(r.st)}<small style="margin-top:6px">last view ${esc(r.last)}</small></div>
      <div><p>${esc(r.x)}</p><div class="id-more">${r.n ? `<a href="#ideas/${encodeURIComponent(r.t === "Altera" ? "63" : r.t)}" style="margin-right:14px">Our 2027 note</a>` : ""}${r.log.length ? `<details style="display:inline"><summary>How it changed (${r.log.length})</summary><div class="id-log">${r.log.map(e => `<a href="${SUB}${esc(e[1])}" target="_blank" rel="noopener">${day(e[0])}</a><span class="t">${esc({ bull: "Positive", bear: "Negative", mixed: "Mixed", neutral: "Neutral" }[e[2]] || e[2])}${e[3] ? ", " + esc(e[3]) : ""}</span><span>${esc(e[4])}</span>`).join("")}</div></details>` : ""}</div></div></div>`).join("") || `<div class="flat" style="padding:18px">No company matches this search.</div>`;
  }

  /* ---------- our own picks, tracked and compared with his list ---------- */
  function picks() {
    const K = J.picks, O = (J.live || {}).ours || { r: {}, g: {}, m: {}, px: {}, d: [], c: {} }, MC = { yes: "g", held: "g", part: "y", old: "y", no: "r", none: "" };
    const inL = t => J.list.rows.find(r => r.t === t), P = K.rows.map((k, i) => { const l = inL(k.t), v = l ? lv(l) : O.px[k.t] || {}, p = v.px ?? k.p0; return { ...k, i: i + 1, l, v, p, g: l ? up(l, "good") : (v.tgt || k.tgt) / p - 1, b: l ? up(l, "bad") : null }; });
    const g = O.g, run = O.d.length > 1, n = k => P.filter(r => r.m === k).length, both = P.filter(r => r.l).length;
    const tag = m => `<span class="id-t ${MC[m]}">${esc(K.label[m])}</span>`, link = r => r.l ? `#ideas/${encodeURIComponent(r.t)}` : hasStock(r.t) ? `#ideas/stocks/${encodeURIComponent(r.t)}` : "";
    const lines = [["p", "These picks", O.c.p], ["top", "His top picks", O.c.top], ["SMH", "Chip fund SMH", O.c.SMH], ["SPY", "S&amp;P 500", O.c.SPY]].filter(x => x[2]), pct = v => `${v >= 1 ? "+" : "−"}${Math.abs((v - 1) * 100).toFixed(1)}%`;
    const z = v => run ? pc(v, 1) : `<span class="flat">0.0%</span>`;
    $("idBody").innerHTML = `<div class="panel"><h2>${esc(K.title)}</h2><p class="id-intro">${esc(K.intro)} <a href="${esc(K.src)}" target="_blank" rel="noopener">The article</a></p>
        <div class="nl-kp" style="margin-top:12px"><div><small>These picks</small><b>${z(g.p)}</b></div><div><small>His top picks</small><b>${z(g.top)}</b></div><div><small>Chip fund SMH</small><b>${z(g.SMH)}</b></div><div><small>S&amp;P 500 fund SPY</small><b>${z(g.SPY)}</b></div><div><small>Also on his list</small><b>${both} of ${P.length}</b></div></div>
        ${run ? NILES.chart("ours", O.d, lines, pct) : `<p class="id-intro">Tracking starts at the ${day(K.from)} close. The first result and the chart appear after the next trading day.</p>`}
        <p class="id-intro">Equal weight, no changes, before costs, in local currency.</p></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto"><table id="idTbl"><thead><tr><th class="hs">#</th><th class="l">Name</th><th class="l">Match with his list</th><th class="hs">Start</th><th>Last</th><th>Since start</th><th>Good case</th><th>Bad case</th><th class="hm">From high</th></tr></thead><tbody>
        ${P.map(r => `<tr><td class="flat hs">${r.i}</td><td class="nm l">${link(r) ? `<a href="${link(r)}">${esc(r.name)}</a>` : `<b>${esc(r.name)}</b>`}<span class="sm">${esc(r.t)}</span></td><td class="l">${tag(r.m)}</td><td class="hs">${money(r.p0, r.cur)}</td><td>${money(r.p, r.cur)}</td><td>${z(O.r[r.t])}</td><td>${pc(r.g)}${r.l ? "" : "*"}</td><td>${pc(r.b)}</td><td class="hm">${pc(r.v.h52)}</td></tr>`).join("")}</tbody></table></div>
        <p class="id-intro" style="padding:10px 15px">Good and bad cases are ours and come from each one-page note; the good case uses the highest profit estimate, so read it as a ceiling. * No case of our own: this is the distance to the analysts' average target. Flex splits off Axiom on 4 January 2027, one Axiom share for each Flex share, so its price here is the two together.</p></div>
      <div class="panel"><h2>How they match his list</h2><div class="id-take">${K.take.map(x => `<div><h3>${esc(x[0])}</h3><p>${esc(x[1])}</p></div>`).join("")}</div></div>
      <div class="panel" style="padding:0">${P.map(r => `<div class="id-row"><div class="nm"><b>${esc(r.name)}</b><small>${esc(r.t)}</small>${tag(r.m)}</div><div><p><b>Why it fits the article:</b> ${esc(r.why)}</p><p><b>What Irrational Analysis thinks:</b> ${esc(r.his)}</p>${link(r) ? `<div class="id-more"><a href="${link(r)}">${r.l ? "Our one-page note" : "His record on this stock"}</a></div>` : ""}</div></div>`).join("")}</div>
      <p class="id-intro">His ratings are as of his final list of 31 December 2026. Research only, not investment advice.</p>`;
    if (run) NILES.hover($("idBody"), "ours", O.d, lines, pct);
  }

  /* ---------- past lists ---------- */
  function lists() {
    const P = J.past, has = x => Object.values((((J.live || {}).lists || {})[x.id] || {}).r || {}).some(v => v), X = P.lists.find(x => x.id === lid) || P.lists.find(has) || P.lists[0], L = ((J.live || {}).lists || {})[X.id] || { r: {}, b: {} };
    const ret = r => L.r[r.t], B = L.b || {};
    const mean = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null, med = a => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null; };
    const G = [["Top picks", r => r.side === "long" && r.top], ["He planned to buy", r => r.side === "long" && !r.top && r.p === "Yes"], ["Probably or maybe", r => r.side === "long" && ["Maybe", "Probably"].includes(r.p)], ["Listed, but not for himself", r => r.side === "long" && !r.top && (["No", "Unlikely"].includes(r.p) || !r.p)], ["Shorts", r => r.side === "short"], ["Avoid", r => r.side === "avoid"]]
      .map(([n, f]) => { const v = X.rows.filter(f).map(ret).filter(ok); const inv = n === "Shorts" || n === "Avoid"; return { n, inv, k: v.length, m: mean(v), d: med(v), w: ok(B.SMH) && v.length ? v.filter(z => inv ? z < B.SMH : z > B.SMH).length : null }; }).filter(g => g.k);
    const own = X.rows.filter(r => r.side === "long" && (r.top || ["Yes", "Maybe", "Probably"].includes(r.p))).map(ret).filter(ok), no = X.rows.filter(r => r.side === "long" && !r.top && r.p === "No").map(ret).filter(ok);
    const srt = [...X.rows].sort((a, b) => (["long", "short", "avoid"].indexOf(a.side) - ["long", "short", "avoid"].indexOf(b.side)) || (ret(b) ?? -9) - (ret(a) ?? -9));
    $("idBody").innerHTML = `<div class="panel"><h2>How his yearly lists did</h2><p class="id-intro">Share price changes from the day each list came out${X.d1 ? ` to ${day(X.d1)}` : ` to ${day(L.to || (J.live || {}).asOf)}`}, before costs and in local currency. He trades in and out, so these are not his own results.</p>
        <div class="ctrls" style="margin:8px 0 12px">${P.lists.map(x => `<button class="chip ${x.id === X.id ? "on" : ""}" data-l="${esc(x.id)}">${esc(x.name)}</button>`).join("")}<a href="${SUB}${esc(X.slug)}" target="_blank" rel="noopener" style="font-size:12px;margin-left:6px">His post of ${day(X.d0)}</a></div>
        ${own.length ? `<p class="id-call" style="font-size:15px">Names he planned to own averaged ${pc(mean(own))}, against ${pc(B.SMH)} for the chip fund SMH and ${pc(B.SPY)} for the S&P 500 fund SPY.${no.length > 2 ? ` Names he listed but did not want averaged ${pc(mean(no))}.` : ""}</p>` : ""}
        <div style="overflow:auto;max-width:760px"><table><thead><tr><th>Group</th><th>Names</th><th>Average</th><th>Median</th><th title="Longs that beat the SMH chip fund; shorts and names to avoid that lagged it">Right against SMH</th></tr></thead><tbody>${G.map(g => `<tr><td style="font-family:var(--ui);font-size:13px">${g.n}</td><td>${g.k}</td><td>${g.inv ? cp(g.m) : pc(g.m)}</td><td>${g.inv ? cp(g.d) : pc(g.d)}</td><td>${g.w == null ? "—" : g.w + " of " + g.k}</td></tr>`).join("")}</tbody></table></div>
        ${G.some(g => g.n === "Shorts") ? `<p class="note">For shorts and names to avoid, a fall is a good result, so a rise is shown in red.</p>` : ""}${X.note ? `<p class="note">${esc(X.note)}</p>` : ""}</div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto;max-height:560px"><table><thead><tr><th>Name</th><th style="text-align:left">Type</th><th style="text-align:left">His risk</th><th style="text-align:left">His reward</th><th style="text-align:left">Would he buy?</th><th>Change</th><th>Against SMH</th></tr></thead><tbody>${srt.map(r => { const v = ret(r); return `<tr><td style="font-family:var(--ui);font-size:13px">${hasStock(r.t) ? `<a href="#ideas/stocks/${encodeURIComponent(r.t)}">${esc(r.name)}</a>` : esc(r.name)} <span class="flat num" style="font-size:10.5px">${esc(r.t)}</span></td><td style="text-align:left">${r.side === "long" ? (r.top ? "Top pick" : "Long") : r.side === "short" ? "Short" : "Avoid"}</td><td style="text-align:left" class="flat">${esc(r.r || "—")}</td><td style="text-align:left" class="flat">${esc(r.w || "—")}</td><td style="text-align:left" class="flat">${esc(r.p || "—")}</td><td>${ok(v) ? (r.side === "long" ? pc(v) : cp(v)) : `<span class="flat">no price</span>`}</td><td>${ok(v) && ok(B.SMH) ? (r.side === "long" ? pc : cp)(v - B.SMH) : "—"}</td></tr>`; }).join("")}</tbody></table></div></div>
      <div class="panel"><h2>What he held</h2><p class="id-intro">Largest holdings in percent, as he published them. The trading account uses borrowed money, so its swings are far larger than the market's.</p><div class="id-hold" style="margin-top:14px">${[...P.hold].reverse().map(h => { const mx = Math.max(...h.w.map(x => x[1]), 1); return `<div><b style="font-size:14px">${day(h.d)}</b><div class="flat" style="font-size:12px;margin:2px 0 8px">${esc(h.acct)}</div>${h.w.length ? `<div class="id-hb">${h.w.slice(0, 9).map(x => `<span>${esc(P.names[x[0]] || x[0])}</span><i style="width:${x[1] / mx * 100}%"></i><b>${x[1].toFixed(1)}</b>`).join("")}</div>` : ""}<p style="font-size:12.5px;line-height:1.5;color:var(--muted);margin:8px 0 4px">${esc(h.note)}</p><a href="${SUB}${esc(h.slug)}" target="_blank" rel="noopener" style="font-size:12px">Source</a></div>`; }).join("")}</div></div>`;
    $("idBody").querySelectorAll("[data-l]").forEach(b => b.onclick = () => { lid = b.dataset.l; lists(); });
  }

  async function draw(top) {
    tabs();
    try {
      if (view === "list") list();
      if (view === "note") { await Promise.all([get("px").catch(() => null), get("stocks").catch(() => null)]); note(); }
      if (view === "picks") { await Promise.all([get("picks"), get("stocks")]); picks(); }
      if (view === "themes") { await Promise.all([get("themes"), get("stocks")]); themes(); }
      if (view === "stocks") { await get("stocks"); stocks(); }
      if (view === "lists") { await Promise.all([get("past"), get("stocks")]); lists(); }
      if (top && !((view === "themes" || view === "stocks") && open)) window.scrollTo(0, 0);
    } catch (e) { $("idBody").innerHTML = `<div class="panel"><p class="cap">This page could not load its data (${esc(e.message)}). Reload to try again.</p></div>`; }
  }
  async function show() {
    if (!built) { shell(); built = true; }
    try { await Promise.all([get("list"), get("live").catch(() => null), get("log").catch(() => null)]); }
    catch (e) { $("idBody").innerHTML = `<div class="panel"><p class="cap">The list could not load. Reload to try again.</p></div>`; return; }
    route(); await draw(false);
  }
  return { show };
})();
