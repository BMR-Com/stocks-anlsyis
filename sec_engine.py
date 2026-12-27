"""SEC filings + fundamentals engine for the Financials tab.

Universe: AI-sector names (curated list below), every US-listed company above $100bn market cap, and the US-listed names
on the 2027 Irrational Ideas list.
Writes, per ticker, into data/sec/:
    fin/<T>.json      ~10 years of annual and ~11 years of quarterly financials from SEC XBRL (companyfacts),
                      with Yahoo Finance filling companies or lines that SEC XBRL does not carry
    filings/<T>.json  10-K, 10-Q, 8-K, 20-F, 6-K, proxy, 13D/G and insider filings (10 years; insider forms 1 year)
    yf/<T>.json       Yahoo extras: valuation, analyst targets, earnings surprises, short-interest snapshot
    universe.json     the company list;  summary.json  one row per company for the screener table
Monitoring log goes to logs/sec/ (committed, not shown on the site).

Runs in GitHub Actions (weekdays after the close). Incremental: submissions are checked every run, companyfacts is only re-downloaded
when a new periodic filing / earnings 8-K appears (or the copy is a week old).
"""
import datetime as dt
import gzip
import json
import math
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "sec"
LOG_DIR = ROOT / "logs" / "sec"
for d in (OUT, OUT / "fin", OUT / "filings", OUT / "yf", LOG_DIR):
    d.mkdir(parents=True, exist_ok=True)

TODAY = dt.date.today()
NOW = dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
CONTACT = os.environ.get("SEC_CONTACT", "").strip()
# SEC's own example format: "Company Name contact@domain"
UA = f"BMR-Com Research {CONTACT}" if CONTACT else "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)"
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})
LOG = {"run": NOW, "ua_has_contact": bool(CONTACT), "contact_looks_like_email": bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", CONTACT)),
       "steps": [], "errors": []}
FORCE_ALL = os.environ.get("SEC_FORCE", "") == "1"
MCAP_MIN = 100e9

# ---------------------------------------------------------------- universe
AI = """NVDA AMD AVGO TSM ASML MU INTC QCOM ARM MRVL AMAT LRCX KLAC SNPS CDNS TXN ADI MCHP ON NXPI MPWR TER ENTG GFS AMKR
COHR LITE CIEN CRDO ALAB SMCI DELL HPE HPQ ANET CSCO VRT ETN GEV CEG VST TLN NRG OKLO SMR MSFT GOOGL AMZN META AAPL ORCL
IBM CRM NOW PLTR SNOW MDB DDOG NET CRWD PANW ZS FTNT ADBE INTU WDAY AI PATH SOUN BBAI TEM APP TSLA CRWV NBIS IREN WULF
CORZ CIFR APLD WDC STX PSTG NTAP SNDK EQIX DLR IONQ RGTI QBTS ACN""".split()
# large-cap seed: checked against live market cap every week; the Yahoo screener adds anything new above $100bn
SEED = """AAPL MSFT NVDA GOOGL AMZN META AVGO TSLA BRK-B LLY JPM V WMT ORCL MA XOM UNH COST NFLX HD PG JNJ ABBV BAC KO CRM
PLTR CVX TMUS AMD CSCO WFC MRK IBM ABT PM GE MS AXP LIN MCD NOW GS DIS PEP ISRG INTU RTX T CAT UBER TXN QCOM VZ BKNG ADBE
AMGN SCHW BLK SPGI C BSX ANET TJX PGR AMAT SYK NEE HON LOW DHR UNP GILD ETN BX COF PFE BA KKR APH DE MU LRCX ADP KLAC
CMCSA PANW MDT ADI CRWD SBUX VRTX MMC LMT INTC CB PLD ICE CME APP SO MO WELL GEV HOOD NEM SHW MCK TT AMT CEG DASH ABNB
COIN MSTR ORLY HCA CVS MDLZ BMY ELV DUK UPS MCO NKE CI CTAS PH WM AJG ZTS EQIX TDG RCL MAR CDNS SNPS MMM ECL ITW APO FI
PYPL SPOT SHOP ARM TSM ASML SAP NVO AZN TM BABA SHEL HSBC RY NVS TD SONY UL MUFG HDB BHP RIO TTE PDD SNY BUD BTI GSK
IBN ENB SAN BCS UBS BN CNI CP MELI SE NU TRI DELL NET MRVL VRT SNOW ADI KMI WMB EOG COP OXY PSX SLB FCX SCCO GD NOC
HWM AON CL KMB KDP MNST TGT""".split()

# US-listed names on the 2027 Irrational Ideas list (data/ideas/list.json) are covered whatever their size
try:
    _L = [r for r in json.load(open(ROOT / "data" / "ideas" / "list.json", encoding="utf-8"))["rows"] if r.get("us")]
except Exception:
    _L = []
IDEAS = [r["t"] for r in _L]
_NOT_AI = {"Biotech", "REIT", "Cyber", "Mining/materials", "Wireless equipment", "Telco", "Aerospace"}
AI += [r["t"] for r in _L if r.get("p") not in _NOT_AI and r["t"] not in AI]

SEC_TICKER_FIX = {"BRK-B": "BRK-B"}


def log_step(name, **kw):
    kw["step"] = name
    LOG["steps"].append(kw)
    print(json.dumps(kw)[:400], flush=True)


_last = [0.0]


def sec_get(url, tries=3):
    """SEC fair-access: max 10 requests/s -> we stay near 6/s."""
    for i in range(tries):
        wait = 0.17 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = S.get(url, timeout=60)
        except Exception as e:  # network blip
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)
            continue
        if r.status_code == 200:
            return r
        if r.status_code == 404:
            return None
        if r.status_code == 403 and "sec_403" not in LOG:
            txt = re.sub(r"<[^>]+>", " ", r.text)
            if CONTACT:
                txt = txt.replace(CONTACT, "[contact]")  # never write the contact into the public log
            LOG["sec_403"] = re.sub(r"\s+", " ", txt)[:400]
        if r.status_code in (403, 429) and i < tries - 1:
            time.sleep(10 * (i + 1))
            continue
        r.raise_for_status()
    return None


