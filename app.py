import os
import re
from html import unescape
from urllib.parse import urljoin
from flask import Flask, jsonify, request
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

ADMIN_KEY = os.environ.get("LEARNIX_ADMIN_KEY", "sk-learnix-2026")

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

# Tumhare apne Learnix With Sk control batches (no login, no shortener)
CUSTOM_BATCHES = {
    "next-topper": [
        {
            "id": "nt-abhay-2027",
            "title": "Class 10th Abhay Batch 2027",
            "tag": "Hinglish",
            "badge": "FREE",
            "lessons": [
                {"title": "Science — Chemical Reactions & Equations Notes", "type": "Notes", "url": ""},
                {"title": "Maths — Polynomials Concept & Practice", "type": "Lecture", "url": ""},
                {"title": "SST — Rise of Nationalism in Europe Summary", "type": "Notes", "url": ""},
            ],
        },
        {
            "id": "nt-aarambh-2027",
            "title": "Class 9th Aarambh 2.0 Batch",
            "tag": "Hinglish",
            "badge": "FREE",
            "lessons": [
                {"title": "Civics — Working of Institutions Revision", "type": "Notes", "url": ""},
                {"title": "History — Forest Society and Colonialism", "type": "Notes", "url": ""},
                {"title": "Biology — Reproduction: Continuity of Life", "type": "Notes", "url": ""},
            ],
        },
    ],
    "pw": [
        {
            "id": "pw-udaan-2027",
            "title": "Udaan 2027 Free Study Pack",
            "tag": "Hinglish",
            "badge": "FREE",
            "lessons": [
                {"title": "Physics — Light Reflection & Refraction DPP", "type": "DPP", "url": ""},
                {"title": "Chemistry — Acids, Bases & Salts Guide", "type": "Notes", "url": ""},
            ],
        }
    ],
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "application/json,text/html,*/*;q=0.8",
}

BLOCKED_WORDS = (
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

def clean_str(val) -> str:
    txt = re.sub(r"<[^>]+>", " ", str(val or ""))
    txt = re.sub(r"study\s*bee", "Learnix With Sk", unescape(txt), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", txt).strip()

def is_clean_batch_title(title: str) -> bool:
    low = title.lower().strip()
    if len(low) < 4 or len(low) > 90:
        return False
    if any(w in low for w in BLOCKED_WORDS):
        return False
    return True

def fetch_external_titles(platform_key: str):
    base_url = PLATFORM_SOURCES.get(platform_key)
    if not base_url:
        return []
    titles = []
    seen = set()

    # Try batches.json first
    try:
        j_url = urljoin(base_url.rstrip("/") + "/", "batches.json")
        r = requests.get(j_url, headers=HEADERS, timeout=8)
        if r.ok:
            data = r.json()
            raw_list = []
            if isinstance(data, dict):
                for k in ("new", "old", "batches", "data"):
                    if isinstance(data.get(k), list):
                        raw_list.extend(data[k])
            elif isinstance(data, list):
                raw_list = data

            for item in raw_list:
                if isinstance(item, dict):
                    t = clean_str(item.get("title") or item.get("name") or "")
                    if is_clean_batch_title(t) and t.lower() not in seen:
                        seen.add(t.lower())
                        titles.append(t)
    except Exception:
        pass

    return titles[:20]

@app.get("/")
def home():
    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "access": "open-no-login",
        "status": "Control backend running",
    })

@app.get("/api/batches/<platform_key>")
def get_batches(platform_key):
    if platform_key not in PLATFORM_SOURCES:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    batches = list(CUSTOM_BATCHES.get(platform_key, []))
    existing_titles = {b["title"].lower() for b in batches}

    ext_titles = fetch_external_titles(platform_key)
    for idx, t in enumerate(ext_titles):
        if t.lower() not in existing_titles:
            existing_titles.add(t.lower())
            batches.append({
                "id": f"{platform_key}-ext-{idx}",
                "title": t,
                "tag": "Hinglish",
                "badge": "FREE",
                "lessons": [
                    {"title": f"{t} — Study Notes & Summary", "type": "Notes", "url": ""},
                    {"title": f"{t} — Practice Questions", "type": "Practice", "url": ""},
                ],
            })

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": platform_key,
        "count": len(batches),
        "batches": batches,
    })

@app.post("/api/admin/batch/<platform_key>")
def add_custom_batch(platform_key):
    auth = request.headers.get("X-Admin-Key", "")
    if auth != ADMIN_KEY:
        return jsonify({"ok": False, "error": "Unauthorized"}), 401
    if platform_key not in PLATFORM_SOURCES:
        return jsonify({"ok": False, "error": "Unknown platform"}), 404

    payload = request.get_json(silent=True) or {}
    title = clean_str(payload.get("title") or "")
    if not title:
        return jsonify({"ok": False, "error": "Batch title required"}), 400

    new_batch = {
        "id": clean_str(payload.get("id") or f"{platform_key}-{len(CUSTOM_BATCHES.get(platform_key, [])) + 1}"),
        "title": title,
        "tag": clean_str(payload.get("tag") or "Hinglish"),
        "badge": "FREE",
        "lessons": payload.get("lessons") if isinstance(payload.get("lessons"), list) else [],
    }
    CUSTOM_BATCHES.setdefault(platform_key, []).insert(0, new_batch)
    return jsonify({"ok": True, "brand": "Learnix With Sk", "batch": new_batch}), 201

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
