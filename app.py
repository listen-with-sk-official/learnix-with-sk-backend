import os
import re
import time
import hmac
import hashlib
import base64
import json
import secrets
import html as py_html
from urllib.parse import urljoin, quote, unquote, urlparse, parse_qs

import requests
from flask import Flask, request, jsonify, Response, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder=".", static_url_path="")

ALLOWED_ORIGINS = {
    "https://listen-with-sk-official.github.io",
    "https://learnix-with-sk-backend.onrender.com",
}

CORS(
    app,
    resources={
        r"/*": {
            "origins": [
                "https://listen-with-sk-official.github.io",
                "https://learnix-with-sk-backend.onrender.com",
            ]
        }
    },
    allow_headers=[
        "Content-Type",
        "Authorization",
        "Range",
        "X-LX-Token",
        "X-LX-Ts",
        "X-LX-Nonce",
        "X-LX-Sig",
    ],
    expose_headers=["Content-Disposition", "Content-Type", "Content-Length", "Accept-Ranges"],
)

# ==============================================================================
# SECURITY & UPSTREAM CONFIGURATION
# ==============================================================================
SECRET_KEY = os.environ.get(
    "LERNIX_SECRET_KEY",
    "LX_SK_99482_SUHAIL_KHAN_2026_SECURE_KEY",
)

PW_B2_BASE = os.environ.get("PW_B2_BASE", "https://studyhulkxpw.ai.studio").rstrip("/")
PW_COOKIES = os.environ.get("PW_COOKIES", "").strip()

NT_BASE = os.environ.get("NT_BASE", "https://nt.studybeepro.site").rstrip("/")
NT_SIGNING_SECRET = os.environ.get("NT_SIGNING_SECRET", "").strip()
NT_STREAM_SECRET = os.environ.get("NT_STREAM_SECRET", "").strip()

ALLOWED_MEDIA_HOSTS = {
    "dylnd2lqy6eys.cloudfront.net",
    "dbil3go8szhu6.cloudfront.net",
    "d2s4bvj9txf5k0.cloudfront.net",
    "dulae92u7241v.cloudfront.net",
    "d1ji5qpleqhfrc.cloudfront.net",
    "missionjeet.site",
    "nt.studybeepro.site",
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

_INVALID_VALS = {"", "null", "undefined", "none", "nan"}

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
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Referer": f"{NT_BASE}/content.html",
})

MJ_BASE = os.environ.get("MJ_BASE", "https://missionjeet.site").rstrip("/")
mj_session = requests.Session()
mj_session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{MJ_BASE}/",
    "Origin": MJ_BASE,
})

_CACHE = {}
_USED_NONCES = {}
_RATE_BUCKETS = {}
_COOLDOWN_IPS = {}


def _client_ip():
    xff = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return xff or (request.remote_addr or "unknown")


def _is_ip_cooled_down(ip):
    until = _COOLDOWN_IPS.get(ip, 0)
    if until > time.time():
        return True
    _COOLDOWN_IPS.pop(ip, None)
    return False


def _record_auth_fail(ip, threshold=10, cooldown_sec=180):
    now = time.time()
    bucket = _RATE_BUCKETS.setdefault(f"fail:{ip}", [])
    bucket[:] = [t for t in bucket if now - t < 120]
    bucket.append(now)
    if len(bucket) >= threshold:
        _COOLDOWN_IPS[ip] = now + cooldown_sec


def _rate_allow(bucket_key, limit, window_sec):
    now = time.time()
    bucket = _RATE_BUCKETS.setdefault(bucket_key, [])
    bucket[:] = [t for t in bucket if now - t < window_sec]
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


def _consume_nonce_once(nonce, ttl=600):
    now = time.time()
    if len(_USED_NONCES) > 8000:
        expired = [k for k, exp in _USED_NONCES.items() if exp <= now]
        for k in expired[:3000]:
            _USED_NONCES.pop(k, None)
    if nonce in _USED_NONCES and _USED_NONCES[nonce] > now:
        return False
    _USED_NONCES[nonce] = now + ttl
    return True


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
# CRYPTO, ORIGIN LOCK & SANITIZATION HELPERS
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
    xored = xor_bytes(str(raw_url or "").encode("utf-8"), key_bytes)
    return base64.urlsafe_b64encode(xored).decode("ascii").rstrip("=")


def decode_proxy_token(token):
    try:
        tok = unquote(str(token or "")).strip()
        if not tok:
            return None
        key_bytes = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()
        padded = tok + "=" * (-len(tok) % 4)
        enc = base64.urlsafe_b64decode(padded.encode("ascii"))
        decoded = xor_bytes(enc, key_bytes).decode("utf-8")
        if decoded.startswith(("http://", "https://", "/")):
            return normalize_cf_url(decoded)
    except Exception as exc:
        print(f"[TOKEN_DECODE_ERR] {exc}")
    return None


def make_media_sig(token, ts_str, kind="media"):
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"MEDIA:{kind}:{token}:{ts_str}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:28]


def verify_media_access(token, kind="media", allow_iframe_referer=False, max_age=86400):
    ip = _client_ip()
    if _is_ip_cooled_down(ip):
        _COOLDOWN_IPS.pop(ip, None)

    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    referer = (request.headers.get("Referer") or "").strip()

    if origin and origin not in ALLOWED_ORIGINS:
        return False

    if referer:
        parsed_ref = urlparse(referer)
        ref_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/")
        if ref_origin and ref_origin not in ALLOWED_ORIGINS:
            return False

    ts_q = request.args.get("ts", "").strip()
    sig_q = request.args.get("sig", "").strip()
    if ts_q and sig_q:
        try:
            ts_int = int(ts_q)
            if abs(int(time.time()) - ts_int) <= max_age:
                for cand_kind in (kind, "stream", "segment", "pdf", "media"):
                    if hmac.compare_digest(make_media_sig(token, ts_q, kind=cand_kind), sig_q):
                        return True
        except ValueError:
            pass

    if origin in ALLOWED_ORIGINS or allow_iframe_referer or not referer:
        return True

    return False

def sanitize_branding_text(text):
    if not isinstance(text, str):
        return text
    text = re.sub(r"study\s*hulk\s*team", "LERNIX WITH SK Team", text, flags=re.I)
    text = re.sub(r"study\s*hulk", "LERNIX WITH SK", text, flags=re.I)
    text = re.sub(r"learnix\s*with\s*sk", "LERNIX WITH SK", text, flags=re.I)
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
        parsed = urlparse(str(url or ""))
        host = (parsed.hostname or "").lower()
        return parsed.scheme in ("http", "https") and (
            host in ALLOWED_MEDIA_HOSTS or host.endswith(".cloudfront.net")
        )
    except Exception:
        return False


def is_nt_media_url(url):
    try:
        host = (urlparse(str(url or "")).hostname or "").lower()
        return host in ALLOWED_MEDIA_HOSTS or host.endswith(".cloudfront.net")
    except Exception:
        return False


def clean_course_id(val):
    s = str(val or "").strip()
    return re.sub(r"^nt[-_:]?", "", s, flags=re.I)


def clean_pdf_label(raw_name):
    s = unquote(str(raw_name or "LERNIX_WITH_SK_Document")).strip()
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    s = re.sub(r"[\r\n\t\"\\]+", " ", s).strip()
    return s or "LERNIX_WITH_SK_Document"


