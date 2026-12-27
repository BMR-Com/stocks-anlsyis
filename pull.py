"""One-off research pull for the 2027 Irrational Ideas notes. Lives on a temporary branch only."""
import json, os, re, time, datetime as dt, html
import numpy as np, pandas as pd, requests, yfinance as yf
from list import ROWS
os.makedirs("out", exist_ok=True)
C = os.environ.get("SEC_CONTACT", "").strip()
S = requests.Session(); S.headers.update({"User-Agent": f"BMR-Com Research {C}" if C else "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)", "Accept-Encoding": "gzip, deflate"})
def sec(u):
    for i in range(3):
        time.sleep(.15)
        try:
            r = S.get(u, timeout=60)
            if r.status_code == 200: return r
        except Exception: pass
        time.sleep(1 + i)
def f(x):
    try:
        x = float(x)
        return None if x != x or abs(x) == float("inf") else (round(x, 4) if abs(x) < 1000 else round(x))
    except Exception: return None
def tab(d, keep, n):
    if d is None or not len(d): return {}
    return {k: [f(v) for v in d.loc[k].iloc[:n]] for k in keep if k in d.index} | {"_d": [str(c)[:10] for c in d.columns[:n]]}
def try_(fn, default=None):
    try: return fn()
    except Exception as e: return default
INFO = """longName sector industry country fullTimeEmployees marketCap enterpriseValue currency financialCurrency sharesOutstanding floatShares shortPercentOfFloat heldPercentInsiders heldPercentInstitutions
forwardPE trailingPE priceToSalesTrailing12Months enterpriseToRevenue enterpriseToEbitda beta fiftyTwoWeekHigh fiftyTwoWeekLow targetLowPrice targetMeanPrice targetMedianPrice targetHighPrice numberOfAnalystOpinions
recommendationMean totalCash totalDebt totalRevenue revenueGrowth earningsGrowth grossMargins operatingMargins profitMargins freeCashflow operatingCashflow ebitda dividendYield payoutRatio trailingEps forwardEps currentPrice averageVolume priceToBook""".split()
INC = ["Total Revenue", "Gross Profit", "Research And Development", "Operating Income", "EBITDA", "Net Income", "Diluted EPS", "Diluted Average Shares"]
BAL = ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents", "Total Debt", "Net Debt", "Inventory", "Accounts Receivable", "Stockholders Equity", "Ordinary Shares Number", "Deferred Revenue", "Current Deferred Revenue"]
CF = ["Operating Cash Flow", "Capital Expenditure", "Free Cash Flow", "Stock Based Compensation", "Repurchase Of Capital Stock", "Issuance Of Capital Stock"]
def news(t, tab_, n):
    out = []
    for x in try_(lambda: t.get_news(count=n, tab=tab_), []) or []:
        c = x.get("content") or x
        out.append({"d": str(c.get("pubDate") or "")[:10], "t": c.get("title"), "s": (c.get("summary") or c.get("description") or "")[:420], "p": ((c.get("provider") or {}).get("displayName")), "u": ((c.get("canonicalUrl") or {}).get("url"))})
    return out
def px(t):
    h = t.history(period="3y", interval="1d", auto_adjust=False)
    if not len(h): return None
    h.index = pd.to_datetime(h.index).tz_localize(None); c = h["Close"].dropna()
    r = lambda n: f(c.iloc[-1] / c.iloc[-1 - n] - 1) if len(c) > n else None
    y = c[c.index.year < c.index[-1].year]
    tr = pd.concat([h.High - h.Low, (h.High - h.Close.shift()).abs(), (h.Low - h.Close.shift()).abs()], axis=1).max(axis=1)
    m = c.resample("ME").last()
    return {"d": str(c.index[-1].date()), "px": f(c.iloc[-1]), "d1": r(1), "w1": r(5), "m1": r(21), "m3": r(63), "m6": r(126), "y1": r(252), "ytd": f(c.iloc[-1] / y.iloc[-1] - 1) if len(y) else None, "hi": f(h.High.iloc[-252:].max()), "hid": str(h.High.iloc[-252:].idxmax().date()), "lo": f(h.Low.iloc[-252:].min()), "lod": str(h.Low.iloc[-252:].idxmin().date()),
            "s50": f(c.rolling(50).mean().iloc[-1]), "s200": f(c.rolling(200).mean().iloc[-1]), "atr": f(tr.rolling(14).mean().iloc[-1]), "vol": f(np.log(c).diff().iloc[-126:].std() * 252 ** .5), "first": str(c.index[0].date()), "mth": [[str(d.date())[:7], f(v)] for d, v in m.items()][-30:], "wk": [f(v) for v in c.resample("W").last().iloc[-26:]],
            "big": [[str(d.date()), f(v)] for d, v in c.pct_change().iloc[-130:].items() if abs(v) > .09]}
