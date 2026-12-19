import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.parse import quote, urljoin, urlparse
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS
import requests

app = Flask(__name__)

ALLOWED_ORIGINS = {
    "https://sk-official.github.io",
    "https://listen-with-sk-official.github.io",
}
APP_SECRET = os.environ.get("LERNIX_SECRET_KEY", "LX_SK_99482_SUHAIL_KHAN_2026_SECURE_KEY")

CORS(
    app,
    resources={r"/api/*": {"origins": list(ALLOWED_ORIGINS)}},
    allow_headers=["Content-Type", "X-LX-Token", "X-LX-Ts", "X-LX-Nonce", "X-LX-Sig"],
    methods=["GET", "POST", "OPTIONS"],
)

# ================= NEXT TOPPER UPSTREAMS (UNCHANGED) =================
BATCHES_URL = "https://learntopper.pages.dev/api/nt/batches.json"
COURSE_DETAILS_URL = "https://nt.learn-topper.workers.dev/course/course-details"
ALL_CONTENT_URL = "https://nt.learn-topper.workers.dev/course/all-content"
GET_URL_ENDPOINT = "https://nt.learn-topper.workers.dev/get-url"
CONTENT_DETAILS_ENDPOINT = "https://nt.learn-topper.workers.dev/content-details"
LIVE_UPSTREAM_URL = "https://nt.studybeepro.site/live.php"

# ================= PW (STUDYHULKXPW) UPSTREAMS =================
PW_BASE = "https://studyhulkxpw.ai.studio"
PW_ALLOWED_HOSTS = {"studyhulkxpw.ai.studio"}

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://nt.lrnt.ccwu.cc",
    "Referer": "https://nt.lrnt.ccwu.cc/",
    "User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
}

PW_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": PW_BASE,
    "Referer": f"{PW_BASE}/",
    "User-Agent": HEADERS["User-Agent"],
}

TTL_SECONDS = 300
batches_cache = {"data": None, "updated_at": 0}
details_cache = {}
content_cache = {}
pw_cache = {}
pw_session = requests.Session()
pw_session.headers.update(PW_HEADERS)


def issue_session_token(origin):
    now = int(time.time())
    exp = now + 1800
    tok = secrets.token_hex(12)
    payload = f"{tok}:{origin}:{exp}"
    sig = hmac.new(APP_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{tok}.{exp}.{sig}"


def derive_stream_key(token_str, ts_str, nonce_str):
    return hashlib.sha256(f"{APP_SECRET}:{token_str}:{ts_str}:{nonce_str}".encode("utf-8")).digest()


def xor_cipher(raw_bytes, key_bytes):
    out = bytearray(len(raw_bytes))
    klen = len(key_bytes)
    for i, b in enumerate(raw_bytes):
        out[i] = b ^ key_bytes[i % klen]
    return bytes(out)


def encrypt_envelope(obj, token_str, ts_str, nonce_str):
    raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(xor_cipher(raw, derive_stream_key(token_str, ts_str, nonce_str))).decode("ascii")


def decrypt_envelope(enc_b64, token_str, ts_str, nonce_str):
    raw_enc = base64.b64decode(enc_b64.encode("ascii"))
    return json.loads(xor_cipher(raw_enc, derive_stream_key(token_str, ts_str, nonce_str)).decode("utf-8"))


def post_upstream(url, payload):
    r = requests.post(url, headers={**HEADERS, "Content-Type": "application/json"}, json=payload, timeout=14)
    r.raise_for_status()
    return r.json()


def sanitize_filename(name, ext=".pdf"):
    clean = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "LERNIX_Document")).strip(" ._")
    if not clean:
        clean = "LERNIX_Document"
    if not clean.lower().endswith(ext):
        clean += ext
    return clean


