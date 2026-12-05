"""My personal assistant. Run: python app.py  ->  open http://localhost:5000 (use Chrome)
No AI used. Stock prices come from Yahoo Finance, news from Google News RSS."""
import os, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, request, Response
import yfinance as yf
import feedparser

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


@app.route("/")
def home():
    return Response(HTML, mimetype="text/html")


HTML = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>My Assistant</title>
<style>
:root{--bg:#faf6f1;--card:#fff;--ink:#2b2420;--mute:#7a6f66;--acc:#c2410c;--soft:#fde8d8;--line:#eadfd3;--up:#15803d;--down:#b91c1c}
@media(prefers-color-scheme:dark){:root{--bg:#1c1816;--card:#26211e;--ink:#f3ebe3;--mute:#a89c91;--acc:#fb923c;--soft:#3a2a20;--line:#3a322d;--up:#4ade80;--down:#f87171}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:680px;margin:0 auto;padding:16px}h1{font-size:22px;margin:6px 0 12px}
nav{display:flex;gap:6px;margin-bottom:12px}nav button{flex:1;padding:10px 2px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:10px;font:inherit;font-size:14px;cursor:pointer}
nav button.on{background:var(--acc);color:#fff;border-color:var(--acc)}
section{display:none;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}section.on{display:block}
input,select{width:100%;padding:10px;border:1px solid var(--line);border-radius:10px;background:var(--bg);color:var(--ink);font:inherit}
.row{display:flex;gap:8px;align-items:center}.btn{padding:10px 16px;border:0;border-radius:10px;background:var(--acc);color:#fff;font:inherit;font-weight:600;cursor:pointer}
.mic{width:48px;height:44px;font-size:20px}.mic.rec{background:var(--down);animation:p 1s infinite}@keyframes p{50%{opacity:.5}}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.chip{padding:6px 10px;border-radius:99px;background:var(--soft);font-size:13px;cursor:pointer;border:0;color:var(--ink)}
h3{margin:16px 0 6px;font-size:15px}.mute{color:var(--mute);font-size:13px}
ul{list-style:none;padding:0;margin:8px 0}li{display:flex;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)}
li.d span{text-decoration:line-through;color:var(--mute)}li span{flex:1}li input{width:20px;height:20px}li button{border:0;background:none;color:var(--mute);font-size:20px;cursor:pointer}
.st{padding:10px 0;border-bottom:1px solid var(--line)}.up{color:var(--up);font-weight:700}.down{color:var(--down);font-weight:700}
.st a,.nw a{display:block;color:var(--ink);font-size:14px;margin-top:4px}.nw{padding:8px 0;border-bottom:1px solid var(--line)}
pre{white-space:pre-wrap;background:var(--soft);padding:10px;border-radius:10px;font:inherit;font-size:14px}
</style></head><body><main><h1>My Assistant</h1>
<nav><button class="on" data-t="tasks">Tasks</button><button data-t="stocks">Stocks</button><button data-t="news">News</button><button data-t="music">Music</button></nav>

<section id="tasks" class="on">
<div class="row"><input id="tin" placeholder="Type a task, or tap the mic and speak"><button class="btn mic" id="mic" title="Speak">🎤</button><button class="btn" id="add">Add</button></div>
<div class="row" style="margin-top:6px"><select id="lang" style="width:auto"><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option></select><span class="mute" id="micmsg">Say: “add task call the supplier at 5 pm, 30 min”</span></div>
<h3>Suggested for you (tap to add)</h3><div class="chips" id="sug"></div>
<ul id="tl"></ul>
<h3>Plan my day</h3>
<div class="row"><input id="ps" type="time" value="09:00"><input id="pe" type="time" value="20:00"><button class="btn" id="plan">Plan</button></div>
<pre id="pout" style="display:none"></pre>
<p class="mute">Add durations like “2 hrs” or “30 min” to a task for a better plan. Default is 45 min.</p>
</section>

<section id="stocks"><div class="mute" id="asof">Loading Nifty movers…</div>
<h3 style="color:var(--up)">Top 5 gainers</h3><div id="gain"></div>
<h3 style="color:var(--down)">Top 5 losers</h3><div id="lose"></div>
<p class="mute">Large Nifty stocks, daily change. Headlines are the latest news about each stock, they hint at why it is moving but are not proof. Not financial advice.</p></section>

<section id="news"><div class="row"><select id="nq"><option value="Sensex Nifty today">Market today</option><option value="India festive season gifting trends">Festive and gifting trends</option><option value="India handmade home decor market">Handmade and decor</option><option value="Instagram small business India">Instagram sellers</option><option value="RBI inflation rupee India economy">Economy</option></select><button class="btn" id="ng">Go</button></div><div id="nl"></div></section>

<section id="music"><select id="mood"></select><div id="ml"></div><p class="mute">Taps open a YouTube search for the song.</p></section>
</main>
<script>
const $=s=>document.querySelector(s);
function el(t,x,a){const e=document.createElement(t);if(x!=null)e.textContent=x;Object.assign(e,a||{});return e}
function link(i){const a=el('a',i.title+(i.src?' ('+i.src+')':''));if(/^https:\/\//.test(i.link)){a.href=i.link;a.target='_blank';a.rel='noopener'}return a}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{document.querySelectorAll('nav button,section').forEach(e=>e.classList.remove('on'));b.classList.add('on');$('#'+b.dataset.t).classList.add('on')});

/* tasks */
let T=[];try{T=JSON.parse(localStorage.getItem('t')||'[]')}catch(e){}
const save=()=>{try{localStorage.setItem('t',JSON.stringify(T))}catch(e){}};
function draw(){const ul=$('#tl');ul.textContent='';T.forEach((t,i)=>{const li=el('li');if(t.d)li.className='d';
const c=el('input',null,{type:'checkbox',checked:t.d,onchange:()=>{t.d=c.checked;save();draw()}});
li.append(c,el('span',t.x),el('button','×',{onclick:()=>{T.splice(i,1);save();draw()}}));ul.append(li)})}
function addTask(x){x=x.trim();if(!x)return;T.push({x,d:false});save();draw()}
$('#add').onclick=()=>{addTask($('#tin').value);$('#tin').value=''};
$('#tin').onkeydown=e=>{if(e.key==='Enter')$('#add').click()};

/* voice (browser speech recognition, no AI service of ours) */
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;let rec=null;
$('#mic').onclick=()=>{
 if(!SR){$('#micmsg').textContent='Mic needs Chrome or Edge.';return}
 if(rec){rec.stop();return}
 rec=new SR();rec.lang=$('#lang').value;rec.interimResults=false;
 rec.onstart=()=>{$('#mic').classList.add('rec');$('#micmsg').textContent='Listening…'};
 rec.onresult=e=>{let s=e.results[0][0].transcript;s=s.replace(/^(please\s+)?((add|set|create)\s+(a\s+)?(new\s+)?task\s*(to)?|remind me to)\s*/i,'');addTask(s);$('#micmsg').textContent='Added: '+s};
 rec.onerror=e=>{$('#micmsg').textContent='Mic error: '+e.error+' (allow mic access in the address bar)'};
 rec.onend=()=>{$('#mic').classList.remove('rec');rec=null};rec.start()};

/* auto suggestions: simple rules by time and day, plus market movers */
function suggest(extra){const h=new Date().getHours(),wd=new Date().getDay(),s=[];
 if(h<12){s.push('Check Nifty movers before market opens at 9:15','Reply to Instagram DMs 20 min','Pack and ship today’s orders 1 hr')}
 else if(h<17){s.push('Film or edit a reel 1 hr','Follow up with pending customers 30 min','Update order and stock sheet 20 min')}
 else{s.push('Plan tomorrow’s top 3 tasks 15 min','Post a story or reel for tonight’s peak time','Review today’s market close 15 min')}
 if(wd===0)s.push('Weekly review: sales, expenses, content plan 45 min');
 if(wd===6||wd===0)s.push('Restock materials and supplies');
 (extra||[]).forEach(x=>s.push(x));
 const c=$('#sug');c.textContent='';s.forEach(x=>c.append(el('button',x,{className:'chip',onclick:()=>addTask(x)})))}
suggest();

/* planner (plain rules) */
const m2t=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
const t2m=v=>{const[a,b]=v.split(':');return +a*60+ +b};
$('#plan').onclick=()=>{let cur=t2m($('#ps').value||'09:00');const end=t2m($('#pe').value||'20:00'),out=[];
 T.filter(t=>!t.d).forEach(t=>{let d=45,m;if(m=t.x.match(/(\d+(?:\.\d+)?)\s*(?:hrs?|hours?|h)\b/i))d=Math.round(m[1]*60);else if(m=t.x.match(/(\d+)\s*(?:mins?|minutes?)\b/i))d=+m[1];
  if(cur+d>end)out.push('Not enough time today: '+t.x);else{out.push(m2t(cur)+' - '+m2t(cur+d)+'  '+t.x);cur+=d;if(cur+10<end){out.push(m2t(cur)+'  break 10 min');cur+=10}}});
 const p=$('#pout');p.style.display='block';p.textContent=out.length?out.join('\n'):'Add some tasks first.'};

/* stocks */
function stockRow(r){const d=el('div',null,{className:'st'});const h=el('div');
 h.append(el('b',r.symbol+'  ₹'+r.price+'  '),el('span',(r.change>0?'+':'')+r.change+'%',{className:r.change>=0?'up':'down'}));d.append(h);
 if(!r.news.length)d.append(el('div','No headlines found',{className:'mute'}));r.news.forEach(n=>d.append(link(n)));return d}
fetch('/api/movers').then(r=>r.json()).then(j=>{if(j.error)throw 0;
 $('#asof').textContent='Data as of '+j.asof+' (last market close)';j.gainers.forEach(r=>$('#gain').append(stockRow(r)));j.losers.forEach(r=>$('#lose').append(stockRow(r)));
 suggest([j.gainers[0]&&'Read news on '+j.gainers[0].symbol+' (top gainer)',j.losers[0]&&'Read news on '+j.losers[0].symbol+' (top loser)'].filter(Boolean))
}).catch(()=>{$('#asof').textContent='Could not load stocks. Check your internet and that yfinance is installed.'});

/* news */
function loadNews(){const l=$('#nl');l.textContent='Loading…';fetch('/api/news?q='+encodeURIComponent($('#nq').value)).then(r=>r.json()).then(a=>{l.textContent='';
 a.forEach(n=>{const d=el('div',null,{className:'nw'});d.append(link(n));l.append(d)});if(!a.length)l.textContent='No news found.'}).catch(()=>l.textContent='Could not load news.')}
$('#ng').onclick=loadNews;loadNews();

/* music */
const M={'Focus (deep work)':['Weightless - Marconi Union','Experience - Ludovico Einaudi','Nuvole Bianche - Ludovico Einaudi','Lofi Hindi chill mix','Sufi instrumental focus'],
'Energy (packing, cleaning)':['Badtameez Dil - Pritam','Kar Gayi Chull - Badshah','Levitating - Dua Lipa','Uptown Funk - Bruno Mars','Jai Ho - A. R. Rahman'],
'Calm (evening)':['Kun Faya Kun - A. R. Rahman','Tum Hi Ho (unplugged)','Raabta - Arijit Singh','Holocene - Bon Iver','Indian classical flute relaxing'],
'Creative (making flowers, designing)':['Kabira - Tochi Raina','Agar Tum Saath Ho - Alka Yagnik','Ilahi - Arijit Singh','Coldplay - Yellow','Acoustic Bollywood playlist'],
'Happy mood':['Ghungroo - Arijit Singh','Gallan Goodiyan','Happy - Pharrell Williams','Lakshya title track','Dil Dhadakne Do title track']};
Object.keys(M).forEach(k=>$('#mood').append(el('option',k)));
function songs(){const l=$('#ml');l.textContent='';M[$('#mood').value].forEach(s=>{const d=el('div',null,{className:'nw'});
 d.append(el('a',s,{href:'https://www.youtube.com/results?search_query='+encodeURIComponent(s),target:'_blank',rel:'noopener'}));l.append(d)})}
$('#mood').onchange=songs;songs();draw();
</script></body></html>
"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
