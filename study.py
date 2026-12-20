#!/usr/bin/env python3
"""Top 200 study for sentibell.com: score, RSI, 200-day average, MACD histogram,
support, resistance and volatility for the 200 largest assets.

Public data only (CoinGecko list, DefiLlama daily prices, alternative.me index).
The result is sent to the site with this repository's GitHub identity token; no
secrets are stored anywhere. Same formulas as the page uses in the browser.
"""
import calendar
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SITE = "https://sentibell.com"
UA = "sentibell-videos (github actions)"
DAY = 86400


def get(url, tries=4, timeout=25):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception as e:  # rate limits and brief outages: wait and retry
            last = e
            time.sleep(4 * (i + 1) if isinstance(e, urllib.error.HTTPError) and e.code == 429 else 1.5 * (i + 1))
    raise last


def js_round(x):
    return math.floor(x + 0.5)


def clip(x):
    return min(1.0, max(-1.0, x))


def rsi_last(a, n):
    g = l = 0.0
    out = None
    for i in range(1, len(a)):
        d = a[i] - a[i - 1]
        u, w = (d if d > 0 else 0.0), (-d if d < 0 else 0.0)
        if i <= n:
            g += u / n
            l += w / n
            if i < n:
                continue
        else:
            g = (g * (n - 1) + u) / n
            l = (l * (n - 1) + w) / n
        out = (50.0 if g == 0 else 100.0) if l == 0 else 100 - 100 / (1 + g / l)
    return out


def ok_price(x):
    return isinstance(x, (int, float)) and math.isfinite(x) and x > 0


def study(c, points, f, at):
    a = (points or [])[-50:]
    p = [x.get("price") for x in a]
    row = {"rank": c["rank"], "name": c["name"], "symbol": c["symbol"], "price": c["price"]}
    if not (c["updated"] is not None and abs(c["updated"] - at) < DAY * 1000):
        row["price"] = None
        return row
    if len(p) != 50 or not all(ok_price(x) for x in p):
        return row
    if not all(abs(x["timestamp"] - at / 1000 + (49 - i) * DAY) < 43200 for i, x in enumerate(a)):
        return row
    ma = sum(p) / 50
    trend, mom = p[49] / ma - 1, p[49] / p[42] - 1
    z = (35 * clip(trend / 0.15) + 25 * clip(mom / 0.10) + 15 * clip((50 - f) / 50)) / 75
    row.update(ma=ma, trend=trend, mom=mom, score=js_round(55 + 45 * z) / 10, rsi=rsi_last(p, 14))
    return row


def ema(a, n):
    val, out = a[0], []
    for x in a:
        val += (x - val) * 2 / (n + 1)
        out.append(val)
    return out


def technical(row, points, at):
    if row.get("score") is None:
        return row
    p = []
    for x in reversed(points or []):
        if not (ok_price(x.get("price")) and abs(x["timestamp"] - at / 1000 + len(p) * DAY) < 43200):
            break
        p.append(x["price"])
    if len(p) < 50:
        return row
    rev = p[::-1]
    slow, fast = ema(rev, 26), ema(rev, 12)
    mac = [a - b for a, b in zip(fast, slow)]
    ret = [math.log(p[i] / p[i + 1]) for i in range(30)]
    m = sum(ret) / 30
    row["volatility"] = math.sqrt(sum((x - m) ** 2 for x in ret) / 29)
    row["histogram"] = mac[-1] - ema(mac, 9)[-1]
    row["support"], row["resistance"] = min(p[1:21]), max(p[1:21])
    if len(p) >= 200:
        row["ma200"] = sum(p[:200]) / 200
    return row


def text(s):
    return re.sub(r"[<>\x00-\x1f]", "", str(s or ""))[:80] or "?"


def parse_time(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) * 1000
    except Exception:
        return None


def build():
    at = int(time.time() * 1000)
    coins = get("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=200&page=1&sparkline=false")
    fg = get("https://api.alternative.me/fng/")["data"][0]
    f = float(fg["value"])
    if len(coins) != 200 or len({c["id"] for c in coins}) != 200:
        raise SystemExit("unexpected asset list")
    if not (0 <= f <= 100 and abs(at - int(fg["timestamp"]) * 1000) < 172800000):
        raise SystemExit("stale fear and greed index")
    lst = [{"id": c["id"], "rank": c.get("market_cap_rank") if isinstance(c.get("market_cap_rank"), int) else i + 1,
            "name": text(c.get("name")), "symbol": text((c.get("symbol") or "").upper()), "price": c.get("current_price"),
            "volume": c.get("total_volume"), "updated": parse_time(c.get("last_updated") or "")} for i, c in enumerate(coins)]
    rows, failed = [], 0
    for i in range(0, 200, 2):
        pair = lst[i:i + 2]
        url = "https://coins.llama.fi/chart/" + ",".join("coingecko:" + urllib.parse.quote(c["id"], safe="") for c in pair) + "?span=250&period=1d"
        try:
            data = get(url).get("coins", {})
        except Exception:
            data, failed = {}, failed + 1
        for c in pair:
            pts = (data.get("coingecko:" + c["id"]) or {}).get("prices") or []
            row = technical(study(c, pts, f, at), pts, at)
            row["id"] = c["id"]
            if isinstance(c["volume"], (int, float)) and math.isfinite(c["volume"]):
                row["volume"] = c["volume"]
            if not ok_price(row.get("price")):
                row["price"] = None
            rows.append(row)
        time.sleep(0.15)
    return {"at": at, "f": f, "rows": rows}, failed


def send(payload):
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    req = urllib.request.Request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + urllib.parse.quote(SITE, safe=""),
                                 headers={"Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"], "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        token = json.loads(r.read())["value"]
    req = urllib.request.Request(SITE + "/__ci/study", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + token, "User-Agent": UA, "Content-Type": "application/json", "X-Sha256": hashlib.sha256(body).hexdigest()})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        raise SystemExit("site refused the study: %s %s" % (e.code, e.read().decode("utf-8", "replace")[:200]))


def main():
    payload, failed = build()
    rows = payload["rows"]
    scored = sum(1 for r in rows if r.get("score") is not None)
    tech = sum(1 for r in rows if r.get("support") is not None)
    ma200 = sum(1 for r in rows if r.get("ma200") is not None)
    msg = "Top 200 study: scored %d, with MACD/support/resistance %d, with 200-day average %d, price requests failed %d" % (scored, tech, ma200, failed)
    print(msg)
    if scored < 150 or tech < 150:
        raise SystemExit("not enough history, nothing sent")
    if "--dry" in sys.argv:
        print(json.dumps(rows[100], indent=1)[:600])
        return
    print(*send(payload))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(msg + "\n")


if __name__ == "__main__":
    main()
