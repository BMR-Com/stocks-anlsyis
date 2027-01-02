/* Dan Niles Top 5 tab: this year's list with a tracker, and his past lists scored from prices.
   Text and lists: data/niles/picks.json. Numbers: data/niles/live.json (niles_engine.py). */
"use strict";
const NILES = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const pc = (v, d = 1) => !ok(v) ? `<span class="flat">—</span>` : `<span class="${Math.abs(v) < 5e-5 ? "flat" : v > 0 ? "pos" : "neg"}">${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v * 100).toFixed(d)}%</span>`;
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const day = d => { const [y, m, x] = (d || "").split("-"); return y ? `${x ? +x + " " : ""}${MON[m - 1]} ${y}` : "—"; };
  let K = null, D = null;
  const C = { p: "var(--brand)", SPY: "#7FC4F2", QQQ: "#D8B25C", SMH: "#D8B25C", top: "#A99BF0" };

  // one-axis line chart; lines = [[key, label, values]]
  function chart(id, dates, lines, fmt, log) {
    const W = 760, H = 250, L = 46, R = 104, T = 12, B = 24, f = log ? Math.log : x => x;
    const all = lines.flatMap(l => l[2]).filter(ok), pad = (f(Math.max(...all)) - f(Math.min(...all))) * .06 || .01;
    const lo = f(Math.min(...all)) - pad, hi = f(Math.max(...all)) + pad, n = dates.length;
    const X = i => L + (W - L - R) * (n > 1 ? i / (n - 1) : 0), Y = v => T + (H - T - B) * (1 - (f(v) - lo) / (hi - lo));
    const tk = log ? [1, 1.5, 2, 3, 4, 6, 8].filter(v => f(v) > lo && f(v) < hi) : [0, 1, 2, 3, 4].map(i => lo + (hi - lo) * (i + .5) / 5);
    const lab = lines.map(l => [l[0], l[1], Y(l[2].at(-1))]).sort((a, b) => a[2] - b[2]);
    lab.forEach((x, i) => { if (i && x[2] - lab[i - 1][2] < 15) x[2] = lab[i - 1][2] + 15; });
    const step = Math.max(1, Math.ceil(n / 7));
    return `<div class="nl-ch" data-id="${id}"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(lines.map(l => l[1]).join(", "))}">
      ${tk.map(v => `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" class="g"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${fmt(v)}</text>`).join("")}
      ${dates.map((d, i) => (d.length > 7 ? i % step : !d.endsWith("-01")) ? "" : `<text x="${X(i)}" y="${H - 6}" text-anchor="middle">${d.length > 7 ? day(d).replace(/ \d{4}$/, "") : d.slice(0, 4)}</text>`).join("")}
      ${lines.map(l => `<polyline fill="none" stroke="${C[l[0]]}" stroke-width="${l[0] === "p" ? 2.4 : 1.6}" points="${l[2].map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")}"/>`).join("")}
      ${lab.map(x => `<circle cx="${W - R + 9}" cy="${x[2]}" r="4" fill="${C[x[0]]}"/><text x="${W - R + 17}" y="${x[2] + 4}" class="l">${x[1]}</text>`).join("")}
      <line class="h" y1="${T}" y2="${H - B}" x1="-9" x2="-9"/></svg><div class="nl-tip"></div></div>`;
  }
  function hover(root, id, dates, lines, fmt) {
    const box = root.querySelector(`[data-id="${id}"]`); if (!box) return;
    const sv = box.querySelector("svg"), h = box.querySelector(".h"), tip = box.querySelector(".nl-tip");
    sv.onpointermove = e => {
      const r = sv.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * 760, i = Math.max(0, Math.min(dates.length - 1, Math.round((x - 46) / (760 - 150) * (dates.length - 1))));
      const px = 46 + 610 * (dates.length > 1 ? i / (dates.length - 1) : 0); h.setAttribute("x1", px); h.setAttribute("x2", px);
      tip.innerHTML = `<b>${day(dates[i])}</b>` + lines.map(l => `<br>${l[1]}: ${fmt(l[2][i])}`).join(""); tip.style.display = "block";
      tip.style.left = Math.min(px / 760 * r.width + 10, r.width - 150) + "px";
    };
    sv.onpointerleave = () => { tip.style.display = "none"; h.setAttribute("x1", -9); h.setAttribute("x2", -9); };
  }

  function render() {
    const el = document.getElementById("tab-niles"), now = D.now, L = K.lists.at(-1), Y = Object.fromEntries(D.years.map(x => [x.y, x]));
    const cur = Y[L.y], fin = D.years.filter(x => x.done && x.y < L.y), T = D.tot, w = D.cur || {}, run = (w.d || []).length > 1;
    const wins = fin.filter(x => x.avg > x.b.SPY).length, hits = fin.reduce((a, x) => a + x.beat, 0), cnt = fin.reduce((a, x) => a + x.n, 0);
    const pct = v => `${v >= 1 ? "+" : "−"}${Math.abs((v - 1) * 100).toFixed(1)}%`, usd = v => "$" + v.toFixed(v < 2 ? 1 : 0) + "", usd2 = v => "$" + v.toFixed(2);
    const a = [["p", "His list", w.p], ["SPY", "S&amp;P 500", w.s], ["QQQ", "Nasdaq-100", w.q]], b = [["p", "His lists", D.hist.p], ["SPY", "S&amp;P 500", D.hist.SPY], ["QQQ", "Nasdaq-100", D.hist.QQQ]];
    const nm = (x, i) => esc(x.n[i]);
    el.innerHTML = `
      <div class="panel"><h2>Dan Niles: Top 5 for ${L.y}</h2>
        <p class="nl-p">Dan Niles runs Niles Investment Management and publishes five picks each New Year, meant for people who buy once and hold for the year. Equal weight, scored from the ${day(cur.from)} close with dividends. His reasons are summarized in our words; the comments and the view are ours.</p>
        <div class="nl-kp"><div><small>${L.y} so far</small><b>${pc(cur.avg)}</b></div><div><small>S&amp;P 500</small><b>${pc(cur.b.SPY)}</b></div><div><small>Ahead or behind</small><b>${pc(cur.avg - cur.b.SPY)}</b></div><div><small>Picks beating the S&amp;P</small><b>${run ? cur.beat + " of 5" : "—"}</b></div><div><small>Prices to</small><b class="s">${day(D.asOf)}</b></div></div>
        ${run ? chart("a", w.d, a, pct) : `<p class="nl-n">The tracker starts at the ${day(cur.from)} close. The chart appears after the first trading day of ${L.y}.</p>`}
        <div class="nl-sc"><table class="nl-t"><thead><tr><th>Pick</th><th>Last</th><th>Since start</th><th>1 month</th><th>12 months</th><th>From high</th><th>Against 200-day</th><th>Price/earnings (next year)</th></tr></thead><tbody>
        ${L.t.map((t, i) => { const n = now[t] || {}, cash = t === "BIL"; return `<tr><td><b>${nm(L, i)}</b> <small>${cash ? "fund BIL" : t}</small></td><td>$${ok(n.px) ? n.px.toFixed(2) : "—"}</td><td>${pc(cur.r[t])}</td><td>${pc(n.m1)}</td><td>${pc(n.y1)}</td><td>${cash ? "—" : pc(n.h52, 0)}</td><td>${cash ? "—" : pc(n.v200, 0)}</td><td>${ok(n.fpe) ? n.fpe.toFixed(0) : "—"}</td></tr>`; }).join("")}</tbody></table></div>
        <div class="nl-w">${L.t.map((t, i) => `<div><h3>${nm(L, i)}</h3><p><b>He says:</b> ${esc(K.why[t][0])}</p><p><b>We add:</b> ${esc(K.why[t][1])}</p></div>`).join("")}</div>
        <p class="nl-v">${esc(K.view)}</p></div>
      <div class="panel"><h2>Between the lines</h2><div class="nl-w">${K.points.map(x => `<div><h3>${esc(x[0])}</h3><p>${esc(x[1])}</p></div>`).join("")}</div></div>
      <div class="panel"><h2>His record, ${fin[0].y}–${fin.at(-1).y}</h2>
        <div class="nl-kp"><div><small>His lists, a year</small><b>${pc(T.p.yr)}</b></div><div><small>S&amp;P 500, a year</small><b>${pc(T.SPY.yr)}</b></div><div><small>Nasdaq-100, a year</small><b>${pc(T.QQQ.yr)}</b></div><div><small>Years ahead of the S&amp;P</small><b>${wins} of ${fin.length}</b></div><div><small>Picks ahead of the S&amp;P</small><b>${hits} of ${cnt}</b></div></div>
        ${chart("b", D.hist.d, b, v => "$" + (v % 1 ? v.toFixed(1) : v), true)}
        <p class="nl-n">Value of $1 from the end of 2019, equal weight, reset each New Year, before costs and tax. Each step up is an equal percentage.</p>
        <div class="nl-sc"><table class="nl-t"><thead><tr><th>Year</th><th>His list</th><th>S&amp;P 500</th><th>Ahead</th><th>Nasdaq-100</th><th>Worst fall</th><th class="w">The five picks</th></tr></thead><tbody>
        ${fin.slice().reverse().map(x => { const l = K.lists.find(z => z.y === x.y); return `<tr><td><a href="${esc(l.src)}" target="_blank" rel="noopener">${x.y}</a></td><td><b>${pc(x.avg)}</b></td><td>${pc(x.b.SPY)}</td><td>${pc(x.avg - x.b.SPY)}</td><td>${pc(x.b.QQQ)}</td><td>${pc(x.dd, 0)}</td><td class="w">${l.t.map((t, i) => `<span>${nm(l, i)} ${pc(x.r[t], 0)}</span>`).join("")}</td></tr>`; }).join("")}</tbody></table></div>
        <div class="nl-sc"><table class="nl-t nl-r"><thead><tr><th>Risk</th><th>His lists</th><th>S&amp;P 500</th><th>Nasdaq-100</th></tr></thead><tbody>
        <tr><td>Yearly swing (volatility)</td>${["p", "SPY", "QQQ"].map(k => `<td>${(T[k].vol * 100).toFixed(0)}%</td>`).join("")}</tr><tr><td>Deepest fall</td>${["p", "SPY", "QQQ"].map(k => `<td>${pc(T[k].dd, 0)}</td>`).join("")}</tr><tr><td>Total gain</td>${["p", "SPY", "QQQ"].map(k => `<td>${pc(T[k].tot, 0)}</td>`).join("")}</tr></tbody></table></div>
        ${K.lists.filter(x => x.note).map(x => `<p class="nl-n">${x.y}: ${esc(x.note)}</p>`).join("")}
        <p class="nl-n">Cash is scored as the T-bill fund BIL. This is the record of his public yearly lists, not of his fund, whose results are not public. Updated each weekday evening. Research only, not advice.</p></div>`;
    if (run) hover(el, "a", w.d, a, pct);
    hover(el, "b", D.hist.d, b, usd2);
  }
  async function show() {
    const el = document.getElementById("tab-niles");
    if (K) return render();
    try {
      [K, D] = await Promise.all(["picks", "live"].map(f => fetch(`data/niles/${f}.json?d=${new Date().toISOString().slice(0, 13)}`).then(r => { if (!r.ok) throw 0; return r.json(); })));
      render();
    } catch (e) { K = null; el.innerHTML = `<div class="panel">This tab could not load its data. Please reload the page.</div>`; }
  }
  return { show, chart, hover };
})();
