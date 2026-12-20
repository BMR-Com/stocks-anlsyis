/* Fundamentals tab: one-screen fundamental snapshot for the selected watchlist symbol.
   Combines the Yahoo snapshot (data/<SYM>.extra.json, from ta_engine.py) with the SEC layer where the company is covered
   (data/sec/an/<T>.json analytics, data/sec/rep/<T>.json valuation report, data/sec/rep/index.json).
   Every number is shown with its as-of date; numbers are compared with the sector median and the company's own 10-year range. */
"use strict";
const FUND = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const big = v => !ok(v) ? "—" : (v < 0 ? "−$" : "$") + (Math.abs(v) >= 1e12 ? (Math.abs(v) / 1e12).toFixed(2) + "T" : Math.abs(v) >= 1e9 ? (Math.abs(v) / 1e9).toFixed(2) + "B" : Math.abs(v) >= 1e6 ? (Math.abs(v) / 1e6).toFixed(1) + "M" : Math.abs(v).toFixed(0));
  const pct = (v, d = 1) => !ok(v) ? "—" : (v * 100).toFixed(d) + "%";
  const spct = (v, d = 1) => !ok(v) ? "—" : (v > 0 ? "+" : "") + (v * 100).toFixed(d) + "%";
  const x = (v, d = 1) => !ok(v) ? "—" : (+v).toFixed(d) + "×";
  const n = (v, d = 2) => !ok(v) ? "—" : (+v).toFixed(d);
  const cls = v => !ok(v) ? "flat" : v > 0 ? "pos" : v < 0 ? "neg" : "flat";
  const med = a => { const b = a.filter(ok).map(Number).sort((p, q) => p - q); if (!b.length) return null; const m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; };
  const daysOld = s => { const t = Date.parse(s); return Number.isFinite(t) ? (Date.now() - t) / 864e5 : null; };
  const J = async p => { try { const r = await fetch(p, { cache: "no-cache" }); if (!r.ok) return null; const t = await r.text(); return JSON.parse(t.replace(/-?\bInfinity\b|\bNaN\b/g, "null")); } catch (e) { return null; } };
  const SEC = {}; let RIDX;

  async function secFor(t) {
    if (!(t in SEC)) {
      if (RIDX === undefined) RIDX = await J("data/sec/rep/index.json");
      const row = ((RIDX && RIDX.rows) || []).find(r => r.t === t) || null;
      SEC[t] = row ? { row, an: await J(`data/sec/an/${t}.json`), rep: await J(`data/sec/rep/${t}.json`) } : null;
    }
    return SEC[t];
  }

  /* older extra.json files (before the unit fix) carry dividendYield in percent and debt/equity in percent */
  function normalise(f, legacy) {
    f = Object.assign({}, f);
    if (legacy) {
      if (ok(f.dividendYield)) f.dividendYield = f.dividendYield / 100;
      if (ok(f.debtToEquity)) f.debtToEquity = f.debtToEquity / 100;
      if (ok(f.freeCashflow) && ok(f.marketCap)) f.fcfYield = f.freeCashflow / f.marketCap;
      if (ok(f.totalCash) && ok(f.totalDebt)) f.netCash = f.totalCash - f.totalDebt;
    }
    return f;
  }

  /* tile: [label, value, sub, tone]  tone: "good" | "bad" | "" */
  const tile = ([k, v, sub, tone]) => `<div class="stat"><div class="k">${k}</div><div class="v ${tone === "good" ? "pos" : tone === "bad" ? "neg" : ""}">${v}</div>${sub ? `<div class="fsub">${sub}</div>` : ""}</div>`;
  const sec = (title, tiles, note) => tiles.length ? `<div class="sechead">${title}</div><div class="fgrid">${tiles.map(tile).join("")}</div>${note ? `<p class="note">${note}</p>` : ""}` : "";
  const vsMed = (v, m, higherBetter = true, fmt = pct) => {
    if (!ok(v) || !ok(m)) return ["", ""];
    const better = higherBetter ? v > m : v < m;
    return [`sector median ${fmt(m)}`, Math.abs(v - m) / (Math.abs(m) || 1) < 0.05 ? "" : better ? "good" : "bad"];
  };

  function perf(c) {
    if (!c || !c.length) return [];
    const last = c.at(-1).close, at = d => { const t = Date.parse(last && c.at(-1).time) - d * 864e5; const b = c.find(k => Date.parse(k.time) >= t); return b ? b.close : null; };
    const y0 = c.find(k => k.time >= c.at(-1).time.slice(0, 4) + "-01-01");
    const hi = Math.max(...c.map(k => k.high)), lo = Math.min(...c.map(k => k.low));
    const r = p => ok(p) && p ? last / p - 1 : null;
    return [["1 month", spct(r(at(30))), "", ""], ["3 months", spct(r(at(91))), "", ""], ["Year to date", spct(r(y0 && y0.close)), "", ""],
      ["12 months", spct(r(c[0].close)), `since ${c[0].time}`, ""], ["From 12m high", spct(r(hi)), `high $${n(hi)}`, ""], ["From 12m low", spct(r(lo)), `low $${n(lo)}`, ""]]
      .map(t => (t[3] = /^\+/.test(t[1]) ? "good" : /^-/.test(t[1]) ? "bad" : "", t));
  }

  function verdict(s, price) {
    const r = s.rep || {}, v = r.val || {}, row = s.row;
    if (!row || row.status !== "ok" || !ok(row.fv)) return "";
    const up = ok(row.upside) ? row.upside : (ok(price) ? row.fv / price - 1 : null);
    const sc = row.score || {};
    const bars = Object.entries(sc).map(([k, val]) => `<div class="fsc"><span>${esc(k)}</span><i><b style="width:${ok(val) ? val : 0}%;background:${val >= 67 ? "var(--up)" : val >= 34 ? "var(--gold)" : "var(--down)"}"></b></i><em>${ok(val) ? Math.round(val) : "—"}</em></div>`).join("");
    const extreme = ok(up) && Math.abs(up) > 0.75;
    return `<div class="panel fverdict"><div class="fv-l">
        <div class="lbl">Intrinsic value (Damodaran-style, ${esc((v.method || "").toLowerCase())})</div>
        <div class="fv-big num">$${n(row.fv)} <span class="${cls(up)}">${spct(up, 0)}</span></div>
        <div class="fsub">vs price $${n(row.price)} when the report ran · bear $${n(v.bear)} · bull $${n(v.bull)} · uncertainty ${esc(row.unc || "—")} · ${esc(v.starsTxt || "")}</div>
        <div class="fsub">Price implies ${pct(row.implied)} revenue growth a year vs cost of capital ${pct(row.wacc)} · report ${esc((r.updated || "").slice(0, 10))}</div>
        ${extreme ? `<div class="fwarn">Model output is far from the market price. Treat as a sign the growth or margin path is uncertain, not as a target — check the bear case and the inputs.</div>` : ""}
        <button class="fbtn" data-go="report">Full report →</button> <button class="fbtn" data-go="stats">Valuation history →</button>
      </div><div class="fv-r"><div class="lbl">Scorecard (0–100, vs sector)</div>${bars}</div></div>`;
  }

  function kpiTiles(an) {
    const M = an.sectorMed || {}, lowerBetter = { dio: 1, capexi: 0, dil: 1 }, neutral = { rndi: 1, capexi: 1, payout: 1 };
    return (an.kpis || []).map(k => {
      const f = k.kind === "days" ? (v => !ok(v) ? "—" : Math.round(v) + "d") : k.kind === "x" ? x : pct;
      const lb = !!lowerBetter[k.k];
      let [sub, tone] = an.grp === "financials" ? ["", ""] : vsMed(k.v, M[k.k], !lb, f);   // bank medians on gm/roic are not meaningful
      if (neutral[k.k]) tone = "";
      const p = ok(k.pctl10y) ? `${Math.round(k.pctl10y * 100)}th pct of own 10y` : "";
      sub = [sub, p].filter(Boolean).join(" · ");
      return [`${k.l} <span class="flat">(${esc(k.asof || k.src || "")})</span>`, f(k.v), sub, tone];
    });
  }

  function quality(an) {
    const t = [];
    const pio = an.piotroski; if (pio && ok(pio.score)) t.push(["Piotroski F-score", `${pio.score}/${pio.of || 9}`, "8–9 strong · 0–3 weak", pio.score >= 7 ? "good" : pio.score <= 3 ? "bad" : ""]);
    const z = an.altman; if (z && ok(z.z)) t.push(["Altman Z", n(z.z, 1), z.z > 2.99 ? "safe zone (>2.99)" : z.z < 1.81 ? "distress zone (<1.81)" : "grey zone", z.z > 2.99 ? "good" : z.z < 1.81 ? "bad" : ""]);
    const b = an.beneish; if (b && ok(b.m)) {
      const sgi = b.parts && b.parts.SGI;
      t.push(["Beneish M-score", n(b.m), sgi > 1.3 ? `above −1.78 flags risk; sales growth (SGI ${n(sgi)}) inflates it for fast growers` : "above −1.78 flags manipulation risk", b.m > -1.78 ? "bad" : "good"]);
    }
    const mo = an.moat; if (mo && ok(mo.score)) t.push(["Moat score", Math.round(mo.score) + "/100", `${mo.trend || ""} · 3y ago ${Math.round(mo.score_3y_ago || 0)}`, mo.score >= 67 ? "good" : mo.score < 34 ? "bad" : ""]);
    const cy = an.cycle; if (cy && cy.phase) t.push(["Capital cycle", `<span style="font-size:12px">${esc(cy.phase)}</span>`, `ROIC ${pct(cy.roic_3y_ago)} → ${pct(cy.roic_now)}`, cy.tone === "green" ? "good" : cy.tone === "red" ? "bad" : ""]);
    return t;
  }

  function capital(an) {
    const m = an.mgmt || {}; const t = [];
    if (ok(m.share_change_5y)) t.push(["Share count, 5y", spct(m.share_change_5y), m.share_change_5y < 0 ? "net buyback" : "net dilution", m.share_change_5y < 0 ? "good" : m.share_change_5y > 0.05 ? "bad" : ""]);
    if (ok(m.buybacks_5y)) t.push(["Buybacks, 5y", big(m.buybacks_5y), ok(m.implied_buyback_price) ? `avg price ~$${n(m.implied_buyback_price)}` : "", ""]);
    if (ok(m.sbc_offset_share)) t.push(["Buybacks spent offsetting SBC", pct(m.sbc_offset_share, 0), "share of buybacks that only absorbed stock comp", m.sbc_offset_share > 0.5 ? "bad" : ""]);
    if (ok(m.incremental_roic_5y)) t.push(["Incremental ROIC, 5y", pct(m.incremental_roic_5y), "return on new capital", m.incremental_roic_5y > 0.15 ? "good" : m.incremental_roic_5y < 0.06 ? "bad" : ""]);
    if (ok(m.beat_rate)) t.push(["EPS beat rate", pct(m.beat_rate, 0), `${m.beats_n || "—"} quarters · median surprise ${n(m.median_surprise_pct, 1)}%`, m.beat_rate >= 0.75 ? "good" : m.beat_rate < 0.5 ? "bad" : ""]);
    return t;
  }

  function street(f, st, price) {
    const t = [];
    const tu = ok(f.targetMean) && ok(price) ? f.targetMean / price - 1 : null;
    t.push(["Consensus target", ok(f.targetMean) ? "$" + n(f.targetMean) : "—", ok(tu) ? `${spct(tu)} vs last close` + (ok(f.targetLow) && ok(f.targetHigh) ? ` · range $${n(f.targetLow, 0)}–$${n(f.targetHigh, 0)}` : "") : "", ""]);
    t.push(["Rating", esc((f.recommendation || "—").replace("_", " ").toUpperCase()), ok(f.recMean) ? `mean ${n(f.recMean, 1)} (1 buy – 5 sell) · ${f.analysts || "—"} analysts` : (f.analysts ? `${f.analysts} analysts` : ""), ""]);
    if (st) {
      const fy = (st.trend || []).find(r => r.p === "0y"), ny = (st.trend || []).find(r => r.p === "+1y");
      const ch = r => r && ok(r.cur) && ok(r.d90) && r.d90 ? r.cur / r.d90 - 1 : null;
      [["This-year EPS est., 90d change", fy], ["Next-year EPS est., 90d change", ny]].forEach(([l, r]) => { if (r) { const c = ch(r); t.push([l, spct(c), `now ${n(r.cur)} · 30d ago ${n(r.d30)}`, c > 0.01 ? "good" : c < -0.01 ? "bad" : ""]); } });
      const rv = (st.rev || []).find(r => r.p === "0y") || (st.rev || [])[0];
      if (rv) { const net = (rv.up30 || 0) - (rv.dn30 || 0); t.push(["EPS revisions, 30d", `${rv.up30 ?? 0}↑ ${rv.dn30 ?? 0}↓`, `net ${net > 0 ? "+" : ""}${net} (${rv.p})`, net > 0 ? "good" : net < 0 ? "bad" : ""]); }
      const a = st.actions90; if (a) t.push(["Rating changes, 90d", `${a.up}↑ ${a.down}↓`, `${a.init} initiations · targets ${st.ptRaised90 ?? 0} raised / ${st.ptLowered90 ?? 0} cut`, a.up > a.down ? "good" : a.down > a.up ? "bad" : ""]);
    }
    return t;
  }

  function etf(e, f, chart) {
    const d = e.fund || {};
    let h = sec("Fund", [["Category", esc(d.category || "—"), esc(d.family || ""), ""], ["Assets", big(d.aum), "", ""], ["Expense ratio", pct(d.expenseRatio, 2), "", ""],
      ["Yield", pct(d.yield != null ? d.yield : f.dividendYield, 2), "", ""], ["P/E (holdings)", n(f.trailingPE, 1), "", ""], ["Beta", n(f.beta), "", ""]].filter(r => r[1] !== "—" || r[0] === "Assets"));
    h += sec("Price performance", perf(chart.candles));
    if ((d.holdings || []).length) h += `<div class="sechead">Top holdings</div><div class="panel" style="padding:6px 10px"><table><thead><tr><th>Ticker</th><th style="text-align:left">Name</th><th>Weight</th></tr></thead><tbody>${d.holdings.map(r => `<tr><td><b>${esc(r.t)}</b></td><td style="text-align:left">${esc(r.n)}</td><td>${pct(r.w, 2)}</td></tr>`).join("")}</tbody></table></div>`;
    const sw = Object.entries(d.sectors || {}).sort((a, b) => b[1] - a[1]);
    if (sw.length) h += `<div class="sechead">Sector weights</div><div class="panel">${sw.map(([k, v]) => `<div class="fsc"><span>${esc(k.replace(/_/g, " "))}</span><i><b style="width:${Math.min(100, v * 100 / sw[0][1])}%;background:var(--blue)"></b></i><em>${pct(v)}</em></div>`).join("")}</div>`;
    if (!e.fund) h += `<p class="note">Fund holdings, sector weights and expense ratio arrive with the next data run.</p>`;
    return h;
  }

  async function render(sym, data) {
    const body = $("fundBody"); if (!body) return;
    const e = data.extra || {}, chart = data.chart || {};
    const legacy = !e.asOf;
    const f = normalise(e.fundamentals || {}, legacy);
    const price = ok(f.price) ? f.price : (chart.candles && chart.candles.length ? chart.candles.at(-1).close : null);
    const asOf = e.asOf || chart.asOf || "";
    const age = daysOld(asOf);
    const isEtf = ["ETF", "MUTUALFUND"].includes((f.quoteType || "").toUpperCase()) || ["SPY", "QQQ", "IWM", "DIA"].includes(sym);
    let h = `<div class="fhead"><div><b style="font-size:16px">${esc(sym)}</b> <span class="flat">${esc([f.sector, f.industry].filter(Boolean).join(" · "))}</span></div>
      <div class="flat num" style="font-size:11px">Yahoo snapshot as of ${esc(asOf.slice(0, 10) || "—")}${age > 3 ? ` <span class="neg">(${Math.round(age)} days old)</span>` : ""}</div></div>`;
    if (isEtf) { body.innerHTML = h + etf(e, f, chart) + `<p class="note">Source: Yahoo Finance fund data; performance from daily closes.</p>`; return; }

    const s = await secFor(sym);
    if (s) h += verdict(s, price);

    // valuation — vs peer medians from the SEC peer set where covered
    const peers = s && s.an && s.an.peers ? s.an.peers.filter(p => p.t !== sym) : [];
    const pm = k => med(peers.map(p => p[k]));
    const peerSub = (v, m) => ok(m) ? [`peer median ${x(m)}`, ok(v) ? (v < m * 0.9 ? "good" : v > m * 1.1 ? "bad" : "") : ""] : ["", ""];
    const [pS, pT] = peerSub(f.trailingPE, pm("pe")), [fS, fT] = peerSub(f.forwardPE, pm("fpe"));
    h += sec("Valuation", [
      ["Market cap", big(f.marketCap), ok(f.enterpriseValue) ? `EV ${big(f.enterpriseValue)}` : "", ""],
      ["P/E, trailing", x(f.trailingPE), pS, pT], ["P/E, forward", x(f.forwardPE), fS, fT],
      ["EV / EBITDA", x(f.evToEbitda), "", ""], ["EV / sales", x(f.evToRevenue || f.priceToSales), ok(f.evToRevenue) ? "" : "price / sales", ""],
      ["Price / book", x(f.priceToBook), "", ""],
      ["FCF yield", pct(f.fcfYield), "free cash flow / market cap", ok(f.fcfYield) ? (f.fcfYield > 0.05 ? "good" : f.fcfYield < 0.015 ? "bad" : "") : ""],
      ["Dividend yield", pct(f.dividendYield, 2), ok(f.fiveYearAvgDividendYield) ? `5y avg ${pct(f.fiveYearAvgDividendYield, 2)} · payout ${pct(f.payoutRatio, 0)}` : `payout ${pct(f.payoutRatio, 0)}`, ""],
    ], peers.length ? `Peers: ${esc(peers.slice(0, 12).map(p => p.t).join(", "))}${peers.length > 12 ? "…" : ""}` : "");

    if (s && s.an) {
      h += sec("Growth, margins and returns — SEC filings", kpiTiles(s.an), "Green/red = better/worse than the sector median by more than 5%. Percentile = where today sits in the company's own last 10 years.");
      h += sec("Quality and risk checks", quality(s.an));
      const fl = (s.an.flags || []).filter(r => r.sev !== "low").slice(0, 6);
      if (fl.length) h += `<div class="panel" style="padding:10px 14px">${fl.map(r => `<div class="fflag"><span class="tag2 ${r.sev === "high" ? "p" : ""}" style="${r.sev === "med" ? "background:rgba(210,169,63,.14);color:var(--gold)" : ""}">${esc(r.sev)}</span> <b>${esc(r.area)}</b> — ${esc(r.msg)}</div>`).join("")}</div>`;
      h += sec("Capital allocation", capital(s.an));
    } else {
      h += sec("Growth, margins and returns — Yahoo (trailing 12 months)", [
        ["Revenue growth", spct(f.revenueGrowth), "latest quarter, year on year", cls(f.revenueGrowth) === "pos" ? "good" : cls(f.revenueGrowth) === "neg" ? "bad" : ""],
        ["Earnings growth", spct(f.earningsGrowth), "", ""], ["Gross margin", pct(f.grossMargin), "", ""], ["Operating margin", pct(f.operatingMargin), "", ""],
        ["Net margin", pct(f.profitMargin), "", ""], ["ROE", pct(f.roe), "", ""], ["ROA", pct(f.roa), "", ""], ["Revenue (ttm)", big(f.totalRevenue), "", ""]],
        "Not in the SEC coverage set (companies above $100bn and AI names), so no 10-year history, sector medians or quality scores.");
    }
    const finCo = /bank|insurance|capital markets|credit services|asset management|financial data|mortgage/i.test(f.industry || "") || (s && s.an && s.an.grp === "financials");
    if (finCo) h += sec("Balance sheet", [["Beta", n(f.beta), "5y monthly vs S&P 500", ""], ["Price / book", x(f.priceToBook), "", ""], ["ROE", pct(f.roe), "", ""]],
      "Cash, debt and net-cash figures are left out for banks, brokers and insurers: deposits and funding are their raw material, so those totals mislead.");
    else h += sec("Balance sheet", [["Cash", big(f.totalCash), "", ""], ["Debt", big(f.totalDebt), "", ""],
      ["Net cash", big(f.netCash), ok(f.netCash) && ok(f.ebitda) && f.netCash < 0 ? `net debt ${x(-f.netCash / f.ebitda)} EBITDA` : "", ok(f.netCash) ? (f.netCash >= 0 ? "good" : ok(f.ebitda) && -f.netCash / f.ebitda > 3 ? "bad" : "") : ""],
      ["Debt / equity", x(f.debtToEquity, 2), "", ""], ["Current ratio", x(f.currentRatio, 2), ok(f.quickRatio) ? `quick ${x(f.quickRatio, 2)}` : "", ok(f.currentRatio) && f.currentRatio < 1 ? "bad" : ""],
      ["Beta", n(f.beta), "5y monthly vs S&P 500", ""]]);
    h += sec("The Street", street(f, e.street, price), e.street ? "" : "Estimate revisions and rating changes arrive with the next data run.");
    h += sec("Price performance", perf(chart.candles));
    h += `<p class="note">Sources: Yahoo Finance (snapshot, estimates)${s ? "; SEC EDGAR XBRL filings and NYU Stern (Damodaran) data sets for the report layer" : ""}. Not investment advice.</p>`;
    body.innerHTML = h;
    body.querySelectorAll("[data-go]").forEach(b => b.onclick = () => { const v = b.dataset.go; history.replaceState(null, "", `#fin/${sym}/${v}`); window.BMR_SHOW("fin").then(() => FIN.go(sym, v)); });
  }
  return { render };
})();
