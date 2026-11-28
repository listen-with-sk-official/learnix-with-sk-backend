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

BLOCKED_TITLES = {
    "load failed",
    "loading",
    "error",
    "smart learning portal",
    "study bee",
    "learnix with sk",
}

def clean_text(raw_html: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", raw_html)
    return re.sub(r"\s+", " ", unescape(no_tags)).strip()

def sanitize_label(text: str) -> str:
    cleaned = re.sub(r"study\s*bee", "Learnix With Sk", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()

def is_valid_batch_title(title: str) -> bool:
    low = title.lower().strip()
    if len(low) < 4:
        return False
    if any(b in low for b in BLOCKED_TITLES):
        return False
    return True

def extract_resources_from_html(html_text: str, base_url: str):
    sanitized = re.sub(r"study\s*bee", "Learnix With Sk", html_text, flags=re.IGNORECASE)

    raw_titles = re.findall(
        r'<(?:h1|h2|h3|h4)[^>]*>(.*?)</(?:h1|h2|h3|h4)>',
        sanitized,
        flags=re.IGNORECASE | re.DOTALL,
    )

    batches = []
    seen = set()
    for t in raw_titles:
        title = sanitize_label(clean_text(t))
        if not is_valid_batch_title(title):
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)

        idx = len(batches)
        batches.append({
            "id": f"batch-{idx}",
            "title": title,
            "badge": "NEW BATCH" if idx == 0 else "FREE ACCESS",
            "lang": "Hinglish",
            "mrp": "₹1999",
            "summary": f"Available inside Learnix With Sk ({title}). Lectures, notes, and study updates.",
        })
        if len(batches) >= 24:
            break

    # Extract readable text snippets / links / titles for inside Learnix With Sk viewer
    paragraphs = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", sanitized, flags=re.IGNORECASE | re.DOTALL):
        txt = sanitize_label(clean_text(p))
        if len(txt) > 25 and not is_valid_batch_title(txt):
            paragraphs.append(txt)
        if len(paragraphs) >= 12:
            break

    return batches, paragraphs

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
        batches, notes = extract_resources_from_html(resp.text, target_url)
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "count": len(batches),
            "batches": batches,
            "notes": notes,
        })
    except requests.RequestException as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "error": str(exc),
            "batches": [],
            "notes": [],
        }), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
