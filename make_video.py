# Sentibell narrated chart video (Bitcoin and Ethereum). Usage: python3 make_video.py <site.json>
# A study of market sentiment, not investment advice.
# Idempotent: finished steps are skipped when run again.
import asyncio, hashlib, json, math, os, re, subprocess, sys, datetime, zoneinfo, urllib.request
W = os.environ.get("SB_WORK") or os.path.join(os.getcwd(), "work"); CHROME = os.environ.get("SB_CHROME") or "/usr/bin/google-chrome"; SITE = W + "/site"; OUT = W + "/out"; FR = W + "/frames"; MOD = W + "/models"
for d in (SITE, OUT, FR, MOD): os.makedirs(d, exist_ok=True)
FPS = 30; D = 8000; LEAD = 0.35; TAIL = 0.55; LIMIT = 3700000
kv = json.load(open(sys.argv[1], encoding="utf-8"))
ny = datetime.datetime.now(zoneinfo.ZoneInfo("America/New_York"))
DATE = os.environ.get("SB_DATE") or ny.strftime("%Y-%m-%d")
SLOT = os.environ.get("SB_SLOT") or "close"
dt = datetime.date.fromisoformat(DATE); weekend = dt.weekday() >= 5
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONF = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MONA = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
DAY_EN = "%d %s %d" % (dt.day, MON[dt.month - 1], dt.year); DAY_AR = "%d %s %d" % (dt.day, MONA[dt.month - 1], dt.year)
SLOT_WHEN = {"close": "4 pm New York time" if weekend else "after the US close",
             "preeurope": "before the European market opens",
             "usopen": "one hour after the US market opens"}
SLOT_WHEN_AR = {"close": "الساعة 4 مساءً بتوقيت نيويورك" if weekend else "بعد الإغلاق الأمريكي",
                "preeurope": "قبل افتتاح السوق الأوروبي",
                "usopen": "بعد افتتاح السوق الأمريكي بساعة"}
WHEN = SLOT_WHEN.get(SLOT, SLOT_WHEN["close"])
WHEN_AR = SLOT_WHEN_AR.get(SLOT, SLOT_WHEN_AR["close"])
open(SITE + "/index.html", "w", encoding="utf-8").write(kv["index.html"])
open(SITE + "/data.json", "w", encoding="utf-8").write(kv["data.json"])
live = json.loads(kv["live"]); live["videos"] = []
json.dump(live, open(SITE + "/live.json", "w", encoding="utf-8"), ensure_ascii=False)
CSS = """.sb-tape,.sb-news,.bar .tabs,.bar .seg,.strip,#analysis-sec .hist-head,.an-ctl,#an-card>p.small,#analysis-sec>.stack:not(.card),.foot{display:none!important}
.wrap{padding:10px 24px 0!important;max-width:none!important;gap:8px!important;min-height:0!important}
.bar-in{max-width:none!important;padding:10px 24px!important}.bar{position:static!important}
#film-t{font-family:var(--font-display);font-size:19px;font-weight:500;color:var(--ink);margin-inline-start:18px}
#film-n{margin-inline-start:auto;font-size:14px;color:var(--gold2)}
.an-cap{min-height:104px!important}.an-cap h3{font-size:20px!important}.an-cap p{font-size:17.5px!important;max-width:none!important}
.an-steps button{font-size:14px!important}"""
NAME = {"btc": "Bitcoin (BTC)", "eth": "Ethereum (ETH)"}

