"""Check data/ideas/*.json before a commit: python _tools/check_ideas.py
Prints every problem and exits with 1, so that a broken or oversized note never reaches the page."""
import json, re, sys, os
D = "data/ideas/"
bad = []
def err(*a): bad.append(" ".join(str(x) for x in a))
def load(f):
    try:
        return json.load(open(D + f + ".json", encoding="utf-8"))
    except Exception as e:
        err(f, "does not parse:", e); return None
L, T, S, P, G = (load(f) for f in ("list", "themes", "stocks", "past", "log"))
if bad:
    print("\n".join(bad)); sys.exit(1)

DAY = re.compile(r"^20\d\d-\d\d-\d\d$"); SLUG = re.compile(r"^[a-z0-9-]+$")
VIEWS = {"Attractive", "Wait for lower", "Neutral", "Speculative", "Avoid here", "Cannot buy", "Not listed yet"}
RATE = {None, "Zero", "Very low", "Low", "Medium-low", "Medium", "Medium-high", "High", "Very high", "Extreme"}
BUY = {None, "Yes", "Probably", "Maybe", "Unlikely", "No"}
SAY = {"Bullish", "Bearish", "Mixed", "Neutral", "Cautious", "Cautious bull", "Process"}
ACT = {"", "bought", "sold", "short", "covered"}
def text(where, s, mx, mn=1):
    if not isinstance(s, str) or not mn <= len(s) <= mx: err(where, "text length", len(s) if isinstance(s, str) else s, "allowed", mn, "to", mx)
    elif re.search(r"undefined|NaN|TODO|\?\?|<[a-z]", s): err(where, "placeholder or tag in text")
def day(where, d):
    if not DAY.match(d or ""): err(where, "bad date", d)
def slug(where, s):
    if not SLUG.match(s or ""): err(where, "bad article slug", s)

# ---- the list and its one-page notes
seen, nums = set(), set()
for r in L["rows"]:
    w = f"list {r.get('n')} {r.get('name')}"
    for k in ("n", "name", "x", "p", "v", "call", "what", "now", "pro", "con", "watch", "flip", "ia", "asof"):
        if k not in r: err(w, "misses", k)
    if any(k not in r for k in ("v", "call", "what", "now", "pro", "con", "watch", "flip", "ia")): continue
    if r["n"] in nums: err(w, "number used twice")
    nums.add(r["n"])
    if r.get("t"):
        if r["t"] in seen: err(w, "ticker used twice", r["t"])
        seen.add(r["t"])
        if bool(r.get("us")) != ("." not in r["t"]): err(w, "us flag does not match the ticker")
    if r["v"] not in VIEWS: err(w, "unknown view", r["v"])
    for k in ("r", "w"):
        if r.get(k) is not None and r[k] not in (1, 2, 3, 4, 5): err(w, k, "must be 1 to 5")
    text(w + " call", r["call"], 170, 40); text(w + " what", r["what"], 230, 40); text(w + " now", r["now"], 460, 100)
    text(w + " flip", r["flip"], 170, 15); text(w + " ia", r["ia"], 320, 15)
    for k, a, b in (("pro", 2, 4), ("con", 2, 4)):
        if not a <= len(r[k]) <= b: err(w, k, "needs", a, "to", b, "points")
        for x in r[k]: text(w + " " + k, x, 145, 10)
    if not 1 <= len(r["watch"]) <= 4: err(w, "watch needs 1 to 4 dates")
    for x in r["watch"]:
        if len(x) != 2: err(w, "watch entry", x)
        else: text(w + " watch", x[0], 26); text(w + " watch", x[1], 110)
    if r.get("good") and r.get("bad"):
        if not r["good"]["p"] > r["bad"]["p"] > 0: err(w, "good case must be above bad case")
        text(w + " good", r["good"]["l"], 80); text(w + " bad", r["bad"]["l"], 80)
    if r.get("hr") not in RATE or r.get("hw") not in RATE: err(w, "his risk/reward", r.get("hr"), r.get("hw"))
    if r.get("hp") not in BUY: err(w, "would he buy", r.get("hp"))
    if r.get("side", "long") not in ("long", "short", "avoid"): err(w, "side", r["side"])
    day(w, r["asof"])
