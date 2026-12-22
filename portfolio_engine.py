#!/usr/bin/env python3
"""
Research Portfolio — a paper-traded, long-only S&P 500 portfolio run from published research rules.

Outputs (data/portfolio/):
  state.json         live, point-in-time track record: positions, cash, daily NAV, trade log, rebalance snapshots.
                     Each run only APPENDS (marks new trading days, rebalances when a new month has started).
  portfolio.json     compact file read by assets/portfolio.js
  fundamentals.json  gross profit / total assets / asset growth per ticker (SEC XBRL frames, refreshed weekly)
  _backtest.json     only with --backfill: private in-sample simulation (not used by the page; keep out of git)

Prices come from hist_store (split-adjusted closes, no dividends; SPY close is the benchmark, price-only too).

Usage:
  python portfolio_engine.py              normal daily run (after hist_engine.py)
  python portfolio_engine.py --backfill   also write the private simulation from 2016
Env (testing): PORT_DIR=<dir> writes state/portfolio there; PORT_ASOF=YYYY-MM-DD truncates prices to that date;
  PORT_NO_NET=1 skips SEC/yfinance calls.
"""
import os, sys, json, math, re, datetime as dt
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
import hist_store  # noqa: E402

OUT = Path(os.environ.get("PORT_DIR") or ROOT / "data" / "portfolio")
OUT.mkdir(parents=True, exist_ok=True)
FUND_PATH = ROOT / "data" / "portfolio" / "fundamentals.json"
STATE_PATH = OUT / "state.json"
PUB_PATH = OUT / "portfolio.json"
BT_PATH = OUT / "_backtest.json"
ASOF = os.environ.get("PORT_ASOF")
NO_NET = os.environ.get("PORT_NO_NET") == "1"
NOW = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")

# ------------------------------------------------------------------ rule parameters
GICS = {"Information Technology", "Industrials", "Financials", "Energy", "Health Care", "Consumer Discretionary",
        "Consumer Staples", "Utilities", "Real Estate", "Materials", "Communication Services"}
EXCL_SECTORS = {"Financials", "Real Estate"}   # gross profitability is not meaningful for them (Novy-Marx 2013)
N_HOLD = 15
SECTOR_MAX_N = 4
SECTOR_MAX_W = 0.30
NAME_MAX_W = 0.12
VOL_MAX = 0.04          # daily return s.d. (63d or 252d) above this = lottery-like, excluded
MAXRET_MAX = 0.15       # biggest one-day gain in the last month above this = excluded
COST = 0.0010           # 10 bp per side on traded value
RISK_OFF_EXPOSURE = 0.50
VIX_TRIGGER = 25.0
RV_TRIGGER = 0.25
W_GPA, W_MOM, W_SMOOTH, W_AG = 0.50, 0.25, 0.25, 0.10
CAPITAL = 100.0
WATCH_N = 10
SNAP_N = 40             # ranked names kept per rebalance snapshot


def rnd(x, n=4):
    if x is None:
        return None
    try:
        x = float(x)
    except Exception:
        return None
    return round(x, n) if math.isfinite(x) else None


def jdump(obj, path, compact=True):
    tmp = str(path) + ".tmp"
    with open(tmp, "w") as f:
        if compact:
            json.dump(obj, f, separators=(",", ":"))
        else:
            json.dump(obj, f, indent=1)
    os.replace(tmp, path)


# ------------------------------------------------------------------ universe and prices
def universe():
    idx = json.load(open(ROOT / "data" / "hist" / "index.json"))
    try:
        spx = set(json.load(open(ROOT / "data" / "charts_index.json")))
    except Exception:
        spx = None
    out = {}
    for s, v in idx.items():
        if v.get("k") != "stock" or v.get("g") not in GICS:
            continue
        if spx is not None and s not in spx:
            continue
        out[s] = {"sector": v["g"], "name": v.get("n", s)}
    return out


def load_panel(syms, start="2014-01-01"):
    closes = {}
    for s in syms:
        try:
            df = hist_store.load(s)
        except Exception:
            df = None
        if df is None or not len(df):
            continue
        c = df["Close"]
        closes[s] = c[c.index >= start]
    P = pd.DataFrame(closes).sort_index()
    if ASOF:
        P = P[P.index <= pd.Timestamp(ASOF)]
    return P


