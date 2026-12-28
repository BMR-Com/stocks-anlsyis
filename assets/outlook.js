/* 2027 Outlook tab: what banks, managers and hedge funds expect. Static text in data/outlook/outlook.json (own-words summaries, links at the bottom). */
"use strict";
const OUTL = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const day = d => { const [y, m, x] = (d || "").split("-"); return y ? `${x ? +x + " " : ""}${MON[m - 1]} ${y}` : ""; };
  const COLS = [["spx", "S&P 500, end-2027"], ["us", "US stocks"], ["eu", "Europe stocks"], ["jp", "Japan stocks"], ["em", "Emerging markets"], ["y10", "US 10-year, end-2027"], ["fed", "Fed rate"], ["dur", "Government bonds"], ["cr", "Corporate credit"], ["usd", "US dollar"], ["gold", "Gold"], ["oil", "Oil (Brent)"], ["gdp", "US growth 2027"]];
  const READ = { report: "Read in the firm's report", page: "Read in extract from the firm's page or PDF", press: "From news coverage or a press release" };
  const CL = { "+": "p", "-": "m", "=": "e" }, SG = { "+": "▲", "-": "▼", "=": "●" }, SW = { "+": "Positive", "-": "Negative", "=": "Neutral or mixed" };
  let D = null, grp = "all";
  const med = a => { a = [...a].sort((x, y) => x - y); const n = a.length, h = n >> 1; return n % 2 ? a[h] : (a[h - 1] + a[h]) / 2; };
  const nums = k => D.firms.filter(f => k in f.num).map(f => [f.num[k], f.n]);
  const cnt = (k, F = D.firms) => { const c = { "+": 0, "=": 0, "-": 0, n: 0 }; F.forEach(f => { const s = f.c[k] && f.c[k][0]; if (s) { c[s]++; c.n++; } }); return c; };
  const RG = [["spx", "S&P 500", v => Math.round(v).toLocaleString("en-US")], ["y10", "US 10-year", v => v.toFixed(2) + "%"], ["gold", "Gold", v => "$" + Math.round(v).toLocaleString("en-US")], ["oil", "Brent oil", v => "$" + v.toFixed(0)], ["eur", "EUR/USD", v => v.toFixed(2)]];

  function points() {
    const m = D.mkt, S = nums("spx").map(x => x[0]), g = med(nums("gold").map(x => x[0])), c = Object.fromEntries(["us", "eu", "jp", "em", "usd", "gold"].map(k => [k, cnt(k)]));
    return [
      `<b>Stocks up, but modestly.</b> The middle S&amp;P 500 target is ${RG[0][2](med(S))}, about ${Math.round((med(S) / m.spx - 1) * 100)}% above its level on ${day(m.asOf)}. The range runs from ${RG[0][2](Math.min(...S))} (J.P. Morgan) to ${RG[0][2](Math.max(...S))} (Deutsche Bank Research).`,
      `<b>Spread out from US tech.</b> ${c.jp["+"]} of ${c.jp.n} firms with a view like Japan, ${c.em["+"]} of ${c.em.n} like emerging markets and ${c.eu["+"]} of ${c.eu.n} like Europe, against ${c.us["+"]} of ${c.us.n} for the US.`,
      `<b>Yields ease only a little.</b> The middle 10-year forecast is ${med(nums("y10").map(x => x[0])).toFixed(2)}%, against ${m.y10.toFixed(2)}% now. Fed views run from no more hikes to a 5% peak.`,
      `<b>The dollar is the biggest split.</b> ${c.usd["-"]} expect it to weaken and ${c.usd["+"]} to hold up or rise. J.P. Morgan has EUR/USD at 1.05 and ING at 1.18.`,
      `<b>Nobody here is negative on gold.</b> The middle target is $${Math.round(g).toLocaleString("en-US")}, about ${Math.round((g / m.gold - 1) * 100)}% above its price on that day, after a year in which it fell. When everyone agrees, a surprise hurts more.`,
      `<b>Two risks appear almost everywhere:</b> AI spending that doesn't pay off, and another oil shock from the Iran conflict. The French election in April comes next.`,
      `<b>The dissenters are worth reading:</b> Man Group (US stagflation), PGIM (oil at $90–120, Fed at 5%), Paul Tudor Jones (a flood of new shares) and Stanley Druckenmiller (betting against copper).`
    ].map(t => `<li>${t}</li>`).join("");
  }
  function ranges() {
    return RG.map(([k, l, f]) => {
      const a = nums(k), t = D.mkt[k], v = a.map(x => x[0]).concat(t), lo = Math.min(...v), hi = Math.max(...v), p = x => 2 + 96 * (x - lo) / (hi - lo);
      return `<div class="ol-rg"><div class="n">${l}<small>middle ${f(med(a.map(x => x[0])))}</small></div><div class="ol-ax" role="img" aria-label="${l}: forecasts from ${f(Math.min(...a.map(x => x[0])))} to ${f(Math.max(...a.map(x => x[0])))}, now ${f(t)}">` +
        a.map(([x, n]) => `<i style="left:${p(x).toFixed(1)}%" title="${esc(n)}: ${f(x)}"></i>`).join("") + `<u style="left:${p(t).toFixed(1)}%" title="Now: ${f(t)}"></u><em style="left:0">${f(lo)}</em><em style="right:0">${f(hi)}</em></div></div>`;
    }).join("");
  }
  const cell = v => !v ? `<td class="x">–</td>` : v[0] ? `<td class="${CL[v[0]]}"><b title="${SW[v[0]]}" aria-label="${SW[v[0]]}">${SG[v[0]]}</b>${esc(v[1])}</td>` : `<td>${esc(v[1])}</td>`;
  const groups = () => [...new Set(D.firms.map(f => f.g))];
  function table() {
    const T = D.firms.filter(f => Object.keys(f.c).length && (grp === "all" || f.g === grp));
    let h = `<thead><tr><th scope="col">Firm</th>${COLS.map(c => `<th scope="col">${esc(c[1])}</th>`).join("")}</tr></thead><tbody>`;
    groups().forEach(g => { const R = T.filter(f => f.g === g); if (!R.length) return;
      h += `<tr class="g"><th scope="rowgroup">${esc(g)}</th><td colspan="${COLS.length}"></td></tr>` + R.map(f => `<tr><th scope="row"><a href="#outlook/${f.id}">${esc(f.n)}${f.read === "press" ? " †" : ""}</a></th>${COLS.map(c => cell(f.c[c[0]])).join("")}</tr>`).join(""); });
    h += `</tbody><tfoot><tr><th>Count, or middle forecast</th>${COLS.map(([k]) => {
      if (k === "spx" || k === "y10") { const a = T.filter(f => k in f.num).map(f => f.num[k]); return `<td>${a.length ? RG.find(r => r[0] === k)[2](med(a)) : "–"}</td>`; }
      const c = cnt(k, T); return `<td>${c.n ? `▲${c["+"]} ●${c["="]} ▼${c["-"]}` : ""}</td>`; }).join("")}</tr></tfoot>`;
    $("olTbl").innerHTML = h;
    $("olChips").innerHTML = [["all", "All firms"], ...groups().map(g => [g, g])].map(([k, l]) => `<span class="chip ${k === grp ? "on" : ""}" role="button" tabindex="0" data-g="${esc(k)}">${esc(l)}</span>`).join("");
  }
  const card = f => `<article class="ol-c" id="ol-${f.id}"><h4>${esc(f.n)}</h4><div class="t">${esc(f.title)}${f.d ? " · " + day(f.d) : ""}</div><p>${esc(f.s)}</p><p class="rk"><b>Main risk:</b> ${esc(f.risk)}</p><div class="f"><span>${READ[f.read]}</span><a href="${esc(f.u)}" target="_blank" rel="noopener">Open source</a></div></article>`;
  function draw() {
    const F = D.firms;
    $("tab-outlook").innerHTML = `
      <h2 class="ol-h" style="margin-top:4px">2027 outlook: ${F.length} views from banks, managers and hedge funds</h2>
      <p class="ol-sub">One table, a short summary of each, and links to the originals at the bottom. Most were written in November and early December 2026, so later news may have changed them. Collected ${day(D.updated)}.</p>
      <div class="ol-top"><div class="panel"><h3>What stands out</h3><ul class="ol-pts">${points()}</ul></div>
      <div class="panel"><h3>How far apart the forecasts are</h3>${ranges()}<div class="ol-key"><span style="--k:var(--brand)">one firm's forecast</span><span class="nowk" style="--k:var(--gold)">level on ${day(D.mkt.asOf)}</span></div>
      <p class="note" style="margin:10px 0 0">Oil mixes year-end and average forecasts. Midpoints are used where a firm gave a range. Other S&amp;P 500 targets in the press: UBS equity research 8,900, Barclays 8,700, Jefferies 8,200, Capital Economics 6,500.</p></div></div>
      <h2 class="ol-h">All firms by asset class</h2>
      <p class="ol-sub">▲ positive or overweight, ● neutral or mixed, ▼ negative or underweight. The marks are our reading of each firm's words, since firms use different scales. Plain text is a forecast with no clear lean. † means the figure, or the whole row if it follows a firm's name, comes from news coverage or a press release. A dash means we found no view. Scroll sideways for more.</p>
      <div class="ctrls" id="olChips"></div><div class="ol-wrap" tabindex="0" aria-label="Views by asset class"><table id="olTbl"></table></div>
      <h2 class="ol-h">Summary of each outlook</h2>
      ${groups().map(g => `<div class="ol-gh">${esc(g)}</div><div class="ol-grid">${F.filter(f => f.g === g).map(card).join("")}</div>`).join("")}
      <h2 class="ol-h">Links</h2>
      <ul class="ol-src">${F.map(f => `<li><b>${esc(f.n)}</b><br><a href="${esc(f.u)}" target="_blank" rel="noopener">${esc(f.title)}</a>${f.more.map(m => `<br><a href="${esc(m[1])}" target="_blank" rel="noopener">${esc(m[0])}</a>`).join("")}</li>`).join("")}</ul>
      <p class="note">Summaries are in our own words and leave a lot out, so read the original before acting on it. These firms sell investments and advice, and year-ahead forecasts often miss: Goldman says 2026 world inflation will end 1.3 points above what it forecast a year ago. Not found: a 2027 outlook from S&amp;P Global Market Intelligence (only a webinar) or from Bridgewater. Research only, not investment advice.</p>`;
    table();
    const act = e => { const c = e.target.closest("[data-g]"); if (!c || (e.type === "keydown" && e.key !== "Enter" && e.key !== " ")) return; e.preventDefault(); grp = c.dataset.g; table(); };
    $("olChips").addEventListener("click", act); $("olChips").addEventListener("keydown", act);
  }
  function jump() { const id = location.hash.split("/")[1], el = id && $("ol-" + id); document.querySelectorAll(".ol-c.hit").forEach(x => x.classList.remove("hit")); if (el) { el.classList.add("hit"); el.scrollIntoView({ block: "start" }); } }
  async function show() {
    if (!D) {
      try { const r = await fetch("data/outlook/outlook.json", { cache: "no-cache" }); if (!r.ok) throw 0; D = await r.json(); }
      catch (e) { $("tab-outlook").innerHTML = `<p class="note">The outlook data did not load. Please refresh the page.</p>`; return; }
      draw(); window.addEventListener("hashchange", () => { if (location.hash.startsWith("#outlook")) jump(); });
    }
    jump();
  }
  return { show };
})();
