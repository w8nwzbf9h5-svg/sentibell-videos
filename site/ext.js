/* Sentibell front-end additions, loaded by the site as /ext.js:
   1. a markets bar on top (stock indexes, dollar, metals, oil, crypto): TradingView's own ticker-tape widget;
   2. a news bar under it: fresh crypto headlines from /news.json, the ones likely to move prices marked as breaking;
   3. the score dial as a skeleton chronograph: the 1-10 score in the centre, the indicators on the registers around it.
   A study of market sentiment, not investment advice. */
(function () {
  "use strict";
  if (window.__sbExt) return;
  window.__sbExt = 1;
  var NS = "http://www.w3.org/2000/svg";
  var TXT = {
    en: { brk: "Breaking", latest: "Latest", ago: "ago", min: "min", hr: "h", fg: "FEAR & GREED", rsi: "RSI · 14D", tr: "VS 200-DAY", d1: "24 H", d7: "7 D", d30: "30 D", vol: "VOLATILITY", news: "Crypto news", tape: "Markets" },
    ar: { brk: "عاجل", latest: "آخر الأخبار", ago: "", min: "د", hr: "س", fg: "الخوف والطمع", rsi: "RSI · 14 يوم", tr: "عن متوسط 200", d1: "24 ساعة", d7: "7 أيام", d30: "30 يوم", vol: "التقلب", news: "أخبار الكريبتو", tape: "الأسواق" }
  };
  function lang() { return document.documentElement.lang === "ar" ? "ar" : "en"; }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function sv(tag, attrs, text) { var e = document.createElementNS(NS, tag); for (var k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; }
  function pt(r, deg) { var a = deg * Math.PI / 180; return [260 + r * Math.cos(a), 260 + r * Math.sin(a)]; }
  function f1(v) { return v.toFixed(1); }

  var css = "" +
    ".sb-tape{height:46px;overflow:hidden;border-bottom:1px solid var(--line);background:#0f0f0f;direction:ltr}" +
    ".sb-news{border-bottom:1px solid var(--line);background:#0d0e11;font-size:14px;line-height:1.35}" +
    ".sb-news-in{max-width:1310px;margin:0 auto;display:flex;align-items:center;gap:12px;min-height:38px;padding:6px 20px}" +
    "body .bar-in,body .bar .strip{max-width:1310px}" +
    ".sb-news[hidden]{display:none}" +
    ".sb-news.hot{background:linear-gradient(90deg,rgba(214,186,125,.2),rgba(214,186,125,.05) 55%,#0d0e11)}" +
    ".sb-tag{flex:none;display:inline-flex;align-items:center;gap:7px;padding:3px 11px;border-radius:20px;border:1px solid var(--line);color:var(--muted);font-size:11.5px;font-weight:600;letter-spacing:.12em;text-transform:uppercase}" +
    ".sb-news.hot .sb-tag{background:#d9363e;border-color:#d9363e;color:#fff}" +
    ".sb-tag i{width:7px;height:7px;border-radius:50%;background:currentColor}" +
    ".sb-news.hot .sb-tag i{animation:sbPulse 1.2s ease-in-out infinite}" +
    ".sb-item{flex:1;min-width:0;display:flex;align-items:baseline;gap:10px;transition:opacity .35s}" +
    ".sb-item.out{opacity:0}" +
    ".sb-item a{color:var(--ink);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:ltr;unicode-bidi:isolate}" +
    ".sb-news.hot .sb-item a{color:#f4e3b5;font-weight:600}" +
    ".sb-item a:hover{text-decoration:underline}" +
    ".sb-item small{flex:none;color:var(--muted);font-size:12px;white-space:nowrap}" +
    ".sb-dots{flex:none;display:flex;gap:5px}.sb-dots i{width:5px;height:5px;border-radius:50%;background:var(--line)}.sb-dots i.on{background:var(--gold)}" +
    "@keyframes sbPulse{50%{opacity:.25}}@keyframes sbSpin{to{transform:rotate(360deg)}}" +
    ".dial>.ch-top{inset:auto;left:50%;top:19.5%;transform:translateX(-50%);display:grid;justify-items:center;gap:.5cqw;font-size:2.75cqw;white-space:nowrap}" +
    ".dial>.ch-top strong{font-size:2.15cqw}.dial>.ch-top #quote{font-size:2.6cqw}" +
    ".dial>.ch-mid{inset:auto;left:50%;top:50%;transform:translate(-50%,-50%);display:flex;align-items:baseline;gap:.6cqw}" +
    ".dial>.ch-mid #reading{font:400 13cqw/1 var(--font-display)}.dial>.ch-mid small{font-size:2.4cqw}" +
    ".sb-ch text{font-family:var(--font-body);fill:var(--muted)}.sb-ch .num{font-family:var(--font-display);fill:var(--ink)}" +
    ".sb-ch .lab{font-size:8.4px;letter-spacing:.06em;font-weight:600}.sb-ch .sc.num{font-size:13px;fill:var(--muted)}.sb-ch .sc.num.on{fill:#f4e3b5;font-size:17px}" +
    ".sb-ch .gear{fill:none;stroke:rgba(214,186,125,.13);stroke-width:1.2;transform-box:fill-box;transform-origin:center;animation:sbSpin 90s linear infinite}" +
    ".sb-ch .gear.b{animation-duration:60s;animation-direction:reverse}.sb-ch .gear.c{animation-duration:120s}" +
    ".sb-ch .arc{fill:none;stroke-linecap:round;transition:stroke-dasharray .8s cubic-bezier(.2,.8,.2,1)}" +
    ".sb-ch{direction:ltr}html[lang=ar] .sb-ch .lab{letter-spacing:0;font-size:9.6px;direction:rtl}" +
    "@media(min-width:801px){.chrono{align-items:start;padding-block:4px 20px}.instrument .seg button{padding:7px 20px}.instrument .dial{margin-top:10px;max-width:clamp(300px,calc(100vh - 272px),520px)}}" +
    "@media(max-width:700px){.sb-news{font-size:13px}.sb-news-in{padding:6px 12px;gap:8px}.sb-dots,.sb-item small{display:none}.sb-item a{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}}" +
    "@media(prefers-reduced-motion:reduce){.sb-ch .gear,.sb-news.hot .sb-tag i{animation:none}.sb-item,.sb-ch .arc{transition:none}}";
  document.head.appendChild(el("style", null, css));

  /* ---------- 1. markets bar ---------- */
  var bar = document.querySelector(".bar"), tape = null, tapeLang = null;
  function drawTape() {
    if (!tape || tapeLang === lang()) return;
    tapeLang = lang();
    tape.textContent = "";
    var box = el("div", "tradingview-widget-container"), inner = el("div", "tradingview-widget-container__widget"), s = document.createElement("script");
    s.src = "https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js";
    s.async = true;
    s.textContent = JSON.stringify({
      symbols: [
        { proName: "FOREXCOM:SPXUSD", title: "S&P 500" }, { proName: "FOREXCOM:NSXUSD", title: "Nasdaq 100" },
        { proName: "CAPITALCOM:DXY", title: "US dollar index" }, { proName: "OANDA:XAUUSD", title: "Gold" },
        { proName: "OANDA:XAGUSD", title: "Silver" }, { proName: "TVC:USOIL", title: "WTI oil" },
        { proName: "FX:EURUSD", title: "EUR/USD" }, { proName: "BITSTAMP:BTCUSD", title: "Bitcoin" }, { proName: "BITSTAMP:ETHUSD", title: "Ether" }
      ],
      showSymbolLogo: true, isTransparent: false, displayMode: "regular", colorTheme: "dark", locale: tapeLang === "ar" ? "ar_AE" : "en"
    });
    box.appendChild(inner); box.appendChild(s); tape.appendChild(box);
  }
  if (bar && bar.parentNode) {
    tape = el("div", "sb-tape"); tape.setAttribute("aria-label", TXT[lang()].tape);
    bar.parentNode.insertBefore(tape, bar);
    if (document.readyState === "complete") setTimeout(drawTape, 300); else window.addEventListener("load", function () { setTimeout(drawTape, 300); });
  }

  /* ---------- 2. news bar ---------- */
  var news = null, items = [], cur = 0, timer = 0, newsLang = null;
  function age(ms) { var m = Math.max(1, Math.round((Date.now() - ms) / 60000)), t = TXT[lang()]; return (m < 60 ? m + " " + t.min : Math.round(m / 60) + " " + t.hr) + (t.ago ? " " + t.ago : ""); }
  function isHot(it) { return it.hot && Date.now() - it.at < 3 * 3600000; }
  function showNews(fade) {
    if (!news) return;
    if (!items.length) { news.hidden = true; return; }
    var it = items[cur % items.length], t = TXT[lang()], hot = isHot(it), row = news.querySelector(".sb-item");
    function put() {
      newsLang = lang(); news.hidden = false; news.className = "sb-news" + (hot ? " hot" : "");
      news.querySelector(".sb-tag span").textContent = hot ? t.brk : t.latest;
      row.textContent = "";
      var a = el("a", null, it.t); a.href = it.u; a.target = "_blank"; a.rel = "noopener noreferrer";
      row.appendChild(a); row.appendChild(el("small", null, it.s + " · " + age(it.at)));
      var dots = news.querySelector(".sb-dots"); dots.textContent = "";
      for (var i = 0; i < Math.min(items.length, 8); i++) dots.appendChild(el("i", i === cur % items.length ? "on" : ""));
      row.classList.remove("out");
    }
    if (fade) { row.classList.add("out"); setTimeout(put, 350); } else put();
  }
  function loadNews() {
    fetch("/news.json", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) {
      var a = (j.items || []).filter(function (x) { return x && typeof x.t === "string" && /^https:\/\//.test(x.u) && x.at > Date.now() - 72 * 3600000; });
      a.sort(function (x, y) { return (isHot(y) - isHot(x)) || (y.at - x.at); });
      items = a.slice(0, 8); cur = 0; showNews(false);
    }).catch(function () {});
  }
  if (bar && bar.parentNode) {
    news = el("div", "sb-news"); news.hidden = true; news.setAttribute("role", "region"); news.setAttribute("aria-label", TXT[lang()].news);
    var tag = el("span", "sb-tag"); tag.appendChild(el("i")); tag.appendChild(el("span"));
    var inner = el("div", "sb-news-in"); inner.appendChild(tag); inner.appendChild(el("div", "sb-item")); inner.appendChild(el("div", "sb-dots")); news.appendChild(inner);
    bar.parentNode.insertBefore(news, bar);
    news.addEventListener("mouseenter", function () { clearInterval(timer); });
    news.addEventListener("mouseleave", function () { clearInterval(timer); timer = setInterval(function () { if (items.length > 1) { cur++; showNews(true); } }, 7000); });
    timer = setInterval(function () { if (items.length > 1) { cur++; showNews(true); } }, 7000);
    loadNews(); setInterval(loadNews, 300000);
  }

  /* ---------- 3. skeleton chronograph ---------- */
  var REG = { fg: [136, 260], rsi: [384, 260], tr: [260, 384] };   /* registers at 9, 3 and 6 o'clock */
  var WIN = { d1: 225, d7: 315, d30: 135, vol: 45 };               /* small windows between them */
  var built = false, parts = {};
  function gear(cx, cy, r, n, cls) {
    var d = "", step = 360 / n;
    for (var i = 0; i < n; i++) {
      var a = i * step, p = [[r, a], [r + 7, a + step * .18], [r + 7, a + step * .5], [r, a + step * .68]];
      p.forEach(function (q, k) { var x = cx + q[0] * Math.cos(q[1] * Math.PI / 180), y = cy + q[0] * Math.sin(q[1] * Math.PI / 180); d += (i || k ? "L" : "M") + f1(x) + " " + f1(y); });
    }
    d += "Z";
    for (var s = 0; s < 5; s++) { var b = s * 72 * Math.PI / 180; d += "M" + f1(cx + 9 * Math.cos(b)) + " " + f1(cy + 9 * Math.sin(b)) + "L" + f1(cx + (r - 8) * Math.cos(b)) + " " + f1(cy + (r - 8) * Math.sin(b)); }
    var g = sv("path", { d: d, "class": "gear " + cls });
    return g;
  }
  function arcPath(cx, cy, r) { /* 270 degree arc, from 135 to 405 degrees */
    var a = r * Math.SQRT1_2;
    return "M" + f1(cx - a) + " " + f1(cy + a) + "A" + r + " " + r + " 0 1 1 " + f1(cx + a) + " " + f1(cy + a);
  }
  function build() {
    var dial = document.querySelector(".dial"); if (!dial) return false;
    var old = dial.querySelector("svg"), oArc = document.getElementById("scoreArc"), oNeedle = dial.querySelector(".needle");
    var asset = document.getElementById("asset"), reading = document.getElementById("reading"), sent = document.getElementById("sentiment"), quote = document.getElementById("quote");
    if (!old || !oArc || !oNeedle || !asset || !reading || !sent || !quote) return false;
    var svg = sv("svg", { viewBox: "0 0 520 520", "aria-hidden": "true", "class": "sb-ch", style: "position:absolute;inset:0;width:100%;height:100%" });
    var defs = sv("defs"), lg = sv("linearGradient", { id: "gd", x1: "0", y1: "1", x2: "1", y2: "0" });
    lg.appendChild(sv("stop", { offset: "0", "stop-color": "#8E7440" })); lg.appendChild(sv("stop", { offset: "1", "stop-color": "#F4E3B5" }));
    defs.appendChild(lg); svg.appendChild(defs);
    svg.appendChild(sv("circle", { cx: 260, cy: 260, r: 252, fill: "#0B0C0F", stroke: "rgba(214,186,125,.4)", "stroke-width": 1 }));
    /* the movement showing through: wheels and screws */
    svg.appendChild(gear(196, 330, 66, 30, "a")); svg.appendChild(gear(330, 196, 48, 22, "b")); svg.appendChild(gear(338, 338, 34, 16, "c"));
    [[110, 184], [410, 184]].forEach(function (p) {
      svg.appendChild(sv("circle", { cx: p[0], cy: p[1], r: 4.2, fill: "#0B0C0F", stroke: "rgba(214,186,125,.4)", "stroke-width": 1 }));
      svg.appendChild(sv("path", { d: "M" + (p[0] - 3) + " " + (p[1] - 1.5) + "L" + (p[0] + 3) + " " + (p[1] + 1.5), stroke: "rgba(214,186,125,.5)", "stroke-width": 1 }));
    });
    /* minute track */
    var d1 = "", d5 = "";
    for (var i = 0; i < 60; i++) { var a = pt(i % 5 ? 243 : 239, i * 6), b = pt(249, i * 6), seg = "M" + f1(a[0]) + " " + f1(a[1]) + "L" + f1(b[0]) + " " + f1(b[1]); if (i % 5) d1 += seg; else d5 += seg; }
    svg.appendChild(sv("path", { d: d1, stroke: "rgba(244,239,230,.26)", "stroke-width": 1 }));
    svg.appendChild(sv("path", { d: d5, stroke: "#D6BA7D", "stroke-width": 1.5 }));
    /* the 1-10 score scale */
    svg.appendChild(sv("path", { d: arcPath(260, 260, 208), fill: "none", stroke: "rgba(244,239,230,.1)", "stroke-width": 7, "stroke-linecap": "round" }));
    var arc = sv("path", { id: "scoreArc", pathLength: 100, "stroke-dasharray": oArc.getAttribute("stroke-dasharray") || "0 101", d: arcPath(260, 260, 208), fill: "none", stroke: "url(#gd)", "stroke-width": 7, "stroke-linecap": "round" });
    svg.appendChild(arc);
    parts.sc = [];
    for (var n = 1; n <= 10; n++) { var q = pt(226, 135 + 27 * n), tx = sv("text", { x: f1(q[0]), y: f1(q[1] + 4.5), "text-anchor": "middle", "class": "sc num" }, String(n)); parts.sc.push(tx); svg.appendChild(tx); }
    /* registers */
    Object.keys(REG).forEach(function (k) {
      var c = REG[k], g = sv("g");
      g.appendChild(sv("circle", { cx: c[0], cy: c[1], r: 58, fill: "#07080A", stroke: "rgba(214,186,125,.32)", "stroke-width": 1 }));
      var tk = "";
      for (var j = 0; j <= 10; j++) { var an = (135 + 27 * j) * Math.PI / 180, r1 = j % 5 ? 53 : 51.5; tk += "M" + f1(c[0] + r1 * Math.cos(an)) + " " + f1(c[1] + r1 * Math.sin(an)) + "L" + f1(c[0] + 56 * Math.cos(an)) + " " + f1(c[1] + 56 * Math.sin(an)); }
      g.appendChild(sv("path", { d: tk, stroke: "rgba(244,239,230,.3)", "stroke-width": 1 }));
      g.appendChild(sv("path", { d: arcPath(c[0], c[1], 45), fill: "none", stroke: "rgba(244,239,230,.1)", "stroke-width": 4, "stroke-linecap": "round" }));
      var pa = sv("path", { d: arcPath(c[0], c[1], 45), pathLength: 100, "stroke-dasharray": "0 101", "class": "arc", stroke: "#D6BA7D", "stroke-width": 4 });
      g.appendChild(pa);
      var dot = sv("circle", { r: 3.6, fill: "#F4E3B5", cx: c[0], cy: c[1], opacity: 0 }); g.appendChild(dot);
      var val = sv("text", { x: c[0], y: c[1] + 14, "text-anchor": "middle", "class": "num", "font-size": 27 }, "—"); g.appendChild(val);
      var lab = sv("text", { x: c[0], y: c[1] - 14, "text-anchor": "middle", "class": "lab" }, ""); g.appendChild(lab);
      svg.appendChild(g); parts[k] = { arc: pa, dot: dot, val: val, lab: lab, c: c };
    });
    /* windows */
    Object.keys(WIN).forEach(function (k) {
      var c = pt(152, WIN[k]), g = sv("g");
      g.appendChild(sv("rect", { x: f1(c[0] - 35), y: f1(c[1] - 17), width: 70, height: 34, rx: 9, fill: "#07080A", stroke: "rgba(214,186,125,.28)", "stroke-width": 1 }));
      var lab = sv("text", { x: f1(c[0]), y: f1(c[1] - 4), "text-anchor": "middle", "class": "lab" }, ""); g.appendChild(lab);
      var val = sv("text", { x: f1(c[0]), y: f1(c[1] + 11.5), "text-anchor": "middle", "font-size": 13.5, "font-weight": 600 }, "—"); g.appendChild(val);
      svg.appendChild(g); parts[k] = { lab: lab, val: val };
    });
    /* centre and the score marker, driven by the page itself */
    svg.appendChild(sv("circle", { cx: 260, cy: 260, r: 57, fill: "#07080A", stroke: "rgba(214,186,125,.45)", "stroke-width": 1 }));
    svg.appendChild(sv("circle", { cx: 260, cy: 260, r: 62, fill: "none", stroke: "rgba(214,186,125,.3)", "stroke-width": 1, "stroke-dasharray": "1 5" }));
    var needle = sv("g", { "class": "needle", style: oNeedle.getAttribute("style") || "" });
    needle.appendChild(sv("path", { d: "M446 254.5L461 260L446 265.5Z", fill: "#F4E3B5" }));
    svg.appendChild(needle);
    old.parentNode.replaceChild(svg, old);
    /* the page's own text nodes, moved into place: name, label and price at 12 o'clock, the score in the centre */
    var holder = reading.parentNode && reading.parentNode.parentNode;
    var top = el("div", "ch-top"), mid = el("div", "ch-mid"); top.dir = "ltr"; mid.dir = "ltr";
    top.appendChild(asset); top.appendChild(sent); top.appendChild(quote);
    mid.appendChild(reading); mid.appendChild(el("small", null, "/ 10"));
    dial.appendChild(top); dial.appendChild(mid);
    if (holder && holder !== dial && holder.parentNode === dial) dial.removeChild(holder);
    built = true;
    return true;
  }
  function setReg(k, frac, text, color) {
    var p = parts[k]; if (!p) return;
    if (frac == null || !isFinite(frac)) { p.arc.setAttribute("stroke-dasharray", "0 101"); p.dot.setAttribute("opacity", 0); p.val.textContent = "—"; return; }
    frac = Math.max(0, Math.min(1, frac));
    p.arc.setAttribute("stroke-dasharray", f1(frac * 100) + " 101"); p.arc.setAttribute("stroke", color || "#D6BA7D");
    var a = (135 + 270 * frac) * Math.PI / 180;
    p.dot.setAttribute("cx", f1(p.c[0] + 45 * Math.cos(a))); p.dot.setAttribute("cy", f1(p.c[1] + 45 * Math.sin(a))); p.dot.setAttribute("opacity", 1);
    p.val.textContent = text;
  }
  function signed(v, dp) { return v == null || !isFinite(v) ? "—" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(dp) + "%"; }
  function setWin(k, v, dp, plain) {
    var p = parts[k]; if (!p) return;
    p.val.textContent = plain ? (v == null || !isFinite(v) ? "—" : (v * 100).toFixed(dp) + "%") : signed(v, dp);
    p.val.setAttribute("style", "fill:" + (plain || v == null || !isFinite(v) || v === 0 ? "var(--ink)" : v > 0 ? "var(--up)" : "var(--down)"));
  }
  function num(v) { return typeof v === "number" && isFinite(v) ? v : null; }
  window.__sb = function (D, coin, lg, M) {
    if (!built && !build()) return;
    var t = TXT[lg === "ar" ? "ar" : "en"], score = num(D && D.now && D.now[coin] && D.now[coin].score), fg = num(D && D.now && D.now.fg);
    parts.sc.forEach(function (tx, i) { tx.setAttribute("class", "sc num" + (score != null && Math.round(score) === i + 1 ? " on" : "")); });
    ["fg", "rsi", "tr", "d1", "d7", "d30", "vol"].forEach(function (k) { parts[k].lab.textContent = t[k]; });
    setReg("fg", fg == null ? null : fg / 100, fg == null ? "—" : String(Math.round(fg)), fg == null ? null : fg < 45 ? "#f08a85" : fg > 55 ? "#53c556" : "#D6BA7D");
    var L = M && M.L, rsi = L ? num(L.rsi) : null, px = M ? num(M.px) : null, avg = L ? (num(L.m200) || num(L.m50)) : null, tr = px != null && avg ? px / avg - 1 : null;
    setReg("rsi", rsi == null ? null : rsi / 100, rsi == null ? "—" : rsi.toFixed(0), rsi == null ? null : rsi < 30 ? "#f08a85" : rsi > 70 ? "#53c556" : "#D6BA7D");
    setReg("tr", tr == null ? null : (tr + .5), tr == null ? "—" : signed(tr, 0), tr == null ? null : tr < 0 ? "#f08a85" : "#53c556");
    if (L && !num(L.m200) && num(L.m50)) parts.tr.lab.textContent = lg === "ar" ? "عن متوسط 50" : "VS 50-DAY";
    setWin("d1", M ? num(M.d1) : null, 1); setWin("d7", M ? num(M.d7) : null, 1); setWin("d30", M ? num(M.d30) : null, 1);
    setWin("vol", M && px ? num(M.atr) / px : null, 1, true);
    if (tape) drawTape();
    if (news && !news.hidden && newsLang !== lang()) showNews(false);
  };
  function start() { if (window.__sbA) { try { window.__sb.apply(null, window.__sbA); } catch (e) {} } else build(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
