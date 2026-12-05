"""My personal assistant. Run: python app.py  ->  open http://localhost:5000 (use Chrome)
No AI used. Stock prices come from Yahoo Finance, news from Google News RSS."""
import json, os, re, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, request, Response
import yfinance as yf
import feedparser
import requests

app = Flask(__name__)
NIFTY = ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL", "ITC", "LT",
         "HINDUNILVR", "KOTAKBANK", "AXISBANK", "MARUTI", "SUNPHARMA", "TITAN", "ASIANPAINT",
         "BAJFINANCE", "NTPC", "ONGC", "TATASTEEL", "WIPRO", "HCLTECH", "ULTRACEMCO", "M&M",
         "POWERGRID", "ADANIENT", "COALINDIA", "JSWSTEEL", "NESTLEIND", "TECHM"]
_cache = {}


def cached(key, ttl, fn):
    now = time.time()
    if key in _cache and now - _cache[key][0] < ttl:
        return _cache[key][1]
    val = fn()
    _cache[key] = (now, val)
    return val


def news(q, n=3):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:3d")
           + "&hl=en-IN&gl=IN&ceid=IN:en")
    try:
        f = feedparser.parse(url)
        return [{"title": e.title, "link": e.link, "src": e.get("source", {}).get("title", "")}
                for e in f.entries[:n]]
    except Exception:
        return []


def movers():
    syms = [s + ".NS" for s in NIFTY]
    df = yf.download(syms, period="5d", progress=False, auto_adjust=True)["Close"].dropna(how="all")
    last, prev = df.iloc[-1], df.iloc[-2]
    rows = []
    for s in syms:
        try:
            l, p = float(last[s]), float(prev[s])
            if l == l and p == p:
                rows.append({"symbol": s[:-3], "price": round(l, 2), "change": round((l / p - 1) * 100, 2)})
        except Exception:
            pass
    rows.sort(key=lambda r: r["change"], reverse=True)
    top, bottom = rows[:5], rows[-5:][::-1]
    with ThreadPoolExecutor(8) as ex:
        for r, items in zip(top + bottom, ex.map(lambda r: news(r["symbol"] + " share price India"), top + bottom)):
            r["news"] = items
    return {"gainers": top, "losers": bottom, "asof": str(df.index[-1].date())}


@app.route("/api/movers")
def api_movers():
    try:
        return jsonify(cached("movers", 600, movers))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/news")
def api_news():
    q = request.args.get("q") or "Sensex Nifty today"
    return jsonify(cached("news:" + q, 600, lambda: news(q, 8)))


CH = {"sonu": {"id": "UCwrzhaGy4oAHu8clPCVol3g"}, "sonu_sp": {"handle": "SonuSharmaSpiritual"},
      "raj": {"id": "UCzwCEE_PchiBULMnAJqhGVg"}, "trs": {"handle": "ranveerallahbadia"},
      "bb": {"id": "UCPxMZIFE856tbTfdkdjzTSQ"}}
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36",
       "Accept-Language": "en-IN,en;q=0.9", "Cookie": "CONSENT=YES+1"}


def channel_id(key):
    c = CH[key]
    if "id" in c:
        return c["id"]
    html = requests.get("https://www.youtube.com/@" + c["handle"], headers=HDR, timeout=10).text
    m = re.search(r"channel_id=(UC[\w-]{22})", html) or re.search(r'"channelId":"(UC[\w-]{22})"', html)
    if not m:
        raise ValueError("channel not found")
    c["id"] = m.group(1)
    return c["id"]


