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

def make_headers(base_url: str):
    root = base_url.rstrip("/") + "/"
    return {
        "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": root,
        "Origin": base_url.rstrip("/"),
    }

def clean_txt(val) -> str:
    s = re.sub(r"<[^>]+>", " ", str(val or ""))
    s = re.sub(r"study\s*bee", "Learnix With Sk", unescape(s), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip()

def sanitize_json_tree(obj):
    if isinstance(obj, str):
        return re.sub(r"study\s*bee", "Learnix With Sk", obj, flags=re.IGNORECASE)
    if isinstance(obj, list):
        return [sanitize_json_tree(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_json_tree(v) for k, v in obj.items()}
    return obj

@app.get("/")
def home():
    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "status": "Live API proxy running",
        "routes": {
            "batches": "/api/batches/<platform_key>",
            "course_content": "/api/course/<platform_key>/<course_id>",
            "raw_api_proxy": "/api/proxy/<platform_key>?action=content&course_id=179",
        },
    })

@app.get("/api/batches/<platform_key>")
def get_batches(platform_key):
    base_url = PLATFORM_SOURCES.get(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    json_url = urljoin(root, "batches.json")

    try:
        r = requests.get(json_url, headers=make_headers(base_url), timeout=12)
        r.raise_for_status()
        payload = r.json()

        raw_list = []
        if isinstance(payload, dict):
            for section in ("new", "old", "batches", "data"):
                arr = payload.get(section)
                if isinstance(arr, list):
                    for item in arr:
                        if isinstance(item, dict):
                            item_copy = dict(item)
                            item_copy["_section"] = section
                            raw_list.append(item_copy)
        elif isinstance(payload, list):
            raw_list = [x for x in payload if isinstance(x, dict)]

        batches = []
        for idx, item in enumerate(raw_list):
            course_id = str(
                item.get("course_id")
                or item.get("courseId")
                or item.get("id")
                or idx
            )
            title = clean_txt(item.get("title") or item.get("name") or f"Batch {idx + 1}")
            batches.append({
                "course_id": course_id,
                "title": title,
                "is_new": item.get("_section") == "new" or bool(item.get("isNew")),
                "lang": clean_txt(item.get("lang") or item.get("language") or "Hinglish"),
                "mrp": str(item.get("mrp") or item.get("original_price") or "2999"),
                "price": "FREE",
                "image": str(item.get("image") or item.get("thumbnail") or item.get("banner") or ""),
                "raw": sanitize_json_tree(item),
            })

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "count": len(batches),
            "batches": batches,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "error": str(exc),
            "batches": [],
        }), 502

@app.get("/api/course/<platform_key>/<course_id>")
def get_course_detail(platform_key, course_id):
    base_url = PLATFORM_SOURCES.get(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    hdrs = make_headers(base_url)

    overview_data = None
    content_data = None

    try:
        ov_resp = requests.get(
            api_url,
            params={"action": "overview", "course_id": course_id},
            headers=hdrs,
            timeout=12,
        )
        if ov_resp.ok:
            overview_data = sanitize_json_tree(ov_resp.json())
    except Exception as e:
        overview_data = {"error": str(e)}

    try:
        ct_params = {"action": "content", "course_id": course_id}
        for k, v in request.args.items():
            if k not in ("action", "course_id"):
                ct_params[k] = v

        ct_resp = requests.get(
            api_url,
            params=ct_params,
            headers=hdrs,
            timeout=12,
        )
        if ct_resp.ok:
            content_data = sanitize_json_tree(ct_resp.json())
    except Exception as e:
        content_data = {"error": str(e)}

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": platform_key,
        "course_id": course_id,
        "overview": overview_data,
        "content": content_data,
    })

@app.get("/api/proxy/<platform_key>")
def proxy_api_php(platform_key):
    base_url = PLATFORM_SOURCES.get(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    params = dict(request.args)

    try:
        resp = requests.get(api_url, params=params, headers=make_headers(base_url), timeout=12)
        resp.raise_for_status()
        try:
            return jsonify({
                "ok": True,
                "brand": "Learnix With Sk",
                "data": sanitize_json_tree(resp.json()),
            })
        except ValueError:
            return jsonify({
                "ok": True,
                "brand": "Learnix With Sk",
                "raw_text": clean_txt(resp.text[:4000]),
            })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": str(exc),
        }), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
