import json
import re
import time
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

BATCHES_URL = "https://learntopper.pages.dev/api/nt/batches.json"
COURSE_DETAILS_URL = "https://nt.learn-topper.workers.dev/course/course-details"
ALL_CONTENT_URL = "https://nt.learn-topper.workers.dev/course/all-content"
GET_URL_ENDPOINT = "https://nt.learn-topper.workers.dev/get-url"
CONTENT_DETAILS_ENDPOINT = "https://nt.learn-topper.workers.dev/content-details"
LIVE_UPSTREAM_URL = "https://nt.studybeepro.site/live.php"

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://nt.lrnt.ccwu.cc",
    "Referer": "https://nt.lrnt.ccwu.cc/",
    "User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
}

TTL_SECONDS = 300
batches_cache = {"data": None, "updated_at": 0}
details_cache = {}
content_cache = {}


def post_upstream(url, payload):
    r = requests.post(
        url,
        headers={**HEADERS, "Content-Type": "application/json"},
        json=payload,
        timeout=14,
    )
    r.raise_for_status()
    return r.json()


def sanitize_filename(name, ext=".pdf"):
    clean = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "LERNIX_Document")).strip(" ._")
    if not clean:
        clean = "LERNIX_Document"
    if not clean.lower().endswith(ext):
        clean += ext
    return clean


def fetch_course_details_cached(course_id, parent_id="0"):
    key = f"{course_id}_{parent_id}"
    now = time.time()
    cached = details_cache.get(key)
    if cached and (now - cached["updated_at"]) < TTL_SECONDS:
        return cached["data"], False
    data = post_upstream(COURSE_DETAILS_URL, {"course_id": str(course_id), "parent_id": str(parent_id)})
    details_cache[key] = {"data": data, "updated_at": now}
    return data, False


def extract_content_tab_id(details_json):
    """Find dynamic content tab_id from course-details response if present."""
    if not isinstance(details_json, dict):
        return None
    sections = details_json.get("data")
    if not isinstance(sections, list):
        return None

    # 1. Check top-level tab objects
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        sec_type = str(sec.get("type") or "").lower()
        sec_title = str(sec.get("title") or "").lower()
        if sec_type == "content" or "content" in sec_title:
            tid = sec.get("id") or sec.get("tab_id")
            if tid:
                return str(tid)

    # 2. Recursive scan for tab_id / content tab in nested blocks
    raw_str = json.dumps(sections)
    m = re.search(r'"tab_id"\s*:\s*"?(\d+)"?', raw_str)
    if m:
        return m.group(1)
    return None


@app.get("/")
def home():
    return jsonify({"ok": True, "service": "lernix-with-sk-backend"})


@app.get("/api/batches")
def get_batches():
    now = time.time()
    if batches_cache["data"] is not None and (now - batches_cache["updated_at"]) < TTL_SECONDS:
        return jsonify({"ok": True, "stale": False, "batches": batches_cache["data"]})

    try:
        r = requests.get(BATCHES_URL, headers=HEADERS, timeout=14)
        r.raise_for_status()
        raw = r.json()

        merged = []
        seen_ids = set()
        if isinstance(raw, list):
            sources = [raw]
        elif isinstance(raw, dict):
            sources = [v for v in raw.values() if isinstance(v, list)]
        else:
            sources = []

        for group in sources:
            for item in group:
                if not isinstance(item, dict):
                    continue
                bid = item.get("id")
                if bid is not None and bid in seen_ids:
                    continue
                if bid is not None:
                    seen_ids.add(bid)
                merged.append(item)

        batches_cache["data"] = merged
        batches_cache["updated_at"] = now
        return jsonify({"ok": True, "stale": False, "batches": merged})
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

    try:
        data, _ = fetch_course_details_cached(course_id, parent_id)
        detected_tab = extract_content_tab_id(data)
        return jsonify({"ok": True, "stale": False, "details": data, "content_tab_id": detected_tab})
    except Exception as exc:
        cached = details_cache.get(f"{course_id}_{parent_id}")
        if cached:
            return jsonify({"ok": True, "stale": True, "details": cached["data"]})
        return jsonify({"ok": True, "stale": True, "details": None, "warning": str(exc)})