def backend_origin():
    try:
        proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip()
        host = request.headers.get("X-Forwarded-Host", "").split(",")[0].strip() or request.host
        if proto and host:
            return f"{proto}://{host}".rstrip("/")
        if request.host_url:
            return request.host_url.rstrip("/")
    except Exception:
        pass
    return ""


def _pick_nested(d, keys):
    if not isinstance(d, dict):
        return ""
    for k in keys:
        v = d.get(k)
        if v not in (None, [], {}):
            s = str(v).strip()
            if s.lower() not in _INVALID_VALS:
                return s
    for sub in ("params", "data", "item", "lecture", "payload"):
        sd = d.get(sub)
        if isinstance(sd, dict):
            found = _pick_nested(sd, keys)
            if found:
                return found
    return ""


def _add_cors_media_headers(headers_dict):
    req_origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    if req_origin in ALLOWED_ORIGINS:
        headers_dict["Access-Control-Allow-Origin"] = req_origin
        headers_dict["Vary"] = "Origin"
    else:
        headers_dict["Access-Control-Allow-Origin"] = "https://listen-with-sk-official.github.io"
    headers_dict["Cross-Origin-Resource-Policy"] = "cross-origin"
    headers_dict["Content-Security-Policy"] = (
        "frame-ancestors 'self' https://listen-with-sk-official.github.io https://learnix-with-sk-backend.onrender.com"
    )
    headers_dict["Referrer-Policy"] = "strict-origin-when-cross-origin"
    headers_dict["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return headers_dict


def normalize_cf_url(url):
    s = str(url or "").strip()
    if not s:
        return ""
    return re.sub(r"(?<!:)//+", "/", s)


def _b64url_encode(raw_bytes):
    return base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("=")


def _discover_nt_secrets():
    req_sec = NT_SIGNING_SECRET
    stm_sec = NT_STREAM_SECRET or req_sec
    if req_sec and stm_sec:
        return req_sec, stm_sec

    cached = cache_get("nt_discovered_secrets_v1", ttl=21600)
    if cached and cached.get("req") and cached.get("stm"):
        return cached["req"], cached["stm"]

    try:
        r1 = nt_session.get(f"{NT_BASE}/content.html", params={"course_id": "264"}, timeout=12)
        if r1.ok:
            m = re.search(r"HEADER_SIGNING_SECRET\s*=\s*['\"]([^'\"]+)['\"]", r1.text)
            if m:
                req_sec = m.group(1).strip()
    except Exception as exc:
        print(f"[NT_SECRET_DISCOVER_CONTENT_ERR] {exc}")

    try:
        r2 = nt_session.get(f"{NT_BASE}/player.html", params={"course_id": "264", "content_id": "36897"}, timeout=12)
        if r2.ok:
            for pat in (
                r"STREAM_SIGNING_SECRET\s*=\s*['\"]([^'\"]+)['\"]",
                r"STREAM_SECRET\s*=\s*['\"]([^'\"]+)['\"]",
                r"HEADER_SIGNING_SECRET\s*=\s*['\"]([^'\"]+)['\"]",
            ):
                m = re.search(pat, r2.text)
                if m:
                    stm_sec = m.group(1).strip()
                    break
    except Exception as exc:
        print(f"[NT_SECRET_DISCOVER_PLAYER_ERR] {exc}")

    if not stm_sec:
        stm_sec = req_sec
    if req_sec:
        cache_set("nt_discovered_secrets_v1", {"req": req_sec, "stm": stm_sec})
    return req_sec, stm_sec


def build_nt_jwt(params_dict, secret):
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {}
    for k, v in (params_dict or {}).items():
        if v is not None:
            payload[str(k)] = str(v)
    payload["iat"] = now
    payload["exp"] = now + 120
    enc_header = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    enc_payload = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{enc_header}.{enc_payload}"
    sig = hmac.new(str(secret or "").encode("utf-8"), signing_input.encode("utf-8"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def nt_api_get(params_dict, timeout=18):
    req_sec, _ = _discover_nt_secrets()
    clean_params = {str(k): str(v) for k, v in (params_dict or {}).items() if v is not None}
    token = build_nt_jwt(clean_params, req_sec) if req_sec else ""
    header_variants = [
        {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
            "Referer": f"{NT_BASE}/content.html",
            **({"X-Request-Token": token} if token else {}),
        },
        {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
            ),
            "Accept": "*/*",
            **({"X-Request-Token": token} if token else {}),
        },
    ]
    last_exc = None
    for hdrs in header_variants:
        try:
            resp = requests.get(f"{NT_BASE}/api.php", params=clean_params, headers=hdrs, timeout=timeout)
            resp.raise_for_status()
            return sanitize_obj(resp.json())
        except Exception as exc:
            last_exc = exc
    raise last_exc


def nt_mj_get(course_id, content_id, timeout=18):
    cid = clean_course_id(course_id)
    ctid = str(content_id or "").strip()
    if not cid or not ctid:
        return {}
    cache_key = f"nt_mj_{cid}_{ctid}"
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached
    _, stm_sec = _discover_nt_secrets()
    clean_params = {"content_id": ctid, "course_id": cid}
    headers = {"Referer": f"{NT_BASE}/player.html?course_id={cid}&content_id={ctid}"}
    if stm_sec:
        headers["X-Stream-Token"] = build_nt_jwt(clean_params, stm_sec)
    resp = nt_session.get(f"{NT_BASE}/mj.php", params=clean_params, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = sanitize_obj(resp.json())
    if isinstance(data, dict) and data.get("data"):
        cache_set(cache_key, data)
    return data


# ==============================================================================
# NEXT TOPPER (NT.STUDYBEEPRO.SITE)
# ==============================================================================
def normalize_nt_batch(row):
    raw_id = row.get("batchid") or row.get("id") or ""
    cid = clean_course_id(raw_id)
    batch_id = str(raw_id) if str(raw_id).startswith("nt-") else (f"nt-{cid}" if cid else "")
    title = row.get("title") or row.get("batchName") or row.get("name") or "Untitled Batch"
    thumb = normalize_cf_url(row.get("thumbnail") or row.get("batchImage") or row.get("previewImage") or "")
    return {
        "id": cid or str(raw_id),
        "course_id": cid or str(raw_id),
        "batchid": batch_id,
        "title": title,
        "name": title,
        "thumbnail": thumb,
        "previewImage": thumb,
        "language": row.get("language") or "Hinglish",
        "mrp": row.get("mrp", "0"),
        "offer_price": row.get("offer_price") or row.get("batchPrice") or "0",
        "start_date": row.get("start_date") or row.get("startDate") or "",
        "end_date": row.get("end_date") or row.get("endDate") or "",
        "category": row.get("category") or row.get("template") or "",
        "provider": "next_topper",
    }


def _extract_pdf_url_from_any(obj, nested=None):
    nested = nested if isinstance(nested, dict) else {}
    for cand in [
        obj.get("pdf_url") if isinstance(obj, dict) else "",
        obj.get("pdfUrl") if isinstance(obj, dict) else "",
        obj.get("file_url") if isinstance(obj, dict) else "",
        obj.get("fileUrl") if isinstance(obj, dict) else "",
        obj.get("url") if isinstance(obj, dict) else "",
        nested.get("pdf_url"),
        nested.get("file_url"),
        nested.get("url"),
    ]:
        s = normalize_cf_url(cand)
        if not s:
            continue
        if "url=" in s:
            qs = parse_qs(urlparse(s).query)
            inner = normalize_cf_url(unquote((qs.get("url") or [""])[0]))
            if is_allowed_media_url(inner):
                return inner
        if is_allowed_media_url(s) and (".pdf" in s.lower() or "/pdf/" in s.lower()):
            return s
    return ""


def normalize_nt_content_item(item, course_id, parent_folder_id="0"):
    itype = str(item.get("type") or "folder").lower()
    entity_id = str(item.get("entity_id") or item.get("id") or "")
    nested = item.get("data") if isinstance(item.get("data"), dict) else {}
    title = item.get("title") or nested.get("title") or "Untitled"
    thumb = normalize_cf_url(item.get("thumbnail") or nested.get("thumbnail") or "")
    if thumb in ("", " "):
        thumb = ""

    counts = item.get("content_counts") or nested.get("content_counts") or {}
    file_url = normalize_cf_url(item.get("file_url") or nested.get("file_url") or "")
    vdc_id = str(item.get("vdc_id") or nested.get("vdc_id") or "").strip()
    is_youtube = int(item.get("is_youtube") or nested.get("is_youtube") or 0)
    file_type = int(item.get("file_type") or nested.get("file_type") or (1 if itype == "folder" else 2))
    dynamic_link = str(item.get("dynamic_link") or nested.get("dynamic_link") or "").strip()

    yt_id = ""
    if is_youtube == 1 and file_url and not file_url.startswith("http"):
        yt_id = file_url

    is_folder = (itype == "folder" or file_type == 1)
    if is_folder:
        display_thumb = thumb or (YELLOW_FOLDER_ICON if str(parent_folder_id) == "0" else YELLOW_FOLDER_ICON)
        folder_icon = YELLOW_FOLDER_ICON
    else:
        display_thumb = thumb
        folder_icon = ""

    pdf_url = _extract_pdf_url_from_any(item, nested)
    pdf_token = encode_proxy_token(pdf_url) if pdf_url else ""

    return {
        "id": entity_id,
        "entity_id": entity_id,
        "content_id": entity_id,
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
        "vdcId": vdc_id,
        "file_url": file_url,
        "dynamic_link": dynamic_link,
        "pdf_url": pdf_url,
        "protectedPdfToken": pdf_token,
        "has_stream": bool(vdc_id or yt_id or ".m3u8" in file_url.lower()),
    }


def _extract_batches_from_payload(fb):
    rows = []
    if isinstance(fb, dict):
        for bucket in ("new", "old", "trending", "batches", "data"):
            val = fb.get(bucket)
            if isinstance(val, list):
                rows.extend(val)
    elif isinstance(fb, list):
        rows = fb
    out = []
    seen = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        nb = normalize_nt_batch(r)
        key = nb["course_id"] or nb["title"].strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(nb)
    return sort_batches_current_first(out)


def fetch_nt_batches():
    attempt_headers = [
        {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
            "Referer": f"{NT_BASE}/",
        },
        {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
            ),
            "Accept": "*/*",
        },
    ]

    for hdrs in attempt_headers:
        try:
            resp = requests.get(f"{NT_BASE}/batches.json", headers=hdrs, timeout=16)
            resp.raise_for_status()
            batches = _extract_batches_from_payload(sanitize_obj(resp.json()))
            if batches:
                cache_set("nt_batches_last_good", batches)
                return batches
        except Exception as exc:
            print(f"[NT_BATCHES_ERR] {exc}")

    fallback_urls = [
        u.strip()
        for u in [
            os.environ.get("NT_BATCHES_FALLBACK_URL", ""),
            "https://learntopper.pages.dev/api/nt/batches.json",
        ]
        if u and u.strip()
    ]
    for fb_url in fallback_urls:
        try:
            resp = requests.get(fb_url, timeout=15)
            resp.raise_for_status()
            fb_json = sanitize_obj(resp.json())
            batches = _extract_batches_from_payload(fb_json)
            if batches:
                cache_set("nt_batches_last_good", batches)
                return batches
        except Exception as exc:
            print(f"[NT_BATCHES_FB_ERR] url={fb_url} err={exc}")

    last_good = cache_get("nt_batches_last_good", ttl=86400 * 7)
    if last_good:
        return last_good

    # Guaranteed non-empty fallback so Next Topper never shows "No batches found" on 403
    return [
        normalize_nt_batch({
            "id": "264",
            "title": "10TH Abhay Batch 2027 (Without Brahmastra)",
            "thumbnail": "https://dylnd2lqy6eys.cloudfront.net/1770981347/admin_v2/uploads/courses/thumbnail/2653919_125_abhay%2010th%20banner%20app%20without%20brahmastra.png",
            "language": "Hinglish",
        })
    ]


def fetch_nt_overview(course_id):
    cid = clean_course_id(course_id)
    cache_key = f"nt_overview_{cid}"
    cached = cache_get(cache_key, ttl=300)
    if cached is not None:
        return cached
    try:
        raw = nt_api_get({"action": "overview", "course_id": str(cid)})
        sections = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
        content_tab_id = ""
        timetable_images = []
        for sec in sections:
            if not isinstance(sec, dict):
                continue
            stype = str(sec.get("type") or "").lower()
            stitle = str(sec.get("title") or "").lower()
            if stype == "content" and sec.get("tab_id") is not None:
                content_tab_id = str(sec.get("tab_id"))
            if "time table" in stitle or "timetable" in stitle or stype == "extra_overview":
                desc_html = py_html.unescape(str(sec.get("description") or ""))
                for src in re.findall(r'<img[^>]+src=[\"\']([^\"\']+)[\"\']', desc_html, flags=re.I):
                    norm_src = normalize_cf_url(src)
                    if norm_src and norm_src not in timetable_images:
                        timetable_images.append(norm_src)
        payload = {
            "ok": True,
            "success": True,
            "details": {"data": sections},
            "data": sections,
            "content_tab_id": content_tab_id or "275",
            "timetable_images": timetable_images,
            "source": "nt_studybeepro",
        }
        if sections:
            cache_set(cache_key, payload)
        return payload
    except Exception as exc:
        print(f"[NT_OVERVIEW_ERR] cid={cid} err={exc}")
    return {"ok": False, "success": False, "details": {"data": []}, "data": [], "content_tab_id": "275", "timetable_images": []}


def fetch_nt_live(course_id):
    cid = clean_course_id(course_id)
    cache_key = f"nt_live_{cid}"
    cached = cache_get(cache_key, ttl=45)
    if cached is not None:
        return cached
    for hdrs in (
        {"User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36", "Accept": "application/json, */*", "Referer": f"{NT_BASE}/content.html"},
        {"User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36", "Accept": "*/*"},
    ):
        try:
            resp = requests.get(f"{NT_BASE}/live.php", params={"course_id": cid}, headers=hdrs, timeout=14)
            resp.raise_for_status()
            raw = sanitize_obj(resp.json())
            items = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
            payload = {"ok": True, "success": True, "data": items}
            cache_set(cache_key, payload)
            return payload
        except Exception as exc:
            print(f"[NT_LIVE_ERR] cid={cid} err={exc}")
    return {"ok": True, "success": True, "data": []}


def fetch_nt_content(course_id, folder_id="0", limit=100, tab_id="auto", page="1"):
    cid = clean_course_id(course_id)
    fid = str(folder_id or "0").strip()
    tid = str(tab_id or "").strip()
    if not tid or tid.lower() == "auto":
        ov = fetch_nt_overview(cid)
        tid = str(ov.get("content_tab_id") or "275")

    cache_key = f"nt_content_{cid}_{tid}_{fid}_{page}_{limit}"
    cached = cache_get(cache_key, ttl=180)
    if cached is not None:
        return cached, tid

    try:
        raw = nt_api_get({
            "action": "content",
            "course_id": str(cid),
            "tab_id": str(tid),
            "folder_id": fid,
            "page": str(page or "1"),
            "limit": str(limit or "100"),
        })
        rows = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
        items = [normalize_nt_content_item(it, cid, fid) for it in rows if isinstance(it, dict)]
        if items:
            cache_set(cache_key, items)
        return items, tid
    except Exception as exc:
        print(f"[NT_CONTENT_ERR] cid={cid} tid={tid} fid={fid} err={exc}")
    return [], tid


def _build_protected_pdf_response(raw_url, label):
    norm_url = normalize_cf_url(raw_url)
    token = encode_proxy_token(norm_url)
    ts_str = str(int(time.time()))
    msig = make_media_sig(token, ts_str, kind="pdf")
    q_name = quote(label)
    rel_viewer = f"/api/protected/pdf/{token}?viewer=1&name={q_name}&ts={ts_str}&sig={msig}"
    rel_inline = f"/api/protected/pdf/{token}?name={q_name}&ts={ts_str}&sig={msig}"
    rel_dl = f"/api/protected/pdf/{token}?name={q_name}&download=1&ts={ts_str}&sig={msig}"
    origin = backend_origin()
    full_viewer = f"{origin}{rel_viewer}" if origin else rel_viewer
    full_inline = f"{origin}{rel_inline}" if origin else rel_inline
    full_dl = f"{origin}{rel_dl}" if origin else rel_dl
    return {
        "ok": True,
        "success": True,
        "title": label,
        "name": label,
        "kind": "pdf",
        "streamType": "pdf",
        "viewerUrl": full_viewer,
        "url": full_inline,
        "viewUrl": full_inline,
        "fileUrl": full_inline,
        "file_url": full_inline,
        "pdfUrl": full_inline,
        "directUrl": full_inline,
        "downloadUrl": full_dl,
        "protectedPdfToken": token,
    }


def _build_protected_hls_response(hls_url, title="Lecture", thumbnail="", duration=0, doubt_pdf=""):
    norm_url = normalize_cf_url(hls_url)
    token = encode_proxy_token(norm_url)
    ts_str = str(int(time.time()))
    msig = make_media_sig(token, ts_str, kind="stream")
    rel_playlist = f"/api/protected/stream/{token}/playlist.m3u8?ts={ts_str}&sig={msig}"
    origin = backend_origin()
    full_playlist = f"{origin}{rel_playlist}" if origin else rel_playlist

    doubt_viewer = ""
    norm_doubt = normalize_cf_url(doubt_pdf)
    if norm_doubt and is_allowed_media_url(norm_doubt):
        dtok = encode_proxy_token(norm_doubt)
        dmsig = make_media_sig(dtok, ts_str, kind="pdf")
        q_name = quote(clean_pdf_label(f"{title} Notes"))
        rel_dv = f"/api/protected/pdf/{dtok}?viewer=1&name={q_name}&ts={ts_str}&sig={dmsig}"
        doubt_viewer = f"{origin}{rel_dv}" if origin else rel_dv

    return {
        "ok": True,
        "success": True,
        "kind": "hls",
        "type": "hls",
        "title": title,
        "thumbnail": normalize_cf_url(thumbnail),
        "duration": duration or 0,
        "stream_url": full_playlist,
        "streamUrl": full_playlist,
        "hlsUrl": full_playlist,
        "playlistUrl": full_playlist,
        "url": full_playlist,
        "file_url": full_playlist,
        "protectedStreamToken": token,
        "doubt_pdf": doubt_viewer,
    }


def resolve_nt_item(params):
    p = params if isinstance(params, dict) else {}
    raw_url = normalize_cf_url(_pick_nested(p, ["pdf_url", "pdfUrl", "fileUrl", "file_url", "url"]))
    label = clean_pdf_label(_pick_nested(p, ["title", "name"]) or "LERNIX_WITH_SK_Item")
    course_id = clean_course_id(_pick_nested(p, ["course_id", "courseId", "batch_id", "batchId", "cid"]))
    content_id = _pick_nested(p, ["content_id", "contentId", "entity_id", "entityId", "id"])

    if course_id and content_id:
        try:
            mj = nt_mj_get(course_id, content_id)
            detail = mj.get("data") if isinstance(mj, dict) and isinstance(mj.get("data"), dict) else {}
            if detail:
                item_title = sanitize_branding_text(detail.get("title") or label)
                f_url = normalize_cf_url(detail.get("file_url") or detail.get("pdf_url") or detail.get("url") or "")
                is_yt = int(detail.get("is_youtube") or 0)
                dyn_link = str(detail.get("dynamic_link") or "").strip()
                if is_yt == 1 and f_url and not f_url.startswith("http"):
                    return {
                        "ok": True,
                        "success": True,
                        "kind": "youtube",
                        "type": "youtube",
                        "title": item_title,
                        "youtubeId": f_url,
                        "url": f"https://www.youtube.com/watch?v={f_url}",
                        "file_url": f"https://www.youtube.com/watch?v={f_url}",
                    }
                if f_url and is_allowed_media_url(f_url):
                    if ".m3u8" in f_url.lower():
                        return _build_protected_hls_response(
                            f_url,
                            title=item_title,
                            thumbnail=detail.get("thumbnail") or "",
                            duration=detail.get("duration") or 0,
                            doubt_pdf=detail.get("doubt_pdf") or "",
                        )
                    if ".pdf" in f_url.lower() or "/pdf/" in f_url.lower():
                        return _build_protected_pdf_response(f_url, clean_pdf_label(item_title))
                if dyn_link:
                    return {
                        "ok": True,
                        "success": True,
                        "kind": "link",
                        "title": item_title,
                        "external_url": dyn_link,
                        "file_url": dyn_link,
                    }
        except Exception as exc:
            print(f"[NT_MJ_ITEM_ERR] cid={course_id} content_id={content_id} err={exc}")

    if raw_url and is_allowed_media_url(raw_url):
        if ".m3u8" in raw_url.lower():
            return _build_protected_hls_response(raw_url, title=label)
        return _build_protected_pdf_response(raw_url, label)

    return {"ok": False, "success": False, "error": "Item stream/PDF not available"}


def resolve_nt_pdf(params):
    return resolve_nt_item(params)


def resolve_nt_stream(params):
    return resolve_nt_item(params)


# ==============================================================================
# STATIC, FAVICON, HEALTH & SESSION CHALLENGE ROUTES
# ==============================================================================
@app.route("/")
def serve_index():
    return send_from_directory(".", "index.html")


@app.route("/favicon.ico")
@app.route("/apple-touch-icon.png")
@app.route("/favicon-16x16.png")
@app.route("/favicon-32x32.png")
@app.route("/android-chrome-192x192.png")
@app.route("/android-chrome-512x512.png")
def serve_brand_icons():
    fname = request.path.lstrip("/")
    if os.path.exists(fname):
        return send_from_directory(".", fname)
    return Response(status=404)


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "brand": "LERNIX WITH SK",
        "developer": "Suhail Khan",
        "pw_suite": "b2",
        "nt_source": "nt_studybeepro",
        "nt_base": NT_BASE,
    })


