"""2027 Irrational Ideas tab: nightly prices -> data/ideas/live.json and data/ideas/px.json

Reads the static files written with each research update:
  data/ideas/list.json   the 76 names (Yahoo ticker in "t", one-page note, price cases)
  data/ideas/past.json   earlier yearly lists, scored from the day they were published
Writes
  live.json   last price, returns, trend and a few valuation figures per ticker; past-list results
  (live.json "ours" holds the tracker of data/ideas/picks.json, our own picks compared with his)
  px.json     daily closes since the end of last year, for the small chart in each note
Results of a finished yearly list are computed once and then kept.
"""
import json, os, datetime as dt
import numpy as np
import pandas as pd
import yfinance as yf
import themes_engine as TE
import tv_closes as TVC

ROOT = "data/ideas"
P = lambda f: os.path.join(ROOT, f)


def read(f, default=None):
    try:
        with open(P(f)) as h:
            return json.load(h)
    except Exception:
        return default


def write(f, o):
    with open(P(f), "w") as h:
        json.dump(o, h, separators=(",", ":"), ensure_ascii=False)


def sig(x, n=5):
    return None if x is None or not np.isfinite(x) else float(f"{x:.{n}g}")


def span(s, d0, d1=None):
    """Return over a period: last close on or before d0 to last close on or before d1 (or latest)."""
    s = s.dropna()
    a = s[s.index <= pd.Timestamp(d0)]
    b = s[s.index <= pd.Timestamp(d1)] if d1 else s
    if not len(a) or not len(b) or (pd.Timestamp(d0) - a.index[-1]).days > 12:
        return None
    return TE.num(b.iloc[-1] / a.iloc[-1] - 1)


def closes(tickers, start, end=None):
    out = {}
    for i in range(0, len(tickers), 40):
        ch = tickers[i:i + 40]
        for k in range(3):
            try:
                raw = yf.download(ch, start=start, end=end, interval="1d", auto_adjust=True, progress=False,
                                  group_by="column", threads=False)["Close"]
                if isinstance(raw, pd.Series):
                    raw = raw.to_frame(ch[0])
                raw.index = pd.to_datetime(raw.index).tz_localize(None)
                for t in raw.columns:
                    if raw[t].notna().any():
                        out[t] = raw[t].dropna()
                break
            except Exception as e:
                print("retry", k, e)
    return out


VAL = {"marketCap": "mc", "forwardPE": "fpe", "priceToBook": "pb", "targetMeanPrice": "tgt",
       "numberOfAnalystOpinions": "na", "currency": "cur"}


def valuation(t, old):
    try:
        i = yf.Ticker(t).info or {}
        r = {v: (i.get(k) if isinstance(i.get(k), str) else TE.num(i.get(k), 3)) for k, v in VAL.items()}
        if r.get("mc"):
            return {k: v for k, v in r.items() if v is not None}
    except Exception as e:
        print("valuation", t, e)
    return {k: v for k, v in (old or {}).items() if k in VAL.values()}


# Shares split off after we started tracking: parent -> (new share, first trading day, last close before the split).
# One new share per old one, so parent + new share keeps the holding whole.
SPIN = {"FLEX": ("AXM", "2027-01-04", 85.97)}


def join_spins(px):
    for t, (new, d0, p0) in SPIN.items():
        if t not in px:
            continue
        d0 = pd.Timestamp(d0)
        s = px[t].dropna()
        old, cur = s[s.index < d0], s[s.index >= d0]
        if not len(old) or not len(cur):
            continue
        if abs(old.iloc[-1] / p0 - 1) > 0.02 and old.index[-1] >= d0 - pd.Timedelta(days=5):
            old = old * (p0 / old.iloc[-1])      # Yahoo has scaled the old prices for the split: undo it
        add = px[new].dropna() if new in px else pd.Series(dtype=float)
        both = (cur + add.reindex(cur.index)).dropna()   # a day without the new share's price is left out
        px[t] = pd.concat([old, both]).reindex(px.index)
        print("joined", t, new, len(both), "days")
    return px


def late_bars(px):
    """Yahoo withdraws the newest US close overnight: take it from TradingView if it is missing."""
    f = {t: pd.DataFrame({"Close": px[t].dropna()}) for t in px if "." not in t and px[t].notna().any()}
    for t, b in TVC.fill(f).items():
        px.loc[b.index[0], t] = float(b["Close"].iloc[0])
    return px.sort_index()


