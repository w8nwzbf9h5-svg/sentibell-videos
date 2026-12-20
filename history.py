#!/usr/bin/env python3
"""Daily history for the Sentibell study model. Public data only, no keys.

  python3 history.py 1000   first fill, about 1000 days where the source has them
  python3 history.py 6      hourly refresh of the latest days

Each series is one file under data/history/, rows keyed by UTC date and merged.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.parse

import collect as C

DAY = 86400000
OUT = os.path.join("data", "history")


def day(ms):
    return dt.datetime.fromtimestamp(int(ms) / 1000, dt.timezone.utc).strftime("%Y-%m-%d")


def save(name, cols, rows):
    if not rows:
        return 0
    path = os.path.join(OUT, name + ".json")
    old = {}
    if os.path.exists(path):
        try:
            old = {r[0]: r for r in json.load(open(path))["rows"]}
        except Exception:
            old = {}
    for r in rows:
        old[r[0]] = r
    os.makedirs(OUT, exist_ok=True)
    with open(path, "w") as f:
        json.dump({"cols": cols, "rows": [old[k] for k in sorted(old)]}, f, separators=(",", ":"))
    return len(old)


def mean(a):
    return sum(a) / len(a) if a else None


def klines(c, days):
    k = C.get("https://data-api.binance.vision/api/v3/klines?symbol=%s&interval=1d&limit=%d" % (c["bn"], min(1000, days + 2)), timeout=25)
    return [[day(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), round(float(x[7])), round(float(x[10]))] for x in k]


def coinbase(product, days):
    rows = {}
    end = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1)
    left = days + 2
    while left > 0:
        n = min(300, left)
        start = end - dt.timedelta(days=n)
        q = urllib.parse.urlencode({"granularity": 86400, "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": end.strftime("%Y-%m-%dT%H:%M:%SZ")})
        for x in C.get("https://api.exchange.coinbase.com/products/%s/candles?%s" % (product, q), timeout=25):
            rows[day(x[0] * 1000)] = [day(x[0] * 1000), float(x[4]), round(float(x[5]), 2)]
        end, left = start, left - n
        time.sleep(0.25)
    return [rows[k] for k in sorted(rows)]


def dvol(c, days):
    now = int(time.time() * 1000)
    start, end, rows = now - (days + 2) * DAY, now, {}
    for _ in range(6):
        r = C.get("https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=%s&resolution=1D&start_timestamp=%d&end_timestamp=%d" % (c["ccy"], start, end), timeout=25)["result"]
        for x in r["data"]:
            rows[day(x[0])] = [day(x[0]), float(x[4])]
        if not r.get("continuation") or r["continuation"] <= start:
            break
        end = r["continuation"]
    return [rows[k] for k in sorted(rows)]


def deribit_funding(c, days):
    now = int(time.time() * 1000)
    by = {}
    end = now
    while end > now - (days + 2) * DAY:
        start = end - 30 * DAY
        r = C.get("https://www.deribit.com/api/v2/public/get_funding_rate_history?instrument_name=%s-PERPETUAL&start_timestamp=%d&end_timestamp=%d" % (c["ccy"], start, end), timeout=25)["result"]
        for x in r:
            by.setdefault(day(x["timestamp"]), {})[x["timestamp"]] = float(x["interest_8h"])
        end = start
        time.sleep(0.12)
    return [[k, round(mean(list(v.values())), 8), len(v)] for k, v in sorted(by.items())]


def hyper_funding(coin, days):
    now = int(time.time() * 1000)
    start = now - min(days + 2, 420) * DAY
    by = {}
    for _ in range(40):
        r = C.get("https://api.hyperliquid.xyz/info", body={"type": "fundingHistory", "coin": coin, "startTime": start}, timeout=25)
        if not r:
            break
        for x in r:
            by.setdefault(day(x["time"]), {})[x["time"]] = (float(x["fundingRate"]), float(x.get("premium") or 0))
        last = max(x["time"] for x in r)
        if len(r) < 500 or last <= start:
            break
        start = last + 1
        time.sleep(0.15)
    return [[k, round(mean([a for a, _ in v.values()]) * 8, 8), round(mean([b for _, b in v.values()]), 7), len(v)] for k, v in sorted(by.items())]


def okx_rubik(path):
    r = C.get("https://www.okx.com/api/v5/rubik/stat/" + path, timeout=25)["data"]
    return [[day(x[0])] + [float(v) for v in x[1:]] for x in r]


def okx_funding(c):
    rows, after = {}, ""
    for _ in range(4):
        r = C.get("https://www.okx.com/api/v5/public/funding-rate-history?instId=%s&limit=100%s" % (c["okx"], after), timeout=25)["data"]
        if not r:
            break
        for x in r:
            rows.setdefault(day(x["fundingTime"]), []).append(float(x.get("realizedRate") or x.get("fundingRate") or 0))
        after = "&after=" + r[-1]["fundingTime"]
        time.sleep(0.2)
    return [[k, round(mean(v), 8), len(v)] for k, v in sorted(rows.items())]


def stable(days):
    r = C.get("https://stablecoins.llama.fi/stablecoincharts/all", timeout=40)
    return [[day(int(x["date"]) * 1000), round(x["totalCirculatingUSD"]["peggedUSD"])] for x in r[-(days + 40):]]


COT = ("open_interest_all", "dealer_positions_long_all", "dealer_positions_short_all", "asset_mgr_positions_long", "asset_mgr_positions_short", "lev_money_positions_long", "lev_money_positions_short", "other_rept_positions_long", "other_rept_positions_short")


def cot(c, days):
    q = urllib.parse.urlencode({"$where": "market_and_exchange_names = '%s'" % c["cot"], "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": max(3, days // 7 + 3)})
    r = C.get("https://publicreporting.cftc.gov/resource/gpe5-46if.json?" + q, timeout=40)
    return [[x["report_date_as_yyyy_mm_dd"][:10]] + [int(float(x.get(k) or 0)) for k in COT] for x in r]


def fng(days):
    r = C.get("https://api.alternative.me/fng/?limit=%d" % (days + 2), timeout=25)["data"]
    return [[day(int(x["timestamp"]) * 1000), int(x["value"])] for x in r]


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    done = []

    def run(name, cols, fn):
        rows = C.safe(name, fn)
        n = save(name, cols, rows or [])
        done.append("%s %d" % (name, n))

    for coin, c in C.COINS.items():
        run(coin + "_spot", ["date", "open", "high", "low", "close", "usd", "takerBuyUsd"], lambda: klines(c, days))
        run(coin + "_coinbase", ["date", "close", "volume"], lambda: coinbase(c["cb"], days))
        run(coin + "_dvol", ["date", "close"], lambda: dvol(c, days))
        run(coin + "_funding_deribit", ["date", "rate8h", "n"], lambda: deribit_funding(c, days))
        run(coin + "_funding_hyperliquid", ["date", "rate8h", "premium", "n"], lambda: hyper_funding(c["ccy"], days))
        run(coin + "_funding_okx", ["date", "rate8h", "n"], lambda: okx_funding(c))
        run(coin + "_oi_okx", ["date", "oiUsd", "volUsd"], lambda: okx_rubik("contracts/open-interest-volume?period=1D&ccy=" + c["ccy"]))
        run(coin + "_ls_okx", ["date", "longShortAccounts"], lambda: okx_rubik("contracts/long-short-account-ratio?period=1D&ccy=" + c["ccy"]))
        run(coin + "_taker_okx", ["date", "sell", "buy"], lambda: okx_rubik("taker-volume?instType=CONTRACTS&period=1D&ccy=" + c["ccy"]))
        run(coin + "_putcall_okx", ["date", "oiRatio", "volRatio"], lambda: okx_rubik("option/open-interest-volume-ratio?period=1D&ccy=" + c["ccy"]))
        run(coin + "_cot", ["date"] + list(COT), lambda: cot(c, days))
    run("usdt_coinbase", ["date", "close", "volume"], lambda: coinbase("USDT-USD", days))
    run("stablecoins", ["date", "usd"], lambda: stable(days))
    run("fear_greed", ["date", "value"], lambda: fng(days))

    print("history (%d days): %s" % (days, " | ".join(done)))
    for e in C.ERR:
        print("  -", e)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("History refresh (%d days). Rows per series: %s\n\n%s\n" % (days, ", ".join(done), "\n".join("- " + e for e in C.ERR)))


if __name__ == "__main__":
    main()
