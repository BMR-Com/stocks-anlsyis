#!/usr/bin/env python3
"""
India Momentum 20 -> data/india/momentum.json (tab: India, assets/india.js)

Twenty large and mid caps (the 250 largest NSE companies by market value) in the strongest, smoothest uptrends, spread
over every sector that has one. Follows the same published research as the US Research Portfolio: 12-month momentum that
skips the latest month, gains that build steadily rather than in jumps, no lottery-like names, less room for companies
expanding their balance sheet fast, inverse-volatility weights and a market check that halves exposure in a downtrend.

A company must first clear the safety filters of india_engine.py: no named governance case, not on an NSE surveillance
list, debt, cash backing, accounting and liquidity limits, and a profit in its latest year.

A new list is fixed on the first run of a month and tracked from the first close that comes after it was published, the
first one an investor could have used; nothing is back-filled. Benchmarks are exchange-traded funds, because Yahoo posts
their closes with the stocks and the index itself often a day late.
"""
import datetime as dt
import math
import statistics as stx
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

import india_engine as E
import india_market

OUT = E.OUT
N, SEC_MAX, NAME_CAP, SEC_CAP = 20, 3, .08, .25
VOL_MAX, JUMP_MAX, TV_MIN = .04, .15, 10       # daily s.d., biggest one-day gain in a month, crore traded a day
COST = .002                                    # per side, on traded value
VIX_OFF, OFF = 25, .5
BLOCK = {"Governance", "Surveillance", "Debt", "Accounting", "Liquidity", "Earnings quality"}
BENCH = {"n50": ["NIFTYBEES.NS", "NIFTYIETF.NS", "SETFNIF50.NS"], "mid": ["MID150BEES.NS", "MIDCAPETF.NS", "MIDCAPIETF.NS", "HDFCMID150.NS", "MID150CASE.NS"]}
r = E.r


def safe(x, co):
    """Reasons a name cannot be held, whatever its trend."""
    w = [a for a in x.get("why") or [] if a[0] in BLOCK]
    w += [a for a in x.get("why") or [] if a[0] == "Data" and "Split or bonus" not in a[1]]
    ni = (co.get(x["t"]) or {}).get("ni") or []
    if not ni or ni[0] is None or ni[0] <= 0:
        w.append(["Track record", "No profit in its latest year"])
    return w


def features(q):
    """All measures use closes up to the last bar only."""
    c, h, l, v = (q[k].to_numpy(float) for k in ("Close", "High", "Low", "Volume"))
    n = len(c)
    if n < 253:
        return None
    ret = c[1:] / c[:-1] - 1
    s = lambda k, e=n: c[e - k:e].mean()
    p1, p6, p12 = c[-22], c[-127], c[-253]
    form = ret[-252:-21]
    mom12, mom6 = p1 / p12 - 1, p1 / p6 - 1
    vol63, vol252 = ret[-63:].std(ddof=1), ret[-252:].std(ddof=1)
    smooth = np.sign(mom12) * ((form > 0).mean() - (form < 0).mean())
    hi, lo = h[-252:].max(), l[-252:].min()
    s50, s150, s200, s200p = s(50), s(150), s(200), s(200, n - 21)
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
    up = pd.Series(np.where(ret > 0, ret, 0.)).ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
    dn = pd.Series(np.where(ret < 0, -ret, 0.)).ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
    prior50 = c[-55:-5].max()                                     # highest close of the 50 days before this week
    k = next((i for i in range(-5, 0) if c[i] > prior50), None)   # first close through it this week
    volx = v[k] / v[k - 50:k].mean() if k is not None and v[k - 50:k].mean() > 0 else None
    tmpl = [c[-1] > s150 and c[-1] > s200, s150 > s200, s200 > s200p, s50 > s150 and s50 > s200, c[-1] > s50, c[-1] >= 1.3 * lo, c[-1] >= .75 * hi]
    return {"px": c[-1], "d1": ret[-1], "m1": c[-1] / p1 - 1, "m3": c[-1] / c[-64] - 1, "m12": c[-1] / p12 - 1, "mom12": mom12, "mom6": mom6, "vol": vol63, "vol252": vol252,
            "smooth": smooth, "jump": ret[-21:].max(), "hi": hi, "lo": lo, "fromhi": c[-1] / hi - 1, "s20": s(20), "s50": s50, "s200": s200, "atr": atr,
            "rsi": 100 - 100 / (1 + up / dn) if dn > 0 else 100., "tv": float(np.median((c * v)[-60:])) / E.CR, "tmpl": tmpl, "brk": k is not None and c[-1] > prior50, "volx": volx, "lvl": prior50,
            "low20": l[-20:].min(), "rs": .4 * (c[-1] / c[-64] - 1) + .2 * (c[-1] / c[-127] - 1) + .2 * (c[-1] / c[-190] - 1) + .2 * (c[-1] / p12 - 1)}


