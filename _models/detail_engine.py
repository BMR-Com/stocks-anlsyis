"""Business-detail layer: what each company sells, where, to whom and from whom.

Reads the company list and filing index already built by sec_engine.py, then for each company's latest annual
report (10-K / 20-F / 40-F) and latest 10-Q downloads the filing's XBRL instance and pulls the dimensional facts
that the companyfacts API leaves out:
    revenue (and segment operating income) by business segment, by product/service and by geography,
    concentration-risk percentages (major customers, suppliers, regions),
and from the annual report's text the sentences that disclose key suppliers, key customers and country exposure.

Writes data/sec/detail/<T>.json; incremental (only re-reads a company when it files a new 10-K or 10-Q).
Runs in GitHub Actions; uses sec_engine's rate-limited SEC client and User-Agent.
"""
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sec_engine as se  # noqa: E402

OUT = ROOT / "data" / "sec" / "detail"
OUT.mkdir(parents=True, exist_ok=True)
LOG_P = ROOT / "logs" / "sec" / "detail_engine.json"
STATE_P = OUT / "_state.json"
VERSION = 3
NOW = se.NOW
ONLY = [t.strip().upper() for t in os.environ.get("DETAIL_ONLY", "").split(",") if t.strip()]
BUDGET_S = float(os.environ.get("DETAIL_BUDGET_S", "2400"))
LOG = {"run": NOW, "done": [], "skipped": 0, "errors": []}

REV_CONCEPTS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax",
                "SalesRevenueNet", "Revenue", "RevenueFromSaleOfGoods", "RevenuesNetOfInterestExpense", "RevenueFromContractsWithCustomers"]
OPI_CONCEPTS = ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities", "SegmentReportingInformationOperatingIncomeLoss"]
CONC_CONCEPTS = ["ConcentrationRiskPercentage1", "ConcentrationRiskPercentage"]
SKIP_MEMBER = re.compile(r"Elimination|Intersegment|Reconcil|Corporate(NonSegment|AndOther)?Member$|AllOther|Unallocated|Adjustment", re.I)
ISO = {"US": "United States", "CN": "China", "TW": "Taiwan", "JP": "Japan", "KR": "South Korea", "IN": "India", "SG": "Singapore", "HK": "Hong Kong",
       "DE": "Germany", "FR": "France", "GB": "United Kingdom", "IE": "Ireland", "NL": "Netherlands", "CH": "Switzerland", "CA": "Canada",
       "MX": "Mexico", "BR": "Brazil", "IL": "Israel", "AU": "Australia", "IT": "Italy", "ES": "Spain", "SE": "Sweden", "DK": "Denmark",
       "BE": "Belgium", "MY": "Malaysia", "TH": "Thailand", "VN": "Vietnam", "PH": "Philippines", "ID": "Indonesia", "SA": "Saudi Arabia",
       "AE": "United Arab Emirates", "ZA": "South Africa", "AR": "Argentina", "CL": "Chile", "NO": "Norway", "FI": "Finland", "PL": "Poland",
       "AT": "Austria", "LU": "Luxembourg", "NZ": "New Zealand", "TR": "Turkey", "RU": "Russia", "EG": "Egypt", "CO": "Colombia", "PE": "Peru"}
KNOWN_SUPPLIERS = ["TSMC", "Taiwan Semiconductor", "Samsung", "SK hynix", "SK Hynix", "Micron", "Foxconn", "Hon Hai", "Pegatron", "Wistron",
                   "Quanta", "ASML", "Applied Materials", "Intel", "GlobalFoundries", "UMC", "Amkor", "ASE", "Jabil", "Flex", "Celestica",
                   "Sanmina", "Corning", "Broadcom", "NVIDIA", "AMD", "Qualcomm", "Sony", "LG", "BOE", "Murata", "Kioxia", "Western Digital",
                   "Seagate", "Microsoft", "Amazon Web Services", "AWS", "Google Cloud", "Oracle", "CoreWeave", "Boeing", "Airbus", "GE Aerospace",
                   "Lonza", "Catalent", "Thermo Fisher", "Celanese", "Dow", "BASF", "Nucor", "Arm", "Synopsys", "Cadence", "Lumentum", "Coherent"]


def log(**kw):
    print(json.dumps(kw)[:300], flush=True)


# ---------------------------------------------------------------- labels
def humanize(qname):
    loc = qname.split(":")[-1]
    m = re.fullmatch(r"([A-Z]{2})", loc)
    if qname.startswith("country:") and m:
        return ISO.get(loc, loc)
    loc = re.sub(r"(Segment)?Member$", "", loc)
    loc = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", loc)
    loc = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", loc)
    loc = loc.replace(" And ", " and ").replace(" Of ", " of ").replace(" The ", " the ")
    return loc.strip()


