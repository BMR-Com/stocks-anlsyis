"""Short interest for the Financials tab.

1. FINRA consolidated short interest (exchange-listed + OTC, twice a month) from FINRA's public query API.
2. FINRA Reg SHO daily short-sale volume files (off-exchange / TRF-reported volume only).
Writes data/sec/short/<T>.json; log to logs/sec/short_engine.json.
"""
import datetime as dt
import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "sec" / "short"
LOG_DIR = ROOT / "logs" / "sec"
OUT.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
NOW = dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
TODAY = dt.date.today()
UA = {"User-Agent": "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)"}
LOG = {"run": NOW, "errors": []}


def jload(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return d


def jdump(p, o):
    txt = json.dumps(o, separators=(",", ":"))
    try:
        if Path(p).read_text() == txt:
            return
    except Exception:
        pass
    Path(p).write_text(txt)


def finra_si(symbols, start):
    """Consolidated short interest rows for our symbols since `start`."""
    out, used = [], None
    for ds in ("consolidatedShortInterest", "EquityShortInterest"):
        url = f"https://api.finra.org/data/group/otcMarket/name/{ds}"
        rows, ok = [], True
        for i in range(0, len(symbols), 50):
            chunk = symbols[i:i + 50]
            for sym_field in ("symbolCode", "issueSymbolIdentifier"):
                body = {"limit": 5000, "domainFilters": [{"fieldName": sym_field, "values": chunk}],
                        "dateRangeFilters": [{"fieldName": "settlementDate", "startDate": start, "endDate": TODAY.isoformat()}]}
                try:
                    r = requests.post(url, json=body, headers={**UA, "Accept": "application/json", "Content-Type": "application/json"}, timeout=60)
                except Exception as e:
                    LOG["errors"].append(f"{ds}: {e}")
                    ok = False
                    break
                if r.status_code == 200:
                    try:
                        data = r.json()
                    except Exception:
                        data = []
                    if data:
                        rows += data
                        break
                    continue
                LOG["errors"].append(f"{ds} {sym_field}: HTTP {r.status_code} {r.text[:160]}")
                if r.status_code in (401, 403):
                    ok = False
                    break
            if not ok:
                break
            time.sleep(0.5)
        if rows:
            out, used = rows, ds
            break
    LOG["finra_dataset"] = used
    LOG["finra_rows"] = len(out)
    if out:
        LOG["finra_fields"] = sorted(out[0].keys())
    return out


def pick(r, *names):
    for n in names:
        if r.get(n) is not None:
            return r[n]
    return None


def regsho_day(d):
    url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt"
    try:
        r = requests.get(url, headers=UA, timeout=60)
    except Exception as e:
        LOG["errors"].append(f"regsho {d}: {e}")
        return None
    if r.status_code != 200 or "|" not in r.text[:200]:
        return {}
    out = {}
    for line in r.text.splitlines()[1:]:
        p = line.split("|")
        if len(p) < 5:
            continue
        try:
            out[p[1]] = (float(p[2]), float(p[4]))
        except ValueError:
            continue
    return out


def main():
    uni = (jload(ROOT / "data" / "sec" / "universe.json", {}) or {}).get("companies", [])
    tick = [u["t"] for u in uni]
    if not tick:
        print("no universe yet")
        return
    files = {t: jload(OUT / f"{t}.json", {"t": t, "si": [], "sv": []}) for t in tick}
    have_si = any(f.get("si") for f in files.values())
    start = (TODAY - dt.timedelta(days=760 if not have_si else 75)).isoformat()
    fin_syms = {t.replace("-", "."): t for t in tick}
    fin_syms.update({t.replace("-", "/"): t for t in tick if "-" in t})
    rows = finra_si(list(fin_syms), start)
    for r in rows:
        s = pick(r, "symbolCode", "issueSymbolIdentifier")
        t = fin_syms.get(s) or (s if s in files else None)
        if not t:
            continue
        d = pick(r, "settlementDate")
        rec = {"d": d, "s": pick(r, "currentShortPositionQuantity", "currentShortShareNumber"),
               "prev": pick(r, "previousShortPositionQuantity", "previousShortShareNumber"),
               "adv": pick(r, "averageDailyVolumeQuantity", "averageShortShareNumber"),
               "dtc": pick(r, "daysToCoverQuantity", "daysToCoverNumber"),
               "chg": pick(r, "changePercent", "percentageChangefromPreviousShort")}
        si = {x["d"]: x for x in files[t]["si"]}
        si[d] = rec
        files[t]["si"] = sorted(si.values(), key=lambda x: x["d"])[-60:]
    # Reg SHO daily short-sale volume
    st = jload(OUT / "_state.json", {}) or {}
    last = st.get("regsho_last")
    d0 = dt.date.fromisoformat(last) + dt.timedelta(days=1) if last else TODAY - dt.timedelta(days=200)
    d = d0
    got = 0
    while d < TODAY:
        if d.weekday() < 5:
            day = regsho_day(d)
            if day is None:
                break
            if day:
                ds = d.isoformat()
                for s, t in fin_syms.items():
                    if s in day:
                        sv = files[t].setdefault("sv", [])
                        if not sv or sv[-1][0] < ds:
                            sv.append([ds, day[s][0], day[s][1]])
                st["regsho_last"] = ds
                got += 1
            time.sleep(0.2)
        d += dt.timedelta(days=1)
    LOG["regsho_days"] = got
    for t, f in files.items():
        f["sv"] = f.get("sv", [])[-260:]
        f["updated"] = NOW
        jdump(OUT / f"{t}.json", f)
    jdump(OUT / "_state.json", st)
    h = jload(LOG_DIR / "short_engine.json", []) or []
    h.append(LOG)
    jdump(LOG_DIR / "short_engine.json", h[-60:])
    print(json.dumps(LOG)[:2000])


if __name__ == "__main__":
    main()
