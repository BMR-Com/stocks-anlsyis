"""Valuation and report layer (kept under _models/, which the Pages site does not publish).

For each company: a Damodaran-style intrinsic valuation (free cash flow to the firm for operating companies, excess-return
model for banks, insurers and brokers), a reverse DCF (the growth the price implies), bear/base/bull scenarios, a
growth x discount-rate sensitivity grid, a multiples and analyst-target cross-check, an uncertainty rating and a
valuation rating; a seven-axis scorecard; the income-statement flow with business segments ("how it makes money");
revenue by region with country risk; customer and supplier concentration; and plain-language takeaways.

Inputs: data/sec/{fin,yf,an,detail}/<T>.json, data/sec/val/_inputs.json (Damodaran data sets + Treasury yield).
Writes data/sec/rep/<T>.json and data/sec/rep/index.json. Only network call: Yahoo FX rates for non-USD reporters.
"""
import datetime as dt
import json
import math
import re
import statistics as stx
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "_models"))
import analytics_engine as ae  # noqa: E402

SEC = ROOT / "data" / "sec"
OUT = SEC / "rep"
OUT.mkdir(parents=True, exist_ok=True)
LOG_P = ROOT / "logs" / "sec" / "valuation_engine.json"
NOW = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
jload, div, avg, last_idx = ae.jload, ae.div, ae.avg, ae.last_idx
LOG = {"run": NOW, "errors": [], "n": 0, "unmapped_geo": {}, "industry_map": {}}

# Yahoo industry -> Damodaran US industry name
DAMO = {
    "Semiconductors": "Semiconductor", "Semiconductor Equipment & Materials": "Semiconductor Equip",
    "Software - Infrastructure": "Software (System & Application)", "Software - Application": "Software (System & Application)",
    "Information Technology Services": "Computer Services", "Internet Content & Information": "Software (Internet)",
    "Internet Retail": "Retail (General)", "Computer Hardware": "Computers/Peripherals", "Communication Equipment": "Telecom. Equipment",
    "Consumer Electronics": "Electronics (Consumer & Office)", "Electronic Components": "Electronics (General)",
    "Scientific & Technical Instruments": "Electronics (General)", "Electrical Equipment & Parts": "Electrical Equipment",
    "Specialty Industrial Machinery": "Machinery", "Farm & Heavy Construction Machinery": "Machinery", "Aerospace & Defense": "Aerospace/Defense",
    "Railroads": "Transportation (Railroads)", "Telecom Services": "Telecom. Services", "Entertainment": "Entertainment",
    "Advertising Agencies": "Advertising", "Apparel Retail": "Retail (Special Lines)", "Auto Manufacturers": "Auto & Truck",
    "Home Improvement Retail": "Retail (Building Supply)", "Lodging": "Hotel/Gaming", "Restaurants": "Restaurant/Dining",
    "Travel Services": "Business & Consumer Services", "Beverages - Brewers": "Beverage (Alcoholic)", "Beverages - Non-Alcoholic": "Beverage (Soft)",
    "Discount Stores": "Retail (General)", "Household & Personal Products": "Household Products", "Tobacco": "Tobacco",
    "Oil & Gas E&P": "Oil/Gas (Production and Exploration)", "Oil & Gas Integrated": "Oil/Gas (Integrated)", "Oil & Gas Midstream": "Oil/Gas Distribution",
    "Asset Management": "Investments & Asset Management", "Banks - Diversified": "Bank (Money Center)", "Banks - Regional": "Banks (Regional)",
    "Capital Markets": "Brokerage & Investment Banking", "Credit Services": "Financial Svcs. (Non-bank & Insurance)",
    "Financial Data & Stock Exchanges": "Information Services", "Insurance - Diversified": "Insurance (General)",
    "Insurance - Property & Casualty": "Insurance (Prop/Cas.)", "Biotechnology": "Drugs (Biotechnology)", "Diagnostics & Research": "Healthcare Products",
    "Drug Manufacturers - General": "Drugs (Pharmaceutical)", "Health Information Services": "Heathcare Information and Technology",
    "Healthcare Plans": "Healthcare Support Services", "Medical Care Facilities": "Hospitals/Healthcare Facilities", "Medical Devices": "Healthcare Products",
    "Medical Distribution": "Healthcare Support Services", "Medical Instruments & Supplies": "Healthcare Products", "REIT - Healthcare Facilities": "R.E.I.T.",
    "REIT - Industrial": "R.E.I.T.", "REIT - Specialty": "R.E.I.T.", "Utilities - Independent Power Producers": "Power",
    "Utilities - Regulated Electric": "Utility (General)", "Copper": "Metals & Mining", "Gold": "Precious Metals",
    "Other Industrial Metals & Mining": "Metals & Mining", "Specialty Chemicals": "Chemical (Specialty)",
}
EXCESS_RETURN = re.compile(r"^(Banks|Insurance|Capital Markets)")
# interest cover -> (rating, default spread) for large firms, after Damodaran's synthetic-rating table
RATINGS = [(8.5, "AAA", 0.0059), (6.5, "AA", 0.0070), (5.5, "A+", 0.0092), (4.25, "A", 0.0107), (3.0, "A-", 0.0121), (2.5, "BBB", 0.0147),
           (2.25, "BB+", 0.0174), (2.0, "BB", 0.0221), (1.75, "B+", 0.0314), (1.5, "B", 0.0361), (1.25, "B-", 0.0524), (0.8, "CCC", 0.0851),
           (0.65, "CC", 0.1178), (0.2, "C", 0.1600), (-1e9, "D", 0.2000)]
REGION_RULES = [  # (pattern, {Damodaran country or region: weight})
    (r"united states|^u\.?s\.?a?\.?$|^us$|domestic|north america", {"United States": 1}),
    (r"^americas?$|^the americas|americas excl|americas \(", {"United States": 0.85, "@Central and South America": 0.15}),
    (r"latin america|south america|central america", {"@Central and South America": 1}),
    (r"greater china|mainland china|^china|prc|people.s republic", {"China": 1}),
    (r"hong kong", {"Hong Kong": 1}), (r"taiwan", {"Taiwan": 1}), (r"japan", {"Japan": 1}), (r"korea", {"Korea": 1}),
    (r"india", {"India": 1}), (r"singapore", {"Singapore": 1}), (r"canada", {"Canada": 1}), (r"mexico", {"Mexico": 1}),
    (r"brazil", {"Brazil": 1}), (r"israel", {"Israel": 1}), (r"australia", {"Australia": 1}), (r"united kingdom|^u\.?k\.?$|britain", {"United Kingdom": 1}),
    (r"ireland", {"Ireland": 1}), (r"germany", {"Germany": 1}), (r"france", {"France": 1}), (r"netherlands", {"Netherlands": 1}),
    (r"switzerland", {"Switzerland": 1}), (r"italy", {"Italy": 1}), (r"spain", {"Spain": 1}), (r"sweden", {"Sweden": 1}),
    (r"denmark", {"Denmark": 1}), (r"malaysia", {"Malaysia": 1}), (r"vietnam", {"Vietnam": 1}), (r"saudi", {"Saudi Arabia": 1}),
    (r"emea|europe,? (the )?middle east|europe and africa", {"@Western Europe": 0.7, "@Middle East": 0.15, "@Africa": 0.15}),
    (r"eucan", {"@Western Europe": 0.8, "Canada": 0.2}),
    (r"western hemisphere|other americas|rest of americas|americas,? exclud|lacc|latin|caribbean", {"@Central and South America": 1}),
    (r"commonwealth|\bcis\b|central europe|eastern europe|russia", {"@Eastern Europe & Russia": 1}),
    (r"emerging|high-growth", {"@Asia": 0.5, "@Central and South America": 0.25, "@Eastern Europe & Russia": 0.25}),
    (r"oceania|australasia|new zealand", {"@Australia & New Zealand": 1}),
    (r"europe", {"@Western Europe": 1}), (r"middle east|mena\b", {"@Middle East": 1}), (r"africa", {"@Africa": 1}),
    (r"apac|asia|pacific|apj", {"@Asia": 1}),
]
HOME_ALIAS = {"South Korea": "Korea", "Taiwan": "Taiwan", "Netherlands": "Netherlands", "United States": "United States"}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def pct_dec(v):
    if v is None:
        return None
    return v / 100 if abs(v) > 1.0 else v


