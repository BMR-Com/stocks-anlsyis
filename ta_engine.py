#!/usr/bin/env python3
"""
Yahoo Finance Technical-Analysis Engine
---------------------------------------
Free data via yfinance. Pulls OHLCV, computes indicators (EMA/SMA/RSI/MACD/
Bollinger/ATR), auto-detects RSI & MACD divergences plus common chart patterns
(double top/bottom, golden/death cross, N-day breakouts, RSI extremes, support/
resistance), and writes data/<SYMBOL>.json for the TradingView-style dashboard.

Run:  cd ~/ta-charts && source .venv/bin/activate && python ta_engine.py
Deps: pip install yfinance pandas numpy
"""

import os, json, math
import numpy as np
import pandas as pd

# ----------------------------- CONFIG -----------------------------
SYMBOLS   = ["AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AVGO","AMD","NFLX",
             "HOOD","COIN","PLTR","MU","SMCI","MARA","SOFI","UBER","BAC","JPM",
             "XOM","INTC","DIS","BABA","QQQ","SPY","IWM",
             # post-quantum crypto hardware theme (Dec 2026)
             "FFIV","CSCO","ANET","RMBS","LSCC","IBM","MCHP","SILC",
             # power producers (PJM theme, Dec 2026)
             "TLN","VST","CEG","NRG"]
PERIOD    = "1y"        # 6mo, 1y, 2y, 5y, max
INTERVAL  = "1d"        # 1d, 1h, 1wk  (daily is most reliable on Yahoo)
PIVOT_L   = 3          # bars to the left/right that define a swing pivot
PIVOT_R   = 3
DIV_MAXBARS = 60       # max bar gap between the two pivots forming a divergence
MAX_EXP    = 40        # safety cap on how many expiries to scan
MIN_EXP_ACT = 5000     # keep only expiries whose total OI OR volume >= this
OPT_STRIKE_PCT = 0.40  # keep option strikes within +/-40% of spot
OUTPUT_DIR = "data"
# ------------------------------------------------------------------


# ============================ indicators ============================
def ema(s, n):  return s.ewm(span=n, adjust=False).mean()
def sma(s, n):  return s.rolling(n).mean()

def rsi(close, n=14):
    d = close.diff()
    gain = d.clip(lower=0)
    loss = -d.clip(upper=0)
    ag = gain.ewm(alpha=1/n, adjust=False).mean()
    al = loss.ewm(alpha=1/n, adjust=False).mean()
    rs = ag / al.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)

def macd(close, fast=12, slow=26, sig=9):
    line = ema(close, fast) - ema(close, slow)
    signal = ema(line, sig)
    return line, signal, line - signal

