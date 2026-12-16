import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS
import requests

app = Flask(__name__)

ALLOWED_ORIGINS = {
    "https://sk-official.github.io",
    "https://listen-with-sk-official.github.io",
}
ALLOWED_REFERER_PREFIXES = (
    "https://sk-official.github.io/",
    "https://listen-with-sk-official.github.io/",
)
APP_SECRET = os.environ.get("LERNIX_SECRET_KEY", "LX_SK_99482_SUHAIL_KHAN_2026_SECURE_KEY")

CORS(
    app,
    resources={r"/api/*": {"origins": list(ALLOWED_ORIGINS)}},
    allow_headers=["Content-Type", "X-LX-Token", "X-LX-Ts", "X-LX-Nonce", "X-LX-Sig"],
    methods=["GET", "POST", "OPTIONS"],
)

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
used_nonces = {}
issued_tokens = {}


def is_origin_allowed(req):
    origin = (req.headers.get("Origin") or "").strip().rstrip("/")
    referer = (req.headers.get("Referer") or "").strip()
    if origin not in ALLOWED_ORIGINS:
        return False
    if referer and not any(referer.startswith(p) for p in ALLOWED_REFERER_PREFIXES):
        return False
    return True


def issue_session_token(origin):
    now = int(time.time())
    for k in [k for k, v in issued_tokens.items() if v["exp"] < now]:
        issued_tokens.pop(k, None)
    token = secrets.token_hex(16)
    exp = now + 600
    sig = hmac.new(APP_SECRET.encode("utf-8"), f"{token}:{origin}:{exp}".encode("utf-8"), hashlib.sha256).hexdigest()
    issued_tokens[token] = {"origin": origin, "exp": exp, "uses": 0}
    return f"{token}.{exp}.{sig}"


def verify_session_token(full_token, origin):
    if not full_token or "." not in full_token:
        return False
    parts = full_token.split(".")
    if len(parts) != 3:
        return False
    tok, exp_str, sig = parts
    rec = issued_tokens.get(tok)
    if not rec:
        return False
    now = int(time.time())
    if rec["exp"] < now or rec["origin"] != origin:
        return False
    expected = hmac.new(APP_SECRET.encode("utf-8"), f"{tok}:{origin}:{exp_str}".encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return False
    rec["uses"] += 1
    return rec["uses"] <= 250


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


def verify_signed_request(req, raw_body_str):
    if not is_origin_allowed(req):
        return False
    origin = (req.headers.get("Origin") or "").strip().rstrip("/")
    token_str = (req.headers.get("X-LX-Token") or "").strip()
    ts_str = (req.headers.get("X-LX-Ts") or "").strip()
    nonce = (req.headers.get("X-LX-Nonce") or "").strip()
    sig = (req.headers.get("X-LX-Sig") or "").strip()

    if not verify_session_token(token_str, origin):
        return False
    if not ts_str or not nonce or not sig or len(nonce) < 8:
        return False
    try:
        ts_val = int(ts_str)
    except ValueError:
        return False
    now = int(time.time())
    if abs(now - ts_val) > 300:
        return False

    for k in [k for k, exp in used_nonces.items() if exp < now]:
        used_nonces.pop(k, None)
    if nonce in used_nonces:
        return False
    used_nonces[nonce] = now + 320

    msg = f"{token_str}.{ts_str}.{nonce}.{raw_body_str}".encode("utf-8")
    expected = hmac.new(APP_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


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
    matched = []
    for u in urls:
        if re.search(r'time|table|planner|schedule|routine', u, flags=re.IGNORECASE):
            matched.append(u)
    return matched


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
    tt_imgs = extract_timetable_images(data)
    return {"ok": True, "details": data, "content_tab_id": extract_content_tab_id(data), "timetable_images": tt_imgs}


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


@app.route("/", defaults={"path": ""}, methods=["GET", "POST"])
@app.route("/<path:path>", methods=["GET", "POST"])
def catch_all_guard(path):
    if path == "api/challenge" and request.method == "POST":
        if not is_origin_allowed(request):
            return jsonify({"error": "Error"}), 403
        origin = (request.headers.get("Origin") or "").strip().rstrip("/")
        return jsonify({"t": issue_session_token(origin)})
    if path == "api/gateway" and request.method == "POST":
        return secure_gateway()
    if path == "api/download-pdf" and request.method == "GET":
        return download_pdf_with_title()
    return jsonify({"error": "Error"}), 403


def secure_gateway():
    raw_body = request.get_data(as_text=True) or ""
    if not verify_signed_request(request, raw_body):
        return jsonify({"error": "Error"}), 403
    try:
        envelope = json.loads(raw_body)
        enc_payload = envelope.get("p") or ""
        token_str = request.headers.get("X-LX-Token", "")
        ts_str = request.headers.get("X-LX-Ts", "")
        nonce = request.headers.get("X-LX-Nonce", "")
        inner = decrypt_envelope(enc_payload, token_str, ts_str, nonce)
        action = inner.get("a")
        params = inner.get("d") or {}

        if action == "batches":
            res_obj = handle_batches()
        elif action == "details":
            res_obj = handle_course_details(params)
        elif action == "content":
            res_obj = handle_all_content(params)
        elif action == "stream":
            res_obj = handle_get_url(params)
        elif action == "item":
            res_obj = handle_content_details(params)
        elif action == "live":
            res_obj = handle_live(params)
        else:
            return jsonify({"error": "Error"}), 403

        return jsonify({"r": encrypt_envelope(res_obj, token_str, ts_str, nonce)})
    except Exception:
        return jsonify({"error": "Error"}), 403


def download_pdf_with_title():
    referer = (request.headers.get("Referer") or "").strip()
    if referer and not any(referer.startswith(p) for p in ALLOWED_REFERER_PREFIXES):
        return jsonify({"error": "Error"}), 403
    file_url = str(request.args.get("url") or "").strip()
    title = str(request.args.get("title") or "LERNIX_Notes").strip()
    if not file_url.startswith(("http://", "https://")):
        return jsonify({"error": "Error"}), 400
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
        return Response(stream_with_context(upstream.iter_content(chunk_size=65536)), headers=resp_headers, status=200)
    except Exception:
        return jsonify({"error": "Error"}), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
