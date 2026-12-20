"""Market inputs for the valuation layer, from Aswath Damodaran's public data sets (NYU Stern) plus the 10-year Treasury.

Writes data/sec/val/_inputs.json:
    rf            10-year US Treasury yield (Yahoo ^TNX, FRED DGS10 as fallback)
    mature_erp    equity risk premium for a mature market (Damodaran, US row of the country table)
    countries     {country: {erp, crp, tax}}   regions {region: erp}
    industries    {Damodaran US industry: {beta_u, de, tax, wacc, s2c, margin, roic, n}}
The Damodaran files are re-read weekly (he updates them each January, with mid-year country updates).
"""
import datetime as dt
import io
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sec" / "val"
OUT.mkdir(parents=True, exist_ok=True)
P = OUT / "_inputs.json"
LOG_P = ROOT / "logs" / "sec" / "damodaran.json"
NOW = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
BASE = "https://pages.stern.nyu.edu/~adamodar/pc/datasets/"
FILES = {"ctry": "ctryprem.xlsx", "betas": "betas.xls", "wacc": "wacc.xls", "capex": "capex.xls", "margin": "margin.xls", "roe": "roe.xls"}
H = {"User-Agent": "Mozilla/5.0 (compatible; BMR-Com research terminal)"}
LOG = {"run": NOW, "sheets": {}, "errors": []}


def norm(s):
    return re.sub(r"[^a-z0-9/%]+", " ", str(s).lower()).strip()


def frames(content):
    """Every sheet, re-headed at the row that holds the table header."""
    out = {}
    xl = pd.read_excel(io.BytesIO(content), sheet_name=None, header=None)
    for name, df in xl.items():
        hdr = None
        for i in range(min(len(df), 40)):
            row = [norm(x) for x in df.iloc[i].tolist()]
            if any(r in ("industry name", "industry", "country", "region") for r in row) and sum(1 for r in row if r and r != "nan") >= 3:
                hdr = i
                break
        if hdr is None:
            continue
        d = df.iloc[hdr + 1:].copy()
        d.columns = [norm(x) for x in df.iloc[hdr].tolist()]
        d = d.loc[:, [c for c in d.columns if c and c != "nan"]]
        out[name] = d
    return out


def col(df, *keys, avoid=()):
    for c in df.columns:
        if all(k in c for k in keys) and not any(a in c for a in avoid):
            return c
    return None


def num(v):
    try:
        f = float(v)
        return None if f != f else f
    except Exception:
        return None


def fetch(name):
    r = requests.get(BASE + FILES[name], headers=H, timeout=60)
    r.raise_for_status()
    return r.content


def industry_table(content, fields, tag):
    fr = frames(content)
    LOG["sheets"][tag] = {k: list(v.columns)[:14] for k, v in fr.items()}
    for sname, df in fr.items():
        ic = col(df, "industry")
        if not ic:
            continue
        cols = {k: col(df, *ks, avoid=av) for k, (ks, av) in fields.items()}
        if sum(1 for v in cols.values() if v) == 0:
            continue
        out = {}
        for _, r in df.iterrows():
            n = str(r[ic]).strip()
            if not n or n == "nan":
                continue
            out[n] = {k: num(r[c]) for k, c in cols.items() if c}
        LOG["sheets"][tag + "_used"] = {"sheet": sname, "cols": cols, "rows": len(out)}
        return out
    return {}


def country_tables(content):
    fr = frames(content)
    LOG["sheets"]["ctry"] = {k: list(v.columns)[:14] for k, v in fr.items()}
    countries, regions = {}, {}
    for sname, df in fr.items():
        cc = col(df, "country")
        rc = col(df, "region")
        erp = col(df, "total", "equity", "risk", "premium") or col(df, "equity risk premium") or col(df, "erp")
        crp = col(df, "country risk premium") or col(df, "crp")
        tax = col(df, "tax")
        if cc and erp and not countries:
            for _, r in df.iterrows():
                n = str(r[cc]).strip()
                e = num(r[erp])
                if n and n != "nan" and e is not None:
                    countries[n] = {"erp": e, "crp": num(r[crp]) if crp else None, "tax": num(r[tax]) if tax else None}
            LOG["sheets"]["ctry_used"] = {"sheet": sname, "erp": erp, "crp": crp, "tax": tax, "rows": len(countries)}
        elif rc and cc and erp and col(df, "gdp") and not regions:
            # per-country rows with a region column: GDP-weighted equity risk premium for each region and the world
            gdp = col(df, "gdp")
            acc = {}
            for _, r in df.iterrows():
                reg, e, w = str(r[rc]).strip(), num(r[erp]), num(r[gdp])
                if not reg or reg == "nan" or e is None or not w:
                    continue
                n = str(r[cc]).strip()
                if tax and n in countries and countries[n].get("tax") is None:
                    countries[n]["tax"] = num(r[tax])
                for k in (reg, "Global"):
                    a = acc.setdefault(k, [0.0, 0.0])
                    a[0] += e * w
                    a[1] += w
            regions = {k: v[0] / v[1] for k, v in acc.items() if v[1] and re.search(r"[A-Za-z]", k)}
            LOG["sheets"]["region_used"] = {"sheet": sname, "erp": erp, "gdp": gdp, "rows": len(regions), "names": list(regions)}
        elif rc and erp and not cc:
            for _, r in df.iterrows():
                n = str(r[rc]).strip()
                e = num(r[erp])
                if n and n != "nan" and e is not None:
                    regions.setdefault(n, e)
            LOG["sheets"]["region_used"] = {"sheet": sname, "erp": erp, "rows": len(regions)}
    return countries, regions


