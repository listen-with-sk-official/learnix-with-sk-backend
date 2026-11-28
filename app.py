import re
from html import unescape
from urllib.parse import urljoin
from flask import Flask, jsonify, request
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

PLATFORM_SOURCES = {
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
    "Accept": "application/json,text/html,*/*;q=0.8",
}

BLOCKED = (
    "no batches found",
    "no enrolled batches",
    "koi batch nahi mila",
    "enroll nahi kiya",
    "load failed",
    "study bee",
    "learnix with sk",
    "const ",
    "function ",
    "searchinput",
)

def clean_txt(v) -> str:
    s = re.sub(r"<[^>]+>", " ", str(v or ""))
    s = re.sub(r"study\s*bee", "Learnix With Sk", unescape(s), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip()

def is_valid_item(t: str) -> bool:
    low = t.lower().strip()
    if len(low) < 3 or len(low) > 140:
        return False
    return not any(b in low for b in BLOCKED)

def discover_json_endpoints(html_text: str, base_url: str):
    found = []
    seen = set()

    # Common relative JSON/API paths
    for rel in ("batches.json", "data.json", "courses.json", "api/batches.json"):
        u = urljoin(base_url.rstrip("/") + "/", rel)
        if u not in seen:
            seen.add(u)
            found.append(u)

    # Any .json or /api/ string inside HTML/scripts
    for m in re.findall(r'["\']((?:https?://|/)[^"\']*(?:\.json|/api/)[^"\']*)["\']', html_text, flags=re.IGNORECASE):
        u = urljoin(base_url.rstrip("/") + "/", unescape(m))
        if u not in seen and len(u) < 250:
            seen.add(u)
            found.append(u)

    return found[:12]

def extract_records_from_json(obj, depth=0):
    records = []
    if depth > 5 or obj is None:
        return records

    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                title = clean_txt(
                    item.get("title")
                    or item.get("name")
                    or item.get("topic")
                    or item.get("chapter")
                    or item.get("subject")
                    or ""
                )
                url = str(
                    item.get("url")
                    or item.get("link")
                    or item.get("video_url")
                    or item.get("videoUrl")
                    or item.get("pdf_url")
                    or item.get("pdfUrl")
                    or item.get("stream_url")
                    or ""
                ).strip()

                child_records = []
                for k, v in item.items():
                    if isinstance(v, (list, dict)) and k not in ("style", "meta"):
                        child_records.extend(extract_records_from_json(v, depth + 1))

                if is_valid_item(title):
                    records.append({
                        "title": title,
                        "url": url,
                        "children": child_records,
                    })
                else:
                    records.extend(child_records)
            else:
                records.extend(extract_records_from_json(item, depth + 1))
    elif isinstance(obj, dict):
        for _, v in obj.items():
            if isinstance(v, (list, dict)):
                records.extend(extract_records_from_json(v, depth + 1))

    return records

@app.get("/")
def home():
    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "status": "Auto-fetch backend running",
    })

@app.get("/api/auto/<platform_key>")
@app.get("/api/batches/<platform_key>")
def auto_fetch(platform_key):
    base_url = PLATFORM_SOURCES.get(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    html_text = ""
    try:
        r = requests.get(base_url, headers=HEADERS, timeout=12)
        if r.ok:
            html_text = r.text
    except Exception:
        pass

    endpoints = discover_json_endpoints(html_text, base_url)
    all_records = []
    working_endpoints = []

    for ep in endpoints:
        try:
            jr = requests.get(ep, headers=HEADERS, timeout=10)
            if jr.ok and "application/json" in jr.headers.get("Content-Type", "").lower() or jr.text.lstrip().startswith(("{", "[")):
                parsed = jr.json()
                recs = extract_records_from_json(parsed)
                if recs:
                    working_endpoints.append(ep)
                    all_records.extend(recs)
        except Exception:
            continue

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": platform_key,
        "checked_endpoints": endpoints,
        "working_endpoints": working_endpoints,
        "count": len(all_records),
        "records": all_records[:100],
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