def speak(t):
    t = t.replace("BTC", "Bitcoin").replace("ETH", "Ethereum")
    money = lambda m: str(int(round(float(m.group(1).replace(",", "") + (m.group(2) or ""))))) + " dollars"
    M = r"\$(\d{1,3}(?:,\d{3})*|\d+)(\.\d+)?"
    t = re.sub(r"now [−-]([\d.]+)% from that high and \+([\d.]+)% from that low", r"now \1 percent below that high and \2 percent above that low", t)
    t = re.sub(r"\(([−+-])([\d.]+)%, ([^)]*)\)", lambda m: ", " + m.group(3) + ", " + m.group(2) + " percent " + ("above" if m.group(1) == "+" else "below"), t)
    t = re.sub(r"[−-]([\d.]+)%", r"down \1 percent", t); t = re.sub(r"\+([\d.]+)%", r"up \1 percent", t); t = t.replace("%", " percent")
    t = re.sub(r"\b([SR])([12])\b", lambda m: ("support " if m.group(1) == "S" else "resistance ") + ("one" if m.group(2) == "1" else "two"), t)
    t = t.replace("RSI (14 days)", "The R S I, over 14 days,").replace("MACD", "The mack D").replace(" (ATR, 14 days)", "").replace(" (20 days, 2 standard deviations)", "")
    t = t.replace("RSI", "R S I").replace("ATR", "A T R")
    t = re.sub(r" \(" + M + r"\)", lambda m: ", at " + money(m) + ",", t)
    t = re.sub(M, money, t)
    t = re.sub(r"\b(\d{1,2}) (" + "|".join(MON) + r")\b", lambda m: MONF[MON.index(m.group(2))] + " " + m.group(1), t)
    t = t.replace(" + ", " together with ").replace(";", ".").replace(" / 10", " out of 10").replace(": in oversold", ", in oversold").replace(": in overbought", ", in overbought")
    t = re.sub(r" \(([^)]*)\)", r", \1", t)
    t = re.sub(r"\s+,", ",", t); t = re.sub(r",(\s*,)+", ",", t); t = re.sub(r",\s*\.", ".", t); t = re.sub(r",\s*:", ":", t); t = re.sub(r"\s+", " ", t)
    return t.strip()

async def page_open(p):
    b = await p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None, args=["--no-sandbox"])
    pg = await b.new_page(viewport={"width": 1440, "height": 810})
    ok = lambda u: u.startswith(("http://localhost:8766/", "https://fonts.googleapis.com/", "https://fonts.gstatic.com/", "data:", "blob:"))
    await pg.route("**/*", lambda r: r.continue_() if ok(r.request.url) else r.abort())
    # no live price feed while filming: the picture must match the narration, which is read from the page first
    await pg.add_init_script("window.WebSocket=function(){var s=this;s.readyState=3;s.send=s.close=s.addEventListener=s.removeEventListener=function(){};setTimeout(function(){['onerror','onclose'].forEach(function(k){if(typeof s[k]==='function'){try{s[k]({type:k.slice(2)})}catch(e){}}})},0)};")
    await pg.goto("http://localhost:8766/index.html#analysis"); await pg.wait_for_timeout(3000)
    try: await pg.evaluate("document.fonts.ready")
    except Exception: pass
    await pg.add_style_tag(content=CSS)
    await pg.evaluate("()=>{var bi=document.querySelector('.bar-in');var a=document.createElement('span');a.id='film-t';bi.appendChild(a);var n=document.createElement('span');n.id='film-n';n.textContent='A study, not investment advice';bi.appendChild(n)}")
    return b, pg

async def coin_on(pg, coin):
    await pg.evaluate("document.querySelector('#analysis-sec [data-coin=\"%s\"]').click()" % coin); await pg.wait_for_timeout(500)
    await pg.evaluate("(t)=>{document.querySelector('#film-t').textContent=t}", "%s · daily chart analysis · %s, %s" % (NAME[coin], DAY_EN, WHEN))

async def captions():
    from playwright.async_api import async_playwright
    out = {}
    async with async_playwright() as p:
        b, pg = await page_open(p)
        for coin in ("btc", "eth"):
            await coin_on(pg, coin); L = []
            for s in range(7):
                await pg.evaluate("window.__anSeek(%d)" % (s * D + 7900)); await pg.wait_for_timeout(100)
                L.append((await pg.inner_text("#an-text")).strip())
            out[coin] = L
        await b.close()
    return out