def videos(key):
    f = feedparser.parse("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id(key))
    return [{"id": e.yt_videoid, "title": e.title, "date": e.published[:10]} for e in f.entries[:12]]


@app.route("/api/videos")
def api_videos():
    k = request.args.get("ch", "")
    if k not in CH:
        return jsonify([]), 404
    try:
        return jsonify(cached("v:" + k, 1800, lambda: videos(k)))
    except Exception:
        return jsonify([]), 500


@app.route("/api/song")
def api_song():
    q = request.args.get("q", "").strip()[:120]
    if not q:
        return jsonify({}), 400

    def find():
        html = requests.get("https://www.youtube.com/results", headers=HDR, timeout=10,
                            params={"search_query": q + " audio", "sp": "EgIQAQ=="}).text
        ids = re.findall(r'"videoId":"([\w-]{11})"', html)
        return {"id": ids[0]} if ids else {}
    try:
        return jsonify(cached("s:" + q, 86400, find))
    except Exception:
        return jsonify({}), 500


def yt_search(q):
    r = requests.get("https://www.youtube.com/results", params={"search_query": q}, headers=HDR, timeout=10)
    out, seen = [], set()

    def walk(o):
        if len(out) >= 6:
            return
        if isinstance(o, dict):
            v = o.get("videoRenderer")
            if isinstance(v, dict) and v.get("videoId") and v["videoId"] not in seen:
                seen.add(v["videoId"])
                try:
                    title = v["title"]["runs"][0]["text"]
                except Exception:
                    title = q
                try:
                    ch = v["ownerText"]["runs"][0]["text"]
                except Exception:
                    ch = ""
                out.append({"id": v["videoId"], "title": title, "ch": ch})
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    m = re.search(r"var ytInitialData = (\{.*?\});</script>", r.text, re.S)
    if m:
        try:
            walk(json.loads(m.group(1)))
        except Exception:
            pass
    if not out:
        for vid in list(dict.fromkeys(re.findall(r'"videoId":"([\w-]{11})"', r.text)))[:6]:
            out.append({"id": vid, "title": q, "ch": ""})
    return out


@app.route("/api/yt")
def api_yt():
    q = (request.args.get("q") or "").strip()[:100]
    if not q:
        return jsonify([])
    try:
        return jsonify(cached("yt:" + q.lower(), 86400, lambda: yt_search(q)))
    except Exception:
        return jsonify([]), 500


@app.route("/")
def home():
    return Response(HTML, mimetype="text/html")


HTML = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="My Assistant"><meta name="theme-color" content="#0b0820">
<title>My Assistant</title>
<style>
:root{--bg:#0b0820;--card:rgba(32,23,68,.72);--ink:#f6efe3;--mute:#b9aed4;--acc:#ffb347;--grad:linear-gradient(135deg,#ff6b1a,#ffb347);--soft:rgba(255,179,71,.14);--line:rgba(255,200,120,.2);--up:#4ade80;--upbg:rgba(74,222,128,.15);--down:#ff8080;--downbg:rgba(255,128,128,.15);--sh:0 8px 30px rgba(0,0,0,.35)}

*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:560px;margin:0 auto;padding:calc(env(safe-area-inset-top) + 14px) 16px calc(env(safe-area-inset-bottom) + 96px)}
header{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px}
header small{color:var(--mute);font-size:13px}h1{margin:0;font-size:26px;letter-spacing:-.5px}
.ring{position:relative;width:54px;height:54px}.ring svg{transform:rotate(-90deg)}.ring b{position:absolute;inset:0;display:grid;place-items:center;font-size:13px}
section{display:none;animation:in .25s}section.on{display:block}@keyframes in{from{opacity:0;transform:translateY(6px)}}
.card{background:var(--card);border-radius:20px;padding:16px;margin-bottom:14px;box-shadow:var(--sh);border:1px solid var(--line)}
.card h2{margin:0 0 10px;font-size:15px}.mute{color:var(--mute);font-size:13px}
input,select{font:inherit;font-size:16px;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:14px;padding:12px 14px;width:100%;outline:none}
input:focus{border-color:var(--acc)}
.row{display:flex;gap:8px;align-items:center}
.btn{border:0;border-radius:14px;padding:12px 18px;background:var(--grad);color:#fff;font:inherit;font-weight:700;cursor:pointer}.btn:active{transform:scale(.97)}
.ghost{background:var(--soft);color:var(--acc)}
.mic{width:52px;height:48px;flex:none;padding:0;font-size:22px}.mic.rec{background:var(--down);animation:pulse 1s infinite}@keyframes pulse{50%{opacity:.55}}
.chips{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}.chips::-webkit-scrollbar{display:none}
.chip{flex:none;border:0;border-radius:99px;padding:8px 14px;background:var(--soft);color:var(--ink);font:inherit;font-size:14px;cursor:pointer}
.chip.on{background:var(--acc);color:#fff}
.task{display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}.task:last-child{border:0}
.task .ck{width:26px;height:26px;border-radius:50%;border:2px solid var(--line);background:none;flex:none;cursor:pointer;color:#fff;font-size:14px}
.task.d .ck{background:var(--grad);border-color:transparent}.task.d .tx{text-decoration:line-through;color:var(--mute)}
.tx{flex:1}.x{border:0;background:none;color:var(--mute);font-size:22px;cursor:pointer}
.empty{text-align:center;color:var(--mute);padding:18px 8px}
.tl{display:grid;grid-template-columns:96px 1fr;gap:6px 10px;margin-top:12px;font-size:15px}.tl b{color:var(--acc)}
.seg{display:flex;background:var(--line);border-radius:14px;padding:3px;margin-bottom:12px}.seg button{flex:1;border:0;padding:10px;border-radius:12px;background:none;font:inherit;font-weight:600;color:var(--mute);cursor:pointer}
.seg button.on{background:var(--card);color:var(--ink);box-shadow:var(--sh)}
.stk{padding:14px 0;border-bottom:1px solid var(--line)}.stk:last-child{border:0}
.top{display:flex;justify-content:space-between;align-items:center}.sym{font-weight:700;font-size:17px}
.pill{padding:5px 11px;border-radius:99px;font-weight:700;font-size:14px}.pill.u{background:var(--upbg);color:var(--up)}.pill.d{background:var(--downbg);color:var(--down)}
details{margin-top:8px}summary{color:var(--acc);font-size:14px;font-weight:600;cursor:pointer;list-style:none}summary::-webkit-details-marker{display:none}
details a,.nw a{display:block;color:var(--ink);text-decoration:none;font-size:14px;padding:8px 0 0}.nw{padding:12px 0;border-bottom:1px solid var(--line)}.nw:last-child{border:0}.nw small{color:var(--mute)}
.sk{height:56px;border-radius:14px;background:linear-gradient(90deg,var(--line),var(--soft),var(--line));background-size:200% 100%;animation:sh 1.2s infinite;margin-bottom:10px}@keyframes sh{to{background-position:-200% 0}}
.song{display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line);color:var(--ink);text-decoration:none}.song:last-child{border:0}
.play{width:36px;height:36px;border-radius:50%;background:var(--grad);color:#fff;display:grid;place-items:center;font-size:13px;flex:none}
.bar{position:fixed;left:0;right:0;bottom:0;display:flex;justify-content:space-around;background:color-mix(in srgb,var(--card) 90%,transparent);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border-top:1px solid var(--line);padding:8px 8px calc(env(safe-area-inset-bottom) + 8px)}
.bar button{flex:1;border:0;background:none;color:var(--mute);font:inherit;font-size:11px;font-weight:600;display:flex;flex-direction:column;align-items:center;gap:2px;cursor:pointer}.bar button span{font-size:22px}.bar button.on{color:var(--acc)}
#toast{position:fixed;left:50%;bottom:calc(env(safe-area-inset-bottom) + 92px);transform:translate(-50%,20px);background:#241d18;color:#fff;padding:11px 18px;border-radius:99px;font-size:14px;opacity:0;transition:.25s;pointer-events:none;max-width:90%;text-align:center}#toast.on{opacity:1;transform:translate(-50%,0)}
.vc{padding:0;overflow:hidden}.vt{position:relative;aspect-ratio:16/9;background:#000;cursor:pointer}.vt img,.vt iframe{width:100%;height:100%;border:0;object-fit:cover;display:block}
.vt .play{position:absolute;inset:0;margin:auto;width:56px;height:56px;font-size:20px}.vm{padding:12px 14px}.vm b{display:block;font-size:15px;line-height:1.3}.vm small{color:var(--mute)}

body{background:#0b0820;overflow-x:hidden}.wrap{position:relative}
body::before{content:"";position:fixed;inset:0;z-index:-2;background:radial-gradient(circle at 12% 8%,rgba(125,62,210,.5),transparent 45%),radial-gradient(circle at 92% 28%,rgba(255,110,40,.25),transparent 42%),radial-gradient(circle at 50% 105%,rgba(40,90,210,.4),transparent 50%)}
body::after{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background-image:radial-gradient(1.5px 1.5px at 20px 30px,#fff,transparent),radial-gradient(1px 1px at 90px 80px,#ffe9b8,transparent),radial-gradient(1.5px 1.5px at 150px 20px,#fff,transparent),radial-gradient(1px 1px at 60px 140px,#fff,transparent),radial-gradient(1px 1px at 180px 120px,#ffd9a0,transparent);background-size:220px 220px,310px 310px,260px 260px,340px 340px,200px 200px;animation:tw 4s ease-in-out infinite alternate}
@keyframes tw{from{opacity:.5}to{opacity:1}}@keyframes spin{to{transform:rotate(360deg)}}
h1{background:linear-gradient(90deg,#ffd27a,#ffb347,#ff9d6c);-webkit-background-clip:text;background-clip:text;color:transparent}
.mandala{position:absolute;top:-80px;right:-90px;width:280px;height:280px;color:rgba(255,179,71,.2);animation:spin 120s linear infinite;pointer-events:none;z-index:0}
header,section{position:relative;z-index:1}
.card{backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)}.card h2{color:var(--acc)}
input,select{background:rgba(255,255,255,.07)}select option{color:#000}
.seg{background:rgba(255,255,255,.08)}.seg button.on{background:var(--grad);color:#2a1500}
.btn,.play,.task.d .ck{color:#2a1500}.btn.mic.rec{color:#fff}.chip.on{color:#2a1500}
.orb{position:absolute;inset:-7px;border:1px dashed rgba(255,179,71,.45);border-radius:50%;animation:spin 14s linear infinite}
.orb::after{content:"";position:absolute;top:-4px;left:50%;width:8px;height:8px;margin-left:-4px;border-radius:50%;background:#ffb347;box-shadow:0 0 8px #ffb347}
.bar{background:rgba(14,10,36,.88);border-top:1px solid var(--line)}
#toast{background:rgba(255,179,71,.97);color:#1a0f00;font-weight:600}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}
#np{position:fixed;left:10px;right:10px;bottom:calc(env(safe-area-inset-bottom) + 76px);z-index:5;background:rgba(24,16,56,.97);border:1px solid var(--line);border-radius:18px;padding:8px;gap:10px;align-items:center;box-shadow:var(--sh)}
#npv{width:200px;height:113px;flex:none;border-radius:12px;overflow:hidden;background:#000}#npv iframe{width:100%;height:100%;border:0}
.npi{flex:1;min-width:0}.npi small{color:var(--acc)}.npi b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:14px;margin:2px 0 8px}
.npi a{display:block;color:var(--mute);font-size:11px;margin-top:6px}.np-on .wrap{padding-bottom:calc(env(safe-area-inset-bottom) + 230px)}
.nw{display:flex;gap:10px;align-items:flex-start}.nw a{flex:1;padding:0}.fav{border:0;background:none;color:var(--acc);font-size:24px;line-height:1;cursor:pointer;padding:0 2px}
details .nw{padding:8px 0}.song{cursor:pointer}.st2{flex:1;min-width:0}.st2 small{display:block}
#mp{position:fixed;left:10px;right:10px;bottom:calc(env(safe-area-inset-bottom) + 76px);max-width:540px;margin:0 auto;z-index:5;display:flex;gap:10px;align-items:center;padding:8px;border-radius:18px;background:rgba(24,16,56,.97);border:1px solid var(--line);box-shadow:var(--sh)}
#mpv{width:128px;height:72px;flex:none;border-radius:10px;overflow:hidden;background:#000}#mpv iframe{width:100%;height:100%;border:0}
.mpi{flex:1;min-width:0}.mpi b{display:block;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mpi small{color:var(--mute)}
.mpb{display:flex;gap:6px;margin-top:4px}.mpb button{border:0;background:var(--soft);color:var(--acc);border-radius:10px;padding:6px 12px;font-size:16px;cursor:pointer}
body.mpon .wrap{padding-bottom:calc(env(safe-area-inset-bottom) + 190px)}body.mpon #toast{bottom:calc(env(safe-area-inset-bottom) + 170px)}
</style></head><body><div class="wrap">
<header><div><small id="date"></small><h1 id="greet"></h1></div>
<div class="ring"><i class="orb"></i><svg width="54" height="54"><circle cx="27" cy="27" r="22" fill="none" stroke="var(--line)" stroke-width="6"/><circle id="arc" cx="27" cy="27" r="22" fill="none" stroke="var(--acc)" stroke-width="6" stroke-linecap="round" stroke-dasharray="138.2" stroke-dashoffset="138.2"/></svg><b id="rt">0/0</b></div></header>

<section id="today" class="on"><div class="card" id="graha"></div>
<div class="card"><h2>Add a task</h2>
<div class="row"><input id="tin" placeholder="Type or tap the mic" enterkeyhint="done"><button class="btn mic" id="mic" aria-label="Speak a task">🎤</button></div>
<div class="row" style="margin-top:10px"><button class="btn" id="add" style="flex:1">Add task</button><select id="lang" style="width:auto"><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option></select></div>
<p class="mute" id="micmsg" style="margin:10px 0 0">Say “add task call supplier at 5 pm, 30 min”. On iPhone you can also use the 🎤 key on your keyboard.</p></div>
<div class="card"><h2>Suggested for you</h2><div class="chips" id="sug"></div></div>
<div class="card"><h2>Today’s tasks</h2><div id="tl"></div></div>
<div class="card"><h2>Plan my day</h2><div class="row"><input id="ps" type="time" value="09:00"><input id="pe" type="time" value="20:00"></div>
<button class="btn" id="plan" style="width:100%;margin-top:10px">Make my plan</button><div class="tl" id="pout"></div></div>
</section>

<section id="stocks"><div class="row" style="justify-content:space-between;margin-bottom:10px"><span class="mute" id="asof">Loading…</span><button class="btn ghost" id="refresh" style="padding:8px 14px">Refresh</button></div>
<div class="seg" id="ss"><button class="on" data-s="gain">📈 Gainers</button><button data-s="lose">📉 Losers</button><button data-s="news">📰 Trends</button></div>
<div class="card" id="sl"><div class="sk"></div><div class="sk"></div><div class="sk"></div></div><div id="nsec" style="display:none"><div class="chips" id="nc" style="margin-bottom:12px"></div><div class="card" id="nl"></div></div>
<p class="mute">Big Nifty stocks, change since last close. Headlines hint at why a stock moves but are not proof. Not financial advice.</p></section>



<section id="world"><div class="card" style="background:var(--soft)"><b>🇮🇳 India first</b><div class="mute">India-related stories come first, then the big world issues. Tap a topic.</div></div>
<div class="chips" id="wc" style="margin-bottom:12px"></div><div class="card" id="wl"></div></section>
<section id="devotion"><div class="card" style="background:var(--grad);color:#2a1500;border:0"><b>🙏 Your quiet space</b><div style="opacity:.92;font-size:14px">Latest videos by Sonu Sharma. Take 10 minutes just for you.</div></div>
<div class="seg" id="ds"><button class="on" data-c="sonu_sp">🕉 Spiritual</button><button data-c="sonu">💪 Motivation</button></div><div id="dv"></div></section>
<section id="listen"><div class="chips" id="ls" style="margin-bottom:12px"><button class="chip on" data-c="raj">Raj Shamani</button><button class="chip" data-c="trs">Ranveer Show</button><button class="chip" data-c="bb">BeerBiceps</button><button class="chip" data-c="music">🎵 Music</button></div>
<div id="lv"></div><div id="mus" style="display:none">
<div class="row"><input id="sq" placeholder="Search any song or artist" enterkeyhint="search"><button class="btn" id="sgo">Go</button></div>
<div class="card" id="sres" style="display:none;margin-top:12px"></div>
<div class="card" style="margin-top:12px"><h2>⭐ My Library</h2>
<div class="row"><select id="plsel"></select><button class="btn ghost" id="plnew" style="padding:10px 14px">＋ New</button><button class="btn ghost" id="pldel" style="padding:10px 14px">🗑</button></div>
<button class="btn" id="plall" style="width:100%;margin:10px 0 4px">▶ Play all</button><div id="lib"></div></div>
<h2 style="color:var(--acc);font-size:15px;margin:16px 4px 8px">Discover by mood</h2>
<div class="chips" id="mc" style="margin-bottom:12px"></div><div class="card" id="ml"></div><button class="btn" id="surp" style="width:100%">🎲 Surprise me</button>
<p class="mute">Songs play right here. Tap ➕ to add a song to the playlist selected above. A few videos block playing outside YouTube, those get skipped.</p></div></section>
</div>
<nav class="bar"><button class="on" data-t="today"><span>☀️</span>Today</button><button data-t="stocks"><span>🪐</span>Stocks</button><button data-t="world"><span>🌏</span>World</button><button data-t="devotion"><span>🪔</span>Devotion</button><button data-t="listen"><span>🎶</span>Listen</button></nav>
<div id="mp" style="display:none"><div id="mpv"><div id="yp"></div></div><div class="mpi"><b id="mpt"></b><small id="mpc"></small><div class="mpb"><button id="mpp">⏮</button><button id="mpn">⏭</button><button id="mpx">✕</button></div></div></div>
<div id="toast"></div>
<script>
const $=s=>document.querySelector(s);
function el(t,x,a){const e=document.createElement(t);if(x!=null)e.textContent=x;Object.assign(e,a||{});return e}
function toast(m){const t=$('#toast');t.textContent=m;t.classList.add('on');clearTimeout(toast.k);toast.k=setTimeout(()=>t.classList.remove('on'),2600)}
function link(i){const a=el('a',i.title);if(i.src)a.append(el('small',' · '+i.src));if(/^https:\/\//.test(i.link)){a.href=i.link;a.target='_blank';a.rel='noopener'}return a}
const LZ={};
document.querySelectorAll('.bar button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.bar button,section').forEach(e=>e.classList.remove('on'));b.classList.add('on');$('#'+b.dataset.t).classList.add('on');scrollTo(0,0);(LZ[b.dataset.t]||(()=>{}))()});
const h=new Date().getHours();
$('#greet').textContent='Welcome Yash Sir';
$('#date').textContent=(h<12?'सुप्रभात':h<17?'शुभ दोपहर':'शुभ संध्या')+' · '+new Date().toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long'});

/* tasks */
let T=[];try{T=JSON.parse(localStorage.getItem('t')||'[]')}catch(e){}
const save=()=>{try{localStorage.setItem('t',JSON.stringify(T))}catch(e){}};
function draw(){const box=$('#tl');box.textContent='';
 if(!T.length)box.append(el('div','Nothing yet. Tap the mic and say your first task.',{className:'empty'}));
 T.forEach((t,i)=>{const r=el('div',null,{className:'task'+(t.d?' d':'')});
  r.append(el('button',t.d?'✓':'',{className:'ck',onclick:()=>{t.d=!t.d;save();draw()}}),el('span',t.x,{className:'tx'}),el('button','×',{className:'x',onclick:()=>{T.splice(i,1);save();draw()}}));box.append(r)});
 const d=T.filter(t=>t.d).length;$('#rt').textContent=d+'/'+T.length;$('#arc').style.strokeDashoffset=138.2*(1-(T.length?d/T.length:0))}
function addTask(x){x=x.trim();if(!x)return false;T.push({x,d:false});save();draw();return true}
$('#add').onclick=()=>{if(addTask($('#tin').value)){$('#tin').value='';toast('Task added')}};
$('#tin').onkeydown=e=>{if(e.key==='Enter')$('#add').click()};

/* voice */
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;let rec=null;
$('#mic').onclick=()=>{
 if(!SR){toast('Mic not supported here. Use the 🎤 key on your keyboard.');$('#tin').focus();return}
 if(rec){rec.stop();return}
 rec=new SR();rec.lang=$('#lang').value;rec.interimResults=false;
 rec.onstart=()=>{$('#mic').classList.add('rec');$('#micmsg').textContent='Listening… speak now'};
 rec.onresult=e=>{const s=e.results[0][0].transcript.replace(/^(please\s+)?((add|set|create)\s+(a\s+)?(new\s+)?task\s*(to)?|remind me to)\s*/i,'');if(addTask(s))toast('Added: '+s)};
 rec.onerror=e=>{toast(e.error==='not-allowed'?'Allow the mic in your browser settings':'Mic problem, try the keyboard 🎤 key')};
 rec.onend=()=>{$('#mic').classList.remove('rec');$('#micmsg').textContent='Say “add task call supplier at 5 pm, 30 min”. On iPhone you can also use the 🎤 key on your keyboard.';rec=null};
 try{rec.start()}catch(e){rec=null}};

/* suggestions */
function suggest(extra){const s=[],wd=new Date().getDay();
 if(h<12)s.push('10 min quiet time: one Sonu Sharma talk','Check Nifty movers before 9:15','Reply to Instagram DMs 20 min','Pack and ship orders 1 hr');
 else if(h<17)s.push('Film or edit a reel 1 hr','Follow up with customers 30 min','Update order sheet 20 min');
 else s.push('Plan tomorrow’s top 3 tasks 15 min','Post a story or reel for peak time','Review market close 15 min');
 if(wd===0)s.push('Weekly review: sales, expenses, content 45 min');
 if(wd===6||wd===0)s.push('Restock materials and supplies');
 (extra||[]).forEach(x=>s.push(x));
 const c=$('#sug');c.textContent='';s.forEach(x=>c.append(el('button','+ '+x,{className:'chip',onclick:()=>{addTask(x);toast('Task added')}})))}
suggest();

/* planner */
const m2t=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0'),t2m=v=>{const[a,b]=v.split(':');return +a*60+ +b};
$('#plan').onclick=()=>{let cur=t2m($('#ps').value||'09:00');const end=t2m($('#pe').value||'20:00'),o=$('#pout');o.textContent='';
 const open=T.filter(t=>!t.d);if(!open.length){o.append(el('div','Add some tasks first.',{className:'mute'}));return}
 open.forEach(t=>{let d=45,m;if(m=t.x.match(/(\d+(?:\.\d+)?)\s*(?:hrs?|hours?|h)\b/i))d=Math.round(m[1]*60);else if(m=t.x.match(/(\d+)\s*(?:mins?|minutes?)\b/i))d=+m[1];
  if(cur+d>end){o.append(el('b','No time'),el('span',t.x));return}
  o.append(el('b',m2t(cur)+'–'+m2t(cur+d)),el('span',t.x));cur+=d;if(cur+10<end)cur+=10})};

/* stocks */
let M=null,side='gain';
function stk(r){const d=el('div',null,{className:'stk'}),top=el('div',null,{className:'top'});
 const l=el('div');l.append(el('div',r.symbol,{className:'sym'}),el('div','₹'+r.price,{className:'mute'}));
 top.append(l,el('span',(r.change>0?'+':'')+r.change+'%',{className:'pill '+(r.change>=0?'u':'d')}));d.append(top);
 const dt=el('details');dt.append(el('summary','Why is it moving? ›'));if(!r.news.length)dt.append(el('div','No headlines found',{className:'mute'}));r.news.forEach(n=>{const d=el('div',null,{className:'nw'});d.append(link(n),heart(n));dt.append(d)});d.append(dt);return d}
function showStocks(){const b=$('#sl');b.textContent='';M[side==='gain'?'gainers':'losers'].forEach(r=>b.append(stk(r)))}
function loadStocks(){const b=$('#sl');b.textContent='';for(let i=0;i<3;i++)b.append(el('div',null,{className:'sk'}));$('#asof').textContent='Loading…';
 fetch('/api/movers').then(r=>r.json()).then(j=>{if(j.error)throw 0;M=j;$('#asof').textContent='As of '+j.asof+' close';showStocks();
  suggest([j.gainers[0]&&'Read news on '+j.gainers[0].symbol+' (top gainer)',j.losers[0]&&'Read news on '+j.losers[0].symbol+' (top loser)'].filter(Boolean))})
 .catch(()=>{b.textContent='';b.append(el('div','Could not load stocks. Check your internet and tap Refresh.',{className:'empty'}));$('#asof').textContent=''})}
document.querySelectorAll('#ss button').forEach(b=>b.onclick=()=>{document.querySelectorAll('#ss button').forEach(x=>x.classList.remove('on'));b.classList.add('on');side=b.dataset.s;const n=side==='news';$('#sl').style.display=n?'none':'';$('#nsec').style.display=n?'':'none';if(!n&&M)showStocks()});
$('#refresh').onclick=loadStocks;loadStocks();

/* news */
const NQ={'Market today':'Sensex Nifty today','⭐ Saved':'SAVED','Festive & gifting':'India festive season gifting trends','Handmade & decor':'India handmade home decor market','Instagram sellers':'Instagram small business India','Economy':'RBI inflation rupee India economy'};
function loadNews(q,l){l=l||$('#nl');l.classList.remove('saved');if(q==='SAVED'){showSaved(l);return}l.textContent='';for(let i=0;i<4;i++)l.append(el('div',null,{className:'sk'}));
 fetch('/api/news?q='+encodeURIComponent(q)).then(r=>r.json()).then(a=>{l.textContent='';a.forEach(n=>{const d=el('div',null,{className:'nw'});d.append(link(n),heart(n));l.append(d)});if(!a.length)l.append(el('div','No news found.',{className:'empty'}))}).catch(()=>{l.textContent='';l.append(el('div','Could not load news.',{className:'empty'}))})}
Object.keys(NQ).forEach((k,i)=>$('#nc').append(el('button',k,{className:'chip'+(i?'':' on'),onclick:e=>{document.querySelectorAll('#nc .chip').forEach(c=>c.classList.remove('on'));e.target.classList.add('on');loadNews(NQ[k])}})));
loadNews(NQ['Market today']);

/* music */
const MU={'Focus':['Weightless - Marconi Union','Experience - Ludovico Einaudi','Nuvole Bianche - Ludovico Einaudi','Lofi Hindi chill mix','Sufi instrumental focus'],
'Energy':['Badtameez Dil - Pritam','Kar Gayi Chull - Badshah','Levitating - Dua Lipa','Uptown Funk - Bruno Mars','Jai Ho - A. R. Rahman'],
'Calm':['Kun Faya Kun - A. R. Rahman','Tum Hi Ho unplugged','Raabta - Arijit Singh','Holocene - Bon Iver','Indian classical flute relaxing'],
'Creative':['Kabira - Tochi Raina','Agar Tum Saath Ho - Alka Yagnik','Ilahi - Arijit Singh','Yellow - Coldplay','Acoustic Bollywood playlist'],
'Happy':['Ghungroo - Arijit Singh','Gallan Goodiyan','Happy - Pharrell Williams','Lakshya title track','Dil Dhadakne Do title track']};
let mood='Focus';const yt=s=>'https://www.youtube.com/results?search_query='+encodeURIComponent(s);
function songs(){const l=$('#ml');l.textContent='';const list=MU[mood].map(n=>({q:n,title:n}));list.forEach((x,i)=>l.append(row(x.title,'',()=>playQ(list.map(y=>Object.assign({},y)),i),'➕',()=>addByQuery(x.q))))}
Object.keys(MU).forEach(k=>$('#mc').append(el('button',k,{className:'chip'+(k===mood?' on':''),onclick:e=>{document.querySelectorAll('#mc .chip').forEach(c=>c.classList.remove('on'));e.target.classList.add('on');mood=k;songs()}})));
$('#surp').onclick=()=>{const a=MU[mood].map(n=>({q:n,title:n}));playQ(a,Math.floor(Math.random()*a.length))};
songs();draw();

/* world */
const WQ=[['🇮🇳 India & world','India foreign policy geopolitics'],['⭐ Saved','SAVED'],['India–China','India China border LAC relations'],['India–Pakistan','India Pakistan relations'],['India–US trade','India US trade deal tariffs'],['India–Russia','India Russia oil relations'],['Neighbours','India Bangladesh Nepal Sri Lanka'],'|',['Top world issues','world geopolitics major news today'],['Russia–Ukraine','Russia Ukraine war'],['Middle East','Israel Iran Gaza Middle East'],['China & Indo-Pacific','Taiwan South China Sea'],['Global economy','global economy oil prices trade war']];
WQ.forEach((w,i)=>{if(w==='|'){$('#wc').append(el('span','🌍 World ›',{className:'mute',style:'align-self:center;flex:none'}));return}
 $('#wc').append(el('button',w[0],{className:'chip'+(i?'':' on'),onclick:e=>{document.querySelectorAll('#wc .chip').forEach(c=>c.classList.remove('on'));e.target.classList.add('on');loadNews(w[1],$('#wl'))}}))});
/* videos: devotion + podcasts */
const CN={sonu_sp:'Sonu Sharma Spiritual',sonu:'Sonu Sharma motivation',raj:'Raj Shamani Figuring Out',trs:'The Ranveer Show',bb:'BeerBiceps'};
function vids(k,box){box.textContent='';for(let i=0;i<3;i++)box.append(el('div',null,{className:'sk',style:'height:200px'}));
 fetch('/api/videos?ch='+k).then(r=>r.json()).then(a=>{box.textContent='';if(!a.length)throw 0;
  a.forEach(v=>{if(!/^[\w-]{11}$/.test(v.id))return;const c=el('div',null,{className:'card vc'}),t=el('div',null,{className:'vt'});
   t.append(el('img',null,{src:'https://i.ytimg.com/vi/'+v.id+'/mqdefault.jpg',loading:'lazy',alt:''}),el('span','▶',{className:'play'}));
   t.onclick=()=>{const f=el('iframe',null,{src:'https://www.youtube-nocookie.com/embed/'+v.id+'?autoplay=1&playsinline=1',allow:'autoplay; encrypted-media; picture-in-picture; fullscreen',allowFullscreen:true});t.textContent='';t.append(f);t.onclick=null};
   const m=el('div',null,{className:'vm'});m.append(el('b',v.title),el('small',v.date));c.append(t,m);box.append(c)})})
 .catch(()=>{box.textContent='';const c=el('div',null,{className:'card empty'});c.append(el('div','Could not load videos right now.'),el('a','Open on YouTube',{className:'btn',href:yt(CN[k]),target:'_blank',rel:'noopener',style:'display:inline-block;margin-top:10px;text-decoration:none'}));box.append(c)})}
function pick(id,cb){document.querySelectorAll('#'+id+' button').forEach(b=>b.onclick=()=>{document.querySelectorAll('#'+id+' button').forEach(x=>x.classList.remove('on'));b.classList.add('on');cb(b.dataset.c)})}
pick('ds',k=>vids(k,$('#dv')));
pick('ls',k=>{const m=k==='music';$('#mus').style.display=m?'':'none';$('#lv').style.display=m?'none':'';if(!m)vids(k,$('#lv'))});
LZ.world=()=>{if(!LZ.w){LZ.w=1;loadNews(WQ[0][1],$('#wl'))}};
LZ.devotion=()=>{if(!LZ.d){LZ.d=1;vids('sonu_sp',$('#dv'))}};
LZ.listen=()=>{if(!LZ.l){LZ.l=1;vids('raj',$('#lv'))}};

/* theme: mandala + graha of the day */
(function(){let p='';for(let i=0;i<12;i++)p+='<ellipse cx="100" cy="52" rx="9" ry="30" transform="rotate('+i*30+' 100 100)"/>';for(let i=0;i<24;i++)p+='<circle cx="100" cy="10" r="2.5" transform="rotate('+i*15+' 100 100)"/>';
const d=el('div',null,{className:'mandala'});d.innerHTML='<svg viewBox="0 0 200 200" fill="none" stroke="currentColor" stroke-width="1"><circle cx="100" cy="100" r="96"/><circle cx="100" cy="100" r="62"/><circle cx="100" cy="100" r="28"/>'+p+'</svg>';document.querySelector('.wrap').prepend(d)})();
const GR=[['Surya','☀️','Confidence and fresh starts. Wear red or gold.'],['Chandra','🌙','Calm, creativity and family. Wear white.'],['Mangal','🔥','Energy and courage. Wear red.'],['Budh','💬','Communication and business. Wear green.'],['Guru','🪔','Learning and good fortune. Wear yellow.'],['Shukra','💎','Beauty, art and love. Wear white or pink.'],['Shani','⚖️','Discipline and patience. Wear blue.']];
const g=GR[new Date().getDay()];$('#graha').append(el('h2',g[1]+' Today’s graha: '+g[0]),el('div',g[2]),el('div','Traditional weekday associations, just for fun.',{className:'mute',style:'margin-top:6px'}));

/* favourite news */
let FAV=[];try{FAV=JSON.parse(localStorage.getItem('fav')||'[]')}catch(e){}
const saveFav=()=>{try{localStorage.setItem('fav',JSON.stringify(FAV))}catch(e){}};
function heart(n){const b=el('button',null,{className:'fav',title:'Save'});const u=()=>{b.textContent=FAV.some(f=>f.link===n.link)?'♥':'♡'};u();
 b.onclick=()=>{const i=FAV.findIndex(f=>f.link===n.link);if(i>=0){FAV.splice(i,1);toast('Removed from saved')}else{FAV.unshift({title:n.title,link:n.link,src:n.src||''});toast('Saved ♥')}saveFav();u();const sv=b.closest('.saved');if(sv)showSaved(sv)};return b}
function showSaved(l){l.textContent='';l.classList.add('saved');if(!FAV.length){l.append(el('div','No saved news yet. Tap ♡ on any story to keep it here.',{className:'empty'}));return}
 FAV.forEach(n=>{const d=el('div',null,{className:'nw'});d.append(link(n),heart(n));l.append(d)})}

/* in-app music player (YouTube player inside the app) */
let YP=null,Q=[],qi=-1,pend=null;
window.onYouTubeIframeAPIReady=()=>{if(pend){mkPlayer(pend);pend=null}};
function mkPlayer(id){YP=new YT.Player('yp',{width:'100%',height:'100%',videoId:id,playerVars:{autoplay:1,playsinline:1,rel:0,modestbranding:1},events:{onStateChange:e=>{if(e.data===0)nextSong()},onError:()=>{toast('That one can’t play here, skipping');nextSong()}}})}
function playQ(list,i){Q=list;qi=i;playCur()}
async function playCur(){const s=Q[qi];if(!s)return;$('#mp').style.display='flex';document.body.classList.add('mpon');$('#mpt').textContent=s.title;$('#mpc').textContent=s.ch||'';
 if(!s.id){try{const r=await(await fetch('/api/yt?q='+encodeURIComponent(s.q))).json();if(!r.length)throw 0;s.id=r[0].id;s.ch=r[0].ch;$('#mpc').textContent=s.ch}catch(e){toast('Could not find that song');return nextSong()}}
 if(Q[qi]!==s)return;
 if(YP&&YP.loadVideoById)YP.loadVideoById(s.id);
 else if(window.YT&&YT.Player)mkPlayer(s.id);
 else{pend=s.id;if(!document.getElementById('yta')){const t=document.createElement('script');t.id='yta';t.src='https://www.youtube.com/iframe_api';document.head.append(t)}}}
function nextSong(){if(qi+1<Q.length){qi++;playCur()}}
$('#mpn').onclick=nextSong;$('#mpp').onclick=()=>{if(qi>0){qi--;playCur()}};
$('#mpx').onclick=()=>{try{YP&&YP.stopVideo()}catch(e){}$('#mp').style.display='none';document.body.classList.remove('mpon')};

/* music rows, search, library */
function row(title,sub,play,icon,act){const d=el('div',null,{className:'song'}),t=el('div',null,{className:'st2'});t.append(el('div',title));if(sub)t.append(el('small',sub,{className:'mute'}));
 d.append(el('span','▶',{className:'play'}),t,el('button',icon,{className:'x',onclick:e=>{e.stopPropagation();act()}}));d.onclick=play;return d}
let LIB={sel:0,pl:[{name:'My Favourites',songs:[]}]};try{const x=JSON.parse(localStorage.getItem('lib')||'null');if(x&&x.pl&&x.pl.length)LIB=x}catch(e){}
const saveLib=()=>{try{localStorage.setItem('lib',JSON.stringify(LIB))}catch(e){}};
const curPl=()=>LIB.pl[LIB.sel]||LIB.pl[0];
function addToLib(s){const p=curPl();if(p.songs.some(x=>x.id===s.id)){toast('Already in '+p.name);return}p.songs.push({id:s.id,title:s.title,ch:s.ch||''});saveLib();renderLib();toast('Added to '+p.name)}
async function addByQuery(q){try{const r=await(await fetch('/api/yt?q='+encodeURIComponent(q))).json();if(!r.length)throw 0;addToLib(r[0])}catch(e){toast('Could not find that song')}}
function renderLib(){const sel=$('#plsel');sel.textContent='';LIB.pl.forEach((p,i)=>sel.append(el('option',p.name+' ('+p.songs.length+')',{value:i,selected:i===LIB.sel})));
 const l=$('#lib'),p=curPl();l.textContent='';if(!p.songs.length)l.append(el('div','Empty. Tap ➕ on any song to add it here.',{className:'empty'}));
 p.songs.forEach((x,i)=>l.append(row(x.title,x.ch,()=>playQ(p.songs.map(y=>Object.assign({},y)),i),'✕',()=>{p.songs.splice(i,1);saveLib();renderLib()})))}
$('#plsel').onchange=e=>{LIB.sel=+e.target.value;saveLib();renderLib()};
$('#plnew').onclick=()=>{const n=(prompt('Playlist name?')||'').trim();if(!n)return;LIB.pl.push({name:n,songs:[]});LIB.sel=LIB.pl.length-1;saveLib();renderLib()};
$('#pldel').onclick=()=>{if(LIB.pl.length<2){toast('Keep at least one playlist');return}if(!confirm('Delete playlist '+curPl().name+'?'))return;LIB.pl.splice(LIB.sel,1);LIB.sel=0;saveLib();renderLib()};
$('#plall').onclick=()=>{const p=curPl();if(!p.songs.length){toast('Add some songs first');return}playQ(p.songs.map(y=>Object.assign({},y)),0)};
async function doSearch(){const q=$('#sq').value.trim();if(!q)return;const b=$('#sres');b.style.display='';b.textContent='Searching…';
 try{const r=await(await fetch('/api/yt?q='+encodeURIComponent(q))).json();b.textContent='';if(!r.length)throw 0;r.forEach((x,i)=>b.append(row(x.title,x.ch,()=>playQ(r.map(y=>Object.assign({},y)),i),'➕',()=>addToLib(x))))}catch(e){b.textContent='';b.append(el('div','No results. Try again.',{className:'empty'}))}}
$('#sgo').onclick=doSearch;$('#sq').onkeydown=e=>{if(e.key==='Enter')doSearch()};
renderLib();
</script></body></html>
"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
