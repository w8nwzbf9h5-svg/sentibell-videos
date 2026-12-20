#!/usr/bin/env python3
"""Hourly market-structure snapshot for the Sentibell study.

Public market data only: no keys, no accounts, nothing paid. Each source is
optional: one that fails is listed under "err" and the rest is still saved.
Hourly lines go to data/hourly/YYYY-MM.jsonl, slow series to data/daily/.
"""
import datetime as dt
import json
import os
import urllib.parse
import urllib.request

UA = {"User-Agent": "sentibell-study/1.0", "Accept": "application/json"}
ERR = []
BANDS = (0.0025, 0.005, 0.01, 0.02, 0.05)
COINS = {
    "btc": dict(cb="BTC-USD", kr="XBTUSD", bn="BTCUSDT", okx="BTC-USDT-SWAP", ccy="BTC", cot="BITCOIN - CHICAGO MERCANTILE EXCHANGE"),
    "eth": dict(cb="ETH-USD", kr="ETHUSD", bn="ETHUSDT", okx="ETH-USDT-SWAP", ccy="ETH", cot="ETHER CASH SETTLED - CHICAGO MERCANTILE EXCHANGE"),
}


def get(url, body=None, timeout=12):
    data = json.dumps(body).encode() if body is not None else None
    head = dict(UA)
    if body is not None:
        head["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=head), timeout=timeout) as r:
        return json.loads(r.read().decode())


def safe(name, fn):
    try:
        return fn()
    except Exception as e:  # one dead source must not lose the snapshot
        ERR.append("%s: %s" % (name, str(e)[:100]))
        return None


def num(x, nd=6):
    try:
        return round(float(x), nd)
    except (TypeError, ValueError):
        return None


def book(bids, asks):
    """Resting orders around the mid price: USD depth per band, imbalance, largest clusters."""
    bids = sorted(((float(r[0]), float(r[1])) for r in bids), reverse=True)
    asks = sorted((float(r[0]), float(r[1])) for r in asks)
    if not bids or not asks:
        return None
    mid = (bids[0][0] + asks[0][0]) / 2
    out = {"mid": round(mid, 2), "spreadBp": round((asks[0][0] - bids[0][0]) / mid * 1e4, 3), "bid": {}, "ask": {}}
    for b in BANDS:
        out["bid"][str(b)] = round(sum(p * q for p, q in bids if p >= mid * (1 - b)))
        out["ask"][str(b)] = round(sum(p * q for p, q in asks if p <= mid * (1 + b)))
    out["reach"] = [round(1 - bids[-1][0] / mid, 4), round(asks[-1][0] / mid - 1, 4)]

    def walls(side, sgn):
        bk = {}
        for p, q in side:
            dist = sgn * (p / mid - 1)
            if 0 <= dist <= 0.05:
                k = int(dist / 0.0025)
                bk[k] = bk.get(k, 0) + p * q
        top = sorted(bk.items(), key=lambda x: -x[1])[:3]
        return [[round(mid * (1 + sgn * (k + 0.5) * 0.0025), 2), round(v)] for k, v in top]

    out["bidWalls"] = walls(bids, -1)
    out["askWalls"] = walls(asks, 1)
    return out


def coinbase_book(c):
    j = get("https://api.exchange.coinbase.com/products/%s/book?level=2" % c["cb"], timeout=20)
    return book(j["bids"], j["asks"])


def kraken_book(c):
    j = get("https://api.kraken.com/0/public/Depth?pair=%s&count=500" % c["kr"])
    r = next(iter(j["result"].values()))
    return book(r["bids"], r["asks"])


def binance_book(c):
    j = get("https://data-api.binance.vision/api/v3/depth?symbol=%s&limit=5000" % c["bn"], timeout=20)
    return book(j["bids"], j["asks"])


def binance_flow(c):
    """Share of traded value where the buyer crossed the spread, last hour and last 24 hours."""
    k = get("https://data-api.binance.vision/api/v3/klines?symbol=%s&interval=1h&limit=25" % c["bn"])
    done = k[:-1]  # the last candle is still open
    q24 = sum(float(x[7]) for x in done)
    b24 = sum(float(x[10]) for x in done)
    last = done[-1]
    return {
        "px": num(last[4], 2),
        "usd24h": round(q24),
        "buyShare24h": num(b24 / q24, 4) if q24 else None,
        "usd1h": round(float(last[7])),
        "buyShare1h": num(float(last[10]) / float(last[7]), 4) if float(last[7]) else None,
        "hi24h": max(float(x[2]) for x in done),
        "lo24h": min(float(x[3]) for x in done),
    }


def coinbase_px(c):
    return num(get("https://api.exchange.coinbase.com/products/%s/ticker" % c["cb"])["price"], 2)


def okx(c):
    base = "https://www.okx.com/api/v5/"
    out = {}
    f = get(base + "public/funding-rate?instId=" + c["okx"])["data"][0]
    out["funding"] = num(f.get("fundingRate"), 7)
    o = get(base + "public/open-interest?instType=SWAP&instId=" + c["okx"])["data"][0]
    out["oiCcy"] = num(o.get("oiCcy"), 2)
    out["oiUsd"] = num(o.get("oiUsd"), 0)
    ls = safe("okx-ls", lambda: get(base + "rubik/stat/contracts/long-short-account-ratio?period=1H&ccy=" + c["ccy"])["data"])
    if ls:
        out["longShortAccounts"] = num(ls[0][1], 4)
    tk = safe("okx-taker", lambda: get(base + "rubik/stat/taker-volume?instType=CONTRACTS&period=1H&ccy=" + c["ccy"])["data"])
    if tk:
        sell, buy = float(tk[0][1]), float(tk[0][2])
        out["takerBuyShare1h"] = num(buy / (buy + sell), 4) if buy + sell else None
    return out


def binance_fut(c):
    base = "https://fapi.binance.com/"
    p = get(base + "fapi/v1/premiumIndex?symbol=" + c["bn"])
    out = {"funding": num(p.get("lastFundingRate"), 7), "mark": num(p.get("markPrice"), 2), "index": num(p.get("indexPrice"), 2)}
    out["oiCcy"] = num(get(base + "fapi/v1/openInterest?symbol=" + c["bn"]).get("openInterest"), 2)
    for key, path in (("topTraderLongShort", "topLongShortPositionRatio"), ("allAccountsLongShort", "globalLongShortAccountRatio")):
        r = safe("binance-" + key, lambda: get(base + "futures/data/%s?symbol=%s&period=1h&limit=1" % (path, c["bn"])))
        if r:
            out[key] = num(r[-1].get("longShortRatio"), 4)
    return out


def bybit(c):
    t = get("https://api.bybit.com/v5/market/tickers?category=linear&symbol=" + c["bn"])["result"]["list"][0]
    return {"funding": num(t.get("fundingRate"), 7), "oiUsd": num(t.get("openInterestValue"), 0)}


def hyperliquid():
    meta, ctxs = get("https://api.hyperliquid.xyz/info", body={"type": "metaAndAssetCtxs"})
    out = {}
    for i, u in enumerate(meta["universe"]):
        if u.get("name") in ("BTC", "ETH"):
            x = ctxs[i]
            mark = float(x.get("markPx") or 0)
            out[u["name"].lower()] = {
                "fundingHourly": num(x.get("funding"), 8),
                "premium": num(x.get("premium"), 7),
                "oiUsd": round(float(x.get("openInterest") or 0) * mark),
                "usd24h": num(x.get("dayNtlVlm"), 0),
            }
    return out


def deribit(c):
    base = "https://www.deribit.com/api/v2/public/"
    out = {}
    now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    v = safe("deribit-dvol", lambda: get(base + "get_volatility_index_data?currency=%s&resolution=3600&start_timestamp=%d&end_timestamp=%d" % (c["ccy"], now - 6 * 3600 * 1000, now))["result"]["data"])
    if v:
        out["dvol"] = num(v[-1][4], 2)
    opt = get(base + "get_book_summary_by_currency?kind=option&currency=" + c["ccy"], timeout=20)["result"]
    put = sum(float(x.get("open_interest") or 0) for x in opt if x["instrument_name"].endswith("-P"))
    call = sum(float(x.get("open_interest") or 0) for x in opt if x["instrument_name"].endswith("-C"))
    pv = sum(float(x.get("volume") or 0) for x in opt if x["instrument_name"].endswith("-P"))
    cv = sum(float(x.get("volume") or 0) for x in opt if x["instrument_name"].endswith("-C"))
    out.update(putOi=round(put, 1), callOi=round(call, 1), putCallOi=num(put / call, 4) if call else None, putCallVol24h=num(pv / cv, 4) if cv else None)
    fut = safe("deribit-fut", lambda: get(base + "get_book_summary_by_currency?kind=future&currency=" + c["ccy"])["result"])
    if fut:
        out["futures"] = [[x["instrument_name"], num(x.get("mark_price"), 2), num(x.get("open_interest"), 0), num(x.get("funding_8h"), 7)] for x in fut if x["instrument_name"].startswith(c["ccy"] + "-")][:12]
    return out


def cot(c):
    q = urllib.parse.urlencode({"$where": "market_and_exchange_names = '%s'" % c["cot"], "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 1})
    r = get("https://publicreporting.cftc.gov/resource/gpe5-46if.json?" + q, timeout=20)
    if not r:
        return None
    r = r[0]
    keep = ("report_date_as_yyyy_mm_dd", "open_interest_all", "dealer_positions_long_all", "dealer_positions_short_all", "asset_mgr_positions_long", "asset_mgr_positions_short", "lev_money_positions_long", "lev_money_positions_short", "other_rept_positions_long", "other_rept_positions_short", "nonrept_positions_long_all", "nonrept_positions_short_all")
    return {k: r.get(k) for k in keep if k in r}


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    snap = {"t": now.isoformat().replace("+00:00", "Z")}
    hl = safe("hyperliquid", hyperliquid) or {}
    for coin, c in COINS.items():
        d = {}
        d["px"] = safe(coin + "-coinbase-px", lambda: coinbase_px(c))
        d["books"] = {k: v for k, v in (
            ("coinbase", safe(coin + "-coinbase-book", lambda: coinbase_book(c))),
            ("kraken", safe(coin + "-kraken-book", lambda: kraken_book(c))),
            ("binance", safe(coin + "-binance-book", lambda: binance_book(c))),
        ) if v}
        d["flow"] = safe(coin + "-binance-flow", lambda: binance_flow(c))
        d["perp"] = {k: v for k, v in (
            ("okx", safe(coin + "-okx", lambda: okx(c))),
            ("binance", safe(coin + "-binance-fut", lambda: binance_fut(c))),
            ("bybit", safe(coin + "-bybit", lambda: bybit(c))),
            ("hyperliquid", hl.get(coin)),
        ) if v}
        d["options"] = safe(coin + "-deribit", lambda: deribit(c))
        snap[coin] = d
    fg = safe("fear-greed", lambda: get("https://api.alternative.me/fng/?limit=1")["data"][0])
    if fg:
        snap["fg"] = num(fg.get("value"), 0)
    snap["usdt"] = safe("usdt", lambda: num(get("https://api.exchange.coinbase.com/products/USDT-USD/ticker")["price"], 5))

    day = now.strftime("%Y-%m-%d")
    daily_path = os.path.join("data", "daily", day + ".json")
    if not os.path.exists(daily_path):
        daily = {"date": day}
        st = safe("stablecoins", lambda: get("https://stablecoins.llama.fi/stablecoincharts/all", timeout=30))
        if st:
            daily["stablecoinsUsd"] = [[int(x["date"]), round(x["totalCirculatingUSD"]["peggedUSD"])] for x in st[-40:]]
        daily["cot"] = {coin: safe(coin + "-cot", lambda: cot(c)) for coin, c in COINS.items()}
        os.makedirs(os.path.dirname(daily_path), exist_ok=True)
        with open(daily_path, "w") as f:
            json.dump(daily, f, separators=(",", ":"))

    if ERR:
        snap["err"] = ERR
    path = os.path.join("data", "hourly", now.strftime("%Y-%m") + ".jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(snap, separators=(",", ":")) + "\n")
    got = sum(len(snap[c]["books"]) + len(snap[c]["perp"]) + (1 if snap[c]["options"] else 0) + (1 if snap[c]["flow"] else 0) for c in COINS)
    print("saved %s | sources answered: %d | failed: %d" % (path, got, len(ERR)))
    for e in ERR:
        print("  -", e)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("Snapshot %s: %d source groups answered, %d failed.\n\n%s\n" % (snap["t"], got, len(ERR), "\n".join("- " + e for e in ERR)))
    if got == 0:
        raise SystemExit("no source answered")


if __name__ == "__main__":
    main()