async def film(nf):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b, pg = await page_open(p)
        for coin in ("btc", "eth"):
            await coin_on(pg, coin)
            for s in range(7):
                dur = 3300 if s == 0 else 800; n = int(dur / 1000 * FPS); lst = []
                for f in range(n + 1):
                    await pg.evaluate("window.__anSeek(%f)" % (s * D + f * 1000.0 / FPS))
                    fn = "%s/%s_%d_%03d.jpg" % (FR, coin, s, f); await pg.screenshot(path=fn, type="jpeg", quality=92); lst.append(fn)
                T = nf["%s_%d" % (coin, s)] / float(FPS)
                txt = "".join("file '%s'\nduration %.5f\n" % (fn, 1.0 / FPS) for fn in lst[:-1]) + "file '%s'\nduration %.5f\nfile '%s'\n" % (lst[-1], T - dur / 1000.0, lst[-1])
                open("%s/%s_%d.txt" % (FR, coin, s), "w").write(txt)
                if coin == "btc" and s == 4:
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", lst[-1], "-vf", "scale=1280:720:flags=lanczos", "-q:v", "4", OUT + "/poster.jpg"], check=True)
        await b.close()

def encode(crf, nf):
    parts = []
    for coin in ("btc", "eth"):
        for s in range(7):
            k = "%s_%d" % (coin, s); tmp = "%s/%s.tmp.mp4" % (FR, k); fin = "%s/%s.mp4" % (FR, k)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "%s/%s.txt" % (FR, k), "-vf", "fps=30,scale=1280:720:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-g", "99999", "-x264-params", "scenecut=0", "-pix_fmt", "yuv420p", "-frames:v", str(nf[k]), tmp], check=True)
            os.replace(tmp, fin); parts.append(fin)
    open(FR + "/all.txt", "w").write("".join("file '%s'\n" % x for x in parts))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", FR + "/all.txt", "-c", "copy", FR + "/video.tmp.mp4"], check=True)
    os.replace(FR + "/video.tmp.mp4", FR + "/video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", FR + "/video.mp4", "-i", OUT + "/narration.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-18:TP=-3:LRA=11,aresample=24000", "-c:a", "aac", "-b:a", "36k", "-ac", "1", "-movflags", "+faststart", OUT + "/final.tmp.mp4"], check=True)
    os.replace(OUT + "/final.tmp.mp4", OUT + "/final.mp4")
    return os.path.getsize(OUT + "/final.mp4")

