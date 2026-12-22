"""Backup for the latest daily bar of US stocks and ETFs, from TradingView's public screener (free, no login).

Used by hist_engine.py after the Yahoo download, only for symbols whose newest bar is older than the last finished US
session. One request covers several hundred symbols. Yahoo stays the main source: when it posts the day's bar later,
that bar replaces this one. A price is accepted only if TradingView's previous close (close and % change) agrees with
the last close already stored, so a wrong symbol, a missed day or a split is never written.
"""
import pandas as pd
import requests

URL = "https://scanner.tradingview.com/america/scan"
COLS = ["name", "exchange", "open", "high", "low", "close", "volume", "change", "time"]
EXCH = {"NASDAQ", "NYSE", "AMEX", "CBOE", "BATS"}
TOL = 0.005          # previous close must match to within 0.5%


def fetch(names, chunk=400):
    """{TradingView name: row}; US listings only."""
    out = {}
    for i in range(0, len(names), chunk):
        body = {"filter": [{"left": "name", "operation": "in_range", "right": names[i:i + chunk]}],
                "markets": ["america"], "symbols": {"query": {"types": []}, "tickers": []},
                "columns": COLS, "range": [0, 3 * chunk]}
        r = requests.post(URL, json=body, timeout=30)
        r.raise_for_status()
        for x in r.json().get("data") or []:
            d = dict(zip(COLS, x.get("d") or []))
            if d.get("exchange") in EXCH and d.get("close") and d.get("time"):
                out.setdefault(d["name"], d)
    return out


def bar(row, last_date, last_close):
    """(one-row frame, None) if the bar is newer and consistent with the stored history, else (None, reason)."""
    day = pd.Timestamp(row["time"], unit="s", tz="UTC").tz_convert("America/New_York").tz_localize(None).normalize()
    if day <= last_date:
        return None, "not newer"
    if row.get("change") is None:
        return None, "no change figure"
    prev = row["close"] / (1 + row["change"] / 100)
    if abs(prev / last_close - 1) > TOL:
        return None, f"previous close {prev:.2f} against stored {last_close:.2f}"
    c = row["close"]
    return pd.DataFrame({"Open": [row.get("open") or c], "High": [row.get("high") or c], "Low": [row.get("low") or c],
                         "Close": [c], "Volume": [row.get("volume") or 0]}, index=[day]), None


def last_session():
    """Newest weekday whose US session has finished (16:20 New York time)."""
    now = pd.Timestamp.now(tz="America/New_York")
    d = pd.Timestamp(now.date())
    if (now.hour, now.minute) < (16, 20):
        d -= pd.Timedelta(days=1)
    while d.weekday() > 4:
        d -= pd.Timedelta(days=1)
    return d


def fill(frames):
    """frames: {symbol: stored daily frame}. Returns {symbol: one-row frame} for the bars that Yahoo has not posted."""
    want = last_session()
    late = {s: f for s, f in frames.items() if f is not None and len(f) and f.index[-1] < want}
    if not late:
        print("TradingView backup: not needed, all closes are in")
        return {}
    try:
        rows = fetch([s.replace("-", ".") for s in late])
    except Exception as e:
        print(f"TradingView backup: request failed, keeping Yahoo data ({type(e).__name__}: {str(e)[:120]})")
        return {}
    out, bad = {}, {}
    for s, f in late.items():
        r = rows.get(s.replace("-", "."))
        b, why = bar(r, f.index[-1], float(f["Close"].iloc[-1])) if r else (None, "not found")
        if b is not None:
            out[s] = b
        else:
            bad[s] = why
    print(f"TradingView backup: {len(late)} late, {len(out)} filled, {len(bad)} left as they were")
    for s, why in list(bad.items())[:25]:
        print(f"  {s}: {why}")
    return out
