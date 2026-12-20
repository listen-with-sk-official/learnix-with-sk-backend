import os
import re
import time
import hmac
import hashlib
import base64
import json
import secrets
from urllib.parse import urljoin, quote, unquote, urlparse, parse_qs

import requests
from flask import Flask, request, jsonify, Response, send_from_directory, stream_with_context
from flask_cors import CORS

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

# ==============================================================================
# SECURITY & UPSTREAM CONFIGURATION
# ==============================================================================
SECRET_KEY = os.environ.get(
    "LERNIX_SECRET_KEY",
    "LX_SK_99482_SUHAIL_KHAN_2026_SECURE_KEY",
)

PW_B2_BASE = os.environ.get("PW_B2_BASE", "https://studyhulkxpw.ai.studio").rstrip("/")
PW_COOKIES = os.environ.get("PW_COOKIES", "").strip()

NT_BASE = (
    os.environ.get("NT_API_BASE", "").strip()
    or os.environ.get("NEXT_TOPPER_API", "").strip()
    or "https://studyhulk.ai.studio"
).rstrip("/")

NT_BATCHES_FALLBACK_URL = os.environ.get(
    "NT_BATCHES_FALLBACK_URL",
    "https://learntopper.pages.dev/api/nt/batches.json",
).strip()

NT_WORKER_BASE = os.environ.get(
    "NT_WORKER_BASE",
    "https://nt.learn-topper.workers.dev",
).rstrip("/")

NT_UPSTREAMS = [
    os.environ.get("NT_API_BASE", "").strip(),
    os.environ.get("NEXT_TOPPER_API", "").strip(),
    "https://studyhulk.ai.studio",
    "https://nexttopper-api.vercel.app",
    "https://nt-api-alpha.vercel.app",
    "https://next-topper-api.vercel.app",
]
NT_UPSTREAMS = list(dict.fromkeys([u.rstrip("/") for u in NT_UPSTREAMS if u]))

ALLOWED_MEDIA_HOSTS = {
    "dylnd2lqy6eys.cloudfront.net",
    "dbil3go8szhu6.cloudfront.net",
    "d2s4bvj9txf5k0.cloudfront.net",
    "studyhulk.ai.studio",
    "nt.learn-topper.workers.dev",
    "learntopper.pages.dev",
}

YELLOW_FOLDER_ICON = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<path fill='%23f5b700' d='M6 16c0-2.8 2.2-5 5-5h14l5 6h23c2.8 0 5 2.2 5 5v26c0 2.8-2.2 5-5 5H11c-2.8 0-5-2.2-5-5V16z'/>"
    "<path fill='%23ffd43b' d='M6 23h52v22c0 2.8-2.2 5-5 5H11c-2.8 0-5-2.2-5-5V23z'/>"
    "</svg>"
)

pw_headers = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Referer": f"{PW_B2_BASE}/study/batches-2",
    "Origin": PW_B2_BASE,
}
if PW_COOKIES:
    pw_headers["Cookie"] = PW_COOKIES

pw_session = requests.Session()
pw_session.headers.update(pw_headers)

nt_session = requests.Session()
nt_session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{NT_BASE}/",
})

_CACHE = {}


def cache_get(key, ttl=240):
    item = _CACHE.get(key)
    if not item:
        return None
    ts, val = item
    if time.time() - ts > ttl:
        _CACHE.pop(key, None)
        return None
    return val


def cache_set(key, val):
    if len(_CACHE) > 600:
        oldest = sorted(_CACHE.items(), key=lambda x: x[1][0])[:120]
        for k, _ in oldest:
            _CACHE.pop(k, None)
    _CACHE[key] = (time.time(), val)


# ==============================================================================
# CRYPTO & SANITIZATION HELPERS
# ==============================================================================
def derive_xor_key(tok, ts, nonce):
    material = f"{SECRET_KEY}:{tok}:{ts}:{nonce}".encode("utf-8")
    return hashlib.sha256(material).digest()


def xor_bytes(raw_bytes, key_bytes):
    out = bytearray(len(raw_bytes))
    klen = len(key_bytes)
    for i, b in enumerate(raw_bytes):
        out[i] = b ^ key_bytes[i % klen]
    return bytes(out)


def encode_proxy_token(raw_url):
    key_bytes = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()
    xored = xor_bytes(raw_url.encode("utf-8"), key_bytes)
    return base64.urlsafe_b64encode(xored).decode("ascii")


def decode_proxy_token(token):
    try:
        key_bytes = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()
        padded = token + "=" * (-len(token) % 4)
        enc = base64.urlsafe_b64decode(padded.encode("ascii"))
        decoded = xor_bytes(enc, key_bytes).decode("utf-8")
        if decoded.startswith(("http://", "https://", "/")):
            return decoded
    except Exception:
        pass
    return None