def setup(f):
    """What the chart is doing now, in one phrase."""
    if f["brk"] and (f["volx"] or 0) >= 1.4 and f["fromhi"] > -.03:
        return "New high on heavy volume"
    if f["brk"]:
        return "Breaking out this week"
    if f["fromhi"] > -.03:
        return "At or near its 12-month high"
    if f["px"] < f["s50"]:
        return "Pulled back below its 50-day average"
    if f["px"] < f["s20"]:
        return "Resting inside an uptrend"
    return "Climbing, below its high"


def pct(S):
    return S.rank(pct=True) * 100


def rank(D):
    """0-100 against the other eligible names. The page lists what is measured, not how it is weighted."""
    mom = (pct(D.mom12 / D.vol252) + pct(D.mom6 / D.vol252)) / 2
    trend = D.tmpl.map(sum) / 7 * 60 + pct(D.fromhi) * .4
    qual = (pct(D.ret).fillna(50) + (100 - pct(D.ag3)).fillna(50)) / 2
    D["p_mom"], D["p_smooth"], D["p_trend"], D["p_qual"] = mom, pct(D.smooth), trend, qual
    D["score"] = .45 * mom + .20 * D.p_smooth + .15 * trend + .20 * qual
    return D.sort_values("score", ascending=False)


def choose(D):
    """The best name of every sector that has one ahead of the typical company, then the highest ranks, at most three to a sector."""
    S = D[D.px > D.s50]                                            # a new list starts with names above their 50-day average
    S = S if len(S) >= N else D
    pick = list(S[S.rsp >= 50].drop_duplicates("sec").index)[:N]
    n = D.loc[pick, "sec"].value_counts().to_dict()
    for t in S.index:
        if len(pick) >= N:
            break
        if t not in pick and n.get(D.at[t, "sec"], 0) < SEC_MAX:
            pick.append(t)
            n[D.at[t, "sec"]] = n.get(D.at[t, "sec"], 0) + 1
    P = D.loc[[t for t in D.index if t in pick]]
    w = 1 / P.vol
    w = w / w.sum()
    for _ in range(80):                                            # cap single names and sectors, spread the excess
        w = w.clip(upper=NAME_CAP)
        g = w.groupby(P.sec).transform("sum")
        w = w * np.where(g > SEC_CAP, SEC_CAP / g, 1)
        free = (w < NAME_CAP - 1e-9) & (w.groupby(P.sec).transform("sum") < SEC_CAP - 1e-9)
        gap = 1 - w.sum()
        if gap < 1e-6 or not free.any():
            break
        w[free] += gap * w[free] / w[free].sum()
    return P, w


def prices(names, period):
    """Daily bars by Yahoo symbol, split-adjusted. Names a batch drops are asked for once more on their own."""
    px = {}
    def take(d, one=None):
        if d is None or not len(d):
            return
        for s in ([one] if one and d.columns.nlevels == 1 else d.columns.get_level_values(0).unique()):
            q = (d if one and d.columns.nlevels == 1 else d[s]).dropna(subset=["Close"])
            if len(q) > 60:
                px[s] = q
    for k in range(0, len(names), 130):
        take(yf.download(names[k:k + 130], period=period, interval="1d", auto_adjust=False, group_by="ticker", threads=True, progress=False))
    for s in [s for s in names if s not in px][:40]:
        try:
            take(yf.download([s], period=period, interval="1d", auto_adjust=False, group_by="ticker", threads=False, progress=False), s)
        except Exception as e:
            print("no prices", s, str(e)[:80])
    return px