def risk_free():
    try:
        import yfinance as yf
        h = yf.Ticker("^TNX").history(period="10d")["Close"].dropna()
        v = float(h.iloc[-1])
        v = v / 10 if v > 20 else v
        if 0.5 < v < 15:
            return v / 100, "Yahoo ^TNX", str(h.index[-1].date())
    except Exception as e:
        LOG["errors"].append(f"tnx: {e}"[:200])
    try:
        r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10", headers=H, timeout=30)
        rows = [l.split(",") for l in r.text.strip().splitlines()[1:]]
        rows = [x for x in rows if len(x) == 2 and x[1] not in (".", "")]
        return float(rows[-1][1]) / 100, "FRED DGS10", rows[-1][0]
    except Exception as e:
        LOG["errors"].append(f"fred: {e}"[:200])
    return None, None, None


def main():
    old = {}
    try:
        old = json.loads(P.read_text())
    except Exception:
        pass
    out = dict(old)
    age_days = 99
    try:
        age_days = (dt.datetime.utcnow() - dt.datetime.strptime(old.get("damodaran_read", "2000-01-01T00:00Z"), "%Y-%m-%dT%H:%MZ")).days
    except Exception:
        pass
    if age_days >= 7 or not old.get("industries") or "--force" in sys.argv:
        try:
            c, reg = country_tables(fetch("ctry"))
            if c:
                out["countries"], out["regions"] = c, reg
                us = c.get("United States") or {}
                out["mature_erp"] = us.get("erp")
        except Exception as e:
            LOG["errors"].append(f"ctry: {type(e).__name__}: {e}"[:300])
        inds = {}
        specs = {
            "betas": {"beta_u": (("unlevered", "beta", "cash"), ()), "beta_u_raw": (("unlevered", "beta"), ("cash",)),
                      "de": (("d/e",), ()), "tax": (("tax",), ()), "n": (("number", "firms"), ())},
            "wacc": {"wacc": (("cost of capital",), ()), "ke": (("cost of equity",), ()), "kd": (("cost of debt",), ("after",)),
                     "dv": (("d/ d+e",), ()), "dv2": (("d/(d+e)",), ())},
            "capex": {"s2c": (("sales", "capital"), ()), "reinv_rate": (("reinvestment", "rate"), ())},
            "margin": {"margin": (("pre", "tax", "unadjusted", "operating", "margin"), ()), "margin_at": (("after", "tax", "unadjusted", "operating"), ()),
                       "gm": (("gross", "margin"), ())},
            "roe": {"roe": (("roe",), ("adjusted",))},
        }
        for f, spec in specs.items():
            try:
                tab = industry_table(fetch(f), spec, f)
                for n, d in tab.items():
                    inds.setdefault(n, {}).update({k: v for k, v in d.items() if v is not None})
            except Exception as e:
                LOG["errors"].append(f"{f}: {type(e).__name__}: {e}"[:300])
            time.sleep(1)
        if inds:
            out["industries"] = inds
            out["damodaran_read"] = NOW
    rf, src, d = risk_free()
    if rf:
        out["rf"], out["rf_src"], out["rf_date"] = rf, src, d
    out["updated"] = NOW
    P.write_text(json.dumps(out, separators=(",", ":"), default=str))
    LOG["n_countries"] = len(out.get("countries", {}))
    LOG["n_regions"] = len(out.get("regions", {}))
    LOG["n_industries"] = len(out.get("industries", {}))
    LOG["rf"], LOG["mature_erp"] = out.get("rf"), out.get("mature_erp")
    LOG["sample_ind"] = {k: out.get("industries", {}).get(k) for k in ("Semiconductor", "Software (System & Application)", "Total Market")}
    LOG["regions"] = out.get("regions")
    LOG_P.write_text(json.dumps(LOG, indent=1, default=str))
    print(json.dumps({k: LOG[k] for k in ("n_countries", "n_regions", "n_industries", "rf", "mature_erp", "errors")}, default=str))


if __name__ == "__main__":
    main()