day("list added", L["added"]); day("list asof", L["asof"]); text("list status", L.get("status") or " ", 400)
for x in L.get("take", []): text("list take", x[0], 70); text("list take " + x[0], x[1], 460)

# ---- the Themes-tab basket must hold the same tickers
try:
    k = next(x for x in json.load(open("data/themes_config.json", encoding="utf-8"))["themes"] if x["id"] == "irr27")
    live = {r["t"] for r in L["rows"] if r.get("t") and not r.get("out") and r.get("side", "long") == "long"}
    if set(k["tickers"]) != live: err("themes_config irr27: missing", sorted(live - set(k["tickers"])), "extra", sorted(set(k["tickers"]) - live))
except StopIteration:
    err("themes_config: theme irr27 is gone")

# ---- themes
for o in (T, S):
    day("upto", o["upto"])
if T["upto"] != S["upto"] or T["read"] != S["read"]: err("themes and stocks disagree on upto/read")
for t in T["rows"]:
    w = "theme " + t["id"]
    if t["st"] not in SAY: err(w, "stance", t["st"])
    text(w + " one", t["one"], 170); text(w + " check", t["check"], 380)
    if not 2 <= len(t["now"]) <= 6: err(w, "needs 2 to 6 points")
    for x in t["now"]: text(w, x, 340)
    if len(t["turn"]) > 6: err(w, "at most 6 turning points")
    for x in t["turn"]: text(w + " turn", x[0], 20); text(w + " turn", x[1], 150)
    if len(t["src"]) > 12 or t["nsrc"] < len(t["src"]): err(w, "sources")
    for d, s in t["src"]: day(w, d); slug(w, s)
    for x in t["win"] + t["lose"]:
        if x not in T["names"]: err(w, "no display name for", x)

# ---- stocks
ids = set()
for r in S["rows"]:
    w = "stock " + r["t"]
    if r["t"] in ids: err(w, "listed twice")
    ids.add(r["t"])
    if r["st"] not in SAY: err(w, "stance", r["st"])
    if not re.match(r"^[A-Z][a-z]{2} 20\d\d$", r["last"]): err(w, "last", r["last"])
    text(w, r["x"], 540, 30)
    if len(r["log"]) > 10: err(w, "at most 10 entries in the timeline")
    if [e[0] for e in r["log"]] != sorted(e[0] for e in r["log"]): err(w, "timeline out of order")
    for e in r["log"]:
        day(w, e[0]); slug(w, e[1]); text(w + " " + e[0], e[4], 240)
        if e[2] not in ("bull", "bear", "mixed", "neutral") or e[3] not in ACT: err(w, e[0], "stance or action", e[2], e[3])
    for d, s in r["src"]: day(w, d); slug(w, s)

# ---- past lists, holdings, update log
for x in P["lists"]:
    w = "past " + x["id"]; day(w, x["d0"]); slug(w, x["slug"])
    if x.get("d1"): day(w, x["d1"])
    if len({r["t"] for r in x["rows"]}) != len(x["rows"]): err(w, "ticker used twice")
    for r in x["rows"]:
        if r["side"] not in ("long", "short", "avoid") or r.get("r") not in RATE or r.get("w") not in RATE or r.get("p") not in BUY: err(w, r)
for h in P["hold"]:
    day("holdings", h["d"]); slug("holdings", h["slug"])
    if sum(v for _, v in h["w"]) > 101: err("holdings", h["d"], "weights above 100%")
    for t, _ in h["w"]:
        if t not in P["names"]: err("holdings: no display name for", t)
for e in G["rows"]: day("log", e["d"]); text("log", e["x"], 260)
if [e["d"] for e in G["rows"]] != sorted((e["d"] for e in G["rows"]), reverse=True): err("log: newest entry must come first")
for f, mx in (("list", 260), ("themes", 90), ("stocks", 220), ("past", 40), ("log", 20)):
    kb = os.path.getsize(D + f + ".json") / 1024
    if kb > mx: err(f, f"is {kb:.0f} KB, above {mx} KB")
print("\n".join(bad) if bad else f"OK: {len(L['rows'])} notes, {len(T['rows'])} themes, {len(S['rows'])} stocks, {len(P['lists'])} past lists; articles read to {S['upto']}")
sys.exit(1 if bad else 0)
