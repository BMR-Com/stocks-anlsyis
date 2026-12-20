"""Stock Picker layer (kept under _models/, which the Pages site does not publish).

Ranks the SEC coverage set on seven themes, each scored within its sector group and then combined:
  value, quality, growth, momentum, sentiment (estimates and surprises), risk, positioning (short interest and 13F breadth).
A missing theme counts as sector-average. Every signal is winsorized and z-scored inside the sector group (whole universe when a group has fewer than 6 names),
signals are averaged inside a theme, themes are averaged into the composite (a name needs at least 4 themes).
Red flags (distress, manipulation risk, late filings, very weak F-score) are reported as vetoes next to the rank, not
blended into it. Writes data/sec/pick.json (ranks and theme percentiles only).

Inputs: data/sec/rep/index.json, data/sec/{an,rep,yf,short,13f}/<T>.json, data/hist (prices).
No network calls.
"""
import datetime as dt
import json
import math
import statistics as stx
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import hist_store  # noqa: E402

SEC = ROOT / "data" / "sec"
OUT = SEC / "pick.json"
LOG_P = ROOT / "logs" / "sec" / "picker_engine.json"
NOW = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")

THEMES = ["Value", "Quality", "Growth", "Momentum", "Sentiment", "Risk", "Positioning"]


def jload(p):
    try:
        with open(p) as f:
            return json.loads(f.read().replace("NaN", "null").replace("-Infinity", "null").replace("Infinity", "null"))
    except Exception:
        return None


def num(x):
    try:
        f = float(x)
        return f if math.isfinite(f) else None
    except Exception:
        return None


def inv(x):
    x = num(x)
    return 1.0 / x if x and x > 0 else None   # negative earnings -> no earnings-yield reading (treated as missing, not as cheap)


def kpi(an, key):
    for k in (an or {}).get("kpis") or []:
        if k.get("k") == key:
            return num(k.get("v"))
    return None


def prices(t):
    try:
        df = hist_store.load(t)
    except Exception:
        df = None
    if df is None or df.empty:
        c = jload(ROOT / "data" / "charts" / f"{t}.json")
        if not c or not c.get("t"):
            return None
        df = pd.DataFrame({"Close": c["c"]}, index=pd.to_datetime(c["t"]))
    s = df["Close"].astype(float).dropna()
    s.index = pd.to_datetime(s.index)
    return s[~s.index.duplicated(keep="last")].sort_index()


def price_signals(s):
    out = {"mom12_1": None, "mom6_1": None, "vol252": None, "last": None, "px_date": None}
    if s is None or len(s) < 130:
        return out
    end = s.index[-1]
    def at(days):
        sub = s[s.index <= end - pd.Timedelta(days=days)]
        return float(sub.iloc[-1]) if len(sub) else None
    p1, p6, p12 = at(30), at(182), at(365)
    if p1 and p12 and len(s[s.index <= end - pd.Timedelta(days=365)]):
        out["mom12_1"] = p1 / p12 - 1          # 12-month return skipping the latest month (short-term reversal)
    if p1 and p6:
        out["mom6_1"] = p1 / p6 - 1
    r = np.log(s).diff().dropna().iloc[-252:]
    if len(r) > 120:
        out["vol252"] = float(r.std() * math.sqrt(252))
    out["last"], out["px_date"] = float(s.iloc[-1]), s.index[-1].strftime("%Y-%m-%d")
    return out