# ---------------------------------------------------------------- inputs
INP = jload(SEC / "val" / "_inputs.json", {}) or {}
RF = INP.get("rf") or 0.043
M_ERP = pct_dec(INP.get("mature_erp")) or 0.0433
CYCLICAL = {"Oil/Gas (Integrated)", "Oil/Gas (Production and Exploration)", "Oilfield Svcs/Equip.", "Metals & Mining", "Precious Metals",
            "Steel", "Chemical (Basic)", "Coal & Related Energy", "Shipbuilding & Marine", "Paper/Forest Products"}
COUNTRIES = {k: {kk: pct_dec(vv) for kk, vv in v.items()} for k, v in (INP.get("countries") or {}).items()}
REGIONS = {k: pct_dec(v) for k, v in (INP.get("regions") or {}).items()}
IND = INP.get("industries") or {}
G_T = min(RF, 0.05)  # stable growth capped at the risk-free rate, as in Damodaran's models


def country_erp(name):
    if not name:
        return None
    c = COUNTRIES.get(name) or COUNTRIES.get(HOME_ALIAS.get(name, name))
    if not c:
        low = name.lower()
        for k, v in COUNTRIES.items():
            if k.lower() == low or k.lower().startswith(low):
                c = v
                break
    return c.get("erp") if c else None


def region_erp(name):
    low = name.lower().replace("&", "and")
    for k, v in REGIONS.items():
        kk = k.lower().replace("&", "and")
        if low == kk or low in kk or kk in low:
            return v
    return None


def global_erp():
    g = region_erp("global")
    return g or (M_ERP + 0.012)


def erp_of(label, home):
    low = label.lower().strip()
    if "domicile" in low:
        return (country_erp(home) or M_ERP), None
    if re.search(r"other|rest of|international|non[- ]?u\.?s|foreign|outside|all other|worldwide|overseas", low) and not re.search(r"asia|europe|americas", low):
        return global_erp(), "Rest of world"
    for pat, mix in REGION_RULES:
        if re.search(pat, low):
            tot, w = 0, 0
            for k, wt in mix.items():
                e = region_erp(k[1:]) if k.startswith("@") else country_erp(k)
                if e is not None:
                    tot += wt * e
                    w += wt
            if w:
                return tot / w, None
    e = country_erp(label)
    if e is not None:
        return e, None
    LOG["unmapped_geo"][label] = LOG["unmapped_geo"].get(label, 0) + 1
    return global_erp(), "unmapped"


AI_CLOUD = {"CRWV", "NBIS", "IREN", "WULF", "CORZ", "CIFR", "APLD"}


def industry(info, t=None):
    name = "Computer Services" if t in AI_CLOUD else DAMO.get(info.get("industry") or "", "Total Market")
    d = IND.get(name) or {}
    if not d:
        for k, v in IND.items():
            if k.lower().startswith(name.lower()[:10]):
                name, d = k, v
                break
    tm = IND.get("Total Market") or IND.get("Total Market (without financials)") or {}
    return name, d, tm


# ---------------------------------------------------------------- FX
_FX = {}


def fx_rate(frm, to):
    if not frm or not to or frm == to:
        return 1.0
    key = (frm, to)
    if key in _FX:
        return _FX[key]
    rate = None
    try:
        import yfinance as yf
        h = yf.Ticker(f"{frm}{to}=X").history(period="10d")["Close"].dropna()
        rate = float(h.iloc[-1])
    except Exception as e:
        LOG["errors"].append(f"fx {frm}{to}: {e}"[:160])
    _FX[key] = rate
    return rate


# ---------------------------------------------------------------- DCF core
def project(p, g_path=None, margin_shift=0.0, wacc_shift=0.0):
    """Ten-year FCFF projection with a stable-growth terminal value. Returns value of operating assets and the rows."""
    rev, m0, mt = p["rev0"], p["m0"], p["mt"] + margin_shift
    g_path = g_path or p["g"]
    rows, pv, cum, nol = [], 0.0, 1.0, p.get("nol", 0.0)
    prev = rev
    for y in range(1, 11):
        rev = prev * (1 + g_path[y - 1])
        m = m0 + (mt - m0) * min(y / p["conv"], 1)
        ebit = rev * m
        t = p["tax0"] + (p["taxm"] - p["tax0"]) * max(0, (y - 5) / 5)
        if ebit < 0:
            nol += -ebit
            tax = 0.0
        else:
            used = min(nol, ebit)
            nol -= used
            tax = (ebit - used) * t
        nopat = ebit - tax
        reinv = max((rev - prev) / p["s2c"], 0.0)
        fcff = nopat - reinv
        w = p["wacc0"] + wacc_shift if y <= 5 else (p["wacc0"] + wacc_shift) + ((p["waccT"] + wacc_shift / 2) - (p["wacc0"] + wacc_shift)) * (y - 5) / 5
        cum /= (1 + w)
        pv += fcff * cum
        rows.append({"y": y, "g": g_path[y - 1], "rev": rev, "m": m, "ebit": ebit, "tax": t, "nopat": nopat, "reinv": reinv, "fcff": fcff, "wacc": w, "df": cum})
        prev = rev
    wT = p["waccT"] + wacc_shift / 2
    g = p["gT"]
    rr = g / p["roicT"] if p["roicT"] > 0 else 0
    fcff_T = rev * (1 + g) * mt * (1 - p["taxm"]) * (1 - rr)
    tv = fcff_T / (wT - g) if wT > g else 0
    pv_tv = tv * cum
    return {"value": pv + pv_tv, "pv_fcff": pv, "pv_tv": pv_tv, "tv": tv, "rows": rows, "rr": rr}


def growth_path(g1, g_mid, gT=None):
    gT = G_T if gT is None else gT
    path = [g1]
    for y in range(2, 6):
        path.append(g1 + (g_mid - g1) * (y - 1) / 4)
    for y in range(6, 11):
        path.append(g_mid + (gT - g_mid) * (y - 5) / 5)
    return path


def equity_bridge(p, v_op):
    fail = p.get("p_fail", 0)
    v = v_op * (1 - fail) + v_op * 0.3 * fail
    return v + p["cash"] - p["debt"]


