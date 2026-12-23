/* Trade Desk tab: position sizing with a pre-trade check, both sides of the case for any covered stock, market
   distribution days, post-earnings reactions, insider buying and a forward test of the Stock Picker score.
   Data: data/desk/desk.json (desk_engine.py), data/breakouts/latest.json. Sizing inputs stay in this browser. */
"use strict";
const DESK = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && v !== "" && Number.isFinite(+v);
  const pc = (v, d = 1) => !ok(v) ? `<span class="flat">—</span>` : `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : "flat"}">${v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%</span>`;
  const usd = (v, d = 0) => !ok(v) ? "—" : "$" + (+v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
  const big = v => !ok(v) ? "—" : v >= 1e9 ? `$${(v / 1e9).toFixed(1)}bn` : v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : `$${Math.round(v / 1e3)}k`;
  const day = s => { const d = new Date(s + "T12:00:00Z"); return isNaN(d) ? "—" : d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }); };
  const LV = { Normal: "var(--up)", Caution: "var(--gold)", High: "var(--down)", Severe: "var(--down)" };
  const KEY = "bmr.desk", IDS = ["dkAcct", "dkRisk", "dkMax", "dkTick", "dkEntry", "dkStop", "dkTarget"];
  let D = null, B = null, allE = false;

  const CSS = `
  #tab-desk h1{margin:2px 2px 4px;font-size:20px;font-weight:650}#tab-desk .sub{font-size:13px;color:var(--muted);margin:0 2px 14px;max-width:90ch;line-height:1.5}
  #tab-desk .g2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;align-items:start}
  #tab-desk h2{margin:0 0 4px;font-size:15px;font-weight:650;letter-spacing:0;text-transform:none;color:var(--txt)}#tab-desk .cap{font-size:12.5px;line-height:1.5}
  #tab-desk .in{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:9px;margin:10px 0}
  #tab-desk .in label{font-size:12px;color:var(--muted)}#tab-desk .in input{display:block;width:100%;margin-top:4px;background:var(--panel-2);border:1px solid var(--line);color:var(--txt);border-radius:7px;padding:8px 9px;font:14px var(--mono)}
  #tab-desk input:focus-visible,#tab-desk button:focus-visible{outline:2px solid var(--gold);outline-offset:1px}
  #tab-desk .out{display:flex;flex-wrap:wrap;gap:6px 26px;align-items:baseline;padding:10px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
  #tab-desk .out b{font:600 26px var(--mono)}#tab-desk .out span{font-size:12.5px;color:var(--muted)}
  #tab-desk ul{list-style:none;margin:8px 0 0;padding:0;font-size:13px;line-height:1.5}#tab-desk li{padding:3px 0 3px 20px;position:relative}#tab-desk li::before{position:absolute;left:2px;font-weight:700}
  #tab-desk li.y::before{content:"✓";color:var(--up)}#tab-desk li.n::before{content:"✗";color:var(--down)}#tab-desk li.w::before{content:"!";color:var(--gold);left:5px}
  #tab-desk .tk{font-family:var(--mono);font-weight:700;color:var(--txt);background:none;border:0;padding:0;cursor:pointer;font-size:inherit}#tab-desk .tk:hover{color:var(--gold)}
  #tab-desk .nm{font:11.5px var(--ui);color:var(--muted);white-space:normal}#tab-desk .lean{font-weight:650}
  #tab-desk .dd{display:grid;grid-template-columns:44px 90px 1fr;gap:10px;align-items:center;font-size:13px;padding:7px 0}#tab-desk .sq{display:flex;gap:2px}#tab-desk .sq i{flex:1;height:18px;background:var(--panel-2);border-radius:2px}#tab-desk .sq i.on{background:var(--down)}
  #tab-desk table{width:100%}#tab-desk .scr{overflow-x:auto}
  @media(max-width:900px){#tab-desk .g2{grid-template-columns:minmax(0,1fr)}}`;

  const val = id => { const v = parseFloat($(id).value); return Number.isFinite(v) ? v : null; };
  const daysTo = d => Math.round((Date.parse(d + "T12:00:00Z") - Date.now()) / 864e5);

  function fill(t) {
    t = (t || "").trim().toUpperCase();
    const c = D.cases[t], b = ((B && B.buys) || []).find(x => x.s === t);
    $("dkTick").value = t;
    if (b) { $("dkEntry").value = b.px; $("dkStop").value = b.stop ?? ""; $("dkTarget").value = b.t2 ?? b.t1 ?? ""; }
    else if (c && ok(c.px) && ok(c.atr)) { $("dkEntry").value = c.px; $("dkStop").value = (c.px - 2 * c.atr).toFixed(2); $("dkTarget").value = (c.px + 4 * c.atr).toFixed(2); }
    else { $("dkEntry").value = $("dkStop").value = $("dkTarget").value = ""; }
    size(); both(t);
  }

  function size() {
    const a = val("dkAcct"), rk = val("dkRisk"), mx = val("dkMax"), e = val("dkEntry"), s = val("dkStop"), g = val("dkTarget"), t = $("dkTick").value.trim().toUpperCase();
    try { localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(IDS.map(i => [i, $(i).value])))); } catch (x) { }
    const out = $("dkOut"), chk = $("dkChk");
    if (!(a > 0 && rk > 0 && mx > 0 && e > 0 && s > 0)) { out.innerHTML = "<span>Enter account size, risk, entry and stop.</span>"; chk.innerHTML = ""; return; }
    if (s >= e) { out.innerHTML = `<span class="neg">The stop must be below the entry for a long trade.</span>`; chk.innerHTML = ""; return; }
    const byRisk = a * rk / 100 / (e - s), byCap = a * mx / 100 / e, n = Math.floor(Math.min(byRisk, byCap)), R = g > e ? (g - e) / (e - s) : null;
    out.innerHTML = `<div><b>${n.toLocaleString("en-US")}</b> <span>shares</span></div><div><b>${usd(n * e)}</b> <span>position, ${(n * e / a * 100).toFixed(1)}% of account</span></div><div><b class="neg">${usd(n * (e - s))}</b> <span>lost at the stop, ${(n * (e - s) / a * 100).toFixed(2)}%</span></div>${byCap < byRisk ? `<span>Held down by your maximum position size.</span>` : ""}`;
    const c = D.cases[t], nx = D.next.find(x => x.t === t), L = [];
    const worst = D.pressure.map(p => p.level).sort((x, y) => ["Normal", "Caution", "High", "Severe"].indexOf(y) - ["Normal", "Caution", "High", "Severe"].indexOf(x))[0];
    if (worst) L.push([worst === "Normal" ? "y" : worst === "Caution" ? "w" : "n", `Market selling pressure is ${worst.toLowerCase()}${worst === "Normal" ? "" : "; consider a smaller size"}`]);
    L.push(R == null ? ["w", "No target above the entry, so reward against risk is unknown"] : [R >= 2 ? "y" : "n", `Target pays ${R.toFixed(1)} times the risk${R >= 2 ? "" : ", below the usual 2 to 1"}`]);
    if (nx) { const d = daysTo(nx.d); L.push([d <= 14 ? "n" : "y", `Next report around ${day(nx.d)} (${d} days)${d <= 14 ? ": a stop may not hold through the gap" : ""}`]); }
    else if (c) L.push(["w", "No report date on file within 60 days"]);
    if (c) {
      if (ok(c.atr)) { const m = (e - s) / c.atr; L.push([m < 1 ? "n" : m > 4 ? "w" : "y", `Stop is ${m.toFixed(1)} normal daily ranges away${m < 1 ? ": ordinary noise can hit it" : m > 4 ? ": wide" : ""}`]); }
      if (ok(c.px) && Math.abs(e / c.px - 1) > .03) L.push(["w", `Entry is ${(Math.abs(e / c.px - 1) * 100).toFixed(0)}% ${e > c.px ? "above" : "below"} the last close of ${usd(c.px, 2)}`]);
      L.push([c.lean === "For" ? "y" : c.lean === "Against" ? "n" : "w", `Evidence: ${c.pro.length} points for, ${c.con.length} against`]);
    } else if (t) L.push(["w", `${esc(t)} is outside the ${D.n} covered companies, so company checks are skipped`]);
    chk.innerHTML = L.map(x => `<li class="${x[0]}">${x[1]}</li>`).join("");
  }

  function both(t) {
    const c = D.cases[t], el = $("dkBoth");
    if (!c) { el.innerHTML = `<p class="cap">${t ? `${esc(t)} is not one of the ${D.n} covered companies.` : "Type a ticker."}</p>`; return; }
    const col = c.lean === "For" ? "pos" : c.lean === "Against" ? "neg" : "";
    const li = (a, k) => a.length ? a.map(x => `<li class="${k}"><b>${esc(x[0])}:</b> ${esc(x[1])}</li>`).join("") : `<li class="w">Nothing stands out</li>`;
    el.innerHTML = `<div style="margin:2px 0 6px"><b style="font-size:16px">${esc(c.n)}</b> <span class="flat">${esc(c.g || "")} · picker rank ${c.rank ?? "—"} of ${D.n}</span><br><span class="lean ${col}">${c.lean === "Split" ? "Evidence is split" : c.lean === "For" ? "Evidence leans for" : "Evidence leans against"}</span></div>
      <div class="g2"><div><b class="pos">Case for</b><ul>${li(c.pro, "y")}</ul></div><div><b class="neg">Case against</b><ul>${li(c.con, "n")}</ul></div></div>`;
  }

  const tk = (t, n) => `<button class="tk" data-t="${esc(t)}">${esc(t)}</button>${n ? `<div class="nm">${esc(n)}</div>` : ""}`;
  const eRow = x => `<tr><td>${tk(x.t)}</td><td>${day(x.d)}</td><td>${pc(x.rx)}</td><td class="flat">${ok(x.typ) ? "±" + (x.typ * 100).toFixed(0) + "%" : "—"}</td><td>${x.beat == null ? "—" : x.beat ? "Beat" : "Missed"}</td><td>${pc(x.vs)}</td><td>${x.held ? `<span class="pos">Held</span>` : `<span class="neg">Broken</span>`}</td></tr>`;

  function render() {
    const P = D.pressure, E = D.earnings, up = E.filter(x => x.rx >= .03 && x.held && (x.vs ?? 0) > 0).slice(0, allE ? 60 : 8), dn = E.filter(x => x.rx <= -.03 && !x.held && (x.vs ?? 0) < 0).reverse().slice(0, allE ? 60 : 8), I = D.insiders, C = D.insCov, R = D.record;
    const eT = a => `<div class="scr"><table><thead><tr><th>Stock</th><th>Report</th><th>Reaction</th><th>Typical</th><th>EPS</th><th>Since, vs SPY</th><th>Report low</th></tr></thead><tbody>${a.map(eRow).join("") || `<tr><td colspan="7" class="flat">None right now</td></tr>`}</tbody></table></div>`;
    $("tab-desk").innerHTML = `<h1>Trade Desk</h1><p class="sub">Size a trade, check it, and read both sides before acting. Prices to ${day(D.asof)}. Covers ${D.n} companies. Research only, not investment advice.</p>
    <div class="g2"><div class="panel"><h2>Position size and pre-trade check</h2><p class="cap">Pick a ticker to fill in levels: this week's breakout levels if it is on that list, otherwise a stop 2 average daily ranges below the last close. Your numbers stay in this browser.</p>
      <div class="in"><label>Account, $<input id="dkAcct" inputmode="decimal" value="100000"></label><label>Risk per trade, %<input id="dkRisk" inputmode="decimal" value="1"></label><label>Max position, %<input id="dkMax" inputmode="decimal" value="15"></label><label>Ticker<input id="dkTick" list="dkList" autocomplete="off" value=""></label><label>Entry<input id="dkEntry" inputmode="decimal"></label><label>Stop<input id="dkStop" inputmode="decimal"></label><label>Target<input id="dkTarget" inputmode="decimal"></label></div>
      <datalist id="dkList">${Object.entries(D.cases).map(([t, c]) => `<option value="${esc(t)}">${esc(c.n)}</option>`).join("")}</datalist>
      <div class="out" id="dkOut"></div><ul id="dkChk"></ul></div>
    <div class="panel"><h2>Both sides of the case</h2><p class="cap">Built by fixed rules from this site's own data. It lists evidence; it does not predict.</p><div id="dkBoth"></div></div></div>
    <div class="panel"><h2>Market selling pressure</h2><p class="cap">Red marks a distribution day in the last 25 sessions: the index fell 0.2% or more on higher volume than the day before. A day drops off after 25 sessions or once the index has gained 5%. These days are common, so a high count is a warning, not a forecast.</p>
      ${P.map(p => { const on = new Map(p.days.map(d => [d.age, d])); return `<div class="dd"><b>${p.s}</b><span style="color:${LV[p.level]};font-weight:650">${p.level}</span><div class="sq" role="img" aria-label="${p.d25} distribution days">${[...Array(26)].map((_, k) => { const d = on.get(25 - k); return `<i class="${d ? "on" : ""}" ${d ? `title="${d.d} ${(d.chg * 100).toFixed(1)}%"` : ""}></i>`; }).join("")}</div></div>`; }).join("")}
      <p class="cap">${P.map(p => `${p.s}: ${p.d25} in 25 sessions, ${p.d15} in 15, ${p.below50 ? "below" : "above"} its 50-day average`).join(". ")}.</p></div>
    <div class="g2"><div class="panel"><h2>Strong after earnings</h2><p class="cap">Rose 3% or more on results, still above that day's low and ahead of SPY since.</p>${eT(up)}</div>
      <div class="panel"><h2>Weak after earnings</h2><p class="cap">Fell 3% or more, below that day's low and behind SPY since.</p>${eT(dn)}</div></div>
    <p style="margin:-4px 2px 14px"><button class="chip" id="dkAll">${allE ? "Show fewer" : "Show all"}</button> <span class="cap">Reaction runs from the close before the results filing to the close after it, so it covers reports before the open and after the close. Typical is the average size over up to 8 reports.</span></p>
    <div class="g2"><div class="panel"><h2>Insiders buying</h2><p class="cap">Purchases reported on SEC Form 4 in the last ${C.days} days, $25,000 or more per person. Grants, option exercises and tax withholding are left out. Several buyers matter more than one.${C.have < C.want ? ` Reading in progress: ${C.have.toLocaleString("en-US")} of ${C.want.toLocaleString("en-US")} filings so far.` : ""}</p>
      <div class="scr"><table><thead><tr><th>Stock</th><th>Buyers</th><th>Bought</th><th>Sold</th><th>Last</th><th style="text-align:left">Largest buyer</th></tr></thead><tbody>${I.slice(0, 20).map(x => `<tr><td>${tk(x.t)}</td><td>${x.people}</td><td class="pos">${big(x.usd)}</td><td class="flat">${x.sold ? big(x.sold) : "—"}</td><td>${day(x.last)}</td><td style="text-align:left;white-space:normal">${esc(x.top[0].o)}<div class="nm">${esc(x.top[0].r)}${x.top[0].plan ? " · planned trade" : ""}</div></td></tr>`).join("") || `<tr><td colspan="6" class="flat">${C.have ? "No open-market purchases found" : "Filings load with the next data run"}</td></tr>`}</tbody></table></div></div>
      <div class="panel"><h2>Next reports</h2><p class="cap">Dates come from Yahoo and are often estimates. Typical move is the average reaction size.</p>
      <div class="scr"><table><thead><tr><th>Stock</th><th>Date</th><th>Days</th><th>Typical move</th></tr></thead><tbody>${D.next.filter(x => daysTo(x.d) >= 0).slice(0, 14).map(x => `<tr><td>${tk(x.t, x.n)}</td><td>${day(x.d)}</td><td>${daysTo(x.d)}</td><td>${ok(x.typ) ? "±" + (x.typ * 100).toFixed(1) + "%" : "—"}</td></tr>`).join("")}</tbody></table></div></div></div>
    <div class="panel"><h2>Does the Stock Picker work? ${esc(R.read)}</h2><p class="cap">Each week the scores are frozen and checked ${R.hold} sessions later against what the stocks did. Nothing is back-filled. Weekly checks overlap, so about four count as one test, and no verdict shows until there are six such tests.${ok(R.need) ? ` Started ${day(R.first)}; about ${R.need} more completed weekly checks to go.` : ""}</p>
      ${R.rows.length ? `<div class="scr"><table><thead><tr><th>Week of</th><th>Stocks</th><th>Score vs return (rank correlation)</th><th>Top fifth minus bottom fifth</th></tr></thead><tbody>${R.rows.slice(-12).reverse().map(x => `<tr><td>${day(x.d)}</td><td>${x.n}</td><td>${ok(x.ic) ? x.ic.toFixed(2) : "—"}</td><td>${pc(x.ls)}</td></tr>`).join("")}</tbody></table></div>` : ""}${ok(R.t) ? `<p class="cap">Average correlation ${R.ic.toFixed(3)}, t-statistic ${R.t.toFixed(1)}, top minus bottom ${(R.ls * 100).toFixed(1)}%. The bar for calling it an edge is a t-statistic of 3.</p>` : ""}</div>`;
    ["dkAcct", "dkRisk", "dkMax", "dkEntry", "dkStop", "dkTarget"].forEach(i => $(i).oninput = size);
    $("dkTick").onchange = e => fill(e.target.value);
    $("dkAll").onclick = () => { allE = !allE; const y = window.scrollY; render(); window.scrollTo(0, y); };
    $("tab-desk").querySelectorAll(".tk").forEach(b => b.onclick = () => { fill(b.dataset.t); window.scrollTo({ top: 0 }); });
    let s = null; try { s = JSON.parse(localStorage.getItem(KEY)); } catch (x) { }
    if (s && s.dkTick) { IDS.forEach(i => { if (s[i] != null) $(i).value = s[i]; }); size(); both(s.dkTick); }
    else fill((((B && B.buys) || [])[0] || {}).s || Object.keys(D.cases)[0]);
  }

  async function show() {
    if (!$("deskCss")) { const st = document.createElement("style"); st.id = "deskCss"; st.textContent = CSS; document.head.appendChild(st); }
    if (D) return;
    const J = async p => { try { const q = await fetch(p, { cache: "no-cache" }); return q.ok ? await q.json() : null; } catch (e) { return null; } };
    [D, B] = await Promise.all([J("data/desk/desk.json"), J("data/breakouts/latest.json")]);
    if (!D) { $("tab-desk").innerHTML = `<div class="panel"><p class="cap">Trade Desk data arrives with the next evening run.</p></div>`; return; }
    render();
  }
  return { show };
})();