def rec_score(r):
    n = sum((r.get(k) or 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell"))
    if not n:
        return None
    return (2 * (r.get("strongBuy") or 0) + (r.get("buy") or 0) - (r.get("sell") or 0) - 2 * (r.get("strongSell") or 0)) / n


def signals(row):
    t = row["t"]
    an = jload(SEC / "an" / f"{t}.json") or {}
    rep = jload(SEC / "rep" / f"{t}.json") or {}
    yf = jload(SEC / "yf" / f"{t}.json") or {}
    sh = jload(SEC / "short" / f"{t}.json") or {}
    f13 = jload(SEC / "13f" / f"{t}.json") or {}
    fin = row.get("grp") == "financials"
    me = next((p for p in an.get("peers") or [] if p.get("t") == t), {})
    val = rep.get("val") or {}
    mcap = num(rep.get("mcap"))
    rev0, fcfm = num(val.get("rev0")), kpi(an, "fcfm")
    S = {}
    # ---- value
    S["Value"] = {
        "ey_fwd": inv(me.get("fpe")), "ey_ttm": inv(me.get("pe")),
        "fcf_yield": (fcfm * rev0 / mcap) if (fcfm is not None and rev0 and mcap and not fin) else None,
        "dcf_gap": num(row.get("upside")) if row.get("status") == "ok" else None,   # used as a rank only
    }
    # ---- quality
    ben = (an.get("beneish") or {}).get("m")
    S["Quality"] = {
        "roic": None if fin else kpi(an, "roic"), "roe": kpi(an, "roe") if fin else None,
        "gm": None if fin else kpi(an, "gm"),
        "fscore": num((an.get("piotroski") or {}).get("score")),
        "neg_mscore": -num(ben) if (ben is not None and not fin) else None,
        "moat": num((an.get("moat") or {}).get("score")),
        "neg_issuance": -num((an.get("mgmt") or {}).get("share_change_5y")) if num((an.get("mgmt") or {}).get("share_change_5y")) is not None else None,
    }
    # ---- growth
    re_ = (yf.get("rev_est") or {}).get("+1y") or {}
    ee = (yf.get("eps_est") or {}).get("+1y") or {}
    S["Growth"] = {"revg": kpi(an, "revg"), "epsg": kpi(an, "epsg"),
                   "rev_fwd": num(re_.get("growth")), "eps_fwd": num(ee.get("growth"))}
    # ---- momentum and risk
    ps = price_signals(prices(t))
    S["Momentum"] = {"mom12_1": ps["mom12_1"], "mom6_1": ps["mom6_1"]}
    S["Risk"] = {"neg_vol": -ps["vol252"] if ps["vol252"] is not None else None}
    # ---- sentiment: earnings surprises and the change in the analyst rating mix over 3 months
    ern = [e for e in (yf.get("earnings") or []) if num(e.get("sur")) is not None][-4:]
    recs = {r.get("period"): r for r in yf.get("recs") or []}
    r0, r3 = rec_score(recs.get("0m") or {}), rec_score(recs.get("-3m") or {})
    S["Sentiment"] = {
        "surprise4": stx.median([max(-50.0, min(50.0, num(e["sur"]))) for e in ern]) if ern else None,
        "beat_share": sum(1 for e in ern if num(e["sur"]) > 0) / len(ern) if ern else None,
        "rec_change3m": (r0 - r3) if (r0 is not None and r3 is not None) else None,
    }
    # ---- positioning: short interest (crowded shorts score low) and 13F holder breadth change
    si = (yf.get("si_hist") or [])
    pf = num(si[-1].get("pf")) if si else None
    shs = sh.get("si") or []
    chg3 = None
    if len(shs) >= 7 and num(shs[-1].get("s")) and num(shs[-7].get("s")):
        chg3 = shs[-1]["s"] / shs[-7]["s"] - 1
    holders = num(f13.get("holders"))
    breadth = ((num(f13.get("new_n")) or 0) - (num(f13.get("out_n")) or 0)) / holders if holders else None
    S["Positioning"] = {"neg_short_float": -pf if pf is not None else None,
                        "neg_short_chg3m": -chg3 if chg3 is not None else None, "breadth": breadth}
    # ---- vetoes
    flags = []
    z = (an.get("altman") or {}).get("z")
    # Altman's model misreads utilities, telecoms and property companies (heavy debt by design): only flag it when the
    # F-score agrees the fundamentals are weak
    if (not fin and row.get("grp") not in ("power", "realestate", "communication") and num(z) is not None and z < 1.81
            and (num((an.get("piotroski") or {}).get("score")) or 9) <= 4):
        flags.append("Altman Z in distress zone, weak F-score")
    sgi = ((an.get("beneish") or {}).get("parts") or {}).get("SGI")
    if not fin and num(ben) is not None and ben > -1.78 and (num(sgi) or 1) < 1.3:
        flags.append("Beneish M-score above -1.78")
    fs = S["Quality"]["fscore"]
    if fs is not None and fs <= 2:
        flags.append(f"Piotroski F-score {int(fs)}")
    import re
    cut = (dt.date.today() - dt.timedelta(days=3 * 365)).isoformat()
    for f in an.get("flags") or []:
        if f.get("area") == "Filing warnings" and f.get("sev") == "high":
            d = re.search(r"\d{4}-\d{2}-\d{2}", f.get("msg") or "")
            if not d or d.group(0) >= cut:
                flags.append(f.get("msg"))
    info = {"t": t, "n": rep.get("n") or an.get("n") or t, "grp": row.get("grp"), "grpLabel": an.get("grpLabel") or rep.get("grpLabel"),
            "mcap": mcap, "px": ps["last"], "pxDate": ps["px_date"], "mom12": ps["mom12_1"], "fpe": num(me.get("fpe")),
            "stars": row.get("stars"), "upside": num(row.get("upside")), "flags": flags}
    return info, S


def zscore(vals):
    """winsorize at the 5th/95th percentile, then z-score; None stays None"""
    x = np.array([v if v is not None else np.nan for v in vals], dtype=float)
    ok = ~np.isnan(x)
    if ok.sum() < 4:
        return [None] * len(vals)
    lo, hi = np.nanpercentile(x, 5), np.nanpercentile(x, 95)
    x = np.clip(x, lo, hi)
    sd = np.nanstd(x)
    if not sd:
        return [0.0 if o else None for o in ok]
    z = (x - np.nanmean(x)) / sd
    return [float(v) if o else None for v, o in zip(z, ok)]


def pctile(vals):
    x = pd.Series([v if v is not None else np.nan for v in vals], dtype=float)
    r = x.rank(pct=True)
    return [None if math.isnan(v) else round(float(v) * 100) for v in r]


def main():
    idx = jload(SEC / "rep" / "index.json") or {}
    rows = idx.get("rows") or []
    infos, sigs, log = [], [], {"run": NOW, "n": 0, "errors": [], "coverage": {}}
    for r in rows:
        try:
            i, s = signals(r)
            infos.append(i); sigs.append(s)
        except Exception as e:
            log["errors"].append(f"{r.get('t')}: {type(e).__name__}: {e}")
    n = len(infos)
    groups = {}
    for k, i in enumerate(infos):
        groups.setdefault(i["grp"] or "other", []).append(k)
    theme_z = {th: [None] * n for th in THEMES}
    for th in THEMES:
        keys = sorted({k for s in sigs for k in s[th]})
        per_sig = {}
        for key in keys:
            raw = [s[th].get(key) for s in sigs]
            log["coverage"][f"{th}.{key}"] = sum(v is not None for v in raw)
            z = [None] * n
            small = [k for g in groups.values() if len(g) < 6 for k in g]
            for g in groups.values():
                if len(g) < 6:
                    continue
                for k, v in zip(g, zscore([raw[k] for k in g])):
                    z[k] = v
            if small:   # thin sector groups are scored against the whole universe
                allz = zscore(raw)
                for k in small:
                    z[k] = allz[k]
            per_sig[key] = z
        for k in range(n):
            vals = [per_sig[key][k] for key in keys if per_sig[key][k] is not None]
            theme_z[th][k] = sum(vals) / len(vals) if vals else None
    comp = []
    for k in range(n):
        tz = [theme_z[th][k] for th in THEMES if theme_z[th][k] is not None]
        comp.append(sum(tz) / len(THEMES) if len(tz) >= 4 else None)   # a missing theme counts as sector-average (0), so thin coverage can't inflate a rank
    comp_p = pctile(comp)
    theme_p = {th: pctile(theme_z[th]) for th in THEMES}
    # sector-relative rank of the composite
    sect_p = [None] * n
    for g in groups.values():
        for k, p in zip(g, pctile([comp[k] for k in g])):
            sect_p[k] = p
    out = []
    for k, i in enumerate(infos):
        i.update({"score": comp_p[k], "sectorPct": sect_p[k], "themes": {th: theme_p[th][k] for th in THEMES}})
        out.append(i)
    out.sort(key=lambda r: -(r["score"] if r["score"] is not None else -1))
    for rank, r in enumerate(out, 1):
        r["rank"] = rank if r["score"] is not None else None
    res = {"updated": NOW, "n": n, "themes": THEMES, "rows": out,
           "signals": {th: sorted({k for s in sigs for k in s[th]}) for th in THEMES}}
    OUT.write_text(json.dumps(res, separators=(",", ":")))
    log["n"] = n
    LOG_P.parent.mkdir(parents=True, exist_ok=True)
    LOG_P.write_text(json.dumps(log, indent=1))
    print(f"picker: ranked {sum(r['score'] is not None for r in out)} of {n}; errors {len(log['errors'])}")


if __name__ == "__main__":
    main()