def per_share(p, eq_fin):
    return eq_fin * p["fx"] / p["mcap"] * p["price"] if p["mcap"] else None


# ---------------------------------------------------------------- excess-return model (banks, insurers, brokers)
def excess_return(p, roe_shift=0.0, ke_shift=0.0, g_scale=1.0):
    bv, roe0, roeT = p["bv0"], p["roe0"] + roe_shift, p["roeT"] + roe_shift / 2
    ke0, keT = p["ke0"] + ke_shift, p["keT"] + ke_shift / 2
    cum, pv, rows = 1.0, 0.0, []
    for y in range(1, 11):
        roe = roe0 + (roeT - roe0) * y / 10
        ke = ke0 if y <= 5 else ke0 + (keT - ke0) * (y - 5) / 5
        g = (p["g0"] * g_scale) + (G_T - p["g0"] * g_scale) * y / 10
        ni = bv * roe
        ex = (roe - ke) * bv
        cum /= (1 + ke)
        pv += ex * cum
        rows.append({"y": y, "roe": roe, "ke": ke, "bv": bv, "ni": ni, "excess": ex, "df": cum, "g": g})
        bv *= (1 + g)
    tv = (roeT - keT) * bv / (keT - G_T) if keT > G_T else 0
    return {"value": p["bv0"] + pv + tv * cum, "pv_excess": pv, "pv_tv": tv * cum, "rows": rows}


# ---------------------------------------------------------------- helpers
def latest(series):
    i = last_idx(series or [])
    return (series[i], i) if i is not None else (None, None)


def ttm_val(c, k):
    v, _ = latest(c.ttm(k))
    if v is None:
        v, _ = latest(c.a(k))
    return v


def inst_val(c, k):
    v, _ = latest(c.q(k))
    if v is None:
        v, _ = latest(c.a(k))
    return v


def rating_of(cover):
    for lo, r, s in RATINGS:
        if cover is None or cover >= lo:
            return r, s
    return "D", 0.2


def uncertainty(RA, beta_l, m0, z):
    revg = [x for x in (RA.get("revg") or [])[-7:] if x is not None]
    om = [x for x in (RA.get("om") or [])[-7:] if x is not None]
    s = 0
    s += clamp((stx.pstdev(revg) if len(revg) >= 3 else 0.15) / 0.15, 0, 2)
    s += clamp((stx.pstdev(om) if len(om) >= 3 else 0.08) / 0.06, 0, 2)
    s += clamp((beta_l - 0.8) / 0.5, 0, 2)
    s += 1.5 if (m0 is not None and m0 < 0) else 0
    s += 1.0 if (z is not None and z < 1.81) else 0
    if s < 1.6:
        return "Low", (0.80, 1.25)
    if s < 3.0:
        return "Medium", (0.70, 1.35)
    if s < 4.6:
        return "High", (0.60, 1.55)
    return "Very high", (0.50, 1.80)


def stars(ratio, band):
    lo, hi = band
    if ratio is None:
        return None
    if ratio <= lo:
        return 5
    if ratio <= (lo + 1) / 2:
        return 4
    if ratio < (1 + hi) / 2:
        return 3
    if ratio < hi:
        return 2
    return 1


STAR_TXT = {5: "Well below fair value", 4: "Below fair value", 3: "Near fair value", 2: "Above fair value", 1: "Well above fair value"}


def lin(x, x0, x1):
    if x is None:
        return None
    return clamp(100 * (x - x0) / (x1 - x0), 0, 100)


# ---------------------------------------------------------------- business mix, geography, concentration
def partition(rows, total):
    """Rows of a revenue split can mix totals and their parts (Data Center = Compute + Networking). Keep the largest set
    of rows that adds up to total revenue."""
    import itertools
    if not rows or not total:
        return rows
    s = sum(r["v"] for r in rows)
    if 0.97 <= s / total <= 1.03 or len(rows) > 14:
        return rows
    best = None
    for k in range(min(len(rows), 10), 1, -1):
        for comb in itertools.combinations(range(len(rows)), k):
            t = sum(rows[i]["v"] for i in comb)
            if abs(t / total - 1) <= 0.015:
                best = [rows[i] for i in comb]
                break
        if best:
            break
    if best:
        return best
    return rows if s / total <= 1.12 else [r for r in rows if r["v"] <= total * 0.999][:0] or rows


AXIS_NAME = {"Statement Geographical": "region", "Geographical Areas": "region", "Product Or Service": "product or service",
             "Products and services": "product or service", "Statement Business Segments": "business segment", "Segments": "business segment"}


def axis_name(a):
    if not a:
        return None
    for k, v in AXIS_NAME.items():
        if a.lower().startswith(k.lower()):
            return v
    return a.lower()


def biz_block(det, fin_rev):
    """Pick the clearest 'how it makes money' split: product/service if it covers revenue, else segments."""
    out = {}
    for per in ("annual", "quarter"):
        d = (det or {}).get(per) or {}
        best = None
        for k in ("prod", "seg"):
            b = d.get(k)
            if not b or not b.get("rows"):
                continue
            tot0 = d.get("rev") or fin_rev
            b = {**b, "rows": partition(b["rows"], tot0)}
            cov = sum(r["v"] for r in b["rows"]) / tot0 if tot0 else (b.get("coverage") or 0)
            n = len(b["rows"])
            sc = (10 if 0.85 <= cov <= 1.12 else 0) + min(n, 7) - (3 if n > 9 else 0) + (1 if k == "prod" else 0)
            if not best or sc > best[0]:
                best = (sc, k, b)
        if best:
            k, b = best[1], best[2]
            rows = [{"n": r["n"], "v": r["v"], "yoy": (r["v"] / r["prev"] - 1) if r.get("prev") else None,
                     "om": div(r.get("oi"), r["v"]) if r.get("oi") is not None else None} for r in b["rows"]]
            tot = d.get("rev") or fin_rev
            s = sum(r["v"] for r in rows)
            if tot and tot - s > 0.03 * tot:
                rows.append({"n": "Other", "v": tot - s, "yoy": None, "om": None})
            out[per] = {"kind": k, "axis": axis_name(b.get("axis_label")), "end": b.get("end"), "rows": rows, "rev": tot, "seg": d.get("seg")}
    return out


def geo_block(det, home):
    d = (det or {}).get("annual") or {}
    g = d.get("geo")
    if not g or not g.get("rows"):
        return None
    rows = partition(g["rows"], d.get("rev"))
    tot = sum(r["v"] for r in rows)
    if d.get("rev") and not (0.85 <= tot / d["rev"] <= 1.12):
        return None
    out, werp = [], 0
    for r in rows:
        e, note = erp_of(r["n"], home)
        w = r["v"] / tot if tot else 0
        werp += w * e
        out.append({"n": r["n"], "v": r["v"], "w": w, "yoy": (r["v"] / r["prev"] - 1) if r.get("prev") else None, "erp": e,
                    "crp": max(e - M_ERP, 0), "note": note})
    out.sort(key=lambda r: -r["v"])
    return {"rows": out, "erp": werp, "end": g.get("end"), "axis": axis_name(g.get("axis_label")), "coverage": tot / d["rev"] if d.get("rev") else g.get("coverage")}


