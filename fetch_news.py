import calendar
import html
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import feedparser

FEEDS = {
    "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "VentureBeat": "https://venturebeat.com/category/ai/feed/",
    "MIT Tech Review": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
}

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime.now(IST)

# Topic rules. The topic with the most keyword hits wins.
CATEGORIES = {
    "Models & Research": r"\bmodels?\b|\bgpt|\bclaude|\bgemini|\bllama|\bllms?\b|research|\bpapers?\b|benchmark|reasoning|\btraining\b|open[- ]source|neural|algorithm|\bagents?\b|breakthrough|\bstudy\b|scientist",
    "Business & Funding": r"funding|\braises?\b|\braised\b|valuation|investor|\binvest|\bbillion|\bmillion|\bipo\b|acqui|revenue|startup|earnings|\bstocks?\b|profit|\bloans?\b|\bdeals?\b|partnership|layoff|\bmarket\b|\bceo\b",
    "Policy & Safety": r"regulat|\blaws?\b|lawsuit|\bsue[sd]?\b|\bcourt\b|senate|congress|policy|\bsafety\b|security|privacy|copyright|\bbans?\b|governance|deepfake|\bcyber|\battacks?\b|misuse|\bethic",
    "Chips & Infrastructure": r"nvidia|\bgpus?\b|\bchips?\b|semiconductor|data ?cent(?:er|re)s?|infrastructure|\btpus?\b|\bcompute\b|\bcloud\b|energy|power grid|\bhbm\b",
    "Products & Apps": r"\blaunch|\bapps?\b|\bfeatures?\b|\bupdates?\b|rolls? out|rollout|\breleases?\b|assistant|chatbot|copilot|\btools?\b|browser|\bdevices?\b|\bphones?\b|glasses|subscription|\bavailable\b",
}
CATEGORY_RX = {k: re.compile(v, re.I) for k, v in CATEGORIES.items()}

COMPANIES = {
    "OpenAI": r"openai|chatgpt|\bgpt|sam altman",
    "Google": r"google|gemini|deepmind|alphabet",
    "Anthropic": r"anthropic|\bclaude",
    "Microsoft": r"microsoft|copilot|\bazure",
    "Meta": r"\bmeta\b|\bllama|instagram|facebook",
    "Nvidia": r"nvidia",
    "Apple": r"\bapple\b|\biphone|\bsiri",
    "Amazon": r"amazon|\baws\b|alexa",
    "xAI": r"\bxai\b|\bgrok|elon musk",
    "DeepSeek": r"deepseek",
    "Mistral": r"mistral",
    "Perplexity": r"perplexity",
}
COMPANY_RX = {k: re.compile(v, re.I) for k, v in COMPANIES.items()}


def clean(text, limit=170):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "..."


def get_image(entry):
    for key in ("media_thumbnail", "media_content"):
        for m in entry.get(key, []) or []:
            url = m.get("url", "")
            if url.startswith("http"):
                return url
    for link in entry.get("links", []) or []:
        if link.get("type", "").startswith("image") and link.get("href", "").startswith("http"):
            return link["href"]
    for enc in entry.get("enclosures", []) or []:
        if enc.get("type", "").startswith("image") and enc.get("href", "").startswith("http"):
            return enc["href"]
    blobs = [entry.get("summary", "") or ""]
    for c in entry.get("content", []) or []:
        blobs.append(c.get("value", "") or "")
    for blob in blobs:
        m = re.search(r"<img[^>]+src=[\"']([^\"']+)", blob)
        if m and m.group(1).startswith("http"):
            return m.group(1)
    return ""


def get_time(entry):
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if t:
        return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
    return datetime.now(timezone.utc)


def classify(text):
    best, best_score = "General", 0
    for name, rx in CATEGORY_RX.items():
        score = len(rx.findall(text))
        if score > best_score:
            best, best_score = name, score
    return best