# ------------------------------------------------------------------ fundamentals
SEC_CONCEPTS_DUR = ["GrossProfit", "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                    "CostOfRevenue", "CostOfGoodsAndServicesSold", "PolicyholderBenefitsAndClaimsIncurredNet"]
GPA_DERIVED_MAX = 1.0   # revenue minus a partial cost line (e.g. insurers' medical costs not in COGS) inflates GP


def sec_session():
    import requests
    contact = os.environ.get("SEC_CONTACT", "").strip()
    ua = f"BMR-Com Research {contact}" if contact else "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)"
    s = requests.Session()
    s.headers.update({"User-Agent": ua, "Accept-Encoding": "gzip, deflate"})
    return s


def frame(S, concept, period):
    import time
    url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{concept}/USD/{period}.json"
    r = S.get(url, timeout=30)
    time.sleep(0.15)
    if r.status_code != 200:
        return {}
    return {int(x["cik"]): float(x["val"]) for x in r.json().get("data", []) if x.get("val") is not None}


def cik_map(S, tickers):
    m = {}
    try:
        r = S.get("https://www.sec.gov/files/company_tickers.json", timeout=30)
        r.raise_for_status()
        for v in r.json().values():
            m.setdefault(str(v["ticker"]).upper(), int(v["cik_str"]))
    except Exception:
        try:
            for t, v in json.load(open(ROOT / "data" / "sec" / "_sec_tickers.json")).items():
                m.setdefault(t.upper(), int(v["cik"]))
        except Exception:
            pass
    return {t: m.get(t.upper()) or m.get(t.upper().replace(".", "-")) for t in tickers}


def fetch_frames(tickers, year):
    """GP, total assets and year-ago assets for calendar-aligned fiscal year `year` from SEC frames (all filers)."""
    S = sec_session()
    ciks = cik_map(S, tickers)
    dur = {c: frame(S, c, f"CY{year}") for c in SEC_CONCEPTS_DUR}
    ta = frame(S, "Assets", f"CY{year}Q4I")
    ta0 = frame(S, "Assets", f"CY{year - 1}Q4I")
    if not ta or not (dur["GrossProfit"] or dur["Revenues"]):
        raise RuntimeError("SEC frames empty")
    out = {}
    for t, cik in ciks.items():
        if not cik:
            continue
        gp = dur["GrossProfit"].get(cik)
        rev = dur["Revenues"].get(cik) or dur["RevenueFromContractWithCustomerExcludingAssessedTax"].get(cik)
        cogs = dur["CostOfRevenue"].get(cik) or dur["CostOfGoodsAndServicesSold"].get(cik)
        derived = gp is None
        if gp is None and rev is not None and cogs is not None:
            gp = rev - cogs - (dur["PolicyholderBenefitsAndClaimsIncurredNet"].get(cik) or 0)
        a, a0 = ta.get(cik), ta0.get(cik)
        if gp is None or not a or a <= 0 or (derived and gp / a > GPA_DERIVED_MAX):
            continue
        out[t] = {"gpa": gp / a, "ag": (a / a0 - 1) if a0 and a0 > 0 else None, "fy": f"CY{year}", "src": "sec-frames"}
    return out


def fin_fallback(tickers):
    """data/sec/fin/<T>.json (companyfacts extracts built by sec_engine.py) — latest fiscal year, plus history."""
    out, hist = {}, {}
    for t in tickers:
        p = ROOT / "data" / "sec" / "fin" / f"{t}.json"
        if not p.exists():
            continue
        try:
            d = json.load(open(p))
            a = d["annual"]
            per, m = a["p"], a["m"]
            gp_reported = bool((d.get("used") or {}).get("gp"))
        except Exception:
            continue
        rows = []
        for i, pp in enumerate(per):
            def g(k):
                v = m.get(k)
                return v[i] if v and i < len(v) else None
            gp = g("gp")
            derived = gp is None or not gp_reported
            if gp is None and g("rev") is not None and g("cogs") is not None:
                gp = g("rev") - g("cogs")
            ta = g("ta")
            if derived and gp is not None and ta and gp / ta > GPA_DERIVED_MAX:
                continue
            ta0 = m.get("ta")[i - 1] if i > 0 and m.get("ta") and i - 1 < len(m["ta"]) else None
            if gp is None or not ta or ta <= 0:
                continue
            rows.append({"end": pp["end"], "gpa": gp / ta, "ag": (ta / ta0 - 1) if ta0 and ta0 > 0 else None,
                         "fy": pp.get("label")})
        if rows:
            r = rows[-1]
            out[t] = {"gpa": r["gpa"], "ag": r["ag"], "fy": r["fy"], "end": r["end"], "src": "sec-companyfacts"}
            hist[t] = rows
    return out, hist


def fundamentals(tickers):
    """Cached weekly. SEC frames first (Actions); names missing there, or everything when SEC is unreachable,
    come from data/sec/fin."""
    cache = None
    if FUND_PATH.exists():
        try:
            cache = json.load(open(FUND_PATH))
        except Exception:
            cache = None
    today = dt.date.today()
    if cache and cache.get("data"):
        age = (today - dt.date.fromisoformat(cache["updated"][:10])).days
        if age < 7 and (cache.get("frames_ok") or NO_NET):
            return cache
    frames, frames_ok, err = {}, False, None
    if not NO_NET:
        for yr in (today.year - 1, today.year - 2):
            try:
                got = fetch_frames(tickers, yr)
                for t, v in got.items():
                    frames.setdefault(t, v)
                frames_ok = True
            except Exception as e:
                err = str(e)[:200]
            if frames_ok and len(frames) > 0.8 * len(tickers):
                break
    fb, _ = fin_fallback(tickers)
    data = {}
    for t in tickers:
        v = frames.get(t) or fb.get(t)
        if v:
            data[t] = {k: (rnd(x, 4) if isinstance(x, float) else x) for k, x in v.items()}
    res = {"updated": today.isoformat(), "frames_ok": frames_ok, "error": None if frames_ok else err,
           "coverage": {"universe": len(tickers), "with_data": len(data),
                        "sec_frames": sum(1 for v in data.values() if v["src"] == "sec-frames"),
                        "companyfacts_fallback": sum(1 for v in data.values() if v["src"] == "sec-companyfacts")},
           "data": data}
    if cache and cache.get("data") and len(cache["data"]) > len(data):
        return cache          # never replace a better cache with a worse fetch
    jdump(res, FUND_PATH, compact=False)
    return res


# ------------------------------------------------------------------ signals
def signals(P, i, fund, meta):
    """Rank the universe on closes up to row i (inclusive). Returns a DataFrame sorted by score, eligible names only."""
    if i < 273:
        return pd.DataFrame()
    win = P.iloc[i - 272:i + 1]
    R = win.pct_change().iloc[1:]
    last = win.iloc[-1]
    p21, p252 = win.iloc[-22], win.iloc[-253]
    mom = p21 / p252 - 1
    r_form = R.iloc[-252:-21]
    pos = (r_form > 0).sum() / r_form.notna().sum()
    neg = (r_form < 0).sum() / r_form.notna().sum()
    idisc = np.sign(mom) * (neg - pos)
    vol63 = R.iloc[-63:].std()
    vol252 = R.iloc[-252:].std()
    max21 = R.iloc[-21:].max()
    rows = []
    for s in P.columns:
        m = meta.get(s)
        if not m or m["sector"] in EXCL_SECTORS:
            continue
        f = fund.get(s)
        if not f or f.get("gpa") is None:
            continue
        if not all(np.isfinite([last.get(s, np.nan), p21.get(s, np.nan), p252.get(s, np.nan)])):
            continue
        if R[s].iloc[-63:].notna().sum() < 55:
            continue
        rows.append({"t": s, "sector": m["sector"], "gpa": f["gpa"], "ag": f.get("ag"), "mom": mom[s],
                     "id": idisc[s], "vol": vol63[s], "vol252": vol252[s], "max21": max21[s], "px": last[s]})
    D = pd.DataFrame(rows)
    if D.empty:
        return D
    D = D[(D["mom"] > 0) & (D[["vol", "vol252"]].max(axis=1) <= VOL_MAX) & (D["max21"] <= MAXRET_MAX)].copy()
    if D.empty:
        return D
    pr = lambda x: x.rank(pct=True)
    ag = D["ag"].astype(float)
    ag_r = pr(ag).fillna(0.5)
    D["score"] = W_GPA * pr(D["gpa"]) + W_MOM * pr(D["mom"]) + W_SMOOTH * pr(-D["id"]) - W_AG * ag_r
    D = D.sort_values(["score", "gpa"], ascending=False).reset_index(drop=True)
    D["rank"] = np.arange(1, len(D) + 1)
    return D


def select(D):
    picks, per = [], {}
    for _, r in D.iterrows():
        if per.get(r["sector"], 0) >= SECTOR_MAX_N:
            continue
        picks.append(r)
        per[r["sector"]] = per.get(r["sector"], 0) + 1
        if len(picks) >= N_HOLD:
            break
    S = pd.DataFrame(picks)
    if S.empty:
        return S
    w = 1.0 / S["vol"].clip(lower=1e-4)
    w = w / w.sum()
    for _ in range(50):     # cap single names and sectors, re-spread the excess
        w = w.clip(upper=NAME_MAX_W)
        sec = S["sector"].values
        for sname in set(sec):
            m = sec == sname
            tot = w[m].sum()
            if tot > SECTOR_MAX_W:
                w[m] = w[m] * SECTOR_MAX_W / tot
        tot = w.sum()
        if abs(tot - 1) < 1e-9:
            break
        room = (w < NAME_MAX_W - 1e-12)
        for sname in set(sec):
            if w[sec == sname].sum() >= SECTOR_MAX_W - 1e-12:
                room &= sec != sname
        if not room.any():
            break
        w[room] = w[room] + (1 - tot) * w[room] / w[room].sum()
    S["w"] = w / w.sum() if w.sum() > 1.0 + 1e-9 else w
    return S


def regime(P_spy, vix, d):
    s = P_spy[P_spy.index <= d].dropna()
    if len(s) < 200:
        return {"risk_off": False, "spy": None}
    ma200 = s.iloc[-200:].mean()
    below = bool(s.iloc[-1] < ma200)
    rv = float(s.pct_change().iloc[-21:].std() * math.sqrt(252))
    v = None
    if vix is not None:
        vv = vix[vix.index <= d].dropna()
        if len(vv) and (d - vv.index[-1]).days <= 7:
            v = float(vv.iloc[-1])
    stress = (v > VIX_TRIGGER) if v is not None else (rv > RV_TRIGGER)
    return {"risk_off": bool(below and stress), "below200": below, "spy": rnd(s.iloc[-1], 2), "ma200": rnd(ma200, 2),
            "vix": rnd(v, 2), "rv21": rnd(rv, 4), "stress_src": "VIX" if v is not None else "SPY 21d realised vol"}


# ------------------------------------------------------------------ earnings flags (Actions only)
def earnings_dates(tickers):
    out = {}
    if NO_NET:
        return out
    try:
        import yfinance as yf
    except Exception:
        return out
    for t in tickers:
        try:
            cal = yf.Ticker(t).calendar
            ed = None
            if isinstance(cal, dict):
                v = cal.get("Earnings Date")
                if isinstance(v, (list, tuple)) and v:
                    ed = v[0]
                elif v is not None:
                    ed = v
            elif cal is not None and hasattr(cal, "loc"):
                try:
                    ed = cal.loc["Earnings Date"].iloc[0]
                except Exception:
                    ed = None
            if ed is not None:
                out[t] = pd.Timestamp(ed).date().isoformat()
        except Exception:
            continue
    return out


def flag_earnings(tickers, d):
    """Earnings dates within 5 trading days either side of the rebalance date are flagged (informational)."""
    ed = earnings_dates(tickers)
    lo = (pd.Timestamp(d) - pd.tseries.offsets.BDay(5)).date().isoformat()
    hi = (pd.Timestamp(d) + pd.tseries.offsets.BDay(5)).date().isoformat()
    return ed, {t: e for t, e in ed.items() if lo <= e <= hi}


# ------------------------------------------------------------------ portfolio mechanics
def nav_of(state, px):
    v = state["cash"]
    for p in state["positions"]:
        v += p["shares"] * px.get(p["t"], p["last_px"])
    return v


PF = None   # forward-filled close panel (set in main): a halted / delisted name keeps its last close


def prices_on(P, d, held):
    out = {}
    if d not in PF.index:
        return out
    row = PF.loc[d]
    for t in held:
        v = row.get(t)
        if v is not None and np.isfinite(v):
            out[t] = float(v)
    return out


def split_check(state, P):
    """Stored history gets rescaled when a split arrives; keep each position's value continuous."""
    ev = []
    for p in state["positions"]:
        t = p["t"]
        if t not in P.columns:
            continue
        s = P[t].loc[:pd.Timestamp(p["last_date"])].dropna()
        if not len(s) or s.index[-1] != pd.Timestamp(p["last_date"]):
            continue
        r = float(s.iloc[-1]) / p["last_px"]
        if abs(r - 1) > 0.005:
            p["shares"] = p["shares"] / r
            p["entry_px"] = p["entry_px"] * r
            p["last_px"] = float(s.iloc[-1])
            ev.append({"date": p["last_date"], "t": t, "ratio": rnd(r, 6), "what": "price history rescaled (split)"})
    return ev


def rebalance(state, P, d_exec, d_sig, fund, meta, spy, vix, live):
    i_sig = P.index.get_loc(d_sig)
    D = signals(P, i_sig, fund, meta)
    reg = regime(spy, vix, d_sig)
    expo = RISK_OFF_EXPOSURE if reg["risk_off"] else 1.0
    S = select(D) if not D.empty else pd.DataFrame()
    held = {p["t"]: p for p in state["positions"]}
    px = prices_on(P, d_exec, set(held) | (set(S["t"]) if not S.empty else set()))
    nav = nav_of(state, px)
    target = {r["t"]: (r["w"] * expo, r) for _, r in S.iterrows()} if not S.empty else {}
    # size off NAV net of this rebalance's own trading cost so cash never goes negative
    def gross(base):
        g = sum(abs(p["shares"] * px.get(t, p["last_px"])) for t, p in held.items() if t not in target)
        for t, (w, _) in target.items():
            if px.get(t):
                have = held[t]["shares"] * px[t] if t in held else 0.0
                g += abs(w * base - have)
        return g
    base = nav
    for _ in range(3):
        base = nav - COST * gross(base)
    trades, traded = [], 0.0
    ds = d_exec.date().isoformat()
    # exits
    for t, p in list(held.items()):
        if t in target:
            continue
        price = px.get(t, p["last_px"])
        val = p["shares"] * price
        traded += abs(val)
        state["cash"] += val
        trades.append({"date": ds, "t": t, "side": "SELL", "px": rnd(price), "w": 0.0, "dw": rnd(-val / nav),
                       "why": "dropped from ranked target"})
        state["closed"].append({"t": t, "sector": p["sector"], "entry_date": p["entry_date"], "exit_date": ds,
                                "entry_px": rnd(p["entry_px"]), "exit_px": rnd(price),
                                "ret": rnd(price / p["entry_px"] - 1)})
        state["positions"].remove(p)
    # entries / resizes
    for t, (w, r) in target.items():
        price = px.get(t)
        if not price:
            continue
        want_sh = w * base / price
        p = held.get(t) if t in [q["t"] for q in state["positions"]] else None
        have_sh = p["shares"] if p else 0.0
        dsh = want_sh - have_sh
        if p and abs(dsh * price) / nav < 0.005:      # skip tiny resizes
            continue
        val = dsh * price
        traded += abs(val)
        state["cash"] -= val
        if p:
            if dsh > 0:
                p["entry_px"] = (p["entry_px"] * have_sh + price * dsh) / want_sh
            p["shares"] = want_sh
            side, why = ("ADD" if dsh > 0 else "TRIM"), "resize to target weight"
        else:
            state["positions"].append({"t": t, "sector": r["sector"], "entry_date": ds, "entry_px": price,
                                       "shares": want_sh, "last_px": price, "last_date": ds})
            side, why = "BUY", f"rank {int(r['rank'])}"
        trades.append({"date": ds, "t": t, "side": side, "px": rnd(price), "w": rnd(w), "dw": rnd(val / nav), "why": why})
    cost = traded * COST
    state["cash"] -= cost
    for p in state["positions"]:
        p["last_px"] = px.get(p["t"], p["last_px"])
        p["last_date"] = ds
        tw = target.get(p["t"])
        p["w_target"] = rnd(tw[0]) if tw else None
        if tw:
            r = tw[1]
            p["m"] = {"gpa": rnd(r["gpa"]), "mom": rnd(r["mom"]), "vol": rnd(r["vol"] * math.sqrt(252)),
                      "id": rnd(r["id"]), "ag": rnd(r["ag"]), "rank": int(r["rank"])}
    ed, flags = ({}, {})
    if live and target:
        ed, flags = flag_earnings(list(target), d_exec)
    snap = []
    if not D.empty:
        for _, r in D.head(SNAP_N).iterrows():
            snap.append({"t": r["t"], "rank": int(r["rank"]), "score": rnd(r["score"]), "sector": r["sector"],
                         "gpa": rnd(r["gpa"]), "mom": rnd(r["mom"]), "id": rnd(r["id"]), "ag": rnd(r["ag"]),
                         "vol": rnd(r["vol"] * math.sqrt(252)), "sel": r["t"] in target})
    state["trades"].extend(trades)
    state["rebalances"].append({"date": ds, "signal_date": d_sig.date().isoformat(), "regime": reg, "exposure": expo,
                                "eligible": int(len(D)), "n": len(target), "turnover": rnd(traded / nav),
                                "cost": rnd(cost, 6), "earnings_flags": flags, "earnings_dates": ed, "ranked": snap})
    return nav - cost


def new_state(d0, spy0):
    return {"version": 1, "inception": d0, "capital": CAPITAL, "cash": CAPITAL, "spy0": spy0, "positions": [],
            "nav": [], "trades": [], "closed": [], "rebalances": [], "events": [], "watch": None}


def run_live(P, fund, meta, spy, vix):
    state = json.load(open(STATE_PATH)) if STATE_PATH.exists() else None
    dates = P.index
    last_d = dates[-1]
    if state is None:
        # inception: rank on the latest close and buy at that close
        state = new_state(last_d.date().isoformat(), float(spy.loc[:last_d].iloc[-1]))
        nav = rebalance(state, P, last_d, last_d, fund, meta, spy, vix, live=True)
        state["nav"].append({"d": last_d.date().isoformat(), "nav": rnd(nav, 4),
                             "spy": rnd(CAPITAL * float(spy.loc[:last_d].iloc[-1]) / state["spy0"], 4)})
    else:
        state["events"].extend(split_check(state, P))
        done = pd.Timestamp(state["nav"][-1]["d"])
        new_days = [d for d in dates if d > done]
        for d in new_days:
            prev = dates[dates.get_loc(d) - 1]
            last_reb = pd.Timestamp(state["rebalances"][-1]["date"])
            if (d.year, d.month) != (prev.year, prev.month) and (d.year, d.month) > (last_reb.year, last_reb.month):
                live = (last_d - d).days <= 7
                nav = rebalance(state, P, d, prev, fund, meta, spy, vix, live=live)
            else:
                px = prices_on(P, d, [p["t"] for p in state["positions"]])
                for p in state["positions"]:
                    if p["t"] in px:
                        p["last_px"], p["last_date"] = px[p["t"]], d.date().isoformat()
                nav = nav_of(state, px)
            state["nav"].append({"d": d.date().isoformat(), "nav": rnd(nav, 4),
                                 "spy": rnd(CAPITAL * float(spy.loc[:d].iloc[-1]) / state["spy0"], 4)})
    # weekly watch list (re-rank once per ISO week on the latest close; never trades)
    wk = last_d.isocalendar()[:2]
    w = state.get("watch")
    if not w or tuple(pd.Timestamp(w["date"]).isocalendar()[:2]) != tuple(wk):
        D = signals(P, len(P) - 1, fund, meta)
        held = {p["t"] for p in state["positions"]}
        lst = []
        if not D.empty:
            for _, r in D[~D["t"].isin(held)].head(WATCH_N).iterrows():
                lst.append({"t": r["t"], "rank": int(r["rank"]), "sector": r["sector"], "gpa": rnd(r["gpa"]),
                            "mom": rnd(r["mom"]), "vol": rnd(r["vol"] * math.sqrt(252)), "id": rnd(r["id"]),
                            "px": rnd(r["px"])})
        held_rank = {r["t"]: int(r["rank"]) for _, r in D.iterrows() if r["t"] in held} if not D.empty else {}
        state["watch"] = {"date": last_d.date().isoformat(), "eligible": int(len(D)), "list": lst,
                          "held_rank": held_rank}
    state["updated"] = NOW
    jdump(state, STATE_PATH)
    return state


# ------------------------------------------------------------------ public file
def next_rebalance(d):
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    x = dt.date(y, m, 1)
    while True:
        hol = (x.month == 1 and x.day == 1) or (x.month == 1 and x.day == 2 and x.weekday() == 0) or \
              (x.month == 9 and x.weekday() == 0 and x.day <= 7)
        if x.weekday() < 5 and not hol:
            return x.isoformat()
        x += dt.timedelta(days=1)


def perf(series, n=None):
    if n is None:
        return series[-1] / CAPITAL - 1 if series else None
    if len(series) < n + 1:
        return None
    s = series[-(n + 1):]
    return s[-1] / s[0] - 1 if s[0] else None


def maxdd(s):
    a = np.array(s, dtype=float)
    if len(a) < 2:
        return 0.0
    peak = np.maximum.accumulate(a)
    return float((a / peak - 1).min())


def publish(state, meta, fund_meta, spy, vix, P):
    nav = [x["nav"] for x in state["nav"]]
    sp = [x["spy"] for x in state["nav"]]
    last = state["nav"][-1]
    d_last = pd.Timestamp(last["d"])
    tot = last["nav"]
    hold = []
    for p in sorted(state["positions"], key=lambda q: -q["shares"] * q["last_px"]):
        val = p["shares"] * p["last_px"]
        hold.append({"t": p["t"], "n": meta.get(p["t"], {}).get("name"), "sector": p["sector"],
                     "w": rnd(val / tot), "wt": p.get("w_target"), "entry_date": p["entry_date"],
                     "entry": rnd(p["entry_px"]), "last": rnd(p["last_px"]), "pl": rnd(p["last_px"] / p["entry_px"] - 1),
                     "m": p.get("m"), "earn": (state["rebalances"][-1].get("earnings_dates") or {}).get(p["t"]),
                     "eflag": p["t"] in (state["rebalances"][-1].get("earnings_flags") or {})})
    secs = {}
    for h in hold:
        secs[h["sector"]] = secs.get(h["sector"], 0) + (h["w"] or 0)
    closed = state["closed"]
    cstats = None
    if closed:
        rs = [c["ret"] for c in closed if c["ret"] is not None]
        best = max(closed, key=lambda c: c["ret"]); worst = min(closed, key=lambda c: c["ret"])
        cstats = {"n": len(rs), "hit": rnd(sum(1 for x in rs if x > 0) / len(rs)), "median": rnd(float(np.median(rs))),
                  "mean": rnd(float(np.mean(rs))), "best": best, "worst": worst}
    reg_now = regime(spy, vix, d_last)
    lr = state["rebalances"][-1]
    out = {
        "asOf": last["d"], "inception": state["inception"], "updated": NOW,
        "rules": {
            "universe": "S&P 500 members excluding Financials and Real Estate",
            "rank": ["Gross profit / total assets (primary)", "12-1 month momentum", "Smooth momentum (information discreteness)",
                     "Asset growth (penalty)"],
            "filters": ["12-1 momentum above zero", "No lottery-like names (high daily volatility or a very large one-day jump in the last month)"],
            "build": f"Top {N_HOLD}, at most {SECTOR_MAX_N} per sector, inverse-volatility weights, single-name cap {int(NAME_MAX_W*100)}%",
            "regime": "Half in cash when SPY is below its 200-day average and volatility is stressed",
            "trading": "Rebalanced monthly on the first trading day; watch list re-ranked weekly; 10 bp cost per side",
            "sources": ["Novy-Marx (2013)", "Jegadeesh & Titman (1993)", "Da, Gurun & Warachka (2014)", "Bali, Cakici & Whitelaw (2011)",
                        "Ang, Hodrick, Xing & Zhang (2006)", "Cooper, Gulen & Schill (2008)", "Daniel & Moskowitz (2016)"]},
        "stats": {"nav": rnd(tot, 3), "spy": rnd(last["spy"], 3), "since": rnd(perf(nav)), "spy_since": rnd(perf(sp)),
                  "m1": rnd(perf(nav, 21)), "spy_m1": rnd(perf(sp, 21)), "m3": rnd(perf(nav, 63)), "spy_m3": rnd(perf(sp, 63)),
                  "mdd": rnd(maxdd(nav)), "spy_mdd": rnd(maxdd(sp)), "days": len(nav),
                  "cash": rnd(state["cash"] / tot), "n": len(hold)},
        "regime": {"now": reg_now, "applied": lr["regime"], "exposure": lr["exposure"]},
        "next_rebalance": next_rebalance(d_last.date()), "last_rebalance": lr["date"],
        "series": {"d": [x["d"] for x in state["nav"]], "nav": nav, "spy": sp},
        "holdings": hold, "sectors": [{"s": k, "w": rnd(v)} for k, v in sorted(secs.items(), key=lambda kv: -kv[1])],
        "watch": state.get("watch"), "trades": list(reversed(state["trades"]))[:200],
        "closed": list(reversed(closed))[:100], "closed_stats": cstats,
        "coverage": {"fund": fund_meta.get("coverage"), "fund_src": "SEC XBRL frames" if fund_meta.get("frames_ok") else "SEC companyfacts extracts (partial)",
                     "fund_updated": fund_meta.get("updated"), "eligible": lr.get("eligible")},
    }
    jdump(out, PUB_PATH)
    return out


# ------------------------------------------------------------------ private simulation
def backfill(P, meta, fund_meta, spy, vix):
    tick = list(P.columns)
    _, fhist = fin_fallback(tick)
    cur = fund_meta.get("data", {})

    def pit(d):
        f = {}
        for t in tick:
            rows = fhist.get(t)
            if rows:
                ok = [r for r in rows if pd.Timestamp(r["end"]) + pd.Timedelta(days=90) <= d]
                if ok:
                    f[t] = ok[-1]
                    continue
            if t in cur:
                f[t] = cur[t]
        return f

    st = new_state(None, None)
    dates = P.index[P.index >= "2016-01-01"]
    navs, spys, d_list = [], [], []
    s0 = None
    for k, d in enumerate(dates):
        i = P.index.get_loc(d)
        prev = P.index[i - 1]
        is_reb = (k == 0) or (d.month != prev.month)
        if is_reb:
            nav = rebalance(st, P, d, prev, pit(d), meta, spy, vix, live=False)
        else:
            px = prices_on(P, d, [p["t"] for p in st["positions"]]) if k % 1 == 0 else {}
            for p in st["positions"]:
                if p["t"] in px:
                    p["last_px"] = px[p["t"]]
            nav = nav_of(st, px)
        sv = float(spy.loc[:d].iloc[-1])
        s0 = s0 or sv
        navs.append(nav); spys.append(CAPITAL * sv / s0); d_list.append(d)
    nav_s = pd.Series(navs, index=d_list); spy_s = pd.Series(spys, index=d_list)

    def st_(s):
        r = s.pct_change().dropna()
        yrs = (s.index[-1] - s.index[0]).days / 365.25
        return {"cagr": rnd((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1), "vol": rnd(r.std() * math.sqrt(252)),
                "sharpe0": rnd(r.mean() / r.std() * math.sqrt(252)), "mdd": rnd(maxdd(s.values)), "total": rnd(s.iloc[-1] / s.iloc[0] - 1)}
    yr = {}
    for y in sorted(set(nav_s.index.year)):
        a, b = nav_s[nav_s.index.year == y], spy_s[spy_s.index.year == y]
        prev_a = nav_s[nav_s.index.year < y]; prev_b = spy_s[spy_s.index.year < y]
        a0 = prev_a.iloc[-1] if len(prev_a) else a.iloc[0]; b0 = prev_b.iloc[-1] if len(prev_b) else b.iloc[0]
        yr[str(y)] = {"port": rnd(a.iloc[-1] / a0 - 1), "spy": rnd(b.iloc[-1] / b0 - 1)}
    m = nav_s.resample("ME").last()
    res = {"PRIVATE": "Owner reference only. Not for the public page or repo.",
           "caveats": ["In-sample: rules were chosen from published research and evaluated on the same history.",
                       "Survivorship-biased: universe is today's S&P 500 constituents only (delisted / removed names missing).",
                       "Fundamentals: point-in-time (fiscal year end + 90 days) only for names with SEC companyfacts history "
                       f"({len(fhist)} names); all others use current fundamentals (look-ahead) or are unranked.",
                       "Prices are split-adjusted closes without dividends for both portfolio and SPY.",
                       "Regime gate uses ^VIX where available."],
           "generated": NOW, "start": str(d_list[0].date()), "end": str(d_list[-1].date()),
           "stats": {"portfolio": st_(nav_s), "spy": st_(spy_s)}, "years": yr,
           "monthly": {"d": [x.date().isoformat() for x in m.index], "nav": [rnd(x, 3) for x in m.values],
                       "spy": [rnd(x, 3) for x in spy_s.resample("ME").last().values]},
           "rebalances": [{"date": r["date"], "exposure": r["exposure"], "eligible": r["eligible"], "turnover": r["turnover"],
                           "held": [x["t"] for x in r["ranked"] if x["sel"]]} for r in st["rebalances"]],
           "closed_stats": {"n": len(st["closed"]),
                            "hit": rnd(np.mean([c["ret"] > 0 for c in st["closed"]])) if st["closed"] else None,
                            "median": rnd(float(np.median([c["ret"] for c in st["closed"]]))) if st["closed"] else None}}
    jdump(res, BT_PATH, compact=False)
    return res


def main():
    meta = universe()
    P = load_panel(list(meta) + ["SPY"])
    spy = P.pop("SPY").dropna() if "SPY" in P.columns else None
    if spy is None or not len(spy):
        print("no SPY history; abort"); return 1
    P = P.loc[spy.index[0]:]
    P = P.reindex(spy.index)                          # trading calendar = SPY's
    global PF
    PF = P.ffill()
    try:
        vix = hist_store.load("^VIX")["Close"]
        if ASOF:
            vix = vix[vix.index <= pd.Timestamp(ASOF)]
    except Exception:
        vix = None
    elig = [t for t, m in meta.items() if m["sector"] not in EXCL_SECTORS]
    fm = fundamentals(elig)
    fund = fm.get("data", {})
    state = run_live(P, fund, meta, spy, vix)
    pub = publish(state, meta, fm, spy, vix, P)
    print(f"portfolio: as of {pub['asOf']} NAV {pub['stats']['nav']} (SPY {pub['stats']['spy']}), "
          f"{pub['stats']['n']} holdings, fundamentals {fm.get('coverage')}")
    if "--backfill" in sys.argv:
        bt = backfill(P, meta, fm, spy, vix)
        print("backfill:", json.dumps(bt["stats"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