def yahoo(r):
    t, o = yf.Ticker(r["y"]), {}
    i = try_(lambda: t.info, {}) or {}
    o["info"] = {k: i.get(k) for k in INFO if i.get(k) is not None}; o["about"] = (i.get("longBusinessSummary") or "")[:900]
    o["px"] = try_(lambda: px(t))
    o["q"] = try_(lambda: tab(t.quarterly_income_stmt, INC, 6), {}); o["a"] = try_(lambda: tab(t.income_stmt, INC, 4), {})
    o["bal"] = try_(lambda: tab(t.quarterly_balance_sheet, BAL, 5), {}); o["cfq"] = try_(lambda: tab(t.quarterly_cashflow, CF, 5), {}); o["cfa"] = try_(lambda: tab(t.cashflow, CF, 4), {})
    for k in ("earnings_estimate", "revenue_estimate", "eps_trend", "eps_revisions"):
        d = try_(lambda: getattr(t, k)); o[k] = {str(ix): {c: f(v) for c, v in row.items() if f(v) is not None} for ix, row in d.iterrows()} if d is not None and len(d) else {}
    d = try_(lambda: t.get_earnings_dates(limit=8)); o["edates"] = [[str(ix)[:10], *[f(v) for v in row.tolist()[:3]]] for ix, row in d.iterrows()] if d is not None and len(d) else []
    d = try_(lambda: t.upgrades_downgrades); o["updn"] = [[str(ix)[:10], *[str(v) for v in row.tolist()]] for ix, row in d.iloc[:12].iterrows()] if d is not None and len(d) else []
    d = try_(lambda: t.insider_transactions); o["ins"] = [[str(x.get("Start Date"))[:10], str(x.get("Insider"))[:30], str(x.get("Text"))[:70], f(x.get("Value"))] for _, x in d.iloc[:12].iterrows()] if d is not None and len(d) else []
    o["news"], o["pr"] = news(t, "news", 20), news(t, "press releases", 15)
    return o
def text(u, n):
    r = sec(u)
    if not r: return ""
    s = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", r.text); s = re.sub(r"(?i)</(p|div|tr|h\d|li)>|<br[^>]*>", "\n", s); s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s); s = re.sub(r"[ \t\xa0]+", " ", s); s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()[:n]
MAP = {}
def filings(tk):
    global MAP
    if not MAP:
        MAP = {v["ticker"]: v["cik_str"] for v in sec("https://www.sec.gov/files/company_tickers.json").json().values()}
    cik = MAP.get(tk)
    if not cik: return None
    j = sec(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").json(); R = j["filings"]["recent"]
    F = [dict(zip(("form", "d", "acc", "doc", "items", "desc"), x)) for x in zip(R["form"], R["filingDate"], R["accessionNumber"], R["primaryDocument"], R["items"], R["primaryDocDescription"])]
    cut = str(dt.date.today() - dt.timedelta(days=170)); F = [x for x in F if x["d"] >= cut]
    out = {"cik": cik, "list": [[x["d"], x["form"], x["items"], x["desc"][:40]] for x in F if x["form"] not in ("4", "3", "144", "4/A", "3/A", "5")][:45], "sells": sum(1 for x in F if x["form"] == "144"), "docs": []}
    base = lambda x: f"https://www.sec.gov/Archives/edgar/data/{cik}/{x['acc'].replace('-', '')}/"
    def ex(x):
        k = sec(base(x) + "index.json"); names = [z["name"] for z in k.json()["directory"]["item"]] if k else []
        e = [z for z in names if re.search(r"(?i)(ex[-_]?99|99[-_.]?1|991|pressrelease|exhibit99|earnings|release)", z) and z.lower().endswith((".htm", ".html", ".txt")) and "index" not in z]
        return e
    got, other = 0, 0
    for x in F:
        if x["form"] in ("8-K", "8-K/A"):
            it = x["items"]
            if "2.02" in it and got < 2:
                e = ex(x); u = base(x) + (e[0] if e else x["doc"]); out["docs"].append({"d": x["d"], "k": "earnings", "items": it, "u": u, "x": text(u, 15000 if got == 0 else 3500)}); got += 1
            elif re.search(r"1\.01|2\.01|2\.03|3\.02|5\.02|7\.01|8\.01|1\.02", it) and other < 7:
                e = ex(x); u = base(x) + (e[0] if e else x["doc"]); out["docs"].append({"d": x["d"], "k": "event", "items": it, "u": u, "x": text(u, 2600)}); other += 1
        elif x["form"] == "6-K" and other < 9:
            e = ex(x); u = base(x) + (e[0] if e else x["doc"]); s = text(u, 9000 if other < 3 else 2500); out["docs"].append({"d": x["d"], "k": "6-K", "items": "", "u": u, "x": s}); other += 1
        elif x["form"] in ("424B4", "S-1", "S-1/A", "F-1") and other < 9:
            u = base(x) + x["doc"]; out["docs"].append({"d": x["d"], "k": x["form"], "items": "", "u": u, "x": text(u, 30000)}); other += 3
    return out
for r in ROWS:
    if not r["y"]: continue
    try:
        o = yahoo(r)
        if not o.get("px"):
            for alt in ([r["y"].replace(".TWO", ".TW")] if ".TWO" in r["y"] else [r["y"].replace(".TW", ".TWO")] if ".TW" in r["y"] else []):
                q = yahoo({**r, "y": alt})
                if q.get("px"): o = {**q, "alt": alt}
    except Exception as e: o = {"err": repr(e)[:200]}
    if "." not in r["y"]:
        try: o["sec"] = filings(r["y"])
        except Exception as e: o["sec"] = {"err": repr(e)[:200]}
    json.dump({**r, **o}, open(f"out/{int(r['n']):02d}_{r['y'].replace('.', '_')}.json", "w"), separators=(",", ":"), ensure_ascii=False)
    print(r["n"], r["y"], "ok" if o.get("px") else "NO PRICE", len(o.get("news") or []), len(((o.get("sec") or {}).get("docs")) or []), flush=True)
spy = {k: try_(lambda: px(yf.Ticker(k))) for k in ("SPY", "QQQ", "SOXX", "EURUSD=X", "TWD=X", "JPY=X", "CNY=X", "CHF=X", "SGD=X")}
json.dump(spy, open("out/bench.json", "w"))
