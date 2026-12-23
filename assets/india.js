/* India tab: large, mid and small company lists that clear hard filters on debt, cash backing of profit, surveillance and
   named governance cases, plus a lookup showing why any listed company is in or out.
   Four views: market (assets/india_map.js), best companies, Momentum 20, look-up and checks.
   Data: data/india/india.json (india_engine.py), data/india/momentum.json (india_momentum.py). */
"use strict";
const INDIA = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const pc = (v, d = 0) => !ok(v) ? `<span class="flat">—</span>` : `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : "flat"}">${v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%</span>`;
  const pl = (v, d = 0) => ok(v) ? (v * 100).toFixed(d) + "%" : "—";
  const n = (v, d = 1, u = "") => ok(v) ? (+v).toFixed(d) + u : "—";
  const rs = v => ok(v) ? "₹" + (+v).toLocaleString("en-IN", { maximumFractionDigits: v < 1000 ? 1 : 0 }) : "—";
  const cr = v => !ok(v) ? "—" : v >= 1e5 ? `₹${(v / 1e5).toFixed(2)} lakh cr` : `₹${Math.round(v).toLocaleString("en-IN")} cr`;
  const day = s => { const d = new Date(s + "T12:00:00Z"); return isNaN(d) ? "—" : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); };
  const link = u => /^https:\/\//.test(u || "") ? u : "#";
  const NM = { L: "Large cap", M: "Mid cap", S: "Small cap", X: "Micro cap" }, SUB = { L: "Top 100 by market value", M: "Ranks 101–250", S: "Rank 251 and below" };
  const VIEWS = [["mkt", "Market", "Heat map, sectors, strength"], ["best", "Best companies", "Large, mid and small caps"], ["mom", "Momentum 20", "Strongest large and mid caps"], ["chk", "Look-up and checks", "Any company, and why it failed"]];
  let D = null, Q = null, mo = null, view = "mkt", M = {}, b = "L", open = null, q = "", lim = 25, grp = 0;

  const CSS = `
  #tab-india h1{margin:2px 2px 4px;font-size:20px;font-weight:650}#tab-india .sub{font-size:13px;color:var(--muted);margin:0 2px 14px;max-width:95ch;line-height:1.5}
  #tab-india h2{margin:0 0 4px;font-size:15px;font-weight:650;letter-spacing:0;text-transform:none;color:var(--txt)}#tab-india .cap{font-size:12.5px;line-height:1.5}
  #tab-india .seg{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px}#tab-india .seg button{background:var(--panel-2);border:1px solid var(--line);border-radius:8px;color:var(--txt);padding:9px 16px;text-align:left;cursor:pointer;font:600 14px var(--ui)}
  #tab-india .seg button[aria-pressed=true]{border-color:var(--brand);background:rgba(47,163,107,.16)}#tab-india .seg small{display:block;font-weight:400;font-size:12px;color:var(--muted)}
  #tab-india .scr{overflow-x:auto}#tab-india table{width:100%}#tab-india td{vertical-align:middle}#tab-india td:first-child,#tab-india th:first-child{text-align:left}
  #tab-india .nm{font:12px var(--ui);color:var(--muted);white-space:normal}#tab-india tr.row{cursor:pointer}#tab-india tr.row:hover td{background:var(--panel-2)}
  #tab-india .tb{font:700 13px var(--mono);color:var(--txt);background:none;border:0;padding:0;cursor:pointer}
  #tab-india .sc{font:700 15px var(--mono);color:var(--gold)}#tab-india td.det{white-space:normal;text-align:left;background:var(--panel-2);padding:14px}
  #tab-india .dg{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:18px;font:13px/1.55 var(--ui)}#tab-india .bar{display:grid;grid-template-columns:78px 1fr 28px;gap:8px;align-items:center;margin:4px 0}#tab-india .bar i{display:block;height:7px;border-radius:4px;background:var(--line)}#tab-india .bar i b{display:block;height:100%;border-radius:4px;background:var(--up)}
  #tab-india dl{display:grid;grid-template-columns:auto auto;gap:3px 14px;margin:0}#tab-india dt{color:var(--muted)}#tab-india dd{margin:0;text-align:right;font-family:var(--mono)}
  #tab-india input{width:100%;max-width:420px;background:var(--panel-2);border:1px solid var(--line);color:var(--txt);border-radius:7px;padding:10px 12px;font:15px var(--ui);margin:8px 0}
  #tab-india button:focus-visible,#tab-india input:focus-visible,#tab-india tr:focus-visible{outline:2px solid var(--gold);outline-offset:1px}
  #tab-india .g2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;align-items:start}#tab-india a{color:var(--up)}
  #tab-india .cut{display:grid;grid-template-columns:150px 1fr 44px;gap:10px;align-items:center;font-size:13px;margin:6px 0}#tab-india .cut i{display:block;height:12px;background:var(--down);border-radius:2px}
  #tab-india ul.gov{margin:8px 0 0;padding:0;list-style:none;font-size:13px;line-height:1.5}#tab-india ul.gov li{padding:7px 0;border-top:1px solid var(--line)}
  @media(max-width:900px){#tab-india .g2{grid-template-columns:minmax(0,1fr)}#tab-india .cut{grid-template-columns:120px 1fr 40px}}
  @media(max-width:760px){#tab-india #inNav{display:grid;grid-template-columns:1fr 1fr}#tab-india #inNav small{display:none}}`;

  const spark = v => { if (!v || v.length < 5) return ""; const a = Math.min(...v), z = Math.max(...v), up = v[v.length - 1] >= v[0];
    return `<svg width="84" height="24" viewBox="0 0 84 24" aria-hidden="true"><polyline fill="none" stroke="${up ? "var(--up)" : "var(--down)"}" stroke-width="1.5" points="${v.map((y, i) => `${(i / (v.length - 1) * 82 + 1).toFixed(1)},${(22 - (y - a) / ((z - a) || 1) * 20).toFixed(1)}`).join(" ")}"/></svg>`; };

  function detail(x) {
    const fin = x.sec === "Financial Services", g = x.gc;
    return `<div class="dg"><div><b>Score by part</b> <span class="flat">(against others that cleared the filters)</span>${Object.entries(x.th).map(([k, v]) => `<div class="bar"><span>${k}</span><i><b style="width:${v ?? 0}%"></b></i><span>${v ?? "—"}</span></div>`).join("")}</div>
      <div><dl><dt>Market value</dt><dd>${cr(x.mc)}</dd><dt>Forward P/E</dt><dd>${n(x.fpe)}</dd><dt>Price / book</dt><dd>${n(x.pb)}</dd><dt>Operating margin</dt><dd>${pl(x.opm)}</dd>${fin ? `<dt>Return on assets</dt><dd>${pl(x.roa, 1)}</dd>` : `<dt>Net debt / EBITDA</dt><dd>${ok(x.nde) ? (x.nde < 0 ? "Net cash" : n(x.nde, 1, "×")) : "—"}</dd><dt>Interest cover</dt><dd>${ok(x.ic) ? (x.ic > 100 ? "Over 100×" : n(x.ic, 0, "×")) : "—"}</dd><dt>Profit turned into cash</dt><dd>${pl(x.cc)}</dd>`}<dt>Held by insiders</dt><dd>${pl(x.ins)}</dd><dt>Assets, 3-yr growth</dt><dd>${pc(x.ag3)}${ok(x.indag) ? ` <span class="flat">industry ${pc(x.indag)}</span>` : ""}</dd><dt>Accounting warnings</dt><dd style="white-space:normal">${(x.rf || []).length ? x.rf.map(esc).join("; ") : "None"}</dd><dt>Analyst average target</dt><dd>${ok(x.tgt) && x.na >= 3 ? rs(x.tgt) : "—"}</dd></dl></div>
      <div><b>Net profit, ${x.cur ? esc(x.cur) : "₹"} crore</b> <span class="flat">newest first${x.fy ? `, latest year to ${day(x.fy)}` : ""}</span><p style="margin:4px 0 10px;font-family:var(--mono)">${(x.ni || []).map(v => Math.round(v).toLocaleString("en-IN")).join(" · ")}</p>
      <b>Governance check</b><p style="margin:4px 0 0">${g ? `${esc(g.what)} ${g.src ? `<a href="${esc(link(g.src))}" target="_blank" rel="noopener">Source</a>` : ""} <span class="flat">Checked ${day(g.d)}.</span>` : `<span style="color:var(--gold)">Not checked by hand yet.</span> New to the list; read recent news and the promoter-pledge filing first.`}</p></div></div>`;
  }

  function list() {
    const P = D.picks[b].map(t => M[t]);
    $("inList").innerHTML = `<div class="scr"><table><thead><tr><th>Company</th><th>Score</th><th>Price</th><th>1 year</th><th></th><th>P/E</th><th>Return on equity</th><th>Debt / equity</th><th>Sales, 3-yr</th><th>Profit, 3-yr</th></tr></thead><tbody>${P.map(x => `<tr class="row" data-t="${esc(x.t)}"><td><button class="tb" aria-expanded="${open === x.t}">${esc(x.t)}</button>${x.gc ? "" : ` <span title="Not checked by hand yet" style="color:var(--gold)">!</span>`}<div class="nm">${esc(x.n)}<br>${esc(x.ind || x.sec)}</div></td><td class="sc">${Math.round(x.score)}</td><td>${rs(x.px)}<div class="nm">${pc(x.d1, 1)}</div></td><td>${pc(x.m12)}</td><td>${spark(x.sp)}</td><td>${n(x.pe)}</td><td>${pl(x.roe)}</td><td>${x.sec === "Financial Services" ? `<span class="flat">lender</span>` : n(x.de, 2)}</td><td>${pc(x.rg3)}</td><td>${pc(x.ng3)}</td></tr>${open === x.t ? `<tr><td class="det" colspan="10">${detail(x)}</td></tr>` : ""}`).join("") || `<tr><td colspan="10">No company clears every filter right now.</td></tr>`}</tbody></table></div>`;
    $("inList").querySelectorAll("tr.row").forEach(r => r.onclick = () => { open = open === r.dataset.t ? null : r.dataset.t; list(); });
    document.querySelectorAll("#inSeg button").forEach(z => z.setAttribute("aria-pressed", z.dataset.b === b));
  }

  const result = x => x.why ? x.why.map(w => `<span class="neg">${esc(w[0])}:</span> ${esc(w[1])}`).join("<br>") : (D.picks[x.b] || []).includes(x.t) ? `<span class="pos">On the ${NM[x.b].toLowerCase()} list</span>` : `<span class="pos">Clears every filter</span>, ranked below the top 10 (score ${n(x.score, 0)})`;
  const tbl = (R, who) => `<div class="scr"><table><thead><tr><th>Company</th>${who ? `<th style="text-align:left">Named by</th>` : ""}<th>Size</th><th>Price</th><th>1 year</th><th>Debt / equity</th><th>Return on equity</th><th style="text-align:left">Result</th></tr></thead><tbody>${R.map(x => `<tr><td><b>${esc(x.t.replace(".BO", ""))}</b><div class="nm">${esc(x.n)}</div></td>${who ? `<td style="text-align:left;white-space:normal;font-family:var(--ui)">${esc(who[x.t])}</td>` : ""}<td>${NM[x.b].split(" ")[0]}</td><td>${rs(x.px)}</td><td>${pc(x.m12)}</td><td>${n(x.de, 2)}</td><td>${pl(x.roe)}</td><td style="text-align:left;white-space:normal;min-width:260px;font-family:var(--ui)">${result(x)}</td></tr>`).join("")}</tbody></table></div>`;

  function ideas() {
    const g = D.ideas[grp], ks = Object.keys(g.s), R = ks.map(t => M[t]).filter(Boolean).sort((a, z) => (a.why ? 1 : 0) - (z.why ? 1 : 0) || (z.score || 0) - (a.score || 0)), miss = ks.filter(t => !M[t]), pass = R.filter(x => !x.why).length;
    $("inIdea").innerHTML = `<p class="cap">${esc(g.note)} ${g.src ? `<a href="${esc(link(g.src))}" target="_blank" rel="noopener">Source</a>` : ""}</p><p style="font-size:14px;margin:0 0 8px"><b>${pass} of ${R.length}</b> clear every filter today.${miss.length ? ` <span class="flat">No Yahoo data: ${miss.map(t => esc(t.replace(".BO", ""))).join(", ")}.</span>` : ""}</p>${tbl(R, Object.values(g.s).some(Boolean) ? g.s : null)}`;
    document.querySelectorAll("#inGrp button").forEach((z, i) => z.setAttribute("aria-pressed", i === grp));
  }

  function momTable(R, w) {
    return `<div class="scr"><table><thead><tr><th>Company</th>${w ? "<th>Weight</th>" : ""}<th>Price</th><th>12-month momentum</th><th></th><th>From 12-month high</th><th>Trend checks</th><th style="text-align:left">Now</th><th>Support</th><th>Stop</th></tr></thead><tbody>${R.map(x => `<tr class="row" data-m="${esc(x.t)}"><td><button class="tb" aria-expanded="${mo === x.t}">${esc(x.t)}</button>${x.gc && !x.gc.part ? "" : ` <span title="${x.gc ? "Only SEBI orders checked" : "Not checked by hand yet"}" style="color:var(--gold)">!</span>`}<div class="nm">${esc(x.n)}<br>${esc(x.sec)} · ${NM[x.b]}</div></td>${w ? `<td class="sc">${pl(x.w, 1)}</td>` : ""}<td>${rs(x.px)}<div class="nm">${pc(x.d1, 1)}</div></td><td>${pc(x.mom12)}</td><td>${spark(x.sp)}</td><td>${pc(x.hi)}</td><td>${x.tm} of 8</td><td style="text-align:left;white-space:normal;min-width:150px;font-family:var(--ui)">${esc(x.set)}${x.out ? `<br><span class="neg">${esc(x.out)}: leaves at the next change</span>` : ""}</td><td>${rs(x.sup)}</td><td>${rs(x.stop)}</td></tr>${mo === x.t ? `<tr><td class="det" colspan="10"><div class="dg"><div><dl><dt>1 month</dt><dd>${pc(x.m1)}</dd><dt>3 months</dt><dd>${pc(x.m3)}</dd><dt>12 months</dt><dd>${pc(x.m12)}</dd><dt>Stronger than</dt><dd>${n(x.rsp, 0, "%")} of large and mid caps</dd></dl></div><div><dl><dt>50-day average</dt><dd>${rs(x.s50)}</dd><dt>200-day average</dt><dd>${rs(x.s200)}</dd><dt>12-month high</dt><dd>${rs(x.h52)}</dd><dt>RSI</dt><dd>${n(x.rsi, 0)}</dd><dt>Yearly volatility</dt><dd>${pl(x.vol)}</dd></dl></div><div><dl><dt>Forward P/E</dt><dd>${n(x.fpe)}</dd><dt>Profit, latest quarter</dt><dd>${pc(x.qe)}</dd></dl><p style="margin:8px 0 0"><b>Governance check</b><br>${x.gc ? `${x.gc.part ? `<span style="color:var(--gold)">SEBI orders only.</span> ` : ""}${esc(x.gc.what)} ${x.gc.src ? `<a href="${esc(link(x.gc.src))}" target="_blank" rel="noopener">Source</a>` : ""} <span class="flat">Checked ${day(x.gc.d)}.</span>` : `<span style="color:var(--gold)">Not checked by hand yet.</span>`}</p></div></div></td></tr>` : ""}`).join("")}</tbody></table></div>`;
  }

  function mom() {
    const z = $("inMom");
    if (!z) return;
    if (!Q) { z.innerHTML = ""; return; }
    const L = Q.track.line || [], e = L[L.length - 1], more = (T, R) => R && R.length ? `<p style="font-size:13px;margin:10px 0 0"><b>${T}</b> ${R.map(x => `${esc(x.t)} <span class="flat">(${esc(x.set.toLowerCase())})</span>`).join(", ")}</p>` : "";
    z.innerHTML = `<div class="panel"><h2>Momentum 20: large and mid caps</h2><p class="cap">The strongest, steadiest uptrends among the ${Q.uni} largest companies, to ${day(Q.asof)}.${Q.track.set ? ` The list was fixed on the ${day(Q.track.set)} close${Q.track.next ? ` and next changes in ${esc(Q.track.next)}` : ""}.` : ""} ${Q.elig} are in an uptrend and clear the safety filters. The best stock of every sector that has one is in, with at most three from any sector.${Q.none && Q.none.length ? ` No stock qualified from ${Q.none.map(esc).join(", ").replace(/, ([^,]+)$/, " or $1")}.` : ""}</p>
    <p style="font-size:14px;margin:0 0 8px">${L.length > 1 ? `Since ${day(Q.track.start)}: <b>${pc(e[1] - 1, 1)}</b> after costs, against ${pc(e[2] - 1, 1)} for a Nifty 50 fund and ${pc(e[3] - 1, 1)} for a Midcap 150 fund.` : `Tracking starts at the ${Q.track.start ? "close of " + day(Q.track.start) : "first close after it was published"}, against a Nifty 50 fund and a Midcap 150 fund.`} ${Q.gate.exp < 1 ? "<b>The market check is off, so half is in cash.</b>" : "The market check is on, so it is fully invested."} A gold <span style="color:var(--gold)">!</span> means the hand check is not finished: at most SEBI orders were searched, not news or share pledges.</p>
    ${momTable(Q.hold, true)}${more("Next in line:", Q.next)}${more("Fresh breakouts outside the list:", Q.brk)}
    <p class="cap" style="margin:10px 0 0">Ranked on 12-month gains that skip the latest month, how steadily they built, trend strength, and return on capital against balance-sheet growth. Steadier stocks get more weight. Stocks that jump about, trade thinly or sit below their 200-day average are left out. The list changes in the first week of a month; prices, support and stop levels update daily. It has no track record yet, and momentum can reverse fast. Research only, not investment advice.</p></div>`;
    z.querySelectorAll("tr.row").forEach(t => t.onclick = () => { mo = mo === t.dataset.m ? null : t.dataset.m; mom(); });
  }

  function look() {
    const s = q.trim().toLowerCase();
    const R = D.rows.filter(x => !s || x.t.toLowerCase().includes(s) || x.n.toLowerCase().includes(s) || (x.sec || "").toLowerCase().includes(s)).sort((a, z) => a.rk - z.rk);
    $("inTab").innerHTML = `<p class="cap">${R.length} companies${R.length > lim ? `, showing the largest ${lim}` : ""}</p>` + tbl(R.slice(0, lim));
  }

  function render() {
    const N = D.nifty, tot = D.rows.length, clear = D.clear.L + D.clear.M + D.clear.S, cut = Object.entries(D.cut).filter(c => c[0] !== "Data").sort((a, z) => z[1] - a[1]), mx = cut.length ? cut[0][1] : 1, last = D.rec[D.rec.length - 1];
    $("tab-india").innerHTML = `<h1>India</h1><p class="sub">NSE-listed companies. Research only, not investment advice.</p>
    <div class="seg" id="inNav">${VIEWS.map(([k, l, c]) => `<button type="button" data-v="${k}" aria-pressed="${k === view}">${l}<small>${c}</small></button>`).join("")}</div>
    <section id="inV-mkt"></section>
    <section id="inV-best" hidden><p class="sub">${clear} of ${tot.toLocaleString("en-IN")} NSE-listed companies clear every filter. These are the ten best in each size group, at most three from one sector. Prices to ${day(D.asof)}, accounts read ${day(D.fund)}.</p>
    <div class="seg" id="inSeg">${"LMS".split("").map(k => `<button type="button" data-b="${k}">${NM[k]}<small>${SUB[k]} · ${D.clear[k]} clear</small></button>`).join("")}</div>
    <div class="panel"><p class="cap" style="margin-top:0">Click a company for its score, accounts and governance check. The score uses quality (returns, cash, accounting checks), capital cycle (how fast the company and its industry are adding capacity), growth, value, momentum and safety. A gold <span style="color:var(--gold)">!</span> means governance has not been checked by hand yet.</p><div id="inList"></div></div>
    <div class="panel"><h2>Do the lists work?</h2><p class="cap">Each month's lists are frozen and compared with the Nifty 50. Nothing is back-filled, and dividends are left out on both sides.</p>${last ? `<div class="scr"><table><thead><tr><th>List from</th><th>Large</th><th>Mid</th><th>Small</th><th>Nifty 50</th></tr></thead><tbody>${D.rec.slice().reverse().map(z => `<tr><td>${day(z.d)}</td><td>${pc(z.L, 1)}</td><td>${pc(z.M, 1)}</td><td>${pc(z.S, 1)}</td><td>${pc(z.nifty, 1)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="cap">Tracking starts with the first list whose names have all had a governance check.</p>`}</div>
    <div class="panel"><h2>Ideas from investors, run through the same filters</h2><p class="cap">Names that known investors have presented in public. Being listed here is not a recommendation by them today; the result column is this site's own screen.</p><div class="seg" id="inGrp" style="margin-top:10px">${D.ideas.map((g, i) => `<button type="button" data-i="${i}">${esc(g.name)}<small>${Object.keys(g.s).length} ${Object.keys(g.s).length === 1 ? "company" : "companies"}</small></button>`).join("")}</div><div id="inIdea"></div></div></section>
    <section id="inV-mom" hidden><div id="inMom"></div></section>
    <section id="inV-chk" hidden><div class="panel"><h2>Look up any company</h2><p class="cap">See whether it passed, and if not, exactly why.</p><input id="inQ" type="search" placeholder="Ticker, name or sector" aria-label="Search companies"><div id="inTab"></div></div>
    <div class="g2"><div class="panel"><h2>Why companies were left out</h2><p class="cap">A company can fail on more than one count. Limits: debt up to 1× equity and 2.5× EBITDA, profit at least 4× interest, 70% of profit turned into cash, return on equity of 12% or more, no loss in the years on file (up to four), ₹5 crore traded a day, fewer than three accounting warnings. Companies trading under ₹3 crore a day, or worth under ₹100 crore, are not read further. Lenders are judged on return on assets of 1% or more, because debt is their raw material.</p>${cut.map(c => `<div class="cut"><span>${esc(c[0])}</span><i style="width:${Math.max(1, c[1] / mx * 100)}%"></i><b>${c[1]}</b></div>`).join("")}</div>
    <div class="panel"><h2>Kept out over governance</h2><p class="cap">Named cases stay out whatever their numbers. These are reported probes, orders and settlements; an allegation is not a finding. Surveillance names use the NSE lists of ${day(D.surv.asof)} (<a href="${esc(link(D.surv.src))}" target="_blank" rel="noopener">copy used</a>).</p><ul class="gov">${Object.entries(D.gov).map(([t, g]) => `<li><b>${esc(t)}</b> ${esc(g.what)} <a href="${esc(link(g.src))}" target="_blank" rel="noopener">Source</a></li>`).join("")}</ul></div></div>
    <div class="panel"><h2>What this cannot see</h2><p class="cap" style="margin:0">Promoter share pledges, related-party dealings and auditor remarks are not in the data feed, so they are covered only by the hand check on listed names. Accounts come from Yahoo Finance, which can be late or wrong for smaller companies. Read the latest annual report and shareholding filing before buying.</p></div></section>`;
    $("inNav").onclick = e => { const z = e.target.closest("button"); if (z) go(z.dataset.v); };
    $("inSeg").onclick = e => { const z = e.target.closest("button"); if (z) { b = z.dataset.b; open = null; list(); } };
    $("inQ").oninput = e => { q = e.target.value; look(); };
    $("inGrp").onclick = e => { const z = e.target.closest("button"); if (z) { grp = +z.dataset.i; ideas(); } };
    list(); mom(); look(); ideas(); go(view);
  }

  function go(v) {
    view = v;
    VIEWS.forEach(([k]) => $("inV-" + k).hidden = k !== v);
    document.querySelectorAll("#inNav button").forEach(z => z.setAttribute("aria-pressed", z.dataset.v === v));
    if (v === "mkt") INDMAP.mount($("inV-mkt"), t => { q = $("inQ").value = t; look(); go("chk"); $("inNav").scrollIntoView({ block: "start" }); });
  }

  async function show() {
    if (!$("indiaCss")) { const st = document.createElement("style"); st.id = "indiaCss"; st.textContent = CSS; document.head.appendChild(st); }
    if (D) { if (view === "mkt" && $("inV-mkt")) go("mkt"); return; }
    const grab = async u => { try { const z = await fetch(u, { cache: "no-cache" }); return z.ok ? await z.json() : null; } catch (e) { return null; } };
    [D, Q] = await Promise.all([grab("data/india/india.json"), grab("data/india/momentum.json")]);
    if (!D) { $("tab-india").innerHTML = `<div class="panel"><p class="cap">India data arrives with the next run.</p></div>`; return; }
    M = Object.fromEntries(D.rows.map(x => [x.t, x])); render();
  }
  return { show };
})();
