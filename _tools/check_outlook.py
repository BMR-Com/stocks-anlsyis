"""Check data/outlook/outlook.json before a commit: python _tools/check_outlook.py"""
import json, re, sys
D = json.load(open("data/outlook/outlook.json", encoding="utf-8")); bad = []
K = {"spx","us","eu","jp","em","y10","fed","dur","cr","usd","gold","oil","gdp"}
ids = [f["id"] for f in D["firms"]]
if len(ids) != len(set(ids)): bad.append("id used twice")
for f in D["firms"]:
    w = f["id"]
    if f["read"] not in {"report","page","press"}: bad.append(w + " read")
    if not re.match(r"^(20\d\d-\d\d(-\d\d)?)?$", f["d"]): bad.append(w + " date")
    for u in [f["u"]] + [m[1] for m in f["more"]]:
        if not u.startswith("https://"): bad.append(w + " link")
    if not 150 <= len(f["s"]) <= 640: bad.append(f"{w} summary length {len(f['s'])}")
    if not 20 <= len(f["risk"]) <= 170: bad.append(f"{w} risk length {len(f['risk'])}")
    for k, v in f["c"].items():
        if k not in K or v[0] not in ("+","=","-","") or not 1 <= len(v[1]) <= 46: bad.append(f"{w} cell {k} {v}")
print("\n".join(bad) or f"OK: {len(ids)} outlooks"); sys.exit(bool(bad))
