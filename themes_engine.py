"""Thematic watchlists -> data/themes.json

Reads data/themes_config.json (themes, tickers, date added, side), downloads ~2 years of daily
closes from Yahoo for every ticker plus the benchmarks, and writes per-ticker and per-theme
performance: 1D/1W/1M/3M/6M/YTD/1Y, since added, distance to 52-week high, RSI(14), trend vs
50/200-day averages, and an equal-weight basket index (since added, or 1 year) against SPY.
Returns are in each stock's local currency. Short baskets are scored from the short side.
"""
import json, math, datetime as dt
import numpy as np
import pandas as pd
import yfinance as yf

CFG = "data/themes_config.json"
OUT = "data/themes.json"
WINDOWS = {"d1": 1, "w1": 5, "m1": 21, "m3": 63, "m6": 126, "y1": 252}


def num(x, d=4):
    try:
        x = float(x)
        return None if math.isnan(x) or math.isinf(x) else round(x, d)
    except Exception:
        return None


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def download(tickers):
    frames = []
    for i in range(0, len(tickers), 40):
        chunk = tickers[i:i + 40]
        for attempt in range(3):
            try:
                raw = yf.download(chunk, period="2y", interval="1d", auto_adjust=True,
                                  progress=False, group_by="column", threads=False)
                for f in ("Close", "High", "Low"):
                    df = raw[f]
                    if isinstance(df, pd.Series):
                        df = df.to_frame(chunk[0])
                    frames.append(df.add_prefix(f + "|"))
                break
            except Exception as e:
                print("download retry", attempt, e)
    allp = pd.concat(frames, axis=1) if frames else pd.DataFrame()
    got = {c.split("|", 1)[1] for c in allp.columns if c.startswith("Close|") and allp[c].notna().any()}
    for t in [t for t in tickers if t not in got]:  # one more try, one at a time
        try:
            raw = yf.download(t, period="2y", interval="1d", auto_adjust=True, progress=False, threads=False)
            if len(raw):
                if isinstance(raw.columns, pd.MultiIndex):
                    raw.columns = raw.columns.get_level_values(0)
                for f in ("Close", "High", "Low"):
                    allp[f + "|" + t] = raw[f]
                print("retried", t)
        except Exception as e:
            print("retry failed", t, e)
    allp.index = pd.to_datetime(allp.index).tz_localize(None)
    allp = allp.loc[:, ~allp.columns.duplicated()]
    part = lambda f: allp[[c for c in allp.columns if c.startswith(f + "|")]].rename(columns=lambda c: c.split("|", 1)[1])
    return part("Close"), part("High"), part("Low")


def stock_stats(s, added):
    s = s.dropna()
    if len(s) < 30:
        return None
    last = s.iloc[-1]
    r = {"px": num(last, 2), "asOf": s.index[-1].strftime("%Y-%m-%d")}
    for k, n in WINDOWS.items():
        r[k] = num(last / s.iloc[-1 - n] - 1) if len(s) > n else None
    ytd = s[s.index < pd.Timestamp(s.index[-1].year, 1, 1)]
    r["ytd"] = num(last / ytd.iloc[-1] - 1) if len(ytd) else None
    if added:
        base = s[s.index <= pd.Timestamp(added)]
        r["since"] = num(last / base.iloc[-1] - 1) if len(base) else None
    w = s.iloc[-252:]
    r["h52"] = num(last / w.max() - 1)
    r["rsi"] = num(rsi(s).iloc[-1], 1)
    sma50, sma200 = s.rolling(50).mean().iloc[-1], s.rolling(200).mean().iloc[-1]
    r["a50"] = None if np.isnan(sma50) else bool(last > sma50)
    r["a200"] = None if np.isnan(sma200) else bool(last > sma200)
    return r


def pivots(s, k=3):
    v = s.values
    lo = [v[i] for i in range(k, len(v) - k) if v[i] == min(v[i - k:i + k + 1])]
    hi = [v[i] for i in range(k, len(v) - k) if v[i] == max(v[i - k:i + k + 1])]
    return lo, hi


def levels(close, high, low):
    """Technical levels from daily bars: moving averages, ATR, nearest swing support/resistance."""
    c = close.dropna()
    if len(c) < 60:
        return None
    h = high.reindex(c.index).fillna(c)
    l = low.reindex(c.index).fillna(c)
    px = c.iloc[-1]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    lo, _ = pivots(l.iloc[-130:])
    _, hi = pivots(h.iloc[-130:])
    sup = [x for x in lo if x < px * 0.995]
    res = [x for x in hi if x > px * 1.005]
    w = h.iloc[-252:]
    return {"ema20": num(c.ewm(span=20, adjust=False).mean().iloc[-1], 2),
            "sma50": num(c.rolling(50).mean().iloc[-1], 2),
            "sma200": num(c.rolling(200).mean().iloc[-1], 2) if len(c) >= 200 else None,
            "atr": num(tr.rolling(14).mean().iloc[-1], 2),
            "sup1": num(max(sup), 2) if sup else None,
            "sup2": num(sorted(sup)[-2], 2) if len(sup) > 1 else None,
            "res1": num(min(res), 2) if res else None,
            "hi52": num(w.max(), 2), "lo52": num(l.iloc[-252:].min(), 2)}