def sanitize_branding_text(text):
    if not isinstance(text, str):
        return text
    text = re.sub(r"study\s*hulk\s*team", "LEARNIX WITH SK Team", text, flags=re.I)
    text = re.sub(r"study\s*hulk", "LEARNIX WITH SK", text, flags=re.I)
    return text


def sanitize_obj(obj):
    if isinstance(obj, dict):
        return {k: sanitize_obj(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_obj(v) for v in obj]
    if isinstance(obj, str):
        return sanitize_branding_text(obj)
    return obj


def extract_list_any(data, keys):
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    for k in keys:
        val = data.get(k)
        if isinstance(val, list):
            return val
        if isinstance(val, dict):
            for nk in keys:
                if isinstance(val.get(nk), list):
                    return val[nk]
    return []


def extract_session_year(batch):
    text = f"{batch.get('name', '')} {batch.get('title', '')} {batch.get('byName', '')} {batch.get('slug', '')}"
    years = [int(y) for y in re.findall(r"\b(202[2-9])\b", text)]
    if years:
        return max(years)
    start = str(batch.get("startDate") or batch.get("start_date") or "")
    m = re.match(r"^(202[2-9])", start)
    if m:
        return int(m.group(1))
    return 2024


def sort_batches_current_first(batches):
    def sort_key(item):
        idx, b = item
        yr = extract_session_year(b)
        if yr >= 2026:
            bucket = 0
        elif yr == 2025:
            bucket = 1
        else:
            bucket = 2
        return (bucket, -yr, idx)

    return [b for _, b in sorted(enumerate(batches), key=sort_key)]


def normalize_upstream_url(raw):
    if not raw:
        return ""
    if raw.startswith(("http://", "https://")):
        return raw
    if raw.startswith("/"):
        return f"{PW_B2_BASE}{raw}"
    return f"{PW_B2_BASE}/{raw}"


def is_allowed_media_url(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in ("http", "https") and (
            host in ALLOWED_MEDIA_HOSTS or host.endswith(".cloudfront.net")
        )
    except Exception:
        return False


def clean_course_id(val):
    s = str(val or "").strip()
    return re.sub(r"^nt[-_:]?", "", s, flags=re.I)


def unwrap_hls_target(raw_url):
    if not raw_url:
        return ""
    if raw_url.startswith("/"):
        raw_url = f"{NT_BASE}{raw_url}"
    parsed = urlparse(raw_url)
    if parsed.path.endswith("/api/nt/hls"):
        qs = parse_qs(parsed.query)
        inner = (qs.get("url") or [""])[0]
        if inner:
            return unquote(inner)
    return raw_url


def nt_fetch_json(paths, params=None):
    if isinstance(paths, str):
        paths = [paths]
    errors = []
    for base in NT_UPSTREAMS:
        for path in paths:
            try:
                resp = nt_session.get(f"{base}{path}", params=params, timeout=16)
                if not resp.ok:
                    errors.append(f"{base}{path} -> HTTP {resp.status_code}")
                    continue
                payload = resp.json()
                if isinstance(payload, (dict, list)):
                    return sanitize_obj(payload)
            except Exception as exc:
                errors.append(f"{base}{path} -> {exc}")
    raise RuntimeError(" | ".join(errors[-4:]) or "Next Topper upstream unavailable")


def nt_post_worker(path, payload):
    headers = {"Content-Type": "application/json"}
    resp = nt_session.post(f"{NT_WORKER_BASE}{path}", json=payload, headers=headers, timeout=18)
    resp.raise_for_status()
    return sanitize_obj(resp.json())


# ==============================================================================
# NEXT TOPPER NORMALIZATION & MERGED FETCHERS
# ==============================================================================
def normalize_nt_batch(row):
    raw_id = row.get("batchid") or row.get("id") or ""
    cid = clean_course_id(raw_id)
    batch_id = str(raw_id) if str(raw_id).startswith("nt-") else (f"nt-{cid}" if cid else "")
    title = row.get("title") or row.get("batchName") or row.get("name") or "Untitled Batch"
    thumb = row.get("thumbnail") or row.get("batchImage") or row.get("previewImage") or ""
    return {
        "id": cid or str(raw_id),
        "course_id": cid or str(raw_id),
        "batchid": batch_id,
        "title": title,
        "name": title,
        "thumbnail": thumb,
        "previewImage": thumb,
        "mrp": row.get("mrp", "0"),
        "offer_price": row.get("offer_price") or row.get("batchPrice") or "0",
        "start_date": row.get("start_date") or row.get("startDate") or "",
        "end_date": row.get("end_date") or row.get("endDate") or "",
        "category": row.get("category") or row.get("template") or "",
        "is_new": row.get("is_new", ""),
        "is_trending": row.get("is_trending", ""),
        "provider": "next_topper",
    }


def normalize_nt_content_item(item, course_id, parent_folder_id="0"):
    itype = item.get("type", "folder")
    entity_id = str(item.get("entity_id") or item.get("id") or "")
    nested = item.get("data") if isinstance(item.get("data"), dict) else {}
    title = item.get("title") or nested.get("title") or "Untitled"
    thumb = item.get("thumbnail") or nested.get("thumbnail") or ""

    counts = item.get("content_counts") or nested.get("content_counts") or {}
    file_url = item.get("file_url") or nested.get("file_url") or ""
    vdc_id = item.get("vdc_id") or nested.get("vdc_id") or ""
    is_youtube = int(item.get("is_youtube") or nested.get("is_youtube") or 0)
    file_type = int(item.get("file_type") or nested.get("file_type") or (1 if itype == "folder" else 2))

    yt_id = ""
    if is_youtube == 1 and file_url and not file_url.startswith("http"):
        yt_id = file_url

    is_folder = (itype == "folder" or file_type == 1)
    folder_icon = YELLOW_FOLDER_ICON if is_folder else ""
    display_thumb = thumb or (YELLOW_FOLDER_ICON if is_folder else "")

    return {
        "id": entity_id,
        "entity_id": entity_id,
        "parent_id": str(item.get("parent_id") or parent_folder_id or "0"),
        "course_id": str(course_id),
        "type": itype,
        "file_type": file_type,
        "title": title,
        "name": title,
        "thumbnail": display_thumb,
        "folder_icon": folder_icon,
        "content_counts": counts,
        "duration": item.get("duration") or nested.get("duration") or 0,
        "is_live": int(item.get("is_live") or nested.get("is_live") or 0),
        "is_youtube": is_youtube,
        "youtube_id": yt_id,
        "vdc_id": vdc_id,
        "file_url": file_url if is_allowed_media_url(file_url) else "",
        "has_stream": bool(vdc_id or file_url or yt_id),
    }


def fetch_merged_nt_batches():
    batches = []
    seen = set()

    # 1. Primary studyhulk /api/nt/batches
    try:
        data = nt_fetch_json(["/api/nt/batches", "/nt/batches", "/batches"])
        catalog = data.get("catalog") if isinstance(data, dict) else {}
        rows = (catalog or {}).get("batches") or extract_list_any(data, ["batches", "data", "courses", "items"])
        for r in rows:
            nb = normalize_nt_batch(r)
            key = nb["course_id"] or nb["title"].strip().lower()
            if key and key not in seen:
                seen.add(key)
                batches.append(nb)
    except Exception as exc:
        print(f"[NT_BATCHES_PRIMARY_ERR] {exc}")

    # 2. Secondary learntopper.pages.dev/api/nt/batches.json
    if NT_BATCHES_FALLBACK_URL:
        try:
            resp = nt_session.get(NT_BATCHES_FALLBACK_URL, timeout=16)
            resp.raise_for_status()
            fb = sanitize_obj(resp.json())
            fb_rows = []
            if isinstance(fb, dict):
                for bucket in ("new", "trending", "batches", "data"):
                    val = fb.get(bucket)
                    if isinstance(val, list):
                        fb_rows.extend(val)
            elif isinstance(fb, list):
                fb_rows = fb
            for r in fb_rows:
                nb = normalize_nt_batch(r)
                key = nb["course_id"] or nb["title"].strip().lower()
                if key and key not in seen:
                    seen.add(key)
                    batches.append(nb)
        except Exception as exc:
            print(f"[NT_BATCHES_FALLBACK_ERR] {exc}")

    return sort_batches_current_first(batches)


def fetch_merged_nt_overview(course_id):
    cid = clean_course_id(course_id)
    try:
        data = nt_fetch_json(["/api/nt/details"], params={"course_id": cid, "type": "overview"})
        if isinstance(data, dict) and (data.get("success") or data.get("data")):
            data.setdefault("ok", True)
            return data
    except Exception as exc:
        print(f"[NT_OVERVIEW_PRIMARY_ERR] {exc}")

    try:
        wdata = nt_post_worker("/course/course-details", {"course_id": str(cid), "parent_id": "0"})
        first = wdata[0] if isinstance(wdata, list) and wdata else wdata
        if isinstance(first, dict) and first.get("data"):
            ov = first["data"][0] if isinstance(first["data"], list) else first["data"]
            return {"ok": True, "success": True, "data": ov.get("data", []), "source": "worker"}
    except Exception as exc:
        print(f"[NT_OVERVIEW_WORKER_ERR] {exc}")

    return {"ok": False, "success": False, "data": []}


def fetch_merged_nt_live(course_id):
    cid = clean_course_id(course_id)
    try:
        data = nt_fetch_json(["/api/nt/live"], params={"course_id": cid})
        if isinstance(data, dict):
            return {
                "ok": True,
                "success": True,
                "todayIso": data.get("todayIso", ""),
                "todayDisplay": data.get("todayDisplay", ""),
                "liveClasses": data.get("liveClasses") or [],
                "todayNotes": data.get("todayNotes") or [],
            }
    except Exception as exc:
        print(f"[NT_LIVE_ERR] {exc}")
    return {"ok": True, "success": True, "todayIso": "", "todayDisplay": "", "liveClasses": [], "todayNotes": []}


def fetch_merged_nt_content(course_id, folder_id="0", limit=100):
    cid = clean_course_id(course_id)
    fid = str(folder_id or "0")

    worker_items = []
    try:
        wdata = nt_post_worker(
            "/course/all-content",
            {
                "course_id": str(cid),
                "folder_id": fid,
                "page": "1",
                "limit": str(limit),
                "keyword": "",
                "is_free": "",
                "parent_course_id": "0",
                "tab_id": "275",
                "tab_type": "content",
            },
        )
        rows = wdata.get("data") if isinstance(wdata, dict) else []
        if isinstance(rows, list):
            worker_items = [normalize_nt_content_item(it, cid, fid) for it in rows]
    except Exception as exc:
        print(f"[NT_CONTENT_WORKER_ERR] {exc}")

    nt_items = []
    try:
        params = {"course_id": cid, "type": "content", "limit": limit}
        if fid != "0":
            params["folder_id"] = fid
        ndata = nt_fetch_json(["/api/nt/details"], params=params)
        rows = ndata.get("data") if isinstance(ndata, dict) else []
        if isinstance(rows, list):
            nt_items = [normalize_nt_content_item(it, cid, fid) for it in rows]
    except Exception as exc:
        print(f"[NT_CONTENT_PRIMARY_ERR] {exc}")

    if worker_items and nt_items:
        nt_by_title = {x["title"].strip().lower(): x for x in nt_items if x.get("thumbnail")}
        merged = []
        seen_ids = set()
        for it in worker_items:
            tkey = it["title"].strip().lower()
            src = nt_by_title.get(tkey)
            if src:
                if fid == "0" and src.get("thumbnail"):
                    it["thumbnail"] = src["thumbnail"]
                elif it.get("type") != "folder" and src.get("thumbnail"):
                    it["thumbnail"] = src["thumbnail"]
                if not it.get("vdc_id") and src.get("vdc_id"):
                    it["vdc_id"] = src["vdc_id"]
                if not it.get("youtube_id") and src.get("youtube_id"):
                    it["youtube_id"] = src["youtube_id"]
            if it.get("type") == "folder":
                it["folder_icon"] = YELLOW_FOLDER_ICON
                if fid != "0":
                    it["thumbnail"] = YELLOW_FOLDER_ICON
            seen_ids.add(it["id"])
            merged.append(it)
        for it in nt_items:
            if it["id"] not in seen_ids:
                if it.get("type") == "folder":
                    it["folder_icon"] = YELLOW_FOLDER_ICON
                    if fid != "0":
                        it["thumbnail"] = YELLOW_FOLDER_ICON
                merged.append(it)
        return merged

    out = worker_items or nt_items
    for it in out:
        if it.get("type") == "folder":
            it["folder_icon"] = YELLOW_FOLDER_ICON
            if fid != "0":
                it["thumbnail"] = YELLOW_FOLDER_ICON
    return out


def resolve_merged_nt_pdf(course_id, content_id, folder_id="0"):
    cid = clean_course_id(course_id)
    data = nt_fetch_json(
        ["/api/nt/content"],
        params={"course_id": cid, "content_id": content_id, "folder_id": folder_id},
    )
    raw_file_url = data.get("fileUrl") or data.get("directUrl") or data.get("streamUrl") or ""
    target_pdf = ""
    if "url=" in raw_file_url:
        qs = parse_qs(urlparse(raw_file_url).query)
        target_pdf = unquote((qs.get("url") or [""])[0])
    elif is_allowed_media_url(raw_file_url):
        target_pdf = raw_file_url

    title = data.get("title") or "Document"
    proxied_pdf = ""
    if target_pdf and is_allowed_media_url(target_pdf):
        proxied_pdf = f"/api/nt/pdf?url={quote(target_pdf, safe='')}&title={quote(str(title))}"

    return {
        "ok": bool(data.get("success", True)),
        "title": title,
        "streamType": data.get("streamType") or "pdf",
        "fileUrl": proxied_pdf or raw_file_url,
        "downloadUrl": f"{proxied_pdf}&download=1" if proxied_pdf else "",
        "protectedPdfToken": encode_proxy_token(target_pdf) if target_pdf else "",
    }


def resolve_merged_nt_stream(params):
    batch_id = str(params.get("batch_id") or params.get("course_id") or "").strip()
    cid = clean_course_id(batch_id)
    nt_batch_id = batch_id if batch_id.startswith("nt-") else f"nt-{cid}"
    subject_id = str(params.get("subject_id") or params.get("parent_id") or params.get("folder_id") or "0")
    content_id = str(params.get("content_id") or params.get("vid") or "")
    parent_id = str(params.get("parent_id") or params.get("folder_id") or "0")
    folder_id = str(params.get("folder_id") or "0")
    vdc_id = str(params.get("vdc_id") or "")
    youtube_id = str(params.get("youtube_id") or "")

    meta = {}
    if content_id and cid:
        try:
            meta_resp = nt_fetch_json(["/api/nt/live-meta"], params={"vid": content_id, "cid": cid})
            meta = meta_resp.get("data") or {}
        except Exception:
            meta = {}

    if youtube_id:
        return {"ok": True, "type": "youtube", "youtubeId": youtube_id, "meta": meta}

    hls_url = ""
    if vdc_id:
        try:
            wresp = nt_session.get(f"{NT_WORKER_BASE}/get-url", params={"vdcId": vdc_id}, timeout=18)
            wresp.raise_for_status()
            w = sanitize_obj(wresp.json())
            hls_url = (
                w.get("url")
                or w.get("directUrl")
                or (((w.get("raw") or {}).get("data") or {}).get("link") or {}).get("file_url")
                or ""
            )
        except Exception as exc:
            print(f"[NT_WORKER_GET_URL_ERR] {exc}")

    if not hls_url and content_id:
        try:
            sched = nt_fetch_json(
                ["/api/Schedule"],
                params={
                    "BatchId": nt_batch_id,
                    "SubjectId": subject_id,
                    "ContentId": content_id,
                    "parentId": parent_id,
                    "folderId": folder_id,
                },
            )
            sdata = sched.get("data") or {}
            hls_url = unwrap_hls_target(sdata.get("url") or sdata.get("file_url") or "")
        except Exception as exc:
            print(f"[NT_SCHEDULE_ERR] {exc}")

    if hls_url and is_allowed_media_url(hls_url):
        token = encode_proxy_token(hls_url)
        return {
            "ok": True,
            "type": "hls",
            "stream_url": f"/api/protected/stream/{token}/playlist.m3u8",
            "protectedStreamToken": token,
            "meta": meta,
        }

    return {"ok": False, "error": "Stream not available", "meta": meta}


# ==============================================================================
# STATIC, HEALTH & SESSION CHALLENGE ROUTES
# ==============================================================================
@app.route("/")
def serve_index():
    return send_from_directory(".", "index.html")


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "brand": "LEARNIX WITH SK",
        "developer": "Suhail Khan",
        "pw_suite": "b2",
        "nt_base": NT_BASE,
        "nt_worker_base": NT_WORKER_BASE,
        "nt_upstreams_count": len(NT_UPSTREAMS),
    })


