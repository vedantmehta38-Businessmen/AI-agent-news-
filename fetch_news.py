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
        for e in feed.entries[:15]:
            link = e.get("link", "")
            title = clean(e.get("title", ""), 200)
            if not title or not link.startswith("http") or link in seen:
                continue
            seen.add(link)
            summary = clean(e.get("summary", ""))
            when = get_time(e)
            text = title + " " + summary
            local = when.astimezone(IST)
            articles.append({
                "title": title,
                "link": link,
                "src": source,
                "sum": summary,
                "img": get_image(e),
                "cat": classify(text),
                "co": [n for n, rx in COMPANY_RX.items() if rx.search(text)],
                "t": when.isoformat(),
                "d": local.strftime("%Y-%m-%d"),
                "h": local.hour,
            })
    except Exception as err:
        print(f"Skipped {source}: {err}")

articles.sort(key=lambda a: a["t"], reverse=True)

data = {
    "updated": NOW.strftime("%A, %d %B %Y, %I:%M %p IST"),
    "articles": articles,
    "cats": Counter(a["cat"] for a in articles).most_common(),
    "sources": Counter(a["src"] for a in articles).most_common(),
    "companies": Counter(c for a in articles for c in a["co"]).most_common(),
}
blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="3600">
<meta name="theme-color" content="#021200">
<title>AI News Dashboard</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Plus+Jakarta+Sans:wght@500;700;800&display=swap" rel="stylesheet">
<style>
:root{--sky:#021200;--frame:#04190a;--navy:#0f3a19;--navy2:#f28c00;--mint:#ffdcc0;--ink:#fde8d6;--title:#ffdcc0;--muted:#b9c9b3;--line:#1f5028;--card:#0b2c12;--dark:#04190a;--orange:#f28c00;--track:#14401d;--hover:rgba(255,220,192,.08);--sel:rgba(242,140,0,.2)}
*{box-sizing:border-box}
body{margin:0;background:var(--sky);color:var(--ink);font:14px/1.5 "Plus Jakarta Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
[hidden]{display:none !important}
:focus-visible{outline:3px solid #ffb703;outline-offset:2px}
.app{display:grid;grid-template-columns:230px 1fr;gap:16px;max-width:1500px;margin:0 auto;padding:12px;min-height:100vh}
.side{background:var(--navy);border-radius:20px;padding:22px 16px;display:flex;flex-direction:column;align-items:stretch;gap:12px;color:var(--ink);border:1px solid var(--line);box-shadow:0 6px 18px rgba(0,0,0,.45)}
.logo{width:84px;height:84px;border-radius:50%;background:var(--mint);color:var(--dark);margin:0 auto 22px;display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:800;line-height:1}
.logo b{font-size:30px;letter-spacing:-.02em}
.logo span{font-size:10px;font-weight:700;margin-top:3px;color:var(--dark)}
.nav{display:flex;flex-direction:column;gap:14px}
.nav button{font:inherit;font-weight:700;font-size:14px;color:var(--ink);background:transparent;border:0;border-radius:999px;padding:11px 10px;cursor:pointer;text-align:center}
.nav button.on{background:var(--mint);color:var(--dark);box-shadow:0 3px 8px rgba(0,0,0,.18)}
.nav button:not(.on):hover{background:rgba(255,220,192,.12)}
.sidefoot{margin-top:auto;font-size:12px;color:var(--muted);text-align:center;padding-top:20px}
.main{background:var(--frame);border:2px solid var(--line);border-radius:18px;padding:16px;min-width:0}
.title{margin:0 0 14px;text-align:center;font-family:Anton,Impact,"Arial Narrow",sans-serif;font-size:clamp(30px,4.2vw,48px);font-weight:400;color:var(--title);letter-spacing:.03em}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin-bottom:14px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:0 3px 10px rgba(0,0,0,.35);padding-bottom:12px;text-align:center}
.kpi:before{content:"";display:block;height:11px;background:var(--orange);border-radius:0 0 10px 10px;margin:0 16px 10px}
.kpi b{display:block;font-family:Anton,Impact,"Arial Narrow",sans-serif;font-size:40px;font-weight:400;letter-spacing:.02em;line-height:1.15;color:var(--mint)}
.kpi span{font-size:16px;font-weight:700;color:var(--navy2)}
.stage{display:grid;grid-template-columns:1fr 220px;gap:14px;align-items:start}
.pages{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:0 3px 10px rgba(0,0,0,.35);padding:16px;display:flex;flex-direction:column;min-width:0}
.card h3{margin:0 0 10px;text-align:center;font-size:16px;font-weight:800;color:var(--ink)}
.note{color:var(--muted);text-align:center;margin:18px 0}
.ov{display:grid;grid-template-columns:1fr 1fr 1.05fr;grid-template-areas:"g d c" "a a c";gap:14px}
.gc{grid-area:g}.dc{grid-area:d}.cc{grid-area:c}.ac{grid-area:a}
.stack{display:grid;gap:14px}
.gauge svg{width:100%;max-width:300px;margin:auto}
.gtxt{font-size:40px;font-weight:800;fill:var(--ink)}
.axg{font-size:12px;fill:var(--muted)}
.dwrap{display:flex;flex-direction:column;align-items:center;gap:8px}
.dwrap svg{width:100%;max-width:190px}
.seg{transition:stroke-dasharray 1s ease,opacity .2s;cursor:pointer}
.dtxt{font-size:30px;font-weight:800;fill:var(--ink)}
.dsub{font-size:11px;fill:var(--muted)}
#legend{list-style:none;margin:0;padding:0;width:100%;font-size:13px}
#legend li{display:flex;align-items:center;gap:8px;padding:3px 4px;cursor:pointer;border-radius:6px}
#legend li:hover{background:var(--hover)}
#legend li.dim{opacity:.4}
#legend i{width:10px;height:10px;border-radius:50%;flex:none}
#legend b{margin-left:auto;font-weight:700;white-space:nowrap}
.hbl{display:flex;flex-direction:column;gap:10px;flex:1;min-height:220px}
.hb{display:grid;grid-template-columns:96px 1fr;gap:10px;align-items:center;flex:1;min-height:34px;cursor:pointer}
.hb.dim{opacity:.35}
.hl{text-align:right;font-weight:700;font-size:13px}
.hbt{display:flex;align-items:center;gap:8px;height:100%}
.hbt i{display:block;flex:none;width:0;height:min(100%,46px);min-height:22px;border-radius:3px;transition:width .9s ease}
.hbt em{font-style:normal;font-weight:700;font-size:13px}
.chart svg{width:100%;height:auto;display:block}
.ax{font-size:12px;fill:var(--muted)}
.vl{font-size:12px;font-weight:700;fill:var(--ink)}
.xl{font-size:12px;font-weight:700;fill:var(--ink)}
.pt{cursor:pointer}
.pt.dim{opacity:.4}
.filters{background:var(--navy);border-radius:20px;padding:18px 16px;color:var(--ink);border:1px solid var(--line);display:flex;flex-direction:column;gap:6px}
.filters label{font-weight:700;font-size:14px;margin-top:10px}
.filters label:first-child{margin-top:0}
.filters select,.filters input{width:100%;font:inherit;font-weight:700;font-size:13px;color:var(--dark);background:var(--mint);border:0;border-radius:5px;padding:8px 9px}
.filters button{margin-top:16px;font:inherit;font-weight:700;color:var(--dark);background:var(--orange);border:0;border-radius:999px;padding:9px;cursor:pointer}
.tw{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th{text-align:left;font-weight:800;color:var(--navy2);padding:8px 10px;border-bottom:2px solid var(--line);white-space:nowrap}
td{padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}
tr[data-cat],tr[data-src]{cursor:pointer}
tr[data-cat]:hover,tr[data-src]:hover{background:var(--hover)}
tr.sel{background:var(--sel)}
td a{color:var(--ink);font-weight:600;text-decoration:none}
td a:hover{text-decoration:underline}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:7px}
.sr{display:grid;grid-template-columns:72px 1fr;gap:14px;padding:12px 0;border-top:1px solid var(--line)}
.sr:first-child{border-top:0}
.st{position:relative;width:72px;height:56px;border-radius:8px;overflow:hidden;background:var(--track);display:flex;align-items:center;justify-content:center;font-size:24px}
.st img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.sr h4{margin:0 0 4px;font-size:15px;line-height:1.3}
.sr h4 a{color:var(--ink);text-decoration:none}
.sr h4 a:hover{text-decoration:underline}
.sr p{margin:0 0 6px;font-size:13px;color:var(--muted)}
.sm{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12.5px;color:var(--muted)}
.hint{margin:-8px 0 14px;text-align:center;color:var(--muted);font-size:13px}
.kpi .kb{display:block;width:100%;background:none;border:0;padding:0;cursor:pointer;font-family:Anton,Impact,"Arial Narrow",sans-serif;font-size:40px;font-weight:400;letter-spacing:.02em;line-height:1.15;color:var(--mint)}
.kpi .kb:hover,.numbtn:hover{text-decoration:underline}
.numbtn{background:none;border:0;padding:0;font:inherit;font-weight:800;color:var(--mint);cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
text[data-open]{cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.modal{position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.74);display:flex;align-items:flex-start;justify-content:center;padding:4vh 12px;overflow:auto}
.mbox{background:var(--card);border:1px solid var(--line);border-radius:16px;width:100%;max-width:900px;box-shadow:0 12px 40px rgba(0,0,0,.6)}
.mhead{position:sticky;top:0;z-index:1;background:var(--card);display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 18px;border-bottom:1px solid var(--line);border-radius:16px 16px 0 0}
.mhead h2{margin:0;font-size:20px;font-weight:800;color:var(--mint)}
.mclose{font:inherit;font-weight:700;color:var(--dark);background:var(--orange);border:0;border-radius:999px;padding:8px 18px;cursor:pointer;flex:none}
#mBody{padding:6px 18px 18px}
.grp{margin:20px 0 4px;font-size:17px;color:var(--mint)}
.grp span{color:var(--muted);font-weight:600;font-size:14px}
.rd{color:var(--orange);font-weight:700;text-decoration:none}
.rd:hover{text-decoration:underline}
body.lock{overflow:hidden}
@media (max-width:1180px){
 .ov{grid-template-columns:1fr 1fr;grid-template-areas:"g d" "c c" "a a"}
}
@media (max-width:980px){
 .app{grid-template-columns:1fr}
 .side{flex-direction:row;flex-wrap:wrap;align-items:center;padding:12px 14px;gap:10px}
 .logo{width:46px;height:46px;margin:0}
 .logo b{font-size:17px}.logo span{display:none}
 .nav{flex-direction:row;overflow-x:auto;gap:6px;flex:1}
 .nav button{white-space:nowrap}
 .sidefoot{display:none}
 .kpis{grid-template-columns:repeat(auto-fit,minmax(140px,1fr))}
 .stage{grid-template-columns:1fr}
 .filters{order:-1;display:grid;grid-template-columns:repeat(2,1fr);gap:6px 12px}
 .filters label{margin-top:4px}
 .filters button{grid-column:1/-1;margin-top:8px}
}
@media (max-width:640px){
 .ov{grid-template-columns:1fr;grid-template-areas:"g" "d" "c" "a"}
 .kpi b{font-size:26px}.kpi span{font-size:14px}
 .filters{grid-template-columns:1fr;order:0}
}
@media (prefers-reduced-motion:reduce){.seg,.hbt i{transition:none}}
</style>
</head>
<body>
<div class="app">
 <aside class="side">
  <div class="logo"><b>AI</b><span>PULSE</span></div>
  <nav class="nav" aria-label="Dashboard pages">
   <button type="button" class="on" data-page="overview" aria-current="page">Overview</button>
   <button type="button" data-page="topic">Topic Analysis</button>
   <button type="button" data-page="stories">Story List</button>
   <button type="button" data-page="sources">Source Analysis</button>
   <button type="button" data-page="days">Day Analysis</button>
  </nav>
  <div class="sidefoot">Updated<br><span id="upd"></span><br>Refreshes daily at 12 noon India time</div>
 </aside>

 <main class="main">
  <h1 class="title">AI News Dashboard</h1>
  <p class="hint">Click any number to open its stories.</p>
  <div class="kpis">
   <div class="kpi"><button type="button" class="kb" id="k1" data-v="0" data-open="all" title="Click to see these stories">0</button><span>Total Stories</span></div>
   <div class="kpi"><button type="button" class="kb" id="k2" data-v="0" data-open="fresh" title="Click to see these stories">0</button><span>Last 24 Hours</span></div>
   <div class="kpi"><button type="button" class="kb" id="k3" data-v="0" data-open="groups:src" title="Click to see these stories">0</button><span>Sources</span></div>
   <div class="kpi"><button type="button" class="kb" id="k4" data-v="0" data-open="groups:cat" title="Click to see these stories">0</button><span>Topics</span></div>
   <div class="kpi"><button type="button" class="kb" id="k5" data-v="0" data-open="groups:co" title="Click to see these stories">0</button><span>Companies</span></div>
  </div>

  <div class="stage">
   <div class="pages">
    <section id="p-overview" class="ov">
     <div class="card gc gauge">
      <h3>Fresh Stories %</h3>
      <svg viewBox="0 0 240 150" role="img" aria-label="Share of stories published in the last 24 hours">
       <path d="M30 120 A90 90 0 0 1 210 120" fill="none" stroke="#14401d" stroke-width="30"/>
       <path id="garc" d="M30 120 A90 90 0 0 1 210 120" fill="none" stroke="#f28c00" stroke-width="30" style="stroke-dasharray:0 283;transition:stroke-dasharray .9s ease"/>
       <text id="gtxt" class="gtxt" data-open="fresh" tabindex="0" role="button" x="120" y="112" text-anchor="middle">0%</text>
       <text class="axg" x="30" y="143" text-anchor="middle">0%</text>
       <text class="axg" x="210" y="143" text-anchor="middle">100%</text>
      </svg>
     </div>
     <div class="card dc">
      <h3>Stories by Topic</h3>
      <div class="dwrap"><svg id="donut" viewBox="0 0 180 180" role="img" aria-label="Stories by topic"></svg><ul id="legend"></ul></div>
     </div>
     <div class="card cc">
      <h3>Mentions by Company</h3>
      <div id="companies" class="hbl"></div>
     </div>
     <div class="card ac">
      <h3>Total Stories by Source</h3>
      <div id="area" class="chart"></div>
     </div>
    </section>

    <section id="p-topic" class="stack" hidden>
     <div class="card"><h3>Stories by Topic</h3><div id="topicBars" class="hbl"></div></div>
     <div class="card"><h3>Topic Details</h3><div class="tw"><table id="topicTable"></table></div></div>
    </section>

    <section id="p-stories" class="stack" hidden>
     <div class="card"><h3 id="storyTitle">Stories</h3><div id="storyList"></div></div>
    </section>

    <section id="p-sources" class="stack" hidden>
     <div class="card"><h3>Stories by Source</h3><div id="srcBars" class="hbl"></div></div>
     <div class="card"><h3>Source Details</h3><div class="tw"><table id="srcTable"></table></div></div>
    </section>

    <section id="p-days" class="stack" hidden>
     <div class="card"><h3>Stories by Day</h3><div id="dayChart" class="chart"></div></div>
     <div class="card"><h3>Stories by Hour of Day (India time)</h3><div id="hourChart" class="chart"></div></div>
    </section>
   </div>

   <aside class="filters" aria-label="Filters">
    <label for="f-range">Time range</label>
    <select id="f-range"><option value="all">All stories</option><option value="24h">Last 24 hours</option><option value="7d">Last 7 days</option></select>
    <label for="f-src">Source</label>
    <select id="f-src"></select>
    <label for="f-cat">Topic</label>
    <select id="f-cat"></select>
    <label for="f-co">Company</label>
    <select id="f-co"></select>
    <label for="f-q">Search</label>
    <input id="f-q" type="search" placeholder="Type a word">
    <button id="clear" type="button">Clear filters</button>
   </aside>
  </div>
 </main>
</div>

<div id="modal" class="modal" hidden>
 <div class="mbox" role="dialog" aria-modal="true" aria-labelledby="mTitle">
  <div class="mhead"><h2 id="mTitle">Stories</h2><button type="button" id="mClose" class="mclose">Close</button></div>
  <div id="mBody"></div>
 </div>
</div>

<script type="application/json" id="data">__DATA__</script>
<script>
var D=JSON.parse(document.getElementById("data").textContent);
var TC={"Models & Research":"#f28c00","Business & Funding":"#35b34f","Policy & Safety":"#ffdcc0","Chips & Infrastructure":"#ffc247","Products & Apps":"#9be3a8","General":"#7f9a84"};
var TI={"Models & Research":"\uD83E\uDDE0","Business & Funding":"\uD83D\uDCB0","Policy & Safety":"\uD83D\uDEE1\uFE0F","Chips & Infrastructure":"\u26A1","Products & Apps":"\uD83D\uDCF1","General":"\uD83D\uDCF0"};
var MON=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
var NAVY="#f28c00";
var S={page:"overview",range:"all",src:"",cat:"",co:"",q:""};

function $(id){return document.getElementById(id)}
function esc(s){return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;")}
function tc(n){return TC[n]||TC.General}
function ti(n){return TI[n]||TI.General}
function pad(n){return n<10?"0"+n:""+n}
function short(s,n){return s.length>n?s.slice(0,n-1)+"\u2026":s}
function ago(iso){
 var s=(Date.now()-new Date(iso).getTime())/1000;
 if(s<3600)return Math.max(1,Math.round(s/60))+" min ago";
 if(s<86400){var hh=Math.round(s/3600);return hh+(hh===1?" hour ago":" hours ago")}
 var dd=Math.round(s/86400);return dd+(dd===1?" day ago":" days ago");
}
function reduced(){return window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches}
function setNum(el,to){
 var from=parseInt(el.getAttribute("data-v")||"0",10);
 el.setAttribute("data-v",to);
 if(reduced()||from===to){el.textContent=to;return}
 var t0=performance.now();
 (function f(t){
  var p=Math.min(1,(t-t0)/600);
  el.textContent=Math.round(from+(to-from)*(1-Math.pow(1-p,3)));
  if(p<1)requestAnimationFrame(f);
 })(t0);
}
function raf2(fn){requestAnimationFrame(function(){requestAnimationFrame(fn)})}

/* filtering. skip lets a chart ignore its own filter, like a Power BI cross-highlight */
function filt(skip){
 var now=Date.now(),q=S.q.toLowerCase();
 return D.articles.filter(function(a){
  var age=now-new Date(a.t).getTime();
  if(S.range==="24h"&&age>864e5)return false;
  if(S.range==="7d"&&age>6048e5)return false;
  if(skip!=="src"&&S.src&&a.src!==S.src)return false;
  if(skip!=="cat"&&S.cat&&a.cat!==S.cat)return false;
  if(skip!=="co"&&S.co&&a.co.indexOf(S.co)<0)return false;
  if(q&&(a.title+" "+a.sum+" "+a.src).toLowerCase().indexOf(q)<0)return false;
  return true;
 });
}
function tally(list,fn){
 var m={},o=[],k;
 list.forEach(function(a){fn(a).forEach(function(key){m[key]=(m[key]||0)+1})});
 for(k in m)o.push([k,m[k]]);
 o.sort(function(x,y){return y[1]-x[1]||(x[0]<y[0]?-1:1)});
 return o;
}
function niceMax(m){return m<4?4:Math.ceil(m/4)*4}

/* smooth line through points, like the area chart in the reference */
function smooth(pts,top,base){
 var d="M"+pts[0][0]+","+pts[0][1],t=0.18,i;
 function cl(y){return Math.min(base,Math.max(top,y))}
 for(i=0;i<pts.length-1;i++){
  var p0=pts[i-1]||pts[i],p1=pts[i],p2=pts[i+1],p3=pts[i+2]||p2;
  d+=" C"+(p1[0]+(p2[0]-p0[0])*t)+","+cl(p1[1]+(p2[1]-p0[1])*t)+" "+(p2[0]-(p3[0]-p1[0])*t)+","+cl(p2[1]-(p3[1]-p1[1])*t)+" "+p2[0]+","+p2[1];
 }
 return d;
}
function grid(M,W,pl,pr,top,base){
 var g="";
 [0,M/2,M].forEach(function(v){
  var y=base-(v/M)*(base-top);
  g+='<line x1="'+pl+'" x2="'+(W-pr)+'" y1="'+y+'" y2="'+y+'" stroke="#1f5028"/><text class="ax" x="'+(pl-8)+'" y="'+(y+4)+'" text-anchor="end">'+v+'</text>';
 });
 return g;
}

function areaChart(id,rows,sel){
 var box=$(id);
 if(!rows.length){box.innerHTML='<p class="note">No stories match these filters.</p>';return}
 var W=640,H=270,pl=46,pr=26,pt=32,pb=46,base=H-pb,top=pt,mx=0,n=rows.length,pts=[],h="";
 rows.forEach(function(r){if(r[1]>mx)mx=r[1]});
 var M=niceMax(mx);
 rows.forEach(function(r,i){
  var x=n>1?pl+16+(W-pl-pr-32)*i/(n-1):(pl+W-pr)/2;
  pts.push([x,base-(r[1]/M)*(base-top)]);
 });
 h+=grid(M,W,pl,pr,top,base);
 if(n>1){
  var line=smooth(pts,top,base);
  h+='<path d="'+line+' L'+pts[n-1][0]+','+base+' L'+pts[0][0]+','+base+' Z" fill="rgba(242,140,0,.28)"/>';
  h+='<path d="'+line+'" fill="none" stroke="'+NAVY+'" stroke-width="3"/>';
 }
 rows.forEach(function(r,i){
  var x=pts[i][0],y=pts[i][1],dim=sel&&sel!==r[0];
  h+='<g class="pt'+(dim?' dim':'')+'" data-src="'+esc(r[0])+'"><rect x="'+(x-44)+'" y="'+(top-12)+'" width="88" height="'+(base-top+60)+'" fill="transparent"/>'+
   '<circle cx="'+x+'" cy="'+y+'" r="'+(sel===r[0]?7:5)+'" fill="'+NAVY+'" stroke="#0b2c12" stroke-width="2"/>'+
   '<text class="vl" data-open="src:'+esc(r[0])+'" tabindex="0" role="button" x="'+x+'" y="'+(y-12)+'" text-anchor="middle">'+r[1]+'</text>'+
   '<text class="xl" x="'+x+'" y="'+(H-18)+'" text-anchor="middle">'+esc(short(r[0],13))+'</text></g>';
 });
 box.innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Stories by source">'+h+'</svg>';
}

function columns(id,labels,vals,every,ariaLabel,specs){
 var box=$(id),total=0;
 vals.forEach(function(v){total+=v});
 if(!total){box.innerHTML='<p class="note">No stories match these filters.</p>';return}
 var W=640,H=260,pl=40,pr=14,pt=28,pb=40,base=H-pb,top=pt,mx=0,n=vals.length,h="";
 vals.forEach(function(v){if(v>mx)mx=v});
 var M=niceMax(mx),bw=(W-pl-pr)/n,w=bw*0.62;
 h+=grid(M,W,pl,pr,top,base);
 vals.forEach(function(v,i){
  var x=pl+bw*i+(bw-w)/2,bh=(v/M)*(base-top);
  if(v>0)h+='<rect x="'+x+'" y="'+(base-bh)+'" width="'+w+'" height="'+bh+'" rx="3" fill="'+NAVY+'"/><text class="vl" data-open="'+esc(specs[i])+'" tabindex="0" role="button" x="'+(x+w/2)+'" y="'+(base-bh-6)+'" text-anchor="middle">'+v+'</text>';
  if(i%every===0)h+='<text class="xl" x="'+(x+w/2)+'" y="'+(H-16)+'" text-anchor="middle">'+esc(labels[i])+'</text>';
 });
 box.innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(ariaLabel)+'">'+h+'</svg>';
}

function hbars(id,rows,attr,sel,colorFn,empty){
 var box=$(id),max=1;
 if(!rows.length){box.innerHTML='<p class="note">'+empty+'</p>';return}
 rows.forEach(function(r){if(r[1]>max)max=r[1]});
 box.innerHTML=rows.map(function(r){
  var dim=sel&&sel!==r[0];
  return '<div class="hb'+(dim?' dim':'')+'" data-'+attr+'="'+esc(r[0])+'"><span class="hl">'+esc(r[0])+'</span><div class="hbt"><i data-w="'+(r[1]/max*85)+'" style="background:'+colorFn(r[0])+'"></i><button type="button" class="numbtn" data-open="'+attr+':'+esc(r[0])+'">'+r[1]+'</button></div></div>';
 }).join("");
 raf2(function(){
  var bs=box.querySelectorAll("i");
  for(var i=0;i<bs.length;i++)bs[i].style.width=bs[i].getAttribute("data-w")+"%";
 });
}

function renderOverview(){
 var list=filt(),fresh=0,now=Date.now();
 list.forEach(function(a){if(now-new Date(a.t).getTime()<=864e5)fresh++});
 var pct=list.length?fresh/list.length*100:0;
 $("gtxt").textContent=pct.toFixed(1)+"%";
 raf2(function(){$("garc").style.strokeDasharray=(pct/100*282.74)+" 283"});

 var rows=tally(filt("cat"),function(a){return[a.cat]}),tot=0,cum=0,R=62,C=2*Math.PI*R;
 rows.forEach(function(r){tot+=r[1]});
 var h='<circle cx="90" cy="90" r="'+R+'" fill="none" stroke="#14401d" stroke-width="30"/>',lg="";
 rows.forEach(function(r){
  var f=tot?r[1]/tot*C:0,dim=S.cat&&S.cat!==r[0];
  h+='<circle class="seg" data-cat="'+esc(r[0])+'" cx="90" cy="90" r="'+R+'" fill="none" stroke="'+tc(r[0])+'" stroke-width="30" opacity="'+(dim?0.3:1)+'" style="stroke-dasharray:0 '+C+';stroke-dashoffset:'+(-cum)+'" data-d="'+f+' '+(C-f)+'" transform="rotate(-90 90 90)"/>';
  cum+=f;
  lg+='<li data-cat="'+esc(r[0])+'"'+(dim?' class="dim"':'')+'><i style="background:'+tc(r[0])+'"></i><span>'+esc(r[0])+'</span><b><button type="button" class="numbtn" data-open="cat:'+esc(r[0])+'">'+r[1]+' ('+(tot?Math.round(r[1]/tot*1000)/10:0)+'%)</button></b></li>';
 });
 h+='<text class="dtxt" data-open="ignore:cat" tabindex="0" role="button" x="90" y="94" text-anchor="middle">'+tot+'</text><text class="dsub" x="90" y="110" text-anchor="middle">stories</text>';
 $("donut").innerHTML=h;
 $("legend").innerHTML=lg;
 raf2(function(){
  var s=$("donut").querySelectorAll(".seg");
  for(var i=0;i<s.length;i++)s[i].style.strokeDasharray=s[i].getAttribute("data-d");
 });

 hbars("companies",tally(filt("co"),function(a){return a.co}).slice(0,8),"co",S.co,function(){return NAVY},"No company names showed up in these headlines.");
 areaChart("area",tally(filt("src"),function(a){return[a.src]}),S.src);
}

function renderTopic(){
 var rows=tally(filt("cat"),function(a){return[a.cat]}),tot=0,all=filt("cat");
 rows.forEach(function(r){tot+=r[1]});
 hbars("topicBars",rows,"cat",S.cat,tc,"No stories match these filters.");
 var h='<tr><th>Topic</th><th>Stories</th><th>Share</th><th>Top source</th><th>Latest headline</th></tr>';
 rows.forEach(function(r){
  var sub=all.filter(function(a){return a.cat===r[0]}),ts=tally(sub,function(a){return[a.src]})[0];
  h+='<tr data-cat="'+esc(r[0])+'"'+(S.cat===r[0]?' class="sel"':'')+'><td><span class="dot" style="background:'+tc(r[0])+'"></span>'+esc(r[0])+'</td><td><button type="button" class="numbtn" data-open="cat:'+esc(r[0])+'">'+r[1]+'</button></td><td><button type="button" class="numbtn" data-open="cat:'+esc(r[0])+'">'+(tot?Math.round(r[1]/tot*1000)/10:0)+'%</button></td><td>'+esc(ts?ts[0]:"")+'</td><td><a href="'+esc(sub[0].link)+'" target="_blank" rel="noopener">'+esc(sub[0].title)+'</a></td></tr>';
 });
 $("topicTable").innerHTML=rows.length?h:'<tr><td>No stories match these filters.</td></tr>';
}

function fmtWhen(iso){
 try{return new Date(iso).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",hour:"numeric",minute:"2-digit"})}catch(e){return ""}
}
function storyRow(a){
 return '<div class="sr"><a class="st" href="'+esc(a.link)+'" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">'+ti(a.cat)+
  (a.img?'<img src="'+esc(a.img)+'" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">':'')+'</a>'+
  '<div><h4><a href="'+esc(a.link)+'" target="_blank" rel="noopener">'+esc(a.title)+'</a></h4>'+
  (a.sum?'<p>'+esc(a.sum)+'</p>':'')+
  '<div class="sm"><span><span class="dot" style="background:'+tc(a.cat)+'"></span>'+esc(a.cat)+'</span><span>'+esc(a.src)+'</span><span>'+fmtWhen(a.t)+' ('+ago(a.t)+')</span>'+(a.co.length?'<span>'+esc(a.co.join(", "))+'</span>':'')+
  '<a class="rd" href="'+esc(a.link)+'" target="_blank" rel="noopener">Read full story</a></div></div></div>';
}
function renderStories(){
 var list=filt(),max=80;
 $("storyTitle").textContent="Stories ("+list.length+")";
 if(!list.length){$("storyList").innerHTML='<p class="note">No stories match these filters. Try Clear filters.</p>';return}
 var h=list.slice(0,max).map(storyRow).join("");
 if(list.length>max)h+='<p class="note">Showing the newest '+max+' of '+list.length+'. Use the filters to narrow it down.</p>';
 $("storyList").innerHTML=h;
}

function renderSources(){
 var rows=tally(filt("src"),function(a){return[a.src]}),all=filt("src");
 hbars("srcBars",rows,"src",S.src,function(){return NAVY},"No stories match these filters.");
 var h='<tr><th>Source</th><th>Stories</th><th>Top topic</th><th>Latest story</th><th>Last published</th></tr>';
 rows.forEach(function(r){
  var sub=all.filter(function(a){return a.src===r[0]}),tt=tally(sub,function(a){return[a.cat]})[0];
  h+='<tr data-src="'+esc(r[0])+'"'+(S.src===r[0]?' class="sel"':'')+'><td>'+esc(r[0])+'</td><td><button type="button" class="numbtn" data-open="src:'+esc(r[0])+'">'+r[1]+'</button></td><td>'+(tt?'<span class="dot" style="background:'+tc(tt[0])+'"></span>'+esc(tt[0]):'')+'</td><td><a href="'+esc(sub[0].link)+'" target="_blank" rel="noopener">'+esc(sub[0].title)+'</a></td><td>'+ago(sub[0].t)+'</td></tr>';
 });
 $("srcTable").innerHTML=rows.length?h:'<tr><td>No stories match these filters.</td></tr>';
}

function renderDays(){
 var list=filt(),counts={},hours=[],i,labels=[],vals=[],specs=[],latest=null;
 for(i=0;i<24;i++)hours.push(0);
 list.forEach(function(a){
  counts[a.d]=(counts[a.d]||0)+1;
  hours[a.h]=(hours[a.h]||0)+1;
  if(!latest||a.d>latest)latest=a.d;
 });
 if(latest){
  var p=latest.split("-");
  for(i=13;i>=0;i--){
   var dt=new Date(+p[0],+p[1]-1,+p[2]-i),key=dt.getFullYear()+"-"+pad(dt.getMonth()+1)+"-"+pad(dt.getDate());
   labels.push(dt.getDate()+" "+MON[dt.getMonth()]);
   vals.push(counts[key]||0);specs.push("day:"+key);
  }
 }
 columns("dayChart",labels,vals,2,"Stories by day",specs);
 var hl=[];
 var hs=[];for(i=0;i<24;i++){hl.push(String(i));hs.push("hour:"+i)}
 columns("hourChart",hl,hours,3,"Stories by hour of day",hs);
}

function renderKpis(){
 var list=filt(),now=Date.now(),fresh=0;
 list.forEach(function(a){if(now-new Date(a.t).getTime()<=864e5)fresh++});
 setNum($("k1"),list.length);
 setNum($("k2"),fresh);
 setNum($("k3"),tally(list,function(a){return[a.src]}).length);
 setNum($("k4"),tally(list,function(a){return[a.cat]}).length);
 setNum($("k5"),tally(list,function(a){return a.co}).length);
}

var PAGES={overview:renderOverview,topic:renderTopic,stories:renderStories,sources:renderSources,days:renderDays};
function renderAll(){
 $("f-range").value=S.range;$("f-src").value=S.src;$("f-cat").value=S.cat;$("f-co").value=S.co;
 renderKpis();
 PAGES[S.page]();
}
function showPage(p){
 S.page=p;
 Object.keys(PAGES).forEach(function(k){$("p-"+k).hidden=(k!==p)});
 var bs=document.querySelectorAll(".nav button");
 for(var i=0;i<bs.length;i++){
  var on=bs[i].getAttribute("data-page")===p;
  bs[i].className=on?"on":"";
  if(on)bs[i].setAttribute("aria-current","page");else bs[i].removeAttribute("aria-current");
 }
 renderAll();
}

/* number click: open the stories behind it */
var lastOpener=null;
function dayLabel(v){var p=v.split("-");return (+p[2])+" "+MON[+p[1]-1]+" "+p[0]}
function openSpec(spec,opener){
 var i=spec.indexOf(":"),k=i<0?spec:spec.slice(0,i),v=i<0?"":spec.slice(i+1),list,title,groups=null,now=Date.now();
 if(k==="all"){list=filt();title="All stories"}
 else if(k==="fresh"){list=filt().filter(function(a){return now-new Date(a.t).getTime()<=864e5});title="Stories from the last 24 hours"}
 else if(k==="ignore"){list=filt(v);title="Stories in this chart"}
 else if(k==="cat"){list=filt("cat").filter(function(a){return a.cat===v});title=v}
 else if(k==="src"){list=filt("src").filter(function(a){return a.src===v});title="Stories from "+v}
 else if(k==="co"){list=filt("co").filter(function(a){return a.co.indexOf(v)>=0});title="Stories mentioning "+v}
 else if(k==="day"){list=filt().filter(function(a){return a.d===v});title="Stories on "+dayLabel(v)}
 else if(k==="hour"){list=filt().filter(function(a){return String(a.h)===v});title="Stories published between "+pad(+v)+":00 and "+pad(+v)+":59 India time"}
 else if(k==="groups"){list=filt();if(v==="co")list=list.filter(function(a){return a.co.length>0});groups=v;title=v==="src"?"Stories by source":(v==="cat"?"Stories by topic":"Stories by company")}
 else return;
 showModal(title,list,groups,opener);
}
function showModal(title,list,groups,opener){
 lastOpener=opener||null;
 $("mTitle").textContent=title+" ("+list.length+")";
 var h="";
 if(!list.length){h='<p class="note">No stories here right now.</p>'}
 else if(groups){
  var key={src:function(a){return[a.src]},cat:function(a){return[a.cat]},co:function(a){return a.co}}[groups];
  tally(list,key).forEach(function(g){
   h+='<h3 class="grp">'+esc(g[0])+' <span>('+g[1]+')</span></h3>';
   list.forEach(function(a){if(key(a).indexOf(g[0])>=0)h+=storyRow(a)});
  });
 }else{list.forEach(function(a){h+=storyRow(a)})}
 $("mBody").innerHTML=h;
 $("modal").hidden=false;
 $("modal").scrollTop=0;
 document.body.className="lock";
 $("mClose").focus();
}
function closeModal(){
 $("modal").hidden=true;
 document.body.className="";
 if(lastOpener&&document.body.contains(lastOpener)&&lastOpener.focus)lastOpener.focus();
}
$("mClose").addEventListener("click",closeModal);
$("modal").addEventListener("click",function(e){if(e.target===this)closeModal()});
document.addEventListener("keydown",function(e){
 var m=$("modal");
 if(!m.hidden){
  if(e.key==="Escape"){closeModal();return}
  if(e.key==="Tab"){
   var f=m.querySelectorAll("a[href],button");
   if(f.length){
    var first=f[0],last=f[f.length-1];
    if(!m.contains(document.activeElement)||(e.shiftKey&&document.activeElement===first)){e.preventDefault();last.focus()}
    else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
   }
  }
  return;
 }
 var t=e.target;
 if((e.key==="Enter"||e.key===" ")&&t&&t.getAttribute&&t.getAttribute("data-open")&&t.tagName!=="BUTTON"){
  e.preventDefault();openSpec(t.getAttribute("data-open"),t);
 }
});

/* setup */
$("upd").textContent=D.updated;
function fill(id,rows){
 var h='<option value="">All</option>';
 rows.forEach(function(r){h+='<option value="'+esc(r[0])+'">'+esc(r[0])+' ('+r[1]+')</option>'});
 $(id).innerHTML=h;
}
fill("f-src",D.sources);fill("f-cat",D.cats);fill("f-co",D.companies);
var MAP={"f-range":"range","f-src":"src","f-cat":"cat","f-co":"co"};
Object.keys(MAP).forEach(function(id){
 $(id).addEventListener("change",function(){S[MAP[id]]=this.value;renderAll()});
});
$("f-q").addEventListener("input",function(){S.q=this.value;renderAll()});
$("clear").addEventListener("click",function(){
 S.range="all";S.src="";S.cat="";S.co="";S.q="";$("f-q").value="";renderAll();
});
document.querySelector(".nav").addEventListener("click",function(e){
 var b=e.target.closest?e.target.closest("button"):null;
 if(b)showPage(b.getAttribute("data-page"));
});
document.addEventListener("click",function(e){
 var op=e.target.closest?e.target.closest("[data-open]"):null;
 if(op){openSpec(op.getAttribute("data-open"),op);return}
 var el=e.target.closest?e.target.closest("[data-co],[data-cat],[data-src]"):null;
 if(!el)return;
 var keys=["co","cat","src"];
 for(var i=0;i<keys.length;i++){
  var v=el.getAttribute("data-"+keys[i]);
  if(v!==null)S[keys[i]]=(S[keys[i]]===v)?"":v;
 }
 renderAll();
});
showPage("overview");
</script>
</body>
</html>
"""

page = TEMPLATE.replace("__DATA__", blob)

os.makedirs("site", exist_ok=True)
with open("site/index.html", "w", encoding="utf-8") as f:
    f.write(page)

print(f"Dashboard built with {len(articles)} stories from {len(data['sources'])} sources.")
