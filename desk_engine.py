#!/usr/bin/env python3
"""
Trade Desk engine -> data/desk/desk.json (tab: Trade Desk, assets/desk.js)

Uses files other engines already wrote, plus SEC Form 4 documents. Run after hist, market, breakout and the SEC jobs.
  pressure   distribution days on SPY and QQQ (index falls 0.2%+ on higher volume)
  earnings   reaction to the last report and drift since, dated from the 8-K item 2.02 filing; next report dates
  insiders   open-market purchases (Form 4 code P) in the last 90 days, by company
  cases      rule-based case for and against every covered company
  record     forward-only check of the Stock Picker score: weekly snapshots, scored 21 sessions later
State kept between runs: data/desk/form4.json (parsed filings), data/desk/snaps.json (score snapshots).

The ideas are common trading-desk practice; all code here is original and adds no dependency.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

import hist_store as hs

ROOT = Path(__file__).resolve().parent
D, SEC, OUT = ROOT / "data", ROOT / "data" / "sec", ROOT / "data" / "desk"
NOW = dt.datetime.now(dt.timezone.utc)
F4_DAYS, F4_MAX, F4_SECONDS = 90, 1700, 540
MIN_BUY = 25_000          # per person; smaller buys are mostly company share plans
HOLD = 21                 # sessions a score snapshot is held before it is judged


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return d


def jdump(p, o):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, separators=(",", ":"), allow_nan=False))


def r(x, n=4):
    return round(float(x), n) if x is not None and math.isfinite(float(x)) else None


_bars = {}


def bars(t):
    if t not in _bars:
        df = hs.load(t)
        _bars[t] = df[df["Close"] > 0] if df is not None else None
    return _bars[t]


# ------------------------------------------------------------ distribution days
def pressure(sym):
    df = bars(sym)
    if df is None or len(df) < 60:
        return None
    c, v, h = df["Close"].values, df["Volume"].values, df["High"].values
    n, days = len(c), []
    for i in range(n - 26, n):
        if v[i] > 0 and v[i - 1] > 0 and c[i] / c[i - 1] - 1 <= -0.002 and v[i] > v[i - 1]:
            later = h[i + 1:]
            if len(later) and later.max() >= c[i] * 1.05:     # index has since gained 5%: the day no longer counts
                continue
            days.append({"d": str(df.index[i].date()), "chg": r(c[i] / c[i - 1] - 1), "age": n - 1 - i})
    d5, d15, d25 = (sum(1 for x in days if x["age"] <= k) for k in (5, 15, 25))
    s50 = c[-50:].mean()
    below = bool(c[-1] < s50)
    lvl = ("Severe" if d25 >= 6 or d15 >= 4 or (below and d25 >= 5) else "High" if d25 >= 5 or d15 >= 3 or d5 >= 2
           else "Caution" if d25 >= 3 else "Normal")
    return {"s": sym, "asof": str(df.index[-1].date()), "d5": d5, "d15": d15, "d25": d25, "below50": below, "level": lvl, "days": days[::-1]}


# ------------------------------------------------------------ earnings reactions
def earnings(t, name, spy):
    df = bars(t)
    fil = (jload(SEC / "filings" / f"{t}.json", {}) or {}).get("f") or []
    yf = jload(SEC / "yf" / f"{t}.json", {}) or {}
    if df is None or len(df) < 260:
        return None, None
    idx = [str(x.date()) for x in df.index]
    dates = sorted({f[0] for f in fil if f[1] == "8-K" and "2.02" in (f[3] or "").split(",")})
    c, lo = df["Close"].values, df["Low"].values
    past = []
    for d in dates:
        i = next((k for k, x in enumerate(idx) if x >= d), None)
        if i is None or i < 1 or i + 1 >= len(c):
            continue
        # filing may land before the open or after the close, so measure across both sessions
        past.append((d, i, c[i + 1] / c[i - 1] - 1))
    # drop pre-announcements filed close to the real report: keep the last filing in any 21-day window
    past = [p for k, p in enumerate(past) if k == len(past) - 1 or (dt.date.fromisoformat(past[k + 1][0]) - dt.date.fromisoformat(p[0])).days > 21]
    absr = [abs(p[2]) for p in past[-8:]]
    typ = sum(absr) / len(absr) if len(absr) >= 4 else None
    rec = None
    if past and (NOW.date() - dt.date.fromisoformat(past[-1][0])).days <= 60:
        d, i, rx = past[-1]
        near = [e for e in yf.get("earnings") or [] if e.get("act") is not None and abs((dt.date.fromisoformat(e["d"]) - dt.date.fromisoformat(d)).days) <= 6]
        e = near[-1] if near else {}
        sb = spy.reindex(df.index).ffill().values
        since = c[-1] / c[i + 1] - 1 if i + 2 < len(c) else None
        vs = since - (sb[-1] / sb[i + 1] - 1) if since is not None else None
        low = float(min(lo[i], lo[i + 1]))
        est, act = e.get("est"), e.get("act")
        rec = {"t": t, "n": name, "d": d, "rx": r(rx), "typ": r(typ), "since": r(since), "vs": r(vs), "low": r(low, 2), "px": r(c[-1], 2),
               "held": bool(c[-1] >= low), "beat": None if est is None or act is None else bool(act > est), "est": est, "act": act}
    nxt = (yf.get("info") or {}).get("earningsTimestampStart")
    up = None
    if nxt and 0 <= (dt.date.fromisoformat(nxt) - NOW.date()).days <= 60:
        up = {"t": t, "n": name, "d": nxt, "typ": r(typ), "mcap": (yf.get("info") or {}).get("marketCap"), "nq": len(absr)}
    return rec, up


# ------------------------------------------------------------ insider purchases
def parse_form4(xml, cik):
    """Open-market trades in one Form 4. Returns None when the company is not the issuer (it can also file as an owner)."""
    root = ET.fromstring(xml)
    if int(root.findtext("issuer/issuerCik") or 0) != int(cik):
        return None
    own = root.find("reportingOwner")
    rel = own.find("reportingOwnerRelationship") if own is not None else None
    g = lambda k: ((rel.findtext(k) if rel is not None else "") or "").strip()
    yes = lambda k: g(k).lower() in ("1", "true")
    role = g("officerTitle") or ("Director" if yes("isDirector") else "10% owner" if yes("isTenPercentOwner") else "Insider")
    tx = {"P": [0.0, 0.0], "S": [0.0, 0.0]}
    last = None
    for x in root.iterfind("nonDerivativeTable/nonDerivativeTransaction"):
        code = (x.findtext("transactionCoding/transactionCode") or "").strip()
        if code not in tx:
            continue
        try:
            sh = float(x.findtext("transactionAmounts/transactionShares/value"))
            px = float(x.findtext("transactionAmounts/transactionPricePerShare/value"))
        except (TypeError, ValueError):
            continue
        tx[code][0] += sh
        tx[code][1] += sh * px
        last = (x.findtext("transactionDate/value") or "")[:10] or last
    return {"o": (own.findtext("reportingOwnerId/rptOwnerName") or "").strip()[:60] if own is not None else "", "r": role[:50], "d": last,
            "p": [round(v) for v in tx["P"]], "s": [round(v) for v in tx["S"]], "plan": (root.findtext("aff10b5One") or "").strip().lower() in ("1", "true")}


def insiders(names):
    store = jload(OUT / "form4.json", {}) or {}
    cut = (NOW.date() - dt.timedelta(days=F4_DAYS)).isoformat()
    want = []
    for t in names:
        f = jload(SEC / "filings" / f"{t}.json", {}) or {}
        for x in f.get("f") or []:
            if x[1] == "4" and x[0] >= cut and str(x[5]).endswith(".xml"):
                want.append((x[0], t, f["cik"], x[4], x[5].split("/")[-1]))
    want.sort(reverse=True)
    live = {w[3] for w in want}
    store = {a: v for a, v in store.items() if a in live}
    contact = os.environ.get("SEC_CONTACT", "").strip()
    s = requests.Session()
    s.headers.update({"User-Agent": f"BMR-Com Research {contact}" if contact else "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)",
                      "Accept-Encoding": "gzip, deflate"})
    t0, got, bad = time.time(), 0, 0
    for d, t, cik, acc, doc in want:
        if acc in store:
            continue
        if got >= F4_MAX or time.time() - t0 > F4_SECONDS or bad >= 8:
            break
        try:
            q = s.get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}", timeout=20)
            q.raise_for_status()
            if len(q.content) > 3_000_000 or b"<!ENTITY" in q.content:
                raise ValueError("unexpected document")
            p = parse_form4(q.content, cik)
            store[acc] = {"t": t, "f": d, **p} if p and (p["p"][1] or p["s"][1]) else {"t": t, "f": d, "x": 1}
            got, bad = got + 1, 0
        except Exception as e:
            bad += 1
            print("form4", t, acc, str(e)[:100])
        time.sleep(0.13)
    jdump(OUT / "form4.json", store)
    by = {}
    for v in store.values():
        if v.get("x"):
            continue
        b = by.setdefault(v["t"], {"buys": [], "sell": 0, "sellPlan": 0})
        if v["p"][1] > 0:
            b["buys"].append({"o": v["o"], "r": v["r"], "d": v["d"] or v["f"], "sh": v["p"][0], "usd": v["p"][1], "plan": bool(v.get("plan"))})
        b["sell"] += v["s"][1]
        b["sellPlan"] += v["s"][1] if v.get("plan") else 0
    rows = []
    for t, b in by.items():
        tot = {}
        for x in b["buys"]:
            tot[x["o"]] = tot.get(x["o"], 0) + x["usd"]
        b["buys"] = [x for x in b["buys"] if tot[x["o"]] >= MIN_BUY]
        if not b["buys"]:
            continue
        ppl = {x["o"] for x in b["buys"]}
        rows.append({"t": t, "n": names[t], "people": len(ppl), "usd": sum(x["usd"] for x in b["buys"]), "last": max(x["d"] for x in b["buys"]),
                     "sold": b["sell"], "top": sorted(b["buys"], key=lambda x: -x["usd"])[:4]})
    rows.sort(key=lambda x: (-min(x["people"], 3), -x["usd"]))
    cov = {"have": sum(1 for w in want if w[3] in store), "want": len(want), "days": F4_DAYS}
    print("form4", cov, "new", got)
    return rows, by, cov


# ------------------------------------------------------------ case for / against
def cases(rows, rec, up, by, cov):
    rx, nx, out = {x["t"]: x for x in rec}, {x["t"]: x for x in up}, {}
    for p in rows:
        t, th = p["t"], p.get("themes") or {}
        a = jload(SEC / "an" / f"{t}.json", {}) or {}
        i = (jload(SEC / "yf" / f"{t}.json", {}) or {}).get("info") or {}
        pro, con = [], []
        say = {"Value": ("Cheap against its sector", "Expensive against its sector"), "Quality": ("High returns and margins for its sector", "Weak returns or margins for its sector"),
               "Growth": ("Growing faster than its sector", "Growing slower than its sector"), "Momentum": ("Price trend is among the sector's strongest", "Price trend is among the sector's weakest"),
               "Sentiment": ("Beats estimates more, with better rating changes, than its sector", "Beats estimates less, or has weaker rating changes, than its sector")}
        for k, (g, b) in say.items():
            v = th.get(k)
            if v is None:
                continue
            if v >= 70:
                pro.append([k, f"{g} ({v:.0f}/100)"])
            elif v <= 30:
                con.append([k, f"{b} ({v:.0f}/100)"])
        for f in (a.get("flags") or []):
            if f["sev"] == "high" and f["area"] not in {x[0] for x in con} and not (f["area"] == "Balance sheet" and "Altman" in f["msg"] and any("EBITDA" in g["msg"] for g in a["flags"])):
                con.append([f["area"], f["msg"]])
        mo = (a.get("moat") or {}).get("score")
        if mo is not None and mo >= 75:
            pro.append(["Moat", f"Moat score {mo:.0f}/100"])
        df, px, atr = bars(t), None, None
        if df is not None and len(df) >= 200:
            c, hi, lo = df["Close"].values, df["High"].values, df["Low"].values
            px, atr = c[-1], sum(max(hi[k], c[k - 1]) - min(lo[k], c[k - 1]) for k in range(-14, 0)) / 14
            s50, s200 = c[-50:].mean(), c[-200:].mean()
            if c[-1] > s50 > s200:
                pro.append(["Trend", "Price above its 50-day, and the 50-day above the 200-day"])
            elif c[-1] < s50 < s200:
                con.append(["Trend", "Price below its 50-day, and the 50-day below the 200-day"])
        e = rx.get(t)
        if e:
            m = f"{abs(e['rx']) * 100:.1f}% on its {e['d']} results"
            if e["rx"] >= .03 and e["held"]:
                pro.append(["Earnings", f"Rose {m} and still holds that low"])
            elif e["rx"] <= -.03:
                con.append(["Earnings", f"Fell {m}"])
        b = by.get(t)
        if b and len({x["o"] for x in b["buys"]}) >= 2:
            pro.append(["Insiders", f"{len({x['o'] for x in b['buys']})} insiders bought on the open market in {F4_DAYS} days"])
        si = i.get("shortPercentOfFloat")
        if si and si >= .08:
            con.append(["Short interest", f"{si * 100:.1f}% of the float is sold short"])
        n = nx.get(t)
        if n and (dt.date.fromisoformat(n["d"]) - NOW.date()).days <= 14:
            con.append(["Event risk", f"Reports around {n['d']}" + (f"; typical move {n['typ'] * 100:.0f}%" if n["typ"] else "")])
        d = len(pro) - len(con)
        out[t] = {"n": p["n"], "g": p.get("grpLabel"), "score": p.get("score"), "rank": p.get("rank"), "px": r(px, 2), "atr": r(atr, 2), "pro": pro, "con": con,
                  "lean": "For" if d >= 2 else "Against" if d <= -2 else "Split"}
    return out


# ------------------------------------------------------------ edge or luck
def spearman(a, b):
    def rk(v):
        o = sorted(range(len(v)), key=lambda k: v[k])
        out, i = [0.0] * len(v), 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                out[o[k]] = (i + j) / 2
            i = j + 1
        return out
    x, y = rk(a), rk(b)
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sx, sy = math.sqrt(sum((p - mx) ** 2 for p in x)), math.sqrt(sum((q - my) ** 2 for q in y))
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / (sx * sy) if sx and sy else None


def record(rows, asof):
    snaps = jload(OUT / "snaps.json", []) or []
    wk = dt.date.fromisoformat(asof).isocalendar()[:2]
    if not snaps or tuple(snaps[-1]["wk"]) != wk:          # first session seen each week, never rewritten
        px = {}
        for p in rows:
            df = bars(p["t"])
            if df is not None and str(df.index[-1].date()) == asof and p.get("score") is not None:
                px[p["t"]] = [p["score"], r(df["Close"].values[-1], 4)]
        if len(px) >= 100:
            snaps.append({"d": asof, "wk": list(wk), "s": px})
            jdump(OUT / "snaps.json", snaps)
    done = []
    for s in snaps:
        sc, fr = [], []
        for t, (v, p0) in s["s"].items():
            df = bars(t)
            if df is None:
                continue
            k = [str(x.date()) for x in df.index]
            if s["d"] not in k or k.index(s["d"]) + HOLD >= len(k):
                continue
            j = k.index(s["d"])
            c = df["Close"].values                       # both ends from the store, so later splits cannot distort the return
            sc.append(v)
            fr.append(c[j + HOLD] / c[j] - 1)
        if len(sc) >= 100:
            o = sorted(range(len(sc)), key=lambda q: sc[q])
            q = len(o) // 5
            done.append({"d": s["d"], "n": len(sc), "ic": r(spearman(sc, fr)), "ls": r(sum(fr[z] for z in o[-q:]) / q - sum(fr[z] for z in o[:q]) / q)})
    st = {"snaps": len(snaps), "first": snaps[0]["d"] if snaps else None, "judged": len(done), "hold": HOLD, "rows": done[-52:]}
    # weekly snapshots held about a month overlap, so four of them count as roughly one independent test
    ne = len(done) / (HOLD / 5)
    if ne >= 6:
        v = [x["ic"] for x in done]
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
        st.update(ic=r(m), t=r(m / (sd / math.sqrt(ne)), 2) if sd else None, ls=r(sum(x["ls"] for x in done) / len(done)))
        st["read"] = "Evidence of an edge" if (st["t"] or 0) >= 3 else "Could still be luck" if (st["t"] or 0) >= 1 else "No edge shown"
    else:
        st["read"] = "Too early to judge"
        st["need"] = max(0, math.ceil(6 * HOLD / 5) - len(done))
    return st


def main():
    pick = (jload(SEC / "pick.json", {}) or {}).get("rows") or []
    names = {p["t"]: p["n"] for p in pick}
    spy = bars("SPY")
    if spy is None or not pick:
        sys.exit("desk: price history or picker file missing")
    asof = str(spy.index[-1].date())
    rec, up = [], []
    for t, n in names.items():
        try:
            a, b = earnings(t, n, spy["Close"])
        except Exception as e:
            print("earnings", t, str(e)[:100])
            continue
        rec += [a] if a else []
        up += [b] if b else []
    rec.sort(key=lambda x: -x["rx"])
    up.sort(key=lambda x: (x["d"], -(x["mcap"] or 0)))
    rows, by, cov = insiders(names)
    jdump(OUT / "desk.json", {"updated": NOW.strftime("%Y-%m-%dT%H:%MZ"), "asof": asof, "n": len(names), "pressure": [x for x in (pressure("SPY"), pressure("QQQ")) if x],
                              "earnings": rec, "next": up, "insiders": rows, "insCov": cov, "cases": cases(pick, rec, up, by, cov), "record": record(pick, asof)})
    print("desk", asof, "reactions", len(rec), "upcoming", len(up), "insider names", len(rows))


if __name__ == "__main__":
    main()