# ================= NEXT TOPPER HANDLERS =================
def fetch_course_details_cached(course_id, parent_id="0"):
    key = f"{course_id}_{parent_id}"
    now = time.time()
    cached = details_cache.get(key)
    if cached and (now - cached["updated_at"]) < TTL_SECONDS:
        return cached["data"]
    data = post_upstream(COURSE_DETAILS_URL, {"course_id": str(course_id), "parent_id": str(parent_id)})
    details_cache[key] = {"data": data, "updated_at": now}
    return data


def extract_content_tab_id(details_json):
    if not isinstance(details_json, dict):
        return None
    sections = details_json.get("data")
    if not isinstance(sections, list):
        return None
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        if str(sec.get("type") or "").lower() == "content" or "content" in str(sec.get("title") or "").lower():
            tid = sec.get("id") or sec.get("tab_id")
            if tid:
                return str(tid)
    m = re.search(r'"tab_id"\s*:\s*"?(\d+)"?', json.dumps(sections))
    return m.group(1) if m else None


def extract_timetable_images(payload_obj):
    raw_str = json.dumps(payload_obj)
    urls = set(re.findall(r'https?://[^"\\\s]+\.(?:png|jpg|jpeg|webp)', raw_str, flags=re.IGNORECASE))
    return [u for u in urls if re.search(r'time|table|planner|schedule|routine', u, flags=re.IGNORECASE)]


def handle_batches():
    now = time.time()
    if batches_cache["data"] is not None and (now - batches_cache["updated_at"]) < TTL_SECONDS:
        return {"ok": True, "batches": batches_cache["data"]}
    r = requests.get(BATCHES_URL, headers=HEADERS, timeout=14)
    r.raise_for_status()
    raw = r.json()
    merged = []
    seen_ids = set()
    sources = [raw] if isinstance(raw, list) else ([v for v in raw.values() if isinstance(v, list)] if isinstance(raw, dict) else [])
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
    return {"ok": True, "batches": merged}


def handle_course_details(body):
    course_id = str(body.get("course_id") or "").strip()
    parent_id = str(body.get("parent_id") or "0").strip()
    data = fetch_course_details_cached(course_id, parent_id)
    return {"ok": True, "details": data, "content_tab_id": extract_content_tab_id(data), "timetable_images": extract_timetable_images(data)}


def handle_all_content(body):
    course_id = str(body.get("course_id") or "").strip()
    folder_id = str(body.get("folder_id") or "0").strip()
    requested_tab_id = str(body.get("tab_id") or "").strip()
    parent_course_id = str(body.get("parent_course_id") or "0").strip()

    candidate_tabs = []
    if requested_tab_id and requested_tab_id != "auto":
        candidate_tabs.append(requested_tab_id)
    try:
        details_data = fetch_course_details_cached(course_id, "0")
        detected = extract_content_tab_id(details_data)
        if detected and detected not in candidate_tabs:
            candidate_tabs.append(detected)
    except Exception:
        pass
    for fallback_tid in ["269", "118", "275", ""]:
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
                return {"ok": True, "tab_id_used": tid, "content": cached["data"], "timetable_images": extract_timetable_images(cached["data"])}
            last_data = cached["data"]
            continue
        try:
            data = post_upstream(ALL_CONTENT_URL, payload)
            last_data = data
            items = data.get("data") if isinstance(data, dict) else None
            if isinstance(items, list) and len(items) > 0:
                content_cache[key] = {"data": data, "updated_at": now}
                return {"ok": True, "tab_id_used": tid, "content": data, "timetable_images": extract_timetable_images(data)}
        except Exception:
            continue

    final_payload = last_data or {"success": True, "data": []}
    return {"ok": True, "content": final_payload, "timetable_images": extract_timetable_images(final_payload)}


def handle_get_url(body):
    vdcid = str(body.get("vdcid") or "").strip()
    r = requests.get(GET_URL_ENDPOINT, params={"vdcid": vdcid}, headers=HEADERS, timeout=14)
    r.raise_for_status()
    data = r.json()
    stream_url = (
        data.get("url")
        or data.get("directUrl")
        or (((data.get("raw") or {}).get("data") or {}).get("link") or {}).get("file_url")
        or ""
    )
    return {"ok": True, "stream_url": stream_url, "type": data.get("type") or "hls"}