@app.route("/api/challenge", methods=["POST"])
def api_challenge():
    ip = _client_ip()
    if _is_ip_cooled_down(ip) or not _rate_allow(f"chal:{ip}", 90, 60):
        return jsonify({"error": "Rate limit exceeded"}), 429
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
# ENCRYPTED GATEWAY (PW B2 + LEARN TOPPER)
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
    ip = _client_ip()
    if _is_ip_cooled_down(ip) or not _rate_allow(f"gw:{ip}", 420, 60):
        return jsonify({"error": "Rate limit exceeded"}), 429
    if not hmac.compare_digest(expected_sig, sig):
        _record_auth_fail(ip)
        return jsonify({"error": "Signature mismatch"}), 403
    if not _consume_nonce_once(f"{tok}:{nonce}", ttl=600):
        _record_auth_fail(ip)
        return jsonify({"error": "Replay detected"}), 403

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
            if resp.status_code in (401, 403):
                return {"ok": False, "success": False, "error": f"PW session expired ({resp.status_code}). Update PW_COOKIES on Render."}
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
        if resp.status_code in (401, 403):
            return {"ok": False, "success": False, "error": f"PW auth failed ({resp.status_code}) for batch {batch_id}."}
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        batch = data.get("batch") if isinstance(data, dict) and isinstance(data.get("batch"), dict) else {}
        if not batch and isinstance(data, dict):
            batch = data.get("data") if isinstance(data.get("data"), dict) else dict(data)

        subjects = extract_list_any(batch, ["subjects", "topics", "chapters", "items", "data"])
        if not subjects and isinstance(data, dict):
            subjects = extract_list_any(data, ["subjects", "topics", "chapters", "items"])

        clean_subjects = []
        notices_subjects = []
        for s in subjects:
            if not isinstance(s, dict):
                continue
            nm = str(s.get("name") or s.get("title") or "").strip().lower()
            sl = str(s.get("slug") or "").strip().lower()
            if nm == "notices" or sl.startswith("notices"):
                notices_subjects.append(s)
            else:
                clean_subjects.append(s)

        batch["subjects"] = clean_subjects if clean_subjects else subjects
        batch["_noticesSubjects"] = notices_subjects
        payload = {"ok": True, "success": True, "batch": batch}
        if batch.get("subjects"):
            cache_set(cache_key, payload)
        return payload

    if action == "pw_b2_live":
        batch_id = str(params.get("batch_id", "")).strip()
        resp = pw_session.get(f"{PW_B2_BASE}/api/b2/batch/{batch_id}/live", timeout=15)
        if resp.status_code in (401, 403):
            return {"ok": False, "success": False, "error": f"PW auth failed ({resp.status_code}) for live classes."}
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
        auth_err = ""
        id_candidates = list(dict.fromkeys([c for c in [subject_id, alt_id, slug, batch_id] if c]))

        for cid in id_candidates:
            for param_name in ("subjectId", "id", "topicId", "topic_id"):
                try:
                    resp = pw_session.get(
                        f"{PW_B2_BASE}/api/b2/batch/{batch_id}/topics",
                        params={param_name: cid},
                        timeout=20,
                    )
                except Exception as exc:
                    print(f"[PW_TOPICS_REQ_ERR] batch={batch_id} {param_name}={cid} err={exc}")
                    continue
                if resp.status_code in (401, 403):
                    auth_err = f"PW auth failed ({resp.status_code})."
                    continue
                if not resp.ok:
                    continue
                try:
                    data = sanitize_obj(resp.json())
                except Exception:
                    continue
                raw = extract_list_any(data, ["folders", "topics", "chapters", "subjects", "items", "data"])
                if raw:
                    folders = raw
                    break
            if folders:
                break

        if not folders and auth_err:
            return {"ok": False, "success": False, "folders": [], "error": auth_err}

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
        auth_err = ""
        used_sid = subject_id
        type_candidates = list(dict.fromkeys([
            ctype,
            "videos" if ctype in ("lectures", "lecture") else ctype,
            "notes" if ctype in ("pdf", "pdfs") else ctype,
            "exercises" if ctype in ("dpp", "dpps") else ctype,
        ]))

        for cid in list(dict.fromkeys([x for x in [subject_id, alt_id, batch_id] if x])):
            for t_val in type_candidates:
                try:
                    resp = pw_session.get(
                        f"{PW_B2_BASE}/api/b2/batch/{batch_id}/topic-content",
                        params={
                            "subjectId": cid,
                            "topicId": topic_id,
                            "type": t_val,
                            "page": page,
                        },
                        timeout=22,
                    )
                except Exception as exc:
                    print(f"[PW_TC_REQ_ERR] batch={batch_id} sid={cid} tid={topic_id} type={t_val} err={exc}")
                    continue
                if resp.status_code in (401, 403):
                    auth_err = f"PW auth failed ({resp.status_code})."
                    continue
                if not resp.ok:
                    continue
                try:
                    data = sanitize_obj(resp.json())
                except Exception:
                    continue
                raw = extract_list_any(
                    data,
                    ["lectures", "items", "contents", "videos", "notes", "exercises", "data"],
                )
                if raw:
                    lectures = raw
                    used_sid = cid
                    break
            if lectures:
                break

        if not lectures and auth_err:
            return {"ok": False, "success": False, "lectures": [], "error": auth_err}

        origin = backend_origin()
        ts_str = str(int(time.time()))
        for lec in lectures:
            if not isinstance(lec, dict):
                continue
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
                if not isinstance(att, dict):
                    continue
                raw_pdf = (
                    att.get("rawUrl")
                    or att.get("proxyUrl")
                    or att.get("downloadUrl")
                    or att.get("url")
                    or ""
                )
                if raw_pdf:
                    norm_pdf = normalize_upstream_url(raw_pdf)
                    ptok = encode_proxy_token(norm_pdf)
                    msig = make_media_sig(ptok, ts_str, kind="pdf")
                    att_label = clean_pdf_label(att.get("title") or lec.get("title") or "LERNIX_WITH_SK_Document")
                    att_title = quote(att_label)
                    rel_viewer = f"/api/protected/pdf/{ptok}?viewer=1&name={att_title}&ts={ts_str}&sig={msig}"
                    rel_view = f"/api/protected/pdf/{ptok}?name={att_title}&ts={ts_str}&sig={msig}"
                    rel_dl = f"/api/protected/pdf/{ptok}?name={att_title}&download=1&ts={ts_str}&sig={msig}"
                    att["title"] = att_label
                    att["protectedPdfToken"] = ptok
                    att["viewerUrl"] = f"{origin}{rel_viewer}" if origin else rel_viewer
                    att["viewUrl"] = f"{origin}{rel_view}" if origin else rel_view
                    att["downloadUrl"] = f"{origin}{rel_dl}" if origin else rel_dl
                att.pop("rawUrl", None)
                att.pop("proxyUrl", None)
                att.pop("url", None)

        payload = {"ok": True, "success": True, "lectures": lectures}
        if lectures:
            cache_set(cache_key, payload)
        return payload

    # -------------------- NEXT TOPPER (NT.STUDYBEEPRO.SITE) --------------------
    if action == "batches":
        cached = cache_get("nt_batches_v2", ttl=240)
        if cached is not None and cached.get("batches"):
            return cached
        rows = fetch_nt_batches()
        payload = {"ok": True, "success": True, "batches": rows}
        if rows:
            cache_set("nt_batches_v2", payload)
        return payload

    if action == "details":
        course_id = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_nt_overview(course_id)

    if action == "live":
        course_id = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_nt_live(course_id)

    if action in ("content", "folders"):
        course_id = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        folder_id = _pick_nested(params, ["folder_id", "folderId", "parent_id", "parentId"]) or "0"
        limit = int(params.get("limit") or 100)
        tab_id = str(params.get("tab_id") or "auto")
        page = str(params.get("page") or "1")
        items, used_tid = fetch_nt_content(
            course_id,
            folder_id=folder_id,
            limit=limit,
            tab_id=tab_id,
            page=page,
        )
        return {
            "ok": True,
            "success": True,
            "tab_id_used": used_tid,
            "content": {"data": items},
            "items": items,
            "folder_icon": YELLOW_FOLDER_ICON,
        }

    if action in ("item", "pdf", "stream"):
        return resolve_nt_item(params)

    # -------------------- MISSION JEET (INDEPENDENT) --------------------
    if action == "mj_batches":
        return _mj_fetch_batches()

    if action == "mj_overview":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return _mj_fetch_overview(cid)

    if action == "mj_content":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        tid = _pick_nested(params, ["tab_id", "tabId"])
        fid = _pick_nested(params, ["folder_id", "folderId", "parent_id", "parentId"]) or "0"
        page = str(params.get("page") or "1")
        limit = str(params.get("limit") or "100")
        return _mj_fetch_content(cid, tid, folder_id=fid, page=page, limit=limit)

    if action == "mj_item":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        ctid = _pick_nested(params, ["content_id", "contentId", "entity_id", "entityId", "id"])
        return _mj_fetch_item(cid, ctid)

    return {"ok": False, "error": "Unknown gateway action"}