@app.route("/api/challenge", methods=["POST"])
def api_challenge():
    ts = str(int(time.time()))
    rand = secrets.token_hex(12)
    sig = hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"{ts}.{rand}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    return jsonify({"t": f"{ts}.{rand}.{sig}"})


def verify_challenge_token(tok):
    parts = str(tok or "").split(".")
    if len(parts) != 3:
        return False
    ts_str, rand, sig = parts
    try:
        ts_val = int(ts_str)
    except ValueError:
        return False
    if abs(int(time.time()) - ts_val) > 86400:
        return False
    expected = hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"{ts_str}.{rand}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    return hmac.compare_digest(expected, sig)


# ==============================================================================
# ENCRYPTED GATEWAY (PW B2 + NEXT TOPPER)
# ==============================================================================
@app.route("/api/gateway", methods=["POST"])
def api_gateway():
    tok = request.headers.get("X-LX-Token", "")
    ts = request.headers.get("X-LX-Ts", "")
    nonce = request.headers.get("X-LX-Nonce", "")
    sig = request.headers.get("X-LX-Sig", "")
    raw_body = request.get_data(as_text=True)

    if not (tok and ts and nonce and sig and verify_challenge_token(tok)):
        return jsonify({"error": "Invalid session token"}), 403

    try:
        ts_int = int(ts)
        if abs(int(time.time()) - ts_int) > 600:
            return jsonify({"error": "Request expired"}), 403
    except ValueError:
        return jsonify({"error": "Invalid timestamp"}), 403

    expected_sig = hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"{tok}.{ts}.{nonce}.{raw_body}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_sig, sig):
        return jsonify({"error": "Signature mismatch"}), 403

    try:
        envelope = json.loads(raw_body)
        key = derive_xor_key(tok, ts, nonce)
        plain_bytes = xor_bytes(base64.b64decode(envelope["p"]), key)
        req_obj = json.loads(plain_bytes.decode("utf-8"))
        action = req_obj.get("a", "")
        params = req_obj.get("d") or {}
    except Exception:
        return jsonify({"error": "Malformed payload"}), 400

    try:
        result = dispatch_gateway_action(action, params)
    except Exception as exc:
        print(f"[GATEWAY_ERR] action={action} err={exc}")
        result = {"ok": False, "error": str(exc)}

    resp_bytes = json.dumps(result, separators=(",", ":")).encode("utf-8")
    enc_resp = base64.b64encode(xor_bytes(resp_bytes, key)).decode("ascii")
    return jsonify({"r": enc_resp})