def atr(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def indicators(df):
    c = df["Close"]
    df["ema20"] = ema(c, 20); df["ema50"] = ema(c, 50)
    df["sma50"] = sma(c, 50); df["sma200"] = sma(c, 200)
    df["rsi"] = rsi(c, 14)
    df["macd"], df["macd_sig"], df["macd_hist"] = macd(c)
    m = sma(c, 20); sd = c.rolling(20).std()
    df["bb_mid"] = m; df["bb_up"] = m + 2 * sd; df["bb_lo"] = m - 2 * sd
    df["atr"] = atr(df)
    return df


# ============================ pivots ============================
def pivot_mask(series, left, right, kind):
    """True at bars that are a local max ('high') or min ('low') over +/-window."""
    v = series.values
    n = len(v)
    out = np.zeros(n, dtype=bool)
    for i in range(left, n - right):
        window = v[i - left:i + right + 1]
        if kind == "high" and v[i] == window.max() and (window == v[i]).sum() == 1:
            out[i] = True
        if kind == "low" and v[i] == window.min() and (window == v[i]).sum() == 1:
            out[i] = True
    return out


# ============================ divergence ============================
def divergences(df, osc_col, left, right, maxbars, label):
    """Regular bullish/bearish divergence between price and an oscillator."""
    idx = df.index
    lows  = np.where(pivot_mask(df["Low"],  left, right, "low"))[0]
    highs = np.where(pivot_mask(df["High"], left, right, "high"))[0]
    osc = df[osc_col].values
    price_low = df["Low"].values; price_high = df["High"].values
    sig = []
    # bullish: price lower-low, oscillator higher-low
    for a, b in zip(lows, lows[1:]):
        if 0 < b - a <= maxbars and price_low[b] < price_low[a] and osc[b] > osc[a]:
            sig.append({"time": idx[b].strftime("%Y-%m-%d"), "kind": "bull_div",
                        "price": round(float(price_low[b]), 2),
                        "label": f"Bullish {label} divergence",
                        "detail": f"Price LL, {label} HL"})
    # bearish: price higher-high, oscillator lower-high
    for a, b in zip(highs, highs[1:]):
        if 0 < b - a <= maxbars and price_high[b] > price_high[a] and osc[b] < osc[a]:
            sig.append({"time": idx[b].strftime("%Y-%m-%d"), "kind": "bear_div",
                        "price": round(float(price_high[b]), 2),
                        "label": f"Bearish {label} divergence",
                        "detail": f"Price HH, {label} LH"})
    return sig


# ============================ patterns ============================
def crosses(df):
    sig = []
    diff = (df["sma50"] - df["sma200"]).dropna()
    s = np.sign(diff.values); t = diff.index
    for i in range(1, len(s)):
        if s[i-1] < 0 <= s[i]:
            sig.append({"time": t[i].strftime("%Y-%m-%d"), "kind": "golden_cross",
                        "price": round(float(df["Close"].loc[t[i]]), 2),
                        "label": "Golden cross", "detail": "SMA50 crossed above SMA200"})
        if s[i-1] > 0 >= s[i]:
            sig.append({"time": t[i].strftime("%Y-%m-%d"), "kind": "death_cross",
                        "price": round(float(df["Close"].loc[t[i]]), 2),
                        "label": "Death cross", "detail": "SMA50 crossed below SMA200"})
    return sig

def breakouts(df, n=50):
    sig = []
    c = df["Close"]; hi = df["High"].rolling(n).max().shift(); lo = df["Low"].rolling(n).min().shift()
    for i in range(n, len(df)):
        t = df.index[i]
        if c.iloc[i] > hi.iloc[i] and c.iloc[i-1] <= hi.iloc[i-1]:
            sig.append({"time": t.strftime("%Y-%m-%d"), "kind": "breakout_up",
                        "price": round(float(c.iloc[i]), 2), "label": f"{n}-day breakout",
                        "detail": f"Close above {n}-day high"})
        if c.iloc[i] < lo.iloc[i] and c.iloc[i-1] >= lo.iloc[i-1]:
            sig.append({"time": t.strftime("%Y-%m-%d"), "kind": "breakout_down",
                        "price": round(float(c.iloc[i]), 2), "label": f"{n}-day breakdown",
                        "detail": f"Close below {n}-day low"})
    return sig

def rsi_extremes(df):
    sig = []; r = df["rsi"].values; t = df.index
    for i in range(1, len(r)):
        if r[i-1] < 70 <= r[i]:
            sig.append({"time": t[i].strftime("%Y-%m-%d"), "kind": "rsi_ob",
                        "price": round(float(df["Close"].iloc[i]), 2),
                        "label": "RSI overbought", "detail": "RSI crossed above 70"})
        if r[i-1] > 30 >= r[i]:
            sig.append({"time": t[i].strftime("%Y-%m-%d"), "kind": "rsi_os",
                        "price": round(float(df["Close"].iloc[i]), 2),
                        "label": "RSI oversold", "detail": "RSI crossed below 30"})
    return sig

def double_patterns(df, left, right, tol=0.03):
    sig = []
    highs = np.where(pivot_mask(df["High"], left, right, "high"))[0]
    lows  = np.where(pivot_mask(df["Low"],  left, right, "low"))[0]
    H = df["High"].values; L = df["Low"].values; t = df.index
    for a, b in zip(highs, highs[1:]):
        if abs(H[b] - H[a]) / H[a] < tol and 5 <= b - a <= 60:
            sig.append({"time": t[b].strftime("%Y-%m-%d"), "kind": "double_top",
                        "price": round(float(H[b]), 2), "label": "Double top",
                        "detail": "Two swing highs at a similar level"})
    for a, b in zip(lows, lows[1:]):
        if abs(L[b] - L[a]) / L[a] < tol and 5 <= b - a <= 60:
            sig.append({"time": t[b].strftime("%Y-%m-%d"), "kind": "double_bottom",
                        "price": round(float(L[b]), 2), "label": "Double bottom",
                        "detail": "Two swing lows at a similar level"})
    return sig

def sr_levels(df, left, right, top=6):
    highs = df["High"].values[pivot_mask(df["High"], left, right, "high")]
    lows  = df["Low"].values[pivot_mask(df["Low"],  left, right, "low")]
    pts = np.concatenate([highs, lows])
    if len(pts) == 0:
        return []
    span = df["High"].max() - df["Low"].min()
    binsize = span * 0.015
    levels = {}
    for p in pts:
        key = round(p / binsize) * binsize
        levels[key] = levels.get(key, 0) + 1
    ranked = sorted(levels.items(), key=lambda kv: -kv[1])[:top]
    return [{"price": round(float(k), 2), "touches": int(v)} for k, v in ranked if v >= 2]


# ============================ serialize ============================
def series(df, col):
    s = df[col].dropna()
    return [{"time": t.strftime("%Y-%m-%d"), "value": round(float(v), 4)}
            for t, v in s.items()]

def build(df, symbol, name):
    df = indicators(df.copy())
    candles = [{"time": t.strftime("%Y-%m-%d"),
                "open": round(float(r.Open), 2), "high": round(float(r.High), 2),
                "low": round(float(r.Low), 2), "close": round(float(r.Close), 2),
                "volume": int(r.Volume) if not math.isnan(r.Volume) else 0}
               for t, r in df.iterrows()]
    signals = []
    signals += divergences(df, "rsi", PIVOT_L, PIVOT_R, DIV_MAXBARS, "RSI")
    signals += divergences(df, "macd", PIVOT_L, PIVOT_R, DIV_MAXBARS, "MACD")
    signals += crosses(df) + breakouts(df) + rsi_extremes(df) + double_patterns(df, PIVOT_L, PIVOT_R)
    signals.sort(key=lambda s: s["time"])
    return {
        "symbol": symbol, "name": name, "interval": INTERVAL,
        "asOf": pd.Timestamp.now().isoformat(),
        "candles": candles,
        "ema20": series(df, "ema20"), "ema50": series(df, "ema50"),
        "sma200": series(df, "sma200"),
        "bbUp": series(df, "bb_up"), "bbMid": series(df, "bb_mid"), "bbLo": series(df, "bb_lo"),
        "rsi": series(df, "rsi"),
        "macd": series(df, "macd"), "macdSignal": series(df, "macd_sig"),
        "macdHist": series(df, "macd_hist"),
        "signals": signals,
        "levels": sr_levels(df, PIVOT_L, PIVOT_R),
    }


def drop_partial_bar(df):
    """Drop today's bar while the US session is still open (or not yet settled): a run that GitHub starts late can land
    mid-session, and a part-day bar would otherwise be treated as the daily close."""
    try:
        now = pd.Timestamp.now(tz="America/New_York")
        last = pd.Timestamp(df.index[-1])
        if last.date() == now.date() and (now.hour, now.minute) < (16, 20):
            return df.iloc[:-1]
    except Exception:
        pass
    return df


# ============================ options / fundamentals / ownership ============================
def _num(x):
    try:
        f = float(x)
        return None if math.isnan(f) else f
    except Exception:
        return None

def build_options(tk, spot):
    """Yahoo option chain -> {spot, expiries, chain[]}. Greeks computed in the UI from IV."""
    import datetime as dt
    today = dt.date.today()
    try:
        expiries = list(tk.options)[:MAX_EXP]
    except Exception:
        return {"spot": spot, "expiries": [], "chain": []}
    lo, hi = spot * (1 - OPT_STRIKE_PCT), spot * (1 + OPT_STRIKE_PCT)
    rows = []
    for exp in expiries:
        try:
            oc = tk.option_chain(exp)
        except Exception:
            continue
        dte = (dt.datetime.strptime(exp, "%Y-%m-%d").date() - today).days
        for right, dfc in (("C", oc.calls), ("P", oc.puts)):
            for _, r in dfc.iterrows():
                k = _num(r.get("strike"))
                if k is None or not (lo <= k <= hi):
                    continue
                rows.append({
                    "expiry": exp, "dte": dte, "strike": k, "right": right,
                    "bid": _num(r.get("bid")), "ask": _num(r.get("ask")),
                    "last": _num(r.get("lastPrice")),
                    "iv": round(_num(r.get("impliedVolatility")) or 0, 4),
                    "volume": int(_num(r.get("volume")) or 0),
                    "oi": int(_num(r.get("openInterest")) or 0),
                })
    # keep only expiries with meaningful activity (total OI or volume >= MIN_EXP_ACT)
    from collections import defaultdict
    aOI, aVol = defaultdict(int), defaultdict(int)
    for r in rows:
        aOI[r["expiry"]] += r["oi"]; aVol[r["expiry"]] += r["volume"]
    keep = [e for e in expiries if aOI[e] >= MIN_EXP_ACT or aVol[e] >= MIN_EXP_ACT]
    rows = [r for r in rows if r["expiry"] in keep]
    expiries = keep
    return {"spot": spot, "expiries": expiries, "chain": rows,
            "active": sorted(rows, key=lambda r: -(r["volume"] or 0))[:15]}

def street_view(tk):
    """Analyst estimate revisions (Yahoo): EPS trend vs 30/90 days ago, revision breadth, rating changes."""
    st = {"trend": [], "rev": [], "actions90": None}
    try:
        et = tk.eps_trend
        if et is not None and not et.empty:
            for per, r in et.iterrows():
                if str(per) not in ("0q", "+1q", "0y", "+1y"):
                    continue
                cur = _num(r.get("current"))
                st["trend"].append({"p": str(per), "cur": cur, "d7": _num(r.get("7daysAgo")),
                                    "d30": _num(r.get("30daysAgo")), "d60": _num(r.get("60daysAgo")), "d90": _num(r.get("90daysAgo"))})
    except Exception:
        pass
    try:
        er = tk.eps_revisions
        if er is not None and not er.empty:
            for per, r in er.iterrows():
                if str(per) not in ("0q", "+1q", "0y", "+1y"):
                    continue
                st["rev"].append({"p": str(per), "up30": _num(r.get("upLast30days")), "dn30": _num(r.get("downLast30days")),
                                  "up7": _num(r.get("upLast7days")), "dn7": _num(r.get("downLast7days"))})
    except Exception:
        pass
    try:
        ud = tk.upgrades_downgrades
        if ud is not None and not ud.empty:
            idx = pd.to_datetime(ud.index, utc=True, errors="coerce")
            recent = ud[idx >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=90)]
            act = recent.get("Action")
            if act is not None:
                st["actions90"] = {"up": int((act == "up").sum()), "down": int((act == "down").sum()),
                                   "init": int((act == "init").sum()), "total": int(len(recent))}
            pta = recent.get("priceTargetAction")
            if pta is not None:
                st["ptRaised90"] = int((pta == "Raises").sum()); st["ptLowered90"] = int((pta == "Lowers").sum())
    except Exception:
        pass
    return st


