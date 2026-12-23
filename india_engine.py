#!/usr/bin/env python3
"""
India section -> data/india/india.json (tab: India, assets/india.js)

Universe: every NSE-listed company worth 100 crore rupees or more. Accounts are read only for those trading 3 crore a day
or more; the rest fail the liquidity filter anyway. Size groups by market-value rank: 1-100 large, 101-250 mid, 251 on small. Hard filters come first (debt, interest cover, cash backing of profit, steady
profit, liquidity, NSE surveillance, named governance cases); only companies that clear every one are ranked.
Fundamentals are refreshed weekly, prices on each run. Monthly lists are frozen in data/india/lists.json and never edited.
"""
import datetime as dt
import json
import math
import os
import statistics as stx
import sys
import time
from pathlib import Path

import pandas as pd
import yfinance as yf
from yfinance import EquityQuery

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "india"
NOW = dt.datetime.now(dt.timezone.utc)
N_PICK, SECTOR_MAX, TV_READ = 10, 3, 3
CR = 1e7                                    # one crore
FIN = {"Financial Services"}


def jload(p, d=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return d


def jdump(p, o):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(o, separators=(",", ":"), allow_nan=False))


def num(x):
    try:
        x = float(x)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def r(x, n=4):
    x = num(x)
    return round(x, n) if x is not None else None


def sym(t):
    return t if "." in t else t + ".NS"


def universe(extra):
    """Yahoo's NSE screen leaves out some large names (TCS among them), so BSE listings and named seeds fill the gaps."""
    out, bse = {}, {}
    for ex, suf, into in (("NSI", ".NS", out), ("BSE", ".BO", bse)):
        q = EquityQuery("and", [EquityQuery("eq", ["region", "in"]), EquityQuery("eq", ["exchange", ex]), EquityQuery("gt", ["intradaymarketcap", 1e9])])
        for off in range(0, 4000, 250):
            got = (yf.screen(q, offset=off, size=250, sortField="intradaymarketcap", sortAsc=False) or {}).get("quotes", [])
            for x in got:
                s = x.get("symbol") or ""
                if s.endswith(suf) and x.get("quoteType") == "EQUITY" and x.get("marketCap"):
                    into[s[:-3]] = {"n": x.get("longName") or x.get("shortName") or s, "mc": float(x["marketCap"])}
            if len(got) < 250:
                break
    add = {}
    seen = {v["n"].lower() for v in out.values()}
    for s in sorted(set(bse) - set(out), key=lambda s: -bse[s]["mc"])[:260] + [s for s in extra if s not in out]:
        if s in bse and bse[s]["n"].lower() in seen and s not in extra and bse[s]["mc"] < 2e11:
            continue
        try:
            i = yf.Ticker(sym(s)).info or {}
            mc = i.get("marketCap") or bse.get(s, {}).get("mc") or (i.get("sharesOutstanding") or 0) * (i.get("currentPrice") or i.get("previousClose") or 0)
            if mc and (i.get("sector") or i.get("quoteType") == "EQUITY"):
                add[s] = {"n": i.get("longName") or i.get("shortName") or s, "mc": float(mc)}
            elif s in extra:
                print("no market value", s, {k: i.get(k) for k in ("quoteType", "sector", "marketCap", "sharesOutstanding", "currentPrice")})
        except Exception as e:
            if s in extra:
                print("lookup failed", s, str(e)[:120])
        time.sleep(.1)
    print("universe nse", len(out), "bse", len(bse), "added", len(add), sorted(add, key=lambda s: -add[s]["mc"])[:40])
    for s, v in add.items():                                         # same company under a second symbol: keep the added one
        for d in [k for k, w in out.items() if w["n"].lower() == v["n"].lower()]:
            print("duplicate", d, "->", s)
            del out[d]
    out.update(add)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["mc"]))


def row(df, *names):
    """Newest-first list of values for the first statement line that exists."""
    if df is None or not len(df):
        return []
    for n in names:
        if n in df.index:
            return [num(v) for v in df.loc[n].values]
    return []