def conc_block(det):
    rows = (det or {}).get("conc") or []
    cust, sup, other = [], [], []
    seen = set()
    for r in rows:
        typ = (r.get("type") or "").lower()
        bench = (r.get("bench") or "").lower()
        ax = (r.get("axis") or "")
        who = r.get("who_n") or "Unnamed"
        if "Geograph" in ax or (r.get("who") or "").startswith("country:") or "NonUs" in (r.get("who") or ""):
            continue  # regional share of revenue, already shown under regions
        if "Segment" in ax:
            who = f"A customer ({who})"  # unnamed customer, tagged by the segment it buys from
        elif re.search(r"customers\b|clients\b|channel|distributor|reseller|\bbased\b|end users", who, re.I):
            other.append({"who": who, "pct": r["pct"], "prev": r.get("prev"), "bench": r.get("bench"), "type": r.get("type")})
            continue  # a group of customers or a sales channel, not one customer
        key = (who, r["pct"], bench)
        if key in seen:
            continue
        seen.add(key)
        item = {"who": who, "pct": r["pct"], "prev": r.get("prev"), "bench": r.get("bench"), "type": r.get("type")}
        if "supplier" in typ or "vendor" in who.lower() or "purchase" in bench or "cost" in bench or "inventory" in bench:
            sup.append(item)
        elif "customer" in typ or "revenue" in bench or "sales" in bench or "receivable" in bench:
            cust.append(item)
        else:
            other.append(item)
    rev_c = [c for c in cust if c["bench"] and re.search(r"revenue|sales", c["bench"], re.I)]
    top = max((c["pct"] for c in rev_c), default=None)
    top3 = sum(sorted((c["pct"] for c in rev_c), reverse=True)[:3]) if rev_c else None
    hhi = sum((c["pct"] / 100) ** 2 for c in rev_c) if rev_c else None
    level = None
    if top is not None:
        level = "High" if top >= 20 or (top3 or 0) >= 40 else "Moderate" if top >= 10 else "Low"
    txt = (det or {}).get("text") or {}
    if level is None and txt.get("cus_pcts"):
        top = txt["cus_pcts"][0]
        level = "High" if top >= 20 else "Moderate" if top >= 10 else "Low"
    return {"customers": cust[:12], "suppliers": sup[:8], "other": other[:6], "top": top, "top3": top3, "hhi": hhi, "level": level,
            "sup_text": txt.get("sup", []), "cus_text": txt.get("cus", []), "geo_text": txt.get("geo", []), "sup_named": txt.get("sup_named", []),
            "source": (det or {}).get("annual", {}).get("form"), "filed": (det or {}).get("annual", {}).get("filed")}


def stale_annual(rep):
    fa = (rep.get("flow") or {}).get("annual") or {}
    fq = (rep.get("flow") or {}).get("quarter") or {}
    try:
        if fa.get("end") and fq.get("end") and (dt.date.fromisoformat(fq["end"]) - dt.date.fromisoformat(fa["end"])).days > 400:
            return f"The SEC's structured data has no full-year figures after {fa.get('label')}; recent quarters come from Yahoo Finance"
    except ValueError:
        pass
    return None


def flow_block(c, biz):
    """Income-statement flow for the latest fiscal year and latest quarter."""
    out = {}
    for per, P, get in (("annual", c.A.get("p") or [], c.a), ("quarter", c.Q.get("p") or [], c.q)):
        rev = get("rev")
        i = last_idx(rev)
        if i is None:
            continue

        def v(k, j=i):
            s = get(k)
            return s[j] if j is not None and j < len(s) else None
        lag = 1 if per == "annual" else 4
        R = v("rev")
        cogs = v("cogs")
        gp = v("gp") if v("gp") is not None else (R - cogs if cogs is not None else None)
        opi = v("opi")
        rnd, sga = v("rnd"), v("sga")
        other_opex = (gp - opi - (rnd or 0) - (sga or 0)) if gp is not None and opi is not None else None
        ni, tax, pti = v("ni"), v("tax"), v("pti")
        prevR = v("rev", i - lag) if i - lag >= 0 else None
        prev_ni = v("ni", i - lag) if i - lag >= 0 else None
        blk = {"label": P[i]["label"] if i < len(P) else "", "end": P[i]["end"] if i < len(P) else None, "rev": R, "rev_yoy": div(R, prevR) - 1 if div(R, prevR) else None,
               "cogs": cogs if cogs is not None else (R - gp if gp is not None else None), "gp": gp, "rnd": rnd, "sga": sga, "other_opex": other_opex,
               "opi": opi, "tax": tax, "pti": pti, "ni": ni, "ni_yoy": (ni / prev_ni - 1) if ni and prev_ni and prev_ni > 0 else None,
               "nonop": (pti - opi) if pti is not None and opi is not None else None}
        b = biz.get(per)
        if b and b.get("end") and blk["end"] and abs((dt.date.fromisoformat(b["end"]) - dt.date.fromisoformat(blk["end"])).days) <= 20:
            blk["segs"] = b["rows"]
            blk["seg_axis"] = b.get("axis")
        out[per] = blk
    return out


