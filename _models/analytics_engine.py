"""Analytics layer for the Financials tab (kept under _models/, which the Pages site does not publish).

Reads data/sec/{fin,yf,filings,13f}/<T>.json and writes:
    data/sec/an/<T>.json     per company: sector key metrics with trends, accounting checks (Beneish, Piotroski,
                             Altman, accruals, working capital, dilution, filing warnings), moat read with
                             quantitative five-forces proxies, capital-cycle position, management / capital
                             allocation record, inflections from the 10-Q/10-K data, and a peer table
    data/sec/an/sectors.json one block per sector group: aggregate metrics, capital-cycle phase, members ranked
No network calls; runs in a few seconds after sec_engine.py.
"""
import datetime as dt
import json
import math
import statistics as stx
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEC = ROOT / "data" / "sec"
OUT = SEC / "an"
OUT.mkdir(parents=True, exist_ok=True)
NOW = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
TODAY = dt.date.today()

GROUP_OF_INDUSTRY = {
    "Semiconductors": "semis", "Semiconductor Equipment & Materials": "semis", "Electronic Components": "semis",
    "Software - Infrastructure": "software", "Software - Application": "software", "Information Technology Services": "software",
    "Internet Content & Information": "internet", "Health Information Services": "software", "Internet Retail": "internet",
    "Computer Hardware": "hardware", "Communication Equipment": "hardware", "Consumer Electronics": "hardware",
    "Scientific & Technical Instruments": "hardware",
    "Electrical Equipment & Parts": "power", "Specialty Industrial Machinery": "industrials",
    "Telecom Services": "communication", "Entertainment": "communication", "Advertising Agencies": "communication",
}
GROUP_OF_SECTOR = {"Technology": "software", "Financial Services": "financials", "Healthcare": "healthcare",
                   "Consumer Cyclical": "consumer", "Consumer Defensive": "consumer", "Industrials": "industrials",
                   "Communication Services": "communication", "Energy": "energy", "Basic Materials": "energy",
                   "Utilities": "power", "Real Estate": "realestate"}
POWER_NAMES = {"GEV", "ETN", "VRT", "CEG", "VST", "TLN", "NRG", "OKLO", "SMR"}
AI_INFRA = {"CRWV", "NBIS", "IREN", "WULF", "CORZ", "CIFR", "APLD"}
GROUP_LABEL = {"semis": "Semiconductors", "software": "Software & IT services", "internet": "Internet platforms",
               "hardware": "Hardware & networking", "power": "Power & electrical infrastructure", "aiinfra": "AI cloud & data-center operators",
               "industrials": "Industrials", "financials": "Financials", "healthcare": "Healthcare", "consumer": "Consumer",
               "communication": "Communication", "energy": "Energy & materials", "realestate": "Real estate"}

# key metrics per group: (key, label, kind) kind: pct | x | days
KPI = {
    "semis": [("revg", "Revenue growth", "pct"), ("gm", "Gross margin", "pct"), ("om", "Operating margin", "pct"), ("rndi", "R&D / revenue", "pct"),
              ("dio", "Inventory days", "days"), ("capexi", "Capex / revenue", "pct"), ("fcfm", "FCF margin", "pct"), ("roic", "ROIC", "pct")],
    "software": [("revg", "Revenue growth", "pct"), ("gm", "Gross margin", "pct"), ("om", "Operating margin", "pct"), ("sbci", "SBC / revenue", "pct"),
                 ("fcfm", "FCF margin", "pct"), ("fcfxsbc", "FCF less SBC margin", "pct"), ("r40", "Rule of 40", "pct"), ("defg", "Deferred revenue growth", "pct")],
    "internet": [("revg", "Revenue growth", "pct"), ("om", "Operating margin", "pct"), ("capexi", "Capex / revenue", "pct"), ("capexda", "Capex / D&A", "x"),
                 ("fcfm", "FCF margin", "pct"), ("sbci", "SBC / revenue", "pct"), ("roic", "ROIC", "pct"), ("shy", "Buybacks + dividends / FCF", "pct")],
    "hardware": [("revg", "Revenue growth", "pct"), ("gm", "Gross margin", "pct"), ("om", "Operating margin", "pct"), ("dio", "Inventory days", "days"),
                 ("dso", "Receivable days", "days"), ("fcfm", "FCF margin", "pct"), ("roic", "ROIC", "pct"), ("ccr", "Cash conversion (OCF / NI)", "x")],
    "power": [("revg", "Revenue growth", "pct"), ("om", "Operating margin", "pct"), ("capexi", "Capex / revenue", "pct"), ("capexda", "Capex / D&A", "x"),
              ("ndebitda", "Net debt / EBITDA", "x"), ("icov", "Interest cover (EBIT / interest)", "x"), ("fcfm", "FCF margin", "pct"), ("roic", "ROIC", "pct")],
    "aiinfra": [("revg", "Revenue growth", "pct"), ("om", "Operating margin", "pct"), ("capexi", "Capex / revenue", "pct"), ("capexda", "Capex / D&A", "x"),
                ("ndebitda", "Net debt / EBITDA", "x"), ("icov", "Interest cover (EBIT / interest)", "x"), ("fcfm", "FCF margin", "pct"), ("dil", "Share count growth", "pct")],
    "industrials": [("revg", "Revenue growth", "pct"), ("gm", "Gross margin", "pct"), ("om", "Operating margin", "pct"), ("capexda", "Capex / D&A", "x"),
                    ("roic", "ROIC", "pct"), ("fcfconv", "FCF / net income", "x"), ("ndebitda", "Net debt / EBITDA", "x"), ("dio", "Inventory days", "days")],
    "financials": [("revg", "Revenue growth", "pct"), ("nm", "Net margin", "pct"), ("roe", "Return on equity", "pct"), ("eqta", "Equity / assets", "pct"),
                   ("payout", "Buybacks + dividends / net income", "pct"), ("epsg", "EPS growth", "pct"), ("dil", "Share count growth", "pct")],
    "healthcare": [("revg", "Revenue growth", "pct"), ("gm", "Gross margin", "pct"), ("om", "Operating margin", "pct"), ("rndi", "R&D / revenue", "pct"),
                   ("fcfm", "FCF margin", "pct"), ("ndebitda", "Net debt / EBITDA", "x"), ("roic", "ROIC", "pct"), ("gwta", "Goodwill / assets", "pct")],
    "consumer": [("revg", "Revenue growth", "pct"), ("gm", "Gross margin", "pct"), ("om", "Operating margin", "pct"), ("dio", "Inventory days", "days"),
                 ("roic", "ROIC", "pct"), ("fcfm", "FCF margin", "pct"), ("ndebitda", "Net debt / EBITDA", "x"), ("shy", "Buybacks + dividends / FCF", "pct")],
    "communication": [("revg", "Revenue growth", "pct"), ("om", "Operating margin", "pct"), ("capexi", "Capex / revenue", "pct"), ("fcfm", "FCF margin", "pct"),
                      ("ndebitda", "Net debt / EBITDA", "x"), ("roic", "ROIC", "pct"), ("shy", "Buybacks + dividends / FCF", "pct")],
    "energy": [("revg", "Revenue growth", "pct"), ("om", "Operating margin", "pct"), ("capexda", "Capex / D&A", "x"), ("capexi", "Capex / revenue", "pct"),
               ("fcfm", "FCF margin", "pct"), ("ndebitda", "Net debt / EBITDA", "x"), ("roic", "ROIC", "pct"), ("shy", "Buybacks + dividends / FCF", "pct")],
    "realestate": [("revg", "Revenue growth", "pct"), ("om", "Operating margin", "pct"), ("capexi", "Capex / revenue", "pct"), ("ndebitda", "Net debt / EBITDA", "x"),
                   ("icov", "Interest cover (EBIT / interest)", "x"), ("divocf", "Dividends / operating cash flow", "pct")],
}