def topup(px, names, ist):
    """Yahoo withdraws the newest NSE daily bar for some hours overnight, and posts the index late. Rebuild missing days from half-hour bars."""
    day = ist.date() - dt.timedelta(days=(ist.hour, ist.minute) < (15, 50))
    while day.weekday() > 4:
        day -= dt.timedelta(days=1)
    short, n = [s for s in names if s in px and px[s].index[-1].date() < day], 0
    if len(short) < len(names) / 10:
        return
    for k in range(0, len(short), 130):
        d = yf.download(short[k:k + 130], period="5d", interval="30m", auto_adjust=False, group_by="ticker", threads=True, progress=False)
        for s in d.columns.get_level_values(0).unique() if d is not None and len(d) else []:
            z = d[s].dropna(subset=["Close"])
            for x, q in z.groupby(z.index.tz_convert("Asia/Kolkata").date):
                if not px[s].index[-1].date() < x <= day or len(q) < 8 or not .75 < q["Close"].iloc[-1] / px[s]["Close"].iloc[-1] < 1.3:   # not missing, no full session, or a split not yet in the older bars
                    continue
                b = px[s].iloc[-1:].copy()
                b.index = [pd.Timestamp(x)]
                b["Open"], b["High"], b["Low"], b["Close"], b["Volume"] = q["Open"].iloc[0], q["High"].max(), q["Low"].min(), q["Close"].iloc[-1], q["Volume"].sum()
                px[s] = pd.concat([px[s], b])
                n += x == day
    print("momentum: rebuilt", day, "for", n, "of", len(short))


def entry(m, cal):
    """The first close after the list was published and after the prices it was built on."""
    return next((x for x in cal if x > pd.Timestamp(m["d"]) and x + pd.Timedelta(hours=15, minutes=30) > pd.Timestamp(m["made"])), None)


def due(m, day):
    """A new list in the first week of a month, unless the last one is under 20 days old."""
    age = (day - pd.Timestamp(m["d"])).days
    return m["d"][:7] != str(day.date())[:7] and (day.day <= 7 and age >= 20 or age >= 45)