# ---------------------------------------------------------------- per company
def value_company(t, c, an, det, sector_pe):
    info = c.info
    price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
    mcap = info.get("marketCap")
    fin_cur, tr_cur = (c.fin.get("cur") or info.get("financialCurrency") or "USD"), (info.get("currency") or "USD")
    ycur = info.get("financialCurrency")
    if ycur and ycur != fin_cur:
        # trust Yahoo's reporting currency when the filed revenue matches Yahoo's revenue in that currency
        r_fin, _ = latest(c.a("rev"))
        ratio = div(r_fin, info.get("totalRevenue"))
        if ratio and 0.4 < ratio < 2.5:
            fin_cur = ycur
    RA = ae.ratios(c, "a")
    RT = ae.ratios(c, "t")
    ind_name, ind, tm = industry(info, t)
    LOG["industry_map"][t] = ind_name
    home = info.get("country") or "United States"
    rep = {"t": t, "n": c.fin.get("n"), "updated": NOW, "price": price, "mcap": mcap, "cur": tr_cur, "fin_cur": fin_cur,
           "industry": info.get("industry"), "damo_industry": ind_name, "home": home, "grp": an.get("grp"), "grpLabel": an.get("grpLabel")}
    biz = biz_block(det, ttm_val(c, "rev"))
    rep["flow"] = flow_block(c, biz)
    geo = geo_block(det, home)
    rep["geo"] = geo
    rep["conc"] = conc_block(det)
    if not price or not mcap:
        rep["val"] = {"status": "n/m", "why": "No market price"}
        return rep
    fx = fx_rate(fin_cur, tr_cur)
    if fx is None:
        rep["val"] = {"status": "n/m", "why": f"No {fin_cur}/{tr_cur} exchange rate"}
        return rep
    erp_home = country_erp(home) or M_ERP
    erp = geo["erp"] if geo and (geo.get("coverage") or 0) > 0.6 else erp_home
    tax_home = (COUNTRIES.get(home) or {}).get("tax")
    taxm = 0.25 if home == "United States" else clamp(tax_home or 0.25, 0.12, 0.35)
    rev0 = ttm_val(c, "rev")
    ebit0 = ttm_val(c, "opi")
    cash = (inst_val(c, "cash") or 0) + (inst_val(c, "sti") or 0)
    debt = (inst_val(c, "std") or 0) + (inst_val(c, "ltd") or 0)
    if not debt and info.get("totalDebt") and fin_cur == tr_cur:
        debt = info["totalDebt"]
    D_tr = debt * fx
    de = D_tr / mcap if mcap else 0
    intexp = ttm_val(c, "intexp")
    cover = div(ebit0, intexp) if intexp and intexp > 0 else (99 if ebit0 and ebit0 > 0 else 0.5)
    rating, spread = rating_of(cover)
    kd = RF + spread + max(0.0, (erp_home or M_ERP) - M_ERP)  # lenders also charge for the home country's risk
    beta_u = ind.get("beta_u") or ind.get("beta_u_raw") or 1.0
    beta_l = max(0.5, beta_u * (1 + (1 - taxm) * de))  # floor: no listed equity is that close to risk-free
    ke = RF + beta_l * erp
    wd = de / (1 + de)
    wacc0 = (1 - wd) * ke + wd * kd * (1 - taxm)
    mature = 0.74 * (RF + M_ERP) + 0.26 * (RF + 0.01) * (1 - 0.25)  # beta 1, market-average debt mix
    waccT = 0.5 * wacc0 + 0.5 * mature  # halfway to a mature-market cost of capital
    rev_est = (c.yf or {}).get("rev_est") or {}
    g_cons = None
    for k in ("+1y", "0y"):
        g = (rev_est.get(k) or {}).get("growth")
        if g is not None:
            g_cons = g
            break
    revg_ttm, _ = latest(RT.get("revg"))
    ra_rev = [x for x in (RA.get("rev") or []) if x]
    cagr3 = (ra_rev[-1] / ra_rev[-4]) ** (1 / 3) - 1 if len(ra_rev) >= 4 and ra_rev[-4] > 0 and ra_rev[-1] > 0 else None
    moat = (an.get("moat") or {}).get("score") or 40
    z = (an.get("altman") or {}).get("z")
    base = {"price": price, "mcap": mcap, "fx": fx, "cash": cash, "debt": debt}
    vblk = {"method": None, "rf": RF, "rf_src": INP.get("rf_src"), "mature_erp": M_ERP, "erp": erp, "erp_home": erp_home, "beta_u": beta_u,
            "beta_l": beta_l, "de": de, "ke": ke, "kd": kd, "rating": rating, "cover": cover if cover != 99 else None, "wacc0": wacc0, "waccT": waccT,
            "gT": G_T, "taxm": taxm, "industry": ind_name, "cash": cash, "debt": debt, "fx": fx, "cons_growth": g_cons, "ttm_growth": revg_ttm, "cagr3": cagr3}
    is_er = bool(EXCESS_RETURN.match(info.get("industry") or "")) and t not in AI_CLOUD
    if ind_name == "R.E.I.T.":
        rep["val"] = {"status": "n/m", "why": "REITs are valued on funds from operations and property values, which the filing data here does not carry in a standard form"}
        return rep
    if ind_name == "Auto & Truck" and (ttm_val(c, "rev") or 0) and debt > 0.5 * ttm_val(c, "rev"):
        rep["val"] = {"status": "n/m", "why": "The car-loan arm's debt is reported together with the manufacturing business, and the filing data does not split them"}
        return rep
    if is_er:
        ni = ttm_val(c, "ni")
        eq_s = c.q("eq") if last_idx(c.q("eq")) is not None else c.a("eq")
        bv0, ib = latest(eq_s)
        lagv = eq_s[ib - 4] if ib is not None and ib >= 4 and len(eq_s) == len(c.q("eq")) else (eq_s[ib - 1] if ib and ib >= 1 else None)
        if not bv0 or bv0 <= 0 or ni is None:
            rep["val"] = {"status": "n/m", "why": "No book equity or earnings"}
            return rep
        roe0 = ni / avg(bv0, lagv)
        beta_lev = (ind.get("beta_u_raw") or ind.get("beta_u") or 1.0) * (1 + (1 - taxm) * (ind.get("de") or 0)) if (ind.get("de") or 0) < 3 else 1.1
        beta_lev = clamp(beta_lev, 0.7, 1.6)
        ke0 = RF + beta_lev * erp
        keT = RF + M_ERP
        roeT = clamp(keT + (0.04 if moat >= 70 else 0.02 if moat >= 50 else 0.0), keT, 0.25)
        payout = clamp(div((ttm_val(c, "div") or 0) + (ttm_val(c, "bb") or 0), ni) or 0.5, 0, 1)
        g0 = clamp(roe0 * (1 - payout), 0, 0.10)
        P = {"bv0": bv0, "roe0": roe0, "roeT": roeT, "ke0": ke0, "keT": keT, "g0": g0}
        base_v = excess_return(P)
        eq = base_v["value"]
        fv = eq * fx / mcap * price
        bull = excess_return(P, roe_shift=0.02, ke_shift=-0.005)["value"] * fx / mcap * price
        bear = excess_return(P, roe_shift=-0.03, ke_shift=0.005)["value"] * fx / mcap * price
        # reverse: the ROE the price implies
        lo_, hi_ = -0.2, 0.6
        for _ in range(60):
            mid = (lo_ + hi_) / 2
            v = excess_return({**P, "roe0": mid, "roeT": max(keT, mid * 0.8)})["value"] * fx / mcap * price
            lo_, hi_ = (mid, hi_) if v < price else (lo_, mid)
        grid_g = [-0.04, -0.02, 0, 0.02, 0.04]
        grid_k = [-0.01, -0.005, 0, 0.005, 0.01]
        grid = [[excess_return(P, roe_shift=dr, ke_shift=dk)["value"] * fx / mcap * price for dk in grid_k] for dr in grid_g]
        vblk.update({"method": "Excess-return model (banks, insurers, brokers)", "status": "ok", "bv0": bv0, "roe0": roe0, "roeT": roeT,
                     "ke0": ke0, "keT": keT, "beta_l": beta_lev, "payout": payout, "g0": g0, "fv": fv, "bull": bull, "bear": bear,
                     "implied": {"what": "ROE", "v": (lo_ + hi_) / 2, "base": roe0},
                     "grid": {"rows": [f"ROE {d * 100:+.0f} pts" for d in grid_g], "cols": [f"{k * 100:+.1f}%" for k in grid_k], "rowsLabel": "Return on equity",
                              "colsLabel": "Cost of equity", "v": grid},
                     "proj": [{k: r[k] for k in ("y", "roe", "ke", "bv", "ni", "excess")} for r in base_v["rows"]],
                     "pv": {"bv": bv0, "excess": base_v["pv_excess"], "tv": base_v["pv_tv"]}})
    else:
        if not rev0 or rev0 <= 0:
            rep["val"] = {"status": "n/m", "why": "No revenue yet"}
            return rep
        n_years = len([x for x in c.a("rev") if x])
        ttm_now, _ = latest(c.ttm("rev"))
        q_last, _ = latest(c.q("rev"))
        if n_years < 3 or (ttm_now is None and q_last and q_last * 4 > 1.5 * rev0):
            rep["val"] = {"status": "n/m", "why": "Too little reported history for a cash-flow valuation: fewer than three fiscal years, or the latest quarters are missing"}
            return rep
        m0 = div(ebit0, rev0)
        cyclical = ind_name in CYCLICAL
        om_hist = [x for x in (RA.get("om") or [])[-(10 if cyclical else 3):] if x is not None]  # commodity firms: whole-cycle margin
        own3 = avg(*om_hist) if om_hist else m0
        ind_m = pct_dec(ind.get("margin")) or pct_dec(tm.get("margin")) or 0.12
        if own3 is None or own3 <= 0:
            mt = ind_m * 0.8  # loss-makers: margins converge toward (a bit below) the industry's
        elif own3 >= ind_m:
            mt = own3 if moat >= 50 else 0.5 * own3 + 0.5 * ind_m  # a moat lets a firm keep above-industry margins
        else:
            # close half the gap to the industry, but not past the company's own best margin of the last 10 years:
            # a firm that has never earned the industry margin (assemblers, distributors) is not assumed to start now
            best10 = max([x for x in (RA.get("om") or [])[-10:] if x is not None] or [own3])
            mt = min(own3 + 0.5 * (ind_m - own3), max(own3, best10))
        mt = clamp(mt, -0.1, 0.65)
        if m0 is None:
            m0 = mt
        g1 = g_cons if g_cons is not None else (revg_ttm if revg_ttm is not None else (cagr3 or 0.05))
        g1 = clamp(g1, -0.3, 0.6)
        rev_usd = rev0 * fx
        size_cap = 0.15 if rev_usd > 100e9 else 0.22 if rev_usd > 20e9 else 0.30  # big firms rarely compound faster for long
        if g1 > G_T:
            g_mid = min(max(G_T, 0.7 * g1 + 0.3 * G_T), size_cap)
        else:  # a weak or shrinking year usually gives way to the company's own trend or the economy's
            g_mid = avg(g1, max(cagr3 if cagr3 is not None else G_T, -0.02), G_T)
        if cagr3 is not None and g1 > 0 and cagr3 < g_mid:
            g_mid = max(G_T, min(g_mid, cagr3 * 0.9 + 0.01))
        eq_ = inst_val(c, "eq")
        ic = (eq_ or 0) + debt - cash
        own_s2c = div(rev0, ic) if ic and ic > 0.05 * rev0 else None
        ind_s2c = ind.get("s2c") or tm.get("s2c") or 1.5
        s2c = clamp(avg(own_s2c, ind_s2c) if own_s2c else ind_s2c, 0.4, 5.0)
        tax_hist = [div(x, y) for x, y in zip((c.a("tax") or [])[-3:], (c.a("pti") or [])[-3:]) if x is not None and y and y > 0]
        tax0 = clamp(avg(*tax_hist) or taxm, 0.0, 0.35)
        p_fail = 0.15 if (z is not None and z < 1.1 and m0 < 0) else 0.05 if (z is not None and z < 1.81) else 0.0
        roic3 = (an.get("moat") or {}).get("roic_avg3")
        keep = 0.5 if moat >= 70 else 0.3 if moat >= 50 else 0.0  # share of today's excess return a moat can defend in perpetuity
        roicT = waccT + clamp(((roic3 or waccT) - waccT) * keep, 0.0, 0.15)
        P = {**base, "rev0": rev0, "m0": m0, "mt": mt, "conv": 5, "g": growth_path(g1, g_mid), "s2c": s2c, "tax0": tax0, "taxm": taxm,
             "wacc0": wacc0, "waccT": waccT, "gT": G_T, "roicT": roicT, "p_fail": p_fail}
        b = project(P)
        eq = equity_bridge(P, b["value"])
        fv = per_share(P, eq)
        bull = per_share(P, equity_bridge(P, project({**P, "g": growth_path(clamp(g1 * 1.25, -0.3, 1), g_mid * 1.3 if g_mid > 0 else g_mid * 0.7)},
                                                     margin_shift=abs(mt) * 0.15, wacc_shift=-0.005)["value"]))
        bear = per_share(P, equity_bridge(P, project({**P, "g": growth_path(g1 * 0.7 if g1 > 0 else g1 * 1.3, g_mid * 0.6 if g_mid > 0 else g_mid * 1.4)},
                                                     margin_shift=-abs(mt) * 0.2, wacc_shift=0.005)["value"]))
        # reverse DCF: the five-year revenue growth the price implies (same margins, cost of capital and fade)
        lo_, hi_ = -0.3, 1.5
        for _ in range(60):
            mid = (lo_ + hi_) / 2
            v = per_share(P, equity_bridge(P, project({**P, "g": growth_path(mid, mid)})["value"]))
            lo_, hi_ = (mid, hi_) if v < price else (lo_, mid)
        implied = (lo_ + hi_) / 2
        base_cagr5 = (math.prod(1 + g for g in P["g"][:5])) ** 0.2 - 1
        mults = [0.6, 0.8, 1.0, 1.2, 1.4]
        wshift = [-0.01, -0.005, 0, 0.005, 0.01]
        grid = [[per_share(P, equity_bridge(P, project({**P, "g": growth_path(g1 * gm if g1 > 0 else g1, g_mid * gm if g_mid > 0 else g_mid)},
                                                       wacc_shift=ws)["value"])) for ws in wshift] for gm in mults]
        vblk.update({"method": "Free cash flow to the firm, 10 years plus stable growth", "status": "ok", "rev0": rev0, "m0": m0, "mt": mt,
                     "own_margin3": own3, "own_margin_yrs": 10 if cyclical else 3, "ind_margin": ind_m, "g1": g1, "g_mid": g_mid, "g_path": P["g"], "s2c": s2c, "own_s2c": own_s2c, "ind_s2c": ind_s2c,
                     "tax0": tax0, "roicT": roicT, "p_fail": p_fail, "fv": fv, "bull": bull, "bear": bear,
                     "implied": {"what": "5-year revenue growth", "v": implied, "base": base_cagr5},
                     "grid": {"rows": [f"{m:.0%} of base growth" for m in mults], "cols": [f"{w * 100:+.1f}%" for w in wshift], "rowsLabel": "Revenue growth",
                              "colsLabel": "Cost of capital", "v": grid},
                     "proj": [{k: r[k] for k in ("y", "g", "rev", "m", "ebit", "nopat", "reinv", "fcff", "wacc")} for r in b["rows"]],
                     "pv": {"fcff": b["pv_fcff"], "tv": b["pv_tv"], "cash": cash, "debt": debt, "equity": eq, "fail_adj": b["value"] * p_fail * 0.7}})
    if vblk.get("fv") is not None and vblk["fv"] <= 0:
        early = (vblk.get("m0") is not None and vblk["m0"] < -0.3)
        vblk.update({"status": "neg", "why": "Early-stage company with large losses: a DCF depends on how big the business can become, which the filings cannot tell us"
                     if early else "In the base case the business is worth less than its debt, so the shares have no DCF value"})
    unc, band = uncertainty(RA, vblk.get("beta_l") or 1, vblk.get("m0"), z)
    ratio = price / vblk["fv"] if vblk.get("fv") and vblk["fv"] > 0 else None
    st = stars(ratio, band) if ratio else None
    vblk.update({"uncertainty": unc, "band": band, "ratio": ratio, "stars": st, "starsTxt": STAR_TXT.get(st) if st else "Not meaningful",
                 "upside": (vblk["fv"] / price - 1) if vblk.get("fv") and price else None})
    # cross-checks
    fwd_eps = info.get("forwardEps")
    cross = []
    if vblk.get("bear") and vblk.get("bull"):
        cross.append({"n": "Our DCF (bear to bull)", "lo": min(vblk["bear"], vblk["bull"]), "hi": max(vblk["bear"], vblk["bull"]), "mid": vblk["fv"]})
    if sector_pe and fwd_eps and fwd_eps > 0:
        cross.append({"n": "Sector forward P/E (25th-75th pct)", "lo": sector_pe[0] * fwd_eps, "hi": sector_pe[2] * fwd_eps, "mid": sector_pe[1] * fwd_eps})
    if info.get("targetLowPrice") and info.get("targetHighPrice"):
        cross.append({"n": f"Analyst targets ({info.get('numberOfAnalystOpinions') or '?'} analysts)", "lo": info["targetLowPrice"], "hi": info["targetHighPrice"],
                      "mid": info.get("targetMeanPrice")})
    if info.get("fiftyTwoWeekLow") and info.get("fiftyTwoWeekHigh"):
        cross.append({"n": "52-week trading range", "lo": info["fiftyTwoWeekLow"], "hi": info["fiftyTwoWeekHigh"], "mid": None})
    vblk["cross"] = cross
    rep["val"] = vblk
    return rep


