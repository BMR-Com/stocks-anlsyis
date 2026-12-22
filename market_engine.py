#!/usr/bin/env python3
"""
Market tab engine: daily market summary for the S&P 500 (data/market.json).

Reads only the local price store (hist_store) plus data/themes.json, so it runs after the hist step.
Weekly (or when the cache is missing) it refreshes two small caches from the network, each optional:
  data/market_shares.json  shares outstanding per ticker (SEC XBRL frames, dei:EntityCommonStockSharesOutstanding)
  data/market_meta.json    GICS sector / sub-industry per S&P 500 ticker (Wikipedia constituents table)
Market cap = shares x last close.  Fallback order: SEC shares -> Yahoo market cap already stored in
data/sec/summary.json (implied shares) -> dollar-volume proxy (flagged with "px":1 on the row).

Output (compact): header quotes, breadth (+history), regime read, sector table (cap-weighted returns,
RS vs SPY, Mansfield RS, breadth), RRG tails (weekly JdK-style RS-Ratio / RS-Momentum), theme table,
per-stock rows for the treemap and movers, and a plain-English summary built from the numbers.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import time

import numpy as np
import pandas as pd

import hist_store as H

OUT = os.path.join("data", "market.json")
SHARES = os.path.join("data", "market_shares.json")
META = os.path.join("data", "market_meta.json")
NOW = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
CONTACT = os.environ.get("SEC_CONTACT", "").strip()
UA = f"BMR-Com Research {CONTACT}" if CONTACT else "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)"
REFRESH_DAYS = 7
OFFLINE = os.environ.get("MARKET_OFFLINE") == "1"

SECTOR_ETF = {
    "Information Technology": "XLK", "Financials": "XLF", "Health Care": "XLV", "Consumer Discretionary": "XLY",
    "Communication Services": "XLC", "Industrials": "XLI", "Consumer Staples": "XLP", "Energy": "XLE",
    "Utilities": "XLU", "Real Estate": "XLRE", "Materials": "XLB",
}
SECTOR_SHORT = {
    "Information Technology": "Technology", "Communication Services": "Communication", "Consumer Discretionary": "Cons. Discretionary",
    "Consumer Staples": "Cons. Staples", "Health Care": "Health Care", "Financials": "Financials", "Industrials": "Industrials",
    "Energy": "Energy", "Utilities": "Utilities", "Real Estate": "Real Estate", "Materials": "Materials",
}
# extra RRG members (vs SPY)
RRG_EXTRA = {"QQQ": "Nasdaq 100", "IWM": "Russell 2000", "SMH": "Semiconductors", "KRE": "Regional banks",
             "GLD": "Gold", "TLT": "Long Treasuries", "EEM": "Emerging mkts", "ARKK": "Innovation (ARKK)"}
# header strip
HEAD = [("SPY", "S&P 500"), ("QQQ", "Nasdaq 100"), ("IWM", "Russell 2000"), ("DIA", "Dow"),
        ("^VIX", "VIX"), ("^TNX", "10Y yield"), ("TLT", "20Y+ Tsy"), ("DX-Y.NYB", "Dollar"),
        ("GLD", "Gold"), ("USO", "Oil"), ("HYG", "High yield"), ("BTC-USD", "Bitcoin")]
LEVEL = {"^VIX", "^TNX"}          # show point change, not % change
PERIODS = [("d1", 1), ("w1", 5), ("m1", 21), ("m3", 63), ("ytd", None), ("y1", 252)]


def log(*a):
    print("[market]", *a, flush=True)


def rnd(x, n=4):
    if x is None:
        return None
    try:
        x = float(x)
    except Exception:
        return None
    return round(x, n) if math.isfinite(x) else None


def jload(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return default


def jdump(obj, p):
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, separators=(",", ":"), allow_nan=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    os.replace(tmp, p)


def stale(p, days=REFRESH_DAYS):
    d = jload(p)
    if not d or not d.get("updated"):
        return True
    try:
        t = dt.datetime.strptime(d["updated"][:10], "%Y-%m-%d")
        return (NOW - t).days >= days
    except Exception:
        return True


# ------------------------------------------------------------------ network caches (optional)
def http_json(url, timeout=40):
    import requests
    r = requests.get(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip, deflate"}, timeout=timeout)
    r.raise_for_status()
    return r.json()


def refresh_shares():
    """SEC frames -> {ticker: shares}. Merges the 3 newest available quarterly frames (newest wins per CIK)."""
    if OFFLINE or not stale(SHARES):
        return
    try:
        tick = http_json("https://www.sec.gov/files/company_tickers.json")
        cik2t = {}
        for v in tick.values():
            cik2t.setdefault(int(v["cik_str"]), []).append(str(v["ticker"]).upper().replace(".", "-"))
    except Exception as e:
        log("company_tickers unavailable:", repr(e)[:120]); return
    today = NOW.date()
    q = (today.month - 1) // 3 + 1
    yr = today.year
    frames, got = [], 0
    for _ in range(8):
        url = f"https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{yr}Q{q}I.json"
        try:
            d = http_json(url, timeout=60)
            if d.get("data"):
                frames.append((f"CY{yr}Q{q}I", d["data"]))
                got += 1
                log(f"frame CY{yr}Q{q}I: {len(d['data'])} rows")
        except Exception as e:
            log(f"frame CY{yr}Q{q}I unavailable:", repr(e)[:100])
        time.sleep(0.25)
        if got >= 3:
            break
        q -= 1
        if q == 0:
            q, yr = 4, yr - 1
    if not frames:
        return
    sh, src = {}, {}
    for name, rows in reversed(frames):           # oldest first, newer overwrite
        for r in rows:
            try:
                cik, val = int(r["cik"]), float(r["val"])
            except Exception:
                continue
            if val <= 0:
                continue
            for t in cik2t.get(cik, []):
                sh[t] = val
                src[t] = name
    out = {"updated": NOW.strftime("%Y-%m-%dT%H:%MZ"), "frames": [f[0] for f in frames],
           "cik": {t: c for c, ts in cik2t.items() for t in ts if t in sh}, "shares": sh}
    jdump(out, SHARES)
    log(f"shares cached for {len(sh)} tickers")


def refresh_meta():
    if OFFLINE or not stale(META):
        return
    try:
        try:
            import scan_engine as SE
            tables = SE._read_html("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies")
        except Exception:
            import io, requests
            r = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers={"User-Agent": UA}, timeout=40)
            tables = pd.read_html(io.StringIO(r.text))
        t = tables[0]
        cols = {str(c): c for c in t.columns}
        sub_c = next((cols[c] for c in cols if "Sub" in c), None)
        meta = {}
        for _, row in t.iterrows():
            s = str(row["Symbol"]).replace(".", "-")
            meta[s] = {"n": str(row.get("Security", "")), "g": str(row.get("GICS Sector", "")),
                       "sub": str(row[sub_c]) if sub_c is not None else None,
                       "cik": int(row["CIK"]) if "CIK" in t.columns and str(row["CIK"]).isdigit() else None}
        if len(meta) > 400:
            jdump({"updated": NOW.strftime("%Y-%m-%dT%H:%MZ"), "meta": meta}, META)
            log(f"meta cached for {len(meta)} tickers")
    except Exception as e:
        log("S&P meta unavailable:", repr(e)[:160])


# ------------------------------------------------------------------ helpers
def ret(c, n):
    if c is None or len(c) <= n:
        return None
    a, b = c.iloc[-1 - n], c.iloc[-1]
    return b / a - 1 if a and a > 0 else None


def ytd_ret(c, asof):
    prev = c[c.index < pd.Timestamp(asof.year, 1, 1)]
    if not len(prev):
        return None
    return c.iloc[-1] / prev.iloc[-1] - 1


def start_px(c, key, n, asof):
    if key == "ytd":
        prev = c[c.index < pd.Timestamp(asof.year, 1, 1)]
        return prev.iloc[-1] if len(prev) else None
    return c.iloc[-1 - n] if len(c) > n else None


def all_rets(c, asof):
    out = {}
    for k, n in PERIODS:
        out[k] = ytd_ret(c, asof) if k == "ytd" else ret(c, n)
    out["m6"] = ret(c, 126)
    return out


def rrg(rs_w, n=12, tail=6):
    """JdK-style approximation on weekly RS line. ratio = 100 + z(RS vs its n-week mean), momentum = 100 + z(1-week ROC of ratio)."""
    rs = rs_w.dropna()
    if len(rs) < 3 * n:
        return None
    rs = rs.ewm(span=3, adjust=False).mean()                     # light smoothing of the raw RS line
    m, s = rs.rolling(n).mean(), rs.rolling(n).std()
    ratio = 100 + (rs - m) / s
    roc = ratio.pct_change() * 100
    rm, rsd = roc.rolling(n).mean(), roc.rolling(n).std()
    mom = 100 + (roc - rm) / rsd
    df = pd.DataFrame({"x": ratio, "y": mom}).replace([np.inf, -np.inf], np.nan).dropna().tail(tail)
    if len(df) < 2:
        return None
    return [[d.strftime("%Y-%m-%d"), rnd(x, 2), rnd(y, 2)] for d, x, y in zip(df.index, df.x, df.y)]


def quadrant(x, y):
    if x is None or y is None:
        return None
    return "Leading" if x >= 100 and y >= 100 else "Weakening" if x >= 100 else "Lagging" if y < 100 else "Improving"


def pct(x, d=1):
    return "n/a" if x is None else f"{x * 100:+.{d}f}%"


# ------------------------------------------------------------------ main build
def build():
    idx = jload(os.path.join("data", "hist", "index.json"), {}) or {}
    meta = (jload(META, {}) or {}).get("meta", {})
    shares_c = jload(SHARES, {}) or {}
    shares = shares_c.get("shares", {})
    sec_cik = jload(os.path.join("data", "sec", "_sec_tickers.json"), {}) or {}
    ycap = {}
    for p in (os.path.join("data", "sec", "summary.json"), os.path.join("data", "sec", "universe.json")):
        d = jload(p, {}) or {}
        for r in d.get("rows") or d.get("companies") or []:
            if r.get("mcap") and r.get("t") and r["t"] not in ycap:
                ycap[r["t"]] = (float(r["mcap"]), (d.get("updated") or "")[:10])

    # ---- universe: S&P 500 members (GICS sector known)
    gics = set(SECTOR_ETF)
    uni = {}
    for s, v in idx.items():
        if v.get("k") != "stock":
            continue
        m = meta.get(s)
        if meta and not m:
            continue                                  # meta present -> it defines membership
        g = (m or {}).get("g") or v.get("g")
        if g not in gics:
            continue
        uni[s] = {"n": (m or {}).get("n") or v.get("n") or s, "g": g, "sub": (m or {}).get("sub")}

    spy = H.load("SPY")
    if spy is None or not len(spy):
        log("SPY missing; abort"); return None
    asof = spy.index[-1]
    log(f"universe {len(uni)} names, as of {asof.date()}")

    closes, rows, dvol = {}, {}, {}
    for s in uni:
        df = H.load(s)
        if df is None or len(df) < 30:
            continue
        if (asof - df.index[-1]).days > 6:            # delisted / stale
            continue
        c = df["Close"].astype(float)
        c = c[c > 0]
        closes[s] = c
        tail = df.tail(60)
        dvol[s] = float((tail["Close"] * tail["Volume"]).median() or 0)

    # ---- market caps
    def cik_of(t):
        return (shares_c.get("cik") or {}).get(t) or (sec_cik.get(t) or {}).get("cik") or (meta.get(t) or {}).get("cik")

    mc, proxy = {}, set()
    for s, c in closes.items():
        px = c.iloc[-1]
        if s in ycap:                                 # Yahoo market cap covers every share class -> implied shares
            cap, d0 = ycap[s]
            try:
                p0 = c[c.index <= pd.Timestamp(d0)].iloc[-1] if d0 else px
            except Exception:
                p0 = px
            mc[s] = cap / p0 * px
        elif s in shares:
            mc[s] = shares[s] * px
    # one company, two share classes (GOOG/GOOGL, FOX/FOXA, NWS/NWSA): Yahoo cap is company-wide -> keep one line
    by_cik = {}
    for s in closes:
        k = cik_of(s)
        if k:
            by_cik.setdefault(k, []).append(s)
    drop = set()
    for k, ts in by_cik.items():
        if len(ts) > 1:
            keep = max(ts, key=lambda t: (t in ycap, dvol.get(t, 0)))
            if keep in ycap:                          # company-wide cap on the kept line
                drop.update(t for t in ts if t != keep)
            else:                                     # SEC shares per entity are company-wide too
                drop.update(t for t in ts if t != keep)
    # dollar-volume proxy for the rest, calibrated on names with a real cap
    ratios = [mc[s] / dvol[s] for s in mc if dvol.get(s)]
    k_dv = float(np.median(ratios)) if ratios else 150.0
    for s in closes:
        if s not in mc and s not in drop:
            mc[s] = dvol.get(s, 0) * k_dv
            proxy.add(s)
    log(f"caps: yahoo {sum(1 for s in closes if s in ycap)}, sec {sum(1 for s in closes if s not in ycap and s in shares)}, "
        f"proxy {len(proxy)} (k={k_dv:.0f}), dropped share-class dups {sorted(drop)}")

    # ---- per-stock metrics
    stocks = []
    rs_raw = {}
    for s, c in closes.items():
        if s in drop:
            continue
        r = all_rets(c, asof)
        px = float(c.iloc[-1])
        sma50 = c.tail(50).mean() if len(c) >= 50 else None
        sma200 = c.tail(200).mean() if len(c) >= 200 else None
        df = H.load(s)
        hi = df["High"].astype(float); lo = df["Low"].astype(float)
        h252 = hi.iloc[-253:-1].max() if len(hi) > 30 else None
        l252 = lo.iloc[-253:-1].min() if len(lo) > 30 else None
        hi52 = max(h252, hi.iloc[-1]) if h252 is not None else None
        # IBD-style RS score
        parts = [(ret(c, 63), .4), (ret(c, 126), .2), (ret(c, 189), .2), (ret(c, 252), .2)]
        if all(p[0] is not None for p in parts[:2]):
            av = [(v, w) for v, w in parts if v is not None]
            rs_raw[s] = sum(v * w for v, w in av) / sum(w for _, w in av)
        stocks.append({
            "t": s, "n": uni[s]["n"], "g": uni[s]["g"], "sub": uni[s]["sub"], "mc": mc.get(s, 0), "px": px,
            "r": r, "a50": sma50 is not None and px > sma50, "a200": sma200 is not None and px > sma200,
            "has200": sma200 is not None,
            "nh": h252 is not None and hi.iloc[-1] > h252, "nl": l252 is not None and lo.iloc[-1] < l252,
            "dh": (px / hi52 - 1) if hi52 else None,
            "proxy": s in proxy,
        })
    if rs_raw:
        ser = pd.Series(rs_raw).rank(pct=True)
        for st in stocks:
            v = ser.get(st["t"])
            st["rs"] = int(max(1, min(99, round(v * 99)))) if v is not None and np.isfinite(v) else None
    n = len(stocks)
    log(f"{n} stocks with metrics")

    # ---- breadth (now + history)
    adv = sum(1 for s in stocks if (s["r"]["d1"] or 0) > 0)
    dec = sum(1 for s in stocks if (s["r"]["d1"] or 0) < 0)
    breadth = {
        "n": n, "a50": rnd(sum(s["a50"] for s in stocks) / n, 3), "a200": rnd(sum(s["a200"] for s in stocks) / max(1, sum(s["has200"] for s in stocks)), 3),
        "adv": adv, "dec": dec, "unch": n - adv - dec, "nh": sum(s["nh"] for s in stocks), "nl": sum(s["nl"] for s in stocks),
        "advW": sum(1 for s in stocks if (s["r"]["w1"] or 0) > 0),
    }
    # history: % above 50d / 200d over last ~260 sessions, plus cumulative A-D line
    panel = pd.DataFrame({s: closes[s] for s in closes if s not in drop}).reindex(spy.index).loc[:asof].tail(520)
    panel = panel.ffill(limit=3)
    s50 = panel.rolling(50, min_periods=50).mean()
    s200 = panel.rolling(200, min_periods=200).mean()
    hist_n = 260
    p50 = ((panel > s50) & s50.notna()).sum(axis=1) / s50.notna().sum(axis=1).replace(0, np.nan)
    p200 = ((panel > s200) & s200.notna()).sum(axis=1) / s200.notna().sum(axis=1).replace(0, np.nan)
    chg = panel.pct_change()
    adl = ((chg > 0).sum(axis=1) - (chg < 0).sum(axis=1)).tail(hist_n).cumsum()
    roll_hi = panel.rolling(252, min_periods=120).max()
    roll_lo = panel.rolling(252, min_periods=120).min()
    nhs = (panel >= roll_hi).sum(axis=1)
    nls = (panel <= roll_lo).sum(axis=1)
    hd = panel.index[-hist_n:]
    bh = {
        "d": [d.strftime("%Y-%m-%d") for d in hd],
        "a50": [rnd(x, 3) for x in p50.reindex(hd)], "a200": [rnd(x, 3) for x in p200.reindex(hd)],
        "adl": [int(x) for x in adl.reindex(hd).fillna(0)],
        "nhnl": [int(a - b) for a, b in zip(nhs.reindex(hd).fillna(0), nls.reindex(hd).fillna(0))],
        "spy": [rnd(x, 2) for x in spy["Close"].reindex(hd)],
    }
    breadth["a50w"] = rnd(p50.iloc[-6], 3) if len(p50) > 6 else None
    breadth["a200w"] = rnd(p200.iloc[-6], 3) if len(p200) > 6 else None
    breadth["a50m"] = rnd(p50.iloc[-22], 3) if len(p50) > 22 else None

    # ---- header quotes
    head = []
    for sym, lab in HEAD:
        df = H.load(sym)
        if df is None or len(df) < 30:
            continue
        c = df["Close"].astype(float).dropna()
        if (asof - c.index[-1]).days > 10:
            continue
        lvl = sym in LEVEL
        d1 = (c.iloc[-1] - c.iloc[-2]) if lvl else ret(c, 1)
        w1 = (c.iloc[-1] - c.iloc[-6]) if lvl else ret(c, 5)
        head.append({"s": sym, "l": lab, "px": rnd(c.iloc[-1], 2 if c.iloc[-1] > 10 else 3), "d1": rnd(d1, 4), "w1": rnd(w1, 4),
                     "lvl": lvl, "sp": [rnd(x, 2 if x > 10 else 3) for x in c.tail(40)], "asOf": c.index[-1].strftime("%Y-%m-%d")})

    # ---- regime
    sc = spy["Close"].astype(float)
    spx = float(sc.iloc[-1]); sm50 = float(sc.tail(50).mean()); sm200 = float(sc.tail(200).mean())
    sm200_prev = float(sc.iloc[:-20].tail(200).mean())
    vix = next((h for h in head if h["s"] == "^VIX"), None)
    score = 0
    score += 1 if spx > sm200 else -1
    score += 1 if spx > sm50 else -1
    score += 1 if sm200 > sm200_prev else -1
    score += 1 if (breadth["a200"] or 0) >= .55 else -1 if (breadth["a200"] or 0) < .4 else 0
    score += 1 if (breadth["a50"] or 0) >= .55 else -1 if (breadth["a50"] or 0) < .4 else 0
    if vix:
        score += 1 if vix["px"] < 16 else -1 if vix["px"] > 24 else 0
    label = ("Risk-on uptrend" if score >= 4 else "Constructive" if score >= 2 else "Mixed / transition" if score >= -1
             else "Risk-off correction" if score >= -3 else "Downtrend")
    tone = "up" if score >= 2 else "down" if score <= -2 else "flat"
    regime = {"label": label, "tone": tone, "score": score, "spy": rnd(spx, 2), "sma50": rnd(sm50, 2), "sma200": rnd(sm200, 2),
              "d50": rnd(spx / sm50 - 1, 4), "d200": rnd(spx / sm200 - 1, 4), "slope200": rnd(sm200 / sm200_prev - 1, 4)}
    parts = [f"SPY {'above' if spx > sm200 else 'below'} its 200-day ({pct(spx / sm200 - 1)})",
             f"{'above' if spx > sm50 else 'below'} its 50-day ({pct(spx / sm50 - 1)})",
             f"200-day {'rising' if sm200 > sm200_prev else 'falling'}",
             f"{breadth['a200'] * 100:.0f}% of members above their 200-day"]
    if vix:
        parts.append(f"VIX {vix['px']:.1f}")
    regime["read"] = "; ".join(parts) + "."

    # ---- sectors
    spy_r = all_rets(sc, asof)
    sectors = []
    for g, etf in SECTOR_ETF.items():
        mem = [s for s in stocks if s["g"] == g]
        if not mem:
            continue
        cw = {}
        for k, nn in PERIODS:
            num = den = 0.0
            for st in mem:
                c = closes[st["t"]]
                p0 = start_px(c, k, nn, asof)
                rr = st["r"][k]
                if p0 is None or rr is None or not st["px"]:
                    continue
                w = st["mc"] * p0 / st["px"]           # cap at period start
                num += w * rr; den += w
            cw[k] = rnd(num / den, 4) if den else None
        e = H.load(etf)
        ec = e["Close"].astype(float) if e is not None else None
        er = all_rets(ec, asof) if ec is not None else {}
        mans = None
        if ec is not None:
            ratio = (ec / sc).dropna()
            wk = ratio.resample("W-FRI").last().dropna()
            if len(wk) > 52:
                mans = (wk.iloc[-1] / wk.tail(52).mean() - 1) * 100
        mcs = sum(s["mc"] for s in mem)
        lead = sorted(mem, key=lambda s: -s["mc"])[:3]
        sectors.append({
            "g": g, "s": SECTOR_SHORT[g], "etf": etf, "n": len(mem), "mc": rnd(mcs / 1e9, 0),
            "w": rnd(mcs / sum(s["mc"] for s in stocks), 4), "r": cw,
            "etfR": {k: rnd(er.get(k), 4) for k in ("d1", "w1", "m1", "m3", "m6", "ytd", "y1")},
            "rs3": rnd((er.get("m3") or 0) - (spy_r["m3"] or 0), 4) if er.get("m3") is not None else None,
            "rs6": rnd((er.get("m6") or 0) - (spy_r["m6"] or 0), 4) if er.get("m6") is not None else None,
            "mans": rnd(mans, 2),
            "a50": rnd(sum(s["a50"] for s in mem) / len(mem), 3), "a200": rnd(sum(s["a200"] for s in mem) / len(mem), 3),
            "nh": sum(s["nh"] for s in mem), "nl": sum(s["nl"] for s in mem),
            "top": [s["t"] for s in lead],
        })
    # composite rank: RS 3M, RS 6M, Mansfield, breadth
    if sectors:
        dfm = pd.DataFrame([{"g": s["g"], "a": s["rs3"], "b": s["rs6"], "c": s["mans"], "d": s["a50"]} for s in sectors]).set_index("g")
        comp = dfm.rank(pct=True).mean(axis=1)
        for s in sectors:
            s["score"] = rnd(comp.get(s["g"]) * 100, 0)
        sectors.sort(key=lambda s: -(s["score"] or 0))
        for i, s in enumerate(sectors):
            s["rank"] = i + 1

    # ---- RRG (weekly, vs SPY)
    spy_w = sc.resample("W-FRI").last()
    rrg_out = []
    def add_rrg(sym, lab, kind, series=None):
        if series is None:
            df = H.load(sym)
            if df is None:
                return
            series = df["Close"].astype(float)
        w = series.resample("W-FRI").last()
        rs = (w / spy_w.reindex(w.index)).dropna()
        tail = rrg(rs)
        if tail:
            rrg_out.append({"s": sym, "l": lab, "k": kind, "tail": tail, "q": quadrant(tail[-1][1], tail[-1][2])})
    for g, etf in SECTOR_ETF.items():
        add_rrg(etf, SECTOR_SHORT[g], "sector")
    for sym, lab in RRG_EXTRA.items():
        add_rrg(sym, lab, "extra")

    # ---- themes (read themes.json; no recomputation of baskets)
    th = jload(os.path.join("data", "themes.json"), {}) or {}
    bench = (th.get("bench") or {}).get("SPY") or {}
    themes = []
    for t in th.get("themes", []):
        a = t.get("agg") or {}
        rel = {k: rnd(a.get(k) - bench.get(k), 4) if a.get(k) is not None and bench.get(k) is not None else None
               for k in ("d1", "w1", "m1", "m3", "m6", "ytd")}
        row = {"id": t.get("id"), "name": t.get("name"), "grp": t.get("group"), "side": t.get("side"), "nn": len(t.get("rows") or []),
               "r": {k: rnd(a.get(k), 4) for k in ("d1", "w1", "m1", "m3", "m6", "ytd", "since")}, "rel": rel,
               "a50": rnd(t.get("above50"), 3), "top": [r["t"] for r in sorted(t.get("rows") or [], key=lambda r: -(r.get("m1") or -9))[:3]]}
        # RS score: average of 1M and 3M excess vs SPY
        xs = [v for v in (rel.get("m1"), rel.get("m3")) if v is not None]
        row["rs"] = rnd(sum(xs) / len(xs), 4) if xs else None
        themes.append(row)
        ser = t.get("series") or {}
        if ser.get("d") and len(ser["d"]) >= 150 and t.get("side") != "short":
            s_ = pd.Series(ser["v"], index=pd.to_datetime(ser["d"]), dtype=float).dropna()
            add_rrg(t["id"], t["name"], "theme", s_)
    themes.sort(key=lambda r: -(r["rs"] if r["rs"] is not None else -9))
    for i, r in enumerate(themes):
        r["strong"] = i < 3 and (r["rs"] or 0) > 0

    # ---- compact per-stock rows: [t, name, sectorIdx, subIdx, mcap $bn, px, d1,w1,m1,m3,ytd,y1, flags, rs, dist52wHigh]
    secs = [s["g"] for s in sectors] or list(SECTOR_ETF)
    subs = sorted({s["sub"] for s in stocks if s["sub"]})
    rows_out = []
    for s in sorted(stocks, key=lambda s: -s["mc"]):
        fl = (1 if s["a50"] else 0) | (2 if s["a200"] else 0) | (4 if s["nh"] else 0) | (8 if s["nl"] else 0) | (16 if s["proxy"] else 0)
        rows_out.append([s["t"], s["n"][:34], secs.index(s["g"]) if s["g"] in secs else -1,
                         subs.index(s["sub"]) if s["sub"] in subs else -1, rnd(s["mc"] / 1e9, 1), rnd(s["px"], 2)]
                        + [rnd(s["r"][k], 4) for k, _ in PERIODS] + [fl, s.get("rs"), rnd(s["dh"], 3)])

    # ---- summary paragraph
    summary = narrative(asof, spy_r, head, breadth, sectors, themes, rrg_out, stocks, regime)

    return {
        "updated": NOW.strftime("%Y-%m-%dT%H:%MZ"), "asOf": asof.strftime("%Y-%m-%d"),
        "periods": [k for k, _ in PERIODS], "cols": ["t", "n", "sec", "sub", "mcB", "px"] + [k for k, _ in PERIODS] + ["fl", "rs", "dh"],
        "flags": {"a50": 1, "a200": 2, "nh": 4, "nl": 8, "capProxy": 16},
        "capSrc": {"yahoo": sum(1 for s in stocks if s["t"] in ycap), "sec": sum(1 for s in stocks if s["t"] not in ycap and s["t"] in shares),
                   "proxy": len([s for s in stocks if s["proxy"]]), "sharesAsOf": (shares_c.get("updated") or "")[:10] or None,
                   "frames": shares_c.get("frames"), "subInd": bool(subs)},
        "summary": summary, "regime": regime, "head": head, "breadth": breadth, "bhist": bh,
        "spy": {k: rnd(v, 4) for k, v in spy_r.items()},
        "sectors": sectors, "secs": secs, "subs": subs, "rrg": rrg_out, "themes": themes, "stocks": rows_out,
    }


def narrative(asof, spy_r, head, br, sectors, themes, rrg_out, stocks, regime):
    h = {x["s"]: x for x in head}
    day = asof.strftime("%A %b %-d") if os.name != "nt" else asof.strftime("%A %b %d")
    out = []
    s1 = h.get("SPY")
    q = h.get("QQQ"); iw = h.get("IWM")
    if s1:
        verb = "rose" if s1["d1"] > 0 else "fell" if s1["d1"] < 0 else "was flat"
        txt = f"The S&P 500 (SPY) {verb} {abs(s1['d1']) * 100:.1f}% on {day}" if s1["d1"] else f"The S&P 500 (SPY) was flat on {day}"
        txt += f" and is {'up' if s1['w1'] >= 0 else 'down'} {abs(s1['w1']) * 100:.1f}% on the week"
        if q and iw:
            lead = "large-cap growth (QQQ " + pct(q["w1"]) + ")" if q["w1"] > iw["w1"] else "small caps (IWM " + pct(iw["w1"]) + ")"
            lag = "small caps (IWM " + pct(iw["w1"]) + ")" if q["w1"] > iw["w1"] else "the Nasdaq 100 (QQQ " + pct(q["w1"]) + ")"
            txt += f", with {lead} ahead of {lag}"
        out.append(txt + ".")
    if sectors:
        by1 = sorted([s for s in sectors if s["r"].get("w1") is not None], key=lambda s: -s["r"]["w1"])
        if len(by1) >= 2:
            out.append(f"On the week {by1[0]['s']} led ({pct(by1[0]['r']['w1'])}) and {by1[1]['s']} followed ({pct(by1[1]['r']['w1'])}), "
                       f"while {by1[-1]['s']} lagged ({pct(by1[-1]['r']['w1'])}).")
        lead3 = [s["s"] for s in sectors[:3]]
        out.append(f"On 3- and 6-month relative strength the leadership is {', '.join(lead3[:-1])} and {lead3[-1]}; "
                   f"{sectors[-1]['s']} ranks last.")
    a50, a50w = br.get("a50"), br.get("a50w")
    if a50 is not None:
        tr = ""
        if a50w is not None:
            dd = a50 - a50w
            tr = (f", {'up' if dd > 0 else 'down'} from {a50w * 100:.0f}% a week ago" if abs(dd) >= .02 else ", little changed on the week")
        bstate = "broadening" if a50w is not None and a50 - a50w >= .05 else "narrowing" if a50w is not None and a50 - a50w <= -.05 else None
        out.append(f"Breadth: {a50 * 100:.0f}% of S&P 500 members trade above their 50-day average{tr}"
                   f"{' — participation is ' + bstate if bstate else ''}; {br['a200'] * 100:.0f}% are above the 200-day. "
                   f"{br['adv']} advanced and {br['dec']} declined on the day, with {br['nh']} new 52-week highs against {br['nl']} new lows.")
    lead_q = [r["l"] for r in rrg_out if r["k"] == "sector" and r["q"] == "Leading"]
    imp_q = [r["l"] for r in rrg_out if r["k"] == "sector" and r["q"] == "Improving"]
    if lead_q or imp_q:
        t = "On the rotation graph"
        if lead_q:
            t += f" {', '.join(lead_q)} {'sits' if len(lead_q) == 1 else 'sit'} in the Leading quadrant"
        if imp_q:
            t += f"{' and' if lead_q else ''} {', '.join(imp_q)} {'is' if len(imp_q) == 1 else 'are'} improving"
        out.append(t + ".")
    st = [t for t in themes if t.get("strong")]
    if st:
        out.append("Strongest themes vs SPY: " + "; ".join(f"{t['name']} ({pct(t['rel'].get('m1'))} 1M)" for t in st[:3]) + ".")
    v = h.get("^VIX"); tn = h.get("^TNX")
    macro = []
    if v:
        macro.append(f"VIX {v['px']:.1f} ({v['d1']:+.1f})")
    if tn:
        macro.append(f"10-year yield {tn['px']:.2f}% ({tn['w1'] * 100:+.0f} bp on the week)")
    for s, lab in (("GLD", "gold"), ("USO", "oil"), ("DX-Y.NYB", "the dollar")):
        if s in h:
            macro.append(f"{lab} {pct(h[s]['w1'])} w/w")
    if macro:
        out.append("Cross-asset: " + ", ".join(macro) + ".")
    out.append(f"Regime read: {regime['label'].lower()}.")
    return " ".join(out)


def main():
    for fn in (refresh_meta, refresh_shares):
        try:
            fn()
        except Exception as e:
            log(fn.__name__, "failed:", repr(e)[:160])
    d = build()
    if not d:
        sys.exit(0)
    jdump(d, OUT)
    log(f"wrote {OUT}: {os.path.getsize(OUT) / 1024:.0f} KB, {len(d['stocks'])} stocks, {len(d['sectors'])} sectors, {len(d['rrg'])} RRG series")


if __name__ == "__main__":
    main()