def jload(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return default


def clean(o):
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        return round(o, 6) if abs(o) < 1e6 else round(o)
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def jdump(p, obj):
    txt = json.dumps(clean(obj), separators=(",", ":"), ensure_ascii=False)
    try:
        if Path(p).read_text() == txt:
            return False
    except Exception:
        pass
    Path(p).write_text(txt)
    return True


def yf_market_caps(tickers):
    """Market caps from Yahoo (fast_info), plus the Yahoo screener for every US listing above $100bn."""
    caps, meta = {}, {}
    try:
        import yfinance as yf
    except Exception as e:
        LOG["errors"].append(f"yfinance import: {e}")
        return caps, meta
    try:
        from yfinance import EquityQuery
        q = EquityQuery("and", [EquityQuery("gt", ["intradaymarketcap", MCAP_MIN]), EquityQuery("eq", ["region", "us"])])
        for off in (0, 250):
            res = yf.screen(q, offset=off, size=250, sortField="intradaymarketcap", sortAsc=False)
            quotes = (res or {}).get("quotes", [])
            for qd in quotes:
                s = qd.get("symbol")
                if not s or "." in s and not s.startswith("BRK"):
                    continue
                s = s.replace(".", "-")
                if "-" in s and s not in AI + SEED:
                    continue  # preferred shares and second share classes (WFC-PC, BRK-A)
                if qd.get("quoteType", "EQUITY") != "EQUITY":
                    continue
                if qd.get("exchange") not in ("NMS", "NGM", "NCM", "NYQ", "ASE", "PCX", "BTS", "NAS", "NYS"):
                    continue  # US exchange listings only (no OTC ADRs)
                caps[s] = qd.get("marketCap")
                meta[s] = {"n": qd.get("longName") or qd.get("shortName"), "ex": qd.get("fullExchangeName") or qd.get("exchange")}
            if len(quotes) < 250:
                break
        log_step("yahoo_screen", found=len(caps))
    except Exception as e:
        LOG["errors"].append(f"yahoo screen: {e}")
    for t in tickers:
        if t in caps and caps[t]:
            continue
        try:
            fi = yf.Ticker(t).fast_info
            mc = fi.get("marketCap") if hasattr(fi, "get") else fi.market_cap
            if mc:
                caps[t] = float(mc)
        except Exception:
            pass
        time.sleep(0.15)
    return caps, meta


def build_universe(sec_map):
    prev = {u["t"]: u for u in jload(OUT / "universe.json", {}).get("companies", [])} if (OUT / "universe.json").exists() else {}
    weekly = FORCE_ALL or not prev or TODAY.weekday() == 0 or os.environ.get("SEC_UNIVERSE") == "1"
    if not weekly:
        log_step("universe", kept=len(prev), refreshed=False)
        return list(prev.values())
    cand = list(dict.fromkeys(AI + SEED + IDEAS + [t for t in prev if not ("-" in t and t not in AI + SEED)]))
    caps, meta = yf_market_caps(cand)
    if len(caps) < 30:  # Yahoo down: keep last week's list
        LOG["errors"].append(f"market caps only for {len(caps)} names; universe kept as is")
        return list(prev.values()) or [{"t": t, "ai": t in AI, "mcap": None} for t in dict.fromkeys(AI + SEED)]
    out = []
    for t in dict.fromkeys(cand + list(caps)):
        mc = caps.get(t)
        is_ai = t in AI
        was = t in prev
        if t in ("GOOG", "BRK-A"):
            continue  # same company as GOOGL / BRK-B
        if not (is_ai or t in IDEAS or (mc and mc >= MCAP_MIN) or (was and mc and mc >= 0.9 * MCAP_MIN)):
            continue
        cik = sec_map.get(t, {}).get("cik")
        if not cik:
            LOG["errors"].append(f"{t}: no SEC CIK (not an SEC filer?)")
        out.append({"t": t, "ai": is_ai, "mcap": mc, "cik": cik,
                    "n": sec_map.get(t, {}).get("n") or (meta.get(t) or {}).get("n") or (prev.get(t) or {}).get("n"),
                    "ex": sec_map.get(t, {}).get("ex") or (meta.get(t) or {}).get("ex")})
    out.sort(key=lambda u: -(u.get("mcap") or 0))
    # one line per company: GOOGL not GOOG, BRK-B not BRK-A
    pref = set(AI + SEED + IDEAS)
    seen, ded = {}, []
    for u in sorted(out, key=lambda u: (u["t"] not in pref, -(u.get("mcap") or 0))):
        k = u.get("cik") or re.sub(r"[^A-Z]", "", re.sub(r"\b(CLASS|CL|SERIES) [A-C]\b", "", (u.get("n") or u["t"]).upper()))
        if k in seen:
            continue
        seen[k] = 1
        ded.append(u)
    out = sorted(ded, key=lambda u: -(u.get("mcap") or 0))
    log_step("universe", companies=len(out), ai=sum(u["ai"] for u in out), large=sum(1 for u in out if (u.get("mcap") or 0) >= MCAP_MIN))
    return out


def sec_ticker_map():
    cached = jload(OUT / "_sec_tickers.json")
    r = None
    try:
        r = sec_get("https://www.sec.gov/files/company_tickers_exchange.json")
    except Exception as e:
        LOG["errors"].append(f"company_tickers_exchange: {e}")
    if r is None:
        log_step("sec_tickers", ok=False, cached=bool(cached))
        LOG["sec_reachable"] = False
        return cached or {}
    LOG["sec_reachable"] = True
    j = r.json()
    f = j["fields"]
    m = {}
    for row in j["data"]:
        d = dict(zip(f, row))
        t = str(d["ticker"]).upper().replace(".", "-")
        if t not in m:
            m[t] = {"cik": int(d["cik"]), "n": d["name"], "ex": d.get("exchange")}
    jdump(OUT / "_sec_tickers.json", m)
    log_step("sec_tickers", ok=True, n=len(m))
    return m


# ---------------------------------------------------------------- XBRL -> statements
G, I = "us-gaap", "ifrs-full"
# key: (label, kind, [gaap concepts], [ifrs concepts])   kind: flow | inst | ps (per share) | sh (weighted shares)
METRICS = {
    "rev": ("Revenue", "flow", ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                                 "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet", "RevenuesNetOfInterestExpense",
                                 "RevenueFromContractWithCustomerProductAndService"], ["Revenue", "RevenueFromContractsWithCustomers"]),
    "cogs": ("Cost of revenue", "flow", ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices",
                                         "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"], ["CostOfSales"]),
    "gp": ("Gross profit", "flow", ["GrossProfit"], ["GrossProfit"]),
    "rnd": ("Research & development", "flow", ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
            ["ResearchAndDevelopmentExpense"]),
    "sga": ("Selling, general & admin", "flow", ["SellingGeneralAndAdministrativeExpense"], ["SellingGeneralAndAdministrativeExpense"]),
    "sm": ("Sales & marketing", "flow", ["SellingAndMarketingExpense", "MarketingAndAdvertisingExpense"], ["SellingExpense", "DistributionCosts"]),
    "ga": ("General & admin", "flow", ["GeneralAndAdministrativeExpense"], ["AdministrativeExpense", "GeneralAndAdministrativeExpense"]),
    "opex": ("Operating expenses", "flow", ["OperatingExpenses"], []),
    "opi": ("Operating income", "flow", ["OperatingIncomeLoss"], ["ProfitLossFromOperatingActivities"]),
    "intexp": ("Interest expense", "flow", ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"], ["FinanceCosts"]),
    "pti": ("Pretax income", "flow", ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                                      "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
            ["ProfitLossBeforeTax"]),
    "tax": ("Income tax", "flow", ["IncomeTaxExpenseBenefit"], ["IncomeTaxExpenseContinuingOperations"]),
    "ni": ("Net income", "flow", ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
           ["ProfitLossAttributableToOwnersOfParent", "ProfitLoss"]),
    "eps": ("EPS basic", "ps", ["EarningsPerShareBasic", "EarningsPerShareBasicAndDiluted"], ["BasicEarningsLossPerShare"]),
    "epsd": ("EPS diluted", "ps", ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"], ["DilutedEarningsLossPerShare"]),
    "shd": ("Diluted shares", "sh", ["WeightedAverageNumberOfDilutedSharesOutstanding"], ["AdjustedWeightedAverageShares"]),
    "da": ("Depreciation & amortization", "flow", ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
                                                   "DepreciationAndAmortization", "Depreciation"],
           ["DepreciationAndAmortisationExpense", "DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss"]),
    "sbc": ("Stock-based comp", "flow", ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"], ["AdjustmentsForSharebasedPayments"]),
    "ocf": ("Operating cash flow", "flow", ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
            ["CashFlowsFromUsedInOperatingActivities"]),
    "capex": ("Capital expenditure", "flow", ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
                                              "PaymentsForCapitalImprovements"],
              ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "PurchaseOfPropertyPlantAndEquipment"]),
    "acq": ("Acquisitions", "flow", ["PaymentsToAcquireBusinessesNetOfCashAcquired"],
            ["CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities"]),
    "icf": ("Investing cash flow", "flow", ["NetCashProvidedByUsedInInvestingActivities", "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations"],
            ["CashFlowsFromUsedInInvestingActivities"]),
    "bb": ("Share buybacks", "flow", ["PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity"], ["PaymentsToAcquireOrRedeemEntitysShares"]),
    "div": ("Dividends paid", "flow", ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
            ["DividendsPaidClassifiedAsFinancingActivities", "DividendsPaid"]),
    "debtiss": ("Debt issued", "flow", ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt"], ["ProceedsFromNoncurrentBorrowings"]),
    "debtrep": ("Debt repaid", "flow", ["RepaymentsOfLongTermDebt", "RepaymentsOfDebt"], ["RepaymentsOfNoncurrentBorrowings"]),
    "fcf_fin": ("Financing cash flow", "flow", ["NetCashProvidedByUsedInFinancingActivities", "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations"],
                ["CashFlowsFromUsedInFinancingActivities"]),
    "dps": ("Dividend per share", "ps", ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"],
            ["DividendsRecognisedAsDistributionsToOwnersOfParentRelatingToCurrentYearPerShare"]),
    "cash": ("Cash & equivalents", "inst", ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"],
             ["CashAndCashEquivalents"]),
    "sti": ("Short-term investments", "inst", ["ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
            ["CurrentInvestments", "ShorttermDepositsNotClassifiedAsCashEquivalents"]),
    "recv": ("Receivables", "inst", ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"], ["TradeAndOtherCurrentReceivables", "CurrentTradeReceivables"]),
    "inv": ("Inventory", "inst", ["InventoryNet"], ["Inventories"]),
    "ca": ("Current assets", "inst", ["AssetsCurrent"], ["CurrentAssets"]),
    "ppe": ("Property, plant & equipment", "inst", ["PropertyPlantAndEquipmentNet"], ["PropertyPlantAndEquipment"]),
    "gw": ("Goodwill", "inst", ["Goodwill"], ["Goodwill"]),
    "ta": ("Total assets", "inst", ["Assets"], ["Assets"]),
    "cl": ("Current liabilities", "inst", ["LiabilitiesCurrent"], ["CurrentLiabilities"]),
    "std": ("Short-term debt", "inst", ["DebtCurrent", "LongTermDebtCurrent", "ShortTermBorrowings", "CommercialPaper"],
            ["CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", "ShorttermBorrowings", "CurrentPortionOfLongtermBorrowings"]),
    "ltd": ("Long-term debt", "inst", ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"],
            ["NoncurrentPortionOfNoncurrentBorrowings", "LongtermBorrowings"]),
    "tl": ("Total liabilities", "inst", ["Liabilities"], ["Liabilities"]),
    "eq": ("Shareholders' equity", "inst", ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
           ["EquityAttributableToOwnersOfParent", "Equity"]),
    "so": ("Shares outstanding", "inst", ["CommonStockSharesOutstanding"], []),
    "re": ("Retained earnings", "inst", ["RetainedEarningsAccumulatedDeficit"], ["RetainedEarnings"]),
    "defrev": ("Deferred revenue", "inst", ["ContractWithCustomerLiabilityCurrent", "DeferredRevenueCurrent"], ["CurrentContractLiabilities"]),
    "gwimp": ("Goodwill impairment", "flow", ["GoodwillImpairmentLoss"], ["ImpairmentLossRecognisedInProfitOrLossGoodwill"]),
    "intpaid": ("Interest paid", "flow", ["InterestPaidNet", "InterestPaid"], ["InterestPaidClassifiedAsOperatingActivities"]),
}
FIN_VERSION = 3  # bump when METRICS change so every company's companyfacts is rebuilt once
MAX_OF = {"rev"}  # take the largest candidate (total revenue) when concepts disagree


def d8(s):
    return dt.date(int(s[:4]), int(s[5:7]), int(s[8:10]))


def concept_facts(facts, tax, name, kind):
    node = facts.get(tax, {}).get(name)
    if not node:
        return None, None
    units = node.get("units", {})
    if kind in ("ps",):
        cands = [u for u in units if "/" in u]
    elif kind in ("sh",) or name == "CommonStockSharesOutstanding":
        cands = [u for u in units if u == "shares"]
    else:
        cands = [u for u in units if "/" not in u and u not in ("shares", "pure")]
    if not cands:
        return None, None
    unit = max(cands, key=lambda u: len(units[u]))
    rows = [r for r in units[unit] if r.get("form", "").split("/")[0] in ("10-K", "10-Q", "20-F", "40-F", "10-KT", "6-K", "8-K")]
    return rows, unit


def dedupe(rows, instant=False):
    best = {}
    for r in rows:
        key = r["end"] if instant else (r.get("start"), r["end"])
        if not instant and not r.get("start"):
            continue
        if key not in best or r.get("filed", "") > best[key].get("filed", ""):
            best[key] = r
    return best


def flow_periods(rows, additive=True):
    """Return ({annual_end: val}, {quarter_end: val}) from duration facts. Quarters come from 3-month facts
    and, for additive items, from differences of year-to-date facts (Q4 = full year - 9 months)."""
    best = dedupe(rows)
    annual, direct, derived, groups = {}, {}, {}, {}
    for (s, e), r in best.items():
        sd, ed = d8(s), d8(e)
        dur = (ed - sd).days
        v = r["val"]
        # a full year counts only from annual reports (fiscal period FY): some filers (e.g. Amazon) also put
        # trailing-twelve-month figures in their 10-Qs, which would otherwise show up as extra "years"
        form = (r.get("form") or "").split("/")[0]
        if 340 <= dur <= 390 and (r.get("fp") == "FY" or form in ("10-K", "20-F", "40-F", "10-KT")):
            annual[ed] = v
        if 75 <= dur <= 105:
            direct[ed] = v
        if additive and 75 <= dur <= 390:
            groups.setdefault(sd, []).append((ed, v))
    if additive:
        for sd, lst in groups.items():
            lst.sort()
            prev = None
            for ed, v in lst:
                if prev is not None:
                    gap = (ed - prev[0]).days
                    if 75 <= gap <= 105 and ed not in direct:
                        derived[ed] = v - prev[1]
                prev = (ed, v)
    q = dict(derived)
    q.update(direct)
    return annual, q, set(derived) - set(direct)


def near(dmap, d, tol=12):
    if d in dmap:
        return dmap[d]
    for k, v in dmap.items():
        if abs((k - d).days) <= tol:
            return v
    return None


def fiscal_label(end, fye_month):
    m, y = end.month, end.year
    if end.day <= 7:  # 52/53-week years ending in the first days of a month belong to the prior month
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    q = ((m - fye_month - 1) % 12) // 3 + 1
    fy = y + (1 if m > fye_month else 0)
    return fy, q


def build_fin(t, cf, fye):
    facts = cf.get("facts", {})
    gaap_n = len(facts.get(G, {}))
    ifrs_n = len(facts.get(I, {}))
    tax = G if gaap_n >= ifrs_n else I
    fye_month = int(fye[:2]) if fye and fye[:2].isdigit() and 1 <= int(fye[:2]) <= 12 else 12
    series, used, currency, derived_q = {}, {}, None, {}
    unit_n = {}  # reporting currency = the unit most facts use (a few filers add USD convenience translations)
    for key, (label, kind, gaap, ifrs) in METRICS.items():
        cands = gaap if tax == G else ifrs
        per = []
        for c in cands:
            rows, unit = concept_facts(facts, tax, c, kind)
            if not rows:
                continue
            if kind == "inst":
                best = dedupe(rows, instant=True)
                a = {d8(e): r["val"] for e, r in best.items()}
                per.append((c, a, a, set(), unit))
            else:
                a, q, der = flow_periods(rows, additive=(kind == "flow"))
                per.append((c, a, q, der, unit))
        if not per:
            continue
        # most recently reported concept first, then the rest fill older gaps
        per.sort(key=lambda p: max(list(p[1]) + list(p[2]) or [dt.date(1900, 1, 1)]), reverse=True)
        if kind not in ("ps", "sh"):
            for pp in per:
                unit_n[pp[4]] = unit_n.get(pp[4], 0) + len(pp[1]) + len(pp[2])
        series[key] = per
        used[key] = f"{tax}:{per[0][0]}"
    if "rev" not in series and "ni" not in series:
        return None
    currency = max(unit_n, key=unit_n.get) if unit_n else None
    # anchor periods: annual ends from net income / revenue / OCF; quarter ends likewise
    def anchor(idx):
        ends = []
        for k in ("ni", "rev", "ocf", "opi"):
            for p in series.get(k, []):
                ends += list(p[idx])
        ends = sorted(set(ends))
        out = []
        for e in ends:
            if out and (e - out[-1]).days <= 20:
                out[-1] = e
            else:
                out.append(e)
        return out
    cut_a = TODAY - dt.timedelta(days=int(365.25 * 11) + 30)
    cut_q = TODAY - dt.timedelta(days=int(365.25 * 11) + 30)
    a_ends = [e for e in anchor(1) if e >= cut_a]
    q_ends = [e for e in anchor(2) if e >= cut_q]

    def pick(key, ends, idx):
        per = series.get(key)
        out, der = [], []
        for e in ends:
            vals = []
            for p in per or []:
                v = near(p[idx], e)
                if v is not None:
                    vals.append((v, p))
            if not vals:
                out.append(None); der.append(0); continue
            if key in MAX_OF:
                v, p = max(vals, key=lambda x: x[0])
            else:
                v, p = vals[0]
            out.append(v)
            der.append(1 if idx == 2 and any(abs((d - e).days) <= 12 for d in p[3]) else 0)
        return out, der

    A, Q, QD = {}, {}, {}
    for key in METRICS:
        if key not in series:
            continue
        A[key], _ = pick(key, a_ends, 1)
        Q[key], QD[key] = pick(key, q_ends, 2)

    def fill(M, ends, annual):
        n = len(ends)
        g = lambda k: M.get(k) or [None] * n
        if "gp" not in M or all(v is None for v in M["gp"]):
            M["gp"] = [r - c if r is not None and c is not None else None for r, c in zip(g("rev"), g("cogs"))]
        else:
            M["gp"] = [gp if gp is not None else (r - c if r is not None and c is not None else None) for gp, r, c in zip(g("gp"), g("rev"), g("cogs"))]
        M["sga"] = [s if s is not None else (a + b if a is not None and b is not None else None) for s, a, b in zip(g("sga"), g("sm"), g("ga"))]
        # per-share and weighted-share gaps in derived quarters (Q4): approximate from net income and the year's share count
        if not annual and M.get("shd"):
            amap = {ae: v for ae, v in zip(a_ends, A.get("shd") or []) if v}
            M["shd"] = [v if v is not None else near(amap, e) for v, e in zip(M["shd"], ends)]
        if not annual:
            for i, e in enumerate(ends):
                if M.get("epsd") is not None and M["epsd"][i] is None and g("ni")[i] is not None:
                    sh = g("shd")[i]
                    if sh is None:
                        sh = near({ae: v for ae, v in zip(a_ends, A.get("shd") or []) if v}, e)
                    if sh:
                        M["epsd"][i] = round(g("ni")[i] / sh, 4)
        for k in list(M):
            if all(v is None for v in M[k]):
                del M[k]
        return M

    A = fill(A, a_ends, True)
    Q = fill(Q, q_ends, False)
    so_latest = None
    dei = facts.get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if dei:
        last = max(dei, key=lambda r: (r.get("end", ""), r.get("filed", "")))
        # multi-class companies tag one value per class on the same date: add them up
        same = [r for r in dei if r.get("end") == last.get("end") and r.get("accn") == last.get("accn")]
        so_latest = {"date": last["end"], "val": sum(r["val"] for r in same)}

    def periods(ends, q):
        out = []
        for e in ends:
            fy, fq = fiscal_label(e, fye_month)
            out.append({"end": e.isoformat(), "fy": fy, "fq": fq if q else None,
                        "label": f"Q{fq} FY{str(fy)[2:]}" if q else f"FY{fy}"})
        return out
    return {
        "t": t, "n": cf.get("entityName"), "cik": cf.get("cik"), "cur": currency or "USD", "fye": fye, "tax": tax,
        "src": "SEC XBRL (companyfacts)", "updated": NOW, "used": used, "so": so_latest,
        "annual": {"p": periods(a_ends, False), "m": A},
        "quarterly": {"p": periods(q_ends, True), "m": Q, "derived": {k: v for k, v in QD.items() if any(v) and k in Q}},
    }


# ---------------------------------------------------------------- Yahoo backup / extras
YF_ROWS = {
    "rev": ["Total Revenue", "Operating Revenue"], "cogs": ["Cost Of Revenue"], "gp": ["Gross Profit"], "rnd": ["Research And Development"],
    "sga": ["Selling General And Administration"], "opex": ["Operating Expense"], "opi": ["Operating Income"], "intexp": ["Interest Expense"],
    "pti": ["Pretax Income"], "tax": ["Tax Provision"], "ni": ["Net Income Common Stockholders", "Net Income"], "eps": ["Basic EPS"],
    "epsd": ["Diluted EPS"], "shd": ["Diluted Average Shares"], "da": ["Reconciled Depreciation", "Depreciation And Amortization"],
    "sbc": ["Stock Based Compensation"], "ocf": ["Operating Cash Flow"], "capex": ["Capital Expenditure"], "icf": ["Investing Cash Flow"],
    "bb": ["Repurchase Of Capital Stock"], "div": ["Cash Dividends Paid", "Common Stock Dividend Paid"], "fcf_fin": ["Financing Cash Flow"],
    "acq": ["Purchase Of Business"], "debtiss": ["Issuance Of Debt", "Long Term Debt Issuance"], "debtrep": ["Repayment Of Debt", "Long Term Debt Payments"],
    "cash": ["Cash And Cash Equivalents"], "sti": ["Other Short Term Investments"], "recv": ["Accounts Receivable", "Receivables"],
    "inv": ["Inventory"], "ca": ["Current Assets"], "ppe": ["Net PPE"], "gw": ["Goodwill"], "ta": ["Total Assets"], "cl": ["Current Liabilities"],
    "std": ["Current Debt", "Current Debt And Capital Lease Obligation"], "ltd": ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"],
    "tl": ["Total Liabilities Net Minority Interest"], "eq": ["Stockholders Equity", "Common Stock Equity"], "so": ["Ordinary Shares Number", "Share Issued"],
}
NEG = {"capex", "bb", "div", "acq", "debtrep"}  # Yahoo shows payments as negatives; SEC as positives


def yf_statements(tk):
    out = {}
    for freq, attrs in (("annual", ("income_stmt", "cashflow", "balance_sheet")),
                        ("quarterly", ("quarterly_income_stmt", "quarterly_cashflow", "quarterly_balance_sheet"))):
        cols, rows = {}, {}
        for a in attrs:
            try:
                df = getattr(tk, a)
            except Exception:
                df = None
            if df is None or df.empty:
                continue
            for key, names in YF_ROWS.items():
                if key in rows and rows[key]:
                    continue
                for nm in names:
                    if nm in df.index:
                        ser = df.loc[nm]
                        d = {}
                        for c, v in ser.items():
                            try:
                                fv = float(v)
                            except Exception:
                                continue
                            if math.isnan(fv):
                                continue
                            e = c.date() if hasattr(c, "date") else d8(str(c))
                            d[e] = -fv if key in NEG else fv
                        if d:
                            rows[key] = d
                            break
        out[freq] = rows
    return out


def merge_yahoo(fin, yfs, t):
    """Fill SEC gaps (or build the whole file for non-XBRL filers) from Yahoo statements."""
    filled = []
    if fin is None:
        fin = {"t": t, "n": None, "cur": None, "src": "Yahoo Finance statements (SEC XBRL not available)", "updated": NOW, "used": {},
               "annual": {"p": [], "m": {}}, "quarterly": {"p": [], "m": {}, "derived": {}}}
        for freq in ("annual", "quarterly"):
            ends = sorted(set(e for d in yfs.get(freq, {}).values() for e in d))
            fin[freq]["p"] = [{"end": e.isoformat(), "fy": e.year, "fq": None, "label": (f"FY{e.year}" if freq == "annual" else e.strftime("%b %Y"))} for e in ends]
            for k, d in yfs.get(freq, {}).items():
                fin[freq]["m"][k] = [d.get(e) for e in ends]
        fin["yahoo_only"] = True
        return fin, ["all"]
    # annual-only filers (20-F, 40-F): take Yahoo's recent quarters whole
    yq = yfs.get("quarterly", {})
    if not fin["quarterly"]["p"] and any(yq.values()):
        ends = sorted(set(e for d in yq.values() for e in d))
        fy_m = int(fin.get("fye", "1231")[:2]) if str(fin.get("fye") or "")[:2].isdigit() else 12
        P = []
        for e in ends:
            fy, fq = fiscal_label(e, fy_m)
            P.append({"end": e.isoformat(), "fy": fy, "fq": fq, "label": f"Q{fq} FY{str(fy)[2:]}"})
        fin["quarterly"] = {"p": P, "m": {k: [d.get(e) for e in ends] for k, d in yq.items()}, "derived": {}}
        fin["q_src"] = "Yahoo Finance (the company files annual reports only with SEC)"
        filled.append("quarterly:all")
    for freq in ("annual", "quarterly"):
        if freq == "quarterly" and fin.get("q_src"):
            continue
        P = fin[freq]["p"]
        ends = [d8(p["end"]) for p in P]
        M = fin[freq]["m"]
        for k, d in yfs.get(freq, {}).items():
            cur = M.get(k) or [None] * len(ends)
            recent = cur[-3:] if freq == "annual" else cur[-4:]
            if any(v is not None for v in recent):
                continue
            new = [c if c is not None else near(d, e, 15) for c, e in zip(cur, ends)]
            if any(v is not None for v in new) and new != cur:
                M[k] = new
                filled.append(f"{freq}:{k}")
    if filled:
        fin["yahoo_filled"] = filled
    return fin, filled


def yf_extras(tk, t):
    out = {"t": t, "updated": NOW}
    try:
        info = tk.info or {}
    except Exception as e:
        info = {}
        out["error"] = str(e)[:200]
    keep = ["longName", "sector", "industry", "country", "website", "fullTimeEmployees", "marketCap", "enterpriseValue", "currentPrice",
            "trailingPE", "forwardPE", "priceToSalesTrailing12Months", "priceToBook", "enterpriseToRevenue", "enterpriseToEbitda", "pegRatio",
            "trailingPegRatio", "beta", "dividendYield", "payoutRatio", "sharesOutstanding", "floatShares", "sharesShort", "sharesShortPriorMonth",
            "sharesShortPreviousMonthDate", "dateShortInterest", "shortPercentOfFloat", "sharesPercentSharesOut", "shortRatio", "heldPercentInsiders",
            "heldPercentInstitutions", "targetMeanPrice", "targetMedianPrice", "targetHighPrice", "targetLowPrice", "recommendationKey",
            "recommendationMean", "numberOfAnalystOpinions", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "financialCurrency", "currency",
            "earningsTimestamp", "earningsTimestampStart", "forwardEps", "trailingEps", "revenueGrowth", "earningsGrowth", "quoteType",
            "totalDebt", "totalCash", "ebitda", "totalRevenue", "operatingMargins", "grossMargins", "debtToEquity", "returnOnEquity",
            "bookValue", "impliedSharesOutstanding", "previousClose", "regularMarketPrice", "twoHundredDayAverage", "fiftyDayAverage"]
    out["info"] = {k: info.get(k) for k in keep if info.get(k) is not None}
    if info.get("longBusinessSummary"):
        out["info"]["summary"] = info["longBusinessSummary"][:900]
    for k in ("dateShortInterest", "sharesShortPreviousMonthDate", "earningsTimestamp", "earningsTimestampStart"):
        v = out["info"].get(k)
        if isinstance(v, (int, float)) and v > 1e8:
            out["info"][k] = dt.datetime.utcfromtimestamp(v).strftime("%Y-%m-%d")
    try:
        ed = tk.get_earnings_dates(limit=16)
        rows = []
        if ed is not None and not ed.empty:
            for idx, r in ed.iterrows():
                def f(col):
                    for c in r.index:
                        if c.lower().startswith(col):
                            try:
                                v = float(r[c])
                                return None if math.isnan(v) else v
                            except Exception:
                                return None
                    return None
                rows.append({"d": idx.strftime("%Y-%m-%d"), "est": f("eps estimate"), "act": f("reported eps"), "sur": f("surprise")})
        out["earnings"] = sorted(rows, key=lambda r: r["d"])
    except Exception as e:
        out["earnings_error"] = str(e)[:160]
    try:
        sp = tk.splits
        if sp is not None and len(sp):
            out["splits"] = [[d.strftime("%Y-%m-%d"), float(r)] for d, r in sp.items() if r and float(r) != 1.0]
    except Exception:
        pass
    try:
        rec = tk.recommendations
        if rec is not None and not rec.empty:
            out["recs"] = json.loads(rec.head(4).to_json(orient="records"))
    except Exception:
        pass
    # analyst consensus (revenue and EPS for this and next fiscal year) feeds the valuation layer's first-year growth
    for attr, key in (("revenue_estimate", "rev_est"), ("earnings_estimate", "eps_est")):
        try:
            df = getattr(tk, attr)
            if df is not None and not df.empty:
                out[key] = {str(i): {c: (None if v != v else float(v)) for c, v in r.items() if isinstance(v, (int, float))}
                            for i, r in df.iterrows()}
        except Exception:
            pass
    # short-interest snapshots accumulate into a history (FINRA history comes from short_engine.py)
    prev = jload(OUT / "yf" / f"{t}.json", {}) or {}
    hist = prev.get("si_hist", [])
    i = out["info"]
    if i.get("sharesShort") and i.get("dateShortInterest"):
        if not hist or hist[-1]["d"] != i["dateShortInterest"]:
            hist.append({"d": i["dateShortInterest"], "s": i["sharesShort"], "pf": i.get("shortPercentOfFloat"), "dtc": i.get("shortRatio")})
    out["si_hist"] = hist[-120:]
    return out


def apply_splits(fin, splits):
    """Put share counts and per-share figures on today's share basis. SEC values are as reported, and only the
    latest filing's comparatives are restated, so each period is checked: a pre-split value that sits about one
    split ratio away from the first post-split value is unadjusted and gets scaled."""
    if not fin or not splits:
        return fin
    for freq in ("annual", "quarterly"):
        B = fin.get(freq) or {}
        P, M = B.get("p") or [], B.get("m") or {}
        ends = [p["end"] for p in P]
        base = M.get("shd") or M.get("so")
        if not base:
            continue
        for d, f in sorted(splits):
            if f <= 0 or abs(math.log(f)) < 0.2:
                continue
            after = next((base[i] for i, e in enumerate(ends) if e >= d and base[i]), None)
            if not after:
                continue
            for i, e in enumerate(ends):
                if e >= d:
                    continue
                ref = (M.get("shd") or [None] * len(ends))[i] or (M.get("so") or [None] * len(ends))[i]
                if not ref:
                    continue
                if abs(math.log(ref * f / after)) < abs(math.log(ref / after)):
                    for k in ("shd", "so"):
                        if M.get(k) and M[k][i] is not None:
                            M[k][i] = M[k][i] * f
                    for k in ("eps", "epsd", "dps"):
                        if M.get(k) and M[k][i] is not None:
                            M[k][i] = M[k][i] / f
    fin["split_adjusted"] = True
    return fin


# ---------------------------------------------------------------- filings
ITEMS_8K = {
    "1.01": "Material agreement", "1.02": "Agreement ended", "1.03": "Bankruptcy", "1.05": "Cybersecurity incident",
    "2.01": "Acquisition / disposal completed", "2.02": "Results of operations (earnings)", "2.03": "New debt obligation",
    "2.04": "Debt acceleration", "2.05": "Exit / restructuring costs", "2.06": "Impairment", "3.01": "Listing notice",
    "3.02": "Unregistered share sale", "3.03": "Change to holders' rights", "4.01": "Auditor change", "4.02": "Non-reliance on financials",
    "5.01": "Change in control", "5.02": "Officer / director change", "5.03": "Bylaws / fiscal year change", "5.05": "Code of ethics",
    "5.07": "Shareholder vote results", "5.08": "Director nominations", "7.01": "Reg FD disclosure", "8.01": "Other events",
    "9.01": "Financial statements and exhibits",
}
KEEP_FORMS = {"10-K", "10-K/A", "10-KT", "10-Q", "10-Q/A", "8-K", "8-K/A", "20-F", "20-F/A", "6-K", "6-K/A", "40-F", "40-F/A",
              "DEF 14A", "DEFA14A", "DEF 14C", "PRE 14A", "S-1", "S-1/A", "S-3", "S-3ASR", "S-4", "S-8", "F-1", "F-3", "F-4", "11-K", "ARS",
              "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A", "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A",
              "SC TO-I", "SC TO-T", "25-NSE", "15-12B", "NT 10-K", "NT 10-Q", "10-K405", "3", "4", "5", "144"}
SHORT_LIFE = {"3", "4", "5", "144"}  # insider forms: keep one year


def filings_rows(block, cik):
    keys = ["accessionNumber", "filingDate", "reportDate", "form", "items", "primaryDocument", "primaryDocDescription", "size"]
    cols = {k: block.get(k, []) for k in keys}
    n = len(cols["accessionNumber"])
    out = []
    cut10 = (TODAY - dt.timedelta(days=int(365.25 * 10) + 60)).isoformat()
    cut1 = (TODAY - dt.timedelta(days=400)).isoformat()
    for i in range(n):
        form = cols["form"][i] if i < len(cols["form"]) else ""
        fd = cols["filingDate"][i] if i < len(cols["filingDate"]) else ""
        if form not in KEEP_FORMS or fd < cut10:
            continue
        if form in SHORT_LIFE and fd < cut1:
            continue
        g = lambda k: (cols[k][i] if i < len(cols[k]) else "") or ""
        out.append([fd, form, g("primaryDocDescription")[:120], g("items"), g("accessionNumber"), g("primaryDocument"), g("reportDate"), g("size") or 0])
    return out


def update_filings(t, cik, sub, state):
    path = OUT / "filings" / f"{t}.json"
    prev = jload(path, {}) or {}
    rows = {r[4]: r for r in prev.get("f", [])}
    for r in filings_rows(sub.get("filings", {}).get("recent", {}), cik):
        rows[r[4]] = r
    # older pages once (they never change); then only the "recent" block is needed
    if not state.get("old_done"):
        cut = (TODAY - dt.timedelta(days=int(365.25 * 10) + 60)).isoformat()
        pages = [f for f in sub.get("filings", {}).get("files", []) if f.get("filingTo", "9999") >= cut]
        for f in pages[:25]:
            try:
                r = sec_get("https://data.sec.gov/submissions/" + f["name"])
                if r is not None:
                    for row in filings_rows(r.json(), cik):
                        rows[row[4]] = row
            except Exception as e:
                LOG["errors"].append(f"{t} filings page {f.get('name')}: {e}")
        state["old_done"] = True
    cut1 = (TODAY - dt.timedelta(days=400)).isoformat()
    allr = sorted((r for r in rows.values() if not (r[1] in SHORT_LIFE and r[0] < cut1)), key=lambda r: (r[0], r[4]), reverse=True)
    obj = {"t": t, "cik": cik, "n": sub.get("name"), "sic": sub.get("sicDescription"), "fye": sub.get("fiscalYearEnd"),
           "state": (sub.get("addresses", {}).get("business", {}) or {}).get("stateOrCountryDescription"),
           "updated": NOW, "cols": ["date", "form", "desc", "items", "acc", "doc", "period", "size"], "f": allr}
    jdump(path, obj)
    return allr


# ---------------------------------------------------------------- summary (screener rows)
def ttm(Q, key, n=4, end=None):
    v = (Q.get("m") or {}).get(key)
    if not v or end is None or end < n - 1:
        return None
    last = v[end - n + 1:end + 1]
    if any(x is None for x in last):
        return None
    return sum(last)


def ttm_end(Q):
    """Latest quarter where revenue and net income are both reported (Yahoo's newest column is often partial)."""
    m = Q.get("m") or {}
    rv, ni = m.get("rev") or [], m.get("ni") or []
    for i in range(len(rv) - 1, -1, -1):
        if rv[i] is not None and (i < len(ni) and ni[i] is not None):
            return i
    return len(rv) - 1 if rv else None


def last_val(M, key):
    v = (M.get("m") or {}).get(key)
    if not v:
        return None
    for x in reversed(v):
        if x is not None:
            return x
    return None


def summary_row(u, fin, yfx, filings):
    Q = (fin or {}).get("quarterly", {})
    A = (fin or {}).get("annual", {})
    e = ttm_end(Q)
    rev, ni, opi, gp = ttm(Q, "rev", end=e), ttm(Q, "ni", end=e), ttm(Q, "opi", end=e), ttm(Q, "gp", end=e)
    ocf, capex, bb, div = ttm(Q, "ocf", end=e), ttm(Q, "capex", end=e), ttm(Q, "bb", end=e), ttm(Q, "div", end=e)
    if rev is None and A.get("m", {}).get("rev"):  # annual-only filers
        rev, ni, opi, gp = last_val(A, "rev"), last_val(A, "ni"), last_val(A, "opi"), last_val(A, "gp")
        ocf, capex, bb, div = last_val(A, "ocf"), last_val(A, "capex"), last_val(A, "bb"), last_val(A, "div")
    rv = (Q.get("m") or {}).get("rev") or []
    g = None
    prior = ttm(Q, "rev", end=e - 4) if e is not None else None
    if rev is not None and prior:
        g = rev / prior - 1
    elif len((A.get("m") or {}).get("rev") or []) >= 2:
        ra = A["m"]["rev"]
        if ra[-1] is not None and ra[-2]:
            g = ra[-1] / ra[-2] - 1
    i = (yfx or {}).get("info", {})
    cur = (fin or {}).get("cur") or "USD"
    usd = cur == "USD"
    pct = lambda a, b: (a / b) if a is not None and b else None
    last10 = next((r for r in filings or [] if r[1] in ("10-K", "10-Q", "20-F", "40-F")), None)
    return {
        "t": u["t"], "n": u.get("n") or (fin or {}).get("n") or i.get("longName"), "ai": u.get("ai"), "mcap": u.get("mcap") or i.get("marketCap"),
        "sector": i.get("sector"), "ind": i.get("industry"), "cur": cur,
        "rev": rev, "revg": g, "gm": pct(gp, rev), "om": pct(opi, rev), "nm": pct(ni, rev),
        "fcf": (ocf - capex) if ocf is not None and capex is not None else None, "bb": bb, "div": div,
        "pe": i.get("trailingPE"), "fpe": i.get("forwardPE"), "ps": i.get("priceToSalesTrailing12Months"), "evebitda": i.get("enterpriseToEbitda"),
        "si": i.get("shortPercentOfFloat"), "inst": i.get("heldPercentInstitutions"), "tgt": i.get("targetMeanPrice"), "px": i.get("currentPrice"),
        "nextEarn": i.get("earningsTimestampStart") or i.get("earningsTimestamp"),
        "last10": [last10[0], last10[1]] if last10 else None, "usdFin": usd,
        "src": "yahoo" if (fin or {}).get("yahoo_only") else ("sec" if fin else None),
    }


# ---------------------------------------------------------------- main
def main():
    t0 = time.time()
    state = jload(OUT / "_state.json", {}) or {}
    comp_state = state.setdefault("companies", {})
    sec_map = sec_ticker_map()
    sec_ok = LOG.get("sec_reachable", False)
    uni = build_universe(sec_map)
    # fill CIKs/names from the SEC map
    for u in uni:
        m = sec_map.get(u["t"]) or {}
        u["cik"] = u.get("cik") or m.get("cik")
        u["n"] = u.get("n") or m.get("n")
    jdump(OUT / "universe.json", {"updated": NOW, "mcap_min": MCAP_MIN, "companies": uni})
    keep = {u["t"] for u in uni}
    for sub_dir in ("fin", "filings", "yf", "short", "13f"):
        for p in (OUT / sub_dir).glob("*.json"):
            if not p.name.startswith("_") and p.stem not in keep:
                p.unlink()

    try:
        import yfinance as yf
    except Exception:
        yf = None
    only = [s.strip().upper() for s in os.environ.get("SEC_ONLY", "").split(",") if s.strip()]
    rows, n_cf, n_new, n_yf = [], 0, 0, 0
    for u in uni:
        t, cik = u["t"], u.get("cik")
        if only and t not in only:
            prev_sum = next((r for r in (jload(OUT / "summary.json", {}) or {}).get("rows", []) if r["t"] == t), None)
            if prev_sum:
                rows.append(prev_sum)
            continue
        st = comp_state.setdefault(t, {})
        fin = jload(OUT / "fin" / f"{t}.json")
        filings = (jload(OUT / "filings" / f"{t}.json", {}) or {}).get("f", [])
        need_cf = FORCE_ALL or fin is None or fin.get("yahoo_only") or st.get("fin_v") != FIN_VERSION \
            or len((fin.get("annual") or {}).get("p") or []) < 2
        if sec_ok and cik:
            try:
                r = sec_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
                if r is not None:
                    sub = r.json()
                    filings = update_filings(t, cik, sub, st)
                    periodic = [x for x in filings if x[1].split("/")[0] in ("10-K", "10-Q", "20-F", "40-F", "6-K", "10-KT")
                                or (x[1] == "8-K" and "2.02" in x[3])]
                    newest = periodic[0][4] if periodic else None
                    if newest and newest != st.get("last_periodic"):
                        need_cf = True
                        n_new += 1
                    if st.get("cf_date", "2000-01-01") < (TODAY - dt.timedelta(days=7)).isoformat():
                        need_cf = True
                    if need_cf:
                        rc = sec_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
                        if rc is not None:
                            nf = build_fin(t, rc.json(), sub.get("fiscalYearEnd"))
                            if nf and len((nf.get("annual") or {}).get("p") or []) < 2:
                                LOG["errors"].append(f"{t} SEC: companyfacts gave under two fiscal years; using Yahoo statements")
                                nf = None
                                if fin is not None and not fin.get("yahoo_only") and len((fin.get("annual") or {}).get("p") or []) < 2:
                                    fin = None
                            if nf:
                                fin = nf
                                st["cf_date"] = TODAY.isoformat()
                                st["last_periodic"] = newest
                                st["fin_v"] = FIN_VERSION
                                n_cf += 1
                        else:
                            st["no_xbrl"] = True
            except Exception as e:
                LOG["errors"].append(f"{t} SEC: {str(e)[:200]}")
        yfx = jload(OUT / "yf" / f"{t}.json")
        if yf is not None:
            try:
                tk = yf.Ticker(t)
                yfx = yf_extras(tk, t)
                jdump(OUT / "yf" / f"{t}.json", yfx)
                thin = fin is None or fin.get("yahoo_only") or len((fin.get("annual", {}).get("m", {}) or {}).get("rev") or []) < 3 \
                    or not (fin.get("quarterly", {}).get("m") or {}).get("rev")
                if thin or need_cf:
                    yfs = yf_statements(tk)
                    if fin is None or fin.get("yahoo_only"):
                        if any(yfs.get("annual", {}).values()):
                            fin, _ = merge_yahoo(None, yfs, t)
                    else:
                        fin, _ = merge_yahoo(fin, yfs, t)
                    n_yf += 1
                time.sleep(0.4)
            except Exception as e:
                LOG["errors"].append(f"{t} yahoo: {str(e)[:160]}")
        if fin:
            fin = apply_splits(fin, (yfx or {}).get("splits"))
            if fin.get("yahoo_only") or not fin.get("cur"):
                fin["cur"] = ((yfx or {}).get("info") or {}).get("financialCurrency") or fin.get("cur") or "USD"
            fin["n"] = fin.get("n") or u.get("n")
            fin["ai"] = u.get("ai")
            jdump(OUT / "fin" / f"{t}.json", fin)
        rows.append(summary_row(u, fin, yfx, filings))
        if time.time() - t0 > 80 * 60:
            LOG["errors"].append("time budget reached; the rest continues next run")
            break
    jdump(OUT / "summary.json", {"updated": NOW, "rows": rows})
    state["last_ok"] = NOW
    jdump(OUT / "_state.json", state)
    LOG.update({"companies": len(uni), "companyfacts_fetched": n_cf, "new_periodic": n_new, "yahoo_statement_pulls": n_yf,
                "secs": round(time.time() - t0)})
    hist = jload(LOG_DIR / "sec_engine.json", []) or []
    hist.append(LOG)
    jdump(LOG_DIR / "sec_engine.json", hist[-60:])
    print(json.dumps({k: v for k, v in LOG.items() if k != "steps"})[:3000])


if __name__ == "__main__":
    main()