# Porter's five forces by group: industry-level read (qualitative), the per-company proxies sit beside it
PORTER = {
    "semis": {"rivalry": "High at the commodity end (memory, analog), low at the leading edge where one or two firms lead each node or architecture.",
              "entry": "Very high barriers: fab and design costs, IP, ecosystems (CUDA-style software lock-in), multi-year customer qualification.",
              "suppliers": "Concentrated: leading-edge foundry, EUV lithography and HBM supply are near-monopolies, so suppliers hold real pricing power.",
              "buyers": "Hyperscalers are large, concentrated buyers designing their own chips; consumer and auto buyers are fragmented.",
              "substitutes": "Custom ASICs versus merchant GPUs; architecture shifts (Arm vs x86) rather than outright substitutes."},
    "software": {"rivalry": "Fragmented with heavy marketing spend; leaders win platform consolidation, point tools get squeezed.",
                 "entry": "Low capital barrier, but switching costs, data gravity and integrations protect incumbents; AI lowers build costs for new entrants.",
                 "suppliers": "Cloud hosting and AI model providers are the key suppliers; their pricing feeds straight into gross margin.",
                 "buyers": "Enterprise buyers consolidate vendors and push seat-based pricing; budget scrutiny lengthens sales cycles.",
                 "substitutes": "AI agents and in-house builds threaten seat-based apps; usage-based pricing is the common response."},
    "internet": {"rivalry": "Winner-take-most in each vertical (search, social, marketplaces, cloud), but platforms increasingly overlap.",
                 "entry": "Network effects, data and capex scale (AI data centers) make entry very hard at scale.",
                 "suppliers": "GPU/accelerator vendors and power are the bottlenecks; content and creators in media.",
                 "buyers": "Advertisers and consumers are fragmented; regulators are the main check on pricing power.",
                 "substitutes": "AI assistants versus search, short video versus social feeds; attention is the contested asset."},
    "hardware": {"rivalry": "Intense in PCs, servers and phones; differentiated in networking and high-end systems.",
                 "entry": "Supply-chain scale and channel relationships are the barriers; ODMs make entry easier for large buyers.",
                 "suppliers": "Component suppliers (GPUs, memory, optics) hold pricing power in tight cycles and squeeze system margins.",
                 "buyers": "Hyperscalers buy direct from ODMs and negotiate hard; enterprise buyers are stickier.",
                 "substitutes": "White-box and in-house designs; cloud in place of on-premise hardware."},
    "power": {"rivalry": "Limited where grid equipment and generation are capacity-constrained; regulated returns cap utilities.",
              "entry": "Permitting, interconnection queues, nuclear licensing and turbine backlogs create multi-year barriers.",
              "suppliers": "Turbines, transformers and switchgear are on long lead times, giving equipment makers pricing power.",
              "buyers": "Data-center buyers sign long-term power deals at premium prices; regulators set utility tariffs.",
              "substitutes": "Behind-the-meter generation, efficiency gains and storage; policy shifts between technologies."},
    "aiinfra": {"rivalry": "Many new GPU cloud entrants compete on price per GPU-hour against hyperscalers.",
                "entry": "Access to GPUs, power and debt financing is the barrier; it eases as supply loosens.",
                "suppliers": "Very concentrated: one dominant accelerator vendor and scarce powered sites.",
                "buyers": "A handful of AI labs and hyperscalers make up most demand, so customer concentration is high.",
                "substitutes": "Hyperscaler capacity and customers' own data centers."},
    "industrials": {"rivalry": "Moderate; installed base and service revenue support pricing for leaders.",
                    "entry": "Engineering know-how, certification and service networks keep entrants out.",
                    "suppliers": "Commodity inputs and components; pass-through clauses limit the squeeze.",
                    "buyers": "Large OEMs and governments negotiate hard but value reliability.",
                    "substitutes": "Electrification and automation shift spend between product lines."},
    "financials": {"rivalry": "High in lending and payments; scale players win on funding cost and technology spend.",
                   "entry": "Regulation and capital requirements protect incumbents; fintechs attack specific niches.",
                   "suppliers": "Depositors and wholesale funding markets; funding cost moves with rates.",
                   "buyers": "Corporate clients shop across banks; retail customers are sticky.",
                   "substitutes": "Private credit, stablecoins and real-time payment rails."},
    "healthcare": {"rivalry": "Patent-protected franchises face little rivalry until exclusivity ends, then prices fall sharply.",
                   "entry": "Regulatory approval, clinical trial cost and distribution create high barriers.",
                   "suppliers": "Limited power; contract manufacturers and API suppliers are mostly fragmented.",
                   "buyers": "Payers, PBMs and governments (price negotiation) hold strong and rising pricing power.",
                   "substitutes": "Generics, biosimilars and new modalities (e.g. GLP-1s reshaping several categories)."},
    "consumer": {"rivalry": "High; brand strength and distribution scale separate winners.",
                 "entry": "Brand and distribution barriers, eroded by e-commerce and private label.",
                 "suppliers": "Commodity input costs swing gross margins; scale buyers push costs back to suppliers.",
                 "buyers": "Consumers switch easily; large retailers squeeze brands.",
                 "substitutes": "Private label, new channels and changing habits (e.g. GLP-1 effects on food and drink)."},
    "communication": {"rivalry": "Telecom is a mature oligopoly; media competes for attention with platforms.",
                      "entry": "Spectrum and network capex block telecom entry; content entry is easier.",
                      "suppliers": "Content owners and network equipment makers.",
                      "buyers": "Consumers are price-sensitive; churn is the key gauge.",
                      "substitutes": "Satellite broadband, streaming in place of pay TV, social video in place of TV."},
    "energy": {"rivalry": "Price-takers on global commodity markets; cost position is the moat.",
               "entry": "Resource access and capital intensity, but high prices always invite new supply.",
               "suppliers": "Oilfield services and equipment gain power late in the cycle.",
               "buyers": "Global commodity buyers; no individual buyer power.",
               "substitutes": "Renewables and electrification over the long run; other commodities at the margin."},
    "realestate": {"rivalry": "Location-specific; data centers compete on powered capacity and interconnection.",
                   "entry": "Land, power and permits; scarce powered capacity is today's barrier.",
                   "suppliers": "Construction, power and equipment costs.",
                   "buyers": "Hyperscale tenants are large and negotiate hard; enterprise tenants pay more for interconnection.",
                   "substitutes": "Tenants' own builds; other locations."},
}


def jload(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def jdump(p, o):
    def clean(x):
        if isinstance(x, float):
            return None if (math.isnan(x) or math.isinf(x)) else round(x, 5)
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items()}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x
    txt = json.dumps(clean(o), separators=(",", ":"))
    try:
        if Path(p).read_text() == txt:
            return
    except Exception:
        pass
    Path(p).write_text(txt)


def div(a, b):
    try:
        if a is None or b is None or b == 0:
            return None
        return a / b
    except Exception:
        return None


