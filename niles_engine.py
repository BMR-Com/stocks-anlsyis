"""Dan Niles tab: scores his yearly Top 5 lists -> data/niles/live.json

Reads data/niles/picks.json. Each list is held equal weight from the last close of the year before,
with no changes during the year, dividends included. Cash is the 1-3 month T-bill fund BIL.
Finished years are computed once a name has a price for both year ends; "typed" holds returns
for delisted names that Yahoo no longer serves.
"""
import json, os, datetime as dt
import numpy as np, pandas as pd, yfinance as yf
import tv_closes as TVC

ROOT = "data/niles"
P = lambda f: os.path.join(ROOT, f)
BM = ["SPY", "QQQ"]
r4 = lambda x, n=4: None if x is None or not np.isfinite(x) else round(float(x), n)


def load(tick, start):
    out = {}
    for t in tick:
        for _ in range(3):
            try:
                s = yf.Ticker(t).history(start=start, auto_adjust=True)["Close"].dropna()
                if len(s):
                    s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
                    out[t] = s[~s.index.duplicated()]
                    break
            except Exception as e:
                print("retry", t, e)
    late = TVC.fill({t: pd.DataFrame({"Close": s}) for t, s in out.items()})   # Yahoo withdraws the newest close overnight
    for t, b in late.items():
        out[t] = pd.concat([out[t], b["Close"]])
    return pd.DataFrame(out).sort_index()


def stats(s):
    d = s.pct_change().dropna()
    return {"tot": r4(s.iloc[-1] / s.iloc[0] - 1), "vol": r4(d.std() * 252 ** .5), "dd": r4((s / s.cummax() - 1).min())}


def main():
    K = json.load(open(P("picks.json")))
    lists, typed = K["lists"], K.get("typed", {})
    px = load(sorted({t for x in lists for t in x["t"]} | set(BM)), "2019-12-20")
    if "SPY" not in px or px.shape[1] < 20:
        raise SystemExit("too few prices, keeping the last file")
    px = px[px["SPY"].notna()].ffill(limit=5)
    last, years, nav, curves = px.index[-1], [], [pd.Series([1.0], index=[px.index[px.index.year == 2019][-1]])], {}
    for x in lists:
        y = x["y"]
        base = px.index[px.index.year < y]
        days = px.index[px.index.year == y]
        if not len(base):
            continue
        b = base[-1]
        w = px.loc[[b, *days]]
        rel, ret = [], {}
        for t in x["t"]:
            k = f"{y}:{t}"
            full = t in w and w[t].notna().iloc[0] and w[t].notna().iloc[-1]
            if full:
                q = w[t].ffill() / w[t].iloc[0]
            elif k in typed:   # straight line to the typed year-end result
                q = pd.Series(np.linspace(1, 1 + typed[k], len(w)), index=w.index)
            else:
                print("missing", k); ret[t] = None; continue
            rel.append(q); ret[t] = r4(q.iloc[-1] - 1)
        q = pd.concat(rel, axis=1).mean(axis=1)
        bm = {m: r4(w[m].iloc[-1] / w[m].iloc[0] - 1) for m in BM}
        done = y < last.year or (y == last.year and last.month == 12 and last.day >= 31)
        rec = {"y": y, "r": ret, "avg": r4(q.iloc[-1] - 1), "b": bm, "beat": sum(v is not None and v > bm["SPY"] for v in ret.values()),
               "n": len(ret), "dd": stats(q)["dd"] if len(q) > 2 else None, "done": bool(done), "from": b.strftime("%Y-%m-%d")}
        years.append(rec)
        if done:
            nav.append(nav[-1].iloc[-1] * q.iloc[1:])
        else:
            curves = {"d": [d.strftime("%Y-%m-%d") for d in w.index], "p": [r4(v) for v in q],
                      "s": [r4(v) for v in w["SPY"] / w["SPY"].iloc[0]], "q": [r4(v) for v in w["QQQ"] / w["QQQ"].iloc[0]],
                      "t": {t: [r4(v) for v in w[t] / w[t].iloc[0]] for t in x["t"] if t in w}}
        print(rec)
    N = pd.concat(nav)
    fin = [x for x in years if x["done"]]
    tot = {"p": stats(N), **{m: stats(px.loc[N.index[0]:N.index[-1], m]) for m in BM}}
    for k in tot:
        tot[k]["yr"] = r4((1 + tot[k]["tot"]) ** (1 / len(fin)) - 1)
    m = N.resample("ME").last(); mb = {b: px.loc[N.index[0]:N.index[-1], b].resample("ME").last() for b in BM}
    hist = {"d": [d.strftime("%Y-%m") for d in m.index], "p": [r4(v, 3) for v in m],
            **{b: [r4(v / mb[b].iloc[0], 3) for v in mb[b]] for b in BM}}
    cur = lists[-1]["t"]
    now = {}
    for t in cur + BM:
        s = px[t].dropna(); e = s.iloc[-1]
        now[t] = {"px": r4(e, 2), "m1": r4(e / s.iloc[-22] - 1), "y1": r4(e / s.iloc[-253] - 1), "h52": r4(e / s.iloc[-252:].max() - 1),
                  "v50": r4(e / s.iloc[-50:].mean() - 1), "v200": r4(e / s.iloc[-200:].mean() - 1)}
        if t not in BM and t != "BIL":
            try:
                i = yf.Ticker(t).info or {}
                now[t].update({"fpe": r4(i.get("forwardPE") or np.nan, 1), "mc": r4(i.get("marketCap") or np.nan, 0), "tgt": r4(i.get("targetMeanPrice") or np.nan, 2)})
            except Exception as ex:
                print("info", t, ex)
    out = {"updated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "asOf": last.strftime("%Y-%m-%d"), "years": years, "tot": tot, "hist": hist, "cur": curves, "now": now}
    json.dump(out, open(P("live.json"), "w"), separators=(",", ":"))
    print(json.dumps(tot), json.dumps(now))


if __name__ == "__main__":
    main()