def parse_labels(content):
    """Extension label linkbase -> {qname-ish key: label}."""
    out = {}
    try:
        root = etree.parse(io.BytesIO(content)).getroot()
    except Exception:
        return out
    XL = "{http://www.w3.org/1999/xlink}"
    locs, labels, arcs = {}, {}, []
    for el in root.iter():
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag.endswith("}loc"):
            href = el.get(XL + "href", "")
            locs[el.get(XL + "label")] = href.split("#")[-1]
        elif tag.endswith("}label") and el.get(XL + "role", "").endswith("/label"):
            labels.setdefault(el.get(XL + "label"), (el.text or "").strip())
        elif tag.endswith("}labelArc"):
            arcs.append((el.get(XL + "from"), el.get(XL + "to")))
    for f, t in arcs:
        if f in locs and t in labels and labels[t]:
            key = locs[f]  # e.g. nvda_DataCenterMember
            out[key] = re.sub(r"\s*\[(Member|Axis|Domain)\]\s*$", "", labels[t]).strip()
    return out


def tidy(lbl):
    lbl = re.sub(r"\s*\[(member|Member|domain|Domain|axis|Axis)\]\s*$", "", lbl).strip()
    if lbl.isupper() and len(lbl) > 3:
        lbl = " ".join(w if len(w) <= 3 and w not in ("AND", "OF", "THE") else w.capitalize() for w in lbl.split()).replace(" And ", " and ")
    lbl = re.sub(r"\s+Segment$", "", lbl)
    return lbl


def label_of(qname, labels):
    key = qname.replace(":", "_")
    if key in labels:
        return tidy(labels[key])
    return tidy(humanize(qname))


# ---------------------------------------------------------------- XBRL instance
def d8(s):
    try:
        return dt.date.fromisoformat(s.strip()[:10])
    except Exception:
        return None


def parse_instance(content):
    root = etree.parse(io.BytesIO(content), etree.XMLParser(huge_tree=True, recover=True)).getroot()
    ctx = {}
    for c in root.iter("{http://www.xbrl.org/2003/instance}context"):
        cid = c.get("id")
        st = en = inst = None
        dims = {}
        for el in c.iter():
            tag = el.tag if isinstance(el.tag, str) else ""
            if tag.endswith("}startDate"):
                st = d8(el.text or "")
            elif tag.endswith("}endDate"):
                en = d8(el.text or "")
            elif tag.endswith("}instant"):
                inst = d8(el.text or "")
            elif tag.endswith("}explicitMember"):
                dims[el.get("dimension")] = (el.text or "").strip()
            elif tag.endswith("}typedMember"):
                dims[el.get("dimension")] = "typed:" + "".join(el.itertext()).strip()[:40]
        ctx[cid] = {"st": st, "en": en or inst, "dims": dims, "days": (en - st).days if st and en else 0}
    facts = []
    for el in root:
        tag = el.tag if isinstance(el.tag, str) else ""
        cref = el.get("contextRef")
        if not cref or "}" not in tag:
            continue
        name = tag.split("}")[1]
        if name not in REV_CONCEPTS and name not in OPI_CONCEPTS and name not in CONC_CONCEPTS:
            continue
        try:
            v = float((el.text or "").strip())
        except Exception:
            continue
        c = ctx.get(cref)
        if not c or not c["en"]:
            continue
        facts.append({"n": name, "v": v, **c})
    return facts


def axis_kind(axis):
    a = axis.split(":")[-1]
    if re.search(r"Geograph", a):
        return "geo"
    if a in ("StatementBusinessSegmentsAxis", "SegmentsAxis") or re.search(r"Segment", a) and "Concentration" not in a:
        return "seg"
    if re.search(r"ProductOrService|ProductsAndServices|Product|Service|Market|Revenue(Stream|Source|Type)|EndMarket|Disaggregation", a):
        return "prod"
    return None


OK_EXTRA = {"srt:ConsolidationItemsAxis": re.compile(r"OperatingSegments|SegmentReportingSegments", re.I)}