def handle_content_details(body):
    content_id = str(body.get("content_id") or "").strip()
    course_id = str(body.get("course_id") or "").strip()
    r = requests.get(CONTENT_DETAILS_ENDPOINT, params={"content_id": content_id, "course_id": course_id}, headers=HEADERS, timeout=14)
    r.raise_for_status()
    data = r.json()
    dec = data.get("decrypted_data") or {}
    return {
        "ok": True,
        "title": dec.get("title") or "",
        "file_url": data.get("direct_link") or dec.get("file_url") or "",
        "vdc_id": dec.get("vdc_id") or "",
        "doubt_pdf": dec.get("doubt_pdf") or "",
        "duration": dec.get("duration") or "0",
        "thumbnail": dec.get("thumbnail") or "",
    }


def handle_live(body):
    course_id = str(body.get("course_id") or "").strip()
    r = requests.get(LIVE_UPSTREAM_URL, params={"course_id": course_id}, headers={"Accept": "application/json, text/plain, */*", "User-Agent": HEADERS["User-Agent"]}, timeout=14)
    r.raise_for_status()
    data = r.json()
    items = data.get("data") if isinstance(data, dict) else []
    return {"ok": True, "data": items or []}


# ================= PW (STUDYHULKXPW) HANDLERS =================
def pw_get_cached(path, params=None, ttl=TTL_SECONDS):
    cache_key = f"pw:{path}:{json.dumps(params or {}, sort_keys=True)}"
    now = time.time()
    cached = pw_cache.get(cache_key)
    if cached and (now - cached["updated_at"]) < ttl:
        return cached["data"]
    r = pw_session.get(f"{PW_BASE}{path}", params=params, timeout=16)
    r.raise_for_status()
    data = r.json()
    pw_cache[cache_key] = {"data": data, "updated_at": now}
    return data


def handle_pw_batches(body):
    page = str(body.get("page") or "1").strip()
    search = str(body.get("search") or "").strip()
    if search:
        raw = pw_get_cached("/api/searchBatch", {"name": search, "page": page})
    else:
        raw = pw_get_cached("/api/AllBatches", {"page": page})
    return {
        "ok": True,
        "data": raw.get("data") or [],
        "currentPage": int(raw.get("currentPage") or page),
        "totalPages": int(raw.get("totalPages") or 1),
        "totalItems": int(raw.get("totalItems") or len(raw.get("data") or [])),
    }


def handle_pw_batch(body):
    batch_id = str(body.get("batch_id") or "").strip()
    raw = pw_get_cached("/api/BatchInfo", {"BatchId": batch_id, "Type": "details"})
    return {"ok": True, "data": raw.get("data") or {}}


def handle_pw_subject(body):
    batch_id = str(body.get("batch_id") or "").strip()
    subject_id = str(body.get("subject_id") or "").strip()
    page = str(body.get("page") or "1").strip()
    raw = pw_get_cached("/api/SubjectInfo", {"BatchId": batch_id, "SubjectId": subject_id, "page": page})
    return {"ok": True, "subjectName": raw.get("subjectName") or "", "data": raw.get("data") or []}


def handle_pw_topic(body):
    batch_id = str(body.get("batch_id") or "").strip()
    subject_id = str(body.get("subject_id") or "").strip()
    topic_id = str(body.get("topic_id") or "").strip()
    content_type = str(body.get("content_type") or "videos").strip()
    page = str(body.get("page") or "1").strip()
    raw = pw_get_cached(
        "/api/TopicInfo",
        {"BatchId": batch_id, "SubjectId": subject_id, "TopicId": topic_id, "ContentType": content_type, "page": page},
    )
    return {"ok": True, "topicTitle": raw.get("topicTitle") or "", "data": raw.get("data") or []}


