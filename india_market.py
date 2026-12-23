#!/usr/bin/env python3
"""
India market map -> data/india/map.json (tab: India, assets/india_map.js)

Heat map of the 250 largest NSE companies, sector and theme moves, and their strength against the Nifty 50. The India
version of market_engine.py, with the same period returns, sector score and rotation formula. india_momentum.py calls it
with the prices it has already downloaded, so nothing is fetched twice.
"""
import json

import numpy as np
import pandas as pd
import yfinance as yf

import india_engine as E
from market_engine import all_rets, quadrant, rrg

PER = ["d1", "w1", "m1", "m3", "ytd", "y1"]
SHORT = {"Financial Services": "Financials", "Consumer Cyclical": "Autos, retail, travel", "Consumer Defensive": "Everyday goods", "Basic Materials": "Materials",
         "Communication Services": "Telecom and media", "Real Estate": "Real estate"}
r = E.r


def nifty(px, days):
    """Nifty 50 by day. Yahoo often posts its last closes late, so an index fund's move fills a gap and the quote page corrects it."""
    n, f = px["^NSEI"]["Close"].reindex(days), None
    late = pd.isna(n.iloc[-2])
    for s in ("NIFTYBEES.NS", "NIFTYIETF.NS", "SETFNIF50.NS"):
        if s in px and px[s].index[-1] == days[-1]:
            f = px[s]["Close"].reindex(days).ffill()
            break
    if f is not None:
        for i in range(1, len(days)):
            if pd.isna(n.iloc[i]) and pd.notna(n.iloc[i - 1]):
                n.iloc[i] = n.iloc[i - 1] * f.iloc[i] / f.iloc[i - 1]
    n = n.ffill()
    try:
        t = yf.Ticker("^NSEI")
        t.history(period="1d", interval="5m")
        q = t.history_metadata
        p, z, at = q["regularMarketPrice"], q.get("previousClose") or q["chartPreviousClose"], q["regularMarketTime"]
        at = at if isinstance(at, pd.Timestamp) else pd.Timestamp(int(at), unit="s", tz="UTC")
        if at.tz_convert("Asia/Kolkata").date() == days[-1].date():
            n.iloc[-1] = p
            if late and abs(z / n.iloc[-2] - 1) < .005:            # near the official previous close, so only until the daily bar is posted
                n.iloc[-2] = z
    except Exception as e:
        print("no index quote", repr(e)[:80])
    return n


def rets(c, asof):
    """Period returns. One year goes by date, because NSE has about 248 sessions a year, not 252."""
    a, y = all_rets(c, asof), c[c.index <= asof - pd.DateOffset(years=1)].dropna()
    a["y1"] = c.iloc[-1] / y.iloc[-1] - 1 if len(y) else None
    return a