def breakdowns(facts, total_rev, period_days):
    """Return the best revenue split per kind (seg / prod / geo) for the latest and prior period."""
    lo, hi = (300, 400) if period_days > 200 else (80, 100)
    by = {}
    for f in facts:
        if f["n"] not in REV_CONCEPTS and f["n"] not in OPI_CONCEPTS:
            continue
        if not (lo <= f["days"] <= hi):
            continue
        dims = dict(f["dims"])
        for ax, rx in OK_EXTRA.items():
            if ax in dims and rx.search(dims[ax]):
                dims.pop(ax)
        if len(dims) != 1:
            continue
        (axis, mem), = dims.items()
        if SKIP_MEMBER.search(mem):
            continue
        kind = axis_kind(axis)
        if not kind:
            continue
        key = (axis, f["n"] in OPI_CONCEPTS)
        by.setdefault(key, {}).setdefault(f["en"], {}).setdefault(mem, {})[f["n"]] = f["v"]
    out = {}
    for (axis, is_opi), per in by.items():
        if is_opi:
            continue
        ends = sorted(per)
        if not ends:
            continue
        end = ends[-1]
        prev_end = next((e for e in reversed(ends[:-1]) if 300 <= (end - e).days <= 430) if period_days > 200 else
                        (e for e in reversed(ends[:-1]) if 340 <= (end - e).days <= 390), None)

        def pick(d):
            for c in REV_CONCEPTS:
                if c in d:
                    return d[c]
            return None
        rows = [(m, pick(d)) for m, d in per[end].items() if pick(d) is not None]
        rows = [(m, v) for m, v in rows if v and v > 0]
        if len(rows) < 2 or len(rows) > 14:
            continue
        s = sum(v for _, v in rows)
        cov = s / total_rev if total_rev else None
        opi = by.get((axis, True), {}).get(end, {})
        prev = per.get(prev_end, {}) if prev_end else {}
        kind = axis_kind(axis)
        cand = {"axis": axis, "end": end.isoformat(), "prev_end": prev_end.isoformat() if prev_end else None, "coverage": cov,
                "rows": [{"m": m, "v": v, "prev": pick(prev.get(m, {})) if prev.get(m) else None,
                          "oi": next((opi[m][c] for c in OPI_CONCEPTS if c in opi.get(m, {})), None)} for m, v in sorted(rows, key=lambda r: -r[1])]}
        score = (1 if cov and 0.85 <= cov <= 1.12 else 0) * 10 + min(len(rows), 8) + (2 if prev else 0)
        if kind not in out or score > out[kind][0]:
            out[kind] = (score, cand)
    return {k: v[1] for k, v in out.items()}


def concentration(facts):
    rows = []
    for f in facts:
        if f["n"] not in CONC_CONCEPTS:
            continue
        d = f["dims"]
        bench = typ = who = seg = None
        others = []
        for ax, mem in d.items():
            a = ax.split(":")[-1]
            if "Benchmark" in a:
                bench = humanize(mem)
            elif "ConcentrationRiskByType" in a or "ConcentrationRiskType" in a:
                typ = humanize(mem)
            elif "MajorCustomers" in a or "Customer" in a or "Supplier" in a or "Vendor" in a:
                who = (ax, mem)
            elif "Segment" in a:
                seg = mem
            else:
                others.append((ax, mem))
        if who is None and others:
            who = others[0]
        if who is None and seg:
            who = ("us-gaap:StatementBusinessSegmentsAxis", seg)
        v = f["v"] * 100 if f["v"] <= 1.0 else f["v"]
        rows.append({"bench": bench, "type": typ, "axis": who[0] if who else None, "who": who[1] if who else None, "seg": seg, "pct": round(v, 2),
                     "end": f["en"].isoformat(), "days": f["days"]})
    if not rows:
        return []
    last = max(r["end"] for r in rows)
    keep = [r for r in rows if r["end"] == last]
    prev = {(r["bench"], r["type"], r["who"]): r["pct"] for r in rows if r["end"] < last}
    for r in keep:
        r["prev"] = prev.get((r["bench"], r["type"], r["who"]))
    seen, out = set(), []
    for r in sorted(keep, key=lambda r: -r["pct"]):
        k = (r["bench"], r["type"], r["who"])
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out[:20]


# ---------------------------------------------------------------- annual report text
SUP_PAT = [(re.compile(r"\bsole[- ]sourc|\bsingle[- ]sourc|\bsole suppliers?\b|\bsingle suppliers?\b", re.I), 3),
           (re.compile(r"limited number of (suppliers|sources|vendors|manufacturers|foundries)", re.I), 3),
           (re.compile(r"\b(foundr(y|ies)|contract manufactur|subcontractor|third[- ]party manufactur|outsourc)", re.I), 2),
           (re.compile(r"\bkey suppliers?\b|\bprincipal suppliers?\b|\bmain suppliers?\b|\bsuppliers?\b", re.I), 1),
           (re.compile(r"\braw materials?\b|\bcomponents?\b", re.I), 1)]