def handle_pw_live(body):
    batch_id = str(body.get("batch_id") or "").strip()
    raw = pw_get_cached("/api/live-classes", {"batchId": batch_id}, ttl=90)
    return {
        "ok": True,
        "date": raw.get("date") or "",
        "todayClasses": raw.get("todayClasses") or [],
        "weeklyClasses": raw.get("weeklyClasses") or [],
    }


def handle_pw_announcements(body):
    batch_id = str(body.get("batch_id") or "").strip()
    page = str(body.get("page") or "1").strip()
    raw = pw_get_cached("/api/BatchInfo", {"BatchId": batch_id, "Type": "announcement", "page": page}, ttl=120)
    data = raw.get("data")
    if not isinstance(data, list):
        data = [data] if isinstance(data, dict) else []
    return {"ok": True, "data": data}


def handle_pw_schedule(body):
    batch_id = str(body.get("batch_id") or "").strip()
    subject_id = str(body.get("subject_id") or "").strip()
    content_id = str(body.get("content_id") or "").strip()
    parent_id = str(body.get("parent_id") or subject_id).strip()
    folder_id = str(body.get("folder_id") or "").strip()

    params = {"BatchId": batch_id, "SubjectId": subject_id, "ContentId": content_id, "parentId": parent_id}
    if folder_id:
        params["folderId"] = folder_id

    r = pw_session.get(f"{PW_BASE}/api/Schedule", params=params, timeout=16)
    r.raise_for_status()
    raw = r.json()
    d = raw.get("data") or {}
    raw_m3u8 = str(d.get("url") or "").strip()

    attachments = []
    for hw in d.get("homeworkIds") or []:
        for att in (hw or {}).get("attachmentIds") or []:
            b_url = str((att or {}).get("baseUrl") or "").strip()
            key = str((att or {}).get("key") or "").strip()
            name = str((att or {}).get("name") or (hw or {}).get("topic") or "DPP Notes").strip()
            full_u = b_url if not key else f"{b_url.rstrip('/')}/{key.lstrip('/')}"
            if full_u:
                attachments.append({"name": name, "url": full_u})

    watch_url = (
        f"{PW_BASE}/watch?batchId={quote(batch_id)}"
        f"&SubjectId={quote(subject_id)}"
        f"&ChildId={quote(content_id)}"
        f"&ContentId={quote(content_id)}"
        f"&parentId={quote(parent_id)}"
        f"&folderId={quote(folder_id)}"
        f"&Type=hls"
    )
    return {"ok": True, "urlType": d.get("urlType") or "hls", "raw_url": raw_m3u8, "watch_url": watch_url, "attachments": attachments}


def build_pw_proxy_url(target_url):
    return f"/api/pw-hls?url={quote(target_url, safe='')}"


@app.route("/", defaults={"path": ""}, methods=["GET", "POST", "OPTIONS"])
@app.route("/<path:path>", methods=["GET", "POST", "OPTIONS"])
def catch_all_guard(path):
    if request.method == "OPTIONS":
        return ("", 204)
    if path == "api/challenge" and request.method == "POST":
        origin = (request.headers.get("Origin") or "").strip().rstrip("/")
        return jsonify({"t": issue_session_token(origin or "https://listen-with-sk-official.github.io")})
    if path == "api/gateway" and request.method == "POST":
        return secure_gateway()
    if path == "api/download-pdf" and request.method == "GET":
        return download_pdf_with_title()
    if path == "api/pw-hls" and request.method == "GET":
        return proxy_pw_hls()
    return jsonify({"error": "Error"}), 404


