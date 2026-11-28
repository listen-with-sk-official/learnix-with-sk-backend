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


def make_headers(base_url: str, course_id: str = ""):
    root = base_url.rstrip("/") + "/"
    ref = f"{root}content.html?course_id={course_id}" if course_id else root
    return {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
            "Chrome/120.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": ref,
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


def get_base_url(platform_key: str):
    return PLATFORM_SOURCES.get(platform_key)


@app.get("/")
def home():
    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "status": "Backend running",
        "routes": {
            "batches": "/api/batches/<platform_key>",
            "course": "/api/course/<platform_key>/<course_id>?tab_id=118&folder_id=0&page=1&limit=100",
            "media": "/api/media/<platform_key>?course_id=<id>&content_id=<id>",
            "test_instructions": "/api/test/<platform_key>/instructions?test_id=<id>&attempt_mode=practice",
            "test_data": "/api/test/<platform_key>/data?test_id=<id>&attempt_mode=practice",
            "test_submit": "POST /api/test/<platform_key>/submit",
            "test_result": "/api/test/<platform_key>/result?test_id=<id>",
            "test_solution": "/api/test/<platform_key>/solution?test_id=<id>",
        },
    })


@app.get("/api/batches/<platform_key>")
def get_batches(platform_key):
    base_url = get_base_url(platform_key)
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
    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    hdrs = make_headers(base_url, course_id)

    tab_id = request.args.get("tab_id", "118")
    folder_id = request.args.get("folder_id", "0")
    page = request.args.get("page", "1")
    limit = request.args.get("limit", "100")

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
        ct_params = {
            "action": "content",
            "course_id": course_id,
            "tab_id": tab_id,
            "folder_id": folder_id,
            "page": page,
            "limit": limit,
        }
        for k, v in request.args.items():
            if k not in ct_params:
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
        "params": {
            "tab_id": tab_id,
            "folder_id": folder_id,
            "page": page,
            "limit": limit,
        },
        "overview": overview_data,
        "content": content_data,
    })


@app.get("/api/media/<platform_key>")
def get_media_details(platform_key):
    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    course_id = request.args.get("course_id", "")
    content_id = request.args.get("content_id", "")
    if not course_id or not content_id:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": "course_id and content_id are required",
        }), 400

    root = base_url.rstrip("/") + "/"
    mj_url = urljoin(root, "mj.php")

    try:
        resp = requests.get(
            mj_url,
            params={"content_id": content_id, "course_id": course_id},
            headers=make_headers(base_url, course_id),
            timeout=12,
        )
        resp.raise_for_status()
        payload = sanitize_json_tree(resp.json())
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "course_id": course_id,
            "content_id": content_id,
            "media": payload,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": str(exc),
        }), 502


@app.get("/api/test/<platform_key>/<action_name>")
def proxy_test_get(platform_key, action_name):
    allowed_actions = {
        "instructions": "test_instructions",
        "data": "test_data",
        "result": "test_result",
        "solution": "test_solution",
    }
    api_action = allowed_actions.get(action_name)
    if not api_action:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Invalid test action"}), 400

    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    course_id = request.args.get("course_id", "")

    params = {"action": api_action}
    for k, v in request.args.items():
        params[k] = v

    try:
        resp = requests.get(
            api_url,
            params=params,
            headers=make_headers(base_url, course_id),
            timeout=15,
        )
        resp.raise_for_status()
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "action": api_action,
            "result": sanitize_json_tree(resp.json()),
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": str(exc),
        }), 502


@app.post("/api/test/<platform_key>/submit")
def proxy_test_submit(platform_key):
    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    body = request.get_json(silent=True) or {}
    course_id = str(body.get("course_id") or "")

    try:
        resp = requests.post(
            api_url,
            params={"action": "test_submit"},
            json=body,
            headers=make_headers(base_url, course_id),
            timeout=15,
        )
        resp.raise_for_status()
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "action": "test_submit",
            "result": sanitize_json_tree(resp.json()),
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": str(exc),
        }), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