def avg(*xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


# ---------------------------------------------------------------- series helpers
class Co:
    def __init__(self, t, fin, yf, fil, own):
        self.t, self.fin, self.yf, self.fil, self.own = t, fin or {}, yf or {}, fil or {}, own or {}
        self.info = (self.yf.get("info") or {})
        self.A = (self.fin.get("annual") or {})
        self.Q = (self.fin.get("quarterly") or {})
        self.cur = self.fin.get("cur") or "USD"

    def a(self, k):
        return list((self.A.get("m") or {}).get(k) or [None] * len(self.A.get("p") or []))

    def q(self, k):
        return list((self.Q.get("m") or {}).get(k) or [None] * len(self.Q.get("p") or []))

    def ttm(self, k):
        """Trailing-four-quarter sums for a flow item, aligned with the quarter list."""
        v = self.q(k)
        return [sum(v[i - 3:i + 1]) if i >= 3 and None not in v[i - 3:i + 1] else None for i in range(len(v))]


def ratios(c, freq):
    """Every derived metric as a list aligned with the period list. freq 'a' uses annual, 't' uses TTM by quarter."""
    if freq == "a":
        g = c.a
        P = c.A.get("p") or []
        lag = 1
        inst = c.a
    else:
        g = c.ttm
        P = c.Q.get("p") or []
        lag = 4
        inst = c.q
    n = len(P)
    rev, cogs, gp, opi, ni, da, sbc, ocf, capex = g("rev"), g("cogs"), g("gp"), g("opi"), g("ni"), g("da"), g("sbc"), g("ocf"), g("capex")
    rnd, bb, dv, tax, pti, intexp = g("rnd"), g("bb"), g("div"), g("tax"), g("pti"), g("intexp")
    cash, sti, std, ltd, eq, ta, inv, recv, gw, defrev = inst("cash"), inst("sti"), inst("std"), inst("ltd"), inst("eq"), inst("ta"), inst("inv"), inst("recv"), inst("gw"), inst("defrev")
    shd = c.a("shd") if freq == "a" else c.q("shd")
    so = inst("so")
    eps = c.a("epsd") if freq == "a" else c.ttm("epsd")
    gp = [x if x is not None else (r - k if r is not None and k is not None else None) for x, r, k in zip(gp, rev, cogs)]
    R = {}
    R["rev"] = rev
    R["revg"] = [div(rev[i], rev[i - lag]) - 1 if i >= lag and div(rev[i], rev[i - lag]) is not None and rev[i - lag] > 0 else None for i in range(n)]
    R["epsg"] = [div(eps[i], abs(eps[i - lag])) - 1 if i >= lag and eps[i] is not None and eps[i - lag] not in (None, 0) else None for i in range(n)]
    R["gm"] = [div(a, b) for a, b in zip(gp, rev)]
    R["om"] = [div(a, b) for a, b in zip(opi, rev)]
    R["nm"] = [div(a, b) for a, b in zip(ni, rev)]
    R["rndi"] = [div(a, b) for a, b in zip(rnd, rev)]
    R["sbci"] = [div(a, b) for a, b in zip(sbc, rev)]
    fcf = [a - b if a is not None and b is not None else None for a, b in zip(ocf, capex)]
    R["fcf"] = fcf
    R["fcfm"] = [div(a, b) for a, b in zip(fcf, rev)]
    R["fcfxsbc"] = [div(a - s, b) if a is not None and s is not None else None for a, s, b in zip(fcf, sbc, rev)]
    R["r40"] = [a + b if a is not None and b is not None else None for a, b in zip(R["revg"], R["fcfm"])]
    R["capexi"] = [div(a, b) for a, b in zip(capex, rev)]
    R["capexda"] = [div(a, b) for a, b in zip(capex, da)]
    R["ccr"] = [div(a, b) if b and b > 0 else None for a, b in zip(ocf, ni)]
    R["fcfconv"] = [div(a, b) if b and b > 0 else None for a, b in zip(fcf, ni)]
    cogs2 = [k if k is not None else (r - p if r is not None and p is not None else None) for k, r, p in zip(cogs, rev, gp)]
    R["dio"] = [div(a, b) * 365 if div(a, b) is not None else None for a, b in zip(inv, cogs2)]
    R["dso"] = [div(a, b) * 365 if div(a, b) is not None else None for a, b in zip(recv, rev)]
    debt = [(a or 0) + (b or 0) if (a is not None or b is not None) else None for a, b in zip(std, ltd)]
    netdebt = [d - (c1 or 0) - (s1 or 0) if d is not None else None for d, c1, s1 in zip(debt, cash, sti)]
    ebitda = [a + b if a is not None and b is not None else None for a, b in zip(opi, da)]
    R["netdebt"] = netdebt
    R["ebitda"] = ebitda
    R["ndebitda"] = [div(a, b) if b and b > 0 else None for a, b in zip(netdebt, ebitda)]
    R["icov"] = [div(a, b) if b and b > 0 else None for a, b in zip(opi, intexp)]
    taxr = [min(max(div(t, p), 0), 0.35) if div(t, p) is not None and p and p > 0 else 0.21 for t, p in zip(tax, pti)]
    nopat = [o * (1 - r) if o is not None else None for o, r in zip(opi, taxr)]
    ic = [(e or 0) + (d or 0) - (c1 or 0) - (s1 or 0) if e is not None else None for e, d, c1, s1 in zip(eq, debt, cash, sti)]
    R["nopat"], R["ic"] = nopat, ic
    def _roic(i):
        a, b = nopat[i], ic[i]
        if a is None or b is None or b <= 0:
            return None
        icav = avg(b, ic[i - lag] if i >= lag else None)
        # not meaningful when invested capital is negative or tiny next to revenue (cash-rich or negative-equity firms)
        if icav is None or icav <= 0 or (rev[i] and icav < 0.10 * abs(rev[i])):
            return None
        return div(a, icav)
    R["roic"] = [_roic(i) for i in range(len(nopat))]
    R["roe"] = [div(a, avg(b, eq[i - lag] if i >= lag else None)) if b and b > 0 else None for i, (a, b) in enumerate(zip(ni, eq))]
    R["eqta"] = [div(a, b) for a, b in zip(eq, ta)]
    R["gwta"] = [div(a, b) for a, b in zip(gw, ta)]
    ret = [(a or 0) + (b or 0) if (a is not None or b is not None) else None for a, b in zip(bb, dv)]
    R["ret"] = ret
    R["payout"] = [div(a, b) if b and b > 0 else None for a, b in zip(ret, ni)]
    R["shy"] = [div(a, b) if b and b > 0 else None for a, b in zip(ret, fcf)]
    R["divocf"] = [div(a, b) if b and b > 0 else None for a, b in zip(dv, ocf)]
    sh = [a if a is not None else b for a, b in zip(shd, so)]
    R["dil"] = [div(sh[i], sh[i - lag]) - 1 if i >= lag and sh[i] and sh[i - lag] else None for i in range(n)]
    R["defg"] = [div(defrev[i], defrev[i - lag]) - 1 if i >= lag and defrev[i] and defrev[i - lag] else None for i in range(n)]
    R["assetg"] = [div(ta[i], ta[i - lag]) - 1 if i >= lag and ta[i] and ta[i - lag] else None for i in range(n)]
    R["capexg"] = [div(capex[i], capex[i - lag]) - 1 if i >= lag and capex[i] and capex[i - lag] else None for i in range(n)]
    R["labels"] = [p.get("label") for p in P]
    R["ends"] = [p.get("end") for p in P]
    return R


def last_idx(s):
    for i in range(len(s) - 1, -1, -1):
        if s[i] is not None:
            return i
    return None


def group_of(t, info):
    if t in AI_INFRA:
        return "aiinfra"
    if t in POWER_NAMES:
        return "power"
    ind, sec = info.get("industry"), info.get("sector")
    if ind and ind.startswith("REIT"):
        return "realestate"
    if ind in GROUP_OF_INDUSTRY:
        return GROUP_OF_INDUSTRY[ind]
    return GROUP_OF_SECTOR.get(sec, "industrials")


# ---------------------------------------------------------------- key metrics with trend
def kpis(c, grp, RT, RA):
    out = []
    for key, label, kind in KPI[grp]:
        s = RT.get(key) or []
        i = last_idx(s)
        src = "ttm"
        if i is None or (key in ("dio", "dso") and False):
            s = RA.get(key) or []
            i = last_idx(s)
            src = "annual"
        if i is None:
            continue
        lag = 4 if src == "ttm" else 1
        v = s[i]
        y1 = s[i - lag] if i >= lag else None
        y3 = s[i - 3 * lag] if i >= 3 * lag else None
        hist = [x for x in (RA.get(key) or []) if x is not None]
        pctl = None
        if len(hist) >= 4:
            pctl = sum(1 for x in hist if x <= v) / len(hist)
        spark = s[max(0, i - 11):i + 1]
        lab = (RT if src == "ttm" else RA)["labels"][max(0, i - 11):i + 1]
        out.append({"k": key, "l": label, "kind": kind, "v": v, "y1": y1, "y3": y3, "pctl10y": pctl, "src": src,
                    "asof": (RT if src == "ttm" else RA)["labels"][i], "spark": spark, "sparkL": lab})
    return out


# ---------------------------------------------------------------- accounting checks
def beneish(c, RA, i):
    """Beneish M-score for annual index i vs i-1."""
    if i is None or i < 1:
        return None
    a = lambda k: c.a(k)
    rev, recv, gp, ca, ppe, ta, da, sga, ni, ocf, cl, ltd = (a(k) for k in ("rev", "recv", "gp", "ca", "ppe", "ta", "da", "sga", "ni", "ocf", "cl", "ltd"))
    cogs = a("cogs")
    gp = [g if g is not None else (r - k if r is not None and k is not None else None) for g, r, k in zip(gp, rev, cogs)]
    j = i - 1
    try:
        dsri = div(div(recv[i], rev[i]), div(recv[j], rev[j]))
        gmi = div(div(gp[j], rev[j]), div(gp[i], rev[i]))
        aqi = div(1 - div(ca[i] + ppe[i], ta[i]), 1 - div(ca[j] + ppe[j], ta[j]))
        sgi = div(rev[i], rev[j])
        depi = div(div(da[j], da[j] + ppe[j]), div(da[i], da[i] + ppe[i]))
        sgai = div(div(sga[i], rev[i]), div(sga[j], rev[j]))
        tata = div(ni[i] - ocf[i], ta[i])
        lvgi = div(div((cl[i] or 0) + (ltd[i] or 0), ta[i]), div((cl[j] or 0) + (ltd[j] or 0), ta[j]))
    except Exception:
        return None
    parts = {"DSRI": dsri, "GMI": gmi, "AQI": aqi, "SGI": sgi, "DEPI": depi, "SGAI": sgai, "TATA": tata, "LVGI": lvgi}
    w = {"DSRI": .92, "GMI": .528, "AQI": .404, "SGI": .892, "DEPI": .115, "SGAI": -.172, "TATA": 4.679, "LVGI": -.327}
    have = {k: v for k, v in parts.items() if v is not None}
    if len(have) < 6 or "TATA" not in have or "SGI" not in have:
        return None
    neutral = {"DSRI": 1, "GMI": 1, "AQI": 1, "SGI": 1, "DEPI": 1, "SGAI": 1, "TATA": 0, "LVGI": 1}
    m = -4.84 + sum(w[k] * (have.get(k, neutral[k])) for k in w)
    return {"m": m, "parts": parts, "fy": RA["labels"][i], "missing": [k for k in parts if parts[k] is None]}


def piotroski(c, RA, i):
    if i is None or i < 1:
        return None
    j = i - 1
    ni, ta, ocf, ltd, ca, cl, rev = (c.a(k) for k in ("ni", "ta", "ocf", "ltd", "ca", "cl", "rev"))
    sh = [a if a is not None else b for a, b in zip(c.a("shd"), c.a("so"))]
    roa = lambda k: div(ni[k], ta[k])
    tests = {
        "Positive return on assets": (roa(i) or 0) > 0 if roa(i) is not None else None,
        "Positive operating cash flow": ocf[i] > 0 if ocf[i] is not None else None,
        "Return on assets improved": roa(i) > roa(j) if roa(i) is not None and roa(j) is not None else None,
        "Cash flow above net income": ocf[i] > ni[i] if ocf[i] is not None and ni[i] is not None else None,
        "Lower long-term debt / assets": div(ltd[i] or 0, ta[i]) <= div(ltd[j] or 0, ta[j]) if ta[i] and ta[j] else None,
        "Higher current ratio": div(ca[i], cl[i]) > div(ca[j], cl[j]) if div(ca[i], cl[i]) is not None and div(ca[j], cl[j]) is not None else None,
        "No net share issuance": sh[i] <= sh[j] * 1.005 if sh[i] and sh[j] else None,
        "Gross margin improved": RA["gm"][i] > RA["gm"][j] if RA["gm"][i] is not None and RA["gm"][j] is not None else None,
        "Asset turnover improved": div(rev[i], ta[i]) > div(rev[j], ta[j]) if div(rev[i], ta[i]) is not None and div(rev[j], ta[j]) is not None else None,
    }
    known = {k: v for k, v in tests.items() if v is not None}
    if len(known) < 6:
        return None
    return {"score": sum(1 for v in known.values() if v), "of": len(known), "tests": tests, "fy": RA["labels"][i]}


def altman(c, RA, i):
    if i is None:
        return None
    ca, cl, re_, ta, tl, rev, opi = (c.a(k)[i] for k in ("ca", "cl", "re", "ta", "tl", "rev", "opi"))
    mve = c.info.get("marketCap") if c.cur == "USD" else None
    if not ta or ca is None or cl is None or opi is None or rev is None or not tl:
        return None
    z = 1.2 * (ca - cl) / ta + 1.4 * ((re_ or 0) / ta) + 3.3 * opi / ta + 1.0 * rev / ta
    if mve:
        z += 0.6 * mve / tl
    else:
        eq = c.a("eq")[i]
        if eq is None:
            return None
        z += 0.6 * eq / tl
    return {"z": z, "market_value": bool(mve), "fy": RA["labels"][i]}


def company_adj(t, fin):
    """Company-published adjusted EBITDA (hand-kept in company_ebitda.json). Usable only while it covers the latest quarter on file."""
    m = (jload(Path(__file__).resolve().parent / "company_ebitda.json", {}) or {}).get(t)
    if not m:
        return None
    if m.get("none"):
        return {"none": m["none"]}
    ends = [p.get("end") for p in ((fin.get("quarterly") or {}).get("p") or []) if p.get("end")]
    if not ends or max(ends) != m["qtr"]:
        return None
    ttm = m["fy"] + m["ytd"] - m["ytd_prior"]
    y1 = m["netdebt_y1"] / m["ttm_y1"] if m.get("ttm_y1") and m.get("netdebt_y1") else None
    return {"ebitda": ttm * 1e6, "netdebt": m["netdebt"] * 1e6, "x": m["netdebt"] / ttm, "x_y1": y1, "qtr": m["qtr"], "note": m.get("note"), "src": m.get("src")}


def flags(c, grp, RA, RT, fil):
    F = []
    add = lambda sev, area, msg, val=None: F.append({"sev": sev, "area": area, "msg": msg, "v": val})
    i = last_idx(RA["rev"])
    fin = grp == "financials"
    if i is not None and i >= 1:
        ni, ocf, ta = c.a("ni"), c.a("ocf"), c.a("ta")
        acc = div((ni[i] or 0) - (ocf[i] or 0), avg(ta[i], ta[i - 1])) if ni[i] is not None and ocf[i] is not None else None
        if acc is not None and not fin:
            if acc > 0.10:
                add("high", "Earnings quality", f"Accruals are {acc*100:.0f}% of assets: profits well ahead of cash", acc)
            elif acc > 0.05:
                add("med", "Earnings quality", f"Accruals are {acc*100:.0f}% of assets", acc)
        ccr = RA["ccr"]
        if not fin and i >= 1 and ccr[i] is not None and ccr[i - 1] is not None and ccr[i] < 0.8 and ccr[i - 1] < 0.8:
            add("med", "Earnings quality", f"Operating cash flow under 80% of net income two years running ({ccr[i]:.2f}x)", ccr[i])
        rg = RA["revg"][i]
        recv = c.a("recv")
        if recv[i] and recv[i - 1] and rg is not None and not fin:
            rcg = recv[i] / recv[i - 1] - 1
            if rcg - rg > 0.15:
                add("med", "Working capital", f"Receivables up {rcg*100:.0f}% vs revenue {rg*100:+.0f}%: possible pull-forward or slower collection", rcg - rg)
        inv = c.a("inv")
        if inv[i] and inv[i - 1] and rg is not None and not fin:
            ig = inv[i] / inv[i - 1] - 1
            if ig - rg > 0.20:
                add("med", "Working capital", f"Inventory up {ig*100:.0f}% vs revenue {rg*100:+.0f}%: demand or obsolescence risk", ig - rg)
        gm = RA["gm"]
        if gm[i] is not None and gm[i - 1] is not None and gm[i - 1] - gm[i] > 0.03:
            add("med", "Margins", f"Gross margin down {(gm[i-1]-gm[i])*100:.1f} points year on year", gm[i] - gm[i - 1])
        sbci = RA["sbci"][i]
        fcf = RA["fcf"][i]
        sbc = c.a("sbc")[i]
        if sbci is not None and sbci > 0.15:
            add("med", "Dilution", f"Stock pay is {sbci*100:.0f}% of revenue", sbci)
        if sbc and fcf and fcf > 0 and sbc / fcf > 0.5:
            add("med", "Dilution", f"Stock pay equals {sbc/fcf*100:.0f}% of free cash flow", sbc / fcf)
        sh = [a if a is not None else b for a, b in zip(c.a("shd"), c.a("so"))]
        if i >= 3 and sh[i] and sh[i - 3]:
            d3 = (sh[i] / sh[i - 3]) ** (1 / 3) - 1
            bb3 = sum(x or 0 for x in c.a("bb")[i - 2:i + 1])
            if d3 > 0.02:
                add("med" if bb3 else "low", "Dilution", f"Share count up {d3*100:.1f}% a year over 3 years" + (" despite buybacks" if bb3 else ""), d3)
        gwta = RA["gwta"][i]
        if gwta is not None and gwta > 0.4 and not fin:
            add("low", "Balance sheet", f"Goodwill is {gwta*100:.0f}% of assets: acquisition-heavy, impairment risk", gwta)
        imp = c.a("gwimp")[i]
        if imp and imp > 0:
            add("med", "Balance sheet", f"Goodwill impairment of {imp/1e9:.2f}bn in {RA['labels'][i]}", imp)
        nd = RA["ndebitda"][i]
        adj = company_adj(c.t, c.fin) or {}
        if adj.get("x") is not None:
            if adj["x"] > 3 and not fin:
                add("high" if adj["x"] > 4.5 else "med", "Leverage", f"Net debt is {adj['x']:.1f}x company-adjusted EBITDA (last 12 months)", adj["x"])
        elif nd is not None and nd > 3 and not fin:
            add("high" if nd > 4.5 else "med", "Leverage", f"Net debt is {nd:.1f}x EBITDA", nd)
        ic = RA["icov"][i]
        if ic is not None and ic < 4 and not fin:
            add("high" if ic < 2 else "med", "Leverage", (f"Operating profit covers interest only {ic:.1f}x" if ic > 0 else "Operating loss: nothing covers interest from operations")
                + (" (reported profit, which includes hedge swings)" if adj.get("x") is not None else ""), ic)
        bbv = c.a("bb")[i] or 0
        iss, rep = c.a("debtiss")[i] or 0, c.a("debtrep")[i] or 0
        if fcf is not None and bbv > max(fcf, 0) * 1.1 and iss > rep and bbv > 0 and not fin:
            add("med", "Capital allocation", "Buybacks exceeded free cash flow while net borrowing rose: debt-funded buybacks", bbv - (fcf or 0))
        if RA["capexda"][i] is not None and RA["capexda"][i] > 3 and not fin:
            add("low", "Capital cycle", f"Capex is {RA['capexda'][i]:.1f}x depreciation: heavy investment, returns not yet proven", RA["capexda"][i])
    # filing warnings from EDGAR
    rows = (fil or {}).get("f") or []
    cut3 = (TODAY - dt.timedelta(days=3 * 365)).isoformat()
    cut2 = (TODAY - dt.timedelta(days=2 * 365)).isoformat()
    late = [r for r in rows if r[1] in ("NT 10-K", "NT 10-Q", "NT 20-F") and r[0] >= cut3]
    if late:
        add("high", "Filing warnings", f"Late-filing notice ({late[0][1]}) on {late[0][0]}" + (f", {len(late)} in 3 years" if len(late) > 1 else ""), len(late))
    am = [r for r in rows if r[1] in ("10-K/A", "10-Q/A", "20-F/A") and r[0] >= cut3]
    if am:
        add("low", "Filing warnings", f"{len(am)} amended annual or quarterly report(s) in 3 years (latest {am[0][0]})", len(am))
    aud = [r for r in rows if r[1].startswith("8-K") and "4.01" in (r[3] or "") and r[0] >= cut3]
    if aud:
        add("high", "Filing warnings", f"Auditor change disclosed on {aud[0][0]} (8-K item 4.01)", len(aud))
    nonrel = [r for r in rows if r[1].startswith("8-K") and "4.02" in (r[3] or "")]
    if nonrel:
        add("high", "Filing warnings", f"Past financials withdrawn as unreliable on {nonrel[0][0]} (8-K item 4.02)", len(nonrel))
    mgmt = [r for r in rows if r[1].startswith("8-K") and "5.02" in (r[3] or "") and r[0] >= cut2]
    if len(mgmt) >= 4:
        add("low", "Management", f"{len(mgmt)} officer or director change filings in 2 years", len(mgmt))
    return F, len(mgmt)


# ---------------------------------------------------------------- moat, capital cycle, management, inflections
def stdev(xs):
    xs = [x for x in xs if x is not None]
    return stx.pstdev(xs) if len(xs) >= 3 else None


def moat(c, RA, peers_share):
    roic, gm = RA["roic"], RA["gm"]
    if all(x is None for x in roic):
        roic = RA["roe"]  # banks and insurers: return on equity in place of ROIC
    n = len(roic)
    if n < 4:
        return None
    rec, old = slice(max(0, n - 3), n), slice(max(0, n - 6), max(0, n - 3))

    def score(sl):
        r = [x for x in roic[sl] if x is not None]
        g = [x for x in gm[sl] if x is not None]
        if not r:
            return None
        lvl = min(max(sum(r) / len(r) / 0.25, 0), 1.2)
        stab = 1 - min((stdev(roic[sl]) or 0) / 0.10, 1) if len(r) >= 2 else 0.5
        gml = min(max((sum(g) / len(g)) / 0.6, 0), 1.2) if g else 0.5
        return 100 * (0.5 * lvl + 0.2 * stab + 0.3 * gml) / 1.2
    s_now, s_old = score(rec), score(old)
    share_now, share_old = peers_share
    trend = None
    if s_now is not None and s_old is not None:
        d = s_now - s_old + (20 * (share_now - share_old) / max(share_old, 1e-9) * 0.25 if share_now and share_old else 0)
        trend = "widening" if d > 4 else "narrowing" if d < -4 else "stable"
    return {"score": s_now, "score_3y_ago": s_old, "trend": trend,
            "roic_avg3": avg(*[x for x in roic[rec]]), "roic_avg_prior3": avg(*[x for x in roic[old]]) if old.stop > old.start else None,
            "gm_avg3": avg(*[x for x in gm[rec]]), "gm_avg_prior3": avg(*[x for x in gm[old]]) if old.stop > old.start else None,
            "share_now": share_now, "share_3y_ago": share_old}


def forces(c, RA, grp_med):
    """Per-company proxies for each force (higher = the force is weaker against the company = better)."""
    i = last_idx(RA["rev"])
    if i is None:
        return {}
    j = i - 3 if i >= 3 else None
    out = {}
    gm, dso, rndi, capexi, revg = RA["gm"], RA["dso"], RA["rndi"], RA["capexi"], RA["revg"]
    if gm[i] is not None:
        out["suppliers"] = {"proxy": "Gross margin and its 3-year change", "v": gm[i], "chg": (gm[i] - gm[j]) if j is not None and gm[j] is not None else None,
                            "read": "pricing power over input costs" if j is not None and gm[j] is not None and gm[i] >= gm[j] else "input costs squeezing margin" if j is not None and gm[j] is not None else None}
    if dso[i] is not None:
        out["buyers"] = {"proxy": "Receivable days and 3-year change", "v": dso[i], "chg": (dso[i] - dso[j]) if j is not None and dso[j] is not None else None,
                         "read": "customers paying faster" if j is not None and dso[j] is not None and dso[i] <= dso[j] else "customers stretching payment" if j is not None and dso[j] is not None else None}
    om = RA["om"][i]
    if om is not None and grp_med.get("om") is not None:
        out["rivalry"] = {"proxy": "Operating margin vs sector median", "v": om, "chg": om - grp_med["om"],
                          "read": "earns above peers" if om > grp_med["om"] else "earns below peers"}
    bar = (rndi[i] or 0) + (capexi[i] or 0)
    if bar:
        med = (grp_med.get("rndi") or 0) + (grp_med.get("capexi") or 0)
        out["entry"] = {"proxy": "R&D plus capex as % of revenue vs sector median (spend a new entrant must match)", "v": bar, "chg": bar - med if med else None,
                        "read": "spends more than peers to stay ahead" if med and bar > med else "spends less than peers" if med else None}
    if revg[i] is not None and grp_med.get("revg") is not None:
        out["substitutes"] = {"proxy": "Revenue growth vs sector median", "v": revg[i], "chg": revg[i] - grp_med["revg"],
                              "read": "taking share" if revg[i] > grp_med["revg"] else "losing share to rivals or substitutes"}
    return out


def capital_cycle(RA):
    n = len(RA["rev"])
    i = last_idx(RA["capexi"])
    if i is None or i < 3:
        return None
    ci = [x for x in RA["capexi"][:i + 1] if x is not None]
    hi = len(ci) >= 5 and RA["capexi"][i] > stx.median(ci) * 1.15
    lo = len(ci) >= 5 and RA["capexi"][i] < stx.median(ci) * 0.85
    roic = RA["roic"]
    r_now = avg(*roic[max(0, i - 1):i + 1])
    r_then = avg(*roic[max(0, i - 4):max(0, i - 2)])
    rising = r_now is not None and r_then is not None and r_now > r_then
    ag3 = None
    ta = RA.get("ta_raw")
    if RA["assetg"][i] is not None:
        g = [x for x in RA["assetg"][max(0, i - 2):i + 1] if x is not None]
        ag3 = (math.prod(1 + x for x in g)) ** (1 / len(g)) - 1 if g else None
    cg3 = None
    g = [x for x in RA["capexg"][max(0, i - 2):i + 1] if x is not None]
    if g:
        cg3 = (math.prod(max(1 + x, 0.01) for x in g)) ** (1 / len(g)) - 1
    if hi and not rising:
        phase, tone = "Late investment boom: capex high and returns fading", "red"
    elif hi and rising:
        phase, tone = "Investment phase: capex high, returns still rising", "amber"
    elif lo and rising:
        phase, tone = "Capital discipline: capex low, returns rising", "green"
    elif lo and not rising:
        phase, tone = "Retrenchment: capex cut while returns are weak", "amber"
    else:
        phase, tone = ("Normal investment, returns rising" if rising else "Normal investment, returns easing"), ("green" if rising else "amber")
    return {"phase": phase, "tone": tone, "capexi": RA["capexi"][i], "capexi_median": stx.median(ci) if ci else None, "capexda": RA["capexda"][i],
            "asset_growth_3y": ag3, "capex_growth_3y": cg3, "roic_now": r_now, "roic_3y_ago": r_then, "fy": RA["labels"][i]}


def management(c, RA, yfx, mgmt_changes):
    out = {}
    nopat, ic = RA["nopat"], RA["ic"]
    i = last_idx(nopat)
    if i is not None and i >= 5 and nopat[i - 5] is not None and ic[i] and ic[i - 5]:
        dic = ic[i] - ic[i - 5]
        out["incremental_roic_5y"] = div(nopat[i] - nopat[i - 5], dic) if dic > 0 else None
        out["invested_capital_change_5y"] = dic
    bb = c.a("bb")
    sh = [a if a is not None else b for a, b in zip(c.a("shd"), c.a("so"))]
    j = last_idx(sh)
    if j is not None and j >= 5 and sh[j - 5]:
        spent = sum(x or 0 for x in bb[j - 4:j + 1])
        retired = sh[j - 5] - sh[j]
        out["buybacks_5y"] = spent
        out["share_change_5y"] = sh[j] / sh[j - 5] - 1
        px = c.info.get("currentPrice")
        if retired > 0 and spent > 0 and c.cur == "USD":
            avgp = spent / retired
            out["implied_buyback_price"] = avgp
            out["buyback_value_vs_now"] = (px / avgp - 1) if px else None
        sbc5 = sum(x or 0 for x in c.a("sbc")[j - 4:j + 1])
        out["sbc_offset_share"] = div(sbc5, spent) if spent else None
    E = [r for r in (yfx or {}).get("earnings", []) if r.get("act") is not None and r.get("est") is not None]
    if E:
        out["beat_rate"] = sum(1 for r in E if r["act"] >= r["est"]) / len(E)
        out["beats_n"] = len(E)
        s = [r.get("sur") for r in E if r.get("sur") is not None]
        out["median_surprise_pct"] = stx.median(s) if s else None
    acq = c.a("acq")
    imp = c.a("gwimp")
    k = last_idx(RA["rev"])
    if k is not None:
        out["acquisitions_5y"] = sum(x or 0 for x in acq[max(0, k - 4):k + 1])
        out["goodwill_impairments_5y"] = sum(x or 0 for x in imp[max(0, k - 4):k + 1])
    out["officer_changes_2y"] = mgmt_changes
    return out


def inflections(c, RT, Rq):
    """Turns in the quarterly data: growth acceleration, margin turns, FCF sign, capex steps, inventory builds,
    buyback starts/stops, debt jumps, share count moves. Returns newest first."""
    ev = []
    L = Rq["labels"]
    n = len(L)
    yoy = Rq["revg"]
    for i in range(6, n):
        a, b, c0 = yoy[i], yoy[i - 1], yoy[i - 2]
        if None in (a, b, c0):
            continue
        if a > b > c0 and yoy[i - 3] is not None and yoy[i - 3] > c0 and a - c0 > 0.05:
            ev.append((i, "Growth", f"Revenue growth re-accelerating: {c0*100:.0f}% → {b*100:.0f}% → {a*100:.0f}% year on year", "up"))
        if a < b < c0 and yoy[i - 3] is not None and yoy[i - 3] < c0 and c0 - a > 0.05:
            ev.append((i, "Growth", f"Revenue growth slowing: {c0*100:.0f}% → {b*100:.0f}% → {a*100:.0f}% year on year", "down"))
        if b < 0 <= a:
            ev.append((i, "Growth", f"Revenue back to growth ({a*100:+.0f}% year on year)", "up"))
        if b >= 0 > a:
            ev.append((i, "Growth", f"Revenue turned to decline ({a*100:+.0f}% year on year)", "down"))
    for key, label in (("gm", "Gross margin"), ("om", "Operating margin")):
        s = Rq[key]
        for i in range(8, n):
            if None in (s[i], s[i - 4], s[i - 1], s[i - 5]):
                continue
            d_now, d_prev = s[i] - s[i - 4], s[i - 1] - s[i - 5]
            if d_prev < -0.005 and d_now > 0.005:
                ev.append((i, "Margins", f"{label} expanding again: {d_now*100:+.1f} pts year on year after contracting", "up"))
            if d_prev > 0.005 and d_now < -0.005:
                ev.append((i, "Margins", f"{label} turned down: {d_now*100:+.1f} pts year on year after expanding", "down"))
    f = RT["fcf"]
    for i in range(1, n):
        if f[i] is not None and f[i - 1] is not None:
            if f[i - 1] < 0 <= f[i]:
                ev.append((i, "Cash flow", "Trailing free cash flow turned positive", "up"))
            if f[i - 1] >= 0 > f[i]:
                ev.append((i, "Cash flow", "Trailing free cash flow turned negative", "down"))
    cx = c.ttm("capex")
    for i in range(4, n):
        if cx[i] and cx[i - 4] and cx[i] / cx[i - 4] > 1.5 and (i < 5 or not (cx[i - 1] and cx[i - 5] and cx[i - 1] / cx[i - 5] > 1.5)):
            ev.append((i, "Investment", f"Capex stepped up: trailing capex {cx[i]/cx[i-4]*100-100:.0f}% above a year earlier", "flag"))
    inv, rv = c.q("inv"), c.ttm("rev")
    for i in range(4, n):
        if inv[i] and inv[i - 4] and rv[i] and rv[i - 4]:
            gi, gr = inv[i] / inv[i - 4] - 1, rv[i] / rv[i - 4] - 1
            if gi - gr > 0.25 and not (i >= 5 and inv[i - 1] and inv[i - 5] and rv[i - 1] and rv[i - 5] and (inv[i - 1] / inv[i - 5] - rv[i - 1] / rv[i - 5]) > 0.25):
                ev.append((i, "Working capital", f"Inventory build: inventory {gi*100:+.0f}% vs trailing revenue {gr*100:+.0f}%", "down"))
    bbt = c.ttm("bb")
    for i in range(4, n):
        if bbt[i] is not None and bbt[i - 4] is not None:
            if bbt[i - 4] < 1e6 and bbt[i] > 1e8:
                ev.append((i, "Capital return", "Buybacks started", "up"))
            elif bbt[i - 4] > 1e8 and bbt[i] < 0.3 * bbt[i - 4]:
                ev.append((i, "Capital return", "Buybacks cut sharply", "down"))
    std, ltd = c.q("std"), c.q("ltd")
    debt = [(a or 0) + (b or 0) if (a is not None or b is not None) else None for a, b in zip(std, ltd)]
    for i in range(4, n):
        if c.grp == "financials" or ltd[i] is None or ltd[i - 4] is None:
            continue
        if debt[i] and debt[i - 4] and debt[i] / debt[i - 4] > 1.3 and debt[i] - debt[i - 4] > 1e9 and not (i >= 5 and debt[i - 1] and debt[i - 5] and debt[i - 1] / debt[i - 5] > 1.3):
            ev.append((i, "Balance sheet", f"Debt up {debt[i]/debt[i-4]*100-100:.0f}% in a year", "flag"))
    shd = c.q("shd")
    for i in range(4, n):
        if shd[i] and shd[i - 4]:
            g = shd[i] / shd[i - 4] - 1
            if g > 0.03 and not (i >= 5 and shd[i - 1] and shd[i - 5] and shd[i - 1] / shd[i - 5] - 1 > 0.03):
                ev.append((i, "Shares", f"Diluted share count up {g*100:.1f}% year on year", "down"))
            if g < -0.03 and not (i >= 5 and shd[i - 1] and shd[i - 5] and shd[i - 1] / shd[i - 5] - 1 < -0.03):
                ev.append((i, "Shares", f"Diluted share count down {-g*100:.1f}% year on year", "up"))
    ev.sort(key=lambda e: -e[0])
    cut = n - 12
    return [{"q": L[i], "end": Rq["ends"][i], "area": a, "msg": m, "dir": d} for i, a, m, d in ev if i >= cut][:20]


# ---------------------------------------------------------------- main
def main():
    uni = (jload(SEC / "universe.json", {}) or {}).get("companies", [])
    cos, R = {}, {}
    for u in uni:
        t = u["t"]
        fin = jload(SEC / "fin" / f"{t}.json")
        if not fin:
            continue
        c = Co(t, fin, jload(SEC / "yf" / f"{t}.json"), jload(SEC / "filings" / f"{t}.json"), jload(SEC / "13f" / f"{t}.json"))
        c.ai = u.get("ai")
        c.grp = group_of(t, c.info)
        cos[t] = c
        RA, RT = ratios(c, "a"), ratios(c, "t")
        Rq = {k: v for k, v in RT.items()}
        # quarterly (not TTM) margins and YoY growth for inflections
        qrev, qgp, qopi, qcogs = c.q("rev"), c.q("gp"), c.q("opi"), c.q("cogs")
        qgp = [g if g is not None else (r - k if r is not None and k is not None else None) for g, r, k in zip(qgp, qrev, qcogs)]
        Rq["gm"] = [div(a, b) for a, b in zip(qgp, qrev)]
        Rq["om"] = [div(a, b) for a, b in zip(qopi, qrev)]
        Rq["revg"] = [div(qrev[i], qrev[i - 4]) - 1 if i >= 4 and qrev[i] and qrev[i - 4] and qrev[i - 4] > 0 else None for i in range(len(qrev))]
        R[t] = (RA, RT, Rq)
    # group medians (latest annual) and revenue shares for moat/peers
    groups = {}
    for t, c in cos.items():
        groups.setdefault(c.grp, []).append(t)

    def latest(t, key, which=0):
        s = R[t][which][key]
        i = last_idx(s)
        return s[i] if i is not None else None
    gmed = {}
    for g, ts in groups.items():
        m = {}
        for key in ("om", "rndi", "capexi", "revg", "gm", "roic", "fcfm"):
            vals = [latest(t, key) for t in ts if cos[t].cur == "USD" or key not in ()]
            vals = [v for v in vals if v is not None]
            m[key] = stx.median(vals) if vals else None
        gmed[g] = m

    def share(t, back):
        g = groups[cos[t].grp]
        tot, me = 0, None
        for u in g:
            if cos[u].cur != "USD":
                continue
            s = R[u][0]["rev"]
            i = last_idx(s)
            if i is None or i - back < 0 or s[i - back] is None:
                continue
            tot += s[i - back]
            if u == t:
                me = s[i - back]
        return div(me, tot)
    sectors = {}
    for t, c in cos.items():
        RA, RT, Rq = R[t]
        ia = last_idx(RA["rev"])
        F, mg = flags(c, c.grp, RA, RT, c.fil)
        bm = beneish(c, RA, ia) if c.grp != "financials" else None
        pf = piotroski(c, RA, ia)
        az = altman(c, RA, ia) if c.grp not in ("financials", "realestate") else None
        if bm and bm["m"] > -1.78:
            sgi = bm["parts"].get("SGI") or 1
            growth_led = sgi > 1.4 and bm["m"] - 0.892 * (sgi - 1) < -1.78
            F.insert(0, {"sev": "low" if growth_led else ("high" if bm["m"] > -1.0 else "med"), "area": "Earnings quality",
                         "msg": f"Beneish M-score {bm['m']:.2f} is above -1.78" + (": mostly from fast sales growth, a common false alarm for growers" if growth_led
                                else ", the zone linked with earnings manipulation"), "v": bm["m"]})
        if az and az["z"] < 1.81:
            F.insert(0, {"sev": "high", "area": "Balance sheet", "msg": f"Altman Z {az['z']:.2f} is in the distress zone (below 1.81)", "v": az["z"]})
        if pf and pf["score"] <= 3:
            F.append({"sev": "med", "area": "Fundamentals", "msg": f"Piotroski F-score {pf['score']} of {pf['of']}: weak and weakening fundamentals", "v": pf["score"]})
        F.sort(key=lambda f: {"high": 0, "med": 1, "low": 2}[f["sev"]])
        mo = moat(c, RA, (share(t, 0), share(t, 3)) if c.cur == "USD" else (None, None))
        cc = capital_cycle(RA)
        mgmt = management(c, RA, c.yf, mg)
        infl = inflections(c, RT, Rq)
        adj = company_adj(t, c.fin)
        K = kpis(c, c.grp, RT, RA)
        if adj and adj.get("x") is not None:
            at = next((n for n, k in enumerate(K) if k["k"] == "ndebitda"), len(K) - 1)
            if at < len(K) and K[at]["k"] == "ndebitda":
                K[at]["l"] = "Net debt / EBITDA, reported"
            K.insert(at, {"k": "ndadj", "l": "Net debt / EBITDA, company-adjusted", "kind": "x", "v": adj["x"], "y1": adj["x_y1"], "y3": None, "pctl10y": None,
                          "src": "ttm", "asof": RT["labels"][-1], "spark": [], "sparkL": []})
        obj = {"t": t, "n": c.fin.get("n"), "grp": c.grp, "grpLabel": GROUP_LABEL[c.grp], "cur": c.cur, "updated": NOW,
               "kpis": K, **({"adj": adj} if adj else {}), "flags": F, "beneish": bm, "piotroski": pf, "altman": az,
               "moat": mo, "forces": forces(c, RA, gmed[c.grp]), "porter": PORTER.get(c.grp), "cycle": cc, "mgmt": mgmt, "inflections": infl,
               "annual": {k: RA[k] for k in ("labels", "roic", "gm", "om", "fcfm", "capexi", "capexda", "revg", "dso", "dio", "sbci", "ndebitda")}}
        c.out = obj
        hi = sum(1 for f in F if f["sev"] == "high")
        me = sum(1 for f in F if f["sev"] == "med")
        c.row = {"t": t, "n": c.fin.get("n"), "ai": c.ai, "cur": c.cur, "mcap": c.info.get("marketCap"),
                 "revg": latest(t, "revg", 1), "gm": latest(t, "gm", 1), "om": latest(t, "om", 1), "roic": latest(t, "roic"),
                 "fcfm": latest(t, "fcfm", 1), "pe": c.info.get("trailingPE"), "fpe": c.info.get("forwardPE"),
                 "moat": (mo or {}).get("score"), "moatTrend": (mo or {}).get("trend"), "cycle": (cc or {}).get("tone"),
                 "flagsHigh": hi, "flagsMed": me, "fscore": (pf or {}).get("score"), "mscore": (bm or {}).get("m"), "z": (az or {}).get("z"),
                 "share": share(t, 0) if c.cur == "USD" else None}
    for g, ts in groups.items():
        rows = sorted((cos[t].row for t in ts), key=lambda r: -(r.get("mcap") or 0))
        for t in ts:
            cos[t].out["peers"] = rows
            cos[t].out["sectorMed"] = gmed[g]
        # sector capital cycle: aggregate capex / revenue and ROIC (USD reporters) by fiscal year
        agg = {}
        for t in ts:
            c = cos[t]
            if c.cur != "USD":
                continue
            RA = R[t][0]
            for lab_i, end in enumerate(RA["ends"]):
                y = int(end[:4]) if end else None
                if y is None:
                    continue
                a = agg.setdefault(y, {"rev": 0, "capex": 0, "nopat": 0, "ic": 0, "n": 0})
                rv, cx, npt, icv = RA["rev"][lab_i], (c.a("capex")[lab_i]), RA["nopat"][lab_i], RA["ic"][lab_i]
                if rv and cx is not None and npt is not None and icv and icv > 0:
                    a["rev"] += rv; a["capex"] += cx; a["nopat"] += npt; a["ic"] += icv; a["n"] += 1
        years = sorted(y for y in agg if agg[y]["n"] >= max(2, len(ts) // 3))
        hist = [{"y": y, "capexi": div(agg[y]["capex"], agg[y]["rev"]), "roic": div(agg[y]["nopat"], agg[y]["ic"]), "rev": agg[y]["rev"], "capex": agg[y]["capex"], "n": agg[y]["n"]} for y in years]
        if hist and hist[-1]["y"] >= TODAY.year and hist[-1]["n"] < (hist[-2]["n"] if len(hist) > 1 else 0) * 0.8:
            hist = hist[:-1]  # current year only partly reported
        ph = None
        if len(hist) >= 5:
            ci = [h["capexi"] for h in hist if h["capexi"] is not None]
            now = hist[-1]
            hi = now["capexi"] > stx.median(ci) * 1.15
            lo = now["capexi"] < stx.median(ci) * 0.85
            rising = (now["roic"] or 0) > (avg(*[h["roic"] for h in hist[-4:-1]]) or 0)
            ph = ("Late investment boom: sector capex high, returns fading" if hi and not rising else
                  "Investment phase: sector capex high, returns still rising" if hi else
                  "Capital discipline: sector capex low, returns rising" if lo and rising else
                  "Retrenchment: sector capex cut, returns weak" if lo else
                  "Normal investment, returns rising" if rising else "Normal investment, returns easing")
        flagged = sorted(rows, key=lambda r: -(r["flagsHigh"] * 3 + r["flagsMed"]))[:5]
        sectors[g] = {"g": g, "label": GROUP_LABEL[g], "n": len(ts), "med": gmed[g], "cycle": hist[-11:], "phase": ph, "porter": PORTER.get(g),
                      "kpis": [k[1] for k in KPI[g]], "members": rows,
                      "widening": [r["t"] for r in rows if r.get("moatTrend") == "widening"],
                      "narrowing": [r["t"] for r in rows if r.get("moatTrend") == "narrowing"],
                      "mostFlags": [r["t"] for r in flagged if r["flagsHigh"] + r["flagsMed"] > 0]}
    for t, c in cos.items():
        jdump(OUT / f"{t}.json", c.out)
    jdump(OUT / "sectors.json", {"updated": NOW, "groups": sorted(sectors.values(), key=lambda s: -s["n"])})
    print(f"analytics: {len(cos)} companies, {len(sectors)} sector groups")


if __name__ == "__main__":
    main()
