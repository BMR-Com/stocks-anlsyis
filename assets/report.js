/* Stock report view for the Financials tab: scorecard, plain-language takeaways, "how it makes money" flow,
   intrinsic value with reverse DCF and scenarios, revenue by region with country risk, customer and supplier
   concentration, and visual key-metric cards. Data: data/sec/rep/<T>.json (built in GitHub Actions). */
"use strict";
const REPORT = (() => {
  let H = null;
  const ord = n => n + ((n % 100 >= 11 && n % 100 <= 13) ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th"));
  const C = { green: "#34C289", red: "#E06A50", gold: "#D2A93F", blue: "#5AA9E6", violet: "#8C7BE0", grey: "#8A9A92", teal: "#2FBFA8", pink: "#E37BB5", orange: "#F0974A", txt: "#E7EDE9", muted: "#8A9A92", faint: "#5F7169", line: "#22302A", bg: "#0F1713" };
  const SEG_COL = ["#5AA9E6", "#8C7BE0", "#2FBFA8", "#F0974A", "#E37BB5", "#D2A93F", "#7FB2FF", "#9BD46A", "#C58BFF", "#FF8F8F", "#6FD3E0", "#B9A38A"];
  const TONE = { good: C.green, bad: C.red, neutral: C.blue };
  const P = {
    growth: "M3 17l6-6 4 4 8-8M14 7h7v7", mix: "M12 3a9 9 0 109 9h-9zM15 2.5a9 9 0 016.5 6.5H15z", margin: "M19 5L5 19M6.5 9a2.5 2.5 0 100-5 2.5 2.5 0 000 5zM17.5 20a2.5 2.5 0 100-5 2.5 2.5 0 000 5z",
    globe: "M12 21a9 9 0 100-18 9 9 0 000 18zM3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z",
    customers: "M9 11a3 3 0 100-6 3 3 0 000 6zM3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5M17 10.5a2.5 2.5 0 100-5M18 14.5c2 .5 3.5 2.2 3.5 4.5",
    supply: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10", moat: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
    flag: "M5 21V4M5 4h12l-2.5 4L17 12H5", value: "M3 12l9-9h8v8l-9 9zM16 9a1.5 1.5 0 100-3 1.5 1.5 0 000 3z", health: "M3 12h4l2-5 3 10 2-5h7",
    accounting: "M6 3h9l4 4v14H6zM9 12h7M9 16h7M9 8h4", returns: "M12 2v20M17 6H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6", check: "M5 12l5 5L20 7", cross: "M6 6l12 12M18 6L6 18",
    warn: "M12 3l10 18H2zM12 10v5M12 18v.5"
  };
  const icon = (k, color = C.blue, s = 18, w = 1.9) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" style="flex:none">${(P[k] || P.flag).split(/(?=M)/).map(d => `<path d="${d}"/>`).join("")}</svg>`;
  const scoreCol = s => s == null ? C.grey : s >= 70 ? C.green : s >= 45 ? C.gold : C.red;
  function ring(score, label, ic, size = 64) {
    const r = size / 2 - 6, L = 2 * Math.PI * r, f = score == null ? 0 : Math.max(0, Math.min(100, score)) / 100, col = scoreCol(score);
    return `<div style="display:flex;flex-direction:column;align-items:center;gap:6px;min-width:92px">
      <div style="position:relative;width:${size}px;height:${size}px">
        <svg width="${size}" height="${size}"><circle cx="${size / 2}" cy="${size / 2}" r="${r}" stroke="${C.line}" stroke-width="7" fill="none"/>
        <circle cx="${size / 2}" cy="${size / 2}" r="${r}" stroke="${col}" stroke-width="7" fill="none" stroke-linecap="round" stroke-dasharray="${(L * f).toFixed(1)} ${L.toFixed(1)}" transform="rotate(-90 ${size / 2} ${size / 2})"/></svg>
        <div style="position:absolute;inset:0;display:grid;place-items:center">${icon(ic, col, 22)}</div></div>
      <div style="font-size:11px;color:${C.muted};text-align:center;line-height:1.2">${label}</div>
      <div class="num" style="font-size:15px;font-weight:700;color:${col}">${score == null ? "—" : Math.round(score)}</div></div>`;
  }
  const dots = (n, col) => n == null ? "" : `<span style="letter-spacing:2px">${[1, 2, 3, 4, 5].map(i => `<span style="color:${i <= n ? col : C.line};font-size:15px">●</span>`).join("")}</span>`;
  const chip = (t, col) => `<span style="display:inline-block;padding:3px 10px;border-radius:12px;font-size:11.5px;font-weight:600;background:${col}22;color:${col};border:1px solid ${col}55;white-space:nowrap">${H.esc(t)}</span>`;
  const STAR_COL = { 5: C.green, 4: C.green, 3: C.gold, 2: C.red, 1: C.red };

  /* ---------- "How X makes money" flow, in the style of revenue-to-profit Sankey charts */
  function sankeyAEI(fl, cur, name, period) {
    if (!fl || !fl.rev) return null;
    const big = v => H.big(v, cur);
    const rev = fl.rev, segs = (fl.segs || []).filter(s => s.v > 0);
    const gp = fl.gp != null && fl.cogs != null && fl.gp > 0 ? fl.gp : null;
    const N = [], L = [];
    const add = o => { if (o.v > 0) { N.push(o); return o; } return null; };
    const link = (a, b, v, col) => { if (a && b && v > 0) L.push({ a, b, v, col }); };
    const hasSeg = segs.length >= 2;
    const c0 = hasSeg ? 1 : 0;
    const R = add({ id: "rev", lab: "Revenue", v: rev, col: c0, color: "#6C8CA8", sub: fl.rev_yoy != null ? `${H.sgnPct(fl.rev_yoy)} Y/Y` : "" });
    if (hasSeg) segs.forEach((s, i) => { const n = add({ id: "s" + i, lab: s.n, v: s.v, col: 0, color: SEG_COL[i % SEG_COL.length], sub: [s.yoy != null ? `${H.sgnPct(s.yoy)} Y/Y` : "", s.om != null ? `${H.pct(s.om, 0)} margin` : ""].filter(Boolean).join(" · ") }); link(n, R, s.v * rev / segs.reduce((a, b) => a + b.v, 0), n && n.color); });
    let top = R, topV = rev, col = c0 + 1;
    if (gp) {
      const G = add({ id: "gp", lab: "Gross profit", v: gp, col, color: C.green, sub: `${H.pct(gp / rev, 0)} margin`, pos: "top" });
      const K = add({ id: "cogs", lab: "Cost of revenue", v: fl.cogs, col, color: C.red, sub: `${H.pct(fl.cogs / rev, 0)} of revenue`, pos: "bot" });
      link(R, G, gp, C.green); link(R, K, fl.cogs, C.red); top = G; topV = gp; col++;
    }
    const opi = fl.opi;
    if (opi != null && opi > 0) {
      const O = add({ id: "opi", lab: "Operating profit", v: opi, col, color: C.green, sub: `${H.pct(opi / rev, 0)} margin`, pos: "top" });
      link(top, O, opi, C.green);
      let rest = topV - opi;
      [["rnd", "R&D", fl.rnd], ["sga", "SG&A", fl.sga]].forEach(([id, lab, v]) => { if (v > 0 && v <= rest * 1.01) { const n = add({ id, lab, v, col, color: C.red, sub: `${H.pct(v / rev, 0)} of revenue`, pos: "bot" }); link(top, n, v, C.red); rest -= v; } });
      if (rest > topV * 0.01) { const n = add({ id: "oox", lab: gp ? "Other operating costs" : "Operating expenses", v: rest, col, color: C.red, sub: `${H.pct(rest / rev, 0)} of revenue`, pos: "bot" }); link(top, n, rest, C.red); }
      if (fl.ni != null) {
        col++;
        const tax = fl.tax > 0 ? fl.tax : 0, other = fl.ni - (opi - tax);
        if (fl.ni > 0) {
          const NI = add({ id: "ni", lab: "Net profit", v: fl.ni, col, color: C.green, sub: `${H.pct(fl.ni / rev, 0)} margin${fl.ni_yoy != null ? " · " + H.sgnPct(fl.ni_yoy) + " Y/Y" : ""}`, pos: "top" });
          if (other >= 0) {
            link(O, NI, opi - tax, C.green);
            if (other > opi * 0.01) { const X = add({ id: "oi", lab: "Other income", v: other, col: col - 1, color: C.gold, sub: "interest & other", pos: "bot" }); link(X, NI, other, C.gold); }
          } else {
            link(O, NI, fl.ni, C.green);
            if (-other > opi * 0.005) { const X = add({ id: "io", lab: "Interest & other", v: -other, col, color: C.red, sub: "", pos: "bot" }); link(O, X, -other, C.red); }
          }
          if (tax > 0) { const T = add({ id: "tax", lab: "Tax", v: tax, col, color: C.red, sub: `${H.pct(tax / rev, 0)} of revenue`, pos: "bot" }); link(O, T, tax, C.red); }
        } else {
          add({ id: "nl", lab: "Net loss", v: -fl.ni, col, color: C.red, sub: "", pos: "top", free: true });
        }
      }
    } else if (opi != null) {
      const opx = topV - opi, k = topV / opx;
      [["rnd", "R&D", fl.rnd], ["sga", "SG&A", fl.sga]].forEach(([id, lab, v]) => { if (v > 0) { const n = add({ id, lab, v, col, color: C.red, sub: `${H.pct(v / rev, 0)} of revenue`, pos: "bot" }); link(top, n, v * k, C.red); } });
      const rest = opx - (fl.rnd || 0) - (fl.sga || 0);
      if (rest > topV * 0.01) { const n = add({ id: "oox", lab: "Other operating costs", v: rest, col, color: C.red, sub: "", pos: "bot" }); link(top, n, rest * k, C.red); }
      add({ id: "ol", lab: "Operating loss", v: -opi, col, color: C.red, sub: `${H.pct(-opi / rev, 0)} of revenue`, pos: "top", free: true });
    }
    // layout: each node reserves room for its label, profits stack at the top of a column and costs at the bottom
    const ncol = Math.max(...N.map(n => n.col)) + 1;
    const W = 1180, Ht = 640, top0 = 104, bot0 = 28, nodeW = 16, left = hasSeg ? 250 : 90, right = 230, LAB = 50, GAP = 8;
    const X = c => left + c * ((W - left - right) / Math.max(ncol - 1, 1));
    const avail = Ht - top0 - bot0;
    const byCol = Array.from({ length: ncol }, (_, c) => N.filter(n => n.col === c));
    const side = n => (n.col === 0 && hasSeg) || n.col === ncol - 1;
    N.forEach(n => n.side = side(n));
    let scale = Infinity;
    byCol.forEach(list => {
      const vals = list.reduce((a, n) => a + n.v, 0);
      const fixed = list.reduce((a, n) => a + (n.side ? 0 : LAB) + GAP, 0);
      if (vals > 0) scale = Math.min(scale, (avail - fixed - (list.filter(n => n.side).length) * 6) / vals);
    });
    scale = Math.max(scale, 1e-12);
    byCol.forEach(list => {
      const tops = list.filter(n => n.pos !== "bot"), bots = list.filter(n => n.pos === "bot");
      const blk = n => { n.h = Math.max(n.v * scale, 3); return n.side ? Math.max(n.h, LAB) : n.h + LAB; };
      const need = [...tops, ...bots].reduce((a, n) => a + blk(n) + GAP, -GAP);
      let spare = Math.max(avail - need, 0);
      const place = (arr, y) => { arr.forEach(n => { const bh = blk(n); n.x = X(n.col); n.y = n.side ? y + (bh - n.h) / 2 : (n.pos === "bot" ? y : y + LAB); n.o = 0; n.i = 0; y += bh + GAP; }); return y; };
      if (!bots.length) place(tops, top0 + (list.length === 1 && list[0].side ? spare / 2 : 0));
      else { const y = place(tops, top0); place(bots, y + Math.min(spare, 140)); }
    });
    let paths = "";
    L.forEach(l => {
      const h = Math.max(l.v * scale, 1), a = l.a, b = l.b, y0 = a.y + a.o, y1 = b.y + b.i; a.o += h; b.i += h;
      const x0 = a.x + nodeW, x1 = b.x, xm = (x0 + x1) / 2;
      paths += `<path d="M${x0},${y0}C${xm},${y0} ${xm},${y1} ${x1},${y1}L${x1},${y1 + h}C${xm},${y1 + h} ${xm},${y0 + h} ${x0},${y0 + h}Z" fill="${l.col}" fill-opacity=".42"/>`;
    });
    const T = (x, y, s, o = {}) => `<text x="${x}" y="${y}" fill="${o.fill || C.txt}" font-family="Inter,system-ui,sans-serif" font-size="${o.size || 13}" font-weight="${o.w || 500}" text-anchor="${o.a || "start"}">${H.esc(s)}</text>`;
    const nodes = N.map(n => {
      let tx, ty, a;
      if (n.col === 0 && hasSeg) { tx = n.x - 10; a = "end"; ty = n.y + n.h / 2 - 8; }
      else if (n.col === ncol - 1) { tx = n.x + nodeW + 10; a = "start"; ty = n.y + n.h / 2 - 8; }
      else if (n.pos === "bot") { tx = n.x + nodeW / 2; a = "middle"; ty = n.y + n.h + 15; }
      else { tx = n.x + nodeW / 2; a = "middle"; ty = n.y - 37; }
      const lab = n.lab.length > 30 ? n.lab.slice(0, 29) + "…" : n.lab;
      return `<rect x="${n.x}" y="${n.y}" width="${nodeW}" height="${n.h}" fill="${n.color}" rx="2"/>` +
        T(tx, ty, lab, { fill: n.color === "#6C8CA8" ? C.txt : n.color, w: 700, size: 13.5, a }) + T(tx, ty + 17, big(n.v), { w: 700, size: 14, a }) + (n.sub ? T(tx, ty + 33, n.sub, { fill: C.muted, size: 11.5, a }) : "");
    }).join("");
    const head = T(28, 46, `How ${name} makes money`, { size: 28, w: 800 }) + T(30, 72, period || "", { fill: C.muted, size: 14 });
    const html = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${Ht}" width="${W}" height="${Ht}" style="max-width:100%;height:auto;border-radius:10px"><rect x="0" y="0" width="${W}" height="${Ht}" rx="10" fill="${C.bg}"/>${head}${paths}${nodes}
      ${T(W - 24, Ht - 14, "BMR-Com · Signal Terminal · SEC filings", { fill: C.faint, size: 11, a: "end" })}</svg>`;
    return html;
  }

  /* ---------- valuation visuals */
  function fvGauge(v, price, cur) {
    const fv = v.fv, [lo, hi] = v.band || [0.7, 1.35];
    const mx = Math.max(price, fv * hi, fv) * 1.25, W = 900, Hh = 120, x = val => 20 + (W - 40) * Math.min(val, mx) / mx;
    const zone = (a, b, col, lab) => `<rect x="${x(a)}" y="46" width="${Math.max(x(b) - x(a), 0)}" height="22" fill="${col}" fill-opacity=".28"/><text x="${(x(a) + x(b)) / 2}" y="61" fill="${col}" font-size="11.5" font-weight="700" text-anchor="middle" font-family="Inter,system-ui">${lab}</text>`;
    const mark = (val, lab, col, up) => `<line x1="${x(val)}" y1="${up ? 30 : 46}" x2="${x(val)}" y2="${up ? 68 : 84}" stroke="${col}" stroke-width="3"/>
      <text x="${x(val)}" y="${up ? 22 : 102}" fill="${col}" font-size="13" font-weight="700" text-anchor="middle" font-family="Inter,system-ui">${H.esc(lab)}</text>`;
    return `<svg viewBox="0 0 ${W} ${Hh}" width="100%" style="max-width:${W}px">${zone(0, fv * lo, C.green, "Undervalued")}${zone(fv * lo, fv * hi, C.grey, "Near fair value")}${zone(fv * hi, mx, C.red, "Overvalued")}
      ${mark(fv, "Fair value " + H.big(fv, cur), C.txt, true)}${mark(price, "Price " + H.big(price, cur), price < fv * lo ? C.green : price > fv * hi ? C.red : C.gold, false)}</svg>`;
  }
  function football(rows, price, fv, cur) {
    if (!rows || !rows.length) return "";
    const vals = rows.flatMap(r => [r.lo, r.hi]).concat([price, fv]).filter(v => v != null && Number.isFinite(v) && v > 0);
    const mn = Math.min(...vals) * 0.85, mx = Math.max(...vals) * 1.08, W = 900, rowH = 40, Ht = rows.length * rowH + 50, L = 250;
    const x = v => L + (W - L - 30) * (v - mn) / (mx - mn);
    const cols = [C.blue, C.violet, C.teal, C.grey];
    let s = rows.map((r, i) => { const y = 14 + i * rowH; return `<text x="${L - 12}" y="${y + 19}" fill="${C.txt}" font-size="12.5" text-anchor="end" font-family="Inter,system-ui">${H.esc(r.n)}</text>
      <rect x="${x(Math.max(r.lo, mn))}" y="${y + 6}" width="${Math.max(x(r.hi) - x(Math.max(r.lo, mn)), 3)}" height="20" rx="4" fill="${cols[i % 4]}" fill-opacity=".75"/>
      <text x="${x(Math.max(r.lo, mn)) - 6}" y="${y + 20}" fill="${C.muted}" font-size="11" text-anchor="end" font-family="ui-monospace,Menlo">${H.big(r.lo, cur)}</text>
      <text x="${x(r.hi) + 6}" y="${y + 20}" fill="${C.muted}" font-size="11" font-family="ui-monospace,Menlo">${H.big(r.hi, cur)}</text>
      ${r.mid ? `<rect x="${x(r.mid) - 1.5}" y="${y + 3}" width="3" height="26" fill="${C.txt}"/>` : ""}`; }).join("");
    const yb = rows.length * rowH + 14;
    s += `<line x1="${x(price)}" y1="6" x2="${x(price)}" y2="${yb}" stroke="${C.gold}" stroke-width="2" stroke-dasharray="5 4"/><text x="${x(price)}" y="${yb + 18}" fill="${C.gold}" font-size="12" font-weight="700" text-anchor="middle" font-family="Inter,system-ui">Price ${H.big(price, cur)}</text>`;
    return `<svg viewBox="0 0 ${W} ${Ht}" width="100%" style="max-width:${W}px">${s}</svg>`;
  }
  function bridge(v, cur) {
    const p = v.pv || {};
    const items = v.method && v.method.startsWith("Excess") ?
      [["Book equity", p.bv, C.blue], ["Value of future excess returns (10 years)", p.excess, p.excess >= 0 ? C.green : C.red], ["Value of excess returns after year 10", p.tv, p.tv >= 0 ? C.green : C.red]] :
      [["Cash flows, years 1-10", p.fcff, C.blue], ["Value after year 10", p.tv, C.violet], ["Plus cash and investments", p.cash, C.green], ["Less debt", -(p.debt || 0), C.red],
        ...(p.fail_adj ? [["Less chance of distress", -p.fail_adj, C.red]] : [])];
    const tot = items.reduce((a, r) => a + (r[1] || 0), 0);
    const all = [...items, ["Equity value", tot, C.gold, true]];
    const W = 900, rowH = 34, L = 280, Ht = all.length * rowH + 10;
    const mxAbs = Math.max(...all.map(r => Math.abs(r[1] || 0)), 1);
    let run = 0;
    const x0 = L + 10, span = W - L - 140;
    const sc = v2 => span * v2 / (mxAbs * 1.05);
    const s = all.map((r, i) => {
      const y = 6 + i * rowH, val = r[1] || 0;
      let a, b;
      if (r[3]) { a = 0; b = val; } else { a = run; b = run + val; run = b; }
      const xa = x0 + sc(Math.min(a, b)) + (Math.min(a, b) < 0 ? 0 : 0), w = Math.max(Math.abs(sc(b) - sc(a)), 2);
      return `<text x="${L}" y="${y + 18}" fill="${r[3] ? C.txt : C.muted}" font-size="12.5" font-weight="${r[3] ? 700 : 500}" text-anchor="end" font-family="Inter,system-ui">${H.esc(r[0])}</text>
        <rect x="${Math.max(xa, x0 - 0)}" y="${y + 4}" width="${w}" height="20" rx="3" fill="${r[2]}" fill-opacity="${r[3] ? 1 : .8}"/>
        <text x="${Math.max(xa, x0) + w + 8}" y="${y + 18}" fill="${C.txt}" font-size="12" font-family="ui-monospace,Menlo">${val < 0 ? "−" : ""}${H.big(Math.abs(val), cur)}</text>`;
    }).join("");
    return `<svg viewBox="0 0 ${W} ${Ht}" width="100%" style="max-width:${W}px">${s}</svg>`;
  }
  function heat(grid, price, cur) {
    if (!grid || !grid.v) return "";
    const col = v => { if (v == null || !(v > 0)) return "transparent"; const r = v / price - 1; const a = Math.min(Math.abs(r), 0.6) / 0.6; return r >= 0 ? `rgba(52,194,137,${0.12 + a * 0.55})` : `rgba(224,106,80,${0.12 + a * 0.55})`; };
    return `<table style="width:100%;border-collapse:separate;border-spacing:3px"><thead><tr><th style="text-align:left;font-size:11px;color:${C.muted}">${H.esc(grid.rowsLabel)} ↓ · ${H.esc(grid.colsLabel)} →</th>${grid.cols.map(c => `<th style="font-size:11px;color:${C.muted}">${H.esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${grid.v.map((row, i) => `<tr><td style="font-size:11.5px;color:${C.muted};text-align:left">${H.esc(grid.rows[i])}</td>${row.map((v, j) => `<td class="num" style="background:${col(v)};border-radius:5px;padding:7px 4px;text-align:center;font-size:12px;${i === 2 && j === 2 ? "outline:2px solid " + C.txt + ";" : ""}">${v > 0 ? H.big(v, cur) : "n/m"}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  /* ---------- charts */
  function chart(id, cfg) {
    const el = document.getElementById(id); if (!el) return;
    if (H.charts[id]) { try { H.charts[id].destroy(); } catch (e) { } }
    H.charts[id] = new Chart(el, cfg);
  }
  const axis = (fmt, extra = {}) => Object.assign({ ticks: { color: C.faint, font: { size: 10 }, callback: fmt }, grid: { color: "rgba(255,255,255,.05)" } }, extra);

  /* ---------- page */
  function render(el, ctx) {
    H = ctx.h;
    const rep = ctx.rep, an = ctx.an || {}, d = ctx.d || {}, sym = ctx.sym, esc = H.esc;
    if (!rep) { el.innerHTML = `<div class="panel"><p class="cap">The report for ${esc(sym)} is built in the evening data run. Check back after the next run.</p></div>`; return; }
    const info = (d.yf && d.yf.info) || {}, name = info.longName || rep.n || sym, cur = rep.cur || "USD", fcur = rep.fin_cur || cur;
    const v = rep.val || {}, sc = rep.score || {}, ok = v.status === "ok";
    const stCol = STAR_COL[v.stars] || C.grey;
    const summary = (rep.summary || "").split(/(?<=\.)\s/).slice(0, 2).join(" ");
    const tiles = [["Value", "value"], ["Growth", "growth"], ["Profitability", "margin"], ["Financial health", "health"], ["Moat", "moat"], ["Accounting quality", "accounting"], ["Shareholder returns", "returns"]];
    const story = (rep.story || []).map(s => `<div style="display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--line-soft)">
      <div style="width:36px;height:36px;border-radius:10px;background:${TONE[s.tone]}1f;display:grid;place-items:center;flex:none">${icon(s.icon, TONE[s.tone], 20)}</div>
      <div><div style="font-weight:700;font-size:13px;color:${TONE[s.tone]}">${esc(s.h)}</div><div style="font-size:13px;line-height:1.45;color:var(--txt)">${esc(s.t)}</div></div></div>`).join("");
    const flowA = rep.flow && rep.flow.annual, flowQ = rep.flow && rep.flow.quarter;
    const per = ctx.state.flowPer && rep.flow && rep.flow[ctx.state.flowPer] ? ctx.state.flowPer : (flowQ && ((flowQ.segs && !(flowA && flowA.segs)) || !flowA || (flowA.end && flowQ.end && (new Date(flowQ.end) - new Date(flowA.end)) / 864e5 > 400)) ? "quarter" : "annual");
    const fl = rep.flow ? rep.flow[per] : null;
    const flowSvg = fl ? sankeyAEI(fl, fcur, name, `${per === "annual" ? "Fiscal year" : "Quarter"} ${fl.label} · ended ${fl.end}${fl.seg_axis ? " · revenue by " + fl.seg_axis.toLowerCase() : ""}`) : null;
    const geo = rep.geo, cc = rep.conc || {};
    const valHead = ok ? `<div style="display:flex;flex-wrap:wrap;gap:22px;align-items:flex-end">
        <div><div class="k" style="font-size:11px;color:${C.muted};text-transform:uppercase;letter-spacing:.08em">Fair value (base case)</div><div class="num" style="font-size:34px;font-weight:800">${H.big(v.fv, cur)}</div></div>
        <div><div class="k" style="font-size:11px;color:${C.muted};text-transform:uppercase;letter-spacing:.08em">Price</div><div class="num" style="font-size:24px;font-weight:700">${H.big(rep.price, cur)}</div></div>
        <div><div class="k" style="font-size:11px;color:${C.muted};text-transform:uppercase;letter-spacing:.08em">${v.upside >= 0 ? "Upside" : "Downside"}</div><div class="num" style="font-size:24px;font-weight:700;color:${v.upside >= 0 ? C.green : C.red}">${H.sgnPct(v.upside)}</div></div>
        <div><div class="k" style="font-size:11px;color:${C.muted};text-transform:uppercase;letter-spacing:.08em">Valuation rating</div><div>${dots(v.stars, stCol)} <b style="color:${stCol};font-size:13px">${esc(v.starsTxt)}</b></div></div>
        <div><div class="k" style="font-size:11px;color:${C.muted};text-transform:uppercase;letter-spacing:.08em">Uncertainty</div><div>${chip(v.uncertainty || "—", { Low: C.green, Medium: C.gold, High: C.orange, "Very high": C.red }[v.uncertainty] || C.grey)}</div></div>
        <div><div class="k" style="font-size:11px;color:${C.muted};text-transform:uppercase;letter-spacing:.08em">Bear · Bull</div><div class="num" style="font-size:15px">${H.big(v.bear, cur)} · ${H.big(v.bull, cur)}</div></div></div>`
      : `<p class="cap">${esc(v.why || "No intrinsic value for this company.")}</p>`;
    const imp = v.implied || {};
    const impTxt = ok && imp.v != null ? (imp.what === "ROE" ? `The price implies a return on equity of about <b>${H.pct(imp.v)}</b> for the long run; the company earns <b>${H.pct(imp.base)}</b> today.`
      : `The price implies revenue growth of about <b>${imp.v >= 1.49 ? "150%+" : H.pct(imp.v)}</b> a year for five years (with our margin and cost-of-capital assumptions). Our base case has <b>${H.pct(imp.base)}</b>.`) : "";
    const inputs = ok ? (v.method.startsWith("Excess") ? [
      ["Return on equity now", H.pct(v.roe0), "Net income over average book equity"], ["Long-run return on equity", H.pct(v.roeT), "Fades over 10 years toward the cost of equity plus a moat premium"],
      ["Cost of equity", H.pct(v.ke0), `Risk-free ${H.pct(v.rf, 2)} + beta ${H.num(v.beta_l, 2)} × equity risk premium ${H.pct(v.erp, 2)}`],
      ["Book value growth, year 1", H.pct(v.g0), `Retained share of earnings (payout incl. buybacks ${H.pct(v.payout, 0)})`], ["Growth after year 10", H.pct(v.gT), "Capped at the risk-free rate"]] : [
      ["Revenue growth, next year", H.pct(v.g1), v.cons_growth != null ? "Analyst consensus" : "Trailing 12-month growth (no consensus available)"],
      ["Revenue growth, years 2-5", `${H.pct(v.g_path[1])} → ${H.pct(v.g_path[4])}`, "Fades from year 1 toward a level the company's size can sustain"],
      ["Revenue growth after year 10", H.pct(v.gT), "Capped at the risk-free rate"],
      ["Operating margin, now → target", `${H.pct(v.m0)} → ${H.pct(v.mt)}`, `Own ${v.own_margin_yrs || 3}-year average ${H.pct(v.own_margin3)} vs ${esc(v.industry)} ${H.pct(v.ind_margin)}; reached by year 5`],
      ["Sales per dollar of new capital", H.num(v.s2c, 2), `Company ${v.own_s2c ? H.num(v.own_s2c, 2) : "n/a"} · industry ${H.num(v.ind_s2c, 2)}: sets how much growth costs`],
      ["Tax rate, now → long run", `${H.pct(v.tax0)} → ${H.pct(v.taxm)}`, "Effective rate moves to the marginal rate"],
      ["Cost of capital, now → year 10", `${H.pct(v.wacc0)} → ${H.pct(v.waccT)}`, `Risk-free ${H.pct(v.rf, 2)} · beta ${H.num(v.beta_l, 2)} · equity risk premium ${H.pct(v.erp, 2)} · debt rated ${esc(v.rating)} (${H.pct(v.kd, 2)})`],
      ["Return on capital after year 10", H.pct(v.roicT), "Sets reinvestment needed for stable growth"],
      ["Chance of distress", H.pct(v.p_fail, 0), "Applied when the Altman Z-score is in the distress zone"]]) : [];
    const custBars = (cc.customers || []).filter(c => /revenue|sales/i.test(c.bench || "")).slice(0, 8);
    const isRec = c => /receivable/i.test(c.bench || "");
    const supBars = (cc.suppliers || []).filter(c => !isRec(c)).slice(0, 6);
    const credBars = [...(cc.customers || []), ...(cc.suppliers || [])].filter(isRec).slice(0, 6);
    const levelCol = { High: C.red, Moderate: C.gold, Low: C.green }[cc.level] || C.grey;
    const flags = an.flags || [];
    const checks = [
      ...flags.slice(0, 10).map(f => ({ ok: false, sev: f.sev, t: f.msg, a: f.area })),
      ...(an.piotroski && an.piotroski.score >= 7 ? [{ ok: true, t: `Strong Piotroski F-score (${an.piotroski.score} of 9)` }] : []),
      ...(an.altman && an.altman.z >= 2.99 ? [{ ok: true, t: `Altman Z ${H.num(an.altman.z, 1)}: safe zone` }] : []),
      ...(an.beneish && an.beneish.m < -2.22 ? [{ ok: true, t: `Beneish M-score ${H.num(an.beneish.m, 2)}: no sign of earnings manipulation` }] : []),
      ...((an.moat || {}).trend === "widening" ? [{ ok: true, t: "Moat widening over the last three years" }] : []),
      ...(cc.level === "Low" ? [{ ok: true, t: "No customer above 10% of revenue" }] : []),
    ];
    el.innerHTML = `
      <div class="panel" style="background:linear-gradient(135deg,#14241C,#121A16 60%);border-color:#2A3C33">
        <div style="display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start">
          <div style="width:56px;height:56px;border-radius:14px;background:${C.green}22;border:1px solid ${C.green}55;display:grid;place-items:center;font-weight:800;font-size:17px;color:${C.green}">${esc(sym.slice(0, 4))}</div>
          <div style="flex:1;min-width:280px"><div style="font-size:22px;font-weight:800">${esc(name)}</div>
            <div style="font-size:12.5px;color:${C.muted};margin-top:3px">${esc([rep.industry, rep.home].filter(Boolean).join(" · "))}${rep.grpLabel ? " · " + esc(rep.grpLabel) : ""}</div>
            ${summary ? `<p style="font-size:13px;line-height:1.5;color:#C9D3CE;margin:8px 0 0;max-width:820px">${esc(summary)}</p>` : ""}</div>
          <div style="text-align:right"><button class="chip" id="rpShare">Share report card</button></div></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:space-between;margin-top:16px">${tiles.map(([k, ic]) => ring(sc[k], k, ic)).join("")}</div></div>
      <div class="two">
        <div class="panel"><h2>Scorecard</h2><p class="cap">Each axis 0-100: bigger shape, stronger company. Value compares the price with our fair value.</p><div class="chartbox lg"><canvas id="rpRadar"></canvas></div></div>
        <div class="panel"><h2>The story in 30 seconds</h2>${story || '<p class="cap">Not enough data for takeaways.</p>'}</div></div>
      <div class="panel"><div class="ctrls" style="margin:0 0 8px"><h2 style="margin:0">How ${esc(name)} makes money</h2><span style="flex:1"></span>
        ${flowA ? `<span class="chip ${per === "annual" ? "on" : ""}" data-rp="annual">Fiscal year</span>` : ""}${flowQ ? `<span class="chip ${per === "quarter" ? "on" : ""}" data-rp="quarter">Latest quarter</span>` : ""}
        <button class="chip" id="rpFlowShare">Share</button></div>
        <div id="rpFlow" style="overflow-x:auto">${flowSvg || '<p class="cap">No income statement for this period.</p>'}</div>
        <p class="note">Figures in ${esc(fcur)} from the SEC filings. ${fl && fl.segs ? "Revenue split as tagged in the filing's XBRL (" + esc((fl.seg_axis || "").toLowerCase()) + ")." : "The filing data does not tag a revenue split for this period."}</p></div>
      <div class="panel"><h2>What is it worth?</h2>${valHead}
        ${ok ? `<div style="margin-top:10px">${fvGauge(v, rep.price, cur)}</div>
        ${impTxt ? `<div style="display:flex;gap:10px;align-items:center;background:#18241E;border:1px solid #2A3C33;border-radius:10px;padding:10px 12px;margin:6px 0 12px">${icon("value", C.gold, 20)}<div style="font-size:13px">${impTxt}</div></div>` : ""}
        <div class="two"><div><div class="sechead">Ways to value it</div>${football(v.cross, rep.price, v.fv, cur)}</div>
          <div><div class="sechead">From cash flows to value per share</div>${bridge(v, fcur)}<p class="note">${esc(v.method)}. Value per share = equity value ÷ shares implied by the market cap${fcur !== cur ? `, converted at ${H.num(v.fx, 4)} ${esc(cur)} per ${esc(fcur)}` : ""}.</p></div></div>
        <div class="two"><div><div class="sechead">Ten-year path in the base case</div><div class="chartbox lg"><canvas id="rpProj"></canvas></div></div>
          <div><div class="sechead">What if? Fair value per share</div>${heat(v.grid, rep.price, cur)}<p class="note">Green cells are above today's price, red below; the outlined cell is the base case.</p></div></div>
        <div class="sechead">The story behind the numbers</div>
        <div style="overflow-x:auto"><table><thead><tr><th style="text-align:left">Assumption</th><th>Value</th><th style="text-align:left">Where it comes from</th></tr></thead>
          <tbody>${inputs.map(r => `<tr><td style="text-align:left">${r[0]}</td><td><b>${r[1]}</b></td><td class="flat" style="text-align:left;white-space:normal;font-family:var(--ui);font-size:11.5px">${r[2]}</td></tr>`).join("")}</tbody></table></div>` : ""}</div>
      <div class="two">
        <div class="panel"><h2>Where the revenue comes from</h2>
          ${geo ? `<p class="cap">Revenue by ${esc((geo.axis || "region").toLowerCase())} from the annual report, with each market's equity risk premium. Revenue-weighted premium <b style="color:var(--txt)">${H.pct(geo.erp, 2)}</b> vs ${H.pct(v.mature_erp, 2)} for a mature market.</p>
            <div style="display:grid;grid-template-columns:200px 1fr;gap:14px;align-items:center"><div class="chartbox" style="height:200px"><canvas id="rpGeo"></canvas></div>
            <div>${geo.rows.map((r, i) => `<div style="display:flex;align-items:center;gap:8px;margin:5px 0"><span style="width:10px;height:10px;border-radius:3px;background:${SEG_COL[i % SEG_COL.length]};flex:none"></span>
              <span style="flex:1;font-size:12.5px">${esc(r.n)}</span><span class="num" style="font-size:12px;width:52px;text-align:right">${H.pct(r.w, 0)}</span>
              <span class="num" style="font-size:11px;width:64px;text-align:right;color:${r.yoy == null ? C.muted : r.yoy >= 0 ? C.green : C.red}">${r.yoy == null ? "" : H.sgnPct(r.yoy)}</span>
              ${chip("risk +" + H.pct(r.crp, 1), r.crp > 0.03 ? C.red : r.crp > 0.01 ? C.gold : C.green)}</div>`).join("")}</div></div>`
          : `<p class="cap">The filing data does not tag revenue by region for ${esc(sym)}${rep.home && v.erp_home != null ? `; the valuation uses ${esc(rep.home)}'s equity risk premium (${H.pct(v.erp_home, 2)})` : ""}.</p>`}
          ${(cc.geo_text || []).length ? `<div class="sechead">What the annual report says about country exposure</div>${cc.geo_text.map(t => `<blockquote style="margin:6px 0;padding:6px 10px;border-left:3px solid ${C.gold};font-size:12px;color:#C9D3CE">${esc(t)}</blockquote>`).join("")}` : ""}</div>
        <div class="panel"><h2>Customers and suppliers ${cc.level ? chip("Customer concentration: " + cc.level, levelCol) : ""}</h2>
          ${custBars.length ? `<div class="sechead">Customers as a share of revenue</div>${custBars.map(c => `<div style="display:flex;align-items:center;gap:8px;margin:6px 0"><span style="width:150px;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(c.who)}</span>
              <div style="flex:1;height:14px;background:${C.line};border-radius:7px;overflow:hidden"><div style="width:${Math.min(c.pct, 100)}%;height:100%;background:${c.pct >= 20 ? C.red : c.pct >= 10 ? C.gold : C.blue}"></div></div>
              <span class="num" style="font-size:12px;width:46px;text-align:right">${H.num(c.pct, 0)}%</span><span class="num" style="font-size:11px;width:72px;color:${C.muted}">${c.prev != null ? "was " + H.num(c.prev, 0) + "%" : ""}</span></div>`).join("")}`
          : `<p class="cap">${cc.top != null ? `The annual report quotes a customer at about ${H.num(cc.top, 0)}% of revenue.` : "No customer above 10% of revenue is tagged in the filing data."}</p>`}
          ${supBars.length ? `<div class="sechead">Supplier concentration (share of purchases)</div>${supBars.map(c => `<div style="display:flex;gap:8px;font-size:12px;margin:4px 0"><span style="flex:1">${esc(c.who)} <span class="flat">(${esc(c.bench || "")})</span></span><b class="num">${H.num(c.pct, 0)}%</b></div>`).join("")}` : ""}
          ${credBars.length ? `<div class="sechead">Who owes the company money</div><p class="note" style="margin:0 0 4px">Share of receivables, a credit risk rather than a sales or purchase share.</p>${credBars.map(c => `<div style="display:flex;gap:8px;font-size:12px;margin:4px 0"><span style="flex:1">${esc(c.who)} <span class="flat">(${esc(/non.?trade/i.test(c.bench) ? "of non-trade receivables, mostly amounts owed by suppliers" : "of " + (c.bench || "receivables").toLowerCase())})</span></span><b class="num">${H.num(c.pct, 0)}%</b></div>`).join("")}` : ""}
          ${(cc.sup_named || []).length ? `<div class="sechead">Suppliers named in the annual report</div><div style="display:flex;gap:6px;flex-wrap:wrap">${cc.sup_named.map(s => chip(s, C.violet)).join("")}</div>` : ""}
          ${(cc.sup_text || []).length ? `<div class="sechead">What the annual report says about suppliers</div>${cc.sup_text.map(t => `<blockquote style="margin:6px 0;padding:6px 10px;border-left:3px solid ${C.violet};font-size:12px;color:#C9D3CE">${esc(t)}</blockquote>`).join("")}` : ""}
          ${(cc.cus_text || []).length ? `<div class="sechead">What the annual report says about customers</div>${cc.cus_text.map(t => `<blockquote style="margin:6px 0;padding:6px 10px;border-left:3px solid ${C.blue};font-size:12px;color:#C9D3CE">${esc(t)}</blockquote>`).join("")}` : ""}
          ${cc.source ? `<p class="note">From the ${esc(cc.source)} filed ${esc(cc.filed || "")}.</p>` : ""}</div></div>
      <div class="panel"><h2>Risk checklist</h2><div style="columns:2;column-gap:28px">${checks.length ? checks.map(c => `<div style="display:flex;gap:9px;align-items:flex-start;padding:6px 0;break-inside:avoid">
          <span style="width:22px;height:22px;border-radius:50%;display:grid;place-items:center;flex:none;background:${c.ok ? C.green : c.sev === "high" ? C.red : c.sev === "med" ? C.gold : C.grey}22">${icon(c.ok ? "check" : "warn", c.ok ? C.green : c.sev === "high" ? C.red : c.sev === "med" ? C.gold : C.grey, 13, 2.4)}</span>
          <span style="font-size:12.5px">${esc(c.t)}</span></div>`).join("") : '<p class="cap">Nothing flagged.</p>'}</div></div>
      ${(rep.missing || []).length ? `<div class="panel"><h2>Not in the free data</h2>${rep.missing.map(m => `<p class="cap" style="margin:0 0 5px">• ${esc(m)}.</p>`).join("")}</div>` : ""}
      <p class="note">Sources: SEC EDGAR filings and XBRL data; Aswath Damodaran's data sets (NYU Stern) for industry betas, margins, sales-to-capital and country risk premiums; Yahoo Finance for price, market cap and analyst estimates; 10-year US Treasury yield${v.rf_src ? ` (${esc(v.rf_src)})` : ""}. Variables used: revenue, operating income, tax, cash, debt, equity, revenue by segment and region, customer concentration, industry beta, margin and sales-to-capital, country risk premiums, risk-free rate, analyst revenue estimates. Updated ${esc(String(rep.updated || "").slice(0, 10))}. Not investment advice.</p>`;
    // interactions
    el.querySelectorAll("[data-rp]").forEach(b => b.onclick = () => { ctx.state.flowPer = b.dataset.rp; render(el, ctx); });
    const share = (svg, sub, file) => { const img = new Image(); const u = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" })); img.onload = () => { H.card({ title: `${name} (${sym})`, sub, image: img, source: "Source: SEC filings", link: H.linkFor("report"), file }); URL.revokeObjectURL(u); }; img.src = u; };
    const fs = el.querySelector("#rpFlowShare"); if (fs && flowSvg) fs.onclick = () => share(flowSvg, `How it makes money · ${fl.label}`, `${sym}-how-it-makes-money.png`);
    el.querySelector("#rpShare").onclick = () => H.card({ title: `${name} (${sym})`, sub: "Stock report", metric: ok ? "Fair value (base case)" : "Scorecard", value: ok ? H.big(v.fv, cur) : "",
      period: ok ? `Price ${H.big(rep.price, cur)} · ${v.starsTxt} · uncertainty ${String(v.uncertainty || "").toLowerCase()}` : "", change: ok ? `${H.sgnPct(v.upside)} ${v.upside >= 0 ? "upside" : "downside"}` : "", changeUp: ok ? v.upside >= 0 : null,
      lines: (rep.story || []).slice(0, 3).map(s => s.t.length > 90 ? s.t.slice(0, 88) + "…" : s.t), source: "Source: SEC filings, Damodaran data sets, Yahoo Finance", link: H.linkFor("report"), file: `${sym}-report.png` });
    // charts
    const labs = tiles.map(t => t[0]);
    chart("rpRadar", { type: "radar", data: { labels: labs, datasets: [{ label: sym, data: labs.map(l => sc[l] ?? 0), backgroundColor: "rgba(52,194,137,.22)", borderColor: C.green, borderWidth: 2, pointBackgroundColor: labs.map(l => scoreCol(sc[l])), pointRadius: 4 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } },
        scales: { r: { min: 0, max: 100, ticks: { display: false, stepSize: 25 }, grid: { color: "rgba(255,255,255,.08)" }, angleLines: { color: "rgba(255,255,255,.08)" }, pointLabels: { color: C.txt, font: { size: 12, weight: "600" } } } } } });
    if (ok && v.proj) {
      const er = v.method.startsWith("Excess");
      chart("rpProj", { type: "bar", data: { labels: v.proj.map(r => "Y" + r.y), datasets: er ? [
        { label: "Book equity", data: v.proj.map(r => r.bv), backgroundColor: "rgba(90,169,230,.6)", yAxisID: "y" },
        { label: "Return on equity", data: v.proj.map(r => r.roe), type: "line", borderColor: C.green, backgroundColor: C.green, yAxisID: "y2", pointRadius: 0, borderWidth: 2 },
        { label: "Cost of equity", data: v.proj.map(r => r.ke), type: "line", borderColor: C.gold, backgroundColor: C.gold, yAxisID: "y2", pointRadius: 0, borderWidth: 2, borderDash: [5, 4] }] : [
        { label: "Revenue", data: v.proj.map(r => r.rev), backgroundColor: "rgba(90,169,230,.55)", yAxisID: "y" },
        { label: "Free cash flow", data: v.proj.map(r => r.fcff), backgroundColor: "rgba(52,194,137,.8)", yAxisID: "y" },
        { label: "Operating margin", data: v.proj.map(r => r.m), type: "line", borderColor: C.gold, backgroundColor: C.gold, yAxisID: "y2", pointRadius: 0, borderWidth: 2 },
        { label: "Revenue growth", data: v.proj.map(r => r.g), type: "line", borderColor: C.violet, backgroundColor: C.violet, yAxisID: "y2", pointRadius: 0, borderWidth: 2, borderDash: [5, 4] }] },
        options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
          plugins: { legend: { labels: { color: C.muted, boxWidth: 10, font: { size: 11 } } }, tooltip: { callbacks: { label: c => `${c.dataset.label}: ${c.dataset.yAxisID === "y2" ? H.pct(c.raw) : H.big(c.raw, fcur)}` } } },
          scales: { x: axis(undefined, { ticks: { color: C.faint } }), y: axis(x => H.big(x, null)), y2: axis(x => (x * 100).toFixed(0) + "%", { position: "right", grid: { display: false } }) } } });
    }
    if (geo) chart("rpGeo", { type: "doughnut", data: { labels: geo.rows.map(r => r.n), datasets: [{ data: geo.rows.map(r => r.v), backgroundColor: geo.rows.map((_, i) => SEG_COL[i % SEG_COL.length]), borderColor: C.bg, borderWidth: 2 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false, cutout: "62%", plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => `${c.label}: ${H.big(c.raw, fcur)}` } } } } });
  }

  /* ---------- visual key-metric cards (Analytics view) */
  const LOWER_BETTER = new Set(["dio", "dso", "sbci", "ndebitda", "ndadj", "capexi", "dil", "gwta", "capexda"]);
  function sparkArea(vals, w = 240, h = 56, color = C.blue) {
    const v = (vals || []).map(x => x == null || !Number.isFinite(x) ? null : x), ok = v.filter(x => x != null);
    if (ok.length < 2) return "";
    const mn = Math.min(...ok, 0 < Math.min(...ok) ? Math.min(...ok) : 0), mx = Math.max(...ok), r = (mx - mn) || 1, step = w / (v.length - 1);
    const pts = v.map((x, i) => x == null ? null : [i * step, h - 4 - (x - mn) / r * (h - 10)]).filter(Boolean);
    const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("");
    const area = line + `L${pts[pts.length - 1][0].toFixed(1)},${h}L${pts[0][0].toFixed(1)},${h}Z`;
    const last = pts[pts.length - 1];
    return `<svg width="100%" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" style="height:${h}px"><path d="${area}" fill="${color}" fill-opacity=".14"/><path d="${line}" fill="none" stroke="${color}" stroke-width="2"/><circle cx="${last[0]}" cy="${last[1]}" r="3.5" fill="${color}"/></svg>`;
  }
  function metricCards(K, med, fk, h, onShare) {
    H = h;
    return `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px">${K.map(k => {
      const lb = LOWER_BETTER.has(k.k), d1 = k.v != null && k.y1 != null ? k.v - k.y1 : null, good1 = d1 == null ? null : (lb ? d1 < 0 : d1 > 0);
      const m = med[k.k], vsMed = m != null && k.v != null ? ((lb ? k.v < m : k.v > m) ? "better" : "worse") : null;
      const col = good1 == null ? C.blue : good1 ? C.green : C.red;
      const pc = k.pctl10y;
      let ctxt = [];
      if (pc != null && pc >= 0.95) ctxt.push(lb ? "Highest in 10 years (not good)" : "Best level in 10 years");
      else if (pc != null && pc <= 0.05) ctxt.push(lb ? "Lowest in 10 years" : "Weakest level in 10 years");
      if (vsMed) ctxt.push(vsMed === "better" ? "beats the sector median" : "trails the sector median");
      const chg = (now, then) => { if (now == null || then == null) return "—"; if (k.kind === "pct") { const dd = (now - then) * 100; return (dd >= 0 ? "+" : "") + dd.toFixed(1) + " pts"; } if (k.kind === "days") return (now - then >= 0 ? "+" : "") + Math.round(now - then) + "d"; return (now - then >= 0 ? "+" : "") + (now - then).toFixed(2) + "x"; };
      const g3 = k.y3 != null && k.v != null ? (lb ? k.v < k.y3 : k.v > k.y3) : null;
      return `<div style="background:#111A15;border:1px solid ${C.line};border-radius:12px;padding:12px 13px;position:relative">
        <div style="display:flex;align-items:center;gap:6px"><span style="font-size:12px;color:${C.muted};font-weight:600;flex:1">${H.esc(k.l)}</span><span class="chip" data-kc="${H.esc(k.k)}" style="padding:1px 8px;font-size:10.5px">Share</span></div>
        <div style="display:flex;align-items:baseline;gap:8px;margin:4px 0 2px"><span class="num" style="font-size:24px;font-weight:800">${fk(k.kind, k.v)}</span>
          <span style="font-size:10.5px;color:${C.faint}">${H.esc(k.asof)}${k.src === "ttm" ? " TTM" : ""}</span></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:4px">${chip("1y " + chg(k.v, k.y1), good1 == null ? C.grey : good1 ? C.green : C.red)}${chip("3y " + chg(k.v, k.y3), g3 == null ? C.grey : g3 ? C.green : C.red)}</div>
        ${sparkArea(k.spark, 240, 50, col)}
        <div style="position:relative;height:8px;border-radius:4px;background:linear-gradient(90deg,${lb ? C.green : C.red}55,${C.gold}55,${lb ? C.red : C.green}55);margin:8px 0 3px">
          ${pc != null ? `<span style="position:absolute;left:calc(${(pc * 100).toFixed(0)}% - 6px);top:-3px;width:12px;height:14px;border-radius:3px;background:${C.txt};border:2px solid #111A15"></span>` : ""}</div>
        <div style="display:flex;justify-content:space-between;font-size:10px;color:${C.faint}"><span>10-year low</span><span>${pc != null ? ord(Math.round(pc * 100)) + " percentile" : ""}</span><span>high</span></div>
        <div style="font-size:11.5px;margin-top:6px;color:${C.muted}">${m != null ? `Sector median <b style="color:${C.txt}">${fk(k.kind, m)}</b>. ` : ""}${H.esc(ctxt.join("; ").replace(/^./, c => c.toUpperCase()))}${ctxt.length ? "." : ""}</div></div>`;
    }).join("")}</div>`;
  }

  return { render, sankeyAEI, metricCards };
})();