# ==============================================================================
# MISSION JEET HELPERS (INDEPENDENT MODULE)
# ==============================================================================
def _mj_normalize_batch(row, session_tag="latest"):
    if not isinstance(row, dict):
        return None
    bid = str(row.get("id") or row.get("course_id") or "").strip()
    title = sanitize_branding_text(row.get("title") or row.get("name") or "Mission Jeet Batch")
    thumb = str(row.get("thumbnail") or row.get("previewImage") or "").strip()
    return {
        "id": bid,
        "course_id": bid,
        "title": title,
        "name": title,
        "thumbnail": thumb,
        "previewImage": thumb,
        "language": row.get("language") or "Hinglish",
        "session": session_tag,
        "provider": "mission_jeet",
    }


def _mj_fetch_batches():
    cached = cache_get("mj_batches_v1", ttl=240)
    if cached is not None:
        return cached
    resp = mj_session.get(f"{MJ_BASE}/batches.json", timeout=18)
    resp.raise_for_status()
    raw = sanitize_obj(resp.json())
    out = []
    seen = set()
    if isinstance(raw, dict):
        for bucket, tag in (("new", "latest"), ("trending", "latest"), ("old", "old")):
            for r in (raw.get(bucket) or []):
                nb = _mj_normalize_batch(r, tag)
                if nb and nb["id"] and nb["id"] not in seen:
                    seen.add(nb["id"])
                    out.append(nb)
    elif isinstance(raw, list):
        for r in raw:
            nb = _mj_normalize_batch(r, "latest")
            if nb and nb["id"] and nb["id"] not in seen:
                seen.add(nb["id"])
                out.append(nb)
    payload = {"ok": True, "success": True, "batches": out}
    if out:
        cache_set("mj_batches_v1", payload)
    return payload


