/* Stock Picker tab: ranked list of the SEC coverage set on seven themes (data/sec/pick.json, built nightly). */
"use strict";
const PICK = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  let D = null, grp = "all", hideFlag = false, q = "", sort = { k: "rank", dir: 1 }, built = false;
  const VARS = {
    Value: "forward and trailing earnings yield, free-cash-flow yield, gap to intrinsic value",
    Quality: "return on capital (return on equity for financials), gross margin, Piotroski F-score, Beneish M-score, moat score, net share issuance",
    Growth: "revenue and EPS growth (reported), consensus revenue and EPS growth next year",
    Momentum: "12-month and 6-month price return, skipping the latest month",
    Sentiment: "earnings surprises over 4 quarters, share of beats, 3-month change in analyst ratings",
    Risk: "12-month volatility (lower scores higher)",
    Positioning: "short interest as % of float and its 3-month change (lower scores higher), change in 13F holder count",
  };
  const heat = v => !ok(v) ? `<td class="flat">—</td>` : `<td><span class="pheat" style="background:${v >= 80 ? "rgba(52,194,137,.55)" : v >= 60 ? "rgba(52,194,137,.25)" : v >= 40 ? "rgba(255,255,255,.06)" : v >= 20 ? "rgba(224,106,80,.25)" : "rgba(224,106,80,.55)"}">${v}</span></td>`;
  const big = v => !ok(v) ? "—" : v >= 1e12 ? (v / 1e12).toFixed(2) + "T" : (v / 1e9).toFixed(0) + "B";

  function shell() {
    const el = $("tab-picker");
    el.innerHTML = `<div class="ctrls">
        <input id="pkSearch" placeholder="filter ticker or name…" style="background:var(--panel-2);border:1px solid var(--line);color:var(--txt);border-radius:7px;padding:7px 10px;font-family:var(--mono);font-size:12px;width:190px;outline:none">
        <span id="pkGroups" style="display:flex;gap:6px;flex-wrap:wrap"></span>
        <span class="chip" id="pkFlag">Hide red flags</span>
        <span class="srcbadge" id="pkCap" style="margin-left:auto"></span></div>
      <div class="panel" style="padding:0;overflow:hidden"><div style="overflow:auto;max-height:74vh"><table id="pkTbl"></table></div></div>
      <div class="panel" id="pkNotes"></div>`;
    $("pkSearch").oninput = e => { q = e.target.value.toUpperCase(); table(); };
    $("pkFlag").onclick = () => { hideFlag = !hideFlag; $("pkFlag").classList.toggle("on", hideFlag); table(); };
  }

  function groups() {
    const gs = [...new Map(D.rows.map(r => [r.grp, r.grpLabel || r.grp])).entries()].sort((a, b) => a[1].localeCompare(b[1]));
    $("pkGroups").innerHTML = [["all", "All"], ...gs].map(([g, l]) => `<span class="chip ${g === grp ? "on" : ""}" data-g="${esc(g)}">${esc(l)}</span>`).join("");
    $("pkGroups").querySelectorAll("[data-g]").forEach(c => c.onclick = () => { grp = c.dataset.g; groups(); table(); });
  }

  function table() {
    let rows = D.rows.filter(r => (grp === "all" || r.grp === grp) && (!hideFlag || !(r.flags || []).length) &&
      (!q || r.t.includes(q) || (r.n || "").toUpperCase().includes(q)));
    const kf = { rank: r => r.rank ?? 9999, t: r => r.t, score: r => r.score ?? -1, sectorPct: r => r.sectorPct ?? -1, mcap: r => r.mcap ?? 0,
      mom12: r => r.mom12 ?? -9, fpe: r => ok(r.fpe) && r.fpe > 0 ? r.fpe : 9999 }[sort.k] || (r => (r.themes || {})[sort.k] ?? -1);
    rows.sort((a, b) => { const va = kf(a), vb = kf(b); return typeof va === "string" ? sort.dir * va.localeCompare(vb) : sort.dir * (va - vb); });
    const ar = k => sort.k === k ? (sort.dir < 0 ? " ▼" : " ▲") : "";
    const th = (k, l, left) => `<th data-k="${k}" style="cursor:pointer${left ? ";text-align:left" : ""}">${l}${ar(k)}</th>`;
    let h = `<thead><tr>${th("rank", "#")}${th("t", "Ticker", 1)}<th style="text-align:left">Company</th>${th("mcap", "Mkt cap")}${th("score", "Score")}${th("sectorPct", "In sector")}` +
      D.themes.map(t => th(t, t)).join("") + `${th("mom12", "12-1 mom")}${th("fpe", "Fwd P/E")}<th style="text-align:left">Flags</th></tr></thead><tbody>`;
    rows.forEach(r => {
      const nth = D.themes.filter(t => ok((r.themes || {})[t])).length;
      h += `<tr data-t="${esc(r.t)}" style="cursor:pointer"><td class="flat">${r.rank ?? "—"}</td><td style="text-align:left"><b>${esc(r.t)}</b></td>
        <td style="text-align:left;white-space:normal;max-width:220px;font-family:var(--ui)">${esc(r.n)}<div class="flat" style="font-size:10px">${esc(r.grpLabel || r.grp)}</div></td>
        <td class="flat">${big(r.mcap)}</td><td><b>${r.score ?? "—"}</b>${nth < D.themes.length ? `<div class="flat" style="font-size:9.5px">${nth}/${D.themes.length} themes</div>` : ""}</td>${heat(r.sectorPct)}` +
        D.themes.map(t => heat((r.themes || {})[t])).join("") +
        `<td class="${ok(r.mom12) ? (r.mom12 >= 0 ? "pos" : "neg") : "flat"}">${ok(r.mom12) ? (r.mom12 * 100).toFixed(0) + "%" : "—"}</td>
        <td>${ok(r.fpe) && r.fpe > 0 ? r.fpe.toFixed(1) : "—"}</td>
        <td style="text-align:left;white-space:normal;max-width:260px;font-family:var(--ui);font-size:10.5px" class="neg">${(r.flags || []).map(esc).join("<br>")}</td></tr>`;
    });
    $("pkTbl").innerHTML = h + "</tbody>";
    $("pkCap").textContent = `${rows.length} of ${D.n} · updated ${D.updated.slice(0, 10)}`;
    $("pkTbl").querySelectorAll("th[data-k]").forEach(t => t.onclick = () => { const k = t.dataset.k; if (sort.k === k) sort.dir *= -1; else { sort.k = k; sort.dir = (k === "rank" || k === "t" || k === "fpe") ? 1 : -1; } table(); });
    $("pkTbl").querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => window.BMR_PICK_OPEN(tr.dataset.t));
  }

  function notes() {
    $("pkNotes").innerHTML = `<h2>How to read it</h2><p class="cap" style="margin-bottom:8px">Scores are percentiles (100 = best in the coverage set). Each theme is ranked inside its sector group, so a bank is compared with banks. "In sector" is the overall score's rank within the sector. A name with fewer themes (for example no price history yet) is ranked on what is available. Red flags are shown next to the rank, not blended into it.</p>
      <table>${D.themes.map(t => `<tr><td style="font-family:var(--ui);width:110px"><b>${t}</b></td><td style="text-align:left;white-space:normal;font-family:var(--ui)" class="flat">${VARS[t] || ""}</td></tr>`).join("")}</table>
      <p class="note">Coverage: companies above $100bn plus AI names, from SEC filings, Yahoo estimates, FINRA short interest and SEC 13F data. Ranks are a screen for further work, not a recommendation, and have not yet been tested against forward returns. Not investment advice.</p>`;
  }

  async function show() {
    if (!built) { shell(); built = true; }
    if (!D) {
      try { const r = await fetch("data/sec/pick.json", { cache: "no-cache" }); D = await r.json(); }
      catch (e) { $("pkTbl").innerHTML = `<tbody><tr><td class="flat" style="padding:16px">Ranking not built yet — it is produced by the nightly SEC run.</td></tr></tbody>`; return; }
      groups(); notes();
    }
    table();
  }
  return { show };
})();