def dispatch_gateway_action(action, params):
    # -------------------- PW B2 SUITE --------------------
    if action == "pw_b2_batches":
        cached = cache_get("pw_b2_batches_compact", ttl=360)
        if cached is None:
            resp = pw_session.get(f"{PW_B2_BASE}/api/b2/batches", timeout=22)
            resp.raise_for_status()
            data = sanitize_obj(resp.json())
            raw_batches = extract_list_any(data, ["batches", "data"])
            sorted_batches = sort_batches_current_first(raw_batches)
            compact = []
            for b in sorted_batches:
                compact.append({
                    "id": b.get("id") or b.get("_id") or "",
                    "name": b.get("name") or "",
                    "byName": b.get("byName") or "",
                    "language": b.get("language") or "Hinglish",
                    "exam": b.get("exam") or "",
                    "className": b.get("className") or "",
                    "startDate": b.get("startDate") or "",
                    "endDate": b.get("endDate") or "",
                    "previewImage": b.get("previewImage") or "",
                    "_sessionYear": extract_session_year(b),
                })
            cached = {"ok": True, "success": True, "batches": compact}
            cache_set("pw_b2_batches_compact", cached)
        return cached

    if action == "pw_b2_batch":
        batch_id = str(params.get("batch_id", "")).strip()
        cache_key = f"pw_b2_batch_{batch_id}"
        cached = cache_get(cache_key, ttl=300)
        if cached is not None:
            return cached

        resp = pw_session.get(f"{PW_B2_BASE}/api/b2/batch/{batch_id}", timeout=20)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        batch = data.get("batch") or data.get("data") or {}

        subjects = batch.get("subjects") or []
        clean_subjects = []
        notices_subjects = []
        for s in subjects:
            nm = str(s.get("name", "")).strip().lower()
            sl = str(s.get("slug", "")).strip().lower()
            if nm == "notices" or sl.startswith("notices"):
                notices_subjects.append(s)
            else:
                clean_subjects.append(s)

        batch["subjects"] = clean_subjects
        batch["_noticesSubjects"] = notices_subjects
        payload = {"ok": True, "success": True, "batch": batch}
        cache_set(cache_key, payload)
        return payload

    if action == "pw_b2_live":
        batch_id = str(params.get("batch_id", "")).strip()
        resp = pw_session.get(f"{PW_B2_BASE}/api/b2/batch/{batch_id}/live", timeout=15)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())

        for key in ("todayClasses", "weeklyClasses"):
            for lec in data.get(key) or []:
                vid = lec.get("videoId") or lec.get("scheduleId") or lec.get("id")
                sid = lec.get("subjectId") or ""
                if vid:
                    target = (
                        f"{PW_B2_BASE}/api/b2/stream/playlist.m3u8"
                        f"?batchId={quote(batch_id)}"
                        f"&subjectId={quote(str(sid))}"
                        f"&videoId={quote(str(vid))}"
                    )
                    lec["protectedStreamToken"] = encode_proxy_token(target)
                lec.pop("rawVideoUrl", None)
                lec.pop("streamUrl", None)

        return {
            "ok": True,
            "success": True,
            "date": data.get("date", ""),
            "todayClasses": data.get("todayClasses") or [],
            "weeklyClasses": data.get("weeklyClasses") or [],
        }

    if action == "pw_b2_topics":
        batch_id = str(params.get("batch_id", "")).strip()
        subject_id = str(params.get("subject_id", "")).strip()
        alt_id = str(params.get("alt_id", "")).strip()
        slug = str(params.get("subject_slug", "")).strip()
        cache_key = f"pw_b2_topics_{batch_id}_{subject_id}_{alt_id}_{slug}"
        cached = cache_get(cache_key, ttl=240)
        if cached is not None:
            return cached

        folders = []
        id_candidates = list(dict.fromkeys([c for c in [subject_id, alt_id, slug] if c]))

        for cid in id_candidates:
            for param_name in ("subjectId", "id", "topicId"):
                resp = pw_session.get(
                    f"{PW_B2_BASE}/api/b2/batch/{batch_id}/topics",
                    params={param_name: cid},
                    timeout=20,
                )
                if not resp.ok:
                    continue
                data = sanitize_obj(resp.json())
                raw = extract_list_any(data, ["folders", "topics", "chapters", "data"])
                if raw:
                    folders = raw
                    break
            if folders:
                break

        payload = {"ok": True, "success": True, "folders": folders}
        if folders:
            cache_set(cache_key, payload)
        return payload

    if action == "pw_b2_topic_content":
        batch_id = str(params.get("batch_id", "")).strip()
        subject_id = str(params.get("subject_id", "")).strip()
        alt_id = str(params.get("alt_id", "")).strip()
        topic_id = str(params.get("topic_id", "")).strip()
        ctype = str(params.get("content_type", "videos")).strip()
        page = str(params.get("page", "1")).strip()

        cache_key = f"pw_b2_tc_{batch_id}_{subject_id}_{alt_id}_{topic_id}_{ctype}_{page}"
        cached = cache_get(cache_key, ttl=180)
        if cached is not None:
            return cached

        lectures = []
        used_sid = subject_id
        for cid in list(dict.fromkeys([x for x in [subject_id, alt_id] if x])):
            resp = pw_session.get(
                f"{PW_B2_BASE}/api/b2/batch/{batch_id}/topic-content",
                params={
                    "subjectId": cid,
                    "topicId": topic_id,
                    "type": ctype,
                    "page": page,
                },
                timeout=22,
            )
            if not resp.ok:
                continue
            data = sanitize_obj(resp.json())
            raw = extract_list_any(
                data,
                ["lectures", "items", "contents", "videos", "notes", "exercises", "data"],
            )
            if raw:
                lectures = raw
                used_sid = cid
                break

        for lec in lectures:
            vid = lec.get("videoId") or lec.get("scheduleId") or lec.get("id") or lec.get("_id")
            sid = lec.get("subjectId") or used_sid
            if vid:
                upstream_playlist = (
                    f"{PW_B2_BASE}/api/b2/stream/playlist.m3u8"
                    f"?batchId={quote(batch_id)}"
                    f"&subjectId={quote(str(sid))}"
                    f"&videoId={quote(str(vid))}"
                )
                lec["protectedStreamToken"] = encode_proxy_token(upstream_playlist)
            elif lec.get("streamUrl"):
                lec["protectedStreamToken"] = encode_proxy_token(
                    normalize_upstream_url(lec["streamUrl"])
                )
            elif lec.get("rawVideoUrl"):
                lec["protectedStreamToken"] = encode_proxy_token(
                    normalize_upstream_url(lec["rawVideoUrl"])
                )

            lec.pop("rawVideoUrl", None)
            lec.pop("streamUrl", None)

            attachments = lec.get("attachments") or []
            if not attachments and (lec.get("pdfUrl") or lec.get("fileUrl") or lec.get("url")):
                attachments = [{
                    "title": lec.get("title") or lec.get("name") or "Document",
                    "url": lec.get("pdfUrl") or lec.get("fileUrl") or lec.get("url"),
                }]
                lec["attachments"] = attachments

            for att in attachments:
                raw_pdf = (
                    att.get("rawUrl")
                    or att.get("proxyUrl")
                    or att.get("downloadUrl")
                    or att.get("url")
                    or ""
                )
                if raw_pdf:
                    att["protectedPdfToken"] = encode_proxy_token(
                        normalize_upstream_url(raw_pdf)
                    )
                att.pop("rawUrl", None)
                att.pop("proxyUrl", None)
                att.pop("downloadUrl", None)
                att.pop("url", None)

        payload = {"ok": True, "success": True, "lectures": lectures}
        if lectures:
            cache_set(cache_key, payload)
        return payload

    # -------------------- NEXT TOPPER ACTIONS (MERGED + FALLBACK) --------------------
    if action == "batches":
        cached = cache_get("nt_batches_merged", ttl=240)
        if cached is not None:
            return cached
        rows = fetch_merged_nt_batches()
        payload = {"ok": True, "success": True, "batches": rows}
        if rows:
            cache_set("nt_batches_merged", payload)
        return payload

    if action == "details":
        course_id = params.get("course_id") or params.get("batch_id") or ""
        cache_key = f"nt_details_{clean_course_id(course_id)}"
        cached = cache_get(cache_key, ttl=240)
        if cached is not None:
            return cached
        overview = fetch_merged_nt_overview(course_id)
        payload = {"ok": True, "success": True, "details": overview, "data": overview.get("data", [])}
        cache_set(cache_key, payload)
        return payload

    if action == "content":
        course_id = params.get("course_id") or params.get("batch_id") or ""
        folder_id = str(params.get("folder_id") or params.get("parent_id") or "0")
        limit = int(params.get("limit") or 100)
        cache_key = f"nt_content_{clean_course_id(course_id)}_{folder_id}_{limit}"
        cached = cache_get(cache_key, ttl=180)
        if cached is not None:
            return cached
        items = fetch_merged_nt_content(course_id, folder_id=folder_id, limit=limit)
        payload = {
            "ok": True,
            "success": True,
            "content": {"data": items},
            "items": items,
            "folder_icon": YELLOW_FOLDER_ICON,
        }
        if items:
            cache_set(cache_key, payload)
        return payload

    if action == "live":
        course_id = params.get("course_id") or params.get("batch_id") or ""
        return fetch_merged_nt_live(course_id)

    if action == "item":
        course_id = params.get("course_id") or params.get("batch_id") or ""
        content_id = str(params.get("content_id") or params.get("id") or "")
        folder_id = str(params.get("folder_id") or "0")
        return resolve_merged_nt_pdf(course_id, content_id, folder_id=folder_id)

    if action == "stream":
        return resolve_merged_nt_stream(params)

    return {"ok": False, "error": "Unknown gateway action"}