@app.post("/api/all-content")
def get_all_content():
    body = request.get_json(silent=True) or {}
    course_id = str(body.get("course_id") or "").strip()
    folder_id = str(body.get("folder_id") or "0").strip()
    requested_tab_id = str(body.get("tab_id") or "").strip()
    parent_course_id = str(body.get("parent_course_id") or "0").strip()

    if not course_id:
        return jsonify({"ok": False, "error": "course_id is required"}), 400

    # Build candidate tab_ids dynamically so EVERY batch works (e.g. 118, 275, detected, empty)
    candidate_tabs = []
    if requested_tab_id and requested_tab_id != "auto":
        candidate_tabs.append(requested_tab_id)

    try:
        details_data, _ = fetch_course_details_cached(course_id, "0")
        detected = extract_content_tab_id(details_data)
        if detected and detected not in candidate_tabs:
            candidate_tabs.append(detected)
    except Exception:
        pass

    for fallback_tid in ["118", "275", ""]:
        if fallback_tid not in candidate_tabs:
            candidate_tabs.append(fallback_tid)

    last_data = None
    for tid in candidate_tabs:
        payload = {
            "course_id": course_id,
            "folder_id": folder_id,
            "is_free": str(body.get("is_free") or ""),
            "keyword": str(body.get("keyword") or ""),
            "limit": str(body.get("limit") or "100"),
            "page": str(body.get("page") or "1"),
            "parent_course_id": parent_course_id,
            "tab_id": tid,
            "tab_type": str(body.get("tab_type") or "content"),
        }

        key = json.dumps(payload, sort_keys=True)
        now = time.time()
        cached = content_cache.get(key)
        if cached and (now - cached["updated_at"]) < TTL_SECONDS:
            items = (cached["data"] or {}).get("data")
            if isinstance(items, list) and len(items) > 0:
                return jsonify({"ok": True, "stale": False, "tab_id_used": tid, "content": cached["data"]})
            last_data = cached["data"]
            continue

        try:
            data = post_upstream(ALL_CONTENT_URL, payload)
            last_data = data
            items = data.get("data") if isinstance(data, dict) else None
            if isinstance(items, list) and len(items) > 0:
                content_cache[key] = {"data": data, "updated_at": now}
                return jsonify({"ok": True, "stale": False, "tab_id_used": tid, "content": data})
        except Exception:
            continue

    return jsonify({"ok": True, "stale": False, "content": last_data or {"success": True, "data": []}})


@app.get("/api/get-url")
def get_stream_url():
    vdcid = str(request.args.get("vdcid") or "").strip()
    if not vdcid:
        return jsonify({"ok": False, "error": "vdcid is required"}), 400

    try:
        r = requests.get(
            GET_URL_ENDPOINT,
            params={"vdcid": vdcid},
            headers=HEADERS,
            timeout=14,
        )
        r.raise_for_status()
        data = r.json()
        stream_url = (
            data.get("url")
            or data.get("directUrl")
            or (((data.get("raw") or {}).get("data") or {}).get("link") or {}).get("file_url")
            or ""
        )
        return jsonify({
            "ok": True,
            "stream_url": stream_url,
            "type": data.get("type") or "hls",
            "raw_data": data,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.get("/api/content-details")
def get_content_details():
    content_id = str(request.args.get("content_id") or "").strip()
    course_id = str(request.args.get("course_id") or "").strip()
    if not content_id or not course_id:
        return jsonify({"ok": False, "error": "content_id and course_id are required"}), 400

    try:
        r = requests.get(
            CONTENT_DETAILS_ENDPOINT,
            params={"content_id": content_id, "course_id": course_id},
            headers=HEADERS,
            timeout=14,
        )
        r.raise_for_status()
        data = r.json()
        dec = data.get("decrypted_data") or {}
        file_url = data.get("direct_link") or dec.get("file_url") or ""
        return jsonify({
            "ok": True,
            "title": dec.get("title") or "",
            "file_url": file_url,
            "vdc_id": dec.get("vdc_id") or "",
            "doubt_pdf": dec.get("doubt_pdf") or "",
            "duration": dec.get("duration") or "0",
            "thumbnail": dec.get("thumbnail") or "",
            "raw_data": data,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.get("/api/live")
def get_live_classes():
    course_id = str(request.args.get("course_id") or "").strip()
    if not course_id:
        return jsonify({"ok": False, "error": "course_id is required"}), 400

    try:
        r = requests.get(
            LIVE_UPSTREAM_URL,
            params={"course_id": course_id},
            headers={
                "Accept": "application/json, text/plain, */*",
                "User-Agent": HEADERS["User-Agent"],
            },
            timeout=14,
        )
        r.raise_for_status()
        data = r.json()
        items = data.get("data") if isinstance(data, dict) else []
        return jsonify({"ok": True, "data": items or []})
    except Exception as exc:
        return jsonify({"ok": True, "data": [], "warning": str(exc)})


@app.get("/api/download-pdf")
def download_pdf_with_title():
    file_url = str(request.args.get("url") or "").strip()
    title = str(request.args.get("title") or "LERNIX_Notes").strip()
    if not file_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Valid file url required"}), 400

    filename = sanitize_filename(title, ".pdf")
    try:
        upstream = requests.get(file_url, headers=HEADERS, stream=True, timeout=20)
        upstream.raise_for_status()

        resp_headers = {
            "Content-Type": upstream.headers.get("Content-Type", "application/pdf"),
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache",
        }
        if upstream.headers.get("Content-Length"):
            resp_headers["Content-Length"] = upstream.headers["Content-Length"]

        return Response(
            stream_with_context(upstream.iter_content(chunk_size=65536)),
            headers=resp_headers,
            status=200,
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
