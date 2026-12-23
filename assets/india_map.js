/* India market view: heat map of the 250 largest NSE companies, sector and theme moves, strength lines against the Nifty 50
   and rotation. Data: data/india/map.json (india_market.py). Tile layout and colours are shared with the US Market tab (assets/market.js). */
"use strict";
const INDMAP = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const pcs = (v, d = 1) => !ok(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v * 100).toFixed(d)}%`;
  const pc = (v, d = 1) => `<span class="${!ok(v) || !v ? "flat" : v > 0 ? "pos" : "neg"}">${pcs(v, d)}</span>`;
  const col = (v, k) => MKT.col(v, k), heat = (v, k) => !ok(v) ? `<span class="flat">—</span>` : `<span class="hc" style="background:${col(v, k)}">${pcs(v)}</span>`;
  const day = s => new Date(s + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const PER = [["d1", "1 day"], ["w1", "1 week"], ["m1", "1 month"], ["m3", "3 months"], ["ytd", "This year"], ["y1", "1 year"]];
  const TAG = { Leading: "g", Improving: "b", Weakening: "y", Lagging: "r" };
  let D = null, S = [], per = "d1", zoom = null, kind = "sectors", span = 26, pick = null, rk = "sectors", lineC = null, rotC = null, onPick = null, rz = null;

  const CSS = `
  #inMap .hd{display:flex;align-items:flex-start;gap:10px 14px;flex-wrap:wrap;margin-bottom:10px}#inMap .hd>div:first-child{flex:1;min-width:240px}
  #inMap .kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:0 0 14px}#inMap .kp>div{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
  #inMap .kp span{display:block;font-size:12px;color:var(--muted)}#inMap .kp b{display:block;font:650 20px var(--mono);margin-top:3px}#inMap .kp small{font:12px var(--mono);color:var(--muted)}
  #inMap .sw{display:inline-flex;flex-wrap:wrap;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--panel-2)}
  #inMap .sw button{background:none;border:0;border-right:1px solid var(--line);color:var(--muted);font:600 12.5px var(--ui);padding:8px 11px;cursor:pointer}#inMap .sw button:last-child{border-right:0}#inMap .sw button[aria-pressed=true]{background:var(--brand);color:#04140C}
  #inMap .ch{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}#inMap .ch button{background:var(--panel-2);border:1px solid var(--line);border-radius:14px;color:var(--muted);font:500 12px var(--ui);padding:5px 10px;cursor:pointer}#inMap .ch button[aria-pressed=true]{color:var(--txt);border-color:var(--brand)}
  #inMap .ch i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
  #inMap .tm{position:relative;width:100%;height:600px;background:#0a100d;border-radius:8px;overflow:hidden;user-select:none}
  #inMap .sx{position:absolute;box-sizing:border-box;border:1px solid #0a100d}#inMap .sh{position:absolute;left:0;right:0;top:0;height:18px;padding:2px 5px;font:650 11px var(--ui);color:#cfd8d3;background:#141d19;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:zoom-in;border:0;text-align:left;width:100%}
  #inMap .tl{position:absolute;box-sizing:border-box;border:1px solid #0a100d;display:flex;flex-direction:column;align-items:center;justify-content:center;overflow:hidden;color:#fff;cursor:pointer;line-height:1.1;text-shadow:0 1px 1px rgba(0,0,0,.35)}
  #inMap .tl:hover{outline:2px solid #f3f3f3;outline-offset:-2px;z-index:2}#inMap .tl.hl{outline:3px solid var(--gold);outline-offset:-3px;z-index:3}#inMap .tl b{font-weight:700;font-family:var(--ui)}#inMap .tl span{font-family:var(--mono)}
  #inMap .lg{display:flex;font:11px var(--mono)}#inMap .lg i{display:block;min-width:34px;height:18px;line-height:18px;text-align:center;color:#fff;font-style:normal}
  #inMap .hc{display:inline-block;min-width:52px;padding:3px 6px;border-radius:4px;text-align:right;color:#fff}#inMap .tg{font:650 11px var(--ui);padding:2px 7px;border-radius:4px}
  #inMap .tg.g{background:rgba(52,194,137,.14);color:var(--up)}#inMap .tg.r{background:rgba(224,106,80,.14);color:var(--down)}#inMap .tg.y{background:rgba(210,169,63,.15);color:var(--gold)}#inMap .tg.b{background:rgba(90,169,230,.14);color:var(--blue)}
  #inMap td b{font-family:var(--ui)}#inMap .g3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}#inMap .g3 td{padding:6px}#inMap .g3 .nm{max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #inMap .cx{position:relative;height:420px}#inMap .find{width:130px;max-width:130px;margin:0;padding:8px 10px;font-size:13px}
  #inTip{position:fixed;z-index:90;pointer-events:none;background:#0c1410;border:1px solid var(--line);border-radius:9px;padding:9px 11px;font-size:12.5px;max-width:320px;box-shadow:0 12px 30px rgba(0,0,0,.55);display:none}#inTip dl{grid-template-columns:auto auto;margin-top:6px}
  @media(max-width:900px){#inMap .g3{grid-template-columns:minmax(0,1fr)}}@media(max-width:760px){#inMap .tm{height:520px}#inMap .cx{height:360px}#inMap .sw button{padding:8px 9px}}`;

  const line = (v, w = 110, h = 26) => { if (!v || v.length < 5) return ""; const a = Math.min(...v, 100), z = Math.max(...v, 100), y = x => (h - 2 - (x - a) / ((z - a) || 1) * (h - 4)).toFixed(1), up = v[v.length - 1] >= 100;
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><line x1="0" x2="${w}" y1="${y(100)}" y2="${y(100)}" stroke="var(--line)" stroke-dasharray="2 3"/><polyline fill="none" stroke="${up ? "var(--up)" : "var(--down)"}" stroke-width="1.6" points="${v.map((q, i) => `${(i / (v.length - 1) * (w - 2) + 1).toFixed(1)},${y(q)}`).join(" ")}"/></svg>`; };
  const seg = (id, items, cur) => `<div class="sw" id="${id}">${items.map(([k, l]) => `<button type="button" data-k="${k}" aria-pressed="${String(k) === String(cur)}">${l}</button>`).join("")}</div>`;
  const wire = (id, f) => { $(id).onclick = e => { const b = e.target.closest("button"); if (!b) return; $(id).querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b)); f(b.dataset.k); }; };

  function shell(el) {
    if (!$("inMapCss")) { const s = document.createElement("style"); s.id = "inMapCss"; s.textContent = CSS; document.head.appendChild(s); }
    const N = D.nifty, b = D.br, bs = [...D.sectors].sort((a, z) => z.r.d1 - a.r.d1), st = [...D.sectors].sort((a, z) => z.rs3 - a.rs3);
    el.innerHTML = `<div id="inMap"><div class="kp">
      <div><span>Nifty 50</span><b>${(+N.px).toLocaleString("en-IN")}</b><small>${pc(N.d1, 2)} on the day, ${pc(N.m1)} in a month</small></div>
      <div><span>Rose / fell</span><b><span class="pos" style="display:inline;font-size:20px">${b.up}</span> / <span class="neg" style="display:inline;font-size:20px">${b.dn}</span></b><small>of the ${b.n} largest</small></div>
      <div><span>Above 50-day average</span><b>${Math.round(b.a50 * 100)}%</b><small>${Math.round(b.a50w * 100)}% a week earlier</small></div>
      <div><span>Above 200-day average</span><b>${Math.round(b.a200 * 100)}%</b><small>Nifty ${pcs(N.d200)} against its own</small></div>
      <div><span>New 12-month highs / lows</span><b>${b.nh} / ${b.nl}</b><small>${ok(D.vix) ? `India VIX ${D.vix}` : ""}</small></div></div>
    <div class="panel"><div class="hd"><div><h2>Heat map, ${day(D.asof)}</h2><p class="cap" style="margin:0">${esc(bs[0].s)} led (${pcs(bs[0].r.d1)}) and ${esc(bs[bs.length - 1].s)} was weakest (${pcs(bs[bs.length - 1].r.d1)}) on the day. Tile size is market value; colour is the price change. Click a sector name to zoom, or a tile to look the company up.</p></div>
      <input class="find" id="inFind" type="search" placeholder="Find ticker" aria-label="Find a ticker on the map">${seg("inPer", PER, per)}</div>
      <div class="hd" style="margin-bottom:8px"><div class="ch" id="inZoom" style="margin:0"></div><div class="lg" id="inLg"></div></div><div class="tm" id="inTm"></div></div>
    <div class="panel"><h2>Sector moves and strength</h2><p class="cap">Ranked by strength against the Nifty 50: three- and six-month lead, trend of the strength line, and how many members are above their 50-day average. In the strength line, rising means beating the Nifty; the dotted line is level with it a year ago. Click a row to zoom the map.</p><div class="scr" id="inSecT"></div></div>
    <div class="panel"><div class="hd"><div><h2>Relative strength lines</h2><p class="cap" style="margin:0">Each line is the group divided by the Nifty 50, set to 100 at the left edge. The strongest and weakest are coloured; click a name to show or hide it. ${esc(st[0].s)}, ${esc(st[1].s)} and ${esc(st[2].s)} have the biggest three-month lead.</p></div>${seg("inKind", [["sectors", "Sectors"], ["themes", "Themes"]], kind)}${seg("inSpan", [[13, "3 months"], [26, "6 months"], [52, "1 year"]], span)}</div><div class="cx"><canvas id="inLine" role="img" aria-label="Relative strength lines against the Nifty 50"></canvas></div><div class="ch" id="inPick" style="margin:12px 0 0"></div></div>
    <div class="panel"><h2>Themes</h2><p class="cap">Equal-weight baskets, ranked by their one- and three-month lead over the Nifty 50. The three names shown rose most in a month.</p><div class="scr" id="inThT"></div></div>
    <div class="panel"><div class="hd"><div><h2>Rotation against the Nifty 50</h2><p class="cap" style="margin:0">Right means stronger than its own recent norm, up means getting stronger. Tails cover six weeks and usually turn clockwise.</p></div>${seg("inRk", [["sectors", "Sectors"], ["themes", "Themes"]], rk)}</div><div class="cx" style="height:440px"><canvas id="inRot" role="img" aria-label="Rotation chart against the Nifty 50"></canvas></div></div>
    <div class="g3" id="inMv"></div></div>`;
    if (!$("inTip")) { const t = document.createElement("div"); t.id = "inTip"; $("tab-india").appendChild(t); }
    wire("inPer", k => { per = k; map(); movers(); });
    wire("inKind", k => { kind = k; pick = null; lines(); });
    wire("inSpan", k => { span = +k; pick = null; lines(); });
    wire("inRk", k => { rk = k; rotation(); });
    $("inFind").oninput = e => { const q = e.target.value.trim().toUpperCase(); $("inTm").querySelectorAll(".tl").forEach(t => t.classList.toggle("hl", !!q && t.dataset.t.startsWith(q))); };
  }

  function map() {
    const box = $("inTm"), W = box ? box.clientWidth : 0, H = box ? box.clientHeight : 0;
    if (!W) return;
    const names = Object.fromEntries(D.sectors.map(s => [s.g, s])), G = {}, small = W < 600;
    S.filter(s => !zoom || s.g === zoom).forEach(s => (G[s.g] = G[s.g] || []).push(s));
    const tile = z => { const s = z.item.s, v = s[per], fs = Math.max(8, Math.min(small ? 18 : 26, Math.sqrt(z.w * z.h) / 4.4, z.w / (s.t.length * .7))), lab = Math.min(z.w, z.h) >= 15 && z.w >= 26;
      return `<div class="tl" data-t="${esc(s.t)}" style="left:${z.x.toFixed(1)}px;top:${z.y.toFixed(1)}px;width:${z.w.toFixed(1)}px;height:${z.h.toFixed(1)}px;background:${col(v, per)}">${lab ? `<b style="font-size:${fs.toFixed(1)}px">${esc(s.t)}</b>${z.h >= fs * 2.4 && z.w >= 36 ? `<span style="font-size:${Math.max(9, fs * .62).toFixed(1)}px">${pcs(v)}</span>` : ""}` : ""}</div>`; };
    const sum = a => a.reduce((x, y) => x + y.mc, 0), items = a => a.sort((x, y) => y.mc - x.mc).map(s => ({ v: s.mc, s }));
    box.innerHTML = MKT.squarify(Object.entries(G).map(([g, a]) => ({ g, a, v: sum(a) })).sort((x, y) => y.v - x.v), 0, 0, W, H).map(z => {
      const g = z.item.g, h = z.h > 40 && z.w > 40 ? 18 : 0, n = names[g]; let inner;
      if (zoom) {                                                  // zoomed: group by industry
        const I = {}; z.item.a.forEach(s => (I[s.i] = I[s.i] || []).push(s));
        inner = MKT.squarify(Object.entries(I).map(([i, a]) => ({ i, a, v: sum(a) })).sort((x, y) => y.v - x.v), 0, h, z.w - 2, z.h - h - 2).map(k => { const t = k.h > 44 && k.w > 70 ? 14 : 0;
          return `<div style="position:absolute;left:${k.x}px;top:${k.y}px;width:${k.w}px;height:${k.h}px;box-sizing:border-box;border:1px solid #0a100d">${t ? `<div style="height:14px;font:11px/14px var(--ui);padding:0 4px;color:#9fb0a7;background:#101814;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(k.item.i)}</div>` : ""}${MKT.squarify(items(k.item.a), 0, t, k.w - 2, k.h - t - 2).map(tile).join("")}</div>`; }).join("");
      } else inner = MKT.squarify(items(z.item.a), 0, h, z.w - 2, z.h - h - 2).map(tile).join("");
      return `<div class="sx" style="left:${z.x}px;top:${z.y}px;width:${z.w}px;height:${z.h}px">${h ? `<button type="button" class="sh" data-g="${esc(g)}">${esc(n ? n.s : g)} <span style="font-family:var(--mono);color:${n && n.r[per] >= 0 ? "var(--up)" : "var(--down)"}">${n ? pcs(n.r[per]) : ""}</span></button>` : ""}${inner}</div>`; }).join("");
    const by = Object.fromEntries(S.map(s => [s.t, s])), tip = $("inTip"), go = g => { zoom = zoom === g || !g ? null : g; map(); };
    box.querySelectorAll(".sh").forEach(b => b.onclick = e => { e.stopPropagation(); go(b.dataset.g); });
    $("inZoom").innerHTML = `<button type="button" data-g="" aria-pressed="${!zoom}">All sectors</button>` + D.sectors.map(s => `<button type="button" data-g="${esc(s.g)}" aria-pressed="${zoom === s.g}">${esc(s.s)}</button>`).join("");
    $("inZoom").onclick = e => { const b = e.target.closest("button"); if (b) { zoom = b.dataset.g || null; map(); } };
    const sc = MKT.SCALE[per]; $("inLg").innerHTML = [-1, -2 / 3, -1 / 3, 0, 1 / 3, 2 / 3, 1].map(k => `<i style="background:${col(k * sc, per)}">${k ? pcs(k * sc, 0) : "0"}</i>`).join("");
    box.onclick = e => { const t = e.target.closest(".tl"); if (t) { tip.style.display = "none"; if (onPick) onPick(t.dataset.t); } };
    box.onmouseleave = () => tip.style.display = "none";
    box.onmousemove = e => { const t = e.target.closest(".tl"), s = t && by[t.dataset.t]; if (!s) { tip.style.display = "none"; return; }
      tip.innerHTML = `<b style="font-size:14px">${esc(s.t)}</b> ₹${(+s.px).toLocaleString("en-IN")}<div style="color:var(--muted)">${esc(s.n)} · ${esc(s.i)}</div><dl>${PER.map(([k, l]) => `<dt>${l}</dt><dd>${pc(s[k])}</dd>`).join("")}<dt>Market value</dt><dd>₹${(s.mc / 1e5).toFixed(2)} lakh cr</dd><dt>Stronger than</dt><dd>${ok(s.rs) ? Math.round(s.rs) + "% of the 250" : "—"}</dd><dt>From 12-month high</dt><dd>${pcs(s.dh, 0)}</dd></dl><div style="color:var(--muted);margin-top:4px">${s.fl & 1 ? "Above" : "Below"} its 50-day and ${s.fl & 2 ? "above" : "below"} its 200-day average</div>`;
      tip.style.display = "block"; tip.style.left = Math.max(4, Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 6)) + "px"; tip.style.top = Math.max(4, e.clientY + 14 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 14 : e.clientY + 14) + "px"; };
  }

  function tables() {
    const H = PER.map(([, l]) => `<th>${l}</th>`).join(""), tag = q => q ? `<span class="tg ${TAG[q]}">${q}</span>` : "—", lead = v => ok(v) ? `<span class="${v > 0 ? "pos" : "neg"}">${v > 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)} pts</span>` : "—";
    $("inSecT").innerHTML = `<table><thead><tr><th>Sector</th>${H}<th>Lead over Nifty, 3 months</th><th>Strength line, 1 year</th><th>Above 50-day</th><th>Position</th></tr></thead><tbody>${D.sectors.map((s, i) => `<tr class="row" data-g="${esc(s.g)}"><td><b>${i + 1}. ${esc(s.s)}</b><div class="nm">${s.n} companies, ${Math.round(s.w * 100)}% of value</div></td>${PER.map(([k]) => `<td>${heat(s.r[k], k)}</td>`).join("")}<td>${lead(s.rs3)}</td><td>${line(s.rs)}</td><td>${Math.round(s.a50 * 100)}%</td><td>${tag(s.q)}</td></tr>`).join("")}<tr><td><b>Nifty 50</b></td>${PER.map(([k]) => `<td>${pc(D.nifty[k])}</td>`).join("")}<td colspan="4"></td></tr></tbody></table>`;
    $("inSecT").querySelectorAll("tr.row").forEach(t => t.onclick = () => { zoom = t.dataset.g; map(); $("inTm").scrollIntoView({ behavior: "smooth", block: "center" }); });
    $("inThT").innerHTML = `<table><thead><tr><th>Theme</th>${H}<th>Lead over Nifty, 1 month</th><th>3 months</th><th>Strength line, 1 year</th><th>Above 50-day</th><th>Position</th></tr></thead><tbody>${D.themes.map(t => `<tr><td><b>${esc(t.s)}</b><div class="nm">${t.n} names: ${t.t.slice(0, 3).map(esc).join(", ")}</div></td>${PER.map(([k]) => `<td>${heat(t.r[k], k)}</td>`).join("")}<td>${lead(t.rs1)}</td><td>${lead(t.rs3)}</td><td>${line(t.rs)}</td><td>${Math.round(t.a50 * 100)}%</td><td>${tag(t.q)}</td></tr>`).join("")}</tbody></table>`;
  }

  // end labels, pushed apart so they never overlap
  const ends = { id: "inEnds", afterDatasetsDraw(ch) { const { ctx, chartArea: a } = ch, L = [];
    ch.data.datasets.forEach((d, i) => { if (!d.tagged) return; const m = ch.getDatasetMeta(i), p = m.data[m.data.length - 1]; if (p) L.push({ y: p.y, t: d.label, c: d.borderColor }); });
    L.sort((x, y) => x.y - y.y); for (let i = 1; i < L.length; i++) L[i].y = Math.max(L[i].y, L[i - 1].y + 14); const o = L.length ? L[L.length - 1].y - a.bottom + 4 : 0; if (o > 0) L.forEach(l => l.y -= o); for (let i = L.length - 2; i >= 0; i--) L[i].y = Math.min(L[i].y, L[i + 1].y - 14);
    ctx.save(); ctx.font = "600 12px Inter,system-ui,sans-serif"; ctx.textBaseline = "middle"; L.forEach(l => { ctx.fillStyle = l.c; ctx.fillText(l.t, a.right + 8, l.y); }); ctx.restore(); } };
  function lines() {
    const A = D[kind], G = A.map(x => { const v = x.rs.slice(-(span + 1)); return { s: x.s, v: v.map(y => y / v[0] * 100) }; }).sort((x, y) => y.v[y.v.length - 1] - x.v[x.v.length - 1]), n = innerWidth < 760 ? 2 : 3;
    if (!pick) pick = new Set([...G.slice(0, n), ...G.slice(-n)].map(x => x.s));
    const up = ["#34C289", "#4FC3C8", "#B7D35A", "#6FD3A0"], dn = ["#E06A50", "#F09A3E", "#E58FB8", "#FF7F6B"], more = ["#5AA9E6", "#D2A93F", "#8C7BE0", "#9AA7FF", "#C9C9C9", "#F2D16B"]; let u = 0, d = 0, m = 0; const C = {};
    G.forEach((x, i) => { if (pick.has(x.s)) C[x.s] = i < 4 ? up[u++] : i >= G.length - 4 ? dn[d++] : more[m++ % 6]; });
    $("inPick").innerHTML = G.map(x => `<button type="button" data-s="${esc(x.s)}" aria-pressed="${pick.has(x.s)}"><i style="background:${C[x.s] || "var(--line)"}"></i>${esc(x.s)} ${x.v[x.v.length - 1].toFixed(0)}</button>`).join("");
    $("inPick").onclick = e => { const b = e.target.closest("button"); if (b) { pick.has(b.dataset.s) ? pick.delete(b.dataset.s) : pick.add(b.dataset.s); lines(); } };
    if (typeof Chart === "undefined") return;
    if (lineC) lineC.destroy();
    const w = D.weeks.slice(-(span + 1)), pad = innerWidth < 760 ? 118 : 190;
    lineC = new Chart($("inLine"), { type: "line", plugins: [ends], data: { labels: w, datasets: [...G].sort((x, y) => pick.has(x.s) - pick.has(y.s)).map(x => ({ label: x.s, data: x.v, tagged: pick.has(x.s), borderColor: C[x.s] || "rgba(138,154,146,.28)", borderWidth: C[x.s] ? 2.2 : 1, pointRadius: 0, pointHitRadius: 6, tension: .15 })) },
      options: { responsive: true, maintainAspectRatio: false, animation: false, layout: { padding: { right: pad } }, interaction: { mode: "nearest", intersect: false }, plugins: { legend: { display: false }, tooltip: { callbacks: { title: t => "Week to " + day(t[0].label), label: t => `${t.dataset.label}: ${t.parsed.y.toFixed(1)}` } } },
        scales: { x: { ticks: { color: "#8A9A92", maxTicksLimit: 7, maxRotation: 0, callback: function (i) { return new Date(this.getLabelForValue(i) + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }); } }, grid: { display: false } }, y: { title: { display: true, text: "Nifty 50 = 100", color: "#8A9A92" }, ticks: { color: "#8A9A92" }, grid: { color: c => c.tick.value === 100 ? "rgba(231,237,233,.45)" : "rgba(34,48,42,.6)" } } } } });
  }

  function rotation() {
    if (typeof Chart === "undefined") return;
    const A = D[rk].filter(x => x.tail.length > 1); let mx = 1.5; A.forEach(x => x.tail.forEach(p => mx = Math.max(mx, Math.abs(p[1] - 100), Math.abs(p[2] - 100)))); mx = Math.ceil(mx * 2.24) / 2;
    const quad = { id: "inQuad", beforeDraw(ch) { const { ctx, chartArea: a, scales: { x, y } } = ch, cx = x.getPixelForValue(100), cy = y.getPixelForValue(100); ctx.save(); ctx.font = "600 12px Inter,system-ui,sans-serif";
        [[cx, a.top, a.right - cx, cy - a.top, "52,194,137", "Leading", a.right - 8, a.top + 16, "right"], [a.left, a.top, cx - a.left, cy - a.top, "90,169,230", "Improving", a.left + 8, a.top + 16, "left"], [a.left, cy, cx - a.left, a.bottom - cy, "224,106,80", "Lagging", a.left + 8, a.bottom - 10, "left"], [cx, cy, a.right - cx, a.bottom - cy, "210,169,63", "Weakening", a.right - 8, a.bottom - 10, "right"]].forEach(([l, t, w, h, c, n, tx, ty, al]) => { ctx.fillStyle = `rgba(${c},.07)`; ctx.fillRect(l, t, w, h); ctx.fillStyle = `rgba(${c},.8)`; ctx.textAlign = al; ctx.fillText(n, tx, ty); }); ctx.restore(); },
      afterDatasetsDraw(ch) { const { ctx, chartArea: a } = ch, P = []; ctx.save(); ctx.font = "600 11.5px Inter,system-ui,sans-serif"; ctx.textBaseline = "middle";
        ch.data.datasets.forEach((d, i) => { const m = ch.getDatasetMeta(i).data, p = m[m.length - 1]; if (!p) return; const w = ctx.measureText(d.label).width, L = p.x + w + 12 > a.right, x0 = L ? p.x - 8 - w : p.x + 8; if (P.some(b => x0 < b[0] + b[2] + 4 && x0 + w + 4 > b[0] && Math.abs(p.y - b[1]) < 13)) return; P.push([x0, p.y, w]); ctx.fillStyle = d.backgroundColor; ctx.textAlign = "left"; ctx.fillText(d.label, x0, p.y); }); ctx.restore(); } };
    if (rotC) rotC.destroy();
    rotC = new Chart($("inRot"), { type: "scatter", plugins: [quad], data: { datasets: A.map((x, i) => { const c = MKT.PAL[i % MKT.PAL.length], n = x.tail.length; return { label: x.s, data: x.tail.map(p => ({ x: p[1], y: p[2], d: p[0] })), showLine: true, borderColor: c + "88", backgroundColor: c, borderWidth: 1.4, tension: .2, pointRadius: x.tail.map((_, j) => j === n - 1 ? 5 : 1.5), pointBorderWidth: 0 }; }) },
      options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: t => `${t.dataset.label}, week to ${t.raw.d}` } } }, scales: { x: { min: 100 - mx, max: 100 + mx, title: { display: true, text: "Strength against its own norm", color: "#8A9A92" }, ticks: { color: "#5F7169" }, grid: { color: "rgba(34,48,42,.45)" } }, y: { min: 100 - mx, max: 100 + mx, title: { display: true, text: "Getting stronger", color: "#8A9A92" }, ticks: { color: "#5F7169" }, grid: { color: "rgba(34,48,42,.45)" } } } } });
  }

  function movers() {
    const l = PER.find(p => p[0] === per)[1].toLowerCase(), A = S.filter(s => ok(s[per])).sort((a, z) => z[per] - a[per]), R = S.filter(s => s.rs >= 90 && (s.fl & 3) === 3).sort((a, z) => z.rs - a.rs).slice(0, 10);
    const T = (h, c, L, v) => `<div class="panel"><h2>${h}</h2><p class="cap">${c}</p><table><tbody>${L.map(s => `<tr class="row" data-t="${esc(s.t)}"><td><b>${esc(s.t)}</b><div class="nm">${esc(s.n)}</div></td><td>₹${(+s.px).toLocaleString("en-IN", { maximumFractionDigits: s.px < 1000 ? 1 : 0 })}</td><td>${v(s)}</td></tr>`).join("")}</tbody></table></div>`;
    $("inMv").innerHTML = T("Top gainers", `Among the 250 largest, ${l}`, A.slice(0, 10), s => heat(s[per], per)) + T("Top losers", `Among the 250 largest, ${l}`, A.slice(-10).reverse(), s => heat(s[per], per)) + T("Strongest stocks", "Stronger than 90% of the 250 over a year, and above both averages", R, s => `${Math.round(s.rs)}%`);
    $("inMv").querySelectorAll("tr.row").forEach(t => t.onclick = () => onPick && onPick(t.dataset.t));
  }

  async function mount(el, f) {
    onPick = f;
    if (!D) {
      try { const z = await fetch("data/india/map.json", { cache: "no-cache" }); if (!z.ok) throw 0; D = await z.json(); } catch (e) { el.innerHTML = `<div class="panel"><h2>Market view</h2><p class="cap">The market data has not been built yet. It updates after each NSE close.</p></div>`; return; }
      const ix = Object.fromEntries(D.cols.map((c, i) => [c, i]));
      S = D.stocks.map(z => ({ ...Object.fromEntries(D.cols.map(c => [c, z[ix[c]]])), g: D.secs[z[ix.sec]], i: D.inds[z[ix.ind]] }));
      addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => $("inTm") && $("inTm").clientWidth && map(), 150); });
    }
    if (!$("inMap")) { shell(el); tables(); }
    requestAnimationFrame(() => { map(); movers(); lines(); rotation(); });
  }
  return { mount };
})();