def _mj_fetch_overview(course_id):
    cid = str(course_id or "").strip()
    cache_key = f"mj_overview_{cid}"
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached
    resp = mj_session.get(f"{MJ_BASE}/api.php", params={"action": "overview", "course_id": cid}, timeout=18)
    resp.raise_for_status()
    raw = sanitize_obj(resp.json())
    sections = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []

    title = f"Mission Jeet Batch {cid}"
    thumb = ""
    desc_parts = []
    packages = []
    tabs = []

    for sec in sections:
        if not isinstance(sec, dict):
            continue
        stype = str(sec.get("type") or "").lower()
        if stype == "content" and sec.get("tab_id") is not None:
            tabs.append({
                "tab_id": str(sec.get("tab_id")),
                "title": sanitize_branding_text(sec.get("title") or "Content"),
                "type": stype,
            })
        elif stype == "overview":
            for block in (sec.get("data") or []):
                if not isinstance(block, dict):
                    continue
                ltype = str(block.get("layout_type") or "").lower()
                ldata = block.get("layout_data") or []
                if ltype == "packages" and isinstance(ldata, list):
                    for pkg in ldata:
                        if isinstance(pkg, dict) and pkg.get("id"):
                            packages.append({
                                "id": str(pkg.get("id")),
                                "title": sanitize_branding_text(pkg.get("title") or "Sub Batch"),
                                "thumbnail": pkg.get("thumbnail") or "",
                            })
                elif isinstance(ldata, list):
                    for entry in ldata:
                        if not isinstance(entry, dict):
                            continue
                        if entry.get("title") and ltype == "details":
                            title = sanitize_branding_text(entry.get("title"))
                        if entry.get("thumbnail") and not thumb:
                            thumb = entry.get("thumbnail")
                        if entry.get("description"):
                            txt = re.sub(r"<[^>]+>", " ", py_html.unescape(str(entry.get("description"))))
                            txt = re.sub(r"\s+", " ", txt).strip()
                            if txt:
                                desc_parts.append(txt)

    payload = {
        "ok": True,
        "success": True,
        "course_id": cid,
        "title": title,
        "thumbnail": thumb,
        "description": "\n\n".join(desc_parts) or "Mission Jeet structured batch.",
        "packages": packages,
        "tabs": tabs,
        "raw_data": sections,
    }
    cache_set(cache_key, payload)
    return payload