FUND_KEYS = {"marketCap": "mcap", "forwardPE": "fpe", "trailingPE": "pe", "revenueGrowth": "revG",
             "earningsGrowth": "epsG", "grossMargins": "gm", "operatingMargins": "om",
             "freeCashflow": "fcf", "totalRevenue": "rev", "targetMeanPrice": "target",
             "numberOfAnalystOpinions": "nAnalysts", "recommendationKey": "rec", "shortPercentOfFloat": "si"}


def fundamentals(t):
    out = {}
    try:
        tk = yf.Ticker(t)
        info = tk.info or {}
        for k, v in FUND_KEYS.items():
            x = info.get(k)
            out[v] = x if isinstance(x, str) else num(x, 4)
        if out.get("fcf") and out.get("mcap"):
            out["fcfY"] = num(out["fcf"] / out["mcap"])
        try:
            cal = tk.calendar or {}
            ed = cal.get("Earnings Date") if isinstance(cal, dict) else None
            if ed:
                out["nextEarn"] = str(ed[0])[:10]
        except Exception:
            pass
    except Exception as e:
        print("fundamentals failed", t, e)
    return out


def basket_index(px, tickers, start, side):
    cols = [t for t in tickers if t in px.columns]
    if not cols:
        return None
    sub = px[cols].loc[pd.Timestamp(start):].ffill()
    if sub.empty:                      # theme added after the last close (a weekend or a holiday)
        return None
    sub = sub.loc[:, sub.iloc[0].notna()]
    if sub.empty or len(sub) < 2:
        return None
    rel = (sub / sub.iloc[0]).mean(axis=1)  # equal weight at start, buy and hold
    if side == "short":
        rel = 2 - rel
    return rel


def main():
    cfg = json.load(open(CFG))
    themes, bench = cfg["themes"], cfg.get("benchmarks", ["SPY"])
    tickers = sorted({t for th in themes for t in th["tickers"]} | set(bench))
    px, hi, lo = download(tickers)
    px = px.loc[:, px.notna().any()]
    as_of = (px["SPY"].dropna().index[-1] if "SPY" in px else px.index[-1])
    print(f"prices: {px.shape[1]}/{len(tickers)} tickers, as of {as_of.date()}")

    one_year_ago = (px.index[-1] - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
    spy = px["SPY"].dropna() if "SPY" in px else None
    out_themes, stocks = [], {}
    for th in themes:
        added, side = th.get("added"), th.get("side", "long")
        rows = []
        for t in th["tickers"]:
            st = stock_stats(px[t], added) if t in px else None
            if st:
                stocks[t] = st
            rows.append({"t": t, **(st or {"missing": True})})
        sgn = -1 if side == "short" else 1
        agg = {}
        for k in list(WINDOWS) + ["ytd", "since"]:
            v = [r[k] for r in rows if r.get(k) is not None]
            agg[k] = num(sgn * float(np.mean(v))) if v else None
        start = added if added and added >= one_year_ago else one_year_ago
        idx = basket_index(px, th["tickers"], start, side)
        series = None
        if idx is not None and spy is not None:
            sp = spy.loc[idx.index[0]:]
            sp = sp / sp.iloc[0]
            series = {"d": [d.strftime("%Y-%m-%d") for d in idx.index],
                      "v": [num(x * 100, 2) for x in idx.values],
                      "spy": [num(sp.get(d, np.nan) * 100, 2) for d in idx.index]}
        spy_since = None
        if added and spy is not None:
            b = spy[spy.index <= pd.Timestamp(added)]
            spy_since = num(spy.iloc[-1] / b.iloc[-1] - 1) if len(b) else None
        research = th.get("research")
        if research:
            research = dict(research)
            for p in research.get("picks", []):
                tk = p["t"]
                if tk in px:
                    p["lv"] = levels(px[tk], hi.get(tk, px[tk]), lo.get(tk, px[tk]))
                    p["st"] = stock_stats(px[tk], added)
                p["f"] = fundamentals(tk)
        breadth = [r for r in rows if r.get("a50") is not None]
        out_themes.append({
            "id": th["id"], "name": th["name"], "group": th.get("group", ""), "source": th.get("source", ""),
            "added": added, "side": side, "thesis": th.get("thesis", ""), "agg": agg, "spySince": spy_since,
            "above50": num(sum(r["a50"] for r in breadth) / len(breadth), 2) if breadth else None,
            "indexStart": start, "series": series, "rows": rows, "research": research,
        })

    bstats = {b: stock_stats(px[b], None) for b in bench if b in px}
    json.dump({"updated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
               "asOf": as_of.strftime("%Y-%m-%d"), "bench": bstats,
               "themes": out_themes}, open(OUT, "w"), separators=(",", ":"))
    print(f"wrote {OUT}: {len(out_themes)} themes, {len(stocks)} stocks")


if __name__ == "__main__":
    main()