def build(px, rows, last):
    rows = [x for x in rows if x.get("sec") and E.sym(x["t"]) in px and px[E.sym(x["t"])].index[-1] == last]
    C = pd.DataFrame({x["t"]: px[E.sym(x["t"])]["Close"] for x in rows}).sort_index()
    C = C[C.notna().mean(axis=1) > .3].ffill(limit=3)              # drop odd dates that only a few names have
    H = pd.DataFrame({x["t"]: px[E.sym(x["t"])]["High"] for x in rows}).reindex(C.index)
    L = pd.DataFrame({x["t"]: px[E.sym(x["t"])]["Low"] for x in rows}).reindex(C.index)
    B = nifty(px, C.index)
    asof, R = C.index[-1], C.pct_change(fill_method=None)
    V = C * (pd.Series({x["t"]: x["mc"] for x in rows}) / C.iloc[-1])   # value through time at today's share count
    s50, s200 = C.rolling(50).mean().iloc[-1], C.rolling(200).mean().iloc[-1]
    yr = C.index > asof - pd.DateOffset(years=1)
    hi, lo = H[yr].max(), L[yr].min()
    ends = C.index.to_series().groupby(C.index.to_period("W-FRI")).last().to_numpy()[-53:]
    br = rets(B, asof)

    def basket(ts, eq=False):
        """Index level of a basket, weighted by market value or equally; a new listing joins the day after its first close."""
        w = V[ts].shift(1).where(R[ts].notna())
        w = w.where(w.isna(), 1.) if eq else w
        return (1 + ((R[ts] * w).sum(axis=1) / w.sum(axis=1).replace(0, np.nan)).fillna(0)).cumprod()

    def strength(lv):
        """Weekly line of a basket divided by the Nifty (100 a year ago), its rotation tail and quadrant."""
        q = (lv / B).loc[ends]
        tail = rrg((lv / B).resample("W-FRI").last()) or []
        return {"rs": [r(v, 1) for v in q / q.iloc[0] * 100], "mans": r((q.iloc[-1] / q.iloc[-52:].mean() - 1) * 100, 2), "tail": [[d[5:], x, y] for d, x, y in tail], "q": quadrant(tail[-1][1], tail[-1][2]) if tail else None}

    # stocks
    w = [C.iloc[-1] / C.iloc[-1 - n] - 1 for n in (63, 126, 190, 252)]
    rsp = (.4 * w[0] + .2 * w[1] + .2 * w[2] + .2 * w[3]).rank(pct=True) * 99
    secs = sorted({x["sec"] for x in rows})
    inds = sorted({x.get("ind") or "Other" for x in rows})
    out = []
    for x in sorted(rows, key=lambda x: -x["mc"]):
        t = x["t"]
        c = C[t].dropna()
        a = rets(c, asof)
        p = c.iloc[-1]
        fl = (p > s50[t]) + 2 * (p > s200[t]) + 4 * (H[t].iloc[-1] >= hi[t] and len(c) > 200) + 8 * (L[t].iloc[-1] <= lo[t] and len(c) > 200)
        out.append([t, x["n"], secs.index(x["sec"]), inds.index(x.get("ind") or "Other"), round(x["mc"]), r(p, 2), *[r(a[k]) for k in PER], int(fl), r(rsp.get(t), 0), r(p / hi[t] - 1, 3)])

    # sectors
    S, tot = [], sum(x["mc"] for x in rows)
    for g in secs:
        ts = [x["t"] for x in rows if x["sec"] == g]
        lv = basket(ts)
        a = rets(lv, asof)
        S.append({"g": g, "s": SHORT.get(g, g), "n": len(ts), "w": r(sum(x["mc"] for x in rows if x["sec"] == g) / tot), "r": {k: r(a[k]) for k in PER}, "rs3": r(a["m3"] - br["m3"]), "rs6": r(a["m6"] - br["m6"]), **strength(lv),
                  "a50": r((C[ts].iloc[-1] > s50[ts]).mean(), 3), "a200": r((C[ts].iloc[-1] > s200[ts]).mean(), 3), "top": ts[:3]})
    f = pd.DataFrame([{"g": s["g"], "a": s["rs3"], "b": s["rs6"], "c": s["mans"], "d": s["a50"]} for s in S]).set_index("g").rank(pct=True).mean(axis=1)
    for s in S:
        s["score"] = round(f[s["g"]] * 100)
    S.sort(key=lambda s: -s["score"])

    # themes
    T, seen = [], set(C.columns)
    for i, name, ts in json.loads((E.ROOT / "_models" / "india_themes.json").read_text())["themes"]:
        gone = [t for t in ts.split() if t not in seen]
        ts = [t for t in ts.split() if t in seen]
        if gone:
            print("map: not in the 250, skipped in", i, gone)
        if len(ts) < 3:
            continue
        lv = basket(ts, eq=True)
        a = rets(lv, asof)
        m1 = {t: C[t].iloc[-1] / C[t].iloc[-22] - 1 for t in ts}
        T.append({"id": i, "s": name, "n": len(ts), "r": {k: r(a[k]) for k in PER}, "rs1": r(a["m1"] - br["m1"]), "rs3": r(a["m3"] - br["m3"]), **strength(lv), "a50": r((C[ts].iloc[-1] > s50[ts]).mean(), 3), "t": sorted(ts, key=lambda t: -(m1[t] if m1[t] == m1[t] else -9))})
    T.sort(key=lambda t: -((t["rs1"] or 0) + (t["rs3"] or 0)))

    d = R.iloc[-1]
    vix = px.get("^INDIAVIX")
    E.jdump(OUT := E.OUT / "map.json", {
        "updated": E.NOW.strftime("%Y-%m-%dT%H:%MZ"), "asof": str(asof.date()), "per": PER, "cols": ["t", "n", "sec", "ind", "mc", "px", *PER, "fl", "rs", "dh"], "secs": secs, "inds": inds,
        "nifty": {"px": r(B.iloc[-1], 1), "prev": r(B.iloc[-2], 1), **{k: r(v) for k, v in br.items()}, "d50": r(B.iloc[-1] / B.iloc[-50:].mean() - 1), "d200": r(B.iloc[-1] / B.iloc[-200:].mean() - 1)}, "vix": r(vix["Close"].iloc[-1], 1) if vix is not None else None,
        "br": {"n": len(rows), "up": int((d > 0).sum()), "dn": int((d < 0).sum()), "a50": r((C.iloc[-1] > s50).mean(), 3), "a50w": r((C.iloc[-6] > C.rolling(50).mean().iloc[-6]).mean(), 3), "a200": r((C.iloc[-1] > s200).mean(), 3), "nh": sum(1 for x in out if x[12] & 4), "nl": sum(1 for x in out if x[12] & 8)},
        "weeks": [str(pd.Timestamp(x).date()) for x in ends], "sectors": S, "themes": T, "stocks": out})
    print("map", asof.date(), len(out), "stocks", len(S), "sectors", len(T), "themes", OUT.stat().st_size // 1024, "KB")
    print("sectors", [(s["s"], s["r"]["d1"], s["rs3"], s["q"]) for s in S])
    print("themes", [(t["s"], t["rs1"], t["rs3"]) for t in T[:6]], "...", [(t["s"], t["rs3"]) for t in T[-4:]])