articles, seen = [], set()
for source, url in FEEDS.items():
    try:
        feed = feedparser.parse(url)
        for e in feed.entries[:8]:
            link = e.get("link", "")
            title = clean(e.get("title", ""), 200)
            if not title or not link.startswith("http") or link in seen:
                continue
            seen.add(link)
            summary = clean(e.get("summary", ""))
            articles.append({
                "title": title,
                "link": link,
                "src": source,
                "sum": summary,
                "img": get_image(e),
                "cat": classify(title + " " + summary),
                "t": get_time(e).isoformat(),
            })
    except Exception as err:
        print(f"Skipped {source}: {err}")

articles.sort(key=lambda a: a["t"], reverse=True)

cat_count = Counter(a["cat"] for a in articles)
src_count = Counter(a["src"] for a in articles)
company_count = Counter()
for a in articles:
    text = a["title"] + " " + a["sum"]
    for name, rx in COMPANY_RX.items():
        if rx.search(text):
            company_count[name] += 1

cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
last_day = sum(1 for a in articles if datetime.fromisoformat(a["t"]) >= cutoff)

data = {
    "updated": NOW.strftime("%A, %d %B %Y, %I:%M %p IST"),
    "articles": articles,
    "cats": cat_count.most_common(),
    "companies": company_count.most_common(8),
    "sources": src_count.most_common(),
    "last_day": last_day,
}
blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="3600">
<meta name="theme-color" content="#0f1433">
<title>AI Pulse - daily AI news dashboard</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&family=Public+Sans:wght@400;600&display=swap" rel="stylesheet">
<script>
(function(){var t;try{t=localStorage.getItem("aipulse-theme")}catch(e){}
if(!t){t=(window.matchMedia&&matchMedia("(prefers-color-scheme: light)").matches)?"light":"dark"}
document.documentElement.setAttribute("data-theme",t);})();
</script>
<style>
:root{--bg:#0f1433;--panel:#181f4d;--panel2:#212a66;--text:#eef0ff;--muted:#a3abdc;--line:#303a85;--accent:#ffa94d}
[data-theme="light"]{--bg:#f3f5ff;--panel:#ffffff;--panel2:#e8ebff;--text:#141a45;--muted:#555d94;--line:#d3d8f4;--accent:#d9650a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.55 "Public Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:20px 18px 48px}
h1,h2,h3{font-family:"Bricolage Grotesque","Public Sans",system-ui,sans-serif;margin:0;line-height:1.12}
a{color:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
h1{font-size:clamp(36px,6vw,64px);font-weight:800;letter-spacing:-.02em}
.sub{margin:6px 0 0;color:var(--muted);font-size:14px;max-width:62ch}
.btn{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:8px 14px;font:inherit;font-size:14px;cursor:pointer;white-space:nowrap}
.hero{display:grid;grid-template-columns:1.15fr 1fr;gap:22px;margin:24px 0 18px;align-items:center}
.lead h2{font-size:clamp(24px,3.4vw,36px);font-weight:600;letter-spacing:-.01em;max-width:28ch}
.nums{display:flex;flex-wrap:wrap;gap:12px 28px;margin-top:20px}
.nums b{display:block;font-family:"Bricolage Grotesque",sans-serif;font-size:34px;font-weight:800;line-height:1.1}
.nums span{color:var(--muted);font-size:13px}
.mix{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px;display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:center}
.mix svg{width:190px;height:190px;flex:none}
.mix .big{font-family:"Bricolage Grotesque",sans-serif;font-size:30px;font-weight:800;fill:var(--text)}
.mix .small{font-size:11px;fill:var(--muted)}
.seg{transition:stroke-dasharray 1.1s ease}
#legend{list-style:none;margin:0;padding:0;flex:1 1 150px;font-size:14px}
#legend li{display:flex;align-items:center;gap:8px;padding:4px 0}
#legend i,.chip i,.tag i{width:9px;height:9px;border-radius:50%;background:var(--c);flex:none;display:inline-block}
#legend b{margin-left:auto;font-weight:600}
.ticker{border-top:1px solid var(--line);border-bottom:1px solid var(--line);overflow:hidden;padding:11px 0;margin:6px 0 22px}
.track{display:flex;gap:38px;width:max-content}
.track a{text-decoration:none;font-size:14px;white-space:nowrap;display:inline-flex;align-items:center;gap:9px}
.track a:hover{text-decoration:underline}
.track i{width:8px;height:8px;border-radius:50%;background:var(--c)}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px}
.panel h3{font-size:20px;margin-bottom:10px}
.bar{display:grid;grid-template-columns:96px 1fr 28px;gap:10px;align-items:center;margin:9px 0;font-size:14px}
.bl{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bt{height:10px;background:var(--panel2);border-radius:999px;overflow:hidden}
.bt i{display:block;height:100%;width:0;border-radius:999px;transition:width .9s ease}
.bv{text-align:right;color:var(--muted)}
.note{color:var(--muted);font-size:14px;margin:6px 0 0}
.tools{display:flex;flex-wrap:wrap;gap:12px;margin:30px 0 16px;align-items:center}
#q{flex:1 1 240px;max-width:360px;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:10px 14px;font:inherit;font-size:15px}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{display:inline-flex;align-items:center;gap:7px;background:transparent;color:var(--text);border:1px solid var(--line);border-radius:999px;padding:6px 13px;font:inherit;font-size:13px;cursor:pointer}
.chip[aria-pressed="true"]{background:var(--panel2);border-color:var(--text)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:16px}
.card{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--c);border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
.thumb{display:block;position:relative;height:140px;background:var(--panel2);background:linear-gradient(135deg,color-mix(in srgb,var(--c) 45%,var(--panel2)),var(--panel2))}
.thumb .ph{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:42px}
.thumb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.body{padding:14px 16px 16px;display:flex;flex-direction:column;gap:8px;flex:1}
.tag{display:inline-flex;align-items:center;gap:7px;font-size:13px;font-weight:600}
.card h3{font-size:18px;line-height:1.25}
.card h3 a{text-decoration:none}
.card h3 a:hover{text-decoration:underline}
.card p{margin:0;color:var(--muted);font-size:14px}
.meta{margin-top:auto;padding-top:4px;display:flex;gap:16px;font-size:13px;color:var(--muted)}
footer{margin-top:40px;color:var(--muted);font-size:13px}
@media (max-width:820px){.hero{grid-template-columns:1fr}}
@media (prefers-reduced-motion:no-preference){
.track{animation:slide var(--dur,60s) linear infinite}
.ticker:hover .track{animation-play-state:paused}
}
@media (prefers-reduced-motion:reduce){.ticker{overflow-x:auto}.seg,.bt i{transition:none}}
@keyframes slide{to{transform:translateX(-50%)}}
</style>
</head>
<body>
<div class="wrap">
<header class="top">
 <div>
  <h1>AI Pulse</h1>
  <p class="sub">Updated <span id="upd"></span>. The page refreshes every day at 12 noon India time.</p>
 </div>
 <button class="btn" id="theme" type="button">Switch theme</button>
</header>

<section class="hero">
 <div class="lead">
  <h2 id="leadline"></h2>
  <div class="nums">
   <div><b id="n1">0</b><span>stories</span></div>
   <div><b id="n2">0</b><span>in the last 24 hours</span></div>
   <div><b id="n3">0</b><span>sources</span></div>
   <div><b id="n4">-</b><span>most mentioned company</span></div>
  </div>
 </div>
 <div class="mix">
  <svg id="donut" viewBox="0 0 160 160" role="img" aria-label="Share of stories by topic"></svg>
  <ul id="legend"></ul>
 </div>
</section>

<div class="ticker" aria-label="Latest headlines"><div class="track" id="track"></div></div>

<section class="charts">
 <div class="panel"><h3>Who is in the news</h3><div id="companies"></div></div>
 <div class="panel"><h3>Where the stories come from</h3><div id="sources"></div></div>
</section>

<section>
 <div class="tools">
  <input id="q" type="search" placeholder="Search headlines" aria-label="Search headlines">
  <div id="chips" class="chips"></div>
 </div>
 <div id="grid" class="grid"></div>
 <p id="empty" class="note" hidden>No stories match. Clear the search or pick All topics.</p>
</section>

<footer>Every headline links to the publisher that wrote it. Topics and company counts are sorted automatically from the headlines.</footer>
</div>

<script type="application/json" id="data">__DATA__</script>
<script>
var D = JSON.parse(document.getElementById("data").textContent);
var CAT = {
 "Models & Research": {c:"#9b8cff", i:"\uD83E\uDDE0"},
 "Business & Funding": {c:"#3ddc97", i:"\uD83D\uDCB0"},
 "Policy & Safety": {c:"#ff6b81", i:"\uD83D\uDEE1\uFE0F"},
 "Products & Apps": {c:"#ffc857", i:"\uD83D\uDCF1"},
 "Chips & Infrastructure": {c:"#4cc9f0", i:"\u26A1"},
 "General": {c:"#8d96c9", i:"\uD83D\uDCF0"}
};
function $(id){return document.getElementById(id)}
function esc(s){return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function col(n){return (CAT[n]||CAT.General).c}
function ago(iso){
 var s=(Date.now()-new Date(iso).getTime())/1000;
 if(s<3600)return Math.max(1,Math.round(s/60))+" min ago";
 if(s<86400)return Math.round(s/3600)+" hours ago";
 return Math.round(s/86400)+" days ago";
}
function countUp(el,to){
 var t0=performance.now();
 (function f(t){
  var p=Math.min(1,(t-t0)/1000);
  el.textContent=Math.round(to*(1-Math.pow(1-p,3)));
  if(p<1)requestAnimationFrame(f);
 })(t0);
}

$("upd").textContent=D.updated;

/* theme switch */
function setThemeLabel(){
 $("theme").textContent=document.documentElement.getAttribute("data-theme")==="dark"?"Switch to light":"Switch to dark";
}
setThemeLabel();
$("theme").onclick=function(){
 var n=document.documentElement.getAttribute("data-theme")==="dark"?"light":"dark";
 document.documentElement.setAttribute("data-theme",n);
 try{localStorage.setItem("aipulse-theme",n)}catch(e){}
 setThemeLabel();
};

/* headline numbers */
var total=D.articles.length;
if(total===0){
 $("leadline").textContent="No stories could be fetched right now. The next daily run will try again.";
}else{
 var topCat=D.cats.length?D.cats[0][0]:"General";
 $("leadline").textContent=total+" fresh AI stories from "+D.sources.length+" sources. "+topCat+" is the biggest topic right now.";
}
countUp($("n1"),total);
countUp($("n2"),D.last_day);
countUp($("n3"),D.sources.length);
$("n4").textContent=D.companies.length?D.companies[0][0]:"None yet";

/* topic donut */
(function(){
 var svg=$("donut"),R=62,C=2*Math.PI*R,tot=0,cum=0,h="",lg="";
 D.cats.forEach(function(c){tot+=c[1]});
 if(!tot)tot=1;
 h+='<circle cx="80" cy="80" r="'+R+'" fill="none" stroke="var(--line)" stroke-width="20"/>';
 D.cats.forEach(function(c){
  var f=c[1]/tot*C;
  h+='<circle class="seg" cx="80" cy="80" r="'+R+'" fill="none" stroke="'+col(c[0])+'" stroke-width="20" style="stroke-dasharray:0 '+C+';stroke-dashoffset:'+(-cum)+'" data-d="'+f+' '+(C-f)+'" transform="rotate(-90 80 80)"/>';
  cum+=f;
  lg+='<li style="--c:'+col(c[0])+'"><i></i>'+esc(c[0])+'<b>'+c[1]+'</b></li>';
 });
 h+='<text class="big" x="80" y="82" text-anchor="middle">'+total+'</text><text class="small" x="80" y="98" text-anchor="middle">stories</text>';
 svg.innerHTML=h;
 $("legend").innerHTML=lg;
 requestAnimationFrame(function(){requestAnimationFrame(function(){
  var segs=svg.querySelectorAll(".seg");
  for(var i=0;i<segs.length;i++)segs[i].style.strokeDasharray=segs[i].getAttribute("data-d");
 })});
})();

/* ticker */
(function(){
 var items=D.articles.slice(0,10);
 if(!items.length){$("track").parentNode.hidden=true;return}
 var one=items.map(function(a){
  return '<a href="'+esc(a.link)+'" target="_blank" rel="noopener" style="--c:'+col(a.cat)+'"><i></i>'+esc(a.title)+'</a>';
 }).join("");
 $("track").innerHTML=one+'<span style="display:contents" aria-hidden="true">'+one+'</span>';
 $("track").style.setProperty("--dur",(items.length*7)+"s");
})();

/* bar charts */
function bars(id,rows,colorFn,emptyText){
 var box=$(id);
 if(!rows.length){box.innerHTML='<p class="note">'+emptyText+'</p>';return}
 var max=1;
 rows.forEach(function(r){if(r[1]>max)max=r[1]});
 box.innerHTML=rows.map(function(r,i){
  return '<div class="bar"><span class="bl" title="'+esc(r[0])+'">'+esc(r[0])+'</span><div class="bt"><i data-w="'+(r[1]/max*100)+'" style="background:'+colorFn(r[0],i)+'"></i></div><span class="bv">'+r[1]+'</span></div>';
 }).join("");
 requestAnimationFrame(function(){requestAnimationFrame(function(){
  var bs=box.querySelectorAll("i");
  for(var i=0;i<bs.length;i++)bs[i].style.width=bs[i].getAttribute("data-w")+"%";
 })});
}
var PAL=["#9b8cff","#3ddc97","#ff6b81","#ffc857","#4cc9f0","#ff9f68","#c792ea","#7bdff2"];
bars("companies",D.companies,function(n,i){return PAL[i%PAL.length]},"No company names showed up in today's headlines.");
bars("sources",D.sources,function(n,i){return PAL[(i+3)%PAL.length]},"No sources responded.");

/* filters and cards */
var state={q:"",cat:""};
function chips(){
 var h='<button class="chip" type="button" data-cat="" aria-pressed="'+(state.cat===""?"true":"false")+'">All topics</button>';
 D.cats.forEach(function(c){
  h+='<button class="chip" type="button" data-cat="'+esc(c[0])+'" style="--c:'+col(c[0])+'" aria-pressed="'+(state.cat===c[0]?"true":"false")+'"><i></i>'+esc(c[0])+' ('+c[1]+')</button>';
 });
 $("chips").innerHTML=h;
}
function card(a){
 var c=CAT[a.cat]||CAT.General;
 return '<article class="card" style="--c:'+c.c+'">'+
  '<a class="thumb" href="'+esc(a.link)+'" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true"><span class="ph">'+c.i+'</span>'+
  (a.img?'<img src="'+esc(a.img)+'" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">':'')+'</a>'+
  '<div class="body"><div class="tag"><i></i>'+esc(a.cat)+'</div>'+
  '<h3><a href="'+esc(a.link)+'" target="_blank" rel="noopener">'+esc(a.title)+'</a></h3>'+
  (a.sum?'<p>'+esc(a.sum)+'</p>':'')+
  '<div class="meta"><span>'+esc(a.src)+'</span><span>'+ago(a.t)+'</span></div></div></article>';
}
function render(){
 var q=state.q.toLowerCase();
 var list=D.articles.filter(function(a){
  if(state.cat&&a.cat!==state.cat)return false;
  if(q&&(a.title+" "+a.sum+" "+a.src).toLowerCase().indexOf(q)<0)return false;
  return true;
 });
 $("grid").innerHTML=list.map(card).join("");
 $("empty").hidden=list.length>0;
}
$("q").addEventListener("input",function(){state.q=this.value;render()});
$("chips").addEventListener("click",function(e){
 var b=e.target.closest?e.target.closest(".chip"):null;
 if(!b)return;
 state.cat=b.getAttribute("data-cat");
 chips();render();
});
chips();render();
</script>
</body>
</html>
"""

page = TEMPLATE.replace("__DATA__", blob)


os.makedirs("site", exist_ok=True)
with open("site/index.html", "w", encoding="utf-8") as f:
    f.write(page)

print(f"Dashboard built with {len(articles)} stories from {len(src_count)} sources.")