def secure_gateway():
    raw_body = request.get_data(as_text=True) or ""
    try:
        envelope = json.loads(raw_body)
        enc_payload = envelope.get("p") or ""
        token_str = request.headers.get("X-LX-Token", "")
        ts_str = request.headers.get("X-LX-Ts", "")
        nonce = request.headers.get("X-LX-Nonce", "")
        inner = decrypt_envelope(enc_payload, token_str, ts_str, nonce)
        action = inner.get("a")
        params = inner.get("d") or {}

        dispatch = {
            "batches": lambda: handle_batches(),
            "details": lambda: handle_course_details(params),
            "content": lambda: handle_all_content(params),
            "stream": lambda: handle_get_url(params),
            "item": lambda: handle_content_details(params),
            "live": lambda: handle_live(params),
            "pw_batches": lambda: handle_pw_batches(params),
            "pw_batch": lambda: handle_pw_batch(params),
            "pw_subject": lambda: handle_pw_subject(params),
            "pw_topic": lambda: handle_pw_topic(params),
            "pw_live": lambda: handle_pw_live(params),
            "pw_announcements": lambda: handle_pw_announcements(params),
            "pw_schedule": lambda: handle_pw_schedule(params),
        }
        if action not in dispatch:
            return jsonify({"error": "Unknown action"}), 400
        return jsonify({"r": encrypt_envelope(dispatch[action](), token_str, ts_str, nonce)})
    except Exception as exc:
        app.logger.exception("GATEWAY_ERR: %s", exc)
        return jsonify({"error": str(exc)}), 500


def proxy_pw_hls():
    target_url = str(request.args.get("url") or "").strip()
    parsed = urlparse(target_url)
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() not in PW_ALLOWED_HOSTS:
        return jsonify({"error": "Error"}), 403

    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    cors_origin = origin if origin in ALLOWED_ORIGINS else "https://listen-with-sk-official.github.io"

    try:
        upstream = pw_session.get(target_url, stream=True, timeout=22)
        upstream.raise_for_status()
        content_type = upstream.headers.get("Content-Type", "application/octet-stream")

        if ".m3u8" in target_url.lower() or "mpegurl" in content_type.lower():
            lines = []
            for raw_line in upstream.text.splitlines():
                stripped = raw_line.strip()
                if not stripped:
                    lines.append(raw_line)
                    continue
                if stripped.startswith("#"):
                    if 'URI="' in stripped:
                        stripped = re.sub(
                            r'URI="([^"]+)"',
                            lambda m: f'URI="{build_pw_proxy_url(urljoin(target_url, m.group(1)))}"',
                            stripped,
                        )
                    lines.append(stripped)
                else:
                    lines.append(build_pw_proxy_url(urljoin(target_url, stripped)))
            return Response(
                "\n".join(lines) + "\n",
                status=200,
                headers={
                    "Content-Type": "application/vnd.apple.mpegurl",
                    "Access-Control-Allow-Origin": cors_origin,
                    "Cache-Control": "no-store",
                },
            )

        resp_headers = {
            "Content-Type": content_type,
            "Access-Control-Allow-Origin": cors_origin,
            "Cache-Control": "no-cache",
        }
        if upstream.headers.get("Content-Length"):
            resp_headers["Content-Length"] = upstream.headers["Content-Length"]
        return Response(stream_with_context(upstream.iter_content(chunk_size=65536)), headers=resp_headers, status=200)
    except Exception:
        return jsonify({"error": "Error"}), 502


def download_pdf_with_title():
    file_url = str(request.args.get("url") or "").strip()
    title = str(request.args.get("title") or "LERNIX_Notes").strip()
    if not file_url.startswith(("http://", "https://")):
        return jsonify({"error": "Error"}), 400
    filename = sanitize_filename(title, ".pdf")
    is_pw = (urlparse(file_url).hostname or "").lower() in PW_ALLOWED_HOSTS
    sess = pw_session if is_pw else requests
    req_headers = PW_HEADERS if is_pw else HEADERS
    try:
        upstream = sess.get(file_url, headers=req_headers, stream=True, timeout=20)
        upstream.raise_for_status()
        resp_headers = {
            "Content-Type": upstream.headers.get("Content-Type", "application/pdf"),
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-cache",
        }
        if upstream.headers.get("Content-Length"):
            resp_headers["Content-Length"] = upstream.headers["Content-Length"]
        return Response(stream_with_context(upstream.iter_content(chunk_size=65536)), headers=resp_headers, status=200)
    except Exception:
        return jsonify({"error": "Error"}), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
