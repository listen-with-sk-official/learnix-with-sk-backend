import json
import time
from flask import Flask, jsonify, request
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

BATCHES_URL = "https://learntopper.pages.dev/api/nt/batches.json"
COURSE_DETAILS_URL = "https://nt.learn-topper.workers.dev/course/course-details"
ALL_CONTENT_URL = "https://nt.learn-topper.workers.dev/course/all-content"

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://nt.lrnt.ccwu.cc",
    "Referer": "https://nt.lrnt.ccwu.cc/",
    "User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
}

TTL_SECONDS = 300  # 5 minutes cache
batches_cache = {"data": None, "updated_at": 0}
details_cache = {}
content_cache = {}


def post_upstream(url, payload):
    r = requests.post(
        url,
        headers={**HEADERS, "Content-Type": "application/json"},
        json=payload,
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


@app.get("/")
def home():
    return jsonify({"ok": True, "service": "learnix-backend"})


@app.get("/api/batches")
def get_batches():
    now = time.time()
    if batches_cache["data"] is not None and (now - batches_cache["updated_at"]) < TTL_SECONDS:
        return jsonify({"ok": True, "stale": False, "batches": batches_cache["data"]})

    try:
        r = requests.get(BATCHES_URL, headers=HEADERS, timeout=10)
        r.raise_for_status()
        raw = r.json()
        batches = raw.get("new", raw)
        batches_cache["data"] = batches
        batches_cache["updated_at"] = now
        return jsonify({"ok": True, "stale": False, "batches": batches})
    except Exception as exc:
        if batches_cache["data"] is not None:
            return jsonify({"ok": True, "stale": True, "batches": batches_cache["data"]})
        return jsonify({"ok": True, "stale": True, "batches": [], "warning": str(exc)})


@app.post("/api/course-details")
def get_course_details():
    body = request.get_json(silent=True) or {}
    course_id = str(body.get("course_id") or body.get("courseId") or "").strip()
    parent_id = str(body.get("parent_id") or body.get("parentId") or "0").strip()

    if not course_id:
        return jsonify({"ok": False, "error": "course_id is required"}), 400

    key = f"{course_id}_{parent_id}"
    now = time.time()
    cached = details_cache.get(key)
    if cached and (now - cached["updated_at"]) < TTL_SECONDS:
        return jsonify({"ok": True, "stale": False, "details": cached["data"]})

    try:
        data = post_upstream(COURSE_DETAILS_URL, {"course_id": course_id, "parent_id": parent_id})
        details_cache[key] = {"data": data, "updated_at": now}
        return jsonify({"ok": True, "stale": False, "details": data})
    except Exception as exc:
        if cached:
            return jsonify({"ok": True, "stale": True, "details": cached["data"]})
        return jsonify({"ok": True, "stale": True, "details": None, "warning": str(exc)})


@app.post("/api/all-content")
def get_all_content():
    body = request.get_json(silent=True) or {}
    payload = {
        "course_id": str(body.get("course_id") or "264"),
        "folder_id": str(body.get("folder_id") or "0"),
        "is_free": str(body.get("is_free") or ""),
        "keyword": str(body.get("keyword") or ""),
        "limit": str(body.get("limit") or "100"),
        "page": str(body.get("page") or "1"),
        "parent_course_id": str(body.get("parent_course_id") or "0"),
        "tab_id": str(body.get("tab_id") or "275"),
        "tab_type": str(body.get("tab_type") or "content"),
    }

    key = json.dumps(payload, sort_keys=True)
    now = time.time()
    cached = content_cache.get(key)
    if cached and (now - cached["updated_at"]) < TTL_SECONDS:
        return jsonify({"ok": True, "stale": False, "content": cached["data"]})

    try:
        data = post_upstream(ALL_CONTENT_URL, payload)
        content_cache[key] = {"data": data, "updated_at": now}
        return jsonify({"ok": True, "stale": False, "content": data})
    except Exception as exc:
        if cached:
            return jsonify({"ok": True, "stale": True, "content": cached["data"]})
        return jsonify({"ok": True, "stale": True, "content": None, "warning": str(exc)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
