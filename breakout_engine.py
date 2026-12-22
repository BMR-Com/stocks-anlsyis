#!/usr/bin/env python3
"""
Weekly Breakouts: purely technical weekly buy (breakout) and sell (breakdown) lists, with a
full technical picture per name and a tracked record of every past week's picks.

Reads the daily price store (hist_store.py / data/hist). Writes:
  data/breakouts/weeks/<YYYY-MM-DD>.json  frozen weekly list (the week's last close), written once
  data/breakouts/latest.json              most recent frozen list + live marks + price series
  data/breakouts/history.json             every frozen pick marked to market, with summary stats

The weekly list always uses the last completed week's final close. Daily runs only mark the
tracked picks to market; a week is frozen once and never rewritten.

Run:  python breakout_engine.py               (normal run)
      python breakout_engine.py --backfill 12 (freeze the last 12 completed weeks point-in-time)
"""
import os, sys, json, glob, argparse, datetime as dt
import numpy as np
import pandas as pd
import hist_store as HS

OUT = os.path.join("data", "breakouts")
WEEKS = os.path.join(OUT, "weeks")
BARS = 1000          # history kept per symbol for computation (enough for 52w + 200d slope + backfill)
TOPN = 10
HOLD = 20            # trading days a pick is tracked (4 weeks)

# screen thresholds
MIN_PX, MIN_ADV = 10.0, 20e6
VOL_X = 1.4
RS_BUY, RS_SELL = 70, 30
EXT = 0.07


def r2(x, nd=None):
    if x is None or not np.isfinite(x):
        return None
    if nd is None:
        ax = abs(x)
        nd = 2 if ax >= 10 else 3 if ax >= 1 else 4
    return round(float(x), nd)


# ---------------------------------------------------------------- indicators (all causal)
def sma(a, n):
    s = pd.Series(a).rolling(n, min_periods=n).mean().to_numpy()
    return s


def ema(a, n):
    return pd.Series(a).ewm(span=n, adjust=False).mean().to_numpy()