def _mj_fetch_content(course_id, tab_id, folder_id="0", page="1", limit="100"):
    cid = str(course_id or "").strip()
    tid = str(tab_id or "").strip()
    fid = str(folder_id or "0").strip()
    cache_key = f"mj_content_{cid}_{tid}_{fid}_{page}"
    cached = cache_get(cache_key, ttl=180)
    if cached is not None:
        return cached

    resp = mj_session.get(
        f"{MJ_BASE}/api.php",
        params={
            "action": "content",
            "course_id": cid,
            "tab_id": tid,
            "folder_id": fid,
            "page": str(page or "1"),
            "limit": str(limit or "100"),
        },
        timeout=20,
    )
    resp.raise_for_status()
    raw = sanitize_obj(resp.json())
    rows = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []

    items = []
    for it in rows:
        if not isinstance(it, dict):
            continue
        itype = str(it.get("type") or "file").lower()
        eid = str(it.get("entity_id") or it.get("id") or "")
        nested = it.get("data") if isinstance(it.get("data"), dict) else {}
        title = sanitize_branding_text(it.get("title") or nested.get("title") or "Untitled")
        counts = nested.get("content_counts") or it.get("content_counts") or {}
        thumb = str(nested.get("thumbnail") or it.get("thumbnail") or "").strip()
        if thumb in ("", " "):
            thumb = ""
        file_url = str(nested.get("file_url") or it.get("file_url") or "").strip()
        vdc_id = str(nested.get("vdc_id") or it.get("vdc_id") or "").strip()
        file_type = int(nested.get("file_type") or it.get("file_type") or (1 if itype == "folder" else 2))
        test_type = str(nested.get("type") or "").strip()

        items.append({
            "id": eid,
            "entity_id": eid,
            "content_id": eid,
            "course_id": cid,
            "tab_id": tid,
            "type": itype,
            "test_type": test_type,
            "file_type": file_type,
            "title": title,
            "thumbnail": thumb,
            "content_counts": counts,
            "vdc_id": vdc_id,
            "file_url": file_url,
            "is_locked": int(nested.get("is_locked") or 0),
            "duration": nested.get("duration") or 0,
        })

    payload = {"ok": True, "success": True, "items": items}
    cache_set(cache_key, payload)
    return payload