def scorecard(rep, an, c):
    v = rep.get("val") or {}
    kp = {k["k"]: k for k in (an.get("kpis") or [])}
    RT = ae.ratios(c, "t")
    RA = ae.ratios(c, "a")
    revg, _ = latest(RT.get("revg"))
    om, _ = latest(RT.get("om"))
    roic, _ = latest(RA.get("roic"))
    if roic is None:
        roic, _ = latest(RA.get("roe"))
    nde, _ = latest(RA.get("ndebitda"))
    z = (an.get("altman") or {}).get("z")
    fsc = (an.get("piotroski") or {}).get("score")
    moat = an.get("moat") or {}
    flags = an.get("flags") or []
    acct = [f for f in flags if f["area"] in ("Earnings quality", "Working capital", "Filing warnings", "Margins")]
    fcf, _ = latest(RT.get("fcf"))
    mc = rep.get("mcap")
    fx = (v.get("fx") or 1)
    fcfy = div(fcf * fx, mc) if fcf is not None and mc else None
    dil = (an.get("mgmt") or {}).get("share_change_5y")
    g1 = v.get("g1") if v.get("g1") is not None else v.get("cons_growth")
    S = {}
    S["Value"] = lin(-(v.get("ratio") or 0), -1.6, -0.6) if v.get("ratio") else None
    S["Growth"] = avg(lin(revg, -0.1, 0.4), lin(g1, -0.05, 0.35))
    S["Profitability"] = avg(lin(roic, 0, 0.3), lin(om, 0, 0.4))
    if "excess-return" in (v.get("method") or "").lower():
        # banks and insurers run on leverage by design: judge capital (equity / assets) and earnings quality, not debt / EBITDA or Altman Z
        eq, _ = latest(c.a("eq"))
        ta, _ = latest(c.a("ta"))
        eqta = div(eq, ta)
        roe, _ = latest(RA.get("roe"))
        S["Financial health"] = avg(lin(eqta, 0.04, 0.14) if eqta is not None else None, lin(roe, 0.04, 0.16) if roe is not None else None,
                                    lin(fsc, 2, 8) if fsc is not None else None)
    else:
        S["Financial health"] = avg(lin(z, 1.1, 4.0) if z is not None else None, lin(-nde, -4, 0) if nde is not None else None,
                                    lin(fsc, 2, 8) if fsc is not None else None)
    S["Moat"] = clamp((moat.get("score") or 40) + {"widening": 8, "narrowing": -8}.get(moat.get("trend"), 0), 0, 100) if moat else None
    S["Accounting quality"] = clamp(100 - sum({"high": 30, "med": 12, "low": 4}[f["sev"]] for f in acct), 0, 100)
    S["Shareholder returns"] = avg(lin(fcfy, 0, 0.06), lin(-(dil or 0), -0.1, 0.1))
    return {k: (round(x) if x is not None else None) for k, x in S.items()}