def _insider_kind(d):
    """yfinance leaves 'Transaction' blank and puts the description in 'Text'; classify it."""
    txt = f"{d.get('Transaction') or ''} {d.get('Text') or ''}".lower()
    for key, lab in (("purchase", "Buy"), ("buy", "Buy"), ("sale", "Sale"), ("sold", "Sale"), ("gift", "Gift"),
                     ("exercise", "Option exercise"), ("conversion", "Conversion"), ("award", "Award / grant"),
                     ("grant", "Award / grant"), ("tax", "Tax withholding")):
        if key in txt:
            return lab
    t = str(d.get("Text") or "").strip()
    return t[:40] if t else "Other"


def build_extra(tk):
    """Fundamentals + short interest + insider transactions + institutional holders."""
    import time
    import datetime as _dt
    out = {"asOf": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "fundamentals": {}, "short": {}, "insider": [], "institutional": []}
    info = {}
    for attempt in range(3):                     # .info is rate-limit prone; retry
        try:
            info = tk.get_info() if hasattr(tk, "get_info") else tk.info
            if info:
                break
        except Exception:
            pass
        time.sleep(2 * (attempt + 1))
    info = info or {}
    def g(*keys):
        for k in keys:
            if k in info and info[k] is not None:
                return info[k]
        return None
    qtype = (g("quoteType") or "").upper()
    price = g("currentPrice", "regularMarketPrice", "navPrice", "previousClose")
    # Yahoo now returns dividendYield and fiveYearAvgDividendYield in percent (0.81 = 0.81%) while
    # payoutRatio and the margins stay decimal. Store everything as decimals; prefer rate / price.
    # trailing yield = dividends actually paid over the last year / price; the forward rate is kept separately
    # and leads on the page: after a raise the trailing figure lags (e.g. NVDA going from $0.01 to $0.25 a quarter in 2026)
    dy = None
    if g("trailingAnnualDividendRate") is not None and price:
        dy = g("trailingAnnualDividendRate") / price
    elif g("trailingAnnualDividendYield") is not None:
        dy = g("trailingAnnualDividendYield")
    elif g("dividendYield") is not None:
        dy = g("dividendYield") / 100.0
    fdy = (g("dividendRate") / price) if (g("dividendRate") and price) else None
    d2e = g("debtToEquity")                     # Yahoo gives percent (84.3 = 0.84x)
    mcap, fcf, ocf = g("marketCap"), g("freeCashflow"), g("operatingCashflow")
    out["fundamentals"] = {
        "quoteType": qtype, "currency": g("financialCurrency", "currency"), "price": price,
        "sector": g("sector"), "industry": g("industry"),
        "marketCap": mcap, "enterpriseValue": g("enterpriseValue"), "employees": g("fullTimeEmployees"),
        "trailingPE": g("trailingPE"), "forwardPE": g("forwardPE"),
        "priceToBook": g("priceToBook"), "priceToSales": g("priceToSalesTrailing12Months"),
        "evToEbitda": g("enterpriseToEbitda"), "evToRevenue": g("enterpriseToRevenue"),
        "fcfYield": (fcf / mcap) if (fcf is not None and mcap) else None,
        "pegRatio": g("trailingPegRatio", "pegRatio"), "beta": g("beta"),
        "profitMargin": g("profitMargins"), "operatingMargin": g("operatingMargins"),
        "grossMargin": g("grossMargins"), "ebitdaMargin": g("ebitdaMargins"),
        "roe": g("returnOnEquity"), "roa": g("returnOnAssets"),
        "revenueGrowth": g("revenueGrowth"), "earningsGrowth": g("earningsGrowth"),
        "earningsQuarterlyGrowth": g("earningsQuarterlyGrowth"),
        "totalRevenue": g("totalRevenue"), "ebitda": g("ebitda"),
        "operatingCashflow": ocf, "freeCashflow": fcf, "totalCash": g("totalCash"),
        "totalDebt": g("totalDebt"),
        "netCash": (g("totalCash") - g("totalDebt")) if (g("totalCash") is not None and g("totalDebt") is not None) else None,
        "debtToEquity": (d2e / 100.0) if d2e is not None else None,
        "currentRatio": g("currentRatio"), "quickRatio": g("quickRatio"),
        "trailingEps": g("trailingEps"), "forwardEps": g("forwardEps"),
        "dividendYield": dy, "fwdDividendYield": fdy, "fiveYearAvgDividendYield": (g("fiveYearAvgDividendYield") / 100.0) if g("fiveYearAvgDividendYield") is not None else None,
        "payoutRatio": g("payoutRatio"),
        "fiftyTwoWeekHigh": g("fiftyTwoWeekHigh"), "fiftyTwoWeekLow": g("fiftyTwoWeekLow"),
        "targetMean": g("targetMeanPrice"), "targetMedian": g("targetMedianPrice"),
        "targetHigh": g("targetHighPrice"), "targetLow": g("targetLowPrice"),
        "analysts": g("numberOfAnalystOpinions"), "recMean": g("recommendationMean"),
        "recommendation": g("recommendationKey"),
    }
    if qtype in ("ETF", "MUTUALFUND"):
        er = g("netExpenseRatio", "annualReportExpenseRatio")
        out["fund"] = {
            "category": g("category"), "family": g("fundFamily"), "aum": g("totalAssets", "netAssets"),
            "expenseRatio": (er / 100.0) if (er is not None and er > 0.05) else er,   # netExpenseRatio comes in percent
            "yield": g("yield", "trailingAnnualDividendYield"), "ytdReturn": g("ytdReturn"),
            "ret3y": g("threeYearAverageReturn"), "ret5y": g("fiveYearAverageReturn"),
            "pe": g("trailingPE"), "inception": g("fundInceptionDate"), "holdings": [], "sectors": {},
        }
        try:
            fd = tk.funds_data
            th = fd.top_holdings
            if th is not None and not th.empty:
                for sym, r in th.head(15).iterrows():
                    out["fund"]["holdings"].append({"t": str(sym), "n": str(r.get("Name", "")),
                                                    "w": _num(r.get("Holding Percent"))})
            sw = fd.sector_weightings or {}
            out["fund"]["sectors"] = {k: _num(v) for k, v in sw.items() if _num(v)}
        except Exception:
            pass
    else:
        out["street"] = street_view(tk)
    out["short"] = {
        "sharesShort": g("sharesShort"), "shortRatio": g("shortRatio"),
        "shortPercentOfFloat": g("shortPercentOfFloat"),
        "sharesShortPriorMonth": g("sharesShortPriorMonth"),
        "floatShares": g("floatShares"), "sharesOutstanding": g("sharesOutstanding"),
        "heldPercentInsiders": g("heldPercentInsiders"),
        "heldPercentInstitutions": g("heldPercentInstitutions"),
    }
    try:
        it = tk.insider_transactions
        if it is not None and not it.empty:
            for _, r in it.head(15).iterrows():
                d = r.to_dict()
                out["insider"].append({
                    "insider": str(d.get("Insider", "")), "position": str(d.get("Position", "")),
                    "transaction": _insider_kind(d),
                    "shares": _num(d.get("Shares")), "value": _num(d.get("Value")),
                    "date": str(d.get("Start Date", d.get("Date", "")))[:10],
                })
    except Exception:
        pass
    try:
        ih = tk.institutional_holders
        if ih is not None and not ih.empty:
            cols = {c.lower(): c for c in ih.columns}
            for _, r in ih.head(12).iterrows():
                d = r.to_dict()
                holder = d.get(cols.get("holder", "Holder"), "")
                out["institutional"].append({
                    "holder": str(holder),
                    "shares": _num(d.get(cols.get("shares", "Shares"))),
                    "pct": _num(d.get(cols.get("pctheld", "% Out")) or d.get("% Out")),
                    "value": _num(d.get(cols.get("value", "Value"))),
                    "date": str(d.get(cols.get("date reported", "Date Reported"), ""))[:10],
                })
    except Exception:
        pass
    return out


