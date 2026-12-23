/* Market tab: daily market summary (data/market.json, built by market_engine.py after the hist step).
   Summary + regime, cross-asset strip, breadth, S&P 500 treemap (squarified, cap-weighted), sector RS table,
   relative rotation graph (Chart.js), theme RS table and movers. Builds its own DOM on the first show(). */
"use strict";
const MKT = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const sgn = v => (v > 0 ? "+" : v < 0 ? "−" : "");
  const pcs = (v, d = 1) => !ok(v) ? "—" : `${sgn(v)}${Math.abs(v * 100).toFixed(d)}%`;
  const pc = (v, d = 1) => !ok(v) ? `<span class="flat">—</span>` : `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : "flat"}">${pcs(v, d)}</span>`;
  const PER = [["d1", "1D"], ["w1", "1W"], ["m1", "1M"], ["m3", "3M"], ["ytd", "YTD"], ["y1", "1Y"]];
  const SCALE = { d1: .03, w1: .06, m1: .10, m3: .15, ytd: .25, y1: .30 };
  let D = null, built = false, per = "d1", zoom = null, rrgSet = { sector: true, extra: false, theme: false }, rrgChart = null, brChart = null;
  let S = [], C = {}, rszT = null, hiT = null, secSort = { k: "rank", dir: 1 };

  /* ---------------- styles (scoped) ---------------- */
  const CSS = `
  #tab-market .mk-top{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:14px}
  #tab-market .mk-title{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:2px 0 8px}
  #tab-market .mk-title h1{font-size:19px;margin:0;font-weight:650;letter-spacing:-.01em}
  #tab-market .mk-asof{font-family:var(--mono);font-size:11.5px;color:var(--faint)}
  #tab-market .mk-sum{font-size:13.5px;line-height:1.6;color:var(--txt);margin:0}
  #tab-market .mk-sum b{font-weight:600}
  #tab-market .mk-reg{display:flex;flex-direction:column;gap:8px}
  #tab-market .mk-pill{display:inline-block;font-size:12px;font-weight:650;padding:4px 10px;border-radius:20px;border:1px solid var(--line)}
  #tab-market .mk-pill.up{background:rgba(52,194,137,.13);color:var(--up);border-color:rgba(52,194,137,.35)}
  #tab-market .mk-pill.down{background:rgba(224,106,80,.13);color:var(--down);border-color:rgba(224,106,80,.35)}
  #tab-market .mk-pill.flat{background:rgba(210,169,63,.12);color:var(--gold);border-color:rgba(210,169,63,.35)}
  #tab-market .mk-gauge{display:flex;gap:3px;margin:4px 0 2px}#tab-market .mk-gauge i{flex:1;height:6px;border-radius:2px;background:var(--panel-2)}
  #tab-market .mk-strip{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;margin-bottom:14px}
  #tab-market .mk-q{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:9px 10px 6px;min-width:0;cursor:default}
  #tab-market .mk-q .l{font-size:9.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);display:flex;justify-content:space-between;gap:4px}
  #tab-market .mk-q .p{font-family:var(--mono);font-size:15px;font-weight:600;margin-top:3px}
  #tab-market .mk-q .c{font-family:var(--mono);font-size:11px;display:flex;gap:8px}
  #tab-market .mk-q svg{display:block;width:100%;height:24px;margin-top:3px}
  #tab-market .mk-br{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;align-content:start}
  #tab-market .mk-br .stat{padding:9px 11px}
  #tab-market .mk-meter{height:6px;border-radius:3px;background:var(--panel);overflow:hidden;margin-top:7px;display:flex}
  #tab-market .mk-meter b{display:block;height:100%}
  #tab-market .mk-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}
  #tab-market .mk-bar .sp{flex:1}
  #tab-market .seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--panel-2)}
  #tab-market .seg button{background:none;border:none;color:var(--muted);font-family:var(--mono);font-size:12px;padding:6px 10px;cursor:pointer;border-right:1px solid var(--line)}
  #tab-market .seg button:last-child{border-right:none}#tab-market .seg button.on{background:var(--brand);color:#04140C;font-weight:600}
  #tab-market .mk-tm{position:relative;width:100%;height:640px;background:#0a100d;border-radius:8px;overflow:hidden;user-select:none}
  #tab-market .mk-sec{position:absolute;border:1px solid #0a100d;box-sizing:border-box}
  #tab-market .mk-sech{position:absolute;left:0;right:0;top:0;height:17px;padding:2px 5px;font-size:10px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#cfd8d3;background:#141d19;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:zoom-in}
  #tab-market .mk-sech:hover{color:#fff;background:#1b2621}
  #tab-market .mk-t{position:absolute;box-sizing:border-box;border:1px solid #0a100d;display:flex;flex-direction:column;align-items:center;justify-content:center;overflow:hidden;color:#fff;text-align:center;cursor:pointer;line-height:1.1;text-shadow:0 1px 1px rgba(0,0,0,.35)}
  #tab-market .mk-t:hover{outline:2px solid #f3f3f3;outline-offset:-2px;z-index:2}
  #tab-market .mk-t.hl{outline:2px solid var(--gold);outline-offset:-2px;z-index:3}
  #tab-market .mk-t b{font-weight:700;font-family:var(--ui)}#tab-market .mk-t span{font-family:var(--mono);opacity:.92}
  #tab-market .mk-tip{position:fixed;z-index:90;pointer-events:none;background:#0c1410;border:1px solid var(--line);border-radius:9px;padding:9px 11px;font-size:12px;min-width:210px;box-shadow:0 12px 30px rgba(0,0,0,.55);display:none}
  #tab-market .mk-tip .h{font-weight:700;font-size:14px}#tab-market .mk-tip .s{color:var(--faint);font-size:10.5px;margin-bottom:6px}
  #tab-market .mk-tip table{font-size:11px}#tab-market .mk-tip td{padding:2px 4px;border:none}
  #tab-market .mk-leg{display:flex;align-items:center;gap:0;font-family:var(--mono);font-size:10px;color:var(--muted)}
  #tab-market .mk-leg i{display:block;width:34px;height:16px;line-height:16px;text-align:center;color:#fff;font-style:normal}
  #tab-market .mk-grid2{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:14px}
  #tab-market .mk-grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
  #tab-market .mk-sx td,#tab-market .mk-sx th{padding:7px 7px}
  #tab-market .mk-sx tr.lead td:first-child{box-shadow:inset 3px 0 0 var(--up)}
  #tab-market .mk-sx tr.lag td:first-child{box-shadow:inset 3px 0 0 var(--down)}
  #tab-market .mk-sx tbody tr{cursor:pointer}
  #tab-market .hc{display:inline-block;min-width:48px;padding:2px 5px;border-radius:4px;text-align:right}
  #tab-market .mk-mini{display:inline-flex;align-items:center;gap:6px}
  #tab-market .mk-mini i{display:inline-block;width:46px;height:6px;border-radius:3px;background:var(--panel-2);overflow:hidden;position:relative}
  #tab-market .mk-mini i b{position:absolute;left:0;top:0;bottom:0}
  #tab-market .mk-tag{font-family:var(--ui);font-size:9.5px;font-weight:700;padding:1px 6px;border-radius:4px;letter-spacing:.03em}
  #tab-market .mk-tag.g{background:rgba(52,194,137,.14);color:var(--up)}#tab-market .mk-tag.r{background:rgba(224,106,80,.14);color:var(--down)}
  #tab-market .mk-tag.y{background:rgba(210,169,63,.15);color:var(--gold)}#tab-market .mk-tag.b{background:rgba(90,169,230,.14);color:var(--blue)}
  #tab-market .mk-rrg{position:relative;height:440px}
  #tab-market .mk-mv{width:100%}#tab-market .mk-mv td{padding:6px 6px}
  #tab-market .mk-mv td.n{font-family:var(--ui);color:var(--muted);font-size:10.5px;max-width:130px;overflow:hidden;text-overflow:ellipsis;text-align:left}
  #tab-market .mk-mv tr{cursor:pointer}
  #tab-market .mk-chk{display:flex;gap:6px;flex-wrap:wrap}
  #tab-market .mk-scroll{overflow-x:auto}
  #tab-market .mk-k{font-size:9.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--faint)}
  #tab-market .mk-big{font-family:var(--mono);font-size:22px;font-weight:650;margin-top:3px}
  #tab-market .mk-sub{font-size:11px;color:var(--muted);margin-top:2px}
  #tab-market .mk-in{background:var(--panel-2);border:1px solid var(--line);color:var(--txt);border-radius:7px;padding:6px 9px;font-family:var(--mono);font-size:12px;width:110px;outline:none}
  #tab-market .mk-in:focus{border-color:var(--brand)}
  @media(max-width:1200px){#tab-market .mk-strip{grid-template-columns:repeat(4,minmax(0,1fr))}}
  @media(max-width:1100px){#tab-market .mk-grid2,#tab-market .mk-top{grid-template-columns:minmax(0,1fr)}#tab-market .mk-grid3{grid-template-columns:repeat(2,minmax(0,1fr))}}
  @media(max-width:760px){#tab-market .mk-strip{grid-template-columns:repeat(2,minmax(0,1fr))}
    #tab-market .mk-grid3{grid-template-columns:minmax(0,1fr)}#tab-market .mk-tm{height:560px}#tab-market .mk-rrg{height:360px}
    #tab-market #mkZoom{flex-wrap:nowrap;overflow-x:auto;max-width:100%;padding-bottom:4px;scrollbar-width:none}#tab-market #mkZoom .chip{white-space:nowrap}#tab-market .mk-big{font-size:19px}}`;

  /* ---------------- colour ---------------- */
  const NEG = [214, 69, 65], MID = [48, 58, 54], POS = [44, 176, 102];
  function col(v, k) {
    if (!ok(v)) return "#2a3230";
    const x = Math.max(-1, Math.min(1, v / (SCALE[k] || .03)));
    const a = x < 0 ? NEG : POS, t = Math.pow(Math.abs(x), .85);
    return `rgb(${MID.map((m, i) => Math.round(m + (a[i] - m) * t)).join(",")})`;
  }
  const heat = (v, k) => !ok(v) ? `<span class="flat">—</span>` : `<span class="hc" style="background:${col(v, k)};color:#fff">${pcs(v)}</span>`;

  /* ---------------- data ---------------- */
  function unpack() {
    const ix = {}; D.cols.forEach((c, i) => ix[c] = i);
    S = D.stocks.map(r => ({ t: r[ix.t], n: r[ix.n], g: D.secs[r[ix.sec]] || "Other", sub: r[ix.sub] >= 0 ? D.subs[r[ix.sub]] : null, mc: r[ix.mcB] || 0.01, px: r[ix.px],
      r: Object.fromEntries(D.periods.map(k => [k, r[ix[k]]])), fl: r[ix.fl], rs: r[ix.rs], dh: r[ix.dh] }));
    C = {}; D.sectors.forEach(s => C[s.g] = s);
  }

  /* ---------------- shell ---------------- */
  function shell() {
    if (!$("mkCss")) { const st = document.createElement("style"); st.id = "mkCss"; st.textContent = CSS; document.head.appendChild(st); }
    $("tab-market").innerHTML = `
      <div class="mk-top">
        <div class="panel" style="margin-bottom:14px">
          <div class="mk-title"><h1>Daily market summary</h1><span class="mk-asof" id="mkAsOf"></span></div>
          <p class="mk-sum" id="mkSum"></p>
        </div>
        <div class="panel mk-reg" id="mkReg" style="margin-bottom:14px"></div>
      </div>
      <div class="mk-strip" id="mkStrip"></div>
      <div class="panel"><h2>Breadth · S&amp;P 500 members</h2><p class="cap">Share of index members above their moving averages, daily advance/decline and new 52-week highs/lows. The chart shows the last year of participation against SPY.</p>
        <div class="mk-grid2"><div class="mk-br" id="mkBr"></div><div class="chartbox" style="height:210px"><canvas id="mkBrC"></canvas></div></div></div>
      <div class="panel">
        <div class="mk-bar"><div><h2 style="margin:0">S&amp;P 500 map</h2><p class="cap" style="margin:2px 0 0" id="mkTmCap"></p></div><span class="sp"></span>
          <input class="mk-in" id="mkFind" placeholder="find ticker" autocomplete="off" spellcheck="false">
          <div class="seg" id="mkPer"></div></div>
        <div class="mk-bar" style="margin-bottom:8px"><span class="mk-chk" id="mkZoom"></span><span class="sp"></span><div class="mk-leg" id="mkLeg"></div></div>
        <div class="mk-tm" id="mkTm"></div><p class="note" id="mkTmNote"></p></div>
      <div class="panel"><h2>Sectors · ranked by relative strength</h2><p class="cap">Cap-weighted returns of S&amp;P 500 members by GICS sector. RS 3M / 6M = sector SPDR excess return over SPY. Mansfield RS = sector ETF/SPY ratio vs its 52-week average (above 0 = outperforming trend). Score blends RS 3M, RS 6M, Mansfield and % above 50d. Click a row to zoom the map.</p>
        <div class="mk-scroll"><table class="mk-sx" id="mkSec"></table></div></div>
      <div class="mk-grid2">
        <div class="panel"><div class="mk-bar"><div><h2 style="margin:0">Relative rotation vs SPY</h2><p class="cap" style="margin:2px 0 0">Weekly RS-Ratio (trend of relative strength, x) and RS-Momentum (its rate of change, y). Tails show the last 6 weeks; rotation is usually clockwise.</p></div></div>
          <div class="mk-bar"><span class="mk-chk" id="mkRrgSel"></span></div>
          <div class="mk-rrg"><canvas id="mkRrg"></canvas></div><div id="mkRrgList" style="margin-top:10px"></div></div>
        <div class="panel"><h2>Themes · relative strength vs SPY</h2><p class="cap">Thematic baskets from the Themes tab, ranked by average 1M and 3M excess return over SPY. Short baskets are shown from the short side.</p>
          <div class="mk-scroll"><table id="mkTh"></table></div></div>
      </div>
      <div class="mk-grid3">
        <div class="panel"><h2 id="mkUpH">Top gainers</h2><p class="cap" id="mkUpC"></p><table class="mk-mv" id="mkUp"></table></div>
        <div class="panel"><h2 id="mkDnH">Top losers</h2><p class="cap" id="mkDnC"></p><table class="mk-mv" id="mkDn"></table></div>
        <div class="panel"><h2>Relative-strength leaders</h2><p class="cap">RS rating ≥ 90 (weighted 3/6/9/12-month return percentile) with price above the 50-day and 200-day averages.</p><table class="mk-mv" id="mkRs"></table></div>
      </div>
      <div class="panel"><h2>How to read it</h2><p class="cap" id="mkHow"></p></div>
      <div class="mk-tip" id="mkTip"></div>`;
    $("mkPer").innerHTML = PER.map(([k, l]) => `<button data-k="${k}" class="${k === per ? "on" : ""}">${l}</button>`).join("");
    $("mkPer").querySelectorAll("button").forEach(b => b.onclick = () => { per = b.dataset.k; $("mkPer").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); treemap(); movers(); legend(); });
    $("mkFind").oninput = () => { clearTimeout(hiT); hiT = setTimeout(highlight, 120); };
    window.addEventListener("resize", () => { clearTimeout(rszT); rszT = setTimeout(() => { if ($("tab-market").classList.contains("on") || $("tab-market").offsetParent) treemap(); }, 150); });
  }

  /* ---------------- header ---------------- */
  function spark(a, up) {
    const v = a.filter(ok); if (v.length < 2) return "";
    const mn = Math.min(...v), mx = Math.max(...v), w = 100, h = 24, r = mx - mn || 1;
    const pts = v.map((x, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - 2 - (x - mn) / r * (h - 4)).toFixed(1)}`).join(" ");
    const c = up ? "var(--up)" : "var(--down)";
    return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="${c}" stroke-width="1.4" vector-effect="non-scaling-stroke"/></svg>`;
  }
  function header() {
    const dt = new Date(D.asOf + "T12:00:00");
    $("mkAsOf").textContent = `as of close ${dt.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" })} · built ${D.updated.replace("T", " ")} UTC`;
    // bold the sector names / key numbers lightly: wrap percentages
    $("mkSum").innerHTML = esc(D.summary).replace(/([+\-−]\d+(\.\d+)?%)/g, m => `<b class="${m.startsWith("+") ? "pos" : "neg"}">${m}</b>`);
    const R = D.regime, b = D.breadth;
    const g = Array.from({ length: 13 }, (_, i) => i - 6).map(i => {
      const on = R.score >= 0 ? (i >= 0 && i <= R.score) : (i <= 0 && i >= R.score);
      return `<i style="${on && i !== 0 ? `background:${i > 0 ? "var(--up)" : "var(--down)"}` : i === 0 ? "background:var(--line)" : ""}"></i>`;
    }).join("");
    $("mkReg").innerHTML = `<div class="mk-k">Market regime</div>
      <div><span class="mk-pill ${R.tone}">${esc(R.label)}</span> <span class="mk-asof" style="margin-left:4px">score ${R.score > 0 ? "+" : ""}${R.score} / ±6</span></div>
      <div class="mk-gauge">${g}</div>
      <div style="font-size:12px;color:var(--muted);line-height:1.5">${esc(R.read)}</div>
      <table style="font-size:11px;margin-top:2px"><tbody>
        <tr><td style="text-align:left;color:var(--faint)">SPY vs 50d</td><td>${pc(R.d50)}</td><td style="text-align:left;color:var(--faint)">vs 200d</td><td>${pc(R.d200)}</td></tr>
        <tr><td style="text-align:left;color:var(--faint)">&gt; 50d</td><td>${(b.a50 * 100).toFixed(0)}%</td><td style="text-align:left;color:var(--faint)">&gt; 200d</td><td>${(b.a200 * 100).toFixed(0)}%</td></tr></tbody></table>`;
    $("mkStrip").innerHTML = D.head.map(h => {
      const up = h.lvl ? (h.s === "^VIX" ? h.d1 <= 0 : h.d1 >= 0) : h.d1 >= 0;
      const dd = v => h.lvl ? (!ok(v) ? "—" : `<span class="${(h.s === "^VIX" ? -v : v) >= 0 ? "pos" : "neg"}">${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}</span>`) : pc(v, 2);
      const px = h.s === "^TNX" ? h.px.toFixed(2) + "%" : h.px >= 1000 ? h.px.toLocaleString("en-US", { maximumFractionDigits: 0 }) : h.px.toFixed(2);
      return `<div class="mk-q" title="${esc(h.s)} · last ${esc(h.asOf)}"><div class="l"><span>${esc(h.l)}</span><span>${esc(h.s.replace("^", ""))}</span></div>
        <div class="p">${px}</div><div class="c"><span>1D ${dd(h.d1)}</span><span>1W ${dd(h.w1)}</span></div>${spark(h.sp, up)}</div>`;
    }).join("");
  }

  /* ---------------- breadth ---------------- */
  function breadth() {
    const b = D.breadth, dlt = (a, c) => ok(c) ? `<span class="${a - c >= 0 ? "pos" : "neg"}">${a - c >= 0 ? "+" : "−"}${Math.abs((a - c) * 100).toFixed(0)} pts</span> vs 1W` : "";
    const meter = (v, c) => `<div class="mk-meter"><b style="width:${(v * 100).toFixed(1)}%;background:${c}"></b></div>`;
    const tot = b.adv + b.dec + b.unch || 1;
    $("mkBr").innerHTML = `
      <div class="stat"><div class="mk-k">Above 50-day</div><div class="mk-big ${b.a50 >= .5 ? "pos" : "neg"}">${(b.a50 * 100).toFixed(0)}%</div><div class="mk-sub">${dlt(b.a50, b.a50w)}</div>${meter(b.a50, b.a50 >= .5 ? "var(--up)" : "var(--down)")}</div>
      <div class="stat"><div class="mk-k">Above 200-day</div><div class="mk-big ${b.a200 >= .5 ? "pos" : "neg"}">${(b.a200 * 100).toFixed(0)}%</div><div class="mk-sub">${dlt(b.a200, b.a200w)}</div>${meter(b.a200, b.a200 >= .5 ? "var(--up)" : "var(--down)")}</div>
      <div class="stat"><div class="mk-k">Advance / decline</div><div class="mk-big"><span class="pos">${b.adv}</span><span class="flat" style="font-size:15px"> / </span><span class="neg">${b.dec}</span></div><div class="mk-sub">${b.unch} unch · 1W ${b.advW} up</div>
        <div class="mk-meter"><b style="width:${b.adv / tot * 100}%;background:var(--up)"></b><b style="width:${b.unch / tot * 100}%;background:var(--faint)"></b><b style="width:${b.dec / tot * 100}%;background:var(--down)"></b></div></div>
      <div class="stat"><div class="mk-k">52-week highs / lows</div><div class="mk-big"><span class="pos">${b.nh}</span><span class="flat" style="font-size:15px"> / </span><span class="neg">${b.nl}</span></div><div class="mk-sub">of ${b.n} members</div>
        <div class="mk-meter"><b style="width:${(b.nh / Math.max(1, b.nh + b.nl)) * 100}%;background:var(--up)"></b><b style="flex:1;background:var(--down)"></b></div></div>`;
    if (typeof Chart === "undefined") return;
    const H = D.bhist, css = getComputedStyle(document.documentElement), v = n => css.getPropertyValue(n).trim();
    if (brChart) brChart.destroy();
    brChart = new Chart($("mkBrC"), {
      type: "line",
      data: { labels: H.d, datasets: [
        { label: "% > 50d", data: H.a50.map(x => ok(x) ? x * 100 : null), borderColor: v("--blue") || "#5AA9E6", borderWidth: 1.4, pointRadius: 0, tension: .15, yAxisID: "y" },
        { label: "% > 200d", data: H.a200.map(x => ok(x) ? x * 100 : null), borderColor: v("--gold") || "#D2A93F", borderWidth: 1.4, pointRadius: 0, tension: .15, yAxisID: "y" },
        { label: "SPY", data: H.spy, borderColor: "rgba(231,237,233,.55)", borderWidth: 1.2, pointRadius: 0, borderDash: [3, 3], yAxisID: "y2" }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { color: v("--muted"), boxWidth: 10, font: { size: 10.5 } } },
          tooltip: { callbacks: { label: c => `${c.dataset.label}: ${c.parsed.y == null ? "—" : c.dataset.yAxisID === "y" ? c.parsed.y.toFixed(0) + "%" : c.parsed.y.toFixed(2)}` } } },
        scales: { x: { ticks: { color: v("--faint"), maxTicksLimit: 7, maxRotation: 0, font: { size: 10 }, callback: function (val) { const s = this.getLabelForValue(val); return s ? s.slice(2, 7) : ""; } }, grid: { color: "rgba(34,48,42,.5)" } },
          y: { min: 0, max: 100, ticks: { color: v("--faint"), font: { size: 10 }, callback: x => x + "%", stepSize: 25 }, grid: { color: "rgba(34,48,42,.5)" } },
          y2: { position: "right", ticks: { color: v("--faint"), font: { size: 10 } }, grid: { display: false } } } }
    });
  }

  /* ---------------- treemap ---------------- */
  // squarified layout (Bruls, Huizing, van Wijk). items: [{v,...}] sorted desc; returns rects {x,y,w,h,item}
  function squarify(items, x, y, w, h) {
    const out = [], tot = items.reduce((a, b) => a + b.v, 0);
    if (!tot || w <= 0 || h <= 0) return out;
    const scale = w * h / tot;
    let rest = items.map(it => ({ it, a: it.v * scale }));
    let rx = x, ry = y, rw = w, rh = h;
    const worst = (row, side) => { let s = 0, mx = 0, mn = Infinity; row.forEach(r => { s += r.a; mx = Math.max(mx, r.a); mn = Math.min(mn, r.a); });
      return Math.max(side * side * mx / (s * s), (s * s) / (side * side * mn)); };
    while (rest.length) {
      const side = Math.min(rw, rh); let row = [rest[0]], i = 1;
      while (i < rest.length && worst(row.concat(rest[i]), side) <= worst(row, side)) { row.push(rest[i]); i++; }
      rest = rest.slice(i);
      const s = row.reduce((a, b) => a + b.a, 0);
      if (rw >= rh) { const cw = s / rh; let cy = ry; row.forEach(r => { const hh = r.a / cw; out.push({ x: rx, y: cy, w: cw, h: hh, item: r.it }); cy += hh; }); rx += cw; rw -= cw; }
      else { const ch = s / rw; let cx = rx; row.forEach(r => { const ww = r.a / ch; out.push({ x: cx, y: ry, w: ww, h: ch, item: r.it }); cx += ww; }); ry += ch; rh -= ch; }
    }
    return out;
  }
  function legend() {
    const sc = SCALE[per], steps = [-1, -2 / 3, -1 / 3, 0, 1 / 3, 2 / 3, 1];
    $("mkLeg").innerHTML = steps.map(s => `<i style="background:${col(s * sc, per)}">${s === 0 ? "0" : (s > 0 ? "+" : "−") + Math.abs(s * sc * 100).toFixed(sc * 100 / 3 < 1 ? 0 : 0)}</i>`).join("") + `<span style="margin-left:6px">%</span>`;
  }
  function treemap() {
    const box = $("mkTm"); if (!box || !S.length) return;
    const W = box.clientWidth, Hh = box.clientHeight; if (!W) return;
    const small = W < 600;
    const groups = {};
    S.filter(s => !zoom || s.g === zoom).forEach(s => (groups[s.g] = groups[s.g] || []).push(s));
    const secItems = Object.entries(groups).map(([g, a]) => ({ g, v: a.reduce((x, y) => x + y.mc, 0), a })).sort((a, b) => b.v - a.v);
    let html = "";
    const tile = (r, s) => {
      const v = s.r[per], area = r.w * r.h, minSide = Math.min(r.w, r.h);
      let lab = "";
      if (minSide >= 16 && r.w >= 26) {
        const fs = Math.max(8, Math.min(small ? 20 : 30, Math.sqrt(area) / 4.2, r.w / (s.t.length * .68)));
        const showP = r.h >= fs * 2.3 && r.w >= 34;
        lab = `<b style="font-size:${fs.toFixed(1)}px">${esc(s.t)}</b>${showP ? `<span style="font-size:${Math.max(8, fs * .62).toFixed(1)}px">${pcs(v, per === "d1" ? 2 : 1)}</span>` : ""}`;
      }
      return `<div class="mk-t" data-t="${esc(s.t)}" style="left:${r.x.toFixed(1)}px;top:${r.y.toFixed(1)}px;width:${r.w.toFixed(1)}px;height:${r.h.toFixed(1)}px;background:${col(v, per)}">${lab}</div>`;
    };
    squarify(secItems, 0, 0, W, Hh).forEach(sr => {
      const sec = sr.item, hdr = sr.h > 40 && sr.w > 40 ? 17 : 0;
      const sv = C[sec.g] ? C[sec.g].r[per] : null;
      html += `<div class="mk-sec" style="left:${sr.x.toFixed(1)}px;top:${sr.y.toFixed(1)}px;width:${sr.w.toFixed(1)}px;height:${sr.h.toFixed(1)}px">`;
      if (hdr) html += `<div class="mk-sech" data-g="${esc(sec.g)}" title="${zoom ? "Back to all sectors" : "Zoom into " + esc(sec.g)}">${esc(sec.g)} <span style="font-family:var(--mono);font-weight:600;color:${ok(sv) ? (sv >= 0 ? "var(--up)" : "var(--down)") : "inherit"}">${pcs(sv)}</span></div>`;
      const ix = 0, iy = hdr, iw = sr.w - 2, ih = sr.h - hdr - 2;
      const useSub = D.subs.length && (zoom || (iw * ih > 60000));
      if (useSub) {
        const sg = {}; sec.a.forEach(s => (sg[s.sub || "Other"] = sg[s.sub || "Other"] || []).push(s));
        const subItems = Object.entries(sg).map(([k, a]) => ({ k, v: a.reduce((x, y) => x + y.mc, 0), a: a.sort((p, q) => q.mc - p.mc) })).sort((a, b) => b.v - a.v);
        squarify(subItems, ix, iy, iw, ih).forEach(br => {
          const sh = br.h > 46 && br.w > 70 ? 12 : 0;
          html += `<div style="position:absolute;left:${br.x.toFixed(1)}px;top:${br.y.toFixed(1)}px;width:${br.w.toFixed(1)}px;height:${br.h.toFixed(1)}px;border:1px solid #0a100d;box-sizing:border-box">`;
          if (sh) html += `<div style="position:absolute;left:0;right:0;top:0;height:12px;font-size:8.5px;line-height:12px;padding:0 3px;color:#9fb0a7;background:#101814;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(br.item.k)}</div>`;
          squarify(br.item.a.map(s => ({ v: s.mc, s })), 0, sh, br.w - 2, br.h - sh - 2).forEach(r => html += tile(r, r.item.s));
          html += `</div>`;
        });
      } else {
        squarify(sec.a.sort((p, q) => q.mc - p.mc).map(s => ({ v: s.mc, s })), ix, iy, iw, ih).forEach(r => html += tile(r, r.item.s));
      }
      html += `</div>`;
    });
    box.innerHTML = html;
    box.querySelectorAll(".mk-sech").forEach(h => h.onclick = e => { e.stopPropagation(); zoom = zoom ? null : h.dataset.g; zoomChips(); treemap(); movers(); });
    const tip = $("mkTip"), byT = Object.fromEntries(S.map(s => [s.t, s]));
    box.onmousemove = e => {
      const el = e.target.closest(".mk-t"); if (!el) { tip.style.display = "none"; return; }
      const s = byT[el.dataset.t]; if (!s) return;
      tip.innerHTML = `<div class="h">${esc(s.t)} <span style="font-family:var(--mono);font-weight:500;font-size:12px">$${ok(s.px) ? s.px.toFixed(2) : "—"}</span></div>
        <div class="s">${esc(s.n)} · ${esc(s.g)}${s.sub ? " · " + esc(s.sub) : ""}</div>
        <table><tbody><tr>${PER.map(([, l]) => `<td style="color:var(--faint);text-align:right">${l}</td>`).join("")}</tr>
        <tr>${PER.map(([k]) => `<td style="text-align:right${k === per ? ";font-weight:700" : ""}">${pc(s.r[k])}</td>`).join("")}</tr></tbody></table>
        <div class="s" style="margin:6px 0 0">Mkt cap ${s.mc >= 1000 ? "$" + (s.mc / 1000).toFixed(2) + "T" : "$" + s.mc.toFixed(s.mc < 10 ? 1 : 0) + "B"}${s.fl & 16 ? " (est.)" : ""} · RS ${s.rs ?? "—"} · ${s.fl & 1 ? "above" : "below"} 50d, ${s.fl & 2 ? "above" : "below"} 200d${ok(s.dh) ? ` · ${pcs(s.dh)} from 52w high` : ""}${s.fl & 4 ? " · <b class='pos'>new 52w high</b>" : ""}${s.fl & 8 ? " · <b class='neg'>new 52w low</b>" : ""}</div>`;
      tip.style.display = "block";
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      let lx = e.clientX + 14, ly = e.clientY + 14;
      if (lx + tw > window.innerWidth - 6) lx = e.clientX - tw - 14;
      if (ly + th > window.innerHeight - 6) ly = e.clientY - th - 14;
      tip.style.left = Math.max(4, lx) + "px"; tip.style.top = Math.max(4, ly) + "px";
    };
    box.onmouseleave = () => tip.style.display = "none";
    box.onclick = e => { const el = e.target.closest(".mk-t"); if (el) openSym(el.dataset.t); };
    const per_l = PER.find(p => p[0] === per)[1];
    $("mkTmCap").textContent = `${zoom || "All 11 sectors"} · tile size = market cap · colour = ${per_l} return (±${(SCALE[per] * 100).toFixed(0)}% full scale)${small ? " · tap a sector header to zoom" : " · click a sector header to zoom, a tile to open its chart"}`;
    highlight();
  }
  function zoomChips() {
    const z = $("mkZoom");
    z.innerHTML = `<span class="chip ${!zoom ? "on" : ""}" data-z="">All sectors</span>` + D.sectors.map(s => `<span class="chip ${zoom === s.g ? "on" : ""}" data-z="${esc(s.g)}">${esc(s.s)}</span>`).join("");
    z.querySelectorAll("[data-z]").forEach(c => c.onclick = () => { zoom = c.dataset.z || null; zoomChips(); treemap(); movers(); });
  }
  function highlight() {
    const q = ($("mkFind").value || "").trim().toUpperCase();
    $("mkTm").querySelectorAll(".mk-t").forEach(el => el.classList.toggle("hl", !!q && el.dataset.t.startsWith(q)));
  }
  function openSym(t) {
    if (window.BMR_OPEN) window.BMR_OPEN("chart", t);
  }

  /* ---------------- sector table ---------------- */
  function sectors() {
    const rows = D.sectors.slice();
    const get = (s, k) => k === "name" ? s.s : k === "rank" ? s.rank : k === "w" ? s.w : k in s.r ? s.r[k] : s[k];
    rows.sort((a, b) => { const x = get(a, secSort.k), y = get(b, secSort.k); if (typeof x === "string") return secSort.dir * x.localeCompare(y); return secSort.dir * ((ok(x) ? x : -1e9) - (ok(y) ? y : -1e9)); });
    const ar = k => secSort.k === k ? (secSort.dir < 0 ? " ▼" : " ▲") : "";
    const th = (k, l, t) => `<th data-k="${k}" style="cursor:pointer${k === "name" ? ";text-align:left" : ""}" ${t ? `title="${t}"` : ""}>${l}${ar(k)}</th>`;
    const mini = (v, c) => `<span class="mk-mini"><i><b style="width:${(v * 100).toFixed(0)}%;background:${c}"></b></i>${(v * 100).toFixed(0)}%</span>`;
    const n = D.sectors.length;
    let h = `<thead><tr>${th("rank", "#")}${th("name", "Sector")}${th("w", "Weight")}${PER.map(([k, l]) => th(k, l)).join("")}
      ${th("rs3", "RS 3M", "Sector ETF 3-month return minus SPY")}${th("rs6", "RS 6M", "Sector ETF 6-month return minus SPY")}${th("mans", "Mansfield", "ETF/SPY ratio vs its 52-week average, %")}
      ${th("a50", "> 50d")}${th("a200", "> 200d")}<th>NH / NL</th><th>RRG</th>${th("score", "Score")}</tr></thead><tbody>`;
    const q = Object.fromEntries(D.rrg.filter(r => r.k === "sector").map(r => [r.s, r.q]));
    const qt = { Leading: "g", Weakening: "y", Lagging: "r", Improving: "b" };
    rows.forEach(s => {
      const cls = s.rank <= 3 ? "lead" : s.rank > n - 3 ? "lag" : "";
      h += `<tr class="${cls}" data-g="${esc(s.g)}" style="${zoom === s.g ? "background:var(--panel-2)" : ""}"><td class="flat">${s.rank}</td>
        <td style="text-align:left;font-family:var(--ui)"><b>${esc(s.s)}</b> <span class="flat" style="font-size:10px;font-family:var(--mono)">${s.etf}</span>${s.rank <= 3 ? ` <span class="mk-tag g">leader</span>` : s.rank > n - 3 ? ` <span class="mk-tag r">laggard</span>` : ""}
          <div class="flat" style="font-size:10px">${s.n} names · ${s.top.join(" ")}</div></td>
        <td class="flat">${(s.w * 100).toFixed(1)}%</td>${PER.map(([k]) => `<td>${heat(s.r[k], k)}</td>`).join("")}
        <td>${pc(s.rs3)}</td><td>${pc(s.rs6)}</td><td>${ok(s.mans) ? `<span class="${s.mans >= 0 ? "pos" : "neg"}">${s.mans >= 0 ? "+" : "−"}${Math.abs(s.mans).toFixed(1)}</span>` : "—"}</td>
        <td>${mini(s.a50, s.a50 >= .5 ? "var(--up)" : "var(--down)")}</td><td>${mini(s.a200, s.a200 >= .5 ? "var(--up)" : "var(--down)")}</td>
        <td><span class="pos">${s.nh}</span> / <span class="neg">${s.nl}</span></td>
        <td>${q[s.etf] ? `<span class="mk-tag ${qt[q[s.etf]]}">${q[s.etf]}</span>` : "—"}</td>
        <td><b>${ok(s.score) ? s.score : "—"}</b></td></tr>`;
    });
    const sp = D.spy;
    h += `<tr style="cursor:default"><td></td><td style="text-align:left;font-family:var(--ui);color:var(--muted)">SPY (benchmark)</td><td></td>${PER.map(([k]) => `<td>${pc(sp[k])}</td>`).join("")}<td colspan="8"></td></tr>`;
    $("mkSec").innerHTML = h + "</tbody>";
    $("mkSec").querySelectorAll("th[data-k]").forEach(x => x.onclick = () => { const k = x.dataset.k; if (secSort.k === k) secSort.dir *= -1; else { secSort.k = k; secSort.dir = k === "rank" || k === "name" ? 1 : -1; } sectors(); });
    $("mkSec").querySelectorAll("tbody tr[data-g]").forEach(tr => tr.onclick = () => { zoom = zoom === tr.dataset.g ? null : tr.dataset.g; zoomChips(); treemap(); movers(); sectors(); $("mkTm").scrollIntoView({ behavior: "smooth", block: "center" }); });
  }

  /* ---------------- RRG ---------------- */
  const PAL = ["#5AA9E6", "#34C289", "#D2A93F", "#E06A50", "#8C7BE0", "#4FC3C8", "#E58FB8", "#B7D35A", "#F09A3E", "#9AA7FF", "#C9C9C9", "#6FD3A0", "#FF7F6B", "#F2D16B"];
  function rrg() {
    const kinds = [["sector", "Sectors"], ["extra", "Style / cross-asset"], ["theme", "Themes"]].filter(([k]) => D.rrg.some(r => r.k === k));
    $("mkRrgSel").innerHTML = kinds.map(([k, l]) => `<span class="chip ${rrgSet[k] ? "on" : ""}" data-k="${k}">${l}</span>`).join("");
    $("mkRrgSel").querySelectorAll("[data-k]").forEach(c => c.onclick = () => { rrgSet[c.dataset.k] = !rrgSet[c.dataset.k]; if (!Object.values(rrgSet).some(Boolean)) rrgSet.sector = true; rrg(); });
    const ser = D.rrg.filter(r => rrgSet[r.k]);
    const qc = { Leading: "var(--up)", Weakening: "var(--gold)", Lagging: "var(--down)", Improving: "var(--blue)" };
    const order = ["Leading", "Improving", "Weakening", "Lagging"];
    $("mkRrgList").innerHTML = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">` + order.map(q => {
      const a = ser.filter(r => r.q === q);
      return `<div style="font-size:11.5px"><div class="mk-k" style="color:${qc[q]}">${q} · ${a.length}</div><div style="color:var(--muted);line-height:1.5;margin-top:3px">${a.map(r => esc(r.l)).join(", ") || "—"}</div></div>`;
    }).join("") + `</div>`;
    if (typeof Chart === "undefined") return;
    let mx = 1.5;
    ser.forEach(r => r.tail.forEach(p => { mx = Math.max(mx, Math.abs(p[1] - 100), Math.abs(p[2] - 100)); }));
    mx = Math.ceil(mx * 1.12 * 2) / 2;
    const ds = ser.map((r, i) => {
      const c = PAL[i % PAL.length], n = r.tail.length;
      return { label: r.l, data: r.tail.map(p => ({ x: p[1], y: p[2], d: p[0] })), showLine: true, borderColor: c + "aa", backgroundColor: c, borderWidth: 1.5, tension: .2,
        pointRadius: r.tail.map((_, j) => j === n - 1 ? 5 : 2), pointHoverRadius: 6, pointBackgroundColor: r.tail.map((_, j) => j === n - 1 ? c : c + "77"), pointBorderWidth: 0 };
    });
    const quad = {
      id: "mkquad", beforeDraw(ch) {
        const { ctx, chartArea: a, scales: { x, y } } = ch; if (!a) return;
        const cx = x.getPixelForValue(100), cy = y.getPixelForValue(100);
        const f = [[cx, a.top, a.right - cx, cy - a.top, "rgba(52,194,137,.07)", "LEADING", a.right - 6, a.top + 14, "right"],
          [a.left, a.top, cx - a.left, cy - a.top, "rgba(90,169,230,.07)", "IMPROVING", a.left + 6, a.top + 14, "left"],
          [a.left, cy, cx - a.left, a.bottom - cy, "rgba(224,106,80,.07)", "LAGGING", a.left + 6, a.bottom - 8, "left"],
          [cx, cy, a.right - cx, a.bottom - cy, "rgba(210,169,63,.07)", "WEAKENING", a.right - 6, a.bottom - 8, "right"]];
        ctx.save(); f.forEach(([l, t, w, h, c, lab, tx, ty, al]) => { ctx.fillStyle = c; ctx.fillRect(l, t, w, h); ctx.fillStyle = "rgba(231,237,233,.28)"; ctx.font = "600 10px Inter,system-ui,sans-serif"; ctx.textAlign = al; ctx.fillText(lab, tx, ty); });
        ctx.strokeStyle = "rgba(231,237,233,.18)"; ctx.beginPath(); ctx.moveTo(cx, a.top); ctx.lineTo(cx, a.bottom); ctx.moveTo(a.left, cy); ctx.lineTo(a.right, cy); ctx.stroke(); ctx.restore();
      },
      afterDatasetsDraw(ch) {
        const { ctx } = ch; ctx.save(); ctx.font = "600 10.5px Inter,system-ui,sans-serif"; ctx.textBaseline = "middle";
        ch.data.datasets.forEach((d, i) => { const m = ch.getDatasetMeta(i); if (m.hidden) return; const p = m.data[m.data.length - 1]; if (!p) return;
          const lab = d.label.length > 22 ? d.label.slice(0, 21) + "…" : d.label;
          ctx.fillStyle = d.backgroundColor; ctx.textAlign = p.x > ch.chartArea.right - 90 ? "right" : "left"; ctx.fillText(lab, p.x + (ctx.textAlign === "right" ? -8 : 8), p.y); });
        ctx.restore();
      }
    };
    if (rrgChart) rrgChart.destroy();
    rrgChart = new Chart($("mkRrg"), {
      type: "scatter", data: { datasets: ds }, plugins: [quad],
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => `${c.dataset.label} · ${c.raw.d}: ratio ${c.raw.x.toFixed(2)}, mom ${c.raw.y.toFixed(2)}` } } },
        scales: { x: { min: 100 - mx, max: 100 + mx, title: { display: true, text: "RS-Ratio →", color: "#8A9A92", font: { size: 10.5 } }, ticks: { color: "#5F7169", font: { size: 10 } }, grid: { color: "rgba(34,48,42,.45)" } },
          y: { min: 100 - mx, max: 100 + mx, title: { display: true, text: "RS-Momentum →", color: "#8A9A92", font: { size: 10.5 } }, ticks: { color: "#5F7169", font: { size: 10 } }, grid: { color: "rgba(34,48,42,.45)" } } } }
    });
  }

  /* ---------------- themes ---------------- */
  function themes() {
    const T = D.themes || [];
    if (!T.length) { $("mkTh").innerHTML = `<tbody><tr><td class="flat" style="padding:14px">No theme data.</td></tr></tbody>`; return; }
    let h = `<thead><tr><th>Theme</th><th>1W</th><th>1M</th><th>3M</th><th title="1M excess over SPY">1M vs SPY</th><th title="3M excess over SPY">3M vs SPY</th><th>&gt; 50d</th></tr></thead><tbody>`;
    T.forEach((t, i) => {
      h += `<tr style="cursor:pointer" data-id="${esc(t.id)}"><td style="text-align:left;font-family:var(--ui);white-space:normal;min-width:190px"><b style="font-weight:600">${esc(t.name)}</b>
        ${t.strong ? ` <span class="mk-tag y">RS leader</span>` : ""}${t.side === "short" ? ` <span class="mk-tag r">short</span>` : ""}
        <div class="flat" style="font-size:10px">${esc(t.grp)} · ${t.nn} names · ${esc((t.top || []).join(" "))}</div></td>
        <td>${pc(t.r.w1)}</td><td>${pc(t.r.m1)}</td><td>${pc(t.r.m3)}</td><td>${heat(t.rel.m1, "m1")}</td><td>${heat(t.rel.m3, "m3")}</td>
        <td class="flat">${ok(t.a50) ? Math.round(t.a50 * 100) + "%" : "—"}</td></tr>`;
    });
    $("mkTh").innerHTML = h + "</tbody>";
    $("mkTh").querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => { if (window.BMR_SHOW) window.BMR_SHOW("themes"); });
  }

  /* ---------------- movers ---------------- */
  function movers() {
    const pool = S.filter(s => !zoom || s.g === zoom).filter(s => ok(s.r[per]));
    const l = PER.find(p => p[0] === per)[1], scope = zoom ? C[zoom]?.s || zoom : "S&P 500";
    const row = (s, v, extra) => `<tr data-t="${esc(s.t)}"><td style="text-align:left"><b>${esc(s.t)}</b></td><td class="n" title="${esc(s.n)}">${esc(s.n)}</td><td>${ok(s.px) ? s.px.toFixed(2) : "—"}</td><td>${extra ?? heat(v, per)}</td></tr>`;
    const up = pool.slice().sort((a, b) => b.r[per] - a.r[per]).slice(0, 12);
    const dn = pool.slice().sort((a, b) => a.r[per] - b.r[per]).slice(0, 12);
    $("mkUpH").textContent = `Top gainers · ${l}`; $("mkDnH").textContent = `Top losers · ${l}`;
    $("mkUpC").textContent = $("mkDnC").textContent = `${scope} members, ${l} price return. Click a row for its chart.`;
    $("mkUp").innerHTML = `<tbody>${up.map(s => row(s, s.r[per])).join("")}</tbody>`;
    $("mkDn").innerHTML = `<tbody>${dn.map(s => row(s, s.r[per])).join("")}</tbody>`;
    const rs = S.filter(s => (!zoom || s.g === zoom) && (s.rs || 0) >= 90 && (s.fl & 3) === 3).sort((a, b) => (b.rs - a.rs) || ((b.r.m3 || 0) - (a.r.m3 || 0))).slice(0, 12);
    $("mkRs").innerHTML = rs.length ? `<thead><tr><th>Ticker</th><th style="text-align:left">Name</th><th>RS</th><th>3M</th></tr></thead><tbody>${rs.map(s =>
      `<tr data-t="${esc(s.t)}"><td style="text-align:left"><b>${esc(s.t)}</b>${s.fl & 4 ? ` <span class="mk-tag g">52w hi</span>` : ""}</td><td class="n" title="${esc(s.n)}">${esc(s.n)}</td><td><b class="pos">${s.rs}</b></td><td>${heat(s.r.m3, "m3")}</td></tr>`).join("")}</tbody>`
      : `<tbody><tr><td class="flat" style="padding:12px;text-align:left">No names meet the screen${zoom ? " in this sector" : ""}.</td></tr></tbody>`;
    ["mkUp", "mkDn", "mkRs"].forEach(id => $(id).querySelectorAll("tr[data-t]").forEach(tr => tr.onclick = () => openSym(tr.dataset.t)));
  }

  function how() {
    const cs = D.capSrc || {};
    $("mkHow").innerHTML = `All figures are computed from daily closes of S&amp;P 500 members (${D.breadth.n} names; one line per company where two share classes are listed). Sector returns are market-cap weighted using caps at the start of each period.
      Market caps: ${cs.yahoo || 0} from reported market cap, ${cs.sec || 0} from SEC shares outstanding${cs.sharesAsOf ? " (refreshed " + esc(cs.sharesAsOf) + ")" : ""}${cs.proxy ? `, ${cs.proxy} estimated from traded dollar volume (approximate tile sizes, marked “est.”)` : ""}.
      ${cs.subInd ? "Map tiles are grouped by GICS sub-industry inside each sector." : "Map tiles are grouped by GICS sector."}
      RS-Ratio and RS-Momentum follow the usual JdK-style construction on weekly closes: the RS line (asset/SPY) normalised against its 12-week mean and volatility (centred on 100), and the 1-week rate of change of that ratio normalised the same way.
      RS rating is the percentile rank of a weighted 3/6/9/12-month return (40/20/20/20). Regime score adds ±1 for SPY vs 50d and 200d, 200d slope, breadth above 50d and 200d, and VIX level. Not investment advice.`;
  }

  async function show() {
    if (!built) { shell(); built = true; }
    if (!D) {
      try { const r = await fetch("data/market.json", { cache: "no-cache" }); if (!r.ok) throw 0; D = await r.json(); }
      catch (e) { $("tab-market").innerHTML = `<div class="panel"><h2>Market</h2><p class="cap">data/market.json is not available yet — it is built by market_engine.py in the daily research-data workflow.</p></div>`; built = false; return; }
      unpack(); header(); breadth(); zoomChips(); legend(); sectors(); rrg(); themes(); movers(); how();
    }
    requestAnimationFrame(() => treemap());
  }
  return { show, squarify, col, SCALE, PAL };
})();
