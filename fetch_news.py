import feedparser
import html
from datetime import datetime, timezone, timedelta

FEEDS = {
    "TechCrunch AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge AI": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "VentureBeat AI": "https://venturebeat.com/category/ai/feed/",
    "MIT Tech Review AI": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
    "OpenAI Blog": "https://openai.com/news/rss.xml",
    "Google AI Blog": "https://blog.google/technology/ai/rss/",
}

IST = timezone(timedelta(hours=5, minutes=30))
now = datetime.now(IST).strftime("%A, %d %B %Y, %I:%M %p IST")

sections = ""
for name, url in FEEDS.items():
    try:
        feed = feedparser.parse(url)
        items = ""
        for entry in feed.entries[:5]:
            title = html.escape(entry.get("title", "No title"))
            link = html.escape(entry.get("link", "#"))
            items += f'<li><a href="{link}" target="_blank">{title}</a></li>'
        if items:
            sections += f'<div class="card"><h2>{name}</h2><ul>{items}</ul></div>'
    except Exception as e:
        print(f"Skipped {name}: {e}")

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Market Live Dashboard</title>
<style>
 body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; background:#0f1115; color:#e8e8ea; margin:0; padding:16px; }}
 h1 {{ margin:0 0 4px; font-size:22px; }}
 .sub {{ color:#8b8f98; font-size:13px; margin-bottom:16px; }}
 .card {{ background:#1a1d24; border-radius:14px; padding:14px 16px; margin-bottom:14px; }}
 .card h2 {{ font-size:15px; margin:0 0 8px; color:#7aa7ff; }}
 ul {{ margin:0; padding-left:18px; }}
 li {{ margin:6px 0; font-size:14px; line-height:1.4; }}
 a {{ color:#e8e8ea; text-decoration:none; }}
 a:hover {{ text-decoration:underline; }}
</style>
</head>
<body>
<h1>AI Market Live Dashboard</h1>
<div class="sub">Updated {now}. Refreshes daily at 12:00 PM IST.</div>
{sections}
</body>
</html>"""

import os
os.makedirs("site", exist_ok=True)
with open("site/index.html", "w", encoding="utf-8") as f:
    f.write(page)
print("Dashboard built.")