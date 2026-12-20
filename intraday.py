#!/usr/bin/env python3
"""Half-hour prices for the Sentibell study (US-open window research). Public data, no keys.

  python3 intraday.py 1000     days of 30-minute candles for BTC and ETH
Saved under data/intraday/ as gzip JSON: {"cols": [...], "rows": [[openTimeMs, open, high, low, close, usd], ...]}
"""
import gzip
import json
import os
import sys
import time

import collect as C

STEP = 1800000


def fetch(symbol, days):
    end = int(time.time() * 1000)
    stop = end - days * 86400000
    rows = {}
    while end > stop:
        k = C.get("https://data-api.binance.vision/api/v3/klines?symbol=%s&interval=30m&limit=1000&endTime=%d" % (symbol, end), timeout=25)
        if not k:
            break
        for x in k:
            rows[int(x[0])] = [int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), round(float(x[7]))]
        first = int(k[0][0])
        if first >= end:
            break
        end = first - 1
        time.sleep(0.12)
    return [rows[t] for t in sorted(rows) if t >= stop]


def coinbase(product, days):
    """Hourly candles (Coinbase has no half-hour size), 300 per request at most."""
    end = int(time.time()) // 3600 * 3600 + 3600
    stop = end - days * 86400
    rows = {}
    while end > stop:
        start = end - 290 * 3600
        url = "https://api.exchange.coinbase.com/products/%s/candles?granularity=3600&start=%s&end=%s" % (
            product, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start)), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end)))
        for attempt in range(4):
            try:
                k = C.get(url, timeout=25)
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(2 + 2 * attempt)
        for x in k:
            rows[int(x[0]) * 1000] = [int(x[0]) * 1000, float(x[3]), float(x[4])]
        end = start
        time.sleep(0.13)
    return [rows[t] for t in sorted(rows) if t >= stop * 1000]


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    os.makedirs(os.path.join("data", "intraday"), exist_ok=True)
    for name, product in (("btc", "BTC-USD"), ("eth", "ETH-USD"), ("usdt", "USDT-USD")):
        rows = C.safe(name + "-coinbase-1h", lambda: coinbase(product, days))
        if rows:
            path = os.path.join("data", "intraday", name + "_coinbase_1h.json.gz")
            with gzip.open(path, "wt", compresslevel=9) as f:
                json.dump({"cols": ["openTimeMs", "open", "close"], "rows": rows}, f, separators=(",", ":"))
            print("%s coinbase: %d candles, %d bytes" % (name, len(rows), os.path.getsize(path)))
    for coin, c in C.COINS.items():
        rows = C.safe(coin + "-30m", lambda: fetch(c["bn"], days))
        if not rows:
            continue
        path = os.path.join("data", "intraday", coin + "_30m.json.gz")
        with gzip.open(path, "wt", compresslevel=9) as f:
            json.dump({"cols": ["openTimeMs", "open", "high", "low", "close", "usd"], "rows": rows}, f, separators=(",", ":"))
        gaps = sum(1 for a, b in zip(rows, rows[1:]) if b[0] - a[0] != STEP)
        print("%s: %d candles, %s to %s, gaps %d, %d bytes" % (coin, len(rows), time.strftime("%Y-%m-%d", time.gmtime(rows[0][0] / 1000)), time.strftime("%Y-%m-%d %H:%M", time.gmtime(rows[-1][0] / 1000)), gaps, os.path.getsize(path)))
    for e in C.ERR:
        print("  -", e)
    if C.ERR:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
