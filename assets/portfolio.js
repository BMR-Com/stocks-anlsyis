/* Research Portfolio tab: paper-traded long-only S&P 500 portfolio run from published research rules
   (data/portfolio/portfolio.json, built each weekday evening by portfolio_engine.py). */
"use strict";
const PORT = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const pct = (v, d = 1, sign = true) => !ok(v) ? `<span class="flat">—</span>` :
    `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : "flat"}">${sign && v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%</span>`;
  const pp = v => !ok(v) ? `<span class="flat">—</span>` : `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : "flat"}">${v > 0 ? "+" : ""}${(v * 100).toFixed(1)} pp</span>`;
  const num = (v, d = 2) => ok(v) ? (+v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";
  const fmtD = s => { if (!s) return "—"; const d = new Date(s + "T12:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" }); };
  const SEC = { "Information Technology": ["#5AA9E6", "Tech"], "Health Care": ["#34C289", "Health"], "Consumer Staples": ["#D2A93F", "Staples"],
    "Consumer Discretionary": ["#E08A50", "Discr."], "Energy": ["#C9604A", "Energy"], "Industrials": ["#8C7BE0", "Indust."],
    "Communication Services": ["#D46FA8", "Comm."], "Materials": ["#9BB56B", "Materials"], "Utilities": ["#4FB7B0", "Utilities"],
    "Financials": ["#7F8C96", "Fin."], "Real Estate": ["#A98F6B", "RE"] };
  const sc = s => (SEC[s] || ["#8A9A92", s])[0];
  const sshort = s => (SEC[s] || ["", s])[1];
  let D = null, built = false, chart = null, showAllTrades = false;

  function css() {
    if ($("portCss")) return;
    const st = document.createElement("style"); st.id = "portCss";
    st.textContent = `
      #tab-portfolio .phead{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:2px 2px 12px}
      #tab-portfolio .phead h1{margin:0;font-size:20px;font-weight:650;letter-spacing:-.01em}
      #tab-portfolio .phead .sub{font-size:12px;color:var(--muted);margin-top:3px}
      #tab-portfolio .pbadge{font-family:var(--mono);font-size:10.5px;padding:3px 8px;border-radius:20px;border:1px solid var(--line);color:var(--muted);background:var(--panel-2)}
      #tab-portfolio .ptiles{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:10px;margin-bottom:14px}
      #tab-portfolio .ptiles .stat{position:relative;overflow:hidden}
      #tab-portfolio .ptiles .stat .v{font-size:18px}
      #tab-portfolio .ptiles .stat.hero{background:linear-gradient(160deg,rgba(210,169,63,.13),var(--panel-2) 60%);border-color:rgba(210,169,63,.35)}
      #tab-portfolio .ptiles .stat.hero .v{color:var(--gold)}
      #tab-portfolio .pgrid{display:grid;grid-template-columns:minmax(0,1fr) 330px;gap:14px}
      #tab-portfolio .legend{display:flex;gap:14px;font-size:11.5px;color:var(--muted);align-items:center}
      #tab-portfolio .legend i{display:inline-block;width:16px;height:2px;margin-right:6px;vertical-align:middle;border-radius:2px}
      #tab-portfolio .tk{font-family:var(--mono);font-weight:700;color:var(--txt);cursor:pointer}
      #tab-portfolio .tk:hover{color:var(--gold)}
      #tab-portfolio .nm{font-family:var(--ui);font-size:10.5px;color:var(--faint);max-width:170px;overflow:hidden;text-overflow:ellipsis}
      #tab-portfolio .schip{display:inline-flex;align-items:center;gap:5px;font-family:var(--ui);font-size:10.5px;padding:2px 8px 2px 6px;border-radius:20px;border:1px solid var(--line);color:var(--muted);background:var(--panel-2)}
      #tab-portfolio .schip b{width:7px;height:7px;border-radius:50%;display:inline-block}
      #tab-portfolio .wbar{display:inline-block;width:56px;height:5px;border-radius:3px;background:var(--panel-2);vertical-align:middle;margin-left:8px;overflow:hidden}
      #tab-portfolio .wbar b{display:block;height:100%;background:var(--gold);border-radius:3px}
      #tab-portfolio .alloc{display:flex;height:14px;border-radius:7px;overflow:hidden;margin:8px 0 12px;background:var(--panel-2)}
      #tab-portfolio .alloc span{height:100%}
      #tab-portfolio .arow{display:grid;grid-template-columns:12px 1fr auto;gap:8px;align-items:center;font-size:12px;padding:5px 0;border-bottom:1px solid var(--line-soft)}
      #tab-portfolio .arow:last-child{border-bottom:none}
      #tab-portfolio .arow b{width:9px;height:9px;border-radius:3px;display:block}
      #tab-portfolio .arow em{font-style:normal;font-family:var(--mono);color:var(--txt)}
      #tab-portfolio .reg{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:9px;border:1px solid var(--line);background:var(--panel-2);margin-bottom:10px}
      #tab-portfolio .reg .dot{width:10px;height:10px;border-radius:50%;flex:none}
      #tab-portfolio .reg .t{font-weight:650;font-size:13px}
      #tab-portfolio .kv{display:grid;grid-template-columns:1fr auto;gap:4px 10px;font-size:11.5px;color:var(--muted)}
      #tab-portfolio .kv span:nth-child(even){font-family:var(--mono);color:var(--txt);text-align:right}
      #tab-portfolio .side{font-family:var(--ui);font-size:9.5px;font-weight:700;padding:2px 6px;border-radius:4px;letter-spacing:.04em}
      #tab-portfolio .side.BUY,#tab-portfolio .side.ADD{background:rgba(52,194,137,.14);color:var(--up)}
      #tab-portfolio .side.SELL,#tab-portfolio .side.TRIM{background:rgba(224,106,80,.14);color:var(--down)}
      #tab-portfolio .eflag{font-family:var(--ui);font-size:9.5px;font-weight:600;padding:1px 6px;border-radius:4px;background:rgba(210,169,63,.15);color:var(--gold);margin-left:6px}
      #tab-portfolio .rules{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}
      #tab-portfolio .rules .stat .v{font-family:var(--ui);font-size:12.5px;font-weight:500;line-height:1.45;color:var(--txt)}
      #tab-portfolio .rules ul{margin:4px 0 0;padding-left:16px}
      #tab-portfolio .disc{display:flex;gap:10px;align-items:flex-start;border:1px dashed var(--line);border-radius:10px;padding:10px 12px;font-size:12px;color:var(--muted);margin-bottom:14px}
      #tab-portfolio .disc b{color:var(--gold)}
      #tab-portfolio .reg .fsub{font-size:11px;color:var(--muted);margin-top:2px}
      #tab-portfolio #pWatch td:nth-child(2),#tab-portfolio #pWatch th:nth-child(2){text-align:left}
      #tab-portfolio .scroll{overflow:auto;-webkit-overflow-scrolling:touch}
      #tab-portfolio .empty{padding:14px;color:var(--muted);font-size:12px;text-align:center}
      #tab-portfolio .linkbtn{background:none;border:1px solid var(--line);color:var(--muted);border-radius:7px;padding:5px 10px;font-size:11.5px;cursor:pointer;margin-top:10px}
      #tab-portfolio .linkbtn:hover{color:var(--txt)}
      #tab-portfolio .hrow{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap}
      @media(max-width:1250px){#tab-portfolio .ptiles{grid-template-columns:repeat(4,minmax(0,1fr))}}
      @media(max-width:1000px){#tab-portfolio .pgrid{grid-template-columns:1fr}}
      @media(max-width:640px){#tab-portfolio .ptiles{grid-template-columns:repeat(2,minmax(0,1fr))}#tab-portfolio .ptiles .stat .v{font-size:16px}#tab-portfolio #pTiles .stat:last-child{grid-column:1/-1}
        #tab-portfolio .phead h1{font-size:18px}#tab-portfolio .hide-sm{display:none}}`;
    document.head.appendChild(st);
  }

  function shell() {
    css();
    $("tab-portfolio").innerHTML = `
      <div class="phead"><div><h1>Research Portfolio</h1><div class="sub" id="pSub"></div></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap" id="pBadges"></div></div>
      <div class="disc"><b>Paper</b><div>Paper portfolio from published research rules; not advice. Positions are simulated at daily closes with a 10 bp cost per trade; no real money is invested.</div></div>
      <div class="ptiles" id="pTiles"></div>
      <div class="panel"><div class="hrow"><div><h2>NAV vs S&amp;P 500</h2><p class="cap" id="pChartCap"></p></div>
        <div class="legend"><span><i style="background:var(--gold)"></i>Portfolio</span><span><i style="background:var(--muted)"></i>SPY</span></div></div>
        <div style="height:300px;position:relative"><canvas id="pChart"></canvas></div></div>
      <div class="pgrid">
        <div class="panel" style="min-width:0"><div class="hrow"><div><h2>Holdings</h2><p class="cap" id="pHoldCap"></p></div></div>
          <div class="scroll"><table id="pHold"></table></div></div>
        <div style="min-width:0">
          <div class="panel"><h2>Market regime</h2><p class="cap">Crash-risk gate checked at each rebalance</p><div id="pReg"></div></div>
          <div class="panel"><h2>Sector allocation</h2><p class="cap">Share of NAV · max 30% per sector</p><div id="pAlloc"></div></div>
        </div>
      </div>
      <div class="panel"><div class="hrow"><div><h2>Watch list</h2><p class="cap" id="pWatchCap"></p></div></div>
        <div class="scroll"><table id="pWatch"></table></div></div>
      <div class="panel" id="pClosedP" style="display:none"><h2>Closed positions</h2><p class="cap">Full exits since inception</p>
        <div class="ptiles" id="pClosedT" style="grid-template-columns:repeat(auto-fit,minmax(140px,1fr));margin-bottom:10px"></div>
        <div class="scroll"><table id="pClosed"></table></div></div>
      <div class="panel"><h2>Trade log</h2><p class="cap">Every simulated order, newest first</p>
        <div class="scroll"><table id="pTrades"></table></div><div id="pTradeMore"></div></div>
      <div class="panel"><h2>Rules</h2><p class="cap">Variables used, from published academic research</p><div class="rules" id="pRules"></div>
        <p class="note">Paper portfolio from published research rules; not advice. Returns are price-only (dividends excluded for both the portfolio and SPY).</p></div>`;
  }

  function tiles() {
    const s = D.stats, r = D.regime || {};
    const rel = ok(s.since) && ok(s.spy_since) ? s.since - s.spy_since : null;
    const riskOff = r.applied && r.applied.risk_off;
    const t = [
      ["NAV", `${num(s.nav, 2)}`, `Started at 100 on ${fmtD(D.inception)}`, "hero"],
      ["vs SPY", pp(rel), `SPY ${num(s.spy, 2)}`],
      ["Since inception", pct(s.since, 2), `SPY ${pct(s.spy_since, 2).replace(/<[^>]+>/g, "")}`],
      ["1 month", pct(s.m1, 2), ok(s.spy_m1) ? `SPY ${(s.spy_m1 * 100).toFixed(2)}%` : "needs 21 sessions"],
      ["Max drawdown", ok(s.mdd) && s.mdd < 0 ? `<span class="neg">${(s.mdd * 100).toFixed(2)}%</span>` : `<span class="flat">0.00%</span>`, `SPY ${ok(s.spy_mdd) ? (s.spy_mdd * 100).toFixed(2) + "%" : "—"}`],
      ["Regime", riskOff ? `<span class="neg">Half cash</span>` : `<span class="pos">Fully invested</span>`, `Exposure ${Math.round((D.regime.exposure || 1) * 100)}% · cash ${pct(s.cash, 1, false).replace(/<[^>]+>/g, "")}`],
      ["Next rebalance", `<span style="color:var(--blue)">${fmtD(D.next_rebalance).replace(/, \d{4}/, "")}</span>`, `Last ${fmtD(D.last_rebalance)}`],
    ];
    $("pTiles").innerHTML = t.map(([k, v, sub, cls]) => `<div class="stat ${cls || ""}"><div class="k">${k}</div><div class="v">${v}</div><div class="fsub">${sub}</div></div>`).join("");
  }

  function drawChart() {
    const S = D.series;
    const n = S.d.length;
    $("pChartCap").textContent = n < 2
      ? `Track record starts ${fmtD(D.inception)}; the line extends with each close.`
      : `${n} sessions since ${fmtD(D.inception)} · both rebased to 100`;
    if (typeof Chart === "undefined") return;
    if (chart) chart.destroy();
    const cs = getComputedStyle(document.documentElement);
    const v = k => cs.getPropertyValue(k).trim();
    const gold = v("--gold") || "#D2A93F", muted = v("--muted") || "#8A9A92", line = v("--line") || "#22302A", faint = v("--faint") || "#5F7169";
    const ctx = $("pChart").getContext("2d");
    const grad = ctx.createLinearGradient(0, 0, 0, 300);
    grad.addColorStop(0, "rgba(210,169,63,.22)"); grad.addColorStop(1, "rgba(210,169,63,0)");
    const all = S.nav.concat(S.spy).filter(ok);
    const lo = Math.min(...all, 100), hi = Math.max(...all, 100), pad = Math.max(1, (hi - lo) * 0.15);
    const one = n < 2;
    chart = new Chart(ctx, {
      type: "line",
      data: { labels: S.d, datasets: [
        { label: "Portfolio", data: S.nav, borderColor: gold, backgroundColor: grad, fill: "origin", borderWidth: 2, tension: 0.15,
          pointRadius: one ? 5 : 0, pointHoverRadius: 4, pointBackgroundColor: gold },
        { label: "SPY", data: S.spy, borderColor: muted, borderDash: [5, 4], borderWidth: 1.5, fill: false, tension: 0.15,
          pointRadius: one ? 4 : 0, pointHoverRadius: 3, pointBackgroundColor: muted } ] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false },
          tooltip: { backgroundColor: "#0F1713", borderColor: line, borderWidth: 1, titleColor: "#E7EDE9", bodyColor: "#E7EDE9",
            titleFont: { family: "ui-monospace,Menlo,monospace" }, bodyFont: { family: "ui-monospace,Menlo,monospace" },
            callbacks: { title: it => fmtD(it[0].label), label: c => ` ${c.dataset.label}  ${(+c.parsed.y).toFixed(2)}` } } },
        scales: {
          x: { grid: { display: false }, border: { color: line }, ticks: { color: faint, maxRotation: 0, autoSkip: true, maxTicksLimit: 7,
            font: { size: 10 }, callback: function (val) { const s = this.getLabelForValue(val); return s ? fmtD(s).replace(/, \d{4}/, "") : ""; } } },
          y: { min: Math.floor(lo - pad), max: Math.ceil(hi + pad), grid: { color: "rgba(34,48,42,.6)" }, border: { display: false },
            ticks: { color: faint, font: { size: 10 }, maxTicksLimit: 6 } } } },
      plugins: [{ id: "base100", afterDraw(c) { const y = c.scales.y.getPixelForValue(100), a = c.chartArea; if (y < a.top || y > a.bottom) return;
        const g = c.ctx; g.save(); g.strokeStyle = "rgba(138,154,146,.35)"; g.setLineDash([2, 3]); g.beginPath(); g.moveTo(a.left, y); g.lineTo(a.right, y); g.stroke(); g.restore(); } }]
    });
  }

  const chipS = s => `<span class="schip"><b style="background:${sc(s)}"></b>${esc(sshort(s))}</span>`;
  const tkCell = (t, n) => `<span class="tk" data-open="${esc(t)}">${esc(t)}</span>${n ? `<div class="nm">${esc(n)}</div>` : ""}`;

  function holdings() {
    const H = D.holdings || [];
    const maxW = Math.max(0.01, ...H.map(h => h.w || 0));
    $("pHoldCap").textContent = `${H.length} positions · inverse-volatility weights · prices to ${fmtD(D.asOf)}`;
    if (!H.length) { $("pHold").innerHTML = `<tbody><tr><td class="empty">No positions — the portfolio is in cash.</td></tr></tbody>`; return; }
    let h = `<thead><tr><th>Stock</th><th>Sector</th><th>Weight</th><th>Entry</th><th>Last</th><th>P&amp;L</th>
      <th title="Gross profit / total assets">GP/A</th><th title="12-month return skipping the latest month">12-1 mom</th><th class="hide-sm" title="Annualised 63-day volatility">Vol</th><th class="hide-sm">Since</th></tr></thead><tbody>`;
    H.forEach(x => {
      const m = x.m || {};
      h += `<tr><td>${tkCell(x.t, x.n)}${x.eflag ? `<span class="eflag" title="Earnings ${esc(x.earn)}">EARN ${esc((x.earn || "").slice(5))}</span>` : ""}</td>
        <td>${chipS(x.sector)}</td>
        <td>${pct(x.w, 1, false).replace(/class="[^"]+"/, 'style="color:var(--txt)"')}<span class="wbar"><b style="width:${Math.round((x.w || 0) / maxW * 100)}%"></b></span></td>
        <td class="flat">${num(x.entry)}</td><td>${num(x.last)}</td><td><b>${pct(x.pl, 2)}</b></td>
        <td>${ok(m.gpa) ? (m.gpa * 100).toFixed(0) + "%" : "—"}</td><td>${pct(m.mom, 0)}</td>
        <td class="flat hide-sm">${ok(m.vol) ? (m.vol * 100).toFixed(0) + "%" : "—"}</td><td class="flat hide-sm">${fmtD(x.entry_date).replace(/, \d{4}/, "")}</td></tr>`;
    });
    $("pHold").innerHTML = h + "</tbody>";
  }

  function regime() {
    const r = D.regime || {}, a = r.applied || {}, now = r.now || {};
    const off = !!a.risk_off, offNow = !!now.risk_off;
    const trips = (now.below200 ? 1 : 0) + ((now.vix != null ? now.vix > 25 : now.rv21 > 0.25) ? 1 : 0);
    const vixOrRv = now.vix != null ? ["VIX", num(now.vix, 1), "> 25"] : ["SPY 21d vol", ok(now.rv21) ? (now.rv21 * 100).toFixed(1) + "%" : "—", "> 25%"];
    $("pReg").innerHTML = `
      <div class="reg"><span class="dot" style="background:${off ? "var(--down)" : "var(--up)"};box-shadow:0 0 0 4px ${off ? "rgba(224,106,80,.15)" : "rgba(52,194,137,.15)"}"></span>
        <div><div class="t">${off ? "Risk-off · 50% cash" : "Risk-on · fully invested"}</div>
        <div class="fsub">Set at the ${fmtD(D.last_rebalance)} rebalance${offNow !== off ? ` · today's reading is <b style="color:var(--gold)">${offNow ? "risk-off" : "risk-on"}</b>, applied at the next rebalance` : ""}</div></div></div>
      <div class="kv">
        <span>SPY close</span><span>${num(now.spy)}</span>
        <span>200-day average</span><span>${num(now.ma200)} ${now.below200 ? '<span class="neg">▼ below</span>' : '<span class="pos">▲ above</span>'}</span>
        <span>${vixOrRv[0]} (trigger ${vixOrRv[2]})</span><span>${vixOrRv[1]}</span>
        <span>Conditions tripped (need both)</span><span>${trips} of 2</span>
      </div>`;
  }

  function alloc() {
    const S = D.sectors || [], cash = D.stats.cash || 0;
    const segs = S.map(x => `<span style="width:${(x.w * 100).toFixed(2)}%;background:${sc(x.s)}" title="${esc(x.s)} ${(x.w * 100).toFixed(1)}%"></span>`).join("")
      + (cash > 0.001 ? `<span style="width:${(cash * 100).toFixed(2)}%;background:#2A3832" title="Cash"></span>` : "");
    const n = s => (D.holdings || []).filter(h => h.sector === s).length;
    $("pAlloc").innerHTML = `<div class="alloc">${segs}</div>` + S.map(x =>
      `<div class="arow"><b style="background:${sc(x.s)}"></b><span>${esc(x.s)} <span class="flat" style="font-size:10.5px">· ${n(x.s)}</span></span><em>${(x.w * 100).toFixed(1)}%</em></div>`).join("")
      + `<div class="arow"><b style="background:#2A3832"></b><span>Cash</span><em>${(cash * 100).toFixed(1)}%</em></div>`;
  }

  function watch() {
    const W = D.watch || {}, L = W.list || [];
    $("pWatchCap").textContent = `Next ${L.length} ranked names not held · re-ranked weekly (${fmtD(W.date)}) · ${W.eligible || 0} names pass the filters · trades happen only at the monthly rebalance`;
    if (!L.length) { $("pWatch").innerHTML = `<tbody><tr><td class="empty">No names on the watch list yet.</td></tr></tbody>`; return; }
    let h = `<thead><tr><th>Rank</th><th>Stock</th><th>Sector</th><th>Last</th><th>GP/A</th><th>12-1 mom</th><th class="hide-sm">Vol</th><th class="hide-sm" title="Information discreteness: lower = smoother trend">Smoothness</th></tr></thead><tbody>`;
    L.forEach(x => {
      const sm = ok(x.id) ? Math.max(0, Math.min(1, (0.15 - x.id) / 0.3)) : null;
      h += `<tr><td class="flat">#${x.rank}</td><td>${tkCell(x.t)}</td><td>${chipS(x.sector)}</td><td>${num(x.px)}</td>
        <td>${ok(x.gpa) ? (x.gpa * 100).toFixed(0) + "%" : "—"}</td><td>${pct(x.mom, 0)}</td><td class="flat hide-sm">${ok(x.vol) ? (x.vol * 100).toFixed(0) + "%" : "—"}</td>
        <td class="hide-sm">${sm == null ? "—" : `<span class="wbar" style="margin:0;width:60px"><b style="width:${Math.round(sm * 100)}%;background:var(--blue)"></b></span>`}</td></tr>`;
    });
    $("pWatch").innerHTML = h + "</tbody>";
  }

  function trades() {
    const T = D.trades || [];
    const show = showAllTrades ? T : T.slice(0, 20);
    if (!T.length) { $("pTrades").innerHTML = `<tbody><tr><td class="empty">No trades yet.</td></tr></tbody>`; return; }
    let h = `<thead><tr><th>Date</th><th>Side</th><th>Stock</th><th>Price</th><th>Target wt</th><th class="hide-sm">Change</th><th class="hide-sm">Reason</th></tr></thead><tbody>`;
    show.forEach(x => {
      h += `<tr><td class="flat">${fmtD(x.date)}</td><td style="text-align:right"><span class="side ${esc(x.side)}">${esc(x.side)}</span></td><td style="text-align:right">${tkCell(x.t)}</td>
        <td>${num(x.px)}</td><td>${ok(x.w) ? (x.w * 100).toFixed(1) + "%" : "—"}</td><td class="hide-sm">${pct(x.dw, 1)}</td><td class="flat hide-sm" style="font-family:var(--ui)">${esc(x.why)}</td></tr>`;
    });
    $("pTrades").innerHTML = h + "</tbody>";
    $("pTradeMore").innerHTML = T.length > 20 ? `<button class="linkbtn" id="pTM">${showAllTrades ? "Show fewer" : `Show all ${T.length} trades`}</button>` : "";
    if ($("pTM")) $("pTM").onclick = () => { showAllTrades = !showAllTrades; trades(); bindOpen(); };
  }

  function closed() {
    const C = D.closed || [], s = D.closed_stats;
    if (!C.length || !s) { $("pClosedP").style.display = "none"; return; }
    $("pClosedP").style.display = "";
    $("pClosedT").innerHTML = [["Closed", s.n, ""], ["Hit rate", `${Math.round(s.hit * 100)}%`, "share with a gain"],
      ["Median return", pct(s.median, 1), `mean ${(s.mean * 100).toFixed(1)}%`],
      ["Best", `${esc(s.best.t)} ${pct(s.best.ret, 1)}`, fmtD(s.best.exit_date)], ["Worst", `${esc(s.worst.t)} ${pct(s.worst.ret, 1)}`, fmtD(s.worst.exit_date)]]
      .map(([k, v, sub]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div><div class="fsub">${sub}</div></div>`).join("");
    let h = `<thead><tr><th>Stock</th><th>Sector</th><th>Entry</th><th>Exit</th><th>Opened</th><th>Closed</th><th>Return</th></tr></thead><tbody>`;
    C.slice(0, 30).forEach(x => { h += `<tr><td>${tkCell(x.t)}</td><td>${chipS(x.sector)}</td><td class="flat">${num(x.entry_px)}</td><td>${num(x.exit_px)}</td>
      <td class="flat">${fmtD(x.entry_date)}</td><td class="flat">${fmtD(x.exit_date)}</td><td><b>${pct(x.ret, 1)}</b></td></tr>`; });
    $("pClosed").innerHTML = h + "</tbody>";
  }

  function rules() {
    const R = D.rules || {};
    const li = a => `<ul>${(a || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>`;
    $("pRules").innerHTML = [["Universe", esc(R.universe)], ["Ranked on", li(R.rank)], ["Filters", li(R.filters)],
      ["Construction", esc(R.build)], ["Regime gate", esc(R.regime)], ["Trading", esc(R.trading)], ["Research", li(R.sources)]]
      .map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
  }

  function bindOpen() {
    document.querySelectorAll("#tab-portfolio [data-open]").forEach(b => b.onclick = () => { if (window.BMR_OPEN) window.BMR_OPEN("chart", b.dataset.open); });
  }

  function render() {
    $("pSub").innerHTML = `Long-only S&amp;P 500 · started ${fmtD(D.inception)} · prices to ${fmtD(D.asOf)}`;
    const cov = D.coverage || {}, f = cov.fund || {};
    $("pBadges").innerHTML = `<span class="pbadge">${D.stats.n} holdings</span><span class="pbadge">${cov.eligible ?? "—"} names pass filters</span>`
      + (f.universe ? `<span class="pbadge" title="${esc(cov.fund_src)} · ${esc(cov.fund_updated)}">fundamentals ${f.with_data}/${f.universe}</span>` : "");
    tiles(); drawChart(); holdings(); regime(); alloc(); watch(); closed(); trades(); rules(); bindOpen();
  }

  async function show() {
    if (!built) { shell(); built = true; }
    if (!D) {
      try { const r = await fetch("data/portfolio/portfolio.json", { cache: "no-cache" }); if (!r.ok) throw 0; D = await r.json(); }
      catch (e) { $("pTiles").innerHTML = `<div class="stat" style="grid-column:1/-1"><div class="fsub">The portfolio has not been built yet — it is produced by the weekday research run.</div></div>`; return; }
      render();
    } else if (chart) chart.resize();
  }
  return { show };
})();
