import re
from html import unescape
from urllib.parse import urljoin
from flask import Flask, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

PLATFORM_URLS = {
    "next-topper": "https://nt.studybeepro.site",
    "vidyagram": "https://studybeepro.site/vidyagram",
    "mission-jeet": "https://missionjeet.studybeepro.site",
    "sf": "https://sf.studybeepro.site",
    "yes-officer": "https://studybeepro.site/yesoff",
    "bee-books": "https://books.studybeepro.site",
    "futurekul": "https://studybeepro.site/futurekul/",
    "master-sahab": "https://studybeepro.site/mastersahab",
    "unc-offline": "https://studybeepro.site/of-unc",
    "unc": "https://unc-bee.pages.dev/",
    "rwa": "https://studybeepro.site/rwax",
    "selection-bee": "https://selectionway.studybeepro.site",
    "vibrant": "https://studybeepro.site/vibrante",
    "pw": "https://physicswallah.studybeepro.in",
    "sachin-academy": "https://studybeepro.site/sachinacademy",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

def clean_text(raw_html: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", raw_html)
    return re.sub(r"\s+", " ", unescape(no_tags)).strip()

def strip_source_branding(text: str) -> str:
    cleaned = re.sub(r"study\s*bee", "Learnix With Sk", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()

def extract_batches_from_html(html_text: str, base_url: str):
    sanitized = re.sub(r"study\s*bee", "Learnix With Sk", html_text, flags=re.IGNORECASE)

    imgs = [
        urljoin(base_url, unescape(m))
        for m in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', sanitized, flags=re.IGNORECASE)
    ]

    raw_titles = re.findall(
        r'<(?:h1|h2|h3|h4)[^>]*>(.*?)</(?:h1|h2|h3|h4)>',
        sanitized,
        flags=re.IGNORECASE | re.DOTALL,
    )
    titles = []
    for t in raw_titles:
        txt = strip_source_branding(clean_text(t))
        if len(txt) > 2 and "smart learning portal" not in txt.lower():
            titles.append(txt)

    links = []
    for href in re.findall(r'<a[^>]+href=["\']([^"\']+)["\']', sanitized, flags=re.IGNORECASE):
        full = urljoin(base_url, unescape(href))
        if full.startswith("http") and "t.me" not in full:
            links.append(full)

    batches = []
    for idx, title in enumerate(titles[:30]):
        batches.append({
            "id": f"batch-{idx}",
            "title": title,
            "badge": "NEW BATCH" if idx == 0 else "FREE ACCESS",
            "lang": "Hinglish",
            "mrp": "₹1999",
            "image": imgs[idx] if idx < len(imgs) else "",
            "url": links[idx] if idx < len(links) else base_url,
        })
    return batches

@app.get("/")
def home():
    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "status": "Backend running",
    })

@app.get("/api/batches/<platform_key>")
def get_batches(platform_key):
    target_url = PLATFORM_URLS.get(platform_key)
    if not target_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    try:
        resp = requests.get(target_url, headers=HEADERS, timeout=12)
        resp.raise_for_status()
        batches = extract_batches_from_html(resp.text, target_url)
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "count": len(batches),
            "batches": batches,
        })
    except requests.RequestException as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "error": str(exc),
            "batches": [],
        }), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