# ============================ main ============================
def main():
    import time
    import yfinance as yf
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    done = []
    for sym in SYMBOLS:
        try:
            tk = yf.Ticker(sym)
            # retry history a few times — Yahoo can rate-limit datacenter IPs (e.g. CI)
            df = None
            for attempt in range(3):
                df = tk.history(period=PERIOD, interval=INTERVAL, auto_adjust=True)
                if not df.empty:
                    break
                time.sleep(3 * (attempt + 1))
            if df is None or df.empty:
                print(f"  {sym}: no data after retries (skipped)"); continue
            df = drop_partial_bar(df[["Open", "High", "Low", "Close", "Volume"]].dropna())
            # name lookup is best-effort — tk.info is slow/flaky and must not kill the symbol
            name = sym
            try:
                name = (tk.info or {}).get("shortName") or sym
            except Exception:
                pass
            out = build(df, sym, name)
            with open(os.path.join(OUTPUT_DIR, f"{sym}.json"), "w") as f:
                json.dump(out, f)

            spot = float(df["Close"].iloc[-1])
            # options (best-effort — Yahoo option pulls are the flakiest part)
            try:
                opts = build_options(tk, spot)
            except Exception as e:
                opts = {"spot": spot, "expiries": [], "chain": []}
                print(f"    {sym} options warn: {e}")
            with open(os.path.join(OUTPUT_DIR, f"{sym}.options.json"), "w") as f:
                json.dump(opts, f)
            # fundamentals + ownership
            try:
                extra = build_extra(tk)
            except Exception as e:
                extra = {"fundamentals": {}, "short": {}, "insider": [], "institutional": []}
                print(f"    {sym} extra warn: {e}")
            with open(os.path.join(OUTPUT_DIR, f"{sym}.extra.json"), "w") as f:
                json.dump(extra, f)

            done.append(sym)
            print(f"  {sym}: {len(out['candles'])} bars, {len(out['signals'])} signals, "
                  f"{len(opts['chain'])} option rows -> data/{sym}.*")
            time.sleep(1)   # be gentle with Yahoo
        except Exception as e:
            print(f"  {sym}: ERROR {type(e).__name__}: {e}")
    with open(os.path.join(OUTPUT_DIR, "index.json"), "w") as f:
        json.dump(done, f)
    print(f"\nWrote {len(done)} symbols. Index: data/index.json")


if __name__ == "__main__":
    main()