def money(v, cur="USD"):
    if v is None:
        return "n/a"
    sym = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CNY": "¥", "TWD": "NT$", "KRW": "₩", "INR": "₹", "CHF": "CHF ", "CAD": "C$", "DKK": "DKK "}.get(cur, cur + " ")
    a = abs(v)
    s = f"{a / 1e12:.2f}T" if a >= 1e12 else f"{a / 1e9:.1f}B" if a >= 1e9 else f"{a / 1e6:.0f}M" if a >= 1e6 else f"{a:,.0f}"
    return ("-" if v < 0 else "") + sym + s


def pc(x, d=0):
    return "n/a" if x is None else f"{x * 100:.{d}f}%"


def story(rep, an, c):
    S = []
    v = rep.get("val") or {}
    fl = (rep.get("flow") or {}).get("annual") or {}
    fq = (rep.get("flow") or {}).get("quarter") or {}
    cur = rep.get("fin_cur") or "USD"
    RT = ae.ratios(c, "t")
    rev, _ = latest(RT.get("rev"))
    revg, _ = latest(RT.get("revg"))
    om_s = RT.get("om") or []
    om, io_ = latest(om_s)
    om1 = om_s[io_ - 4] if io_ is not None and io_ >= 4 else None
    med = an.get("sectorMed") or {}
    if rev:
        cmp_ = ""
        if revg is not None and med.get("revg") is not None:
            cmp_ = f", {'faster' if revg > med['revg'] else 'slower'} than the {an.get('grpLabel', 'sector').lower()} median of {pc(med['revg'])}"
        if revg is not None:
            gtxt = f", {'up' if revg >= 0 else 'down'} {pc(abs(revg))} on a year earlier{cmp_}"
            gt = revg
        elif fq.get("rev_yoy") is not None:
            gt = fq["rev_yoy"]
            gtxt = f"; the latest quarter ({fq.get('label', '')}) was {'up' if gt >= 0 else 'down'} {pc(abs(gt))} on a year earlier"
        else:
            gt, gtxt = None, ""
        S.append({"icon": "growth", "tone": "neutral" if gt is None else "good" if gt > 0.1 else "bad" if gt < 0 else "neutral",
                  "h": "Growth", "t": f"Revenue was {money(rev, cur)} over the last 12 months{gtxt}."})
    segs = fl.get("segs") or fq.get("segs")
    if segs:
        tot = sum(s["v"] for s in segs) or 1
        top = max(segs, key=lambda s: s["v"])
        fast = max((s for s in segs if s.get("yoy") is not None and s["v"] / tot > 0.05), key=lambda s: s["yoy"], default=None)
        t = f"{top['n']} brings in {pc(top['v'] / tot)} of revenue"
        if top.get("yoy") is not None:
            t += f" and grew {pc(top['yoy'])} last year"
        if fast and fast["n"] != top["n"]:
            t += f"; {fast['n']} is growing fastest ({pc(fast['yoy'])})"
        S.append({"icon": "mix", "tone": "neutral", "h": "Where the money comes from", "t": t + "."})
    if om is not None:
        ch = (om - om1) if om1 is not None else None
        t = f"Keeps {om * 100:.0f} cents of operating profit from each dollar of sales"
        if ch is not None:
            t += f", {'up' if ch >= 0 else 'down'} {abs(ch) * 100:.1f} points on a year ago"
        if med.get("om") is not None:
            t += f" (sector median {med['om'] * 100:.0f} cents)"
        S.append({"icon": "margin", "tone": "good" if (ch or 0) > 0.01 else "bad" if (ch or 0) < -0.01 else "neutral", "h": "Profitability", "t": t + "."})
    geo = rep.get("geo")
    if geo and geo.get("rows"):
        top = geo["rows"][0]
        home_rows = [r for r in geo["rows"] if re.search(r"united states|^u\.?s|domestic", r["n"], re.I)]
        abroad = 1 - sum(r["w"] for r in home_rows) if home_rows else None
        t = f"Biggest market: {top['n']} ({pc(top['w'])} of revenue)"
        if abroad is not None and rep.get("home") == "United States":
            t += f"; {pc(abroad)} comes from outside the US"
        t += f". Revenue-weighted equity risk premium {pc(geo['erp'], 1)} against {pc(M_ERP, 1)} for a mature market."
        S.append({"icon": "globe", "tone": "bad" if geo["erp"] - M_ERP > 0.015 else "neutral", "h": "Country exposure", "t": t})
    cc = rep.get("conc") or {}
    if cc.get("top") is not None:
        n_big = len([x for x in cc.get("customers", []) if x["pct"] >= 10 and re.search(r"revenue|sales", x.get("bench") or "", re.I)])
        t = f"Largest customer is about {cc['top']:.0f}% of revenue"
        if n_big > 1:
            t += f"; {n_big} customers are each 10% or more"
        S.append({"icon": "customers", "tone": "bad" if cc.get("level") == "High" else "neutral", "h": f"Customer concentration: {cc.get('level', '').lower()}", "t": t + "."})
    if cc.get("sup_named") or cc.get("sup_text"):
        t = "Depends on outside suppliers" + (f", named in the annual report: {', '.join(cc['sup_named'][:5])}" if cc.get("sup_named") else
                                              "; the annual report describes sole- or limited-source parts") + "."
        S.append({"icon": "supply", "tone": "neutral", "h": "Supply chain", "t": t})
    mo = an.get("moat") or {}
    cy = an.get("cycle") or {}
    if mo.get("score") is not None:
        S.append({"icon": "moat", "tone": "good" if mo.get("trend") == "widening" else "bad" if mo.get("trend") == "narrowing" else "neutral",
                  "h": f"Moat {mo.get('trend') or ''}".strip(), "t": f"Moat score {mo['score']:.0f}/100 from return on capital, its stability, gross margin and share of sector revenue"
                  + (f"; capital cycle: {cy['phase'].split(':')[0].lower()}." if cy.get("phase") else ".")})
    F = an.get("flags") or []
    hi = [f for f in F if f["sev"] == "high"]
    if F:
        S.append({"icon": "flag", "tone": "bad" if hi else "neutral", "h": f"{len(hi)} serious, {len([f for f in F if f['sev'] == 'med'])} moderate accounting or filing flags",
                  "t": (hi[0]["msg"] if hi else F[0]["msg"]) + "."})
    if v.get("status") == "ok" and v.get("fv"):
        up = v["upside"]
        t = f"Base-case fair value {money(v['fv'], rep.get('cur'))[0:]} a share against {money(rep['price'], rep.get('cur'))}: " \
            f"{'upside' if up >= 0 else 'downside'} of {pc(abs(up))}."
        imp = v.get("implied") or {}
        if imp.get("v") is not None:
            if imp["what"] == "ROE":
                t += f" The price implies a return on equity near {pc(imp['v'])} (now {pc(imp['base'])})."
            else:
                t += f" The price implies revenue growing about {pc(imp['v'])} a year for five years; our base case has {pc(imp['base'])}."
        S.append({"icon": "value", "tone": "good" if (v.get("stars") or 3) >= 4 else "bad" if (v.get("stars") or 3) <= 2 else "neutral",
                  "h": v.get("starsTxt", "Valuation"), "t": t})
    return S


