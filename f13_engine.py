"""13F institutional holders for the Financials tab, from the SEC Form 13F data sets.

Each data-set zip covers three months of 13F filings. We read the newest three, map CUSIPs to our tickers
(OpenFIGI, cached), keep share holdings (no options), and write per company:
    data/sec/13f/<T>.json   holders count, total shares/value per quarter, top holders with quarter-on-quarter change,
                            biggest buyers and sellers, new and closed positions
Only re-runs when SEC publishes a new zip (or SEC13F_FORCE=1). Log to logs/sec/f13_engine.json.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import requests

csv.field_size_limit(10 ** 8)
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "sec" / "13f"
LOG_DIR = ROOT / "logs" / "sec"
TMP = ROOT / "cache13f"
for d in (OUT, LOG_DIR, TMP):
    d.mkdir(parents=True, exist_ok=True)
NOW = dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
CONTACT = os.environ.get("SEC_CONTACT", "").strip()
UA = {"User-Agent": f"BMR-Com Research {CONTACT}" if CONTACT else "BMR-Com stocks research terminal (github.com/BMR-Com/stocks-anlsyis)"}
LOG = {"run": NOW, "errors": []}
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"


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


def zip_links():
    r = requests.get(PAGE, headers=UA, timeout=60)
    r.raise_for_status()
    links = sorted(set(re.findall(r'href="([^"]+_form13f\.zip)"', r.text)))
    out = []
    mon = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
    for l in links:
        url = l if l.startswith("http") else "https://www.sec.gov" + l
        name = url.rsplit("/", 1)[-1]
        m = re.match(r"(\d{2})([a-z]{3})(\d{4})-(\d{2})([a-z]{3})(\d{4})_form13f", name)
        q = re.match(r"(\d{4})q(\d)_form13f", name)
        if m:
            end = dt.date(int(m.group(6)), mon[m.group(5)], int(m.group(4)))
        elif q:
            end = dt.date(int(q.group(1)), int(q.group(2)) * 3, 28)
        else:
            continue
        out.append((end, url, name))
    return sorted(out)


def cusip_ok(c):
    """CUSIP check digit."""
    if not re.fullmatch(r"[0-9A-Z*@#]{9}", c or ""):
        return False
    tot = 0
    for i, ch in enumerate(c[:8]):
        v = int(ch) if ch.isdigit() else (ord(ch) - 55 if ch.isalpha() else {"*": 36, "@": 37, "#": 38}[ch])
        if i % 2:
            v *= 2
        tot += v // 10 + v % 10
    return str((10 - tot % 10) % 10) == c[8]


def norm(name):
    n = re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper())
    return [w for w in n.split() if w not in {"THE", "INC", "CORP", "CO", "CORPORATION", "LTD", "PLC", "NV", "SA", "AG", "HLDGS", "HOLDINGS", "GROUP", "COM"}]


def openfigi(cusips, cache):
    todo = [c for c in cusips if c not in cache]
    LOG["figi_todo"] = len(todo)
    for i in range(0, len(todo), 10):
        jobs = [{"idType": "ID_CUSIP", "idValue": c} for c in todo[i:i + 10]]
        for attempt in range(4):
            try:
                r = requests.post("https://api.openfigi.com/v3/mapping", json=jobs, headers={"Content-Type": "application/json"}, timeout=60)
            except Exception as e:
                LOG["errors"].append(f"openfigi: {e}")
                return cache
            if r.status_code == 429:
                time.sleep(15)
                continue
            break
        if r.status_code != 200:
            LOG["errors"].append(f"openfigi HTTP {r.status_code}")
            return cache
        for c, res in zip(todo[i:i + 10], r.json()):
            data = res.get("data") or []
            us = [d for d in data if d.get("exchCode") == "US"] or data
            cache[c] = (us[0].get("ticker") or "").replace("/", "-") if us else ""
        time.sleep(2.5)  # 25 requests a minute without an API key
    return cache


def read_zip(path, targets_by_name, cusip2t, want_candidates):
    """Return holdings[(period)][ticker][filer_cik] = (shares, value), filer names, candidate cusip values."""
    z = zipfile.ZipFile(path)
    names = {n.split("/")[-1].upper(): n for n in z.namelist()}

    def rows(fname):
        with z.open(names[fname]) as fh:
            rd = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="\t")
            for r in rd:
                yield r
    sub = {}
    for r in rows("SUBMISSION.TSV"):
        if r.get("SUBMISSIONTYPE", "").startswith("13F-HR"):
            sub[r["ACCESSION_NUMBER"]] = (r.get("CIK"), r.get("PERIODOFREPORT"), r.get("FILING_DATE"))
    cover = {}
    for r in rows("COVERPAGE.TSV"):
        cover[r["ACCESSION_NUMBER"]] = (r.get("FILINGMANAGER_NAME"), (r.get("ISAMENDMENT") or "").upper() in ("Y", "TRUE", "1"),
                                        (r.get("AMENDMENTTYPE") or "").upper())
    hold = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0.0, 0.0])))
    cand = defaultdict(float)
    cand_name = {}
    for r in rows("INFOTABLE.TSV"):
        acc = r.get("ACCESSION_NUMBER")
        if acc not in sub:
            continue
        if (r.get("PUTCALL") or "").strip() or (r.get("SSHPRNAMTTYPE") or "SH").upper() != "SH":
            continue
        cu = (r.get("CUSIP") or "").upper()
        try:
            val = float(r.get("VALUE") or 0)
            sh = float(r.get("SSHPRNAMT") or 0)
        except ValueError:
            continue
        if want_candidates:
            toks = norm(r.get("NAMEOFISSUER"))
            if toks and toks[0] in targets_by_name:
                cand[cu] += val
                cand_name[cu] = r.get("NAMEOFISSUER")
        t = cusip2t.get(cu)
        if not t:
            continue
        cik, per, fdate = sub[acc]
        h = hold[(per, acc)][t]
        h[cik][0] += sh
        h[cik][1] += val
    return hold, sub, cover, cand, cand_name


def main():
    uni = (jload(ROOT / "data" / "sec" / "universe.json", {}) or {}).get("companies", [])
    if not uni:
        print("no universe")
        return
    st = jload(OUT / "_state.json", {}) or {}
    try:
        links = zip_links()
    except Exception as e:
        LOG["errors"].append(f"13F page: {e}")
        links = []
    LOG["zips_listed"] = len(links)
    if not links:
        h = jload(LOG_DIR / "f13_engine.json", []) or []
        h.append(LOG)
        jdump(LOG_DIR / "f13_engine.json", h[-40:])
        return
    newest = links[-3:]
    key = [n for _, _, n in newest]
    tick_now = sorted(u["t"] for u in uni)
    VERSION = 2  # bump to rebuild from the cached zips after a logic change
    if st.get("processed") == key and st.get("tickers") == tick_now and st.get("v") == VERSION and os.environ.get("SEC13F_FORCE") != "1":
        LOG["skipped"] = "no new data set"
        h = jload(LOG_DIR / "f13_engine.json", []) or []
        h.append(LOG)
        jdump(LOG_DIR / "f13_engine.json", h[-40:])
        print("13F: nothing new")
        return
    paths = []
    for end, url, name in newest:
        p = TMP / name
        if not p.exists():
            r = requests.get(url, headers=UA, timeout=600, stream=True)
            r.raise_for_status()
            with open(p, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        paths.append(p)
    LOG["zips"] = key
    # CUSIP -> ticker map (cached in the repo)
    cmap = jload(OUT / "_cusip_map.json", {}) or {}
    t2names = {}
    for u in uni:
        toks = norm(u.get("n") or "")
        if toks:
            t2names.setdefault(toks[0], []).append(u["t"])
    known = {c: t for c, t in cmap.items() if t}
    tick = set(tick_now)
    need_map = any(t not in set(known.values()) for t in tick)
    # first pass on the newest zip finds candidate CUSIPs by issuer name when some tickers have no CUSIP yet
    hold_all, subs, covers = defaultdict(dict), {}, {}
    cand_tot, cand_name = defaultdict(float), {}
    for i, p in enumerate(reversed(paths)):
        want = need_map and i == 0
        hold, sub, cover, cand, cn = read_zip(p, t2names, {c: t for c, t in known.items() if t in tick}, want)
        if want:
            for c, v in cand.items():
                cand_tot[c] += v
            cand_name.update(cn)
            top = sorted(cand_tot, key=lambda c: -cand_tot[c])[:1500]
            cmap = openfigi(top, cmap)
            jdump(OUT / "_cusip_map.json", cmap)
            known = {c: t for c, t in cmap.items() if t}
            # fallback for names OpenFIGI could not map: biggest CUSIP by value whose issuer name starts like the company
            have = set(known.values())
            for u in uni:
                if u["t"] in have:
                    continue
                toks = norm(u.get("n") or "")
                best = sorted((c for c in cand_tot if cusip_ok(c) and norm(cand_name.get(c))[:2] == toks[:2]), key=lambda c: -cand_tot[c])
                if best and best[0] not in cmap:
                    known[best[0]] = u["t"]
                    LOG.setdefault("name_matched", []).append(f"{u['t']}={best[0]}")
            hold, sub, cover, _, _ = read_zip(p, t2names, {c: t for c, t in known.items() if t in tick}, False)
        for k, v in hold.items():
            hold_all[k] = v
        subs.update(sub)
        covers.update(cover)
    # assemble per period: latest original filing per filer, restatements replace, new-holdings amendments add
    per_filer = defaultdict(lambda: defaultdict(dict))  # per -> cik -> acc info
    for (per, acc), tmap in hold_all.items():
        cik, _, fdate = subs.get(acc, (None, per, ""))
        name, is_am, am_type = covers.get(acc, ("", False, ""))
        per_filer[per][cik][acc] = (fdate or "", is_am, am_type, tmap, name)
    def iso(per):
        try:
            return dt.datetime.strptime(per, "%d-%b-%Y").date().isoformat()
        except Exception:
            return per
    agg = {}  # iso period -> ticker -> cik -> [sh, val, name]
    filers_per = {}
    for per, filers in per_filer.items():
        P = iso(per)
        out = defaultdict(dict)
        filers_per[P] = len(filers)
        for cik, accs in filers.items():
            items = sorted(accs.values(), key=lambda x: x[0])
            base = {}
            name = ""
            for fdate, is_am, am_type, tmap, nm in items:
                name = nm or name
                if not is_am or "RESTATEMENT" in am_type:
                    base = {t: list(v.get(cik, [0, 0])) for t, v in tmap.items()}
                else:
                    for t, v in tmap.items():
                        b = base.setdefault(t, [0, 0])
                        b[0] += v.get(cik, [0, 0])[0]
                        b[1] += v.get(cik, [0, 0])[1]
            for t, (sh, val) in base.items():
                if sh > 0:
                    out[t][cik] = [sh, val, name]
        for t, hh in out.items():
            px = sorted(v[1] / v[0] for v in hh.values() if v[0] > 0 and v[1] > 0)
            if len(px) >= 20:
                med = px[len(px) // 2]
                bad = [c for c, v in hh.items() if v[0] > 0 and not (med / 4 <= v[1] / v[0] <= med * 4)]
                for c in bad:
                    del hh[c]
                if bad:
                    LOG.setdefault("outliers_dropped", {})[f"{t} {P}"] = len(bad)
        agg[P] = out
    periods = sorted(agg)
    # the newest quarter counts once most managers have filed (13F is due 45 days after quarter end)
    full = [p for p in periods if filers_per[p] >= 0.7 * max(filers_per.values())]
    LOG["periods"] = {p: filers_per[p] for p in periods}
    if not full:
        LOG["errors"].append("no complete quarter")
        return
    cur = full[-1]
    prior = max([p for p in periods if p < cur and p in full] or [None]) if len(full) > 1 else None
    written = 0
    for u in uni:
        t = u["t"]
        old = jload(OUT / f"{t}.json", {}) or {}
        hist = {h["p"]: h for h in old.get("hist", [])}
        for p in full:
            hh = agg[p].get(t, {})
            if hh:
                hist[p] = {"p": p, "holders": len(hh), "sh": sum(v[0] for v in hh.values()), "val": sum(v[1] for v in hh.values())}
        now = agg[cur].get(t, {})
        if not now:
            continue
        before = agg[prior].get(t, {}) if prior else {}
        rows = []
        for cik, (sh, val, nm) in now.items():
            p0 = before.get(cik, [0, 0, ""])[0] if before else None
            rows.append({"n": nm, "cik": cik, "sh": sh, "val": val, "chg": (sh - p0) if p0 is not None else None, "new": bool(before) and cik not in before})
        sold = [{"n": v[2], "cik": cik, "sh": 0, "val": 0, "chg": -v[0], "out": True} for cik, v in before.items() if cik not in now]
        rows.sort(key=lambda r: -r["sh"])
        chg = [r for r in rows if r["chg"]] + sold
        obj = {"t": t, "period": cur, "prior": prior, "updated": NOW, "src": "SEC Form 13F data sets",
               "cusips": sorted(c for c, x in known.items() if x == t),
               "holders": len(now), "sh": sum(r["sh"] for r in rows), "val": sum(r["val"] for r in rows),
               "new_n": sum(1 for r in rows if r.get("new")), "out_n": len(sold),
               "top": rows[:40],
               "buyers": sorted([r for r in chg if (r["chg"] or 0) > 0], key=lambda r: -r["chg"])[:15],
               "sellers": sorted([r for r in chg if (r["chg"] or 0) < 0], key=lambda r: r["chg"])[:15],
               "hist": sorted(hist.values(), key=lambda h: h["p"])[-24:]}
        jdump(OUT / f"{t}.json", obj)
        written += 1
    st.update({"processed": key, "tickers": tick_now, "period": cur, "v": VERSION})
    jdump(OUT / "_state.json", st)
    LOG.update({"period": cur, "prior": prior, "written": written, "mapped": len(set(known.values()) & tick)})
    h = jload(LOG_DIR / "f13_engine.json", []) or []
    h.append(LOG)
    jdump(LOG_DIR / "f13_engine.json", h[-40:])
    print(json.dumps(LOG)[:3000])


if __name__ == "__main__":
    main()