def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8766", "--bind", "127.0.0.1"], cwd=SITE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import time; time.sleep(1.0)
        cap = asyncio.run(captions())
        for c in cap:
            for x in cap[c]:
                if len(x) < 40 or re.search(r"NaN|undefined|null|Infinity", x): raise SystemExit("BAD CAPTION, stop: " + repr(x))
        SLOT_INTRO = {"close": "at four p.m. New York time. " if weekend else "after the U.S. market close. ",
                      "preeurope": "before the European market opens. ",
                      "usopen": "one hour after the U.S. market opens. "}
        intro = {"btc": "Bitcoin. A reading of the daily chart " + SLOT_INTRO.get(SLOT, SLOT_INTRO["close"]), "eth": "Now Ethereum. "}
        lines = {}
        for c in ("btc", "eth"):
            L = [speak(x) for x in cap[c]]; L[0] = intro[c] + L[0]
            if c == "eth": L[6] += " This is a study, not investment advice."
            lines[c] = L
        json.dump({"captions": cap, "lines": lines}, open(OUT + "/text.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        import numpy as np, soundfile as sf
        need = [(c, i) for c in lines for i in range(7) if not os.path.exists("%s/%s.wav" % (OUT, hashlib.sha1(lines[c][i].encode()).hexdigest()[:16]))]
        if need:
            for f in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin"):
                if not os.path.exists(MOD + "/" + f) or os.path.getsize(MOD + "/" + f) < 1000000:
                    urllib.request.urlretrieve("https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/" + f, MOD + "/" + f + ".part"); os.replace(MOD + "/" + f + ".part", MOD + "/" + f)
            from kokoro_onnx import Kokoro
            k = Kokoro(MOD + "/kokoro-v1.0.int8.onnx", MOD + "/voices-v1.0.bin")
            for c, i in need:
                a, sr = k.create(lines[c][i], voice="af_heart", speed=1.0, lang="en-us"); assert sr == 24000
                h = hashlib.sha1(lines[c][i].encode()).hexdigest()[:16]; sf.write("%s/%s.tmp.wav" % (OUT, h), a, sr); os.replace("%s/%s.tmp.wav" % (OUT, h), "%s/%s.wav" % (OUT, h))
                print("voice", c, i, "%.1fs" % (len(a) / sr), flush=True)
        nf = {}; bufs = []
        for c in ("btc", "eth"):
            for i in range(7):
                a, sr = sf.read("%s/%s.wav" % (OUT, hashlib.sha1(lines[c][i].encode()).hexdigest()[:16]), dtype="float32")
                n = int(math.ceil((LEAD + len(a) / sr + TAIL) * FPS)); nf["%s_%d" % (c, i)] = n
                buf = np.zeros(n * 800, dtype="float32"); buf[int(LEAD * sr):int(LEAD * sr) + len(a)] = a; bufs.append(buf)
        sf.write(OUT + "/narration.wav", np.concatenate(bufs), 24000)
        asyncio.run(film(nf))
    finally:
        srv.terminate()
    size = 0
    for crf in (26, 28, 30, 33):
        size = encode(crf, nf); print("encoded crf", crf, size, flush=True)
        if size <= LIMIT: break
    if size > LIMIT: raise SystemExit("video is %d bytes, over the %d upload limit; stop" % (size, LIMIT))
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name", "-of", "json", OUT + "/final.mp4"], capture_output=True, text=True, check=True)
    info = json.loads(pr.stdout); dur = float(info["format"]["duration"]); codecs = [s["codec_name"] for s in info["streams"]]
    assert "h264" in codecs and "aac" in codecs and abs(dur - sum(nf.values()) / 30.0) < 1.0, (codecs, dur)
    mp4 = "sentibell-%s-%s-narrated.mp4" % (DATE, SLOT); jpg = "sentibell-%s-%s.jpg" % (DATE, SLOT)
    os.replace(OUT + "/final.mp4", W + "/" + mp4); os.replace(OUT + "/poster.jpg", W + "/" + jpg)
    sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    mm, ss = int(dur) // 60, int(dur) % 60
    entry = {"id": "%s-%s" % (DATE, SLOT), "date": DATE, "src": "/media/" + mp4, "poster": "/media/" + jpg,
             "title": {"en": "BTC and ETH chart analysis %s, %s" % (WHEN, DAY_EN), "ar": "تحليل شارت البيتكوين والإيثيريوم %s، %s" % (WHEN_AR, DAY_AR)},
             "note": {"en": "Trend, momentum, volatility, then the support and resistance zones. %d min %d s, English narration with on-screen text." % (mm, ss),
                      "ar": "الاتجاه والزخم والتقلب ثم مناطق الدعم والمقاومة. %d دقائق و%d ثانية، تعليق صوتي إنجليزي مع نص على الشاشة." % (mm, ss)}}
    res = {"date": DATE, "files": [{"name": mp4, "path": W + "/" + mp4, "sha256": sha(W + "/" + mp4), "bytes": os.path.getsize(W + "/" + mp4), "type": "video/mp4"},
                                   {"name": jpg, "path": W + "/" + jpg, "sha256": sha(W + "/" + jpg), "bytes": os.path.getsize(W + "/" + jpg), "type": "image/jpeg"}],
           "duration": dur, "entry": entry}
    json.dump(res, open(W + "/result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("NARRATION:"); [print(" ", x) for c in lines for x in lines[c]]
    print("RESULT " + json.dumps(res, ensure_ascii=False))
main()