def _mj_fetch_item(course_id, content_id):
    cid = str(course_id or "").strip()
    ctid = str(content_id or "").strip()
    cache_key = f"mj_item_{cid}_{ctid}"
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached

    detail = {}
    try:
        r = mj_session.get(f"{MJ_BASE}/mj.php", params={"content_id": ctid, "course_id": cid}, timeout=18)
        if r.ok:
            j = sanitize_obj(r.json())
            if isinstance(j, dict) and isinstance(j.get("data"), dict):
                detail = j["data"]
    except Exception as exc:
        print(f"[MJ_PHP_ERR] cid={cid} content_id={ctid} err={exc}")

    if not detail:
        for act in ("content_details", "item", "details"):
            try:
                r = mj_session.get(f"{MJ_BASE}/api.php", params={"action": act, "content_id": ctid, "course_id": cid}, timeout=15)
                if r.ok:
                    j = sanitize_obj(r.json())
                    if isinstance(j, dict) and isinstance(j.get("data"), dict):
                        detail = j["data"]
                        break
            except Exception:
                continue

    title = sanitize_branding_text(detail.get("title") or detail.get("test_name") or "Mission Jeet Item")
    thumb = str(detail.get("thumbnail") or "").strip()
    file_url = str(detail.get("file_url") or detail.get("pdf_url") or detail.get("url") or "").strip()
    doubt_pdf = str(detail.get("doubt_pdf") or "").strip()
    duration = detail.get("duration") or 0

    origin = backend_origin()
    ts_str = str(int(time.time()))
    stream_url = ""
    stream_token = ""
    pdf_token = ""
    viewer_url = ""
    download_url = ""
    kind = "unknown"

    if file_url and is_allowed_media_url(file_url):
        if ".m3u8" in file_url.lower() or detail.get("vdc_id"):
            kind = "hls"
            stream_token = encode_proxy_token(file_url)
            msig = make_media_sig(stream_token, ts_str, kind="stream")
            rel_pl = f"/api/protected/stream/{stream_token}/playlist.m3u8?ts={ts_str}&sig={msig}"
            stream_url = f"{origin}{rel_pl}" if origin else rel_pl
        elif ".pdf" in file_url.lower():
            kind = "pdf"
            pdf_token = encode_proxy_token(file_url)
            msig = make_media_sig(pdf_token, ts_str, kind="pdf")
            q_name = quote(clean_pdf_label(title))
            rel_v = f"/api/protected/pdf/{pdf_token}?viewer=1&name={q_name}&ts={ts_str}&sig={msig}"
            rel_d = f"/api/protected/pdf/{pdf_token}?download=1&name={q_name}&ts={ts_str}&sig={msig}"
            viewer_url = f"{origin}{rel_v}" if origin else rel_v
            download_url = f"{origin}{rel_d}" if origin else rel_d

    doubt_pdf_viewer = ""
    if doubt_pdf and is_allowed_media_url(doubt_pdf):
        dtok = encode_proxy_token(doubt_pdf)
        dmsig = make_media_sig(dtok, ts_str, kind="pdf")
        q_name = quote(clean_pdf_label(f"{title} Notes"))
        rel_dv = f"/api/protected/pdf/{dtok}?viewer=1&name={q_name}&ts={ts_str}&sig={dmsig}"
        doubt_pdf_viewer = f"{origin}{rel_dv}" if origin else rel_dv

    payload = {
        "ok": True,
        "success": True,
        "kind": kind,
        "title": title,
        "thumbnail": thumb,
        "duration": duration,
        "stream_url": stream_url,
        "protectedStreamToken": stream_token,
        "protectedPdfToken": pdf_token,
        "viewerUrl": viewer_url,
        "downloadUrl": download_url,
        "doubt_pdf": doubt_pdf_viewer,
    }
    cache_set(cache_key, payload)
    return payload

# ==============================================================================
# PROTECTED HLS PLAYLIST, SEGMENT & PDF PROXY ROUTES (HMAC + ORIGIN LOCKED)
# ==============================================================================
@app.route("/api/protected/stream/<token>/playlist.m3u8", methods=["GET", "HEAD"])
def proxy_protected_playlist(token):
    if not verify_media_access(token, kind="stream", max_age=1800):
        return Response("Unauthorized stream access", status=403)

    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid stream token", status=400)

    if request.method == "HEAD":
        return Response(status=200, content_type="application/vnd.apple.mpegurl", headers=_add_cors_media_headers({}))

    try:
        client = mj_session if 'missionjeet.site' in urlparse(target_url).netloc.lower() else (nt_session if is_nt_media_url(target_url) else pw_session)
        upstream = client.get(target_url, timeout=20)
        if not upstream.ok:
            print(f"[HLS_UPSTREAM_ERR] status={upstream.status_code} host={urlparse(target_url).netloc}")
            return Response(f"Upstream HLS {upstream.status_code}", status=502)

        body = upstream.text
        base_url = upstream.url
        origin = backend_origin()
        ts_str = str(int(time.time()))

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
                        msig = make_media_sig(tok, ts_str, kind="stream")
                        return f'URI="{origin}/api/protected/stream/{tok}/playlist.m3u8?ts={ts_str}&sig={msig}"'
                    seg_sig = make_media_sig(tok, ts_str, kind="segment")
                    return f'URI="{origin}/api/protected/segment/{tok}?ts={ts_str}&sig={seg_sig}"'

                rewritten.append(re.sub(r'URI="([^"]+)"', repl_uri, line))
                continue

            abs_line = urljoin(base_url, stripped)
            tok = encode_proxy_token(abs_line)
            if ".m3u8" in abs_line.lower():
                msig = make_media_sig(tok, ts_str, kind="stream")
                rewritten.append(f"{origin}/api/protected/stream/{tok}/playlist.m3u8?ts={ts_str}&sig={msig}")
            else:
                seg_sig = make_media_sig(tok, ts_str, kind="segment")
                rewritten.append(f"{origin}/api/protected/segment/{tok}?ts={ts_str}&sig={seg_sig}")

        headers = _add_cors_media_headers({
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "X-Content-Type-Options": "nosniff",
        })
        return Response(
            "\n".join(rewritten) + "\n",
            status=200,
            content_type="application/vnd.apple.mpegurl",
            headers=headers,
        )
    except Exception as exc:
        print(f"[HLS_PROXY_ERR] {exc}")
        return Response(f"Stream proxy error: {str(exc)}", status=502)