# ==============================================================================
# PROTECTED HLS PLAYLIST, SEGMENT & PDF PROXY ROUTES
# ==============================================================================
@app.route("/api/protected/stream/<token>/playlist.m3u8", methods=["GET"])
def proxy_protected_playlist(token):
    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid stream token", status=400)

    try:
        client = nt_session if is_allowed_media_url(target_url) and "studyhulk" not in target_url else pw_session
        upstream = client.get(target_url, timeout=20)
        upstream.raise_for_status()
        body = upstream.text
        base_url = upstream.url

        rewritten = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped:
                rewritten.append(line)
                continue

            if stripped.startswith("#"):
                def repl_uri(match):
                    abs_uri = urljoin(base_url, match.group(1))
                    tok = encode_proxy_token(abs_uri)
                    if ".m3u8" in abs_uri.lower():
                        return f'URI="/api/protected/stream/{tok}/playlist.m3u8"'
                    return f'URI="/api/protected/segment/{tok}"'

                rewritten.append(re.sub(r'URI="([^"]+)"', repl_uri, line))
                continue

            abs_line = urljoin(base_url, stripped)
            tok = encode_proxy_token(abs_line)
            if ".m3u8" in abs_line.lower():
                rewritten.append(f"/api/protected/stream/{tok}/playlist.m3u8")
            else:
                rewritten.append(f"/api/protected/segment/{tok}")

        return Response(
            "\n".join(rewritten) + "\n",
            status=200,
            content_type="application/vnd.apple.mpegurl",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except Exception as exc:
        return Response(f"Stream proxy error: {str(exc)}", status=502)


@app.route("/api/protected/segment/<token>", methods=["GET"])
def proxy_protected_segment(token):
    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid segment token", status=400)

    try:
        client = nt_session if is_allowed_media_url(target_url) and "studyhulk" not in target_url else pw_session
        upstream = client.get(target_url, stream=True, timeout=25)
        upstream.raise_for_status()
        ctype = upstream.headers.get("Content-Type", "video/mp2t")

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        return Response(
            generate(),
            status=200,
            content_type=ctype,
            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except Exception as exc:
        return Response(f"Segment error: {str(exc)}", status=502)


@app.route("/api/protected/pdf/<token>", methods=["GET"])
def proxy_protected_pdf(token):
    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid PDF token", status=400)

    as_download = request.args.get("download", "0") == "1"
    raw_name = request.args.get("name", "LEARNIX_WITH_SK_Document.pdf")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name)
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"

    try:
        client = nt_session if is_allowed_media_url(target_url) else pw_session
        upstream = client.get(target_url, stream=True, timeout=30)
        upstream.raise_for_status()
        disp = (
            f'attachment; filename="{safe_name}"'
            if as_download
            else f'inline; filename="{safe_name}"'
        )

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        return Response(
            generate(),
            status=200,
            content_type="application/pdf",
            headers={
                "Content-Disposition": disp,
                "Cache-Control": "private, no-store, must-revalidate",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "SAMEORIGIN",
            },
        )
    except Exception as exc:
        return Response(f"PDF proxy error: {str(exc)}", status=502)


@app.route("/api/nt/pdf", methods=["GET"])
def proxy_nt_pdf_inline():
    raw_url = unquote(request.args.get("url", "").strip())
    title = request.args.get("title", "LEARNIX_WITH_SK_Notes")
    as_download = request.args.get("download", "0") == "1"
    if not is_allowed_media_url(raw_url):
        return Response("Invalid PDF URL", status=403)
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title)
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    try:
        upstream = nt_session.get(raw_url, stream=True, timeout=30)
        upstream.raise_for_status()
        disp = f'attachment; filename="{safe_name}"' if as_download else f'inline; filename="{safe_name}"'

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        return Response(
            generate(),
            status=200,
            content_type="application/pdf",
            headers={
                "Content-Disposition": disp,
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "SAMEORIGIN",
            },
        )
    except Exception as exc:
        return Response(f"PDF proxy error: {str(exc)}", status=502)


@app.route("/api/download-pdf", methods=["GET"])
def proxy_nt_pdf_download():
    raw_url = request.args.get("url", "").strip()
    title = request.args.get("title", "LEARNIX_WITH_SK_Notes")
    if not raw_url.startswith(("http://", "https://")):
        return Response("Invalid URL", status=400)
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title)
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    try:
        upstream = nt_session.get(raw_url, stream=True, timeout=30)
        upstream.raise_for_status()

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        return Response(
            generate(),
            status=200,
            content_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}"',
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except Exception as exc:
        return Response(f"Download error: {str(exc)}", status=502)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
