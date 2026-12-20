# Sentibell video run: decide the slot, read the public site, make the video, publish it.
# Runs on GitHub Actions (see .github/workflows/video.yml). No secrets: the site accepts
# the upload only with this repository's own GitHub OIDC token.
import datetime, hashlib, json, os, subprocess, sys, time, urllib.error, urllib.request, zoneinfo

SITE = "https://sentibell.com"
UA = "sentibell-videos (github actions)"
# cron line -> (slot, time zone, local hour it is meant for). Two lines per slot: winter and summer time.
CRONS = {
    "50 21 * * 1-5": ("close", "America/New_York", 16), "50 20 * * 1-5": ("close", "America/New_York", 16),
    "22 15 * * 1-5": ("usopen", "America/New_York", 10), "22 14 * * 1-5": ("usopen", "America/New_York", 10),
    "12 7 * * 1-5": ("preeurope", "Europe/London", 7), "12 6 * * 1-5": ("preeurope", "Europe/London", 7),
}
SLOTS = ("close", "preeurope", "usopen")
MAX_AGE_HOURS = 8


def say(msg):
    print(msg, flush=True)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        open(path, "a", encoding="utf-8").write(msg + "\n\n")


def get(path):
    req = urllib.request.Request(SITE + path, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def live_price(live):
    """Current BTC and ETH price: the site's own live feed, or Coinbase directly if that feed is behind."""
    p = live.get("price") or {}
    try:
        fresh = (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(p["at"].replace("Z", "+00:00"))).total_seconds() < 900
        if fresh and p["btc"] > 0 and p["eth"] > 0:
            return {"btc": float(p["btc"]), "eth": float(p["eth"])}
    except Exception:
        pass
    out = {}
    for c, pair in (("btc", "BTC-USD"), ("eth", "ETH-USD")):
        req = urllib.request.Request("https://api.exchange.coinbase.com/products/%s/ticker" % pair, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out[c] = float(json.loads(r.read())["price"])
        if not out[c] > 0:
            raise SystemExit("Stopped: no live price for %s." % c)
    return out


def plan():
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    if event == "schedule":
        cron = os.environ.get("SB_CRON", "")
        if cron not in CRONS:
            raise SystemExit("unknown schedule line: %r" % cron)
        slot, zone, hour = CRONS[cron]
        off = datetime.datetime.now(zoneinfo.ZoneInfo(zone)).utcoffset().total_seconds() / 3600
        if (int(cron.split()[1]) + off) % 24 != hour:
            say("Skipped: this schedule line is for the other half of the year (summer or winter time).")
            return None
        return slot
    slot = os.environ.get("SB_SLOT_IN") or "close"
    if slot not in SLOTS:
        raise SystemExit("unknown slot: %r" % slot)
    return slot


def oidc():
    url, tok = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"], os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]
    req = urllib.request.Request(url + "&audience=" + urllib.request.quote(SITE, safe=""), headers={"Authorization": "bearer " + tok, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["value"]


def post(path, body, headers):
    h = {"User-Agent": UA, "Authorization": "Bearer " + oidc()}
    h.update(headers)
    req = urllib.request.Request(SITE + path, data=body, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main():
    slot = plan()
    if not slot:
        return
    work = os.environ.setdefault("SB_WORK", os.path.join(os.getcwd(), "work"))
    os.makedirs(work, exist_ok=True)
    live_text = get("/live.json?t=%d" % time.time())
    live = json.loads(live_text)
    videos = live.get("videos") or []
    ny = datetime.datetime.now(zoneinfo.ZoneInfo("America/New_York"))
    vid = ny.strftime("%Y-%m-%d") + "-" + slot
    if any(v.get("id") == vid for v in videos):
        say("Nothing to do: the video %s is already on the site." % vid)
        return
    utc = datetime.datetime.now(datetime.timezone.utc)
    force = os.environ.get("SB_FORCE") == "yes"
    # The site's study (scores, daily rows) is refreshed at each market session, about every 6.5 hours at most.
    updated = datetime.datetime.fromisoformat(live["now"]["updated"])
    age = (utc - updated).total_seconds() / 3600
    last_day = max(live.get("days") or {"": 0})
    if not force and (age > MAX_AGE_HOURS or last_day != utc.strftime("%Y-%m-%d")):
        raise SystemExit("Stopped: the site's study is not up to date (last update %.1f hours ago, last day %s). No video was made." % (age, last_day or "none"))
    # The price itself is taken live, so the video always opens on the current price.
    price = live_price(live)
    for c in ("btc", "eth"):
        live["now"]["now"].setdefault(c, {})["price"] = price[c]
    say("Slot %s. Study updated %.1f hours ago. Live price: BTC %s, ETH %s." % (slot, age, price["btc"], price["eth"]))
    for k in ("videos", "hours", "price", "priceSource"):
        live.pop(k, None)
    site = {"index.html": get("/"), "data.json": get("/data.json"), "live": json.dumps(live, ensure_ascii=False)}
    json.dump(site, open(work + "/site.json", "w", encoding="utf-8"), ensure_ascii=False)
    env = dict(os.environ, SB_SLOT=slot)
    log = open(work + "/run.log", "w", encoding="utf-8")
    for attempt in range(2):
        code = subprocess.run([sys.executable, "make_video.py", work + "/site.json"], env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        if code == 0:
            break
    log.close()
    tail = open(work + "/run.log", encoding="utf-8", errors="replace").read()[-3000:]
    print(tail, flush=True)
    if code != 0:
        raise SystemExit("Stopped: the video script failed. See the log above.")
    res = json.load(open(work + "/result.json", encoding="utf-8"))
    text = json.load(open(work + "/out/text.json", encoding="utf-8"))
    for c in text["lines"]:
        for line in text["lines"][c]:
            if any(bad in line for bad in ("NaN", "undefined", "null", "Infinity")):
                raise SystemExit("Stopped: broken narration text: %r" % line)
    if res["entry"]["id"] != vid:
        raise SystemExit("Stopped: the script made %s, expected %s." % (res["entry"]["id"], vid))
    for f in res["files"]:
        data = open(f["path"], "rb").read()
        assert hashlib.sha256(data).hexdigest() == f["sha256"]
        for attempt in range(3):
            status, body = post("/__ci/" + f["name"], data, {"Content-Type": f["type"], "X-Sha256": f["sha256"]})
            if status == 200:
                break
            time.sleep(20)
        if status != 200:
            raise SystemExit("Stopped: upload of %s failed: %s %s" % (f["name"], status, body[:200]))
        say("Uploaded %s (%d bytes)." % (f["name"], len(data)))
    for attempt in range(4):
        status, body = post("/__ci/publish", json.dumps(res["entry"], ensure_ascii=False).encode("utf-8"), {"Content-Type": "application/json"})
        if status == 200:
            break
        time.sleep(30)
    if status != 200:
        raise SystemExit("Stopped: publishing failed: %s %s" % (status, body[:200]))
    mm, ss = int(res["duration"]) // 60, int(res["duration"]) % 60
    say("Published %s on %s/#videos (%d min %d s). %s" % (vid, SITE, mm, ss, body[:120]))


main()
