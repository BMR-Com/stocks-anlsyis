/* Weekly Breakouts tab: purely technical weekly buy (breakout) and sell (breakdown) lists with a full
   technical picture per name, plus the tracked record of every past week's picks.
   Data: data/breakouts/latest.json and data/breakouts/history.json (breakout_engine.py). */
"use strict";
const BRK = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = v => v != null && Number.isFinite(+v);
  const px = v => !ok(v) ? "—" : (+v >= 1000 ? (+v).toFixed(0) : (+v).toFixed(2));
  const pc = (v, d = 1, sign = true) => !ok(v) ? `<span class="flat">—</span>` :
    `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : "flat"}">${sign && v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%</span>`;
  const pcRaw = (v, d = 1) => !ok(v) ? "—" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%`;
  const fmtDate = s => { if (!s) return "—"; const d = new Date(s + "T00:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" }); };
  const shortDate = s => { if (!s) return "—"; const d = new Date(s + "T00:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }); };
  let L = null, H = null, built = false, view = "both", charts = [], open = new Set(), openWeeks = new Set();

  const CSS = `
  #tab-breakout .bk-top{display:grid;grid-template-columns:1.3fr 1fr;gap:14px;align-items:stretch}
  #tab-breakout .bk-title{font-size:20px;font-weight:700;margin:2px 0 4px;letter-spacing:-.01em}
  #tab-breakout .bk-sub{font-size:12px;color:var(--muted)}
  #tab-breakout .bk-reg{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:12px}
  #tab-breakout .bk-reg .stat{padding:9px 10px}#tab-breakout .bk-reg .stat .v{font-size:15px}
  #tab-breakout .bk-state{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;padding:3px 8px;border-radius:5px;margin-right:6px}
  #tab-breakout .st-up{background:rgba(52,194,137,.16);color:var(--up)}#tab-breakout .st-dn{background:rgba(224,106,80,.16);color:var(--down)}#tab-breakout .st-mx{background:rgba(210,169,63,.16);color:var(--gold)}
  #tab-breakout .bk-funnel{display:flex;flex-direction:column;gap:6px;font-size:12px;color:var(--muted)}
  #tab-breakout .bk-fr{display:grid;grid-template-columns:1fr 60px;align-items:center;gap:8px}
  #tab-breakout .bk-fr i{display:block;height:7px;border-radius:4px;background:var(--panel-2);overflow:hidden;margin-top:3px}#tab-breakout .bk-fr i b{display:block;height:100%}
  #tab-breakout .bk-fr em{font-style:normal;font-family:var(--mono);color:var(--txt);text-align:right}
  #tab-breakout .bk-cols{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
  #tab-breakout .bk-colh{display:flex;align-items:baseline;gap:10px;margin:4px 2px 10px}
  #tab-breakout .bk-colh h3{margin:0;font-size:13px;letter-spacing:.12em;text-transform:uppercase}
  #tab-breakout .bk-colh .n{font-family:var(--mono);font-size:11px;color:var(--faint)}
  #tab-breakout .bk-card{background:var(--panel);border:1px solid var(--line);border-radius:12px;margin-bottom:12px;overflow:hidden;transition:border-color .15s}
  #tab-breakout .bk-card:hover{border-color:#2d4036}
  #tab-breakout .bk-card.b{border-top:2px solid var(--up)}#tab-breakout .bk-card.s{border-top:2px solid var(--down)}
  #tab-breakout .bk-head{display:flex;gap:12px;padding:12px 14px 8px;cursor:pointer;align-items:flex-start}
  #tab-breakout .bk-rank{font-family:var(--mono);font-size:11px;color:var(--faint);width:18px;padding-top:4px}
  #tab-breakout .bk-tk{font-size:18px;font-weight:700;letter-spacing:.01em}
  #tab-breakout .bk-nm{font-size:12px;color:var(--muted);margin-top:1px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #tab-breakout .bk-px{margin-left:auto;text-align:right;font-family:var(--mono)}
  #tab-breakout .bk-px .p{font-size:17px;font-weight:600}#tab-breakout .bk-px .l{font-size:11px;color:var(--muted);margin-top:2px}
  #tab-breakout .bk-tags{display:flex;gap:5px;flex-wrap:wrap;padding:0 14px 8px}
  #tab-breakout .bk-tag{font-size:10.5px;padding:3px 7px;border-radius:5px;background:var(--panel-2);border:1px solid var(--line);color:var(--muted);white-space:nowrap}
  #tab-breakout .bk-tag.g{color:var(--gold);border-color:rgba(210,169,63,.35)}#tab-breakout .bk-tag.w{color:var(--gold);background:rgba(210,169,63,.1);border-color:rgba(210,169,63,.45);font-weight:600}
  #tab-breakout .bk-tag b{color:var(--txt);font-family:var(--mono);font-weight:600}
  #tab-breakout .bk-plan{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
  #tab-breakout .bk-plan>div{background:var(--panel-2);padding:8px 10px}
  #tab-breakout .bk-plan .k{font-size:9.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--faint)}
  #tab-breakout .bk-plan .v{font-family:var(--mono);font-size:13.5px;font-weight:600;margin-top:3px}
  #tab-breakout .bk-plan .x{font-family:var(--mono);font-size:10.5px;color:var(--muted);margin-top:1px}
  #tab-breakout .bk-body{display:grid;grid-template-columns:1fr 236px;gap:0}
  #tab-breakout .bk-cols>div,#tab-breakout .bk-sumg>div,#tab-breakout .bk-top>div{min-width:0}
  #tab-breakout .bk-chart{height:170px;position:relative;border-right:1px solid var(--line-soft)}
  #tab-breakout .bk-chart canvas{display:block}
  #tab-breakout .bk-side{padding:9px 12px;font-size:11.5px}
  #tab-breakout .bk-ol{display:flex;gap:5px;margin-bottom:8px}
  #tab-breakout .bk-pill{flex:1;text-align:center;border-radius:6px;padding:4px 0;font-size:10px;font-weight:700;letter-spacing:.04em}
  #tab-breakout .bk-pill small{display:block;font-weight:500;font-size:9px;opacity:.75;letter-spacing:.08em}
  #tab-breakout .ol-Bullish{background:rgba(52,194,137,.15);color:var(--up)}#tab-breakout .ol-Bearish{background:rgba(224,106,80,.15);color:var(--down)}#tab-breakout .ol-Neutral{background:rgba(255,255,255,.06);color:var(--muted)}
  #tab-breakout .bk-lv{display:grid;grid-template-columns:12px 56px 46px 1fr;gap:4px;align-items:center;font-family:var(--mono);font-size:11px;padding:2px 0}
  #tab-breakout .bk-lv .q{color:var(--faint);font-size:10px}
  #tab-breakout .bk-lv .d{width:8px;height:2px;border-radius:2px}
  #tab-breakout .bk-lv span.k{color:var(--faint);font-family:var(--ui);font-size:10px;text-align:right}
  #tab-breakout .bk-lvh{font-size:9.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--faint);margin:5px 0 2px}
  #tab-breakout .bk-more{display:none;padding:12px 14px 14px;border-top:1px solid var(--line);background:linear-gradient(180deg,#111a16,var(--panel))}
  #tab-breakout .bk-card.open .bk-more{display:block}
  #tab-breakout .bk-sum{font-size:12.5px;line-height:1.55;color:var(--txt);margin:0 0 10px}
  #tab-breakout .bk-olr{display:grid;grid-template-columns:92px 1fr;gap:4px 10px;font-size:12px;margin-bottom:10px}
  #tab-breakout .bk-olr .h{font-weight:600}
  #tab-breakout .bk-facts{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
  #tab-breakout .bk-facts .stat{padding:7px 9px}#tab-breakout .bk-facts .stat .v{font-size:13px}
  #tab-breakout .bk-tog{font-size:11px;color:var(--faint);text-align:center;padding:5px;cursor:pointer;border-top:1px solid var(--line-soft)}
  #tab-breakout .bk-tog:hover{color:var(--txt)}
  #tab-breakout .bk-empty{border:1px dashed var(--line);border-radius:12px;padding:22px;text-align:center;color:var(--muted);font-size:12.5px;line-height:1.5}
  #tab-breakout .bk-w{display:grid;grid-template-columns:1fr auto;gap:10px;padding:7px 0;border-bottom:1px solid var(--line-soft);font-size:12.5px}
  #tab-breakout .bk-w:last-child{border-bottom:none}
  #tab-breakout .bk-why{font-size:11px;color:var(--muted);margin-top:2px;font-family:var(--ui)}
  #tab-breakout .bk-watch{margin-top:2px}
  #tab-breakout .bk-sumg{display:grid;grid-template-columns:1fr 1fr;gap:14px}
  #tab-breakout .bk-sg{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
  #tab-breakout .bk-sg .stat .v{font-size:15px}
  #tab-breakout .bk-box{margin:12px 0 2px}
  #tab-breakout .bk-wk td,#tab-breakout .bk-wk th{font-size:11.5px}
  #tab-breakout .bk-wk tr.wk{cursor:pointer}#tab-breakout .bk-wk tr.wk td{font-family:var(--ui)}
  #tab-breakout .bk-wk tr.sub td{background:var(--panel-2)}
  #tab-breakout .bk-stt{font-family:var(--ui);font-size:10px;font-weight:600;padding:2px 6px;border-radius:4px}
  #tab-breakout .s-open{background:rgba(90,169,230,.15);color:var(--blue)}#tab-breakout .s-closed{background:rgba(255,255,255,.07);color:var(--muted)}#tab-breakout .s-stopped{background:rgba(224,106,80,.15);color:var(--down)}
  #tab-breakout .bk-side-b{color:var(--up);font-weight:700}#tab-breakout .bk-side-s{color:var(--down);font-weight:700}
  #tab-breakout .seg button{font-family:var(--ui)}
  @media(max-width:1100px){#tab-breakout .bk-top,#tab-breakout .bk-cols,#tab-breakout .bk-sumg{grid-template-columns:1fr}}
  @media(max-width:640px){#tab-breakout .bk-reg,#tab-breakout .bk-sg,#tab-breakout .bk-facts{grid-template-columns:1fr 1fr}
    #tab-breakout .bk-body{grid-template-columns:1fr}#tab-breakout .bk-chart{border-right:none;border-bottom:1px solid var(--line-soft);height:150px}
    #tab-breakout .bk-plan{grid-template-columns:1fr 1fr}#tab-breakout .bk-olr{grid-template-columns:1fr}#tab-breakout .bk-nm{max-width:170px}
    #tab-breakout .bk-title{font-size:17px}}
  `;

  function shell() {
    if (!document.getElementById("brkCss")) { const st = document.createElement("style"); st.id = "brkCss"; st.textContent = CSS; document.head.appendChild(st); }
    $("tab-breakout").innerHTML = `
      <div class="bk-top">
        <div class="panel" id="bkHead"></div>
        <div class="panel" id="bkFunnel"></div>
      </div>
      <div class="ctrls" style="margin:2px 0 10px"><div class="seg sm" id="bkView">
        <button data-v="both" class="on">Buys &amp; sells</button><button data-v="b">Buys</button><button data-v="s">Sells</button></div>
        <span class="chip" id="bkExpand">Expand all</span>
        <span class="srcbadge" id="bkCap" style="margin-left:auto"></span></div>
      <div class="bk-cols" id="bkCols"></div>
      <div class="panel" id="bkTrack"></div>
      <div class="panel"><h2>Method</h2><p class="cap" style="margin:0;line-height:1.55">
        Lists are frozen from the last completed week's final close and never changed afterwards. <b>Buys</b>: a fresh weekly close above the prior 50-day high (or 52-week high) on at least 1.4× normal volume (week, or breakout day vs its 50-day average), with the trend template intact (price &gt; 50d &gt; 150d &gt; 200d, 200d rising for a month, within 25% of the 52-week high and 30%+ above the low) and an RS rating of 70+ (IBD-style weighted 3/6/9/12-month return percentile across the universe). Ranked on RS, volume thrust and base tightness. <b>Sells</b> mirror this: a fresh close below the prior 50-day low on 1.4× volume, below a falling 200d with the 50d under it, RS 30 or lower, ranked with distribution days and failed breakouts. Universe: S&amp;P 500 plus large ADRs, price above $10 and $20M+ average daily dollar volume.
        Support and resistance are clusters of 12-month swing pivots (ATR-scaled), plus the trigger level and the 50/200-day averages; strength = touches. Stops sit about 1 ATR beyond the trigger or recent swing (between 1 and 2 ATR from the close); T1 is the next level at least 1R away (else 2R), T2 the measured move of the base. Picks are tracked for 20 trading days from the Friday close: stopped if a daily low (high, for sells) trades through the stop, otherwise closed at the 4-week close. Sells profit when the price falls.</p>
        <p class="note">Technical screen, not advice. Past picks are point-in-time; the universe is today's list, so delisted names are missing.</p></div>`;
    $("bkView").querySelectorAll("button").forEach(b => b.onclick = () => {
      view = b.dataset.v; $("bkView").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); cards(); });
    $("bkExpand").onclick = () => {
      const all = [...(L.buys || []), ...(L.sells || [])].map(p => p.s);
      const exp = open.size < all.length; open = new Set(exp ? all : []);
      $("bkExpand").classList.toggle("on", exp); $("bkExpand").textContent = exp ? "Collapse all" : "Expand all";
      document.querySelectorAll("#bkCols .bk-card").forEach(c => c.classList.toggle("open", open.has(c.dataset.s)));
      document.querySelectorAll("#bkCols .bk-tog").forEach(t => t.textContent = open.has(t.closest(".bk-card").dataset.s) ? "▲ less" : "▼ full technical picture");
    };
  }

  function head() {
    const r = L.regime || {};
    const cls = r.state === "uptrend" ? "st-up" : r.state === "downtrend" ? "st-dn" : "st-mx";
    $("bkHead").innerHTML = `<h2>Weekly Breakouts</h2>
      <div class="bk-title">Week ending ${fmtDate(L.week)}</div>
      <div class="bk-sub">List frozen at the ${shortDate(L.week)} close · prices marked to ${fmtDate(L.asof)} · ${L.weeksTracked || 0} weeks tracked</div>
      <p class="cap" style="margin:10px 0 0;line-height:1.5"><span class="bk-state ${cls}">${esc(r.state || "—")}</span>${esc(r.note || "")}</p>
      <div class="bk-reg">
        <div class="stat"><div class="k">SPY</div><div class="v">${px(r.spy)}</div><div class="fsub">week ${pcRaw(r.w1)}</div></div>
        <div class="stat"><div class="k">vs 200-day</div><div class="v ${r.vs200 >= 0 ? "pos" : "neg"}">${pcRaw(r.vs200)}</div><div class="fsub">200d ${esc(r.slope200 || "")} · ${px(r.s200)}</div></div>
        <div class="stat"><div class="k">Above 50-day</div><div class="v">${ok(r.above50) ? Math.round(r.above50 * 100) + "%" : "—"}</div><div class="fsub">of universe</div></div>
        <div class="stat"><div class="k">Above 200-day</div><div class="v">${ok(r.above200) ? Math.round(r.above200 * 100) + "%" : "—"}</div><div class="fsub">of universe</div></div>
      </div>`;
    const f = L.funnel || {}, U = f.universe || 1;
    const row = (lab, n, col) => `<div class="bk-fr"><div>${lab}<i><b style="width:${Math.max(1.5, Math.min(100, n / U * 100 * 4))}%;background:${col}"></b></i></div><em>${n ?? "—"}</em></div>`;
    $("bkFunnel").innerHTML = `<h2>This week's screen</h2><p class="cap">From ${U} liquid stocks. Bars are scaled ×4 for visibility.</p>
      <div class="bk-funnel">
        ${row("Fresh closes above the 50-day high", f.up_bo, "rgba(52,194,137,.45)")}
        ${row("…that pass trend template, RS 70+ and volume", f.pass_b, "var(--up)")}
        ${row("Fresh closes below the 50-day low", f.dn_bo, "rgba(224,106,80,.45)")}
        ${row("…that pass downtrend, RS ≤30 and volume", f.pass_s, "var(--down)")}
      </div>
      <p class="note" style="margin-top:12px">${breadthNote(f)}</p>`;
  }
  function breadthNote(f) {
    const u = f.up_bo || 0, d = f.dn_bo || 0;
    if (u + d === 0) return "No fresh 50-day breakouts or breakdowns this week.";
    const r = u / Math.max(1, u + d);
    return `${u} new 50-day highs vs ${d} new 50-day lows (${Math.round(r * 100)}% highs): ` +
      (r >= 0.65 ? "breadth favours breakouts." : r <= 0.35 ? "breadth favours breakdowns; long breakouts face a headwind." : "breadth is balanced.");
  }

  /* ---------- cards ---------- */
  function lvRow(x, col, cur) {
    const d = ok(cur) && cur ? x.p / cur - 1 : null;
    const parts = String(x.k || "").split("/"), named = parts.filter(t => t !== "pivot");
    const lab = named.length ? named.join(" + ") : "swing pivot";
    return `<div class="bk-lv" title="${esc(parts.join(", "))} · ${x.n} touch${x.n > 1 ? "es" : ""}"><i class="d" style="background:${col}"></i><span>${px(x.p)}</span><span class="q">${pcRaw(d)}</span><span class="k">${esc(lab)}${x.n > 1 ? ` · ${x.n}×` : ""}</span></div>`;
  }
  function card(p, side, k) {
    const sgn = side === "b" ? 1 : -1;
    const live = p.live || {};
    const chg = ok(p.last) && ok(p.px) ? p.last / p.px - 1 : null;
    const sector = p.g && p.g !== "Stock" ? p.g : "ADR / other";
    const tags = [
      `<span class="bk-tag g">${esc(p.setup)}</span>`,
      p.extended ? `<span class="bk-tag w">Extended ${pcRaw(sgn * p.ext)} – wait for ${side === "b" ? "pullback" : "bounce"}</span>` : "",
      p.atrp > 0.06 ? `<span class="bk-tag w" title="ATR above 6% of price: size the position down">High volatility</span>` : "",
      `<span class="bk-tag">RS <b>${p.rs}</b></span>`,
      `<span class="bk-tag">Vol <b>${ok(p.vr) ? p.vr.toFixed(1) : "—"}×</b></span>`,
      `<span class="bk-tag">ATR <b>${px(p.atr)}</b> (${ok(p.atrp) ? (p.atrp * 100).toFixed(1) : "—"}%)</span>`,
      `<span class="bk-tag">${esc(sector)}</span>`,
    ].join("");
    const res = (p.res || []).slice().reverse(), sup = p.sup || [];
    const ol = p.ol || {};
    const pill = (lab, o) => `<div class="bk-pill ol-${o ? o[0] : "Neutral"}"><small>${lab}</small>${o ? o[0] : "—"}</div>`;
    const t1c = side === "b" ? "var(--up)" : "var(--up)";
    return `<div class="bk-card ${side}${open.has(p.s) ? " open" : ""}" data-s="${esc(p.s)}" data-side="${side}">
      <div class="bk-head" data-tog>
        <div class="bk-rank">${k + 1}</div>
        <div style="min-width:0"><div class="bk-tk">${esc(p.s)}</div><div class="bk-nm" title="${esc(p.n)}">${esc(p.n)}</div></div>
        <div class="bk-px"><div class="p">${px(p.px)}</div><div class="l">${ok(p.last) && p.last !== p.px ? `now ${px(p.last)} · ${pc(sgn * chg)} ${side === "s" ? "(short)" : ""}` : "week close"}</div></div>
      </div>
      <div class="bk-tags">${tags}</div>
      <div class="bk-plan">
        <div><div class="k">${side === "b" ? "Buy zone" : "Sell zone"}</div><div class="v">${px(p.zone[0])}–${px(p.zone[1])}</div><div class="x">trigger ${px(p.lvl)}</div></div>
        <div><div class="k">Stop</div><div class="v neg">${px(p.stop)}</div><div class="x">risk ${ok(p.risk) ? (p.risk * 100).toFixed(1) : "—"}%</div></div>
        <div><div class="k">Target 1</div><div class="v pos">${px(p.t1)}</div><div class="x">${ok(p.r1) ? p.r1.toFixed(1) + "R" : ""} · ${pcRaw(p.t1 / p.px - 1)}</div></div>
        <div><div class="k">Target 2</div><div class="v pos">${px(p.t2)}</div><div class="x">${ok(p.r2) ? p.r2.toFixed(1) + "R" : ""} · ${pcRaw(p.t2 / p.px - 1)}</div></div>
      </div>
      <div class="bk-body">
        <div class="bk-chart" id="bkc-${side}-${esc(p.s)}"></div>
        <div class="bk-side">
          <div class="bk-ol">${pill("SHORT", ol.st)}${pill("MEDIUM", ol.mt)}${pill("LONG", ol.lt)}</div>
          <div class="bk-lvh">Resistance</div>${res.length ? res.map(x => lvRow(x, "var(--down)", p.px)).join("") : `<div class="flat" style="font-size:11px">none overhead in 12 months</div>`}
          <div class="bk-lvh">Support</div>${sup.length ? sup.map(x => lvRow(x, "var(--up)", p.px)).join("") : `<div class="flat" style="font-size:11px">none below in 12 months</div>`}
        </div>
      </div>
      <div class="bk-more">
        <p class="bk-sum">${esc(p.sum)}</p>
        <div class="bk-olr">
          ${[["Short term", "1–3 weeks", ol.st], ["Medium term", "1–3 months", ol.mt], ["Long term", "6–12 months", ol.lt]].map(([a, b, o]) =>
            `<div><div class="h ${o && o[0] === "Bullish" ? "pos" : o && o[0] === "Bearish" ? "neg" : "flat"}">${o ? o[0] : "—"}</div><div class="flat" style="font-size:10.5px">${a} · ${b}</div></div><div style="color:var(--muted);line-height:1.45">${esc(o ? o[1] : "")}</div>`).join("")}
        </div>
        <div class="bk-facts">
          <div class="stat"><div class="k">RSI(14)</div><div class="v">${ok(p.rsi) ? p.rsi.toFixed(0) : "—"}</div></div>
          <div class="stat"><div class="k">Stage</div><div class="v" style="font-size:11.5px;font-family:var(--ui)">${esc(p.stage)}</div></div>
          <div class="stat"><div class="k">52w range position</div><div class="v">${ok(p.pos52) ? Math.round(p.pos52 * 100) + "%" : "—"}</div><div class="fsub">${px(p.l52)} – ${px(p.h52)}</div></div>
          <div class="stat"><div class="k">50d / 200d</div><div class="v" style="font-size:12px">${px(p.s50)} / ${px(p.s200)}</div></div>
          <div class="stat"><div class="k">Base</div><div class="v" style="font-size:12px">${p.base ? `${p.base.wk} wk · ${ok(p.base.depth) ? (p.base.depth * 100).toFixed(0) + "% deep" : ""}` : "—"}</div><div class="fsub">${p.base && ok(p.base.contr) ? `late/early range ${p.base.contr.toFixed(2)}${p.base.contr < 1 ? " (tightening)" : ""}` : ""}</div></div>
          <div class="stat"><div class="k">Volume thrust</div><div class="v" style="font-size:12px">wk ${ok(p.wvr) ? p.wvr.toFixed(1) : "—"}× · day ${ok(p.dvr) ? p.dvr.toFixed(1) : "—"}×</div></div>
          ${side === "s" ? `<div class="stat"><div class="k">Distribution days</div><div class="v">${p.dd ?? "—"}</div><div class="fsub">last 25 sessions</div></div>
          <div class="stat"><div class="k">Failed breakout</div><div class="v" style="font-size:12px">${p.fb ? "yes · " + px(p.fb) : "no"}</div></div>` :
          `<div class="stat"><div class="k">Since pick</div><div class="v">${pc(live.ret)}</div><div class="fsub">${esc(live.status || "")}${live.t1hit ? " · T1 hit" : ""}</div></div>
          <div class="stat"><div class="k">Score</div><div class="v">${ok(p.score) ? p.score.toFixed(2) : "—"}</div><div class="fsub">RS · volume · tightness</div></div>`}
        </div>
      </div>
      <div class="bk-tog" data-tog>${open.has(p.s) ? "▲ less" : "▼ full technical picture"}</div>
    </div>`;
  }

  function col(side) {
    const arr = side === "b" ? L.buys || [] : L.sells || [];
    const title = side === "b" ? `<h3 class="pos">Buy · breakouts</h3>` : `<h3 class="neg">Sell / avoid · breakdowns</h3>`;
    const body = arr.length ? arr.map((p, k) => card(p, side, k)).join("") :
      `<div class="bk-empty">No stock passed every ${side === "b" ? "breakout" : "breakdown"} rule this week.<br>${side === "b" ? "That is information too: in a weak or choppy tape the screen stands aside. See the set-ups forming below." : "No high-volume breakdowns in weak-RS downtrends this week."}</div>`;
    return `<div><div class="bk-colh">${title}<span class="n">${arr.length} of max 10</span></div>${body}${watchBox(side)}</div>`;
  }

  function cards() {
    charts.forEach(c => { try { c.remove(); } catch (e) { } }); charts = [];
    const el = $("bkCols");
    el.style.gridTemplateColumns = view === "both" ? "" : "1fr";
    el.innerHTML = (view !== "s" ? col("b") : "") + (view !== "b" ? col("s") : "");
    el.querySelectorAll("[data-tog]").forEach(h => h.onclick = () => {
      const c = h.closest(".bk-card"), s = c.dataset.s;
      if (open.has(s)) open.delete(s); else open.add(s);
      c.classList.toggle("open", open.has(s));
      c.querySelector(".bk-tog").textContent = open.has(s) ? "▲ less" : "▼ full technical picture";
    });
    if (view !== "s") (L.buys || []).forEach(p => mini(p, "b"));
    if (view !== "b") (L.sells || []).forEach(p => mini(p, "s"));
  }

  /* ---------- mini chart ---------- */
  function smaArr(c, n) { const o = new Array(c.length).fill(null); let s = 0; for (let i = 0; i < c.length; i++) { s += c[i]; if (i >= n) s -= c[i - n]; if (i >= n - 1) o[i] = s / n; } return o; }
  function dates(ser) { const b = Date.parse(ser.t0 + "T00:00:00Z"); return ser.t.map(o => new Date(b + o * 864e5).toISOString().slice(0, 10)); }
  function mini(p, side) {
    const el = document.getElementById(`bkc-${side}-${p.s}`);
    if (!el || !p.ser) return;
    const ser = p.ser, T = dates(ser), C = ser.c, m50 = smaArr(C, 50), m200 = smaArr(C, 200);
    const N = Math.min(260, C.length), a = C.length - N;
    const lines = [
      ...(p.res || []).map(x => [x.p, "rgba(224,106,80,.55)", 1, ""]),
      ...(p.sup || []).map(x => [x.p, "rgba(52,194,137,.55)", 1, ""]),
      [p.lvl, "#D2A93F", 0, side === "b" ? "pivot" : "trigger"],
      [p.stop, "#E06A50", 2, "stop"], [p.t1, "#34C289", 2, "T1"],
    ];
    if (window.LightweightCharts && LightweightCharts.createChart) {
      const LC = LightweightCharts;
      const ch = LC.createChart(el, {
        autoSize: true, layout: { background: { type: "solid", color: "transparent" }, textColor: "#5F7169", fontSize: 10, attributionLogo: false },
        grid: { vertLines: { visible: false }, horzLines: { color: "rgba(34,48,42,.5)" } },
        rightPriceScale: { borderVisible: false, scaleMargins: { top: .08, bottom: .06 } },
        timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
        crosshair: { horzLine: { labelVisible: true }, vertLine: { labelVisible: false } }, handleScroll: false, handleScale: false,
      });
      const add = (o) => ch.addSeries(LC.LineSeries, Object.assign({ priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }, o));
      const s200 = add({ color: "rgba(140,123,224,.7)", lineWidth: 1 });
      const s50 = add({ color: "rgba(90,169,230,.75)", lineWidth: 1 });
      const sc = add({ color: "#E7EDE9", lineWidth: 1.6, crosshairMarkerVisible: true, lastValueVisible: true });
      const pts = (arr) => { const o = []; for (let i = a; i < C.length; i++) if (arr[i] != null) o.push({ time: T[i], value: arr[i] }); return o; };
      sc.setData(pts(C)); s50.setData(pts(m50)); s200.setData(pts(m200));
      lines.forEach(([v, c, st, t]) => { if (ok(v)) sc.createPriceLine({ price: +v, color: c, lineWidth: 1, lineStyle: st, axisLabelVisible: !!t, title: t }); });
      if (LC.createSeriesMarkers && T.includes(L.week)) {
        try { LC.createSeriesMarkers(sc, [{ time: L.week, position: side === "b" ? "belowBar" : "aboveBar", color: side === "b" ? "#34C289" : "#E06A50", shape: side === "b" ? "arrowUp" : "arrowDown", text: "" }]); } catch (e) { }
      }
      ch.timeScale().fitContent();
      charts.push(ch);
      return;
    }
    // fallback: plain canvas sparkline
    const cv = document.createElement("canvas"), w = el.clientWidth || 300, h = el.clientHeight || 160, dpr = window.devicePixelRatio || 1;
    cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + "px"; cv.style.height = h + "px"; el.appendChild(cv);
    const g = cv.getContext("2d"); g.scale(dpr, dpr);
    const xs = C.slice(a), all = xs.concat(lines.map(l => l[0]).filter(ok));
    const lo = Math.min(...all), hi = Math.max(...all), Y = v => h - 8 - (v - lo) / (hi - lo || 1) * (h - 16), X = i => i / (xs.length - 1) * (w - 6);
    lines.forEach(([v, c, st]) => { g.strokeStyle = c; g.setLineDash(st ? [4, 3] : []); g.beginPath(); g.moveTo(0, Y(v)); g.lineTo(w, Y(v)); g.stroke(); });
    g.setLineDash([]); g.strokeStyle = "#E7EDE9"; g.lineWidth = 1.4; g.beginPath(); xs.forEach((v, i) => i ? g.lineTo(X(i), Y(v)) : g.moveTo(X(i), Y(v))); g.stroke();
  }

  /* ---------- watch list (sits under each column) ---------- */
  function watchBox(side) {
    const arr = ((L.watch || {})[side]) || [];
    const rows = !arr.length ? `<div class="flat" style="font-size:12px;padding:6px 0">None this week.</div>` :
      arr.map(x => `<div class="bk-w"><div><b>${esc(x.s)}</b> <span class="flat" style="font-size:11px">${esc(x.n)}</span>
          <div class="bk-why">${esc(x.why)}</div></div>
          <div class="num" style="text-align:right">${px(x.px)}<div class="bk-why">RS ${x.rs} · trigger ${px(x.lvl)} (${pcRaw(x.d)})</div></div></div>`).join("");
    return `<div class="panel bk-watch"><h2>${side === "b" ? "Setting up · long watch list" : "Setting up · short watch list"}</h2>
      <p class="cap">${side === "b" ? "Tight bases just under a pivot in RS 80+ uptrends, and breakouts that came on light volume. Buy only on a high-volume close above the trigger." : "Weak-RS downtrends sitting just above support, and breakdowns on light volume. Act only on a high-volume close below the trigger."} Not tracked until they trigger.</p>${rows}</div>`;
  }

  /* ---------- track record ---------- */
  function boxplot(st, side) {
    if (!st || !st.n) return "";
    const lo = Math.min(st.min, -0.2), hi = Math.max(st.max, 0.2), W = 100;
    const X = v => ((v - lo) / (hi - lo) * W).toFixed(2);
    const col = side === "b" ? "52,194,137" : "224,106,80";
    return `<svg class="bk-box" viewBox="0 0 100 22" preserveAspectRatio="none" style="width:100%;height:34px">
      <line x1="${X(0)}" x2="${X(0)}" y1="0" y2="22" stroke="#5F7169" stroke-width=".3" stroke-dasharray="1 1"/>
      <line x1="${X(st.min)}" x2="${X(st.max)}" y1="11" y2="11" stroke="rgba(${col},.6)" stroke-width=".4"/>
      <line x1="${X(st.min)}" x2="${X(st.min)}" y1="7" y2="15" stroke="rgba(${col},.8)" stroke-width=".4"/>
      <line x1="${X(st.max)}" x2="${X(st.max)}" y1="7" y2="15" stroke="rgba(${col},.8)" stroke-width=".4"/>
      <rect x="${X(st.q1)}" y="5" width="${Math.max(.4, X(st.q3) - X(st.q1))}" height="12" fill="rgba(${col},.22)" stroke="rgba(${col},.9)" stroke-width=".35"/>
      <line x1="${X(st.med)}" x2="${X(st.med)}" y1="4" y2="18" stroke="#E7EDE9" stroke-width=".8"/></svg>
      <div style="display:flex;justify-content:space-between;font-family:var(--mono);font-size:10px;color:var(--faint)"><span>worst ${pcRaw(st.min)}</span><span>IQR ${pcRaw(st.q1)} to ${pcRaw(st.q3)} · median ${pcRaw(st.med)}</span><span>best ${pcRaw(st.max)}</span></div>`;
  }
  function sideStats(s, side) {
    const d = s.done || {}, a = s.all || {};
    const t = (k, v, sub) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div><div class="fsub">${sub || ""}</div></div>`;
    const hr = v => ok(v) ? Math.round(v * 100) + "%" : "—";
    return `<div><div class="sechead" style="margin-top:2px;color:${side === "b" ? "var(--up)" : "var(--down)"}">${side === "b" ? "Buy picks" : "Sell picks (short side)"}</div>
      <div class="bk-sg">
        ${t("Picks", `${a.n || 0}`, `${d.n || 0} closed · ${s.open || 0} open`)}
        ${t("Hit rate", hr(d.hit), `closed · all ${hr(a.hit)}`)}
        ${t("Median return", pc(d.med), `all incl. open ${pcRaw(a.med)}`)}
        ${t("vs SPY (median)", pc(d.medvs), `beat SPY ${hr(d.beat)}`)}
        ${t("Average R", ok(d.avgR) ? d.avgR.toFixed(2) + "R" : "—", `median ${ok(d.medR) ? d.medR.toFixed(2) + "R" : "—"}`)}
        ${t("Mean return", pc(d.mean), "closed picks")}
        ${t("Stopped out", `${d.stopped ?? 0}`, `of ${d.n || 0} closed`)}
        ${t("T1 reached", `${d.t1 ?? 0}`, `of ${d.n || 0} closed`)}
      </div>
      <div style="margin-top:10px" class="lbl">Distribution of closed-pick returns</div>${boxplot(d, side) || `<div class="flat" style="font-size:12px">No closed picks yet.</div>`}</div>`;
  }
  function track() {
    if (!H) { $("bkTrack").innerHTML = `<h2>Track record</h2><p class="cap">No history yet.</p>`; return; }
    const S = H.summary || {};
    let h = `<h2>Track record</h2><p class="cap">Every frozen week's picks, entered at that Friday's close and held ${H.hold || 20} trading days unless stopped. Returns are from the pick's side (a falling stock is a gain on the sell list). Marked to ${fmtDate(H.asof)}.</p>
      <div class="bk-sumg">${sideStats(S.b || {}, "b")}${sideStats(S.s || {}, "s")}</div>
      <div class="sechead">Week by week</div><div style="overflow:auto"><table class="bk-wk"><thead><tr><th>Week</th><th>Market</th><th>Buys</th><th>Buy median</th><th>Sells</th><th>Sell median</th><th>Stopped</th><th>Open</th><th></th></tr></thead><tbody>`;
    const med = a => { if (!a.length) return null; const s = a.slice().sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
    (H.weeks || []).forEach(w => {
      const b = w.picks.filter(p => p.side === "b" && ok(p.ret)), s = w.picks.filter(p => p.side === "s" && ok(p.ret));
      const isOpen = openWeeks.has(w.week);
      h += `<tr class="wk" data-w="${w.week}"><td><b>${shortDate(w.week)}</b> <span class="flat">${w.week.slice(0, 4)}</span></td><td class="flat">${esc(w.regime || "—")}</td>
        <td>${b.length}</td><td>${pc(med(b.map(p => p.ret)))}</td><td>${s.length}</td><td>${pc(med(s.map(p => p.ret)))}</td>
        <td>${w.picks.filter(p => p.status === "stopped").length}</td><td>${w.picks.filter(p => p.status === "open").length}</td><td class="flat">${isOpen ? "▲" : "▼"}</td></tr>`;
      if (isOpen) {
        h += `<tr class="sub"><td colspan="9" style="padding:0"><div style="overflow:auto"><table><thead><tr><th>Ticker</th><th>Side</th><th style="text-align:left">Setup</th><th>Entry</th><th>Stop</th><th>T1</th><th>Now / exit</th><th>Return</th><th>vs SPY</th><th>MFE</th><th>MAE</th><th>R</th><th>Days</th><th>Status</th></tr></thead><tbody>` +
          w.picks.map(p => `<tr><td><b>${esc(p.s)}</b></td><td class="bk-side-${p.side}">${p.side === "b" ? "BUY" : "SELL"}</td><td style="text-align:left;font-family:var(--ui);color:var(--muted)">${esc(p.setup || "")}${p.ext ? ` <span class="bk-stt s-closed">ext</span>` : ""}</td>
            <td>${px(p.e)}</td><td>${px(p.stop)}</td><td>${px(p.t1)}${p.t1hit ? ` <span class="pos" title="T1 reached on day ${p.t1d}">✓</span>` : ""}</td><td>${px(p.px)}</td><td>${pc(p.ret)}</td><td>${pc(p.vs)}</td>
            <td>${pc(p.mfe)}</td><td>${pc(p.mae)}</td><td class="${p.R > 0 ? "pos" : p.R < 0 ? "neg" : ""}">${ok(p.R) ? p.R.toFixed(2) : "—"}</td><td class="flat">${p.days ?? "—"}</td>
            <td><span class="bk-stt s-${p.status === "no data" ? "closed" : p.status}">${esc(p.status)}</span></td></tr>`).join("") + `</tbody></table></div></td></tr>`;
      }
    });
    h += `</tbody></table></div><p class="note">MFE / MAE: best and worst move in the pick's favour during the holding period. R: return divided by the initial risk to the stop. Stops are checked on daily highs and lows; a gap through the stop exits at the open. Same-day stop and target counts as stopped.</p>`;
    $("bkTrack").innerHTML = h;
    $("bkTrack").querySelectorAll("tr.wk").forEach(tr => tr.onclick = () => { const w = tr.dataset.w; openWeeks.has(w) ? openWeeks.delete(w) : openWeeks.add(w); track(); });
  }

  async function show() {
    if (!built) {
      shell(); built = true;
      try {
        const [a, b] = await Promise.all([fetch("data/breakouts/latest.json", { cache: "no-cache" }), fetch("data/breakouts/history.json", { cache: "no-cache" })]);
        if (!a.ok) throw 0;
        L = await a.json(); H = b.ok ? await b.json() : null;
      } catch (e) {
        $("bkCols").innerHTML = `<div class="bk-empty">Weekly breakout data isn't published yet (data/breakouts/latest.json).</div>`; return;
      }
      if (H && H.weeks && H.weeks.length) openWeeks.add(H.weeks.find(w => w.picks.some(p => p.status !== "open"))?.week || H.weeks[0].week);
      $("bkCap").textContent = `built ${(L.updated || "").replace("T", " ")}`;
      head(); cards(); track();
    } else {
      charts.forEach(c => { try { c.timeScale().fitContent(); } catch (e) { } });
    }
  }
  return { show };
})();
