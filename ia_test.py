import json, re, time, html, requests, xml.etree.ElementTree as ET
B = "https://irrationalanalysis.substack.com"
S = requests.Session(); S.headers.update({"User-Agent": "BMR-Com research terminal (github.com/BMR-Com/stocks-anlsyis)"})
out = {}
for u in ("/feed", "/sitemap.xml", "/api/v1/posts/2026-irrational-ideas", "/p/2026-irrational-ideas"):
    try:
        r = S.get(B + u, timeout=60); out[u] = [r.status_code, len(r.content), r.headers.get("content-type")]
    except Exception as e: out[u] = repr(e)[:200]
print(out)
sl = [x.split("/p/")[1] for x in re.findall(r"<loc>([^<]+/p/[^<]+)</loc>", S.get(B + "/sitemap.xml", timeout=60).text)]
meta = []
for s in dict.fromkeys(sl):
    for k in range(4):
        r = S.get(f"{B}/api/v1/posts/{s}", timeout=60)
        if r.status_code == 200: break
        time.sleep(10 * (k + 1))
    if r.status_code != 200: meta.append({"slug": s, "err": r.status_code}); continue
    p = r.json(); meta.append({"slug": s, "t": p["title"], "s": p.get("subtitle"), "d": p["post_date"][:10], "a": p["audience"], "w": p.get("wordcount")}); time.sleep(.6)
json.dump({"probe": out, "meta": meta}, open("ia_meta.json", "w"), ensure_ascii=False, indent=0); print(len(meta), sum("err" in m for m in meta))