CUS_PAT = [(re.compile(r"(accounted for|represented|comprised|contributed)\s+(approximately\s+|about\s+|over\s+|more than\s+)?\d{1,2}(\.\d+)?\s?%\s+of\s+(our\s+|the company'?s\s+|total\s+|net\s+|consolidated\s+)*(revenue|sales|net sales)", re.I), 5),
           (re.compile(r"\b(largest|significant|major|key|principal) customers?\b", re.I), 2),
           (re.compile(r"\bcustomer [A-H]\b|\bdirect customers?\b|\bindirect customers?\b", re.I), 2),
           (re.compile(r"\bconcentrat", re.I), 1)]
GEO_PAT = [(re.compile(r"\bexport (control|restriction|license)", re.I), 3), (re.compile(r"\btariff", re.I), 2),
           (re.compile(r"\b(China|Taiwan|Russia|Israel|Middle East|geopolitic)", re.I), 2), (re.compile(r"\bsanction", re.I), 1)]
PCT_REV = re.compile(r"(\d{1,2}(?:\.\d+)?)\s?%\s+of\s+(?:our\s+|the company'?s\s+|total\s+|net\s+|consolidated\s+)*(?:revenue|sales|net sales)", re.I)


def html_text(b):
    t = b.decode("utf-8", "ignore")
    t = re.sub(r"(?is)<(script|style|ix:header)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", ". ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"(\.\s*){2,}", ". ", t)
    return t


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(\"“])", text) if 60 <= len(s.strip()) <= 480]


def top_sentences(sents, pats, need=None, n=4, bonus_names=False):
    scored = []
    for s in sents:
        if need and not need.search(s):
            continue
        sc = sum(w for p, w in pats if p.search(s))
        if sc < 3:
            continue
        if "%" in s:
            sc += 2
        if bonus_names and any(k in s for k in KNOWN_SUPPLIERS):
            sc += 3
        if re.search(r"\b(may|could|might)\b", s) and "%" not in s:
            sc -= 1  # generic risk boilerplate ranks below concrete disclosure
        if re.search(r"forward-looking|table of contents|incorporated by reference", s, re.I):
            continue
        scored.append((sc, s))
    out, seen = [], []
    for sc, s in sorted(scored, key=lambda x: -x[0]):
        key = re.sub(r"\W+", "", s.lower())
        if any(key in k or k in key or key[-80:] == k[-80:] for k in seen):
            continue
        seen.append(key)
        out.append(s)
        if len(out) >= n:
            break
    return out


SUP_NEED = re.compile(r"supplier|suppl(y|ied) by|manufactur|foundr|vendor|sourc", re.I)
CUS_NEED = re.compile(r"customer|revenue|sales", re.I)


def text_disclosures(content):
    sents = sentences(html_text(content))
    sup = top_sentences(sents, SUP_PAT, SUP_NEED, 4, bonus_names=True)
    cus = top_sentences(sents, CUS_PAT, CUS_NEED, 4)
    geo = top_sentences(sents, GEO_PAT, re.compile(r"revenue|sales|operations|supply|customers|products", re.I), 3)
    named = sorted({k for s in sup for k in KNOWN_SUPPLIERS if re.search(r"\b" + re.escape(k) + r"\b", s)})
    pcts = []
    for s in cus[:2]:
        if not re.search(r"\bcustomer", s, re.I):
            continue
        for m in PCT_REV.finditer(s):
            pcts.append(float(m.group(1)))
    return {"sup": sup, "cus": cus, "geo": geo, "sup_named": named, "cus_pcts": sorted(set(pcts), reverse=True)[:6], "n_sent": len(sents)}


# ---------------------------------------------------------------- filing access
def filing_files(cik, acc):
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/"
    r = se.sec_get(base + "index.json")
    if r is None:
        return base, []
    items = r.json().get("directory", {}).get("item", [])
    return base, [(i.get("name", ""), int(i.get("size") or 0)) for i in items]


def pick_instance(files):
    names = [n for n, _ in files]
    for n in names:
        if n.endswith("_htm.xml"):
            return n
    xs = [n for n in names if n.endswith(".xml") and not re.search(r"_(cal|def|lab|pre)\.xml$|FilingSummary|MetaLinks", n)]
    return max(xs, key=lambda n: dict(files)[n]) if xs else None


def pick_lab(files):
    return next((n for n, _ in files if n.endswith("_lab.xml")), None)