@app.route("/api/protected/segment/<token>", methods=["GET", "HEAD"])
def proxy_protected_segment(token):
    if not verify_media_access(token, kind="segment", max_age=3600):
        return Response("Unauthorized segment access", status=403)

    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid segment token", status=400)

    if request.method == "HEAD":
        return Response(status=200, content_type="video/mp2t", headers=_add_cors_media_headers({}))

    try:
        client = mj_session if 'missionjeet.site' in urlparse(target_url).netloc.lower() else (nt_session if is_nt_media_url(target_url) else pw_session)
        req_headers = {}
        if request.headers.get("Range"):
            req_headers["Range"] = request.headers["Range"]
        upstream = client.get(target_url, headers=req_headers, stream=True, timeout=25)
        if not upstream.ok:
            print(f"[SEG_UPSTREAM_ERR] status={upstream.status_code} host={urlparse(target_url).netloc}")
            return Response(f"Upstream segment {upstream.status_code}", status=502)

        ctype = upstream.headers.get("Content-Type", "video/mp2t")

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        headers = _add_cors_media_headers({
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        })
        return Response(generate(), status=200, content_type=ctype, headers=headers)
    except Exception as exc:
        print(f"[SEG_PROXY_ERR] {exc}")
        return Response(f"Segment error: {str(exc)}", status=502)


@app.route("/api/protected/pdf/<token>", methods=["GET", "HEAD"])
def proxy_protected_pdf(token):
    if not verify_media_access(token, kind="pdf", allow_iframe_referer=True, max_age=1800):
        return Response("Unauthorized PDF access", status=403)

    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid PDF token", status=400)

    as_download = request.args.get("download", "0") == "1"
    as_viewer = request.args.get("viewer", "0") == "1"
    label = clean_pdf_label(request.args.get("name", "LERNIX_WITH_SK_Document"))
    safe_file = f"{re.sub(r'[^A-Za-z0-9._-]+', '_', label)}.pdf"
    escaped_label = py_html.escape(label)

    if as_viewer and not as_download and request.method == "GET":
        origin = backend_origin()
        ts_str = str(int(time.time()))
        msig = make_media_sig(token, ts_str, kind="pdf")
        inline_url = f"{origin}/api/protected/pdf/{quote(token)}?name={quote(label)}&ts={ts_str}&sig={msig}"
        html = f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=3">
<meta name="robots" content="noindex,nofollow,noarchive">
<title>{escaped_label}</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"></script>
<style>
  *{{box-sizing:border-box}}
  html,body{{margin:0;padding:0;width:100%;min-height:100%;background:#0b0f19;color:#fff;font-family:system-ui,sans-serif;user-select:none;-webkit-user-select:none}}
  #status{{padding:28px 16px;text-align:center;font-size:14px;color:#94a3b8;font-weight:600}}
  #pages{{display:flex;flex-direction:column;align-items:center;gap:10px;padding:10px 8px 24px}}
  canvas{{max-width:100%;height:auto !important;border-radius:6px;box-shadow:0 4px 18px rgba(0,0,0,0.55);background:#fff;display:block}}
</style></head>
<body oncontextmenu="return false">
  <div id="status">Loading {escaped_label}...</div>
  <div id="pages"></div>
  <script>
    (async function() {{
      const pdfUrl = {json.dumps(inline_url)};
      const statusEl = document.getElementById('status');
      const pagesEl = document.getElementById('pages');
      try {{
        if (!window.pdfjsLib) throw new Error('PDF engine unavailable');
        pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
        const loadingTask = pdfjsLib.getDocument({{ url: pdfUrl, withCredentials: false }});
        const pdf = await loadingTask.promise;
        statusEl.textContent = pdf.numPages + ' Pages';
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const containerW = Math.max(280, Math.min(window.innerWidth - 16, 820));
        for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {{
          const page = await pdf.getPage(pageNum);
          const unscaled = page.getViewport({{ scale: 1 }});
          const scale = (containerW / unscaled.width) * dpr;
          const viewport = page.getViewport({{ scale }});
          const canvas = document.createElement('canvas');
          const ctx = canvas.getContext('2d');
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          canvas.style.width = Math.floor(viewport.width / dpr) + 'px';
          pagesEl.appendChild(canvas);
          await page.render({{ canvasContext: ctx, viewport }}).promise;
        }}
        statusEl.style.display = 'none';
      }} catch (err) {{
        statusEl.innerHTML = 'Opening PDF...';
        const emb = document.createElement('iframe');
        emb.src = pdfUrl + '#toolbar=0&navpanes=0';
        emb.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;border:0;background:#111;';
        document.body.appendChild(emb);
      }}
    }})();
  </script>
</body></html>"""
        return Response(
            html,
            status=200,
            content_type="text/html; charset=utf-8",
            headers=_add_cors_media_headers({"Cache-Control": "private, no-store, no-cache, must-revalidate"}),
        )

    disp = (
        f'attachment; filename="{safe_file}"'
        if as_download
        else f'inline; filename="{safe_file}"'
    )
    base_headers = _add_cors_media_headers({
        "Content-Disposition": disp,
        "Cache-Control": "private, no-store, no-cache, must-revalidate",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
        "Accept-Ranges": "bytes",
    })

    if request.method == "HEAD":
        return Response(status=200, content_type="application/pdf", headers=base_headers)

    try:
        client = mj_session if 'missionjeet.site' in urlparse(target_url).netloc.lower() else (nt_session if is_nt_media_url(target_url) else pw_session)
        req_headers = {}
        if request.headers.get("Range"):
            req_headers["Range"] = request.headers["Range"]
        upstream = client.get(target_url, headers=req_headers, stream=True, timeout=30)
        if not upstream.ok:
            print(f"[PDF_UPSTREAM_ERR] status={upstream.status_code} host={urlparse(target_url).netloc}")
            return Response(f"Upstream PDF {upstream.status_code}", status=502)

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        return Response(generate(), status=200, content_type="application/pdf", headers=base_headers)
    except Exception as exc:
        print(f"[PDF_PROXY_ERR] {exc}")
        return Response(f"PDF proxy error: {str(exc)}", status=502)


@app.route("/api/download-pdf", methods=["GET"])
def proxy_nt_pdf_download():
    raw_url = unquote(request.args.get("url", "").strip())
    label = clean_pdf_label(request.args.get("title", "LERNIX_WITH_SK_Notes"))
    if not is_allowed_media_url(raw_url):
        return Response("Invalid URL", status=400)
    safe_file = f"{re.sub(r'[^A-Za-z0-9._-]+', '_', label)}.pdf"
    try:
        upstream = nt_session.get(raw_url, stream=True, timeout=30)
        upstream.raise_for_status()

        def generate():
            for chunk in upstream.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk

        headers = _add_cors_media_headers({
            "Content-Disposition": f'attachment; filename="{safe_file}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        })
        return Response(generate(), status=200, content_type="application/pdf", headers=headers)
    except Exception as exc:
        return Response(f"Download error: {str(exc)}", status=502)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