def ours(px, L, val_old):
    """Our own picks, equal weight from the close in picks.json, against his list and the chip fund."""
    K = read("picks.json")
    if not K:
        return None
    d0 = pd.Timestamp(K["from"])
    days = px.index[(px.index > d0) & px["SPY"].notna()]

    def rel(t):
        s = px[t].dropna() if t in px else pd.Series(dtype=float)
        b = s[s.index <= d0]
        if not len(b) or (d0 - b.index[-1]).days > 7:
            return None
        return pd.concat([pd.Series([1.0], index=[d0]), (s / b.iloc[-1]).reindex(s.index.union(days)).ffill().reindex(days).fillna(1.0)])
    grp = {"p": [r["t"] for r in K["rows"]], "top": [r["t"] for r in L["rows"] if r.get("top") and r.get("side", "long") in (None, "long")],
           "SMH": ["SMH"], "SPY": ["SPY"]}
    R = {t: rel(t) for g in grp.values() for t in g}
    last = lambda q: None if q is None else TE.num(q.iloc[-1] - 1)
    cur = {k: pd.concat([R[t] for t in g if R[t] is not None], axis=1).mean(axis=1) for k, g in grp.items() if any(R[t] is not None for t in g)}
    m = {}
    for k in {r["m"] for r in K["rows"]}:
        v = [R[r["t"]] for r in K["rows"] if r["m"] == k and R[r["t"]] is not None]
        m[k] = last(pd.concat(v, axis=1).mean(axis=1)) if v else None
    have = {r["t"] for r in L["rows"] if r.get("t")}
    st = {t: {**(TE.stock_stats(px[t], None) or {}), **valuation(t, val_old.get(t))} for t in grp["p"] if t not in have and t in px}
    return {"from": K["from"], "asOf": (days[-1] if len(days) else d0).strftime("%Y-%m-%d"), "r": {t: last(R[t]) for t in grp["p"]},
            "g": {k: last(q) for k, q in cur.items()}, "m": m, "px": st,
            "d": [d.strftime("%Y-%m-%d") for d in [d0, *days]], "c": {k: [TE.num(x) for x in q] for k, q in cur.items()}}


def main():
    L, past, old = read("list.json"), read("past.json", {"lists": []}), read("live.json", {}) or {}
    tick = [r["t"] for r in L["rows"] if r.get("t")]
    bench = L.get("bench", ["SPY", "SMH"])
    live26 = [r["t"] for x in past["lists"] if not x.get("d1") for r in x["rows"]]
    mine = [r["t"] for r in (read("picks.json") or {"rows": []})["rows"]]
    allt = sorted(set(tick) | set(bench) | set(live26) | set(mine) | ({v[0] for t, v in SPIN.items() if pd.Timestamp.now() >= pd.Timestamp(v[1])}))
    px, hi, lo = TE.download(allt)
    px = px.loc[:, px.notna().any()]
    miss = [t for t in allt if t not in px]
    if len(miss) > len(allt) * 0.4:
        raise SystemExit(f"too many missing prices ({len(miss)}), keeping the last file")
    px = join_spins(late_bars(px))
    print(f"prices {len(allt) - len(miss)}/{len(allt)}; missing {miss}")

    O = old.get("px", {})
    out = {}
    for t in tick:
        st = TE.stock_stats(px[t], L["added"]) if t in px else None
        o = O.get(t) or {}
        out[t] = {**(st or {k: v for k, v in o.items() if k not in VAL.values()}), **valuation(t, o)}
    bst = {b: TE.stock_stats(px[b], L["added"]) for b in bench if b in px}

    # yearly lists
    res = dict(old.get("lists", {}))
    for x in past["lists"]:
        if x.get("d1") and res.get(x["id"], {}).get("final"):
            continue
        names = [r["t"] for r in x["rows"]]
        if x.get("d1"):  # finished list: one download of its own period
            c = closes(sorted(set(names) | set(bench)), (pd.Timestamp(x["d0"]) - pd.Timedelta(days=14)).strftime("%Y-%m-%d"),
                       (pd.Timestamp(x["d1"]) + pd.Timedelta(days=2)).strftime("%Y-%m-%d"))
        else:
            c = {t: px[t].dropna() for t in set(names) | set(bench) if t in px}
        r = {t: span(c[t], x["d0"], x.get("d1")) for t in names if t in c}
        b = {t: span(c[t], x["d0"], x.get("d1")) for t in bench if t in c}
        got = sum(v is not None for v in r.values())
        res[x["id"]] = {"r": r, "b": b, "final": bool(x.get("d1") and got >= len(names) - 1),
                        "to": x.get("d1") or max(s.index[-1] for s in c.values()).strftime("%Y-%m-%d")}
        print(x["id"], f"{got}/{len(names)}", b)

    live = {"updated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
            "asOf": px["SPY"].dropna().index[-1].strftime("%Y-%m-%d") if "SPY" in px else None,
            "bench": bst, "px": out, "lists": res,
            "ours": ours(px, L, (old.get("ours") or {}).get("px", {}))}
    if old and {k: v for k, v in old.items() if k != "updated"} == {k: v for k, v in live.items() if k != "updated"}:
        print("nothing new"); return
    write("live.json", live)

    # closes since the end of last year (kept growing through the year, so each daily change stays small)
    last = px.index[-1]
    start = pd.Timestamp(last.year - (1 if last.month <= 6 else 0), 1, 1) - pd.Timedelta(days=4)
    if last.month <= 6:
        start = max(start, last - pd.Timedelta(days=380))
        start = pd.Timestamp(start.year, start.month, 1)
    sub = px.loc[start:, [t for t in tick + bench if t in px]].dropna(how="all")
    write("px.json", {"d": [d.strftime("%Y-%m-%d") for d in sub.index],
                      "c": {t: [sig(v) for v in sub[t].values] for t in sub.columns}})
    print("wrote", P("live.json"), os.path.getsize(P("live.json")), P("px.json"), os.path.getsize(P("px.json")))


if __name__ == "__main__":
    main()