def read_filing(cik, acc, doc, want_text):
    base, files = filing_files(cik, acc)
    res = {"acc": acc}
    inst = pick_instance(files)
    labels = {}
    lab = pick_lab(files)
    if lab:
        r = se.sec_get(base + lab)
        if r is not None:
            labels = parse_labels(r.content)
    if inst:
        r = se.sec_get(base + inst)
        if r is not None:
            res["facts"] = parse_instance(r.content)
    res["labels"] = labels
    if want_text and doc:
        r = se.sec_get(base + doc)
        if r is not None and len(r.content) < 60e6:
            res["text"] = text_disclosures(r.content)
    return res


def total_revenue(facts, lo, hi):
    best = {}
    for f in facts:
        if f["n"] in REV_CONCEPTS and not f["dims"] and lo <= f["days"] <= hi:
            if f["en"] not in best or f["v"] > best[f["en"]]:
                best[f["en"]] = f["v"]
    if not best:
        return None, None
    e = max(best)
    return e, best[e]


def label_rows(block, labels):
    if not block:
        return block
    for r in block["rows"]:
        r["n"] = label_of(r["m"], labels)
    block["axis_label"] = humanize(block["axis"]).replace(" Axis", "")
    return block


def build(t, cik, fl_rows):
    ann = next((r for r in fl_rows if r[1] in ("10-K", "20-F", "40-F", "10-K/A", "20-F/A")), None)
    qtr = next((r for r in fl_rows if r[1] == "10-Q"), None)
    out = {"t": t, "updated": NOW, "v": VERSION}
    if ann:
        a = read_filing(cik, ann[4], ann[5], True)
        facts = a.get("facts") or []
        end, tot = total_revenue(facts, 300, 400)
        out["annual"] = {"form": ann[1], "filed": ann[0], "acc": ann[4], "doc": ann[5], "period": end.isoformat() if end else ann[6], "rev": tot}
        b = breakdowns(facts, tot, 365) if facts else {}
        for k in ("seg", "prod", "geo"):
            if k in b:
                out["annual"][k] = label_rows(b[k], a["labels"])
        conc = concentration(facts)
        for r in conc:
            r["who_n"] = label_of(r["who"], a["labels"]) if r.get("who") else None
        out["conc"] = conc
        if a.get("text"):
            out["text"] = a["text"]
        out["n_facts"] = len(facts)
    if qtr and (not ann or qtr[0] > ann[0]):
        q = read_filing(cik, qtr[4], qtr[5], False)
        facts = q.get("facts") or []
        end, tot = total_revenue(facts, 80, 100)
        out["quarter"] = {"form": "10-Q", "filed": qtr[0], "acc": qtr[4], "period": end.isoformat() if end else qtr[6], "rev": tot}
        b = breakdowns(facts, tot, 91) if facts else {}
        for k in ("seg", "prod", "geo"):
            if k in b:
                out["quarter"][k] = label_rows(b[k], q["labels"])
    return out


def main():
    t0 = time.time()
    uni = se.jload(se.OUT / "universe.json", {}).get("companies", [])
    state = se.jload(STATE_P, {})
    for c in uni:
        t, cik = c["t"], c.get("cik")
        if not cik or (ONLY and t not in ONLY):
            continue
        fl = se.jload(se.OUT / "filings" / f"{t}.json", {})
        rows = fl.get("f") or []
        ann = next((r[4] for r in rows if r[1] in ("10-K", "20-F", "40-F", "10-K/A", "20-F/A")), None)
        qtr = next((r[4] for r in rows if r[1] == "10-Q"), None)
        key = f"{VERSION}|{ann}|{qtr}"
        if state.get(t) == key and (OUT / f"{t}.json").exists() and not ONLY:
            LOG["skipped"] += 1
            continue
        if time.time() - t0 > BUDGET_S:
            LOG["errors"].append("time budget reached; the rest continue next run")
            break
        try:
            d = build(t, cik, rows)
            se.jdump(OUT / f"{t}.json", d)
            state[t] = key
            a = d.get("annual", {})
            LOG["done"].append({"t": t, "facts": d.get("n_facts"), "seg": len(a.get("seg", {}).get("rows", [])), "prod": len(a.get("prod", {}).get("rows", [])),
                                "geo": len(a.get("geo", {}).get("rows", [])), "conc": len(d.get("conc", [])), "sup": len(d.get("text", {}).get("sup", [])),
                                "cus": len(d.get("text", {}).get("cus", []))})
            log(**LOG["done"][-1])
        except Exception as e:
            LOG["errors"].append(f"{t}: {type(e).__name__}: {str(e)[:160]}")
            log(error=LOG["errors"][-1])
    se.jdump(STATE_P, state)
    LOG["secs"] = round(time.time() - t0)
    LOG_P.write_text(json.dumps(LOG, indent=1)[:200000])


if __name__ == "__main__":
    main()
