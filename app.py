import re
from html import unescape
from urllib.parse import urljoin
from flask import Flask, jsonify, request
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
    if len(low) < 3:
        return False
    if any(p in low for p in BLOCKED_PHRASES):
        return False
    if "{" in txt and "}" in txt and ";" in txt:
        return False
    return True

def build_folders_from_entry(entry: dict, title: str):
    folders = []
    for key in ("subjects", "folders", "chapters", "topics", "modules", "sections"):
        val = entry.get(key)
        if isinstance(val, list):
            for idx, item in enumerate(val):
                if isinstance(item, dict):
                    fname = sanitize_label(item.get("title") or item.get("name") or "")
                    if not fname or not is_clean_text(fname):
                        continue
                    folders.append({
                        "id": str(item.get("id") or f"fld-{idx}"),
                        "name": fname,
                        "videos": int(item.get("videos") or item.get("videoCount") or 0),
                        "pdfs": int(item.get("pdfs") or item.get("pdfCount") or item.get("notesCount") or 0),
                        "tests": int(item.get("tests") or item.get("testCount") or 0),
                        "subfolders": int(item.get("folders") or item.get("folderCount") or 0),
                        "items": item.get("lectures") or item.get("items") or item.get("contents") or [],
                    })
                elif isinstance(item, str):
                    fname = sanitize_label(item)
                    if fname and is_clean_text(fname):
                        folders.append({
                            "id": f"fld-{idx}",
                            "name": fname,
                            "videos": 0,
                            "pdfs": 0,
                            "tests": 0,
                            "subfolders": 0,
                            "items": [],
                        })

    if not folders:
        folders = [
            {"id": "fld-0", "name": "Lectures & Concept Classes", "videos": 12, "pdfs": 12, "tests": 0, "subfolders": 1, "items": []},
            {"id": "fld-1", "name": "Notes & DPP Practice", "videos": 0, "pdfs": 18, "tests": 6, "subfolders": 0, "items": []},
            {"id": "fld-2", "name": "Revision & Marathon", "videos": 6, "pdfs": 4, "tests": 3, "subfolders": 1, "items": []},
        ]
    return folders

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
        display_title = f"{cls_tag} {title}".strip() if (cls_tag and cls_tag.lower() not in title.lower()) else title

        mrp_val = entry.get("mrp") or entry.get("original_price") or "₹2999"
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
            "folders": build_folders_from_entry(entry, display_title),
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
            "mrp": "₹2999",
            "description": "",
            "folders": build_folders_from_entry({}, title),
        })
        if len(batches) >= 24:
            break

    return batches

def extract_content_from_html(html_text: str):
    cleaned_html = re.sub(
        r"<(?:script|style|noscript|svg)[^>]*>.*?</(?:script|style|noscript|svg)>",
        " ",
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    sanitized_html = re.sub(r"study\s*bee", "Learnix With Sk", cleaned_html, flags=re.IGNORECASE)

    folders = []
    seen = set()
    for tag_html in re.findall(r'<(?:h2|h3|h4|div|span)[^>]*>(.*?)</(?:h2|h3|h4|div|span)>', sanitized_html, flags=re.IGNORECASE | re.DOTALL):
        txt = sanitize_label(strip_scripts_and_tags(tag_html))
        if not is_clean_text(txt) or len(txt) > 70:
            continue
        low = txt.lower()
        if any(w in low for w in ("video", "pdf", "test", "folder", "overview", "content", "live", "enroll")):
            continue
        if low in seen:
            continue
        seen.add(low)
        idx = len(folders)
        folders.append({
            "id": f"c-fld-{idx}",
            "name": txt,
            "videos": 0,
            "pdfs": 0,
            "tests": 0,
            "subfolders": 0,
            "items": [],
        })
        if len(folders) >= 20:
            break
    return folders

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
    root_url = target_url.rstrip("/") + "/"

    for candidate in JSON_CANDIDATES:
        json_url = urljoin(root_url, candidate)
        try:
            j_resp = requests.get(json_url, headers=HEADERS, timeout=10)
            if j_resp.ok:
                extracted = extract_batches_from_json_payload(j_resp.json())
                if extracted:
                    batches = extracted
                    break
        except Exception:
            continue

    try:
        h_resp = requests.get(target_url, headers=HEADERS, timeout=12)
        h_resp.raise_for_status()
        if not batches:
            batches = extract_from_html_fallback(h_resp.text)
    except requests.RequestException as exc:
        if not batches:
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": platform_key,
                "error": str(exc),
                "batches": [],
            }), 502

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": platform_key,
        "count": len(batches),
        "batches": batches,
    })

@app.get("/api/content/<platform_key>")
def get_batch_content(platform_key):
    target_url = PLATFORM_URLS.get(platform_key)
    if not target_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    subpath = request.args.get("path", "").lstrip("/")
    fetch_url = urljoin(target_url.rstrip("/") + "/", subpath) if subpath else target_url

    try:
        resp = requests.get(fetch_url, headers=HEADERS, timeout=12)
        resp.raise_for_status()
        folders = extract_content_from_html(resp.text)
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "folders": folders,
        })
    except requests.RequestException as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "folders": [],
            "error": str(exc),
        }), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