def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    up = pd.Series(np.where(d > 0, d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.where(d < 0, -d, 0.0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100).to_numpy()


def atr(h, l, c, n=14):
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    return pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


class Sym:
    """One symbol's arrays plus causal indicators over its last BARS bars."""

    def __init__(self, sym, meta, df):
        df = df.iloc[-BARS:]
        self.s, self.meta = sym, meta
        self.d = df.index.values.astype("datetime64[D]")
        self.o, self.h, self.l, self.c, self.v = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close", "Volume"))
        c = self.c
        self.m20 = ema(c, 20)
        self.s50, self.s150, self.s200 = sma(c, 50), sma(c, 150), sma(c, 200)
        self.rsi = rsi(c)
        m = ema(c, 12) - ema(c, 26)
        self.macd, self.sig = m, ema(m, 9)
        self.atr = atr(self.h, self.l, c)
        self.adv = sma(c * self.v, 50)
        self.vavg = sma(self.v, 50)
        # week key = the Friday of each bar's week
        wd = (self.d.astype("datetime64[D]").view("int64") - 4) % 7   # 1970-01-01 was a Thursday -> Mon=0
        self.wk = self.d + (4 - wd).astype("timedelta64[D]")
        self.pos = {str(x): i for i, x in enumerate(self.d)}

    def idx(self, date):
        return self.pos.get(date)


def week_start(S, i):
    k = S.wk[i]
    j = i
    while j > 0 and S.wk[j - 1] == k:
        j -= 1
    return j


def weekly_vol_ratio(S, i, ws):
    """This week's total volume vs the average of the prior 10 full weeks (scaled for short weeks)."""
    wv = S.v[ws:i + 1].sum()
    ndays = i + 1 - ws
    keys, sums, cnt = [], {}, {}
    j = ws - 1
    while j >= 0 and len(keys) <= 10:
        k = S.wk[j]
        if k not in sums:
            if len(keys) == 10:
                break
            keys.append(k); sums[k] = 0.0; cnt[k] = 0
        sums[k] += S.v[j]; cnt[k] += 1
        j -= 1
    if len(keys) < 6:
        return None
    per_day = np.mean([sums[k] / cnt[k] for k in keys])
    if per_day <= 0:
        return None
    return float((wv / ndays) / per_day)


def day_vol_ratio(S, ws, i, level, side):
    """Volume on the first day this week that closed through the level, vs the 50-day average before it."""
    for j in range(ws, i + 1):
        if (side == "b" and S.c[j] > level) or (side == "s" and S.c[j] < level):
            base = S.vavg[j - 1]
            return float(S.v[j] / base) if base and base > 0 else None
    return None


def rs_raw(S, i):
    if i < 252:
        return None
    c = S.c
    return 0.4 * (c[i] / c[i - 63] - 1) + 0.2 * (c[i] / c[i - 126] - 1) + 0.2 * (c[i] / c[i - 189] - 1) + 0.2 * (c[i] / c[i - 252] - 1)


# ---------------------------------------------------------------- support / resistance
def pivots(S, i, look=252, w=5):
    """Confirmed swing highs/lows in the last `look` bars up to i (a pivot needs w bars either side, all <= i)."""
    a = max(w, i - look)
    out = []
    for j in range(a, i - w + 1):
        lo, hi = j - w, j + w + 1
        if S.h[j] >= S.h[lo:hi].max():
            out.append((S.h[j], j, "h"))
        if S.l[j] <= S.l[lo:hi].min():
            out.append((S.l[j], j, "l"))
    return out


def clusters(pv, tol):
    pv = sorted(pv, key=lambda x: x[0])
    cl = []
    for p, j, k in pv:
        if cl and p - np.mean(cl[-1]["p"]) <= tol:
            cl[-1]["p"].append(p); cl[-1]["j"].append(j)
        else:
            cl.append({"p": [p], "j": [j]})
    return [{"p": float(np.mean(c["p"])), "n": len(c["p"]), "last": max(c["j"])} for c in cl]


def levels(S, i, extra):
    """Up to 3 supports and 3 resistances around close i. extra: list of (price, label)."""
    a = S.atr[i]
    c = S.c[i]
    tol = 0.6 * a
    cl = clusters(pivots(S, i), tol)
    items = [{"p": x["p"], "n": x["n"], "k": ["pivot"], "last": x["last"]} for x in cl]
    for p, lab in extra:
        if p is None or not np.isfinite(p):
            continue
        hit = [x for x in items if abs(x["p"] - p) <= tol]
        if hit:
            hit[0]["k"].append(lab); hit[0]["n"] += 1
            if lab in ("breakout", "breakdown"):
                hit[0]["p"] = float(p)     # the exact trigger level wins over the cluster average
        else:
            items.append({"p": float(p), "n": 1, "k": [lab], "last": i})

    def pick(side):
        if side == "s":
            cand = [x for x in items if x["p"] < c - 0.15 * a]
            cand.sort(key=lambda x: c - x["p"])
        else:
            cand = [x for x in items if x["p"] > c + 0.15 * a]
            cand.sort(key=lambda x: x["p"] - c)
        # prefer meaningful levels: tested twice or a named level, else nearest
        good = [x for x in cand if x["n"] >= 2 or x["k"] != ["pivot"]]
        rest = [x for x in cand if x not in good]
        sel = (good + rest)[:3] if len(good) < 3 else good[:3]
        sel.sort(key=lambda x: abs(x["p"] - c))
        return [{"p": r2(x["p"]), "n": x["n"], "k": "/".join(dict.fromkeys(x["k"]))} for x in sel]
    return pick("s"), pick("r")


# ---------------------------------------------------------------- outlook text
def outlooks(S, i):
    c = S.c[i]
    # short term: 20d EMA, RSI, MACD
    sc = 0
    sc += 1 if c > S.m20[i] else -1
    r = S.rsi[i]
    sc += 1 if r > 55 else -1 if r < 45 else 0
    mh = S.macd[i] - S.sig[i]
    sc += 1 if mh > 0 else -1
    st = "Bullish" if sc >= 2 else "Bearish" if sc <= -2 else "Neutral"
    st_r = (f"{'above' if c > S.m20[i] else 'below'} 20d EMA, RSI {r:.0f}"
            f"{' (overbought)' if r >= 75 else ' (oversold)' if r <= 25 else ''}, MACD {'above' if mh > 0 else 'below'} signal")
    # medium term: 50d trend + Weinstein stage
    s50, s50p = S.s50[i], S.s50[i - 20]
    s150, s150p = S.s150[i], S.s150[i - 20]
    up50 = s50 > s50p
    if c > s150 and s150 > s150p:
        stage = "Stage 2 advance"
    elif c < s150 and s150 < s150p:
        stage = "Stage 4 decline"
    elif s150 >= s150p:
        stage = "Stage 3 top/churn" if c < s150 else "Stage 1→2 transition"
    else:
        stage = "Stage 1 base" if c > s150 else "Stage 4 decline"
    m = (1 if c > s50 else -1) + (1 if up50 else -1) + (1 if "2" in stage[:7] else -1 if "4" in stage[:7] else 0)
    mt = "Bullish" if m >= 2 else "Bearish" if m <= -2 else "Neutral"
    mt_r = f"{'above' if c > s50 else 'below'} a {'rising' if up50 else 'falling'} 50d SMA; {stage}"
    # long term: 200d slope, 52w position, weekly trend (10wk vs 40wk ~ 50d vs 200d)
    s200, s200p = S.s200[i], S.s200[i - 22]
    hi, lo = S.h[max(0, i - 251):i + 1].max(), S.l[max(0, i - 251):i + 1].min()
    posn = (c - lo) / (hi - lo) if hi > lo else 0.5
    wup = s50 > s200
    l_ = (1 if s200 > s200p else -1) + (1 if posn > 0.66 else -1 if posn < 0.33 else 0) + (1 if wup and c > s200 else -1 if not wup and c < s200 else 0)
    lt = "Bullish" if l_ >= 2 else "Bearish" if l_ <= -2 else "Neutral"
    lt_r = (f"200d SMA {'rising' if s200 > s200p else 'falling'}, price in the {'upper' if posn > 0.66 else 'lower' if posn < 0.33 else 'middle'} "
            f"third of its 52w range ({posn * 100:.0f}%), weekly trend {'up' if wup else 'down'}")
    return {"st": [st, st_r], "mt": [mt, mt_r], "lt": [lt, lt_r]}, stage, posn


# ---------------------------------------------------------------- per-symbol evaluation at bar i
def features(S, i):
    if i is None or i < 260:
        return None
    c = S.c[i]
    adv = S.adv[i]
    if not (c > MIN_PX and np.isfinite(adv) and adv > MIN_ADV):
        return None
    ws = week_start(S, i)
    if ws < 60:
        return None
    hi50, lo50 = S.h[ws - 50:ws].max(), S.l[ws - 50:ws].min()
    hi252, lo252p = S.h[max(0, ws - 252):ws].max(), S.l[max(0, ws - 252):ws].min()
    h52, l52 = S.h[max(0, i - 251):i + 1].max(), S.l[max(0, i - 251):i + 1].min()
    return {"i": i, "ws": ws, "c": c, "hi50": hi50, "lo50": lo50, "hi252": hi252, "lo252": lo252p,
            "h52": h52, "l52": l52, "vr": weekly_vol_ratio(S, i, ws), "rs": rs_raw(S, i)}


def base_info(S, ws, level, side):
    """Base before the week: bars since the pivot extreme, depth, and range contraction."""
    seg_h, seg_l = S.h[ws - 50:ws], S.l[ws - 50:ws]
    j = ws - 50 + (int(np.argmax(seg_h)) if side == "b" else int(np.argmin(seg_l)))
    blen = ws - j
    a = j if blen >= 8 else ws - 15
    if side == "b":
        other = S.l[a:ws].min()
        depth = (level - other) / level
    else:
        other = S.h[a:ws].max()
        depth = (other - level) / level
    # contraction: daily range% over the last third of the base vs the first third
    seg = slice(a, ws)
    rng = (S.h[seg] - S.l[seg]) / S.c[seg]
    n = len(rng)
    contr = None
    if n >= 9:
        k = n // 3
        contr = float(rng[-k:].mean() / max(rng[:k].mean(), 1e-9))
    return blen, float(depth), other, contr


def distribution_days(S, i, n=25):
    cnt = 0
    for j in range(i - n + 1, i + 1):
        if S.c[j] < S.c[j - 1] * 0.99 and S.v[j] > S.vavg[j - 1]:
            cnt += 1
    return cnt


def failed_breakout(S, i):
    """A 50-day-high close in the last 40 bars whose breakout level has since been lost."""
    for j in range(i - 40, i - 2):
        lvl = S.h[j - 50:j].max()
        if S.c[j] > lvl and S.c[i] < lvl:
            return float(lvl)
    return None


def screen(S, f, rs_pct):
    """Return ('b'|'s', info) when the symbol passes the buy or sell screen at bar i, else None."""
    i, ws, c = f["i"], f["ws"], f["c"]
    wvr = f["vr"]
    if wvr is None:
        return None
    s50, s150, s200, s200p = S.s50[i], S.s150[i], S.s200[i], S.s200[i - 22]
    prev = S.c[ws - 1]
    # ---- buy: fresh close above the prior 50d / 52w high this week
    if c > f["hi50"] and prev <= f["hi50"]:
        tmpl = (c > s50 > s150 > s200) and s200 > s200p and c >= 0.75 * f["h52"] and c >= 1.30 * f["l52"]
        dvr = day_vol_ratio(S, ws, i, f["hi50"], "b")
        vr = max(wvr, dvr or 0)
        if tmpl and rs_pct >= RS_BUY and vr < VOL_X:
            return "wb", {"lvl": f["hi50"], "why": f"broke out on light volume ({vr:.1f}x) - needs volume confirmation", "vr": vr}
        if tmpl and vr >= VOL_X and rs_pct >= RS_BUY:
            lvl = f["hi50"]
            blen, depth, blow, contr = base_info(S, ws, lvl, "b")
            hi52 = c > f["hi252"]
            if blen >= 15 and depth <= 0.35:
                setup = f"{blen // 5}-week base breakout"
            else:
                setup = "Donchian 50-day high breakout"
            if hi52:
                setup += " · 52-week high"
            ext = (c - lvl) / lvl
            tight = max(0.0, 1 - depth / 0.35) * 0.6 + (max(0.0, min(1.0, 1.5 - (contr or 1.0))) * 0.4)
            if blen < 15:
                tight *= 0.6
            score = 0.45 * rs_pct / 99 + 0.30 * min(vr / 3.0, 1.0) + 0.25 * tight - (0.1 if ext > EXT else 0)
            return "b", {"vr": vr, "wvr": wvr, "dvr": dvr, "lvl": lvl, "blen": blen, "depth": depth, "blow": blow, "contr": contr, "setup": setup,
                         "ext": ext, "tight": tight, "score": score}
    # ---- sell: fresh close below the prior 50d low this week
    if c < f["lo50"] and prev >= f["lo50"]:
        tmpl = (c < s50 < s200) and s200 < s200p
        dvr = day_vol_ratio(S, ws, i, f["lo50"], "s")
        vr = max(wvr, dvr or 0)
        if tmpl and rs_pct <= RS_SELL and vr < VOL_X:
            return "ws", {"lvl": f["lo50"], "why": f"broke down on light volume ({vr:.1f}x) - weak but unconfirmed", "vr": vr}
        if tmpl and vr >= VOL_X and rs_pct <= RS_SELL:
            lvl = f["lo50"]
            blen, depth, bhigh, contr = base_info(S, ws, lvl, "s")
            dd = distribution_days(S, i)
            fb = failed_breakout(S, i)
            setup = "50-day low breakdown"
            if c < f["lo252"]:
                setup = "52-week low breakdown"
            if blen >= 15 and depth <= 0.35:
                setup = f"{blen // 5}-week range breakdown" + (" · 52-week low" if c < f["lo252"] else "")
            if fb:
                setup += " · failed breakout"
            ext = (lvl - c) / lvl
            signs = min(dd / 6, 1.0) * 0.6 + (0.4 if fb else 0)
            score = 0.45 * (100 - rs_pct) / 99 + 0.30 * min(vr / 3.0, 1.0) + 0.25 * signs - (0.1 if ext > EXT else 0)
            return "s", {"vr": vr, "wvr": wvr, "dvr": dvr, "lvl": lvl, "blen": blen, "depth": depth, "blow": bhigh, "contr": contr, "setup": setup,
                         "ext": ext, "dd": dd, "fb": fb, "score": score}
    # ---- setting up: trend template / downtrend, within 5% of the pivot, not yet through it
    if prev is not None and f["hi50"] * 0.95 <= c <= f["hi50"] and rs_pct >= 80:
        if (c > s50 > s150 > s200) and s200 > s200p and c >= 1.30 * f["l52"]:
            blen, depth, _, contr = base_info(S, ws, f["hi50"], "b")
            if blen >= 15 and depth <= 0.35 and (contr or 9) < 1.0:
                return "wb", {"lvl": f["hi50"], "why": f"{blen // 5}-week base, {depth * 100:.0f}% deep, range contracting - buy point above {f['hi50']:.2f}", "vr": wvr}
    if f["lo50"] <= c <= f["lo50"] * 1.05 and rs_pct <= 20:
        if (c < s50 < s200) and s200 < s200p:
            return "ws", {"lvl": f["lo50"], "why": f"weak RS sitting just above {f['lo50']:.2f} support - breakdown trigger below it", "vr": wvr}
    return None


def plan(S, i, side, info, sup, res):
    c, a = S.c[i], S.atr[i]
    lvl = info["lvl"]
    if side == "b":
        swing = S.l[i - 9:i + 1].min()
        stop = max(lvl - 1.0 * a, swing - 0.25 * a)
        stop = min(stop, c - 1.0 * a)
        stop = max(stop, c - 2.0 * a)          # never more than 2 ATR of room (extended / very volatile names)
        risk = c - stop
        nxt = [x["p"] for x in res if x["p"] >= c + risk]
        t1 = nxt[0] if nxt else c + 2 * risk
        mm = lvl + (lvl - info["blow"])
        t2 = mm if mm > t1 + 0.25 * risk else max(t1, c) + risk
        zone = [lvl, lvl * 1.05]
    else:
        swing = S.h[i - 9:i + 1].max()
        stop = min(lvl + 1.0 * a, swing + 0.25 * a)
        stop = max(stop, c + 1.0 * a)
        stop = min(stop, c + 2.0 * a)
        risk = stop - c
        nxt = [x["p"] for x in sup if x["p"] <= c - risk]
        t1 = nxt[0] if nxt else c - 2 * risk
        mm = lvl - (info["blow"] - lvl)
        t2 = mm if mm < t1 - 0.25 * risk else min(t1, c) - risk
        t2 = max(t2, c * 0.4)
        zone = [lvl * 0.95, lvl]
    rr = lambda t: abs(t - c) / risk if risk > 0 else None
    return {"zone": [r2(zone[0]), r2(zone[1])], "stop": r2(stop), "risk": r2(risk / c, 4),
            "t1": r2(t1), "t2": r2(t2), "r1": r2(rr(t1), 1), "r2": r2(rr(t2), 1)}


def summary_text(S, i, side, info, pick, sup, res, ol, stage, posn):
    tk = S.s
    c = S.c[i]
    lvl = info["lvl"]
    if side == "b":
        s1 = (f"{tk} closed the week at {c:.2f}, {info['ext'] * 100:.1f}% through its {lvl:.2f} pivot "
              f"({info['setup']}) on {pick['vr']:.1f}x its normal weekly volume, with an RS rating of {pick['rs']}.")
        s2 = (f"The trend template is intact (price above rising 50/150/200-day averages, {stage.lower()}), "
              f"and the stock sits {abs(1 - c / pick['h52']) * 100:.0f}% from its 52-week high.")
        sp = sup[0]["p"] if sup else lvl
        s3 = (f"While {lvl:.2f} holds as support the breakout stays valid; a close below {pick['stop']:.2f} "
              f"invalidates it. " + (f"First resistance is {res[0]['p']:.2f}." if res else "There is no overhead supply from the last year (price discovery)."))
        if info["ext"] > EXT:
            s3 += " Price is extended from the pivot, so a pullback toward it is the better entry."
    else:
        s1 = (f"{tk} closed the week at {c:.2f}, {info['ext'] * 100:.1f}% below its {lvl:.2f} support "
              f"({info['setup']}) on {pick['vr']:.1f}x normal weekly volume, with an RS rating of only {pick['rs']}.")
        extra = []
        if info.get("dd", 0) >= 4:
            extra.append(f"{info['dd']} distribution days in five weeks")
        if info.get("fb"):
            extra.append("a failed breakout")
        s2 = (f"Price is below falling 50- and 200-day averages ({stage.lower()})" +
              (f", with {' and '.join(extra)}." if extra else "."))
        s3 = (f"The old support at {lvl:.2f} should now act as resistance; a recovery above {pick['stop']:.2f} negates the breakdown. " +
              (f"Next support is {sup[0]['p']:.2f}." if sup else "There is no support from the last year below."))
        if info["ext"] > EXT:
            s3 += " The move is already stretched, so wait for a bounce toward the breakdown level."
    return " ".join([s1, s2, s3])


def build_pick(S, i, side, info, rs_pct, f):
    c = S.c[i]
    extra = [(info["lvl"], "breakout" if side == "b" else "breakdown"), (S.s50[i], "50d"), (S.s200[i], "200d")]
    if f["h52"] > c:
        extra.append((f["h52"], "52w high"))
    if f["l52"] < c:
        extra.append((f["l52"], "52w low"))
    sup, res = levels(S, i, extra)
    ol, stage, posn = outlooks(S, i)
    pick = {"s": S.s, "n": S.meta.get("n") or S.s, "g": S.meta.get("g") or "", "px": r2(c),
            "rs": int(rs_pct), "vr": r2(info["vr"], 2), "wvr": r2(info["wvr"], 2), "dvr": r2(info["dvr"], 2) if info.get("dvr") else None, "atr": r2(S.atr[i]), "atrp": r2(S.atr[i] / c, 4),
            "lvl": r2(info["lvl"]), "setup": info["setup"], "ext": r2(info["ext"], 4),
            "extended": bool(info["ext"] > EXT), "base": {"wk": round(info["blen"] / 5, 1), "depth": r2(info["depth"], 4),
                                                          "contr": r2(info["contr"], 2) if info["contr"] else None},
            "h52": r2(f["h52"]), "l52": r2(f["l52"]), "s50": r2(S.s50[i]), "s200": r2(S.s200[i]),
            "rsi": r2(S.rsi[i], 1), "stage": stage, "pos52": r2(posn, 3),
            "sup": sup, "res": res, "ol": ol, "score": r2(info["score"], 3)}
    if side == "s":
        pick["dd"] = info.get("dd")
        pick["fb"] = r2(info["fb"]) if info.get("fb") else None
    pick.update(plan(S, i, side, info, sup, res))
    pick["sum"] = summary_text(S, i, side, info, pick, sup, res, ol, stage, posn)
    return pick


# ---------------------------------------------------------------- weekly list at one date
def run_week(U, spy, date):
    feats = {}
    for s, S in U.items():
        f = features(S, S.idx(date))
        if f and f["rs"] is not None:
            feats[s] = f
    if len(feats) < 50:
        return None
    raw = pd.Series({s: f["rs"] for s, f in feats.items()})
    pct = (raw.rank(pct=True) * 98 + 1).round().astype(int)    # 1..99 like IBD
    buys, sells, wb, wsl = [], [], [], []
    funnel = {"universe": len(feats), "up_bo": 0, "dn_bo": 0}
    above50 = above200 = 0
    for s, f in feats.items():
        S, i = U[s], f["i"]
        above50 += S.c[i] > S.s50[i]
        above200 += S.c[i] > S.s200[i]
        ws = f["ws"]
        if f["c"] > f["hi50"] and S.c[ws - 1] <= f["hi50"]:
            funnel["up_bo"] += 1
        if f["c"] < f["lo50"] and S.c[ws - 1] >= f["lo50"]:
            funnel["dn_bo"] += 1
        r = screen(S, f, int(pct[s]))
        if r and r[0] in ("b", "s"):
            (buys if r[0] == "b" else sells).append((r[1]["score"], s, r[1]))
        elif r:
            m = U[s].meta
            w = {"s": s, "n": m.get("n") or s, "g": m.get("g") or "", "px": r2(f["c"]), "rs": int(pct[s]),
                 "lvl": r2(r[1]["lvl"]), "d": r2(f["c"] / r[1]["lvl"] - 1, 4), "vr": r2(r[1]["vr"], 2), "why": r[1]["why"]}
            (wb if r[0] == "wb" else wsl).append(w)
    funnel["pass_b"], funnel["pass_s"] = len(buys), len(sells)
    buys.sort(key=lambda x: -x[0]); sells.sort(key=lambda x: -x[0])
    B = [build_pick(U[s], feats[s]["i"], "b", info, int(pct[s]), feats[s]) for _, s, info in buys[:TOPN]]
    Sl = [build_pick(U[s], feats[s]["i"], "s", info, int(pct[s]), feats[s]) for _, s, info in sells[:TOPN]]
    j = spy.idx(date)
    regime = None
    if j is not None:
        c, m2, m2p, m5 = spy.c[j], spy.s200[j], spy.s200[j - 22], spy.s50[j]
        state = ("uptrend" if c > m2 and m2 > m2p else "downtrend" if c < m2 and m2 < m2p else "mixed")
        regime = {"spy": r2(c), "s50": r2(m5), "s200": r2(m2), "vs200": r2(c / m2 - 1, 4), "slope200": "rising" if m2 > m2p else "falling",
                  "state": state, "w1": r2(c / spy.c[week_start(spy, j) - 1] - 1, 4),
                  "above50": r2(above50 / len(feats), 3), "above200": r2(above200 / len(feats), 3)}
        if state == "uptrend":
            regime["note"] = "SPY is above a rising 200-day average: market uptrend; breakouts have tailwind, breakdowns are mostly relative-weakness shorts or names to avoid."
        elif state == "downtrend":
            regime["note"] = "SPY is below a falling 200-day average: market downtrend; most breakouts fail in this regime, so size down and favour the sell list."
        else:
            regime["note"] = "SPY's position against its 200-day average is mixed: market in transition; be selective and demand tight bases."
    return {"week": date, "made": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "regime": regime,
            "funnel": funnel, "buys": B, "sells": Sl,
            "watch": {"b": sorted(wb, key=lambda x: -x["rs"])[:8], "s": sorted(wsl, key=lambda x: x["rs"])[:8]}}


# ---------------------------------------------------------------- tracking
def track(U, spy, snap):
    """Mark one frozen week's picks to market using daily bars after the entry date."""
    date = snap["week"]
    j0 = spy.idx(date)
    out = []
    for side, key in (("b", "buys"), ("s", "sells")):
        for p in snap.get(key, []):
            S = U.get(p["s"])
            rec = {"s": p["s"], "side": side, "setup": p.get("setup"), "rs": p.get("rs"), "e": p["px"], "stop": p["stop"],
                   "t1": p["t1"], "risk": p.get("risk"), "ext": p.get("extended", False)}
            if S is None or S.idx(date) is None:
                rec["status"] = "no data"; out.append(rec); continue
            i0 = S.idx(date)
            e = S.c[i0]
            sgn = 1 if side == "b" else -1
            n = len(S.c) - 1 - i0
            end = min(len(S.c) - 1, i0 + HOLD)
            status, exit_px, exit_i = "open", None, None
            mfe = mae = 0.0
            hit_t1 = False
            t1_day = None
            for k in range(i0 + 1, end + 1):
                hi, lo, op = S.h[k], S.l[k], S.o[k]
                stopped = lo <= p["stop"] if side == "b" else hi >= p["stop"]
                fav = (hi / e - 1) if side == "b" else (1 - lo / e)
                adv = (lo / e - 1) if side == "b" else (1 - hi / e)
                if stopped:
                    exit_px = min(op, p["stop"]) if side == "b" else max(op, p["stop"])
                    adv = min(adv, sgn * (exit_px / e - 1))
                    mae = min(mae, adv)
                    status, exit_i = "stopped", k
                    break
                mfe, mae = max(mfe, fav), min(mae, adv)
                if not hit_t1 and ((side == "b" and hi >= p["t1"]) or (side == "s" and lo <= p["t1"])):
                    hit_t1, t1_day = True, k - i0
            if status != "stopped":
                if n >= HOLD:
                    status, exit_i, exit_px = "closed", i0 + HOLD, S.c[i0 + HOLD]
                else:
                    exit_i, exit_px = len(S.c) - 1, S.c[-1]
            px = exit_px
            ret = sgn * (px / e - 1)
            d_exit = str(S.d[exit_i])
            js = spy.idx(d_exit)
            spy_ret = spy.c[js] / spy.c[j0] - 1 if (js is not None and j0 is not None) else None
            rec.update({"px": r2(px), "ret": r2(ret, 4),
                        "vs": r2(ret - sgn * spy_ret, 4) if spy_ret is not None else None,
                        "mfe": r2(mfe, 4), "mae": r2(mae, 4), "t1hit": hit_t1, "t1d": t1_day,
                        "R": r2(ret / p["risk"], 2) if p.get("risk") else None,
                        "status": status, "days": int(exit_i - i0), "exit": d_exit})
            out.append(rec)
    return out


def stats(recs):
    def block(rs):
        rets = np.array([r["ret"] for r in rs if r.get("ret") is not None])
        if not len(rets):
            return {"n": 0}
        Rs = np.array([r["R"] for r in rs if r.get("R") is not None])
        vs = np.array([r["vs"] for r in rs if r.get("vs") is not None])
        return {"n": int(len(rets)), "hit": r2(float((rets > 0).mean()), 3), "med": r2(float(np.median(rets)), 4),
                "mean": r2(float(rets.mean()), 4), "min": r2(float(rets.min()), 4), "max": r2(float(rets.max()), 4),
                "q1": r2(float(np.percentile(rets, 25)), 4), "q3": r2(float(np.percentile(rets, 75)), 4),
                "avgR": r2(float(Rs.mean()), 2) if len(Rs) else None, "medR": r2(float(np.median(Rs)), 2) if len(Rs) else None,
                "medvs": r2(float(np.median(vs)), 4) if len(vs) else None, "beat": r2(float((vs > 0).mean()), 3) if len(vs) else None,
                "stopped": int(sum(r["status"] == "stopped" for r in rs)), "t1": int(sum(bool(r.get("t1hit")) for r in rs))}
    out = {}
    for side in ("b", "s"):
        rs = [r for r in recs if r["side"] == side and r.get("ret") is not None]
        done = [r for r in rs if r["status"] in ("closed", "stopped")]
        out[side] = {"done": block(done), "all": block(rs), "open": len(rs) - len(done)}
    return out


# ---------------------------------------------------------------- io
def load_universe():
    with open(HS.INDEX) as f:
        idx = json.load(f)
    U = {}
    for s, m in idx.items():
        if m.get("k") != "stock":
            continue
        df = HS.load(s)
        if df is None or len(df) < 300:
            continue
        U[s] = Sym(s, m, df)
    spy = Sym("SPY", idx.get("SPY", {}), HS.load("SPY"))
    return U, spy


def completed_weeks(spy, today=None):
    """Last trading date of every completed week in SPY's history, oldest first."""
    today = today or dt.date.today()
    ends = []
    for i in range(len(spy.d)):
        if i == len(spy.d) - 1 or spy.wk[i + 1] != spy.wk[i]:
            ends.append(i)
    out = []
    last = len(spy.d) - 1
    for i in ends:
        fri = pd.Timestamp(spy.wk[i]).date()
        done = i < last or pd.Timestamp(spy.d[i]).weekday() == 4 or today > fri
        if done:
            out.append(str(spy.d[i]))
    return out


def jdump(obj, path):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, path)


def series(S, n=460):
    a = max(0, len(S.c) - n)
    d0 = S.d[a]
    off = (S.d[a:] - d0).astype(int).tolist()
    return {"t0": str(d0), "t": off, "c": [r2(x) for x in S.c[a:]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", type=int, default=0, help="freeze the last N completed weeks point-in-time")
    a = ap.parse_args()
    os.makedirs(WEEKS, exist_ok=True)
    U, spy = load_universe()
    print(f"universe loaded: {len(U)} stocks, SPY to {spy.d[-1]}")
    weeks = completed_weeks(spy)
    todo = weeks[-a.backfill:] if a.backfill else weeks[-1:]
    for w in todo:
        p = os.path.join(WEEKS, f"{w}.json")
        if os.path.exists(p):
            print(f"week {w}: already frozen")
            continue
        snap = run_week(U, spy, w)
        if snap is None:
            print(f"week {w}: not enough data"); continue
        jdump(snap, p)
        print(f"week {w}: froze {len(snap['buys'])} buys / {len(snap['sells'])} sells  funnel={snap['funnel']}")

    files = sorted(glob.glob(os.path.join(WEEKS, "*.json")))
    snaps = [json.load(open(f)) for f in files]
    if not snaps:
        print("nothing frozen yet"); return
    # history: every frozen pick marked to market
    hist_weeks, all_recs = [], []
    for sn in snaps:
        recs = track(U, spy, sn)
        all_recs += recs
        hist_weeks.append({"week": sn["week"], "regime": (sn.get("regime") or {}).get("state"),
                           "spy": (sn.get("regime") or {}).get("spy"), "picks": recs})
    asof = str(spy.d[-1])
    jdump({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "asof": asof, "hold": HOLD,
           "weeks": hist_weeks[::-1], "summary": stats(all_recs)}, os.path.join(OUT, "history.json"))
    # latest: newest frozen list + live mark + price series
    cur = dict(snaps[-1])
    live = {(r["s"], r["side"]): r for r in hist_weeks[-1]["picks"]}
    for key, side in (("buys", "b"), ("sells", "s")):
        L = []
        for p in cur[key]:
            p = dict(p)
            S = U.get(p["s"])
            if S is not None:
                p["ser"] = series(S)
                p["last"] = r2(S.c[-1])
            lv = live.get((p["s"], side))
            if lv:
                p["live"] = {k: lv.get(k) for k in ("ret", "status", "t1hit", "mfe", "mae")}
            L.append(p)
        cur[key] = L
    cur["asof"] = asof
    cur["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    cur["weeksTracked"] = len(snaps)
    jdump(cur, os.path.join(OUT, "latest.json"))
    print(f"latest = week {cur['week']} (data to {asof}); history: {len(snaps)} weeks, {len(all_recs)} picks")


if __name__ == "__main__":
    main()
