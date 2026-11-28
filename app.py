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

JSON_CANDIDATES = (
    "batches.json",
    "data/batches.json",
    "api/batches.json",
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "application/json,text/html,*/*;q=0.8",
}

BLOCKED_PHRASES = (
    "no batches found",
    "no enrolled batches",
    "koi batch nahi mila",
    "enroll nahi kiya",
    "searchinput",
    "load failed",
    "loading",
    "smart learning portal",
    "study bee",
    "learnix with sk",
    "const ",
    "let ",
    "var ",
    "function ",
    "document.",
    "getelementbyid",
    "addeventlistener",
    "localstorage",
)

def sanitize_label(text: str) -> str:
    cleaned = re.sub(r"study\s*bee", "Learnix With Sk", str(text or ""), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", unescape(cleaned)).strip()

def strip_scripts_and_tags(raw_html: str) -> str:
    without_blocks = re.sub(
        r"<(?:script|style|noscript|svg)[^>]*>.*?</(?:script|style|noscript|svg)>",
        " ",
        raw_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    without_tags = re.sub(r"<[^>]+>", " ", without_blocks)
    return re.sub(r"\s+", " ", unescape(without_tags)).strip()

def is_clean_text(txt: str) -> bool:
    low = txt.lower().strip()
    if len(low) < 4:
        return False
    if any(p in low for p in BLOCKED_PHRASES):
        return False
    if "{" in txt and "}" in txt and ";" in txt:
        return False
    return True

def extract_modules_from_entry(entry: dict, title: str):
    modules = []
    for key in ("subjects", "chapters", "lectures", "topics", "syllabus", "modules", "items"):
        val = entry.get(key)
        if isinstance(val, list):
            for m in val:
                if isinstance(m, dict):
                    m_title = sanitize_label(m.get("title") or m.get("name") or "")
                    if m_title and is_clean_text(m_title):
                        modules.append(m_title)
                elif isinstance(m, str):
                    m_clean = sanitize_label(m)
                    if m_clean and is_clean_text(m_clean):
                        modules.append(m_clean)
    if not modules:
        modules = [
            f"{title} — Live & Recorded Lectures",
            f"{title} — Chapter Notes & DPP",
            f"{title} — Practice & Test Series",
        ]
    return modules[:15]

def extract_batches_from_json_payload(payload):
    items = []
    if isinstance(payload, dict):
        for k in ("new", "old", "batches", "data", "items"):
            val = payload.get(k)
            if isinstance(val, list):
                items.extend(val)
    elif isinstance(payload, list):
        items = payload

    parsed = []
    seen = set()
    for idx, entry in enumerate(items):
        if not isinstance(entry, dict):
            continue
        raw_title = (
            entry.get("title")
            or entry.get("name")
            or entry.get("batch_name")
            or entry.get("batchName")
            or ""
        )
        title = sanitize_label(raw_title)
        if not title or title.lower() in seen or not is_clean_text(title):
            continue
        seen.add(title.lower())

        cls_tag = sanitize_label(entry.get("class") or entry.get("tag") or "")
        if cls_tag and cls_tag.lower() not in title.lower():
            display_title = f"{cls_tag} {title}".strip()
        else:
            display_title = title

        mrp_val = entry.get("mrp") or entry.get("original_price") or "₹1999"
        mrp_str = str(mrp_val)
        if not mrp_str.startswith("₹"):
            mrp_str = f"₹{mrp_str}"

        parsed.append({
            "id": str(entry.get("id") or f"batch-{idx}"),
            "title": display_title,
            "badge": "NEW BATCH" if entry.get("isNew") or idx == 0 else "FREE ACCESS",
            "lang": sanitize_label(entry.get("lang") or entry.get("language") or "Hinglish"),
            "mrp": mrp_str,
            "description": sanitize_label(entry.get("description") or entry.get("subtitle") or ""),
            "modules": extract_modules_from_entry(entry, display_title),
        })
    return parsed

def extract_from_html_fallback(html_text: str):
    cleaned_html = re.sub(
        r"<(?:script|style|noscript|svg)[^>]*>.*?</(?:script|style|noscript|svg)>",
        " ",
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    sanitized_html = re.sub(r"study\s*bee", "Learnix With Sk", cleaned_html, flags=re.IGNORECASE)

    batches = []
    seen = set()
    for tag_html in re.findall(r'<(?:h1|h2|h3|h4|strong)[^>]*>(.*?)</(?:h1|h2|h3|h4|strong)>', sanitized_html, flags=re.IGNORECASE | re.DOTALL):
        title = sanitize_label(strip_scripts_and_tags(tag_html))
        if not is_clean_text(title):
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
            "description": "",
            "modules": extract_modules_from_entry({}, title),
        })
        if len(batches) >= 24:
            break

    notes = []
    for p_html in re.findall(r"<p[^>]*>(.*?)</p>", sanitized_html, flags=re.IGNORECASE | re.DOTALL):
        txt = sanitize_label(strip_scripts_and_tags(p_html))
        if len(txt) >= 15 and is_clean_text(txt) and txt not in notes:
            notes.append(txt)
        if len(notes) >= 10:
            break

    return batches, notes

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

    batches = []
    notes = []
    root_url = target_url.rstrip("/") + "/"

    for candidate in JSON_CANDIDATES:
        json_url = urljoin(root_url, candidate)
        try:
            j_resp = requests.get(json_url, headers=HEADERS, timeout=10)
            if j_resp.ok:
                payload = j_resp.json()
                extracted = extract_batches_from_json_payload(payload)
                if extracted:
                    batches = extracted
                    break
        except Exception:
            continue

    try:
        h_resp = requests.get(target_url, headers=HEADERS, timeout=12)
        h_resp.raise_for_status()
        html_batches, html_notes = extract_from_html_fallback(h_resp.text)
        notes = html_notes
        if not batches:
            batches = html_batches
    except requests.RequestException as exc:
        if not batches:
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": platform_key,
                "error": str(exc),
                "batches": [],
                "notes": [],
            }), 502

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": platform_key,
        "count": len(batches),
        "batches": batches,
        "notes": notes,
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