def main():
    uni = (jload(SEC / "universe.json", {}) or {}).get("companies", [])
    ans = {}
    for u in uni:
        a = jload(SEC / "an" / f"{u['t']}.json")
        if a:
            ans[u["t"]] = a
    # sector forward P/E quartiles from the peer tables
    pe = {}
    for t, a in ans.items():
        vals = sorted(r["fpe"] for r in (a.get("peers") or []) if r.get("fpe") and 0 < r["fpe"] < 150)
        if len(vals) >= 4:
            q = stx.quantiles(vals, n=4)
            pe[a.get("grp")] = (q[0], q[1], q[2])
    index = []
    for u in uni:
        t = u["t"]
        fin = jload(SEC / "fin" / f"{t}.json")
        an = ans.get(t)
        if not fin or not an:
            continue
        try:
            c = ae.Co(t, fin, jload(SEC / "yf" / f"{t}.json"), jload(SEC / "filings" / f"{t}.json"), None)
            det = jload(SEC / "detail" / f"{t}.json")
            rep = value_company(t, c, an, det, pe.get(an.get("grp")))
            rep["score"] = scorecard(rep, an, c)
            rep["story"] = story(rep, an, c)
            rep["summary"] = (c.yf or {}).get("info", {}).get("summary")
            rep["missing"] = [m for m in [
                None if (rep.get("flow", {}).get("annual", {}).get("segs") or rep.get("flow", {}).get("quarter", {}).get("segs")) else "Segment revenue is not tagged in the filing data",
                None if rep.get("geo") else "Revenue by region is not tagged in the filing data",
                None if (rep.get("conc") or {}).get("top") is not None else "No customer above 10% of revenue is tagged or quoted in the annual report",
                "Suppliers' share of raw materials or purchases is rarely disclosed; the annual report's own words are shown instead",
                stale_annual(rep),
            ] if m]
            ae.jdump(OUT / f"{t}.json", rep)
            v = rep.get("val") or {}
            ok = v.get("status") == "ok"
            index.append({"t": t, "fv": v.get("fv") if ok else None, "status": v.get("status"), "price": rep.get("price"), "upside": v.get("upside") if ok else None, "stars": v.get("stars") if ok else None, "unc": v.get("uncertainty"),
                          "wacc": v.get("wacc0") or v.get("ke0"), "implied": (v.get("implied") or {}).get("v"), "score": rep["score"], "grp": an.get("grp"),
                          "custTop": (rep.get("conc") or {}).get("top"), "erp": (rep.get("geo") or {}).get("erp")})
            LOG["n"] += 1
        except Exception as e:
            import traceback
            LOG["errors"].append(f"{t}: {type(e).__name__}: {e} | {traceback.format_exc().splitlines()[-3][:160]}")
    ae.jdump(OUT / "index.json", {"updated": NOW, "rf": RF, "mature_erp": M_ERP, "rows": index})
    LOG["inputs"] = {"rf": RF, "mature_erp": M_ERP, "countries": len(COUNTRIES), "regions": len(REGIONS), "industries": len(IND)}
    LOG_P.write_text(json.dumps(LOG, indent=1, default=str)[:300000])
    print(json.dumps({k: LOG[k] for k in ("n", "inputs")}), len(LOG["errors"]), "errors")


if __name__ == "__main__":
    main()