def main():
    base = E.jload(OUT / "india.json", {}) or {}
    co = (E.jload(OUT / "fund.json", {}) or {}).get("co") or {}
    rows = [x for x in base.get("rows") or [] if x.get("rk", 999) <= 250]
    if len(rows) < 200:
        sys.exit("momentum: india.json missing or too short")
    names = [x["t"] for x in rows]
    ask = [E.sym(t) for t in names] + [s for v in BENCH.values() for s in v] + ["^NSEI", "^INDIAVIX"]
    px = prices(ask, "2y")
    ist = E.NOW + dt.timedelta(hours=5, minutes=30)
    topup(px, ask, ist)
    if (ist.hour, ist.minute) < (15, 50):                          # session still open: finished days only
        px = {s: q[[x.date() < ist.date() for x in q.index]] for s, q in px.items()}
    last = stx.mode([px[E.sym(t)].index[-1] for t in names if E.sym(t) in px])
    px = {s: q[q.index <= last] for s, q in px.items()}
    asof = str(last.date())
    try:
        india_market.build(px, rows, last)
    except Exception as e:                                         # the map must never stop the list
        print("map failed", repr(e)[:200])
    bench = {k: next((s for s in v if s in px and px[s].index[-1] == last), None) for k, v in BENCH.items()}
    print("momentum benchmarks", bench)
    F, out = {}, {}
    for x in rows:
        t, q = x["t"], px.get(E.sym(x["t"]))
        w = safe(x, co)
        f = features(q) if q is not None and q.index[-1] == last else None
        if w or f is None:
            out[t] = w[0][0] if w else "Under a year of prices" if q is not None and len(q) < 253 else "No price for the day"
        if f is None:
            continue
        c = co.get(t) or {}
        F[t] = {**f, "n": x["n"], "sec": x["sec"], "ind": x.get("ind"), "b": x["b"], "mc": x["mc"], "pe": x.get("pe"), "fpe": x.get("fpe"), "qe": x.get("qe"),
                "ret": c.get("roe") if x["sec"] in E.FIN else c.get("roce", c.get("roe")), "ag3": c.get("ag3")}
    D = pd.DataFrame.from_dict(F, orient="index")
    D["ret"], D["ag3"] = D["ret"].astype(float), D["ag3"].astype(float)
    D["rsp"] = pct(D.rs)                                           # against every large and mid cap with a year of prices
    why = {}
    for t, f in D.drop(index=[t for t in out if t in D.index]).iterrows():
        if f.mom12 <= 0:
            why[t] = "No 12-month momentum"
        elif f.px < f.s200:
            why[t] = "Below its 200-day average"
        elif max(f.vol, f.vol252) > VOL_MAX or f.jump > JUMP_MAX:
            why[t] = "Lottery-like moves"
        elif f.tv < TV_MIN:
            why[t] = "Thinly traded"
    R = rank(D.drop(index=[t for t in D.index if t in why or t in out]).copy())
    if len(R) < N:
        sys.exit(f"momentum: only {len(R)} names in an uptrend")
    P, w = choose(R)
    nif, vix = px.get("^NSEI"), px.get("^INDIAVIX")
    nb = next(px[s] for s in [bench["n50"], *BENCH["n50"]] if s in px)["Close"]
    gate = {"nifty200": r(nb.iloc[-1] / nb.iloc[-200:].mean() - 1), "vix": r(vix["Close"].iloc[-1], 1) if vix is not None else None}
    gate["exp"] = OFF if gate["nifty200"] < 0 and (gate["vix"] or 0) > VIX_OFF else 1
    watch = E.jload(E.ROOT / "_models" / "india_watch.json", {}) or {}
    chk = {**(watch.get("checked") or {}), **(watch.get("checked_mom") or {})}

    # frozen monthly lists
    track = E.jload(OUT / "mom_track.json", []) or []
    if all(bench.values()) and (not track or due(track[-1], last)):
        prev = track[-1]["w"] if track else {}
        new = {t: round(float(w[t]) * gate["exp"], 4) for t in P.index}
        turn = sum(abs(new.get(t, 0) - prev.get(t, 0)) for t in set(new) | set(prev))
        track.append({"d": asof, "made": ist.strftime("%Y-%m-%dT%H:%M"), "bench": bench, "w": new, "exp": gate["exp"], "turn": round(turn, 3), "cost": round(turn * COST, 5)})
    nav, bn, line, cal = 1., [1.] * len(BENCH), [], nb.index
    for i, m in enumerate(track):
        nx = entry(track[i + 1], cal) if i + 1 < len(track) else None
        path = m.get("path")                                       # finished month: its daily path was stored when it closed
        if path is None:
            a, path = entry(m, cal), []
            if a is None:
                continue
            since = lambda s, d: (lambda c: c.iloc[-1] / c.iloc[0] - 1 if len(c) else 0.)(px[s]["Close"][(px[s].index >= a) & (px[s].index <= d)] if s in px else [])
            for d in cal[(cal > a if i else cal >= a) & (cal <= (nx if nx is not None else last))]:   # a new list's first day is the old list's last
                path.append([str(d.date()), r(sum(x * since(E.sym(t), d) for t, x in m["w"].items()) - m["cost"], 6), *[r(since(m["bench"][k], d), 6) for k in BENCH]])
            if nx is not None:
                m["path"] = path
        line += [[d, r(nav * (1 + g)), *[r(v * (1 + x)) for v, x in zip(bn, b)]] for d, g, *b in path]
        if path:
            nav, bn = nav * (1 + path[-1][1]), [v * (1 + x) for v, x in zip(bn, path[-1][2:])]
    E.jdump(OUT / "mom_track.json", track)
    first = entry(track[0], cal) if track else None
    turn = next(x for x in pd.date_range(track[-1]["d"], periods=4, freq="MS") if (x - pd.Timestamp(track[-1]["d"])).days >= 14) if track else None   # month of the next change

    def card(t, f, wt=None):
        stop = max(f.px - 3 * f.atr, min(f.low20, f.s50) - .25 * f.atr)
        return {"t": t, "n": f.n, "sec": f.sec, "ind": f.ind, "b": f.b, "w": r(wt, 4), "px": r(f.px, 2), "d1": r(f.d1), "m1": r(f.m1), "m3": r(f.m3), "m12": r(f.m12), "mom12": r(f.mom12), "mom6": r(f.mom6),
                "smooth": r(f.smooth, 3), "hi": r(f.fromhi), "h52": r(f.hi, 1), "s50": r(f.s50, 1), "s200": r(f.s200, 1), "sup": r(min(f.low20, f.s50) if f.px > f.s50 else f.low20, 1), "stop": r(min(stop, f.px * .97), 1), "rsi": r(f.rsi, 0),
                "vol": r(f.vol * 252 ** .5, 3), "tm": int(sum(f.tmpl)) + int(f.rsp >= 70), "rsp": r(f.rsp, 0), "set": setup(f), "pe": f.pe, "fpe": f.fpe, "qe": f.qe, "score": r(f.score, 1),
                "p": [r(f.p_mom, 0), r(f.p_smooth, 0), r(f.p_trend, 0), r(f.p_qual, 0)], "gc": chk.get(t), "sp": [r(v, 1) for v in px[E.sym(t)]["Close"].iloc[-250::5]]}

    # what is shown is the month's fixed list with today's levels, not a fresh pick every day
    held = track[-1]["w"] if track else {t: float(w[t]) for t in P.index}
    for k in ("score", "p_mom", "p_smooth", "p_trend", "p_qual"):
        D[k] = R[k]
    H = D.loc[[t for t in held if t in D.index]]
    note = {t: out.get(t) or why.get(t) for t in held}
    rest = R.drop(index=[t for t in held if t in R.index])
    bo = rest[[bool(f.brk and (f.volx or 0) >= 1.4 and sum(f.tmpl) >= 6) for _, f in rest.iterrows()]].head(8)
    cnt = {}
    for v in [*out.values(), *why.values()]:
        cnt[v] = cnt.get(v, 0) + 1
    clean = lambda o: {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in o.items()}
    E.jdump(OUT / "momentum.json", {"updated": E.NOW.strftime("%Y-%m-%dT%H:%MZ"), "asof": asof, "uni": len(rows), "elig": len(R), "secs": sorted(P.sec.unique()), "none": sorted({x["sec"] for x in rows if x.get("sec")} - set(P.sec)), "gate": gate, "cut": cnt,
                                   "hold": [clean({**card(t, f, held[t]), **({"out": note[t]} if note[t] else {})}) for t, f in H.iterrows()], "next": [clean(card(t, f)) for t, f in rest.head(10).iterrows()], "brk": [clean(card(t, f)) for t, f in bo.iterrows()],
                                   "track": {"start": str(first.date()) if first is not None else None, "next": turn.strftime("%B %Y") if turn is not None else None, "set": track[-1]["d"] if track else None, "lists": len(track), "line": line, "now": track[-1] if track else None}})
    print("momentum", asof, "universe", len(rows), "eligible", len(R), "gate", gate, "cut", cnt)
    for t, f in H.iterrows():
        x = card(t, f, held[t])
        print("HOLD", t, f.b, f.sec, "|", {k: x[k] for k in ("w", "px", "mom12", "mom6", "m1", "smooth", "hi", "vol", "tm", "rsp", "rsi", "sup", "stop", "set", "fpe", "score", "p")}, "" if x["gc"] else "UNCHECKED")
    print("NEXT", list(rest.head(15).index))
    print("BREAKOUT", list(bo.index))
    print("TOP BY SECTOR", {s: list(g.index[:4]) for s, g in R.groupby("sec", sort=False)})


if __name__ == "__main__":
    main()