def fundamentals(t):
    tk = yf.Ticker(sym(t))
    i = {}
    for k in range(3):
        try:
            i = tk.info or {}
            if i.get("sector"):
                break
        except Exception:
            time.sleep(4 * (k + 1))
    if not i.get("sector"):
        return None
    o = {"sec": i.get("sector"), "ind": i.get("industry"), "pe": r(i.get("trailingPE"), 1), "fpe": r(i.get("forwardPE"), 1), "pb": r(i.get("priceToBook"), 2),
         "roe": r(i.get("returnOnEquity")), "roa": r(i.get("returnOnAssets")), "opm": r(i.get("operatingMargins")), "dy": r(i.get("trailingAnnualDividendYield")),
         "ins": r(i.get("heldPercentInsiders")), "qe": r(i.get("earningsQuarterlyGrowth") if i.get("earningsQuarterlyGrowth") is not None else i.get("earningsGrowth")), "qr": r(i.get("revenueGrowth")), "tgt": r(i.get("targetMeanPrice"), 1), "na": i.get("numberOfAnalystOpinions")}
    if i.get("lastSplitDate"):
        o["spl"] = dt.datetime.fromtimestamp(i["lastSplitDate"], dt.timezone.utc).date().isoformat()
    if (i.get("financialCurrency") or "INR") != "INR":
        o["cur"] = i["financialCurrency"]
    try:
        a, c, b = tk.income_stmt, tk.cashflow, tk.balance_sheet
    except Exception:
        return o
    rev, ni = row(a, "Total Revenue", "Operating Revenue"), row(a, "Net Income Common Stockholders", "Net Income")
    ebit, intr = row(a, "EBIT", "Operating Income"), row(a, "Interest Expense", "Interest Expense Non Operating")
    ebitda, cfo = row(a, "EBITDA", "Normalized EBITDA"), row(c, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
    capex = row(c, "Capital Expenditure")
    debt, cash = row(b, "Total Debt"), row(b, "Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents")
    eq, rec, ta, cl = row(b, "Stockholders Equity", "Common Stock Equity"), row(b, "Accounts Receivable", "Receivables"), row(b, "Total Assets"), row(b, "Current Liabilities")
    g = lambda v, k=0: v[k] if len(v) > k else None
    o["fy"] = str(a.columns[0].date()) if a is not None and len(a) else None
    o["ni"] = [r(x / CR, 0) for x in ni[:5] if x is not None]
    o["yrs"] = len(o["ni"])
    def cagr(v):
        v = [x for x in v[:4]]
        return r((v[0] / v[3]) ** (1 / 3) - 1) if len(v) == 4 and v[0] and v[3] and v[0] > 0 and v[3] > 0 else None
    o["rg3"], o["ng3"] = cagr(rev), cagr(ni)
    if g(debt) is None and g(ta):
        o["nodebtline"] = True                     # Yahoo shows no debt line: treated as unknown, not as zero
    if g(debt) is not None and g(eq) and g(eq) > 0:
        o["de"] = r(g(debt) / g(eq), 2)
    if g(debt) is not None and g(ebitda) and g(ebitda) > 0:
        o["nde"] = r((g(debt) - (g(cash) or 0)) / g(ebitda), 2)
    if g(ebit) is not None and g(intr):
        o["ic"] = r(g(ebit) / abs(g(intr)), 1)
    if o.get("roe") is None and g(ni) is not None and g(eq) and g(eq) > 0:
        o["roe"] = r(g(ni) / g(eq))
    if o.get("roa") is None and g(ni) is not None and g(ta):
        o["roa"] = r(g(ni) / g(ta))
    n = [(x, y) for x, y in list(zip(cfo, ni))[:4] if x is not None and y is not None]
    if len(n) >= 3 and sum(y for _, y in n) > 0:
        o["cc"] = r(sum(x for x, _ in n) / sum(y for _, y in n), 2)
    if g(cfo) is not None and g(capex) is not None:
        o["fcf"] = r((g(cfo) + g(capex)) / CR, 0)
    if g(ebit) is not None and g(ta) and g(cl) is not None and g(ta) - g(cl) > 0:
        o["roce"] = r(g(ebit) / (g(ta) - g(cl)))
    if g(rec) and g(rec, 1) and g(rev) and g(rev, 1) and g(rec) / g(rev) > .08:
        o["recgap"] = r(g(rec) / g(rec, 1) - g(rev) / g(rev, 1))
    try:
        forensic(o, a, c, b, i)
    except Exception as e:
        print("forensic", t, str(e)[:100])
    return o


def forensic(o, a, c, b, i):
    """Capital-cycle and accounting checks, two to four years of statements, newest first."""
    fin = o["sec"] in FIN
    g = lambda v, k=0: v[k] if len(v) > k else None
    d = lambda x, y: x / y if x is not None and y else None
    rev, ni, ebit = row(a, "Total Revenue", "Operating Revenue"), row(a, "Net Income Common Stockholders", "Net Income"), row(a, "EBIT", "Operating Income")
    gp, sga, dep = row(a, "Gross Profit"), row(a, "Selling General And Administration"), row(a, "Reconciled Depreciation", "Depreciation And Amortization In Income Statement")
    pbt, tax, ii = row(a, "Pretax Income"), row(a, "Tax Provision"), row(a, "Interest Income", "Interest Income Non Operating")
    cfo, capex, iss = row(c, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities"), row(c, "Capital Expenditure"), row(c, "Issuance Of Capital Stock", "Common Stock Issuance")
    ta, ca, cl, ppe = row(b, "Total Assets"), row(b, "Current Assets"), row(b, "Current Liabilities"), row(b, "Net PPE")
    rec, inv, eq, debt = row(b, "Accounts Receivable", "Receivables"), row(b, "Inventory"), row(b, "Stockholders Equity", "Common Stock Equity"), row(b, "Total Debt")
    gw, cwip = row(b, "Goodwill And Other Intangible Assets", "Goodwill"), row(b, "Construction In Progress")
    cash = row(b, "Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents")
    # capital cycle
    if g(ta) and g(ta, 3) and g(ta, 3) > 0:
        o["ag3"] = r((ta[0] / ta[3]) ** (1 / 3) - 1)
    elif g(ta) and g(ta, 2) and g(ta, 2) > 0:
        o["ag3"] = r((ta[0] / ta[2]) ** .5 - 1)
    k = [(abs(x), y) for x, y in list(zip(capex, dep))[:3] if x is not None and y]
    if len(k) >= 2:
        o["cxd"] = r(sum(x for x, _ in k) / sum(y for _, y in k), 2)
    rc = [d(x, y - z) if x is not None and y and z is not None and y > z else None for x, y, z in zip(ebit, ta, cl)][:4]
    if fin:
        rc = [d(x, y) if y and y > 0 else None for x, y in zip(ni, eq)][:4]
    o["rch"] = [r(x, 3) for x in rc]
    if g(cwip) and g(ppe):
        o["cwip"] = r(cwip[0] / ppe[0], 2)
    if any(iss[:3]) and i.get("marketCap"):
        o["iss"] = r(sum(x or 0 for x in iss[:3]) / i["marketCap"], 3)
    # accounting
    ac = [d(x - y, z) for x, y, z in zip(ni, cfo, ta) if None not in (x, y, z)][:3]
    if ac and not fin:
        o["accr"] = r(sum(ac) / len(ac), 3)
    if g(pbt) and g(pbt) > 0 and g(tax) is not None:
        o["tx"] = r(tax[0] / pbt[0], 3)
    if g(gw) and g(eq) and g(eq) > 0:
        o["gw"] = r(gw[0] / eq[0], 2)
    if fin:
        return
    if g(inv) and g(inv, 1) and g(rev) and g(rev, 1) and inv[0] / rev[0] > .08:
        o["invgap"] = r(inv[0] / inv[1] - rev[0] / rev[1])
    if g(ii) and g(cash) and g(cash, 1) and g(ta) and cash[0] / ta[0] > .1:
        o["cy"] = r(ii[0] / ((cash[0] + cash[1]) / 2), 3)
    if len(rev) > 1 and len(ta) > 1 and all(x for x in (rev[0], rev[1], ta[0], ta[1])):
        gm = [d(g(gp, n), rev[n]) for n in (0, 1)]
        aq = [1 - (g(ca, n) + g(ppe, n)) / ta[n] if g(ca, n) is not None and g(ppe, n) is not None else None for n in (0, 1)]
        dr = [d(g(dep, n), g(dep, n) + g(ppe, n)) if g(dep, n) and g(ppe, n) else None for n in (0, 1)]
        lv = [d((g(debt, n) or 0) + (g(cl, n) or 0), ta[n]) for n in (0, 1)]
        R = lambda x, y: min(max(x / y, .2), 5) if x is not None and y and x / y > 0 else 1
        if g(rec) and g(rec, 1) and g(cfo) is not None and g(ni) is not None:
            o["ms"] = r(-4.84 + .92 * R(rec[0] / rev[0], rec[1] / rev[1]) + .528 * R(gm[1], gm[0]) + .404 * R(aq[0], aq[1]) + .892 * R(rev[0], rev[1]) + .115 * R(dr[1], dr[0])
                        - .172 * R(d(g(sga), rev[0]), d(g(sga, 1), rev[1])) + 4.679 * (ni[0] - cfo[0]) / ta[0] - .327 * R(lv[0], lv[1]), 2)
        cr = [d(g(ca, n), g(cl, n)) for n in (0, 1)]
        T = [g(ni) is not None and ni[0] > 0, g(cfo) is not None and cfo[0] > 0, None not in (g(ni), g(ni, 1)) and ni[0] / ta[0] > ni[1] / ta[1], None not in (g(cfo), g(ni)) and cfo[0] > ni[0],
             (g(debt) or 0) / ta[0] <= (g(debt, 1) or 0) / ta[1], None not in cr and cr[0] > cr[1], (g(iss) or 0) < .01 * ta[0], None not in gm and gm[0] > gm[1], rev[0] / ta[0] > rev[1] / ta[1]]
        o["fs"] = sum(bool(x) for x in T)


def flags(x):
    """Accounting and capital-allocation warnings. One is a prompt to look; three keep a company out."""
    f = []
    t = lambda k, test, s: f.append(s) if x.get(k) is not None and test(x[k]) else None
    t("ms", lambda v: v > -1.78, "Beneish earnings-quality score in the warning zone")
    t("accr", lambda v: v > .06, "Profit runs well ahead of cash")
    t("recgap", lambda v: v > .15, "Customer bills growing faster than sales")
    t("invgap", lambda v: v > .25, "Stock piling up faster than sales")
    t("tx", lambda v: v < .12, "Unusually low tax rate")
    t("cy", lambda v: v < .02, "Earns very little on the cash it reports")
    t("gw", lambda v: v > .5, "Goodwill and intangibles above half of equity")
    t("iss", lambda v: v > .10, "Raised new shares worth over 10% of market value in 3 years")
    t("fs", lambda v: v <= 3, "Weak financial-strength score")
    t("cxd", lambda v: v > 4, "Spending over 4x depreciation on new capacity")
    if x.get("sec") in FIN:
        t("ag3", lambda v: v > .35, "Loan book or balance sheet growing very fast")
    return f


def gates(t, x, sv, gv, hold):
    """Reasons a company is kept out. Empty list = clears every filter."""
    w, fin = [], x.get("sec") in FIN
    if t in gv:
        w.append(["Governance", gv[t]["what"]])
    if t in sv:
        w.append(["Surveillance", f"On NSE's {sv[t]} list"])
    if not x.get("sec"):
        return w + [["Data", "No company data on Yahoo"]]
    if hold.get(t, "") >= NOW.date().isoformat() or (x.get("spl") and (NOW.date() - dt.date.fromisoformat(x["spl"])).days <= 21):
        w.append(["Data", "Split or bonus shares just issued, so Yahoo's price and valuation do not match yet"])
    if x.get("tv") is not None and x["tv"] < 5:
        w.append(["Liquidity", f"Trades only ₹{x['tv']:.1f} crore a day"])
    if x.get("yrs", 0) < 3:
        w.append(["Track record", "Fewer than 3 years of accounts on file"])
    elif min(x["ni"][:4]) <= 0:
        w.append(["Track record", "Made a loss in one of the last 4 years"])
    if x.get("roe") is None:
        w.append(["Data", "Return on equity not available"])
    elif x["roe"] < .12:
        w.append(["Returns", f"Return on equity {x['roe'] * 100:.0f}%, below 12%"])
    if fin:
        if (x.get("roa") or 0) < .01:
            w.append(["Returns", f"Return on assets {(x.get('roa') or 0) * 100:.1f}%, below 1%"])
        return w
    if x.get("de") is None and x.get("nde") is None:
        w.append(["Data", "Debt not reported on Yahoo"])
    if (x.get("de") or 0) > 1:
        w.append(["Debt", f"Debt is {x['de']:.1f}x equity"])
    if (x.get("nde") or 0) > 2.5:
        w.append(["Debt", f"Net debt is {x['nde']:.1f}x yearly EBITDA"])
    if x.get("ic") is not None and x["ic"] < 4:
        w.append(["Debt", f"Profit covers interest only {x['ic']:.1f}x"])
    if x.get("cc") is None:
        w.append(["Data", "Cash flow history missing"])
    elif x["cc"] < .7:
        w.append(["Earnings quality", f"Only {x['cc'] * 100:.0f}% of profit turned into cash over 4 years"])
    if len(x.get("rf") or []) >= 3:
        w.append(["Accounting", "Three or more accounting warnings: " + "; ".join(x["rf"])])
    if (x.get("recgap") or 0) > .30:
        w.append(["Earnings quality", "Unpaid customer bills are growing much faster than sales"])
    return w


def pctl(rows, key, hi=True):
    v = sorted(x[key] for x in rows if x.get(key) is not None)
    if len(v) < 5:
        return
    for x in rows:
        if x.get(key) is not None:
            p = (sum(1 for y in v if y < x[key]) + .5 * sum(1 for y in v if y == x[key])) / len(v) * 100
            x["_" + key] = p if hi else 100 - p


def score(rows):
    """0-100 against other companies of the same size group that also cleared the filters."""
    for x in rows:
        x["ey"] = 1 / x["fpe"] if (x.get("fpe") or 0) > 0 else 1 / x["pe"] if (x.get("pe") or 0) > 0 else None
        x["accel"] = min(x["ng3"], .6) if x.get("ng3") is not None else None
        x["qn"] = max(-1, min(x["qe"], 1)) if x.get("qe") is not None else None
        x["ret"] = x["roe"] if x["sec"] in FIN else x.get("roce", x["roe"])
    for k, hi in (("ret", 1), ("cc", 1), ("rg3", 1), ("accel", 1), ("qn", 1), ("ey", 1), ("m12", 1), ("d200", 1), ("nde", 0), ("vol", 0), ("fs", 1), ("ag3", 0), ("cxd", 0), ("indag", 0), ("rct", 1), ("nf", 0)):
        pctl(rows, k, bool(hi))
    T = {"Quality": ("_ret", "_cc", "_fs", "_nf"), "Capital cycle": ("_ag3", "_cxd", "_indag", "_rct"), "Growth": ("_rg3", "_accel", "_qn"), "Value": ("_ey",), "Momentum": ("_m12", "_d200"), "Safety": ("_nde", "_vol")}
    W = {"Quality": .25, "Capital cycle": .15, "Growth": .20, "Value": .20, "Momentum": .10, "Safety": .10}
    for x in rows:
        x["th"] = {k: round(stx.mean(v)) if (v := [x[f] for f in fs if x.get(f) is not None]) else None for k, fs in T.items()}
        x["score"] = round(sum((x["th"][k] if x["th"][k] is not None else 40) * w for k, w in W.items()), 1)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    watch = jload(ROOT / "_models" / "india_watch.json", {})
    sv = {s: k for k, v in watch["surveillance"].items() if k not in ("asof", "src") for s in v.split()}
    gv = watch["governance"]
    ideas = jload(ROOT / "_models" / "india_ideas.json", []) or []
    extra = {s for g in ideas for s in g["s"] if s} | set((jload(ROOT / "_models" / "india_seeds.json", {}) or {}).get("s", []))
    fund = jload(OUT / "fund.json", {}) or {}
    old = not fund.get("asof") or fund.get("v") != 4 or (NOW.date() - dt.date.fromisoformat(fund["asof"])).days >= 6
    if old or os.environ.get("INDIA_FORCE") == "1" or extra - set(fund.get("tried2") or []):
        have = {} if old else fund.get("co") or {}
        uni = universe(extra)
        if len(uni) < 1000:
            sys.exit(f"india: only {len(uni)} companies from the screener")
        co, miss, t0, names, tv = {}, 0, time.time(), list(uni), {}
        for k in range(0, len(names), 150):
            d = yf.download([sym(t) for t in names[k:k + 150]], period="3mo", interval="1d", auto_adjust=False, group_by="ticker", threads=True, progress=False)
            for s in d.columns.get_level_values(0).unique():
                q = d[s].dropna(subset=["Close"])
                if len(q):
                    tv[s.replace(".NS", "")] = float((q["Close"] * q["Volume"]).median() / CR)
        thin = {t: [u["n"], round(u["mc"] / CR), k + 1, r(tv.get(t), 2)] for k, (t, u) in enumerate(uni.items()) if (tv.get(t) or 0) < TV_READ}
        print("universe", len(uni), "too thin", len(thin), "no price", sum(t not in tv for t in uni), "secs", round(time.time() - t0))
        for k, (t, u) in enumerate(uni.items()):
            if t in thin:
                continue
            if time.time() - t0 > 3300:
                print("time limit at", k)
                break
            try:
                f = {a: b for a, b in have[t].items() if a not in ("n", "mc", "rk")} if have.get(t, {}).get("sec") else fundamentals(t)
            except Exception as e:
                f = None
                print(t, str(e)[:80])
            miss += f is None
            co[t] = {**u, "rk": k + 1, **(f or {})}
            time.sleep(0 if t in have else .15)
        if len(co) < 300 or miss > len(co) * .3:
            sys.exit(f"india: {miss} of {len(co)} without data, keeping the old file")
        fund = {"v": 4, "asof": NOW.date().isoformat() if old or not fund.get("asof") else fund["asof"], "tried2": sorted(extra), "co": co, "thin": thin}
        jdump(OUT / "fund.json", fund)
        print("fundamentals", len(co), "missing", miss, "secs", round(time.time() - t0))
    co = fund["co"]
    names = list(co)
    px = {}
    for k in range(0, len(names), 150):
        d = yf.download([sym(t) for t in names[k:k + 150]] + (["^NSEI"] if k == 0 else []), period="13mo", interval="1d", auto_adjust=False, group_by="ticker", threads=True, progress=False)
        for s in d.columns.get_level_values(0).unique():
            q = d[s].dropna(subset=["Close"])
            if len(q) > 30:
                px[s.replace(".NS", "")] = q
    ist = NOW + dt.timedelta(hours=5, minutes=30)
    if (ist.hour, ist.minute) < (15, 50):                          # session still open: use finished days only
        px = {t: q[[x.date() < ist.date() for x in q.index]] for t, q in px.items()}
    nif = px["^NSEI"]["Close"]
    last = stx.mode([q.index[-1] for t, q in px.items() if t != "^NSEI" and len(q)])   # the day most stocks have; Yahoo can post the index a day late
    asof, nday = str(last.date()), str(min(nif.index[-1], last).date())
    nif = nif[nif.index <= last]
    px = {t: q[q.index <= last] for t, q in px.items()}
    px = {t: q for t, q in px.items() if len(q)}
    grp = {}
    for x in co.values():
        if x.get("ag3") is not None:
            grp.setdefault(x.get("ind"), []).append(x["ag3"])
    rows = []
    for t, x in co.items():
        q = px.get(t)
        x = {"t": t, **x, "b": "L" if x["rk"] <= 100 else "M" if x["rk"] <= 250 else "S"}
        if q is not None and len(q):
            c = q["Close"]
            x["px"] = r(c.iloc[-1], 2)
            x["pd"] = str(q.index[-1].date())
            x["d1"] = r(c.iloc[-1] / c.iloc[-2] - 1) if len(c) > 1 else None
            for k, n in (("m1", 21), ("m6", 126), ("m12", 245)):
                x[k] = r(c.iloc[-1] / c.iloc[-1 - n] - 1) if len(c) > n else None
            x["d200"] = r(c.iloc[-1] / c.iloc[-200:].mean() - 1) if len(c) >= 200 else None
            x["hi"] = r(c.iloc[-1] / q["High"].iloc[-250:].max() - 1)
            x["tv"] = r((c * q["Volume"]).iloc[-60:].median() / CR, 1)
            x["vol"] = r(c.pct_change().iloc[-120:].std() * 252 ** .5, 3)
        x["rf"] = flags(x)
        x["nf"] = len(x["rf"])
        if len(grp.get(x.get("ind"), [])) >= 4:
            x["indag"] = r(stx.median(grp[x["ind"]]))
        h = [v for v in x.get("rch") or [] if v is not None]
        x["rct"] = r(h[0] - stx.mean(h[1:]), 3) if len(h) >= 3 else None
        x["why"] = gates(t, x, sv, gv, watch.get("hold") or {})
        rows.append(x)
    picks = {}
    for b in "LMS":
        ok = [x for x in rows if x["b"] == b and not x["why"] and x.get("px")]
        score(ok)
        ok.sort(key=lambda x: -x["score"])
        n, sel = {}, []
        for x in ok:
            if n.get(x["sec"], 0) < SECTOR_MAX and len(sel) < N_PICK:
                sel.append(x)
                n[x["sec"]] = n.get(x["sec"], 0) + 1
        for x in sel:
            c = px[x["t"]]["Close"].iloc[-250:]
            x["sp"] = [r(v, 1) for v in c.iloc[::5]] + [x["px"]]
            x["gc"] = watch["checked"].get(x["t"])
        picks[b] = [x["t"] for x in sel]
    # frozen monthly lists, scored later against the Nifty 50; a list starts only once every name in it has been checked
    lists = jload(OUT / "lists.json", []) or []
    ready = all(watch["checked"].get(t) for b in picks.values() for t in b)
    if ready and nday == asof and (not lists or lists[-1]["d"][:7] != asof[:7]):
        P = {x["t"]: x["px"] for x in rows if x.get("px")}
        lists.append({"d": asof, "nifty": r(nif.iloc[-1], 2), "p": {b: {t: P[t] for t in v} for b, v in picks.items()}})
        jdump(OUT / "lists.json", lists)
    rec = []
    for l in lists:
        z = {"d": l["d"], "nifty": r(nif.iloc[-1] / l["nifty"] - 1)}
        for b, v in l["p"].items():
            e = []
            for t in v:
                s = px.get(t)
                s = s["Close"][s.index >= pd.Timestamp(l["d"])] if s is not None else []
                if len(s):                                            # both ends from today's download, so splits cannot distort it
                    e.append(s.iloc[-1] / s.iloc[0] - 1)
            z[b] = r(sum(e) / len(e)) if e else None
        rec.append(z)
    keep = "t n mc rk b sec ind px pd d1 m1 m6 m12 d200 hi tv pe fpe pb roe roce roa opm dy ins de nde ic cc rg3 ng3 fcf fy cur ni qe qr ag3 indag cxd rch iss ms fs accr tx gw cwip rf tgt na why th score sp gc".split()
    P = {t for v in picks.values() for t in v}
    out = [{k: (x[k] if k != "mc" else round(x["mc"] / CR)) for k in keep if x.get(k) not in (None, []) and (k not in ("ni", "sp", "tgt", "na", "ins", "fy", "rch", "iss", "accr", "tx", "gw", "cwip", "ms", "fs", "indag", "cxd", "ag3") or x["t"] in P or not x["why"])} for x in rows]
    out += [{"t": t, "n": n, "mc": m, "rk": k, "b": "L" if k <= 100 else "M" if k <= 250 else "S", "why": [["Liquidity", f"Trades only ₹{v:.1f} crore a day" if v is not None else "No recent trading data"]]} for t, (n, m, k, v) in (fund.get("thin") or {}).items()]
    cnt = {}
    for x in out:
        for a in {w[0] for w in x.get("why") or []}:
            cnt[a] = cnt.get(a, 0) + 1
    jdump(OUT / "india.json", {"updated": NOW.strftime("%Y-%m-%dT%H:%MZ"), "asof": asof, "fund": fund["asof"], "nifty": {"d": nday, "px": r(nif.iloc[-1], 1), "d1": r(nif.iloc[-1] / nif.iloc[-2] - 1), "m6": r(nif.iloc[-1] / nif.iloc[-127] - 1), "d200": r(nif.iloc[-1] / nif.iloc[-200:].mean() - 1)},
                                "surv": {"asof": watch["surveillance"]["asof"], "src": watch["surveillance"]["src"]}, "gov": gv, "picks": picks, "clear": {b: sum(1 for x in rows if x["b"] == b and not x["why"]) for b in "LMS"},
                                "cut": cnt, "rec": rec, "ideas": ideas, "rows": out})
    print("india", asof, "rows", len(out), "read", len(rows), "clear", {b: sum(1 for x in rows if x["b"] == b and not x["why"]) for b in "LMS"}, "cut", cnt)
    by = {x["t"]: x for x in rows}
    for b, v in picks.items():
        for t in v:
            x = by[t]
            print("PICK", b, t, "|", x["n"], "|", x["sec"], "/", x["ind"], x["score"], x["th"], {k: x.get(k) for k in ("pe", "fpe", "roe", "roce", "de", "nde", "ic", "cc", "rg3", "ng3", "m12", "ins", "px")}, "" if x["gc"] else "UNCHECKED")
        more = [x["t"] for x in sorted((x for x in rows if x["b"] == b and not x["why"] and x["t"] not in v), key=lambda x: -x.get("score", 0))[:14]]
        print("NEXT", b, more)


if __name__ == "__main__":
    main()
