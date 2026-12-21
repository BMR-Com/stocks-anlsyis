/* Themes tab: thematic watchlists (data/themes.json, built each weekday evening by themes_engine.py).
   Theme table with basket returns vs SPY, then per-theme basket chart and constituent table. */
"use strict";
const THEMES = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const pc = (v, d = 1) => !ok(v) ? `<span class="flat">—</span>` : `<span class="${v >= 0 ? "pos" : "neg"}">${v >= 0 ? "+" : ""}${(v * 100).toFixed(d)}%</span>`;
  let D = null, built = false, grp = "all", sel = null, chart = null;
  let tSort = { k: "m1", dir: -1 }, sSort = { k: "m1", dir: -1 };
  const COLS = [["d1", "1D"], ["w1", "1W"], ["m1", "1M"], ["m3", "3M"], ["ytd", "YTD"], ["y1", "1Y"]];

  function shell() {
    $("tab-themes").innerHTML = `
      <div class="ctrls"><span id="thGroups" style="display:flex;gap:6px;flex-wrap:wrap"></span>
        <span class="srcbadge" id="thCap" style="margin-left:auto"></span></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto"><table id="thTbl"></table></div></div>
      <div class="panel" id="thDetail" style="display:none">
        <h2 id="thTitle"></h2><p class="cap" id="thThesis"></p>
        <div id="thTiles" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:12px"></div>
        <div style="height:300px;position:relative"><canvas id="thChart"></canvas></div>
        <div style="overflow:auto;margin-top:12px"><table id="thStocks"></table></div>
        <p class="note" id="thNote"></p>
      </div>
      <div class="panel"><h2>How to read it</h2><p class="cap">Basket returns are the equal-weighted average of the constituents, in each stock's local currency. "Since added" runs from the close on the date the theme first surfaced. Short baskets are shown from the short side, so a positive number means the short worked. "Above 50d" is the share of names trading above their 50-day average. Constituents come from publicly reported research and broker notes; full proprietary lists are not reproduced. Not investment advice.</p></div>`;
  }

  function groups() {
    const gs = [...new Set(D.themes.map(t => t.group))];
    $("thGroups").innerHTML = ["all", ...gs].map(g => `<span class="chip ${g === grp ? "on" : ""}" data-g="${esc(g)}">${g === "all" ? "All" : esc(g)}</span>`).join("");
    $("thGroups").querySelectorAll("[data-g]").forEach(c => c.onclick = () => { grp = c.dataset.g; groups(); table(); });
  }

  function sorter(s, get) {
    return (a, b) => { const va = get(a, s.k), vb = get(b, s.k);
      if (typeof va === "string" || typeof vb === "string") return s.dir * String(va ?? "").localeCompare(String(vb ?? ""));
      return s.dir * ((ok(va) ? va : -1e9) - (ok(vb) ? vb : -1e9)); };
  }
  const arrow = (s, k) => s.k === k ? (s.dir < 0 ? " ▼" : " ▲") : "";

  function table() {
    const rows = D.themes.filter(t => grp === "all" || t.group === grp);
    const get = (t, k) => k === "name" ? t.name : k === "above50" ? t.above50 : k === "rel" ? (ok(t.agg.since) && ok(t.spySince) ? t.agg.since - t.spySince : null) : t.agg[k];
    rows.sort(sorter(tSort, get));
    const th = (k, l) => `<th data-k="${k}" style="cursor:pointer">${l}${arrow(tSort, k)}</th>`;
    let h = `<thead><tr>${th("name", "Theme")}<th>Names</th><th>Added</th>${th("since", "Since added")}${th("rel", "vs SPY")}${COLS.map(([k, l]) => th(k, l)).join("")}${th("above50", "Above 50d")}</tr></thead><tbody>`;
    rows.forEach(t => {
      const rel = ok(t.agg.since) && ok(t.spySince) ? t.agg.since - t.spySince : null;
      h += `<tr data-id="${esc(t.id)}" style="cursor:pointer;${sel === t.id ? "background:var(--panel-2)" : ""}">
        <td style="text-align:left;white-space:normal;font-family:var(--ui)"><b>${esc(t.name)}</b>${t.side === "short" ? ` <span class="tag2 p">short</span>` : ""}<div class="flat" style="font-size:10px">${esc(t.group)} · ${esc(t.source)}</div></td>
        <td class="flat">${t.rows.length}</td><td class="flat">${t.added || "—"}</td><td>${pc(t.agg.since)}</td><td>${pc(rel)}</td>
        ${COLS.map(([k]) => `<td>${pc(t.agg[k])}</td>`).join("")}<td class="flat">${ok(t.above50) ? Math.round(t.above50 * 100) + "%" : "—"}</td></tr>`;
    });
    $("thTbl").innerHTML = h + "</tbody>";
    $("thTbl").querySelectorAll("th[data-k]").forEach(x => x.onclick = () => { const k = x.dataset.k; if (tSort.k === k) tSort.dir *= -1; else { tSort.k = k; tSort.dir = k === "name" ? 1 : -1; } table(); });
    $("thTbl").querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => { sel = tr.dataset.id; table(); detail(); });
  }

  function detail() {
    const t = D.themes.find(x => x.id === sel); if (!t) return;
    $("thDetail").style.display = "";
    $("thTitle").textContent = t.name + (t.side === "short" ? " (short basket)" : "");
    $("thThesis").textContent = `${t.thesis} Source: ${t.source}.`;
    const rel = ok(t.agg.since) && ok(t.spySince) ? t.agg.since - t.spySince : null;
    const tile = (l, v) => `<div class="panel" style="margin:0;padding:10px"><div class="flat" style="font-size:10px">${l}</div><div style="font-size:18px">${v}</div></div>`;
    $("thTiles").innerHTML = tile("Since added", pc(t.agg.since)) + tile("SPY since added", pc(t.spySince)) + tile("Excess vs SPY", pc(rel)) + tile("1 month", pc(t.agg.m1)) + tile("Above 50-day", ok(t.above50) ? Math.round(t.above50 * 100) + "%" : "—");
    if (chart) { chart.destroy(); chart = null; }
    if (t.series) {
      chart = new Chart($("thChart"), { type: "line",
        data: { labels: t.series.d, datasets: [
          { label: "Basket (equal weight)", data: t.series.v, borderColor: "#D2A93F", borderWidth: 2, pointRadius: 0, tension: .1 },
          { label: "SPY", data: t.series.spy, borderColor: "#5F7169", borderWidth: 1.5, pointRadius: 0, borderDash: [4, 3], tension: .1 }] },
        options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
          plugins: { legend: { labels: { color: "#9FB0A8" } }, title: { display: true, text: `Rebased to 100 on ${t.indexStart}`, color: "#9FB0A8" } },
          scales: { x: { ticks: { color: "#5F7169", maxTicksLimit: 8 }, grid: { color: "rgba(255,255,255,.05)" } },
                    y: { ticks: { color: "#5F7169" }, grid: { color: "rgba(255,255,255,.05)" } } } } });
    }
    stocks(t);
  }

  function stocks(t) {
    const rows = [...t.rows];
    rows.sort(sorter(sSort, (r, k) => r[k]));
    const th = (k, l) => `<th data-k="${k}" style="cursor:pointer">${l}${arrow(sSort, k)}</th>`;
    let h = `<thead><tr>${th("t", "Ticker")}${th("px", "Last")}${th("since", "Since added")}${COLS.map(([k, l]) => th(k, l)).join("")}${th("h52", "vs 52w high")}${th("rsi", "RSI")}<th>50d / 200d</th></tr></thead><tbody>`;
    rows.forEach(r => {
      if (r.missing) { h += `<tr><td><b>${esc(r.t)}</b></td><td colspan="12" class="flat">no price data this run</td></tr>`; return; }
      const tr = (b) => b == null ? "—" : b ? `<span class="pos">▲</span>` : `<span class="neg">▼</span>`;
      h += `<tr data-t="${esc(r.t)}" style="cursor:pointer"><td><b>${esc(r.t)}</b></td><td>${r.px ?? "—"}</td><td>${pc(r.since)}</td>${COLS.map(([k]) => `<td>${pc(r[k])}</td>`).join("")}
        <td>${pc(r.h52)}</td><td class="${r.rsi > 70 ? "neg" : r.rsi < 30 ? "pos" : "flat"}">${r.rsi ?? "—"}</td><td>${tr(r.a50)} ${tr(r.a200)}</td></tr>`;
    });
    $("thStocks").innerHTML = h + "</tbody>";
    $("thNote").textContent = `Prices to ${D.asOf} close (local currency). Click a ticker to open its chart.`;
    $("thStocks").querySelectorAll("th[data-k]").forEach(x => x.onclick = () => { const k = x.dataset.k; if (sSort.k === k) sSort.dir *= -1; else { sSort.k = k; sSort.dir = k === "t" ? 1 : -1; } stocks(t); });
    $("thStocks").querySelectorAll("tbody tr[data-t]").forEach(tr => tr.onclick = () => window.BMR_OPEN("chart", tr.dataset.t));
  }

  async function show() {
    if (!built) { shell(); built = true; }
    if (!D) {
      try { const r = await fetch("data/themes.json", { cache: "no-cache" }); if (!r.ok) throw 0; D = await r.json(); }
      catch (e) { $("thTbl").innerHTML = `<tbody><tr><td class="flat" style="padding:16px">Themes not built yet — they are produced by the weekday research run.</td></tr></tbody>`; return; }
      groups();
      const b = D.bench && D.bench.SPY;
      $("thCap").innerHTML = `${D.themes.length} themes · prices to ${D.asOf}${b ? ` · SPY 1M ${pc(b.m1)}` : ""}`;
      sel = sel || (D.themes[0] && D.themes[0].id);
    }
    table(); detail();
  }
  return { show };
})();
