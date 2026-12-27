import os
import re
import time
import hmac
import hashlib
import base64
import json
import secrets
import html as py_html
from urllib.parse import urljoin, quote, unquote, urlparse, urlunparse, parse_qs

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

# Primary Next Topper (NT) API: studyfarm.cv
NT_PRIMARY_BASE = os.environ.get(
    "NT_PRIMARY_BASE",
    "https://studyfarm.cv/api/nt",
).rstrip("/")

# Fallback NT sources (used automatically if studyfarm.cv fails or blocks)
NT_WORKER_BASE = os.environ.get(
    "NT_WORKER_BASE",
    "https://nt.learn-topper.workers.dev",
).rstrip("/")

NT_BATCHES_FALLBACK_URL = os.environ.get(
    "NT_BATCHES_FALLBACK_URL",
    "https://learntopper.pages.dev/api/nt/batches.json",
).strip()

NT_THUMB_LIVE_BASE = os.environ.get(
    "NT_API_BASE",
    "https://studyhulk.ai.studio",
).rstrip("/")

ALLOWED_MEDIA_HOSTS = {
    "studyfarm.cv",
    "admin.nexttoppers.com",
    "dylnd2lqy6eys.cloudfront.net",
    "dxixtlyravvxx.cloudfront.net",
    "dbil3go8szhu6.cloudfront.net",
    "d2s4bvj9txf5k0.cloudfront.net",
    "dulae92u7241v.cloudfront.net",
    "d1ji5qpleqhfrc.cloudfront.net",
    "d1d34p8vz63oiq.cloudfront.net",
    "pwgbstudy.ai.studio",
    "studyhulkxpw.ai.studio",
    "nt.studybeepro.site",
    "studyhulk.ai.studio",
    "nt.learn-topper.workers.dev",
    "learntopper.pages.dev",
    "selectionwaylive.hranker.com",
    "d3bm89755p4n0h.cloudfront.net",
    "missionjeet.site",
    "snf.studybeepro.site",
    "appx-content-v2.classx.co.in",
    "static-db-v2.appx.co.in",
    "transcoded-videos-v2.classx.co.in",
    "transcoded-videos-v3.classx.co.in",
    "transcoded-videos.classx.co.in",
    "liveclasses-2.classx.co.in",
    "iframeplayer.classx.co.in",
    "static.pw.live",
    "cdn.lrnt1.workers.dev",
    "p-w-ar2.pages.dev",
    "rarestudy.github.io",
    "d2.qbg-s1.de5.net",
    "stream-next.ai.studio",
    "d2bps9p1kiy4ka.cloudfront.net",
    "vidyagram.studybeepro.site",
    "vidyagram-recorded.b-cdn.net",
    "vidyagram-private-assets.b-cdn.net",
    "hranker-server-v2.b-cdn.net",
    "assets.hranker.org",
    "i.ytimg.com",
    "swstudyhulk.edgeone.dev",
    "selectionwayserver.hranker.com",
    "selectionwayserver.hranker.org",
    "selectionwayrecordedmp4.hranker.com",
    "hranker-node.s3.ap-south-1.amazonaws.com",
    "vibrante.studybeepro.site",
    "vibrant.studybeepro.site",
    "rwa.studybeepro.site",
    "yes.studybeepro.site",
    "media-legacy.rojgarwithankit.co.in",
    "api-prod.rojgarwithankit.co.in",
    "static-db.appx.co.in",
    "transcoded-videos-legacy.classx.co.in",
    "appx-transcoded-videos-mcdn.akamai.net.in",
    "appxcontent-mcdn.akamai.net.in",
    "appx-wsb-gcp.akamai.net.in",
    "appxcontent.kaxa.in",
    "appxcontent.securevideo.in",
}

YELLOW_FOLDER_ICON = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<path fill='%23f5b700' d='M6 16c0-2.8 2.2-5 5-5h14l5 6h23c2.8 0 5 2.2 5 5v26c0 2.8-2.2 5-5 5H11c-2.8 0-5-2.2-5-5V16z'/>"
    "<path fill='%23ffd43b' d='M6 23h52v22c0 2.8-2.2 5-5 5H11c-2.8 0-5-2.2-5-5V23z'/>"
    "</svg>"
)

_INVALID_VALS = {"", "null", "undefined", "none", "nan"}
_UA_MOBILE = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)

pw_headers = {
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Referer": f"{PW_B2_BASE}/study/batches-2",
    "Origin": PW_B2_BASE,
}
if PW_COOKIES:
    pw_headers["Cookie"] = PW_COOKIES

pw_session = requests.Session()
pw_session.headers.update(pw_headers)

sf_session = requests.Session()
sf_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
})

nt_session = requests.Session()
nt_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "*/*",
    "Referer": f"{NT_WORKER_BASE}/",
})

# Clean CDN session without foreign Referer (prevents CloudFront 403)
cdn_session = requests.Session()
cdn_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "*/*",
})

_CACHE = {}
_MEDIA_CACHE = {}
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


def media_cache_get(key, ttl=90):
    item = _MEDIA_CACHE.get(key)
    if not item:
        return None
    ts, ctype, data = item
    if time.time() - ts > ttl:
        _MEDIA_CACHE.pop(key, None)
        return None
    return ctype, data


def media_cache_set(key, ctype, data):
    if len(_MEDIA_CACHE) > 36:
        oldest = sorted(_MEDIA_CACHE.items(), key=lambda x: x[1][0])[:12]
        for k, _ in oldest:
            _MEDIA_CACHE.pop(k, None)
    _MEDIA_CACHE[key] = (time.time(), ctype, data)


# ==============================================================================
# CRYPTO, ORIGIN LOCK & SANITIZATION HELPERS
# ==============================================================================
def safe_encode_media_url(url):
    """Safely percent-encode spaces & Unicode (e.g. Hindi PDF names) while preserving // and query params."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
        encoded_path = quote(unquote(parsed.path), safe="/:@!$&'()*+,;=-._~")
        return urlunparse((
            parsed.scheme,
            parsed.netloc,
            encoded_path,
            parsed.params,
            parsed.query,
            parsed.fragment,
        ))
    except Exception:
        return raw


def derive_xor_key(tok, ts, nonce):
    sk = _session_signing_secret(tok)
    material = f"{sk}:{tok}:{ts}:{nonce}".encode("utf-8")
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
            return decoded
    except Exception as exc:
        print(f"[TOKEN_DECODE_ERR] {exc}")
    return None


def make_media_sig(token, ts_str, kind="media"):
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"MEDIA:{kind}:{token}:{ts_str}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:28]


def _is_trusted_request_source():
    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    referer = (request.headers.get("Referer") or "").strip()
    if origin:
        return origin in ALLOWED_ORIGINS
    if referer:
        parsed_ref = urlparse(referer)
        ref_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/")
        return ref_origin in ALLOWED_ORIGINS
    return False


def _verify_signed_query(token, kind, max_age):
    ts_q = request.args.get("ts", "").strip()
    sig_q = request.args.get("sig", "").strip()
    st_q = request.args.get("st", "").strip()
    if not (ts_q and sig_q):
        return False
    try:
        ts_int = int(ts_q)
        if abs(int(time.time()) - ts_int) > max_age:
            return False
        secrets_to_try = [SECRET_KEY]
        if st_q and verify_challenge_token(st_q):
            secrets_to_try.append(_session_signing_secret(st_q))
        for sec in secrets_to_try:
            for cand_kind in (kind, "stream", "segment", "pdf", "dl", "media"):
                expected = hmac.new(
                    sec.encode("utf-8"),
                    f"MEDIA:{cand_kind}:{token}:{ts_q}".encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()[:28]
                if hmac.compare_digest(expected, sig_q):
                    return True
    except ValueError:
        return False
    return False


def verify_media_access(token, kind="media", allow_iframe_referer=False, max_age=86400):
    ip = _client_ip()
    if _is_ip_cooled_down(ip):
        return False

    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    referer = (request.headers.get("Referer") or "").strip()

    if origin and origin not in ALLOWED_ORIGINS:
        _record_auth_fail(ip, threshold=6, cooldown_sec=300)
        return False

    if referer:
        parsed_ref = urlparse(referer)
        ref_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/")
        if ref_origin and ref_origin not in ALLOWED_ORIGINS:
            _record_auth_fail(ip, threshold=6, cooldown_sec=300)
            return False

    # Mandatory SECRET_KEY HMAC signature check so nobody can forge/use media URLs without the secret key
    if _verify_signed_query(token, kind, max_age):
        return True

    if origin in ALLOWED_ORIGINS and request.method in ("HEAD", "OPTIONS"):
        return True

    _record_auth_fail(ip, threshold=12, cooldown_sec=180)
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
            host in ALLOWED_MEDIA_HOSTS
            or host.endswith(".cloudfront.net")
            or host.endswith(".b-cdn.net")
            or host.endswith(".hranker.org")
            or host.endswith(".hranker.com")
            or host.endswith(".amazonaws.com")
            or host.endswith(".r2.dev")
            or host.endswith(".edgeone.dev")
            or host.endswith(".selectionway.com")
            or host.endswith(".selectionway.in")
            or host.endswith(".studybeepro.site")
            or host.endswith(".rojgarwithankit.co.in")
            or host.endswith(".appx.co.in")
            or host.endswith(".classx.co.in")
            or host.endswith(".akamai.net.in")
            or host.endswith(".kaxa.in")
            or host.endswith(".securevideo.in")
        )
    except Exception:
        return False


def pick_media_client(url):
    try:
        host = (urlparse(str(url or "")).hostname or "").lower()
        if host == "swstudyhulk.edgeone.dev":
            return sw_session
        if host == "vidyagram.studybeepro.site":
            return vg_session
        if host.endswith(".b-cdn.net") or host.endswith(".hranker.org") or host.endswith(".hranker.com") or host.endswith(".amazonaws.com"):
            return cdn_session
        if host == "snf.studybeepro.site":
            return snf_session
        if host in ("vibrante.studybeepro.site", "vibrant.studybeepro.site"):
            return vib_session
        if host == "rwa.studybeepro.site":
            return rwa_session
        if host == "yes.studybeepro.site":
            return yes_session
        if (
            host.endswith(".rojgarwithankit.co.in")
            or host.endswith(".akamai.net.in")
            or host.endswith(".kaxa.in")
            or host.endswith(".securevideo.in")
        ):
            return cdn_session
        if host in ("p-w-ar2.pages.dev", "rarestudy.github.io"):
            return pw_ar2_session
        if host in ("static.pw.live", "cdn.lrnt1.workers.dev", "d2.qbg-s1.de5.net", "stream-next.ai.studio"):
            return cdn_session
        if host.endswith(".appx.co.in") or host.endswith(".classx.co.in"):
            return cdn_session
        if host.endswith(".cloudfront.net") or host == "admin.nexttoppers.com":
            return cdn_session
        if host == "studyfarm.cv":
            return sf_session
        if host in ALLOWED_MEDIA_HOSTS and "studyhulkxpw" not in host and "pwgbstudy" not in host:
            return nt_session
    except Exception:
        pass
    return pw_session


def clean_course_id(val):
    s = str(val or "").strip()
    return re.sub(r"^nt[-_:]?", "", s, flags=re.I)


def clean_pdf_label(raw_name):
    s = unquote(str(raw_name or "LERNIX_WITH_SK_Document")).strip()
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    s = re.sub(r"[\r\n\t\"\\]+", " ", s).strip()
    return s or "LERNIX_WITH_SK_Document"


def extract_youtube_id(raw):
    s = str(raw or "").strip()
    if not s:
        return ""
    m = re.search(
        r"(?:youtube\.com/(?:[^/]+/.+/|(?:v|e(?:mbed)?|live|shorts)/|.*[?&]v=)|youtu\.be/)([a-zA-Z0-9_-]{11})",
        s,
    )
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", s):
        return s
    return ""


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


def _extract_img_srcs(html_str):
    if not isinstance(html_str, str) or "<img" not in html_str.lower():
        return []
    return [m.strip() for m in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html_str, flags=re.I) if m.strip()]


def nt_post_worker(path, payload):
    resp = nt_session.post(
        f"{NT_WORKER_BASE}{path}",
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=18,
    )
    resp.raise_for_status()
    return sanitize_obj(resp.json())


def nt_get_worker_content_details(course_id, content_id):
    cid = clean_course_id(course_id)
    ctid = str(content_id or "").strip()
    if not cid or not ctid:
        return {}
    cache_key = f"lt_cd_{cid}_{ctid}"
    cached = cache_get(cache_key, ttl=300)
    if cached is not None:
        return cached
    try:
        resp = nt_session.get(
            f"{NT_WORKER_BASE}/content-details",
            params={"content_id": ctid, "course_id": cid},
            timeout=16,
        )
        if resp.ok:
            data = sanitize_obj(resp.json())
            if isinstance(data, dict):
                cache_set(cache_key, data)
                return data
    except Exception as exc:
        print(f"[LT_CONTENT_DETAILS_ERR] cid={cid} content_id={ctid} err={exc}")
    return {}


# ==============================================================================
# NEXT TOPPER: STUDYFARM.CV PRIMARY + LEARNTOPPER/STUDYHULK FALLBACK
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
        "provider": "next_topper",
    }


def fetch_studyhulk_subject_thumbs(course_id):
    cid = clean_course_id(course_id)
    cache_key = f"sh_subj_thumbs_{cid}"
    cached = cache_get(cache_key, ttl=900)
    if cached is not None:
        return cached

    thumbs = {}
    try:
        resp = nt_session.get(
            f"{NT_THUMB_LIVE_BASE}/api/nt/details",
            params={"course_id": cid, "type": "content", "limit": 100},
            timeout=10,
        )
        if resp.ok:
            data = sanitize_obj(resp.json())
            for it in (data.get("data") or []):
                nested = it.get("data") if isinstance(it.get("data"), dict) else {}
                title = (it.get("title") or nested.get("title") or "").strip().lower()
                thumb = it.get("thumbnail") or nested.get("thumbnail") or ""
                if title and thumb:
                    thumbs[title] = thumb
    except Exception as exc:
        print(f"[SH_THUMB_ERR] cid={cid} err={exc}")

    cache_set(cache_key, thumbs)
    return thumbs


def _extract_pdf_url_from_any(obj, nested=None):
    nested = nested if isinstance(nested, dict) else {}
    dec = obj.get("decrypted_data") if isinstance(obj, dict) and isinstance(obj.get("decrypted_data"), dict) else {}
    for cand in [
        obj.get("direct_link") if isinstance(obj, dict) else "",
        dec.get("file_url"),
        dec.get("pdf_url"),
        obj.get("pdf_url") if isinstance(obj, dict) else "",
        obj.get("pdfUrl") if isinstance(obj, dict) else "",
        obj.get("file_url") if isinstance(obj, dict) else "",
        obj.get("fileUrl") if isinstance(obj, dict) else "",
        obj.get("url") if isinstance(obj, dict) else "",
        nested.get("pdf_url"),
        nested.get("file_url"),
        nested.get("url"),
    ]:
        s = str(cand or "").strip()
        if not s:
            continue
        if "url=" in s:
            qs = parse_qs(urlparse(s).query)
            inner = unquote((qs.get("url") or [""])[0])
            if is_allowed_media_url(inner):
                return safe_encode_media_url(inner)
        if s.startswith("/"):
            s = f"{NT_WORKER_BASE}{s}"
        if is_allowed_media_url(s) and (".pdf" in s.lower() or "/pdf/" in s.lower()):
            return safe_encode_media_url(s)
    return ""


def normalize_nt_content_item(item, course_id, parent_folder_id="0", subj_thumbs=None):
    itype = str(item.get("type") or "folder").lower()
    entity_id = str(item.get("entity_id") or item.get("id") or "")
    nested = item.get("data") if isinstance(item.get("data"), dict) else {}
    title = item.get("title") or nested.get("title") or "Untitled"
    thumb = str(item.get("thumbnail") or nested.get("thumbnail") or "").strip()

    counts = item.get("content_counts") or nested.get("content_counts") or {}
    file_url = str(item.get("file_url") or nested.get("file_url") or "").strip()
    vdc_id = str(item.get("vdc_id") or nested.get("vdc_id") or "").strip()
    is_youtube = int(item.get("is_youtube") or nested.get("is_youtube") or 0)
    raw_ft = item.get("file_type") if item.get("file_type") is not None else nested.get("file_type")
    try:
        file_type = int(raw_ft) if raw_ft is not None else (1 if itype == "folder" else 2)
    except Exception:
        file_type = 1 if itype == "folder" else 2
    dynamic_link = str(item.get("dynamic_link") or nested.get("dynamic_link") or "").strip()

    yt_id = ""
    if is_youtube == 1 and file_url and not file_url.startswith("http"):
        yt_id = file_url
    elif "youtu" in file_url.lower():
        yt_id = extract_youtube_id(file_url)

    is_folder = (itype == "folder")
    if is_folder:
        if str(parent_folder_id) == "0":
            if not thumb and subj_thumbs:
                thumb = subj_thumbs.get(title.strip().lower(), "")
            display_thumb = thumb or YELLOW_FOLDER_ICON
        else:
            display_thumb = thumb or YELLOW_FOLDER_ICON
        folder_icon = YELLOW_FOLDER_ICON
    else:
        display_thumb = thumb
        folder_icon = ""

    pdf_url = _extract_pdf_url_from_any(item, nested)
    pdf_token = encode_proxy_token(pdf_url) if pdf_url else ""
    pdf_viewer_url = ""
    pdf_download_url = ""
    if pdf_token:
        _p_meta = _build_protected_pdf_payload(pdf_url, clean_pdf_label(title))
        pdf_viewer_url = _p_meta.get("viewerUrl", "")
        pdf_download_url = _p_meta.get("downloadUrl", "")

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
        "pdf_url": pdf_url,
        "protectedPdfToken": pdf_token,
        "viewerUrl": pdf_viewer_url,
        "downloadUrl": pdf_download_url,
        "dynamic_link": dynamic_link,
        "has_stream": bool(
            vdc_id
            or yt_id
            or ".m3u8" in file_url.lower()
            or ".mp4" in file_url.lower()
            or (not is_folder and file_type == 2 and not pdf_url)
        ),
    }


def _collect_batch_rows(payload):
    rows = []
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for bucket in ("new", "trending", "batches", "data", "courses", "all"):
            val = payload.get(bucket)
            if isinstance(val, list):
                rows.extend(val)
        if not rows:
            for val in payload.values():
                if isinstance(val, list):
                    rows.extend(val)
    return rows


def fetch_nt_batches():
    batches = []
    seen = set()

    # 1. Primary: studyfarm.cv/api/nt/batches
    try:
        resp = sf_session.get(f"{NT_PRIMARY_BASE}/batches", timeout=7)
        resp.raise_for_status()
        sf_data = sanitize_obj(resp.json())
        for r in _collect_batch_rows(sf_data):
            if not isinstance(r, dict):
                continue
            nb = normalize_nt_batch(r)
            key = nb["course_id"] or nb["title"].strip().lower()
            if key and key not in seen:
                seen.add(key)
                batches.append(nb)
    except Exception as exc:
        print(f"[SF_BATCHES_ERR] {exc}")

    # 2. Fallback: learntopper batches.json
    if not batches and NT_BATCHES_FALLBACK_URL:
        try:
            resp = nt_session.get(NT_BATCHES_FALLBACK_URL, timeout=16)
            resp.raise_for_status()
            fb = sanitize_obj(resp.json())
            for r in _collect_batch_rows(fb):
                if not isinstance(r, dict):
                    continue
                nb = normalize_nt_batch(r)
                key = nb["course_id"] or nb["title"].strip().lower()
                if key and key not in seen:
                    seen.add(key)
                    batches.append(nb)
        except Exception as exc:
            print(f"[LT_BATCHES_ERR] {exc}")

    return sort_batches_current_first(batches)


def fetch_nt_overview(course_id):
    cid = clean_course_id(course_id)
    cache_key = f"nt_overview_{cid}"
    cached = cache_get(cache_key, ttl=180)
    if cached is not None:
        return cached

    # 1. Primary: studyfarm.cv/api/nt/overview?course_id=...
    try:
        resp = sf_session.get(f"{NT_PRIMARY_BASE}/overview", params={"course_id": cid}, timeout=7)
        resp.raise_for_status()
        sf = sanitize_obj(resp.json())
        sections = sf.get("data") if isinstance(sf, dict) and isinstance(sf.get("data"), list) else []
        if sections:
            content_tab_id = "275"
            timetable_images = []
            for sec in sections:
                if not isinstance(sec, dict):
                    continue
                stype = str(sec.get("type") or "").lower()
                stitle = str(sec.get("title") or "").lower()
                if stype == "content" and sec.get("tab_id"):
                    content_tab_id = str(sec.get("tab_id"))
                if "time" in stitle or stype == "extra_overview":
                    timetable_images.extend(_extract_img_srcs(sec.get("description") or ""))
            payload = {
                "ok": True,
                "success": True,
                "content_tab_id": content_tab_id,
                "timetable_images": list(dict.fromkeys(timetable_images)),
                "details": {"data": sections},
                "data": sections,
                "source": "studyfarm",
            }
            cache_set(cache_key, payload)
            return payload
    except Exception as exc:
        print(f"[SF_OVERVIEW_ERR] cid={cid} err={exc}")

    # 2. Fallback: learntopper worker
    try:
        wdata = nt_post_worker("/course/course-details", {"course_id": str(cid), "parent_id": "0"})
        first = wdata[0] if isinstance(wdata, list) and wdata else wdata
        if isinstance(first, dict) and first.get("data"):
            sections = first["data"] if isinstance(first["data"], list) else [first["data"]]
            content_tab_id = "275"
            timetable_images = []
            for sec in sections:
                if not isinstance(sec, dict):
                    continue
                if str(sec.get("type") or "").lower() == "content" and sec.get("tab_id"):
                    content_tab_id = str(sec.get("tab_id"))
                timetable_images.extend(_extract_img_srcs(sec.get("description") or ""))
            payload = {
                "ok": True,
                "success": True,
                "content_tab_id": content_tab_id,
                "timetable_images": list(dict.fromkeys(timetable_images)),
                "details": {"data": sections},
                "data": sections,
                "source": "learntopper",
            }
            cache_set(cache_key, payload)
            return payload
    except Exception as exc:
        print(f"[LT_OVERVIEW_ERR] cid={cid} err={exc}")

    return {"ok": False, "success": False, "content_tab_id": "275", "timetable_images": [], "details": {"data": []}, "data": []}


def fetch_nt_live(course_id):
    cid = clean_course_id(course_id)
    try:
        sf_resp = sf_session.get(f"{NT_PRIMARY_BASE}/live", params={"course_id": cid}, timeout=6)
        if sf_resp.ok:
            sfd = sanitize_obj(sf_resp.json())
            if isinstance(sfd, dict):
                sf_list = sfd.get("liveClasses") or sfd.get("data") or sfd.get("live") or []
                if isinstance(sf_list, list) and sf_list:
                    return {
                        "ok": True,
                        "success": True,
                        "todayIso": sfd.get("todayIso", ""),
                        "todayDisplay": sfd.get("todayDisplay", ""),
                        "liveClasses": sf_list,
                        "data": sf_list,
                        "todayNotes": sfd.get("todayNotes") or [],
                    }
    except Exception as exc:
        print(f"[SF_LIVE_ERR] cid={cid} err={exc}")
    try:
        resp = nt_session.get(f"{NT_THUMB_LIVE_BASE}/api/nt/live", params={"course_id": cid}, timeout=15)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        if isinstance(data, dict):
            live_list = data.get("liveClasses") or data.get("data") or []
            return {
                "ok": True,
                "success": True,
                "todayIso": data.get("todayIso", ""),
                "todayDisplay": data.get("todayDisplay", ""),
                "liveClasses": live_list,
                "data": live_list,
                "todayNotes": data.get("todayNotes") or [],
            }
    except Exception as exc:
        print(f"[SH_LIVE_ERR] cid={cid} err={exc}")
    return {"ok": True, "success": True, "todayIso": "", "todayDisplay": "", "liveClasses": [], "data": [], "todayNotes": []}


def fetch_nt_content(course_id, folder_id="0", limit=100, tab_id="auto", tab_type="content"):
    cid = clean_course_id(course_id)
    fid = str(folder_id or "0")
    tid = str(tab_id or "").strip()
    if not tid or tid.lower() == "auto":
        ov = fetch_nt_overview(cid)
        tid = str(ov.get("content_tab_id") or "275")

    cache_key = f"nt_content_{cid}_{tid}_{fid}_{limit}"
    cached = cache_get(cache_key, ttl=150)
    if cached is not None:
        return cached, tid

    # 1. Primary: studyfarm.cv/api/nt/content
    try:
        resp = sf_session.get(
            f"{NT_PRIMARY_BASE}/content",
            params={
                "course_id": cid,
                "tab_id": tid,
                "folder_id": fid,
                "page": "1",
                "limit": str(limit),
            },
            timeout=7,
        )
        resp.raise_for_status()
        sf = sanitize_obj(resp.json())
        rows = sf.get("data") if isinstance(sf, dict) else []
        if isinstance(rows, list):
            items = [normalize_nt_content_item(it, cid, fid) for it in rows if isinstance(it, dict)]
            cache_set(cache_key, items)
            return items, tid
    except Exception as exc:
        print(f"[SF_CONTENT_ERR] cid={cid} tid={tid} fid={fid} err={exc}")

    # 2. Fallback: learntopper worker
    subj_thumbs = fetch_studyhulk_subject_thumbs(cid) if fid == "0" else {}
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
                "tab_id": tid,
                "tab_type": str(tab_type or "content"),
            },
        )
        rows = wdata.get("data") if isinstance(wdata, dict) else []
        if isinstance(rows, list):
            items = [normalize_nt_content_item(it, cid, fid, subj_thumbs=subj_thumbs) for it in rows if isinstance(it, dict)]
            cache_set(cache_key, items)
            return items, tid
    except Exception as exc:
        print(f"[LT_CONTENT_ERR] cid={cid} fid={fid} err={exc}")

    return [], tid


def fetch_studyfarm_stream_details(course_id, content_id):
    cid = clean_course_id(course_id)
    ctid = str(content_id or "").strip()
    if not cid or not ctid:
        return {}
    cache_key = f"sf_stream_{cid}_{ctid}"
    cached = cache_get(cache_key, ttl=60)
    if cached is not None:
        return cached
    try:
        resp = sf_session.get(
            f"{NT_PRIMARY_BASE}/stream",
            params={"course_id": cid, "content_id": ctid},
            timeout=7,
        )
        if resp.ok:
            data = sanitize_obj(resp.json())
            inner = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else {}
            if inner:
                cache_set(cache_key, inner)
                return inner
    except Exception as exc:
        print(f"[SF_STREAM_ERR] cid={cid} content_id={ctid} err={exc}")
    return {}


def _find_vdc_in_folders(course_id, content_id, start_folder_id="0", depth=0):
    if depth > 2:
        return "", ""
    items, _ = fetch_nt_content(course_id, folder_id=start_folder_id, limit=100)
    for it in items:
        if str(it.get("id")) == str(content_id) or str(it.get("entity_id")) == str(content_id):
            vdc = str(it.get("vdc_id") or "").strip()
            yt = str(it.get("youtube_id") or "").strip()
            if vdc or yt:
                return vdc, yt
    for it in items:
        if it.get("type") == "folder":
            fid = str(it.get("id") or "")
            if fid and fid != str(start_folder_id):
                vdc, yt = _find_vdc_in_folders(course_id, content_id, fid, depth + 1)
                if vdc or yt:
                    return vdc, yt
    return "", ""


def _build_protected_pdf_payload(raw_url, label):
    enc_url = safe_encode_media_url(raw_url)
    token = encode_proxy_token(enc_url)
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


def _build_protected_stream_payload(media_url, meta=None):
    meta = meta if isinstance(meta, dict) else {}
    enc_url = safe_encode_media_url(media_url)
    token = encode_proxy_token(enc_url)
    ts_str = str(int(time.time()))
    origin = backend_origin()

    if ".m3u8" in enc_url.lower():
        msig = make_media_sig(token, ts_str, kind="stream")
        rel_url = f"/api/protected/stream/{token}/playlist.m3u8?ts={ts_str}&sig={msig}"
        stype = "hls"
    else:
        msig = make_media_sig(token, ts_str, kind="segment")
        rel_url = f"/api/protected/segment/{token}?ts={ts_str}&sig={msig}"
        stype = "mp4"

    full_url = f"{origin}{rel_url}" if origin else rel_url
    doubt_pdf_raw = str(meta.get("doubt_pdf") or "").strip()
    doubt_pdf_proxied = ""
    if doubt_pdf_raw and is_allowed_media_url(doubt_pdf_raw):
        ptok = encode_proxy_token(safe_encode_media_url(doubt_pdf_raw))
        psig = make_media_sig(ptok, ts_str, kind="pdf")
        p_label = quote(clean_pdf_label(meta.get("title") or "Notes"))
        rel_p = f"/api/protected/pdf/{ptok}?viewer=1&name={p_label}&ts={ts_str}&sig={psig}"
        doubt_pdf_proxied = f"{origin}{rel_p}" if origin else rel_p

    return {
        "ok": True,
        "success": True,
        "type": stype,
        "title": meta.get("title") or "",
        "thumbnail": meta.get("thumbnail") or "",
        "duration": meta.get("duration") or 0,
        "doubt_pdf": doubt_pdf_proxied,
        "stream_url": full_url,
        "streamUrl": full_url,
        "hlsUrl": full_url,
        "playlistUrl": full_url,
        "url": full_url,
        "protectedStreamToken": token,
    }


def resolve_nt_pdf(params):
    p = params if isinstance(params, dict) else {}
    raw_url = _pick_nested(p, ["pdf_url", "pdfUrl", "fileUrl", "file_url", "url", "direct_link"])
    label = clean_pdf_label(_pick_nested(p, ["title", "name"]) or "LERNIX_WITH_SK_Document")
    course_id = clean_course_id(_pick_nested(p, ["course_id", "courseId", "batch_id", "batchId", "cid"]))
    content_id = _pick_nested(p, ["content_id", "contentId", "entity_id", "entityId", "id"])

    if not raw_url and course_id and content_id:
        sf = fetch_studyfarm_stream_details(course_id, content_id)
        if sf:
            label = clean_pdf_label(sf.get("title") or label)
            raw_url = _extract_pdf_url_from_any(sf)

    if not raw_url and course_id and content_id:
        cd = nt_get_worker_content_details(course_id, content_id)
        if cd:
            dec = cd.get("decrypted_data") if isinstance(cd.get("decrypted_data"), dict) else {}
            label = clean_pdf_label(dec.get("title") or cd.get("title") or label)
            raw_url = _extract_pdf_url_from_any(cd, dec)

    if not raw_url or not is_allowed_media_url(raw_url):
        print(f"[NT_PDF_MISS] cid={course_id} content_id={content_id} raw_url={raw_url}")
        return {"ok": False, "success": False, "error": "PDF URL not found"}

    return _build_protected_pdf_payload(raw_url, label)


def resolve_nt_stream(params):
    p = params if isinstance(params, dict) else {}
    vdc_id = _pick_nested(p, ["vdc_id", "vdcId", "vdcid", "vdc"])
    youtube_id = _pick_nested(p, ["youtube_id", "youtubeId", "yt_id", "ytId"])
    batch_raw = _pick_nested(p, ["batch_id", "batchId", "course_id", "courseId", "cid", "BatchId"])
    course_id = clean_course_id(batch_raw)
    folder_id = _pick_nested(p, ["folder_id", "folderId", "parent_id", "parentId", "subject_id", "subjectId"]) or "0"
    content_id = _pick_nested(p, ["content_id", "contentId", "entity_id", "entityId", "vid", "videoId", "id", "ContentId"])

    # 1. Primary: studyfarm.cv/api/nt/stream?course_id=...&content_id=...
    sf_meta = {}
    if course_id and content_id:
        sf_meta = fetch_studyfarm_stream_details(course_id, content_id)
        if sf_meta:
            sf_url = str(sf_meta.get("file_url") or "").strip()
            if sf_url:
                yt_cand = extract_youtube_id(sf_url)
                if yt_cand and ("youtu" in sf_url.lower() or not sf_url.startswith("http")):
                    yt_full = f"https://www.youtube.com/watch?v={yt_cand}"
                    return {
                        "ok": True,
                        "success": True,
                        "type": "youtube",
                        "title": sf_meta.get("title") or "",
                        "thumbnail": sf_meta.get("thumbnail") or "",
                        "duration": sf_meta.get("duration") or 0,
                        "youtubeId": yt_cand,
                        "stream_url": yt_full,
                        "url": yt_full,
                    }
                if ".pdf" in sf_url.lower() and is_allowed_media_url(sf_url):
                    return _build_protected_pdf_payload(
                        sf_url,
                        clean_pdf_label(sf_meta.get("title") or p.get("title") or "LERNIX_WITH_SK_Document"),
                    )
                if is_allowed_media_url(sf_url):
                    return _build_protected_stream_payload(sf_url, sf_meta)
            if not vdc_id:
                vdc_id = str(sf_meta.get("vdc_id") or "").strip()

    # 2. Fallback: learntopper content-details + folder scan
    if (not vdc_id and not youtube_id) and course_id and content_id:
        cd = nt_get_worker_content_details(course_id, content_id)
        if cd:
            dec = cd.get("decrypted_data") if isinstance(cd.get("decrypted_data"), dict) else {}
            vdc_id = _pick_nested(dec, ["vdc_id", "vdcId", "vdcid"]) or _pick_nested(cd, ["vdc_id", "vdcId", "vdcid"])
            f_url = str(dec.get("file_url") or cd.get("direct_link") or "").strip()
            if not vdc_id and f_url and not f_url.startswith("http"):
                youtube_id = f_url

    if (not vdc_id and not youtube_id) and course_id and content_id:
        vdc_id, youtube_id = _find_vdc_in_folders(course_id, content_id, folder_id)

    if youtube_id:
        yt_full = f"https://www.youtube.com/watch?v={youtube_id}"
        return {
            "ok": True,
            "success": True,
            "type": "youtube",
            "youtubeId": youtube_id,
            "stream_url": yt_full,
            "url": yt_full,
        }

    # 3. Fallback: learntopper /get-url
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
            print(f"[LT_GET_URL_ERR] vdc_id={vdc_id} err={exc}")

    # 4. Fallback: studyhulk /api/Schedule
    if not hls_url and course_id and content_id:
        try:
            sresp = nt_session.get(
                f"{NT_THUMB_LIVE_BASE}/api/Schedule",
                params={
                    "BatchId": f"nt-{course_id}",
                    "SubjectId": folder_id or "0",
                    "ContentId": content_id,
                    "parentId": folder_id or "0",
                    "folderId": folder_id or "0",
                },
                timeout=14,
            )
            if sresp.ok:
                sdata = (sanitize_obj(sresp.json()) or {}).get("data") or {}
                raw_u = sdata.get("url") or sdata.get("file_url") or ""
                if "url=" in raw_u:
                    qs = parse_qs(urlparse(raw_u).query)
                    hls_url = unquote((qs.get("url") or [""])[0])
                elif raw_u.startswith("http"):
                    hls_url = raw_u
        except Exception as exc:
            print(f"[SH_SCHEDULE_ERR] cid={course_id} vid={content_id} err={exc}")

    if hls_url and is_allowed_media_url(hls_url):
        return _build_protected_stream_payload(hls_url, sf_meta)

    print(f"[NT_STREAM_MISS] cid={course_id} content_id={content_id} vdc_id={vdc_id} keys={list(p.keys())}")
    return {"ok": False, "success": False, "error": "Stream not available"}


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
        resp = send_from_directory(".", fname)
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp
    return Response(status=404)


@app.route("/robots.txt")
def serve_robots():
    txt = (
        "User-agent: *\n"
        "Allow: /\n"
        "Allow: /favicon.ico\n"
        "Allow: /favicon-32x32.png\n"
        "Allow: /android-chrome-192x192.png\n"
        "Allow: /android-chrome-512x512.png\n"
        "Disallow: /api/\n"
        "Sitemap: https://listen-with-sk-official.github.io/learnix-with-sk-backend/sitemap.xml\n"
    )
    return Response(txt, status=200, content_type="text/plain; charset=utf-8")


@app.route("/sitemap.xml")
def serve_sitemap():
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        '  <url><loc>https://listen-with-sk-official.github.io/learnix-with-sk-backend/</loc>'
        '<changefreq>daily</changefreq><priority>1.0</priority></url>\n'
        '</urlset>\n'
    )
    return Response(xml, status=200, content_type="application/xml; charset=utf-8")


@app.after_request
def apply_security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
    if not request.path.startswith("/api/protected/pdf/"):
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return resp


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "brand": "LERNIX WITH SK",
    })


def _session_signing_secret(tok):
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"SESSION_KEY:{tok}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@app.route("/api/challenge", methods=["POST"])
def api_challenge():
    ip = _client_ip()
    if _is_ip_cooled_down(ip) or not _rate_allow(f"chal:{ip}", 90, 60):
        return jsonify({"error": "Rate limit exceeded"}), 429
    if not _is_trusted_request_source():
        _record_auth_fail(ip, threshold=8, cooldown_sec=300)
        return jsonify({"error": "Unauthorized origin"}), 403
    ts = str(int(time.time()))
    rand = secrets.token_hex(12)
    sig = hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"{ts}.{rand}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    tok = f"{ts}.{rand}.{sig}"
    sk = _session_signing_secret(tok)
    return jsonify({"t": tok, "k": sk})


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
# ENCRYPTED GATEWAY (PW B2 + NEXT TOPPER STUDYFARM PRIMARY)
# ==============================================================================
@app.route("/api/gateway", methods=["POST"])
def api_gateway():
    ip = _client_ip()
    if _is_ip_cooled_down(ip) or not _rate_allow(f"gw:{ip}", 420, 60):
        return jsonify({"error": "Rate limit exceeded"}), 429
    if not _is_trusted_request_source():
        _record_auth_fail(ip, threshold=8, cooldown_sec=300)
        return jsonify({"error": "Unauthorized origin"}), 403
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

    session_sk = _session_signing_secret(tok)
    expected_sig = hmac.new(
        session_sk.encode("utf-8"),
        f"{tok}.{ts}.{nonce}.{raw_body}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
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



# ==============================================================================
# MISSION JEET (missionjeet.site) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
MJ_BASE = os.environ.get("MJ_BASE", "https://missionjeet.site").rstrip("/")
MJ_API_BASE = os.environ.get("MJ_API_BASE", "https://missionjeet.site/api.php").rstrip("/")
MJ_ITEM_BASE = os.environ.get("MJ_ITEM_BASE", "https://missionjeet.site/mj.php").rstrip("/")

mj_session = requests.Session()
mj_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{MJ_BASE}/",
})


def fetch_mj_batches():
    cached = cache_get("mj_batches_all", ttl=240)
    if cached is not None:
        return cached
    batches = []
    seen = set()
    try:
        resp = mj_session.get(f"{MJ_BASE}/batches.json", timeout=14)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        rows = []
        if isinstance(data, dict):
            for k in ("new", "trending", "batches", "data", "old"):
                if isinstance(data.get(k), list):
                    rows.extend(data[k])
        elif isinstance(data, list):
            rows = data
        for r in rows:
            if not isinstance(r, dict):
                continue
            bid = str(r.get("id") or r.get("course_id") or "").strip()
            if not bid or bid in seen:
                continue
            seen.add(bid)
            batches.append({
                "id": bid,
                "title": r.get("title") or r.get("name") or f"Mission Jeet {bid}",
                "thumbnail": r.get("thumbnail") or r.get("previewImage") or "",
                "provider": "mission_jeet",
            })
    except Exception as exc:
        print(f"[MJ_BATCHES_ERR] {exc}")
    payload = {"ok": True, "success": True, "batches": batches}
    if batches:
        cache_set("mj_batches_all", payload)
    return payload


def fetch_mj_overview(course_id):
    cid = clean_course_id(course_id)
    cache_key = f"mj_overview_{cid}"
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached
    title = f"Mission Jeet {cid}"
    thumb = ""
    desc = ""
    packages = []
    tabs = []
    try:
        resp = mj_session.get(
            MJ_API_BASE,
            params={"action": "overview", "course_id": cid},
            headers={"Referer": f"{MJ_BASE}/content.html?course_id={cid}"},
            timeout=14,
        )
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        sections = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), list) else []
        for sec in sections:
            if not isinstance(sec, dict):
                continue
            stype = str(sec.get("type") or "").lower()
            if stype == "content" and sec.get("tab_id") is not None:
                tabs.append({
                    "tab_id": str(sec.get("tab_id")),
                    "title": sec.get("title") or "Content",
                })
            elif stype == "overview":
                for blk in (sec.get("data") or []):
                    if not isinstance(blk, dict):
                        continue
                    ltype = str(blk.get("layout_type") or "").lower()
                    ldata = blk.get("layout_data") or []
                    if ltype == "details" and isinstance(ldata, list) and ldata:
                        det = ldata[0]
                        title = det.get("title") or title
                        thumb = det.get("thumbnail") or thumb
                        raw_html = str(det.get("description") or "")
                        clean_txt = re.sub(r"<[^>]+>", " ", py_html.unescape(raw_html))
                        desc = re.sub(r"\s+", " ", clean_txt).strip()
                    elif ltype == "packages" and isinstance(ldata, list):
                        for p in ldata:
                            if isinstance(p, dict) and p.get("id"):
                                packages.append({
                                    "id": str(p.get("id")),
                                    "title": p.get("title") or "Sub Batch",
                                    "thumbnail": p.get("thumbnail") or "",
                                })
    except Exception as exc:
        print(f"[MJ_OVERVIEW_ERR] cid={cid} err={exc}")
    payload = {
        "ok": True,
        "success": True,
        "title": title,
        "thumbnail": thumb,
        "description": desc,
        "packages": packages,
        "tabs": tabs,
    }
    cache_set(cache_key, payload)
    return payload


def fetch_mj_content(course_id, tab_id="", folder_id="0", page="1", limit="100"):
    cid = clean_course_id(course_id)
    fid = str(folder_id or "0")
    tid = str(tab_id or "")
    cache_key = f"mj_content_{cid}_{tid}_{fid}_{page}_{limit}"
    cached = cache_get(cache_key, ttl=150)
    if cached is not None:
        return cached
    items = []
    try:
        q = {
            "action": "content",
            "course_id": cid,
            "folder_id": fid,
            "page": str(page or "1"),
            "limit": str(limit or "100"),
        }
        if tid:
            q["tab_id"] = tid
        resp = mj_session.get(
            MJ_API_BASE,
            params=q,
            headers={"Referer": f"{MJ_BASE}/content.html?course_id={cid}"},
            timeout=14,
        )
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        rows = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), list) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            d = r.get("data") if isinstance(r.get("data"), dict) else {}
            itype = str(r.get("type") or "folder").lower()
            eid = str(r.get("entity_id") or d.get("id") or r.get("id") or "")
            items.append({
                "id": eid,
                "entity_id": eid,
                "type": itype,
                "file_type": d.get("file_type") if d.get("file_type") is not None else (1 if itype == "file" else 0),
                "title": r.get("title") or d.get("title") or d.get("test_name") or "Untitled",
                "thumbnail": (d.get("thumbnail") or r.get("thumbnail") or "").strip(),
                "vdc_id": str(d.get("vdc_id") or "").strip(),
                "file_url": str(d.get("file_url") or "").strip(),
                "dynamic_link": str(d.get("dynamic_link") or "").strip(),
                "content_counts": d.get("content_counts") or {},
                "test_type": d.get("type") or "CBT",
            })
    except Exception as exc:
        print(f"[MJ_CONTENT_ERR] cid={cid} tid={tid} fid={fid} err={exc}")
    res = {"ok": True, "success": True, "items": items}
    if items:
        cache_set(cache_key, res)
    return res


def fetch_mj_item(course_id, content_id, title_hint=""):
    cid = clean_course_id(course_id)
    ctid = str(content_id or "").strip()
    if not cid or not ctid:
        return {"ok": False, "success": False, "error": "Missing course_id or content_id"}
    try:
        resp = mj_session.get(
            MJ_ITEM_BASE,
            params={"content_id": ctid, "course_id": cid},
            headers={"Referer": f"{MJ_BASE}/content.html?course_id={cid}"},
            timeout=14,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else {}
        f_url = str(d.get("file_url") or "").strip()
        title = d.get("title") or title_hint or "Mission Jeet Content"
        if f_url:
            yt_cand = extract_youtube_id(f_url)
            if yt_cand and ("youtu" in f_url.lower() or not f_url.startswith("http")):
                yt_full = f"https://www.youtube.com/watch?v={yt_cand}"
                return {
                    "ok": True,
                    "success": True,
                    "kind": "youtube",
                    "type": "youtube",
                    "title": title,
                    "youtubeId": yt_cand,
                    "stream_url": yt_full,
                    "url": yt_full,
                }
            if is_allowed_media_url(f_url):
                enc_u = safe_encode_media_url(f_url)
                if ".pdf" in enc_u.lower():
                    pdf_p = _build_protected_pdf_payload(enc_u, clean_pdf_label(title))
                    pdf_p["kind"] = "pdf"
                    return pdf_p
                st_p = _build_protected_stream_payload(enc_u, {
                    "title": title,
                    "thumbnail": d.get("thumbnail") or "",
                    "duration": d.get("duration") or 0,
                    "doubt_pdf": d.get("doubt_pdf") or "",
                })
                live_status = int(d.get("live_status") or 0)
                video_type = int(d.get("video_type") or 0)
                live_from = str(d.get("live_from") or "")
                live_to = str(d.get("live_to") or "")
                is_live_stream = bool(live_status == 1 or video_type == 3 or d.get("mqtt_live_cred"))
                st_p["kind"] = "hls"
                st_p["direct_url"] = enc_u
                st_p["is_live"] = is_live_stream
                st_p["live_status"] = live_status
                st_p["video_type"] = video_type
                st_p["live_from"] = live_from
                st_p["live_to"] = live_to
                return st_p
        return {"ok": False, "success": False, "error": "Media URL not found", "title": title}
    except Exception as exc:
        print(f"[MJ_ITEM_ERR] cid={cid} content_id={ctid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}


def fetch_mj_test_api(action_name, test_id):
    tid = str(test_id or "").strip()
    if not tid:
        return {"ok": False, "success": False, "error": "Missing test_id"}
    cache_key = f"mj_{action_name}_{tid}"
    cached = cache_get(cache_key, ttl=300)
    if cached is not None:
        return cached
    try:
        resp = mj_session.get(
            MJ_API_BASE,
            params={"action": action_name, "test_id": tid, "attempt_mode": "practice"},
            headers={"Referer": f"{MJ_BASE}/"},
            timeout=16,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        payload = {"ok": True, "success": True, "data": raw.get("data") if isinstance(raw, dict) else {}}
        cache_set(cache_key, payload)
        return payload
    except Exception as exc:
        print(f"[MJ_TEST_ERR] action={action_name} tid={tid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}



# ==============================================================================
# SCIENCE & FUN (snf.studybeepro.site) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
SNF_BASE = os.environ.get("SNF_BASE", "https://snf.studybeepro.site").rstrip("/")

snf_session = requests.Session()
snf_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{SNF_BASE}/",
})

SNF_ROOT_PARENT_HINTS = {
    "123": "33777",
}


def fetch_snf_batches():
    cached = cache_get("snf_batches_all", ttl=240)
    if cached is not None:
        return cached
    batches = []
    seen = set()
    try:
        resp = snf_session.get(f"{SNF_BASE}/batches.php", timeout=14)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        rows = data.get("batches") if isinstance(data, dict) and isinstance(data.get("batches"), list) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            cid = str(r.get("course_id") or r.get("id") or "").strip()
            if not cid or cid in seen:
                continue
            seen.add(cid)
            batches.append({
                "id": cid,
                "course_id": cid,
                "title": r.get("title") or r.get("name") or "Science & Fun Batch",
                "thumbnail": str(r.get("thumbnail") or "").strip(),
                "provider": "science_and_fun",
            })
    except Exception as exc:
        print(f"[SNF_BATCHES_ERR] {exc}")
    payload = {"ok": True, "success": True, "batches": batches}
    if batches:
        cache_set("snf_batches_all", payload)
    return payload


def fetch_snf_live(course_id, start="-1", live_status="1,2"):
    cid = clean_course_id(course_id)
    cache_key = f"snf_live_{cid}_{start}_{live_status}"
    cached = cache_get(cache_key, ttl=90)
    if cached is not None:
        return cached
    live_list = []
    upcoming_list = []
    try:
        resp = snf_session.get(
            f"{SNF_BASE}/api.php",
            params={
                "mode": "live",
                "course_id": cid,
                "start": str(start or "-1"),
                "live_status": str(live_status or "1,2"),
            },
            timeout=14,
        )
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        live_list = data.get("live") if isinstance(data, dict) and isinstance(data.get("live"), list) else []
        upcoming_list = data.get("upcoming") if isinstance(data, dict) and isinstance(data.get("upcoming"), list) else []
    except Exception as exc:
        print(f"[SNF_LIVE_ERR] cid={cid} err={exc}")
    payload = {
        "ok": True,
        "success": True,
        "live": live_list,
        "upcoming": upcoming_list,
    }
    cache_set(cache_key, payload)
    return payload


def fetch_snf_folder(course_id, parent_id="", start="0"):
    cid = clean_course_id(course_id)
    pid = str(parent_id or "").strip()
    st = str(start or "0")

    if pid:
        candidates = [pid]
    else:
        hint = SNF_ROOT_PARENT_HINTS.get(cid, "")
        candidates = [hint, "", "-1", "0"] if hint else ["", "-1", "0"]
        seen_c = set()
        uniq_c = []
        for c in candidates:
            if c not in seen_c:
                seen_c.add(c)
                uniq_c.append(c)
        candidates = uniq_c

    for cand_pid in candidates:
        cache_key = f"snf_folder_{cid}_{cand_pid or 'root'}_{st}"
        cached = cache_get(cache_key, ttl=150)
        if cached is not None:
            return cached
        try:
            q = {"course_id": cid, "start": st}
            if cand_pid != "":
                q["parent_id"] = cand_pid
            resp = snf_session.get(f"{SNF_BASE}/api.php", params=q, timeout=14)
            resp.raise_for_status()
            data = sanitize_obj(resp.json())
            items = data.get("items") if isinstance(data, dict) and isinstance(data.get("items"), list) else []
            if items:
                resolved_pid = str(data.get("parent_id") or cand_pid or "0")
                payload = {
                    "ok": True,
                    "success": True,
                    "parent_id": resolved_pid,
                    "next_start": data.get("next_start"),
                    "items": items,
                }
                cache_set(cache_key, payload)
                return payload
        except Exception as exc:
            print(f"[SNF_FOLDER_ERR] cid={cid} pid={cand_pid} err={exc}")

    return {"ok": True, "success": True, "parent_id": candidates[0] if candidates else "0", "next_start": None, "items": []}


def fetch_snf_play(course_id, video_id):
    cid = clean_course_id(course_id)
    vid = str(video_id or "").strip()
    if not cid or not vid:
        return {"ok": False, "success": False, "error": "Missing parameters"}
    try:
        resp = snf_session.get(
            f"{SNF_BASE}/play.php",
            params={"course_id": cid, "video_id": vid},
            timeout=14,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        v = raw.get("video") if isinstance(raw, dict) and isinstance(raw.get("video"), dict) else {}
        title = v.get("title") or "Science & Fun Lecture"
        thumb = str(v.get("thumbnail") or "").strip()
        duration = v.get("duration_secs") or v.get("duration") or 0

        pdf_raw = str(v.get("pdf_link") or "").strip()
        pdf_snf_proxy = f"{SNF_BASE}/pdf.php?url={quote(safe_encode_media_url(pdf_raw), safe='')}" if pdf_raw else ""
        pdf_payload = {}
        if pdf_snf_proxy and is_allowed_media_url(pdf_snf_proxy):
            pdf_payload = _build_protected_pdf_payload(pdf_snf_proxy, clean_pdf_label(title))

        def _q_sort_key(lbl):
            m = re.search(r"(\d+)", str(lbl or ""))
            if m:
                return int(m.group(1))
            low = str(lbl or "").lower()
            if "high" in low:
                return 720
            if "med" in low:
                return 480
            if "low" in low:
                return 240
            return 0

        # Deduplicate qualities: prefer encrypted_links -> download_links -> livestream_links
        raw_qs = [q for q in (v.get("qualities") or []) if isinstance(q, dict) and str(q.get("url") or "").strip()]
        vod_qs = [q for q in raw_qs if str(q.get("source") or "").lower() in ("encrypted_links", "download_links")]
        picked_qs = vod_qs if vod_qs else raw_qs
        seen_labels = set()
        qualities = []
        best_signed_q = ""
        for q in picked_qs:
            qu = str(q.get("url") or "").strip()
            qlbl = str(q.get("quality") or "HD").strip()
            qkey = qlbl.lower()
            if qkey in seen_labels or not is_allowed_media_url(qu):
                continue
            seen_labels.add(qkey)
            if not best_signed_q:
                best_signed_q = qu
            hls_proxy_u = f"{SNF_BASE}/hls.php?url={quote(qu, safe='')}" if ".m3u8" in qu.lower() and "/hls.php" not in qu else qu
            sp = _build_protected_stream_payload(hls_proxy_u, {"title": title, "thumbnail": thumb})
            qualities.append({
                "quality": qlbl,
                "label": qlbl,
                "url": hls_proxy_u,
                "fallbackUrl": sp["stream_url"],
            })
        qualities.sort(key=lambda x: _q_sort_key(x.get("label")), reverse=True)

        # Prioritize edge-cache-token signed download_url / quality URL over unsigned url
        stream_raw = str(v.get("download_url") or best_signed_q or v.get("url") or "").strip()
        if stream_raw and ".m3u8" in stream_raw.lower() and "/hls.php" not in stream_raw:
            stream_raw = f"{SNF_BASE}/hls.php?url={quote(stream_raw, safe='')}"
        stream_payload = {}
        if stream_raw and is_allowed_media_url(stream_raw):
            stream_payload = _build_protected_stream_payload(stream_raw, {
                "title": title,
                "thumbnail": thumb,
                "duration": duration,
                "doubt_pdf": pdf_snf_proxy,
            })

        return {
            "ok": True,
            "success": True,
            "title": title,
            "thumbnail": thumb,
            "duration": duration,
            "stream_url": stream_payload.get("stream_url", ""),
            "qualities": qualities,
            "pdf": pdf_payload,
        }
    except Exception as exc:
        print(f"[SNF_PLAY_ERR] cid={cid} vid={vid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}



# ==============================================================================
# PW RARESTUDY / P-W-AR2 PENPENCIL SUITE + FALLBACK
# ==============================================================================
PW_RARESTUDY_BATCHES_URL = os.environ.get(
    "PW_RARESTUDY_BATCHES_URL",
    "https://rarestudy.github.io/rarestudy/batches.json",
).strip()
PW_AR2_BASE = os.environ.get(
    "PW_AR2_BASE",
    "https://p-w-ar2.pages.dev",
).rstrip("/")
PW_CDN_PROXY_BASE = os.environ.get(
    "PW_CDN_PROXY_BASE",
    "https://cdn.lrnt1.workers.dev",
).rstrip("/")

pw_ar2_session = requests.Session()
pw_ar2_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{PW_AR2_BASE}/",
})


def _pw_ar2_get(url, params=None, timeout=16, retries=2):
    last_exc = None
    for attempt in range(retries + 1):
        try:
            resp = pw_ar2_session.get(url, params=params, timeout=timeout)
            if resp.ok:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(0.35 * (attempt + 1))
                continue
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.35 * (attempt + 1))
    if last_exc:
        raise last_exc
    raise RuntimeError("PW upstream request failed")


def _pw_slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")


def _pw_build_pdf_url(base_url, key):
    bu = str(base_url or "https://static.pw.live/").strip()
    if not bu.endswith("/"):
        bu += "/"
    k = str(key or "").strip().lstrip("/")
    if not k:
        return ""
    if k.startswith(("http://", "https://")):
        return safe_encode_media_url(k)
    return safe_encode_media_url(f"{bu}{k}")


def _pw_extract_preview_image(val):
    if isinstance(val, str):
        s = val.strip()
        return s if s.startswith(("http://", "https://")) else ""
    if isinstance(val, dict):
        if val.get("baseUrl") and val.get("key"):
            return _pw_build_pdf_url(val.get("baseUrl"), val.get("key"))
        for k in ("url", "link", "src", "image"):
            v = str(val.get(k) or "").strip()
            if v.startswith(("http://", "https://")):
                return v
    return ""


def _pw_clean_description(raw_html):
    if not raw_html:
        return ""
    txt = str(raw_html)
    txt = re.sub(r"<!DOCTYPE[^>]*>", "", txt, flags=re.I)
    txt = re.sub(r"<head\b[^>]*>.*?</head>", "", txt, flags=re.I | re.S)
    txt = re.sub(r"<style\b[^>]*>.*?</style>", "", txt, flags=re.I | re.S)
    txt = re.sub(r"<script\b[^>]*>.*?</script>", "", txt, flags=re.I | re.S)
    txt = re.sub(r"<(?:br|hr)\s*/?>", "\n", txt, flags=re.I)
    txt = re.sub(r"</(?:p|div|li|tr|h[1-6])>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = py_html.unescape(txt).replace("\u00a0", " ")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in txt.splitlines()]
    clean_lines = []
    for ln in lines:
        if not ln:
            continue
        if re.match(r"^[.#@]?[a-zA-Z0-9_-]+\s*\{", ln) or ln in ("{", "}"):
            continue
        clean_lines.append(ln)
    return "\n".join(clean_lines).strip()


def _pw_extract_subjects_from_details(data_obj):
    if not isinstance(data_obj, dict):
        return []
    raw_subs = (
        data_obj.get("subjects")
        or data_obj.get("batchSubjects")
        or data_obj.get("topics")
        or []
    )
    if not isinstance(raw_subs, list):
        return []
    out = []
    for s in raw_subs:
        if not isinstance(s, dict):
            continue
        oid = str(s.get("_id") or s.get("id") or "").strip()
        sub_id = str(s.get("subjectId") or oid).strip()
        name = str(s.get("subject") or s.get("name") or s.get("title") or "Subject").strip()
        slug = str(s.get("slug") or "").strip()
        if not slug:
            slug = _pw_slugify(name) + (f"-{oid[-6:]}" if oid else "")
        img = _pw_extract_preview_image(s.get("imageId") or s.get("image") or s.get("icon"))
        out.append({
            "id": oid or sub_id or slug,
            "_id": oid or sub_id or slug,
            "subjectId": sub_id or oid or slug,
            "name": name,
            "subject": name,
            "slug": slug,
            "lectureCount": s.get("lectureCount") or s.get("lectures") or 0,
            "tagCount": s.get("tagCount") or s.get("topicsCount") or 0,
            "image": img,
        })
    return out


def fetch_pw_ar2_batches():
    cached = cache_get("pw_ar2_batches_v3", ttl=300)
    if cached is not None:
        return cached
    resp = _pw_ar2_get(PW_RARESTUDY_BATCHES_URL, timeout=18, retries=2)
    resp.raise_for_status()
    data = sanitize_obj(resp.json())
    raw_batches = extract_list_any(data, ["batches", "data"])
    sorted_batches = sort_batches_current_first(raw_batches)
    compact = []
    for b in sorted_batches:
        if not isinstance(b, dict):
            continue
        bid = str(b.get("_id") or b.get("id") or "").strip()
        if not bid:
            continue
        compact.append({
            "id": bid,
            "_id": bid,
            "name": b.get("name") or b.get("title") or "PW Batch",
            "byName": b.get("byName") or "",
            "language": b.get("language") or "Hinglish",
            "startDate": b.get("startDate") or "",
            "endDate": b.get("endDate") or "",
            "previewImage": _pw_extract_preview_image(b.get("previewImage") or b.get("thumbnail")),
            "slug": b.get("slug") or "",
            "subBatches": b.get("subBatches") if isinstance(b.get("subBatches"), list) else [],
            "_sessionYear": extract_session_year(b),
        })
    payload = {"ok": True, "success": True, "batches": compact, "source": "rarestudy"}
    if compact:
        cache_set("pw_ar2_batches_v3", payload)
    return payload


def fetch_pw_ar2_batch_details(batch_id):
    bid = str(batch_id or "").strip()
    cache_key = f"pw_ar2_details_v3_{bid}"
    cached = cache_get(cache_key, ttl=300)
    if cached is not None:
        return cached
    resp = _pw_ar2_get(f"{PW_AR2_BASE}/api-penpencil/v3/batches/{quote(bid)}/details", timeout=18, retries=2)
    resp.raise_for_status()
    raw = sanitize_obj(resp.json())
    d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else (raw if isinstance(raw, dict) else {})
    subjects = _pw_extract_subjects_from_details(d)
    preview_img = _pw_extract_preview_image(d.get("previewImage") or d.get("thumbnail") or d.get("imageId"))
    clean_desc = _pw_clean_description(d.get("description") or d.get("shortDescription") or "")
    batch_obj = {
        "id": str(d.get("_id") or bid),
        "name": d.get("batchName") or d.get("name") or "PW Batch",
        "batchCode": d.get("batchCode") or "",
        "byName": d.get("byName") or "",
        "language": d.get("language") or "Hinglish",
        "startDate": d.get("startDate") or "",
        "endDate": d.get("endDate") or "",
        "previewImage": preview_img,
        "description": clean_desc,
        "subjects": subjects,
    }
    payload = {"ok": True, "success": True, "batch": batch_obj, "source": "pw_ar2"}
    if subjects:
        cache_set(cache_key, payload)
    return payload


def fetch_pw_ar2_topics(batch_id, subject_slug):
    bid = str(batch_id or "").strip()
    sslug = str(subject_slug or "").strip()
    cache_key = f"pw_ar2_topics_v3_{bid}_{sslug}"
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached
    folders = []
    seen = set()
    for page in range(1, 16):
        try:
            resp = _pw_ar2_get(
                f"{PW_AR2_BASE}/api-penpencil/v2/batches/{quote(bid)}/subject/{quote(sslug)}/topics",
                params={"page": str(page)},
                timeout=16,
                retries=2,
            )
            if not resp.ok:
                break
            raw = sanitize_obj(resp.json())
            rows = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
            if not rows:
                break
            added = 0
            for r in rows:
                if not isinstance(r, dict):
                    continue
                tid = str(r.get("_id") or r.get("id") or r.get("slug") or "").strip()
                key = tid or str(r.get("slug") or r.get("name") or "")
                if key and key not in seen:
                    seen.add(key)
                    folders.append({
                        "id": tid,
                        "_id": tid,
                        "name": r.get("name") or r.get("title") or "Chapter",
                        "slug": r.get("slug") or "",
                        "notesCount": r.get("notes") or 0,
                        "exercisesCount": r.get("exercises") or 0,
                        "videosCount": r.get("videos") or r.get("lectureVideos") or 0,
                    })
                    added += 1
            if added == 0:
                break
        except Exception as exc:
            print(f"[PW_AR2_TOPICS_ERR] bid={bid} slug={sslug} page={page} err={exc}")
            break
    payload = {"ok": True, "success": True, "folders": folders, "source": "pw_ar2"}
    if folders:
        cache_set(cache_key, payload)
    return payload


def _pw_probe_contents_rows(bid, sslug, tag_candidates, api_types, pg):
    for api_type in api_types:
        for tval in tag_candidates:
            if not tval:
                continue
            urls_to_try = []
            if "|" in tval:
                safe_t = quote(tval, safe="|")
                urls_to_try.append(
                    (f"{PW_AR2_BASE}/api-penpencil/v2/batches/{quote(bid)}/subject/{quote(sslug)}/contents?tag={safe_t}&contentType={quote(api_type)}&page={quote(pg)}", None)
                )
            urls_to_try.append(
                (f"{PW_AR2_BASE}/api-penpencil/v2/batches/{quote(bid)}/subject/{quote(sslug)}/contents", {"tag": tval, "contentType": api_type, "page": pg})
            )
            for req_u, req_p in urls_to_try:
                try:
                    resp = _pw_ar2_get(req_u, params=req_p, timeout=16, retries=1)
                    if not resp.ok:
                        continue
                    raw = sanitize_obj(resp.json())
                    rows = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
                    paginate = raw.get("paginate") if isinstance(raw, dict) and isinstance(raw.get("paginate"), dict) else {}
                    if rows:
                        return rows, paginate, api_type
                except Exception as exc:
                    print(f"[PW_AR2_PROBE_ERR] bid={bid} tag={tval} type={api_type} err={exc}")
    return [], {}, api_types[0] if api_types else "videos"


def fetch_pw_ar2_contents(batch_id, subject_slug, tag_slug, ctype="videos", page="1", topic_id=""):
    bid = str(batch_id or "").strip()
    sslug = str(subject_slug or "").strip()
    tag = str(tag_slug or "").strip()
    tid = str(topic_id or "").strip()
    ct = str(ctype or "videos").strip().lower()
    pg = str(page or "1").strip()
    cache_key = f"pw_ar2_contents_v3_{bid}_{sslug}_{tag}_{tid}_{ct}_{pg}"
    cached = cache_get(cache_key, ttl=180)
    if cached is not None:
        return cached

    if ct in ("notes", "pdf", "pdfs"):
        api_types = ["notes", "DppNotes", "videos"]
    elif ct in ("dpp", "dppnotes"):
        api_types = ["DppNotes", "notes", "exercises"]
    elif ct in ("dpp_video", "dppvideos"):
        api_types = ["DppVideos", "videos"]
    elif ct in ("exercises", "quiz"):
        api_types = ["exercises", "DppNotes"]
    else:
        api_types = ["videos"]

    tag_candidates = list(dict.fromkeys([x for x in (tag, tid) if x]))
    rows, paginate, used_type = _pw_probe_contents_rows(bid, sslug, tag_candidates, api_types, pg)

    origin = backend_origin()
    ts_str = str(int(time.time()))
    lectures = []

    for r in rows:
        if not isinstance(r, dict):
            continue
        rid = str(r.get("_id") or r.get("id") or "").strip()
        title = str(r.get("topic") or r.get("title") or r.get("name") or "Lecture").strip()
        thumb = _pw_extract_preview_image(r.get("imageId") or r.get("thumbnail"))

        atts = []
        hw_list = list(r.get("homeworkIds") or [])
        if r.get("attachmentIds"):
            hw_list.append({"note": r.get("note") or "Notes", "topic": title, "attachmentIds": r.get("attachmentIds")})
        if r.get("attachments"):
            hw_list.append({"note": r.get("note") or "Notes", "topic": title, "attachmentIds": r.get("attachments")})

        for hw in hw_list:
            if not isinstance(hw, dict):
                continue
            hw_note = hw.get("note") or "Notes"
            hw_topic = hw.get("topic") or title
            for a in (hw.get("attachmentIds") or []):
                if not isinstance(a, dict):
                    continue
                att_id = str(a.get("_id") or a.get("id") or "").strip()
                p_url = _pw_build_pdf_url(a.get("baseUrl"), a.get("key"))
                lbl = clean_pdf_label(a.get("name") or hw_topic or title)
                att_item = {
                    "_id": att_id,
                    "pdfId": rid,
                    "title": lbl,
                    "category": hw_note,
                    "baseUrl": a.get("baseUrl") or "https://static.pw.live/",
                    "key": a.get("key") or "",
                }
                if p_url:
                    ptok = encode_proxy_token(p_url)
                    msig = make_media_sig(ptok, ts_str, kind="pdf")
                    rel_v = f"/api/protected/pdf/{ptok}?viewer=1&name={quote(lbl)}&ts={ts_str}&sig={msig}"
                    rel_d = f"/api/protected/pdf/{ptok}?download=1&name={quote(lbl)}&ts={ts_str}&sig={msig}"
                    att_item["protectedPdfToken"] = ptok
                    att_item["viewerUrl"] = f"{origin}{rel_v}" if origin else rel_v
                    att_item["downloadUrl"] = f"{origin}{rel_d}" if origin else rel_d
                atts.append(att_item)

        lectures.append({
            "_id": rid,
            "id": rid,
            "scheduleId": rid,
            "videoId": rid,
            "title": title,
            "thumbnail": thumb,
            "duration": r.get("duration") or "",
            "date": r.get("date") or r.get("startTime") or "",
            "isDPPNotes": bool(r.get("isDPPNotes")),
            "attachments": atts,
        })

    payload = {
        "ok": True,
        "success": True,
        "lectures": lectures,
        "rawData": rows,
        "paginate": paginate,
        "usedType": used_type,
        "source": "pw_ar2",
    }
    if rows:
        cache_set(cache_key, payload)
    return payload


def _parse_hls_master_variants(m3u8_url, timeout=5):
    variants = []
    if not m3u8_url or not str(m3u8_url).startswith(("http://", "https://")):
        return variants
    try:
        client = pick_media_client(m3u8_url)
        r = client.get(m3u8_url, timeout=timeout)
        if not r.ok:
            return variants
        txt = r.text or ""
        if "#EXT-X-STREAM-INF" not in txt:
            return variants
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        seen_h = set()
        for i, ln in enumerate(lines):
            if ln.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lines):
                nxt = lines[i + 1]
                if nxt.startswith("#"):
                    continue
                rm = re.search(r"RESOLUTION=\d+x(\d+)", ln)
                bwm = re.search(r"BANDWIDTH=(\d+)", ln)
                h = int(rm.group(1)) if rm else 0
                bw = int(bwm.group(1)) if bwm else 0
                lbl = f"{h}p" if h else (f"{max(144, bw // 1000)}k" if bw else f"Stream {len(variants)+1}")
                if lbl in seen_h:
                    continue
                seen_h.add(lbl)
                variants.append({
                    "label": lbl,
                    "height": h,
                    "url": safe_encode_media_url(urljoin(r.url, nxt)),
                })
        variants.sort(key=lambda x: x.get("height", 0), reverse=True)
    except Exception as exc:
        print(f"[PW_HLS_PEEK_ERR] {exc}")
    return variants


def fetch_pw_ar2_resolve_stream(batch_id, subject_id, schedule_id):
    bid = str(batch_id or "").strip()
    sid = str(subject_id or "").strip()
    cid = str(schedule_id or "").strip()
    if not (bid and cid):
        return {"ok": False, "success": False, "error": "Missing batchId or scheduleId"}

    last_err = "Stream unavailable"
    for api_num in ("2", "1", "3"):
        try:
            resp = _pw_ar2_get(
                f"{PW_AR2_BASE}/api/resolve-stream",
                params={
                    "apiUrl": api_num,
                    "batchId": bid,
                    "subjectId": sid,
                    "subId": sid,
                    "childId": cid,
                    "scheduleId": cid,
                },
                timeout=16,
                retries=1,
            )
            if not resp.ok:
                last_err = f"Resolver HTTP {resp.status_code}"
                continue
            j = sanitize_obj(resp.json())
            if not isinstance(j, dict):
                continue
            inner = j.get("data") if isinstance(j.get("data"), dict) else {}
            raw_base = str(j.get("url") or j.get("video_url") or inner.get("url") or inner.get("video_url") or "").strip()
            raw_sig = str(j.get("signedUrl") or inner.get("signedUrl") or "").strip()
            if not raw_sig:
                pol = j.get("Policy") or j.get("policy") or inner.get("Policy") or inner.get("policy") or ""
                sig = j.get("Signature") or j.get("signature") or inner.get("Signature") or inner.get("signature") or ""
                kpid = j.get("Key-Pair-Id") or j.get("keyPairId") or inner.get("Key-Pair-Id") or inner.get("keyPairId") or ""
                if pol and sig:
                    raw_sig = f"?Policy={pol}&Signature={sig}&Key-Pair-Id={kpid}"

            full_signed = raw_base
            if raw_base and raw_sig and "Policy=" not in raw_base:
                full_signed = f"{raw_base}{raw_sig if raw_sig.startswith('?') else '?' + raw_sig}"

            cdn_stream_url = ""
            if full_signed:
                if "d2.qbg-s1.de5.net" in full_signed or full_signed.split("?")[0].lower().endswith(".docx") or "Policy=" in full_signed:
                    cdn_stream_url = f"{PW_CDN_PROXY_BASE}/stream.m3u8?dnurl={quote(full_signed, safe='')}"
                else:
                    cdn_stream_url = safe_encode_media_url(full_signed)

            fallback_u = str(j.get("m3u8Url") or j.get("streamUrl") or j.get("directPlayUrl") or "").strip()
            final_url = cdn_stream_url or fallback_u

            qualities = []
            raw_q = j.get("qualities") or inner.get("qualities") or []
            if isinstance(raw_q, list):
                for q in raw_q:
                    if isinstance(q, dict) and (q.get("url") or q.get("streamUrl")):
                        qualities.append({
                            "label": str(q.get("label") or q.get("quality") or "HD"),
                            "url": safe_encode_media_url(q.get("url") or q.get("streamUrl")),
                        })

            if not qualities and fallback_u and ".m3u8" in fallback_u.lower():
                master_vars = _parse_hls_master_variants(fallback_u, timeout=4)
                if master_vars:
                    if cdn_stream_url:
                        qualities.append({"label": "Auto (Fast CDN)", "url": cdn_stream_url, "fallbackUrl": fallback_u})
                    for mv in master_vars:
                        qualities.append({"label": mv["label"], "url": mv["url"], "fallbackUrl": cdn_stream_url})

            if not qualities and cdn_stream_url:
                cdn_vars = _parse_hls_master_variants(cdn_stream_url, timeout=4)
                if cdn_vars:
                    qualities.append({"label": "Auto", "url": cdn_stream_url, "fallbackUrl": fallback_u})
                    for cv in cdn_vars:
                        qualities.append({"label": cv["label"], "url": cv["url"], "fallbackUrl": cdn_stream_url})
                else:
                    qualities.append({"label": "HD (Primary)", "url": cdn_stream_url, "fallbackUrl": fallback_u})
                    if fallback_u and fallback_u != cdn_stream_url:
                        qualities.append({"label": "Auto (Alt Server)", "url": fallback_u, "fallbackUrl": cdn_stream_url})

            if final_url:
                proxied_fb = ""
                if is_allowed_media_url(final_url):
                    proxied_fb = _build_protected_stream_payload(final_url, {}).get("stream_url", "")
                return {
                    "ok": True,
                    "success": True,
                    "stream_url": final_url,
                    "fallback_url": fallback_u or proxied_fb,
                    "proxied_url": proxied_fb,
                    "qualities": qualities,
                }
        except Exception as exc:
            last_err = str(exc)
            print(f"[PW_AR2_STREAM_ERR] apiUrl={api_num} bid={bid} cid={cid} err={exc}")

    return {"ok": False, "success": False, "error": last_err}


def fetch_pw_ar2_schedule_details(batch_id, subject_slug, schedule_id):
    bid = str(batch_id or "").strip()
    sslug = str(subject_slug or "").strip()
    sid = str(schedule_id or "").strip()
    if not (bid and sslug and sid):
        return {"ok": False, "success": False, "error": "Missing parameters"}
    try:
        resp = _pw_ar2_get(
            f"{PW_AR2_BASE}/api-penpencil/v1/batches/{quote(bid)}/subject/{quote(sslug)}/schedule/{quote(sid)}/schedule-details",
            timeout=16,
            retries=2,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        return {"ok": True, "success": True, "data": raw.get("data") if isinstance(raw, dict) else {}}
    except Exception as exc:
        print(f"[PW_AR2_SCHED_ERR] bid={bid} sid={sid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}


# ==============================================================================
# VIDYAGRAM (vidyagram.studybeepro.site) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
VG_BASE = os.environ.get("VG_BASE", "https://vidyagram.studybeepro.site").rstrip("/")
VG_DEFAULT_USER_ID = os.environ.get("VG_USER_ID", "6ad040f0194fc7878e76a090").strip()

vg_session = requests.Session()
vg_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{VG_BASE}/",
})


def _vg_get(url, params=None, timeout=16, retries=2):
    last_exc = None
    for attempt in range(retries + 1):
        try:
            resp = vg_session.get(url, params=params, timeout=timeout)
            if resp.ok:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(0.3 * (attempt + 1))
                continue
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.3 * (attempt + 1))
    if last_exc:
        raise last_exc
    raise RuntimeError("Vidyagram upstream request failed")


def _vg_build_hlsproxy_url(raw_master_url):
    raw = str(raw_master_url or "").strip()
    if not raw:
        return ""
    if "hlsproxy.php" in raw:
        return raw
    parsed = urlparse(raw)
    qs = parse_qs(parsed.query)
    parts = [f"url={quote(raw, safe='')}"]
    for key in ("token", "token_path", "expires"):
        vals = qs.get(key)
        if vals and vals[0]:
            parts.append(f"{key}={quote(vals[0], safe='')}")
    return f"{VG_BASE}/hlsproxy.php?{'&'.join(parts)}"


def fetch_vg_batches():
    cached = cache_get("vg_batches_v1", ttl=240)
    if cached is not None:
        return cached
    batches = []
    seen = set()
    try:
        resp = _vg_get(f"{VG_BASE}/batches.php", timeout=15, retries=2)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        rows = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), list) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            bid = str(r.get("id") or r.get("_id") or "").strip()
            if not bid or bid in seen:
                continue
            seen.add(bid)
            batches.append({
                "id": bid,
                "name": r.get("name") or r.get("title") or "Vidyagram Batch",
                "title": r.get("name") or r.get("title") or "Vidyagram Batch",
                "thumbnail": str(r.get("thumbnail") or "").strip(),
                "provider": "vidyagram",
            })
    except Exception as exc:
        print(f"[VG_BATCHES_ERR] {exc}")
    payload = {"ok": True, "success": True, "batches": batches}
    if batches:
        cache_set("vg_batches_v1", payload)
    return payload


def fetch_vg_folder(course_id, path_list=None, user_id=""):
    cid = str(course_id or "").strip()
    uid = str(user_id or VG_DEFAULT_USER_ID).strip()
    plist = path_list if isinstance(path_list, list) else []
    path_json = json.dumps(plist, separators=(",", ":")) if plist else ""
    cache_key = f"vg_folder_v1_{cid}_{path_json}"
    cached = cache_get(cache_key, ttl=150)
    if cached is not None:
        return cached
    try:
        q = {"action": "folder", "courseId": cid, "userId": uid}
        if path_json:
            q["path"] = path_json
        resp = _vg_get(f"{VG_BASE}/api.php", params=q, timeout=16, retries=2)
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else {}
        payload = {
            "ok": True,
            "success": True,
            "path": d.get("path") if isinstance(d.get("path"), list) else plist,
            "folders": d.get("folders") if isinstance(d.get("folders"), list) else [],
            "classes": d.get("classes") if isinstance(d.get("classes"), list) else [],
            "pdfs": d.get("pdfs") if isinstance(d.get("pdfs"), list) else [],
        }
        if payload["folders"] or payload["classes"] or payload["pdfs"]:
            cache_set(cache_key, payload)
        return payload
    except Exception as exc:
        print(f"[VG_FOLDER_ERR] cid={cid} path={path_json} err={exc}")
        return {"ok": False, "success": False, "error": str(exc), "folders": [], "classes": [], "pdfs": []}


def fetch_vg_play(course_id, video_id, title_hint=""):
    cid = str(course_id or "").strip()
    vid = str(video_id or "").strip()
    if not (cid and vid):
        return {"ok": False, "success": False, "error": "Missing course_id or video_id"}
    try:
        resp = _vg_get(
            f"{VG_BASE}/play.php",
            params={"course_id": cid, "video_id": vid},
            timeout=16,
            retries=2,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else {}
        signed_url = str(
            d.get("url")
            or d.get("link")
            or d.get("class_link")
            or d.get("youtubeUrl")
            or d.get("youtube_url")
            or ""
        ).strip()
        if not signed_url:
            return {"ok": False, "success": False, "error": raw.get("msg") or "Stream URL unavailable"}

        yt_id = extract_youtube_id(signed_url)
        if yt_id and ("youtu" in signed_url.lower() or not signed_url.startswith("http")):
            yt_full = f"https://www.youtube.com/watch?v={yt_id}"
            return {
                "ok": True,
                "success": True,
                "type": "youtube",
                "youtubeId": yt_id,
                "stream_url": yt_full,
                "direct_url": yt_full,
                "qualities": [],
            }

        hlsproxy_url = _vg_build_hlsproxy_url(signed_url)
        qualities = []
        variants = _parse_hls_master_variants(hlsproxy_url, timeout=5)
        if variants:
            qualities.append({"label": "Auto", "url": hlsproxy_url, "fallbackUrl": signed_url})
            for v in variants:
                qualities.append({"label": v["label"], "url": v["url"], "fallbackUrl": hlsproxy_url})
        else:
            qualities.append({"label": "Auto (HD)", "url": hlsproxy_url, "fallbackUrl": signed_url})

        proxied_fb = ""
        if is_allowed_media_url(hlsproxy_url):
            proxied_fb = _build_protected_stream_payload(hlsproxy_url, {"title": title_hint}).get("stream_url", "")
        return {
            "ok": True,
            "success": True,
            "type": "hls",
            "stream_url": hlsproxy_url,
            "direct_url": signed_url,
            "fallback_url": proxied_fb or signed_url,
            "expiresAt": d.get("expiresAt"),
            "qualities": qualities,
        }
    except Exception as exc:
        print(f"[VG_PLAY_ERR] cid={cid} vid={vid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}


def fetch_vg_pdf(course_id, pdf_id, title_hint="Vidyagram Notes"):
    cid = str(course_id or "").strip()
    pid = str(pdf_id or "").strip()
    if not (cid and pid):
        return {"ok": False, "success": False, "error": "Missing course_id or pdf_id"}
    try:
        resp = _vg_get(
            f"{VG_BASE}/play.php",
            params={"type": "pdf", "course_id": cid, "pdf_id": pid},
            timeout=16,
            retries=2,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else {}
        pdf_url = str(d.get("url") or "").strip()
        if not pdf_url:
            return {"ok": False, "success": False, "error": raw.get("msg") or "PDF URL unavailable"}
        lbl = clean_pdf_label(title_hint or d.get("fileName") or "Vidyagram Notes")
        payload = _build_protected_pdf_payload(pdf_url, lbl)
        payload["rawSignedUrl"] = pdf_url
        return payload
    except Exception as exc:
        print(f"[VG_PDF_ERR] cid={cid} pid={pid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}


# ==============================================================================
# SELECTIONWAY (swstudyhulk.edgeone.dev) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
SW_BASE = os.environ.get("SW_BASE", "https://swstudyhulk.edgeone.dev").rstrip("/")

sw_session = requests.Session()
sw_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{SW_BASE}/",
})


def _sw_request(method, url, params=None, json_body=None, timeout=18, retries=2):
    last_exc = None
    for attempt in range(retries + 1):
        try:
            if method == "POST":
                resp = sw_session.post(url, json=json_body, timeout=timeout)
            else:
                resp = sw_session.get(url, params=params, timeout=timeout)
            if resp.ok:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(0.3 * (attempt + 1))
                continue
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.3 * (attempt + 1))
    if last_exc:
        raise last_exc
    raise RuntimeError("SelectionWay upstream request failed")


def _sw_parse_json_list(val):
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x or "").strip() and str(x).strip() != "[object Object]"]
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x or "").strip() and str(x).strip() != "[object Object]"]
        except Exception:
            pass
    return []


def fetch_sw_batches():
    cached = cache_get("sw_batches_v1", ttl=240)
    if cached is not None:
        return cached
    batches = []
    seen = set()
    try:
        resp = _sw_request("GET", f"{SW_BASE}/api/batches", timeout=18, retries=2)
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        rows = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            bid = str(r.get("id") or r.get("_id") or "").strip()
            if not bid or bid in seen:
                continue
            seen.add(bid)
            thumb = str(r.get("banner") or r.get("bannerSquare") or r.get("facultyImage") or "").strip()
            cnt = r.get("_count") if isinstance(r.get("_count"), dict) else {}
            batches.append({
                "id": bid,
                "title": r.get("title") or r.get("name") or "SelectionWay Batch",
                "shortDescription": str(r.get("shortDescription") or "").strip(),
                "description": _sw_parse_json_list(r.get("description")),
                "highlights": _sw_parse_json_list(r.get("highlights")),
                "thumbnail": thumb,
                "banner": str(r.get("banner") or "").strip(),
                "bannerSquare": str(r.get("bannerSquare") or "").strip(),
                "facultyName": str(r.get("facultyName") or "").strip(),
                "facultyImage": str(r.get("facultyImage") or "").strip(),
                "mainCategory": str(r.get("mainCategory") or "").strip(),
                "validity": str(r.get("validity") or "").strip(),
                "isLive": bool(r.get("isLive")),
                "isRecorded": bool(r.get("isRecorded")),
                "classesCount": int(cnt.get("classes") or 0),
                "topicsCount": int(cnt.get("topics") or 0),
                "sourceCreatedAt": str(r.get("sourceCreatedAt") or ""),
                "provider": "selectionway",
            })
    except Exception as exc:
        print(f"[SW_BATCHES_ERR] {exc}")
    payload = {"ok": True, "success": True, "batches": batches}
    if batches:
        cache_set("sw_batches_v1", payload)
    return payload


def _sw_extract_data_obj(raw):
    if isinstance(raw, list):
        return {"classes": raw}
    if not isinstance(raw, dict):
        return {}
    inner = raw.get("data")
    if isinstance(inner, list):
        return {"classes": inner}
    if isinstance(inner, dict):
        return inner
    return raw


def _sw_payload_has_content(d):
    if not isinstance(d, dict):
        return False
    list_keys = (
        "classes", "topics", "subjects", "videos", "lectures",
        "recordedClasses", "vodClasses", "liveClasses", "upcomingClasses",
        "chapters", "folders", "modules", "sections", "items", "pdfs", "notes", "materials",
    )
    for k in list_keys:
        v = d.get(k)
        if isinstance(v, list) and len(v) > 0:
            return True
        if isinstance(v, dict) and len(v) > 0:
            return True
    course = d.get("course")
    if isinstance(course, dict):
        for k in ("classes", "topics", "subjects", "videos", "lectures", "pdfs"):
            v = course.get(k)
            if isinstance(v, list) and len(v) > 0:
                return True
    return False


def _sw_merge_payloads(base_d, new_d):
    if not isinstance(base_d, dict):
        base_d = {}
    if not isinstance(new_d, dict):
        return base_d
    merged = dict(base_d)
    for k, v in new_d.items():
        if v is None:
            continue
        if isinstance(v, list):
            if len(v) > 0:
                existing = merged.get(k)
                if not isinstance(existing, list) or len(existing) == 0:
                    merged[k] = v
                elif len(v) > len(existing):
                    merged[k] = v
        elif isinstance(v, dict):
            if len(v) > 0:
                existing = merged.get(k)
                if not isinstance(existing, dict) or len(existing) == 0:
                    merged[k] = v
                else:
                    merged[k] = {**existing, **v}
        elif not merged.get(k):
            merged[k] = v
    return merged


def fetch_sw_batch_classes(batch_id, force=False):
    bid = str(batch_id or "").strip()
    if not bid:
        return {"ok": False, "success": False, "error": "Missing batch_id"}
    cache_key = f"sw_classes_v2_{bid}"
    if not force:
        cached = cache_get(cache_key, ttl=180)
        if cached is not None:
            return cached

    merged = {}
    last_err = "Could not load batch content"
    qbid = quote(bid)
    suffixes = (
        f"/api/batches/{qbid}/classes?limit=2000",
        f"/api/batches/{qbid}/classes",
        f"/api/batches/{qbid}",
        f"/api/batches/{qbid}/topics",
        f"/api/batches/{qbid}/recorded",
        f"/api/batches/{qbid}/vod",
        f"/api/batches/{qbid}/content",
        f"/api/batches/{qbid}/classes?type=recorded",
    )
    for idx, suffix in enumerate(suffixes):
        try:
            resp = _sw_request("GET", f"{SW_BASE}{suffix}", timeout=20, retries=1)
            if not resp.ok:
                last_err = f"SelectionWay HTTP {resp.status_code}"
                continue
            raw = sanitize_obj(resp.json())
            d = _sw_extract_data_obj(raw)
            if d:
                merged = _sw_merge_payloads(merged, d)
                has_cls = any(
                    isinstance(merged.get(k), list) and len(merged.get(k)) > 0
                    for k in ("classes", "videos", "lectures", "recordedClasses", "vodClasses")
                )
                has_top = any(
                    isinstance(merged.get(k), list) and len(merged.get(k)) > 0
                    for k in ("topics", "subjects", "chapters")
                )
                if has_cls and (has_top or idx >= 1):
                    break
        except Exception as exc:
            last_err = str(exc)
            print(f"[SW_CLASSES_ERR] bid={bid} suffix={suffix} err={exc}")

    if merged:
        payload = {"ok": True, "success": True, "data": merged}
        if _sw_payload_has_content(merged):
            cache_set(cache_key, payload)
        return payload
    return {"ok": False, "success": False, "error": last_err}


def fetch_sw_topic_classes(batch_id, topic_id):
    bid = str(batch_id or "").strip()
    tid = str(topic_id or "").strip()
    if not (bid and tid):
        return {"ok": False, "success": False, "error": "Missing batch_id or topic_id"}
    cache_key = f"sw_topic_cls_v1_{bid}_{tid}"
    cached = cache_get(cache_key, ttl=180)
    if cached is not None:
        return cached
    qbid = quote(bid)
    qtid = quote(tid)
    suffixes = (
        f"/api/batches/{qbid}/topics/{qtid}/classes",
        f"/api/batches/{qbid}/classes?topicId={qtid}&limit=1000",
        f"/api/batches/{qbid}/classes?subjectId={qtid}&limit=1000",
        f"/api/topics/{qtid}/classes",
        f"/api/batches/{qbid}/topics/{qtid}",
    )
    for suffix in suffixes:
        try:
            resp = _sw_request("GET", f"{SW_BASE}{suffix}", timeout=18, retries=1)
            if not resp.ok:
                continue
            raw = sanitize_obj(resp.json())
            d = _sw_extract_data_obj(raw)
            if _sw_payload_has_content(d):
                payload = {"ok": True, "success": True, "data": d}
                cache_set(cache_key, payload)
                return payload
        except Exception as exc:
            print(f"[SW_TOPIC_CLS_ERR] bid={bid} tid={tid} suffix={suffix} err={exc}")
    return {"ok": False, "success": False, "error": "No topic classes found"}


def fetch_sw_video_details(params):
    p = params if isinstance(params, dict) else {}
    bid = str(p.get("batchId") or p.get("batch_id") or "").strip()
    cid = str(p.get("classId") or p.get("class_id") or "").strip()
    class_link = str(p.get("classLink") or p.get("class_link") or "").strip()
    recordings = p.get("recordings") if isinstance(p.get("recordings"), list) else []
    pdfs = p.get("pdfs") if isinstance(p.get("pdfs"), list) else []
    title_hint = str(p.get("title") or "SelectionWay Lecture").strip()

    body = {
        "batchId": bid,
        "classId": cid,
        "grantedAt": int(time.time() * 1000),
        "deviceId": str(p.get("deviceId") or f"dev_{secrets.token_hex(12)}"),
        "classLink": class_link,
        "recordings": recordings,
        "pdfs": pdfs,
    }
    d = {}
    try:
        resp = _sw_request("POST", f"{SW_BASE}/api/video-details", json_body=body, timeout=16, retries=2)
        if resp.ok:
            raw = sanitize_obj(resp.json())
            if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
                d = raw["data"]
    except Exception as exc:
        print(f"[SW_VIDEO_DETAILS_ERR] bid={bid} cid={cid} err={exc}")

    final_link = str(d.get("classLink") or class_link or "").strip()
    final_recs = d.get("recordings") if isinstance(d.get("recordings"), list) and d.get("recordings") else recordings
    final_pdfs = d.get("pdfs") if isinstance(d.get("pdfs"), list) and d.get("pdfs") else pdfs

    yt_id = extract_youtube_id(final_link)
    if yt_id and ("youtu" in final_link.lower() or not final_link.startswith("http")):
        yt_full = f"https://www.youtube.com/watch?v={yt_id}"
        return {
            "ok": True,
            "success": True,
            "type": "youtube",
            "youtubeId": yt_id,
            "stream_url": yt_full,
            "qualities": [],
            "pdfs": final_pdfs,
        }

    qualities = []
    primary_stream = ""
    fallback_stream = ""

    if final_link:
        sw_stream_url = f"{SW_BASE}/api/stream?url={quote(final_link, safe='')}" if ".m3u8" in final_link.lower() and "/api/stream" not in final_link else final_link
        primary_stream = sw_stream_url
        fallback_stream = final_link
        variants = _parse_hls_master_variants(sw_stream_url, timeout=5)
        if variants:
            qualities.append({"label": "Auto", "url": sw_stream_url, "fallbackUrl": final_link})
            for v in variants:
                qualities.append({"label": v["label"], "url": v["url"], "fallbackUrl": sw_stream_url})
        else:
            qualities.append({"label": "Auto (HD)", "url": sw_stream_url, "fallbackUrl": final_link})

    # Add MP4 recording options if no HLS variants or as extra fallback
    if final_recs:
        def _rec_score(item):
            m = re.search(r"(\d+)", str(item.get("quality") or ""))
            return int(m.group(1)) if m else 0

        sorted_recs = sorted([r for r in final_recs if isinstance(r, dict) and r.get("url")], key=_rec_score, reverse=True)
        for rec in sorted_recs:
            ru = str(rec.get("url") or "").strip()
            qlbl = str(rec.get("quality") or "HD").strip()
            if not primary_stream:
                primary_stream = f"{SW_BASE}/api/file?url={quote(ru, safe='')}"
                fallback_stream = ru
            if not any(q["label"].lower().startswith(qlbl.lower()) for q in qualities):
                qualities.append({
                    "label": f"{qlbl} (MP4)",
                    "url": f"{SW_BASE}/api/file?url={quote(ru, safe='')}",
                    "fallbackUrl": ru,
                })

    if not primary_stream:
        return {"ok": False, "success": False, "error": "Stream not available", "pdfs": final_pdfs}

    proxied_fb = ""
    if is_allowed_media_url(primary_stream):
        proxied_fb = _build_protected_stream_payload(primary_stream, {"title": title_hint}).get("stream_url", "")

    return {
        "ok": True,
        "success": True,
        "type": "hls" if ".m3u8" in primary_stream.lower() else "mp4",
        "stream_url": primary_stream,
        "fallback_url": proxied_fb or fallback_stream,
        "qualities": qualities,
        "pdfs": final_pdfs,
    }



# ==============================================================================
# VIBRANT (vibrant.studybeepro.site) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
VIB_BASE = os.environ.get("VIB_BASE", "https://vibrante.studybeepro.site").rstrip("/")

vib_session = requests.Session()
vib_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{VIB_BASE}/",
})


def _fetch_classx_studybee_batches(base_url, session_obj, cache_key, provider_slug, default_title):
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached
    batches = []
    seen = set()
    try:
        resp = session_obj.get(f"{base_url}/batches.php", timeout=15)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        rows = []
        if isinstance(data, dict):
            for k in ("batches", "data", "courses", "items"):
                if isinstance(data.get(k), list):
                    rows = data[k]
                    break
        elif isinstance(data, list):
            rows = data
        for r in rows:
            if not isinstance(r, dict):
                continue
            cid = str(r.get("course_id") or r.get("id") or r.get("_id") or "").strip()
            if not cid or cid in seen:
                continue
            seen.add(cid)
            batches.append({
                "id": cid,
                "course_id": cid,
                "title": r.get("title") or r.get("name") or default_title,
                "thumbnail": str(r.get("thumbnail") or r.get("image") or r.get("banner") or "").strip(),
                "provider": provider_slug,
            })
    except Exception as exc:
        print(f"[{provider_slug.upper()}_BATCHES_ERR] {exc}")
    payload = {"ok": True, "success": True, "batches": batches}
    if batches:
        cache_set(cache_key, payload)
    return payload


def _fetch_classx_studybee_live(base_url, session_obj, cache_prefix, course_id, start="-1", live_status="1,2"):
    cid = clean_course_id(course_id)
    cache_key = f"{cache_prefix}_live_{cid}_{start}_{live_status}"
    cached = cache_get(cache_key, ttl=90)
    if cached is not None:
        return cached
    live_list = []
    upcoming_list = []
    try:
        resp = session_obj.get(
            f"{base_url}/api.php",
            params={
                "mode": "live",
                "course_id": cid,
                "start": str(start or "-1"),
                "live_status": str(live_status or "1,2"),
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        live_list = data.get("live") if isinstance(data, dict) and isinstance(data.get("live"), list) else []
        upcoming_list = data.get("upcoming") if isinstance(data, dict) and isinstance(data.get("upcoming"), list) else []
    except Exception as exc:
        print(f"[{cache_prefix.upper()}_LIVE_ERR] cid={cid} err={exc}")
    payload = {"ok": True, "success": True, "live": live_list, "upcoming": upcoming_list}
    cache_set(cache_key, payload)
    return payload


def _fetch_classx_studybee_folder(base_url, session_obj, cache_prefix, course_id, parent_id="", start="0"):
    cid = clean_course_id(course_id)
    pid = str(parent_id or "").strip()
    st = str(start or "0")
    candidates = [pid] if pid != "" else ["-1", "", "0"]

    for cand_pid in candidates:
        cache_key = f"{cache_prefix}_folder_{cid}_{cand_pid or 'root'}_{st}"
        cached = cache_get(cache_key, ttl=150)
        if cached is not None:
            return cached
        try:
            q = {"course_id": cid, "start": st}
            if cand_pid != "":
                q["parent_id"] = cand_pid
            resp = session_obj.get(f"{base_url}/api.php", params=q, timeout=15)
            resp.raise_for_status()
            data = sanitize_obj(resp.json())
            items = data.get("items") if isinstance(data, dict) and isinstance(data.get("items"), list) else []
            raw_data = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), list) else []
            data_by_id = {}
            for d_row in raw_data:
                if isinstance(d_row, dict) and d_row.get("id") is not None:
                    data_by_id[str(d_row["id"])] = d_row
            merged_items = []
            for it in items:
                if not isinstance(it, dict):
                    continue
                it_copy = dict(it)
                extra = data_by_id.get(str(it_copy.get("id") or ""))
                if extra and not it_copy.get("pdf_link") and extra.get("pdf_link"):
                    it_copy["pdf_link"] = extra["pdf_link"]
                merged_items.append(it_copy)
            if merged_items:
                resolved_pid = str(data.get("parent_id") if data.get("parent_id") is not None else (cand_pid or "-1"))
                payload = {
                    "ok": True,
                    "success": True,
                    "parent_id": resolved_pid,
                    "next_start": data.get("next_start"),
                    "items": merged_items,
                }
                cache_set(cache_key, payload)
                return payload
        except Exception as exc:
            print(f"[{cache_prefix.upper()}_FOLDER_ERR] cid={cid} pid={cand_pid} err={exc}")

    return {"ok": True, "success": True, "parent_id": candidates[0] if candidates else "-1", "next_start": None, "items": []}


def _fetch_classx_studybee_play(base_url, session_obj, log_tag, default_title, course_id, video_id):
    cid = clean_course_id(course_id)
    vid = str(video_id or "").strip()
    if not cid or not vid:
        return {"ok": False, "success": False, "error": "Missing parameters"}
    try:
        resp = session_obj.get(
            f"{base_url}/play.php",
            params={"course_id": cid, "video_id": vid},
            timeout=15,
        )
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        v = raw.get("video") if isinstance(raw, dict) and isinstance(raw.get("video"), dict) else {}
        title = v.get("title") or default_title
        thumb = str(v.get("thumbnail") or "").strip()
        duration = v.get("duration_secs") or v.get("duration") or 0

        pdf_raw = str(v.get("pdf_link") or "").strip()
        pdf_proxy = f"{base_url}/pdf.php?url={quote(safe_encode_media_url(pdf_raw), safe='')}" if pdf_raw else ""
        pdf_payload = {}
        if pdf_proxy and is_allowed_media_url(pdf_proxy):
            pdf_payload = _build_protected_pdf_payload(pdf_proxy, clean_pdf_label(title))

        def _q_sort_key(lbl):
            m = re.search(r"(\d+)", str(lbl or ""))
            if m:
                return int(m.group(1))
            low = str(lbl or "").lower()
            if "high" in low:
                return 720
            if "med" in low:
                return 480
            if "low" in low:
                return 240
            return 0

        raw_qs = [q for q in (v.get("qualities") or []) if isinstance(q, dict) and str(q.get("url") or "").strip()]
        vod_qs = [q for q in raw_qs if str(q.get("source") or "").lower() in ("encrypted_links", "download_links")]
        picked_qs = vod_qs if vod_qs else raw_qs
        seen_labels = set()
        qualities = []
        best_signed_q = ""
        for q in picked_qs:
            qu = str(q.get("url") or "").strip()
            qlbl = str(q.get("quality") or "HD").strip()
            qkey = qlbl.lower()
            if qkey in seen_labels or not is_allowed_media_url(qu):
                continue
            seen_labels.add(qkey)
            if not best_signed_q:
                best_signed_q = qu
            hls_proxy_u = f"{base_url}/hls.php?url={quote(qu, safe='')}" if ".m3u8" in qu.lower() and "/hls.php" not in qu else qu
            sp = _build_protected_stream_payload(hls_proxy_u, {"title": title, "thumbnail": thumb})
            qualities.append({
                "quality": qlbl,
                "label": qlbl,
                "url": hls_proxy_u,
                "fallbackUrl": sp["stream_url"],
            })
        qualities.sort(key=lambda x: _q_sort_key(x.get("label")), reverse=True)

        stream_raw = str(v.get("download_url") or best_signed_q or v.get("url") or "").strip()
        if stream_raw and ".m3u8" in stream_raw.lower() and "/hls.php" not in stream_raw:
            stream_raw = f"{base_url}/hls.php?url={quote(stream_raw, safe='')}"
        stream_payload = {}
        if stream_raw and is_allowed_media_url(stream_raw):
            stream_payload = _build_protected_stream_payload(stream_raw, {
                "title": title,
                "thumbnail": thumb,
                "duration": duration,
                "doubt_pdf": pdf_proxy,
            })

        return {
            "ok": True,
            "success": True,
            "title": title,
            "thumbnail": thumb,
            "duration": duration,
            "stream_url": stream_payload.get("stream_url", ""),
            "direct_stream_url": stream_raw,
            "qualities": qualities,
            "pdf": pdf_payload,
            "pdf_proxy_url": pdf_proxy,
        }
    except Exception as exc:
        print(f"[{log_tag}_PLAY_ERR] cid={cid} vid={vid} err={exc}")
        return {"ok": False, "success": False, "error": str(exc)}


def fetch_vib_batches():
    return _fetch_classx_studybee_batches(VIB_BASE, vib_session, "vib_batches_all", "vibrant", "Vibrant Batch")


def fetch_vib_live(course_id, start="-1", live_status="1,2"):
    return _fetch_classx_studybee_live(VIB_BASE, vib_session, "vib", course_id, start=start, live_status=live_status)


def fetch_vib_folder(course_id, parent_id="", start="0"):
    return _fetch_classx_studybee_folder(VIB_BASE, vib_session, "vib", course_id, parent_id=parent_id, start=start)


def fetch_vib_play(course_id, video_id):
    return _fetch_classx_studybee_play(VIB_BASE, vib_session, "VIB", "Vibrant Lecture", course_id, video_id)


# ==============================================================================
# YES OFFICER (yes.studybeepro.site) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
YES_BASE = os.environ.get("YES_BASE", "https://yes.studybeepro.site").rstrip("/")

yes_session = requests.Session()
yes_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{YES_BASE}/",
})


def fetch_yes_batches():
    return _fetch_classx_studybee_batches(YES_BASE, yes_session, "yes_batches_all", "yes_officer", "Yes Officer Batch")


def fetch_yes_live(course_id, start="-1", live_status="1,2"):
    return _fetch_classx_studybee_live(YES_BASE, yes_session, "yes", course_id, start=start, live_status=live_status)


def fetch_yes_folder(course_id, parent_id="-1", start="0"):
    return _fetch_classx_studybee_folder(YES_BASE, yes_session, "yes", course_id, parent_id=parent_id, start=start)


def fetch_yes_play(course_id, video_id):
    return _fetch_classx_studybee_play(YES_BASE, yes_session, "YES", "Yes Officer Lecture", course_id, video_id)


# ==============================================================================
# ROJGAR W/ ANKIT (rwa.studybeepro.site) BACKEND FALLBACK + PROXY RESOLVERS
# ==============================================================================
RWA_BASE = os.environ.get("RWA_BASE", "https://rwa.studybeepro.site").rstrip("/")
RWA_PDF_THUMB = "https://media-legacy.rojgarwithankit.co.in/digital-courses/media/images/placeholders/pdf-thumbnail.png"

rwa_session = requests.Session()
rwa_session.headers.update({
    "User-Agent": _UA_MOBILE,
    "Accept": "application/json, text/plain, */*",
    "Referer": f"{RWA_BASE}/",
    "Origin": RWA_BASE,
})


def _rwa_wrap_hls(raw_url):
    u = str(raw_url or "").strip()
    if not u:
        return ""
    if ".m3u8" in u.lower() and "/hls.php" not in u:
        return f"{RWA_BASE}/hls.php?url={quote(u, safe='')}"
    return u


def fetch_rwa_batches():
    cached = cache_get("rwa_batches_all", ttl=240)
    if cached is not None:
        return cached
    batches = []
    seen = set()
    try:
        resp = rwa_session.get(f"{RWA_BASE}/batches.php", timeout=15)
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        rows = []
        if isinstance(data, dict):
            for k in ("batches", "data", "courses", "items"):
                v = data.get(k)
                if isinstance(v, list):
                    rows = v
                    break
                if isinstance(v, dict) and isinstance(v.get("items"), list):
                    rows = v["items"]
                    break
        elif isinstance(data, list):
            rows = data
        for r in rows:
            if not isinstance(r, dict):
                continue
            cid = str(r.get("course_id") or r.get("id") or r.get("_id") or "").strip()
            if not cid or cid in seen:
                continue
            seen.add(cid)
            batches.append({
                "id": cid,
                "course_id": cid,
                "title": r.get("title") or r.get("name") or "RWA Batch",
                "thumbnail": str(r.get("thumbnail") or r.get("image") or r.get("banner") or "").strip(),
                "is_combo": bool(r.get("is_combo") or r.get("isCombo") or r.get("combo")),
                "provider": "rwa",
            })
    except Exception as exc:
        print(f"[RWA_BATCHES_ERR] {exc}")
    payload = {"ok": True, "success": True, "batches": batches}
    if batches:
        cache_set("rwa_batches_all", payload)
    return payload


def fetch_rwa_combo(course_id):
    cid = clean_course_id(course_id)
    cache_key = f"rwa_combo_{cid}"
    cached = cache_get(cache_key, ttl=240)
    if cached is not None:
        return cached
    items = []
    for path, params in (
        ("/batches.php", {"action": "combo", "course_id": cid}),
        ("/api.php", {"action": "combo", "course_id": cid}),
        ("/owned_content_api.php", {"action": "combo", "course_id": cid}),
    ):
        try:
            resp = rwa_session.get(f"{RWA_BASE}{path}", params=params, timeout=14)
            if not resp.ok:
                continue
            raw = sanitize_obj(resp.json())
            rows = []
            if isinstance(raw, dict):
                for k in ("courses", "batches", "items", "combo", "data"):
                    v = raw.get(k)
                    if isinstance(v, list) and v:
                        rows = v
                        break
                    if isinstance(v, dict):
                        for nk in ("courses", "batches", "items"):
                            if isinstance(v.get(nk), list) and v[nk]:
                                rows = v[nk]
                                break
                        if rows:
                            break
            elif isinstance(raw, list):
                rows = raw
            if rows:
                for r in rows:
                    if not isinstance(r, dict):
                        continue
                    sub_id = str(r.get("course_id") or r.get("id") or r.get("_id") or "").strip()
                    if not sub_id:
                        continue
                    items.append({
                        "id": sub_id,
                        "course_id": sub_id,
                        "title": r.get("title") or r.get("name") or f"Course {sub_id}",
                        "thumbnail": str(r.get("thumbnail") or r.get("image") or "").strip(),
                    })
                if items:
                    break
        except Exception as exc:
            print(f"[RWA_COMBO_ERR] cid={cid} path={path} err={exc}")
    payload = {"ok": True, "success": True, "courses": items}
    cache_set(cache_key, payload)
    return payload


def fetch_rwa_owned(content_type, course_id, subject_id="", chapter_id="", cursor="", limit="50"):
    cid = clean_course_id(course_id)
    sid = str(subject_id or "").strip()
    chid = str(chapter_id or "").strip()
    cur = str(cursor or "").strip()
    lim = str(limit or "50")
    cache_key = f"rwa_owned_{content_type}_{cid}_{sid}_{chid}_{cur}_{lim}"
    cached = cache_get(cache_key, ttl=150)
    if cached is not None:
        return cached
    items = []
    next_cursor = None
    try:
        q = {"type": content_type, "course_id": cid, "limit": lim}
        if sid:
            q["subject_id"] = sid
        if chid:
            q["chapter_id"] = chid
        if cur:
            q["cursor"] = cur
        resp = rwa_session.get(f"{RWA_BASE}/owned_content_api.php", params=q, timeout=16)
        resp.raise_for_status()
        raw = sanitize_obj(resp.json())
        d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else (raw if isinstance(raw, dict) else {})
        raw_items = d.get("items") if isinstance(d.get("items"), list) else (raw.get("items") if isinstance(raw, dict) and isinstance(raw.get("items"), list) else [])
        next_cursor = d.get("nextCursor") if isinstance(d, dict) else None
        for it in raw_items:
            if isinstance(it, dict):
                items.append(it)
    except Exception as exc:
        print(f"[RWA_OWNED_ERR] type={content_type} cid={cid} sid={sid} chid={chid} err={exc}")
    payload = {"ok": True, "success": True, "type": content_type, "items": items, "nextCursor": next_cursor}
    if items:
        cache_set(cache_key, payload)
    return payload


def _rwa_normalize_url(raw_url):
    u = str(raw_url or "").strip()
    if not u:
        return ""
    if u.startswith(("http://", "https://")):
        return u
    return urljoin(f"{RWA_BASE}/", u.lstrip("/"))


def _rwa_extract_stream_url(raw, d, v):
    containers = [v, raw, d]
    for sub_k in ("lesson", "media", "stream", "player"):
        for src in (raw, d, v):
            if isinstance(src, dict) and isinstance(src.get(sub_k), dict):
                containers.append(src[sub_k])
    for c in containers:
        if not isinstance(c, dict):
            continue
        for k in ("url", "hls_url", "hlsUrl", "stream_url", "streamUrl", "video_url", "videoUrl", "play_url", "playUrl", "m3u8", "m3u8_url", "file_url", "fileUrl", "hls", "link"):
            val = str(c.get(k) or "").strip()
            if val and not val.lower().endswith(".pdf") and ".pdf?" not in val.lower():
                return _rwa_normalize_url(val)
        srcs = c.get("sources") or c.get("qualities") or c.get("links") or []
        if isinstance(srcs, list):
            for s in srcs:
                if isinstance(s, dict):
                    su = str(s.get("url") or s.get("src") or s.get("path") or s.get("link") or "").strip()
                    if su and not su.lower().endswith(".pdf"):
                        return _rwa_normalize_url(su)
    return ""


def fetch_rwa_play(course_id, lesson_id, title_hint=""):
    cid = clean_course_id(course_id)
    lid = str(lesson_id or "").strip()
    if not cid or not lid:
        return {"ok": False, "success": False, "error": "Missing parameters"}
    raw = {}
    last_err = "Play endpoint unavailable"
    for q in (
        {"course_id": cid, "lesson_id": lid},
        {"course_id": cid, "video_id": lid},
        {"course_id": cid, "id": lid},
        {"course_id": cid, "lesson_id": lid, "video_id": lid},
    ):
        try:
            resp = rwa_session.get(f"{RWA_BASE}/play.php", params=q, timeout=15)
            if not resp.ok:
                last_err = f"RWA play HTTP {resp.status_code}"
                continue
            cand = sanitize_obj(resp.json())
            if isinstance(cand, dict) and (cand.get("video") or cand.get("pdfs") or cand.get("data") or cand.get("url") or cand.get("stream_url")):
                raw = cand
                break
        except Exception as exc:
            last_err = str(exc)
    if not raw:
        return {"ok": False, "success": False, "error": last_err}

    d = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    v = raw.get("video") if isinstance(raw.get("video"), dict) else (d.get("video") if isinstance(d.get("video"), dict) else {})
    title = v.get("title") or raw.get("title") or d.get("title") or title_hint or "RWA Lecture"
    thumb = str(v.get("thumbnail") or raw.get("thumbnail") or d.get("thumbnail") or "").strip()
    duration = v.get("duration") or raw.get("duration") or d.get("duration") or 0

    raw_pdfs = []
    for src in (raw, v, d):
        if not isinstance(src, dict):
            continue
        for pk in ("pdfs", "notes", "attachments", "documents", "files"):
            pv = src.get(pk)
            if isinstance(pv, list):
                raw_pdfs.extend(pv)

    pdfs = []
    seen_pdfs = set()

    def _add_rwa_pdf(pu_raw, plbl_raw=""):
        pu = _rwa_normalize_url(pu_raw)
        if not pu:
            return
        enc_pu = safe_encode_media_url(pu)
        if enc_pu in seen_pdfs:
            return
        seen_pdfs.add(enc_pu)
        plbl = clean_pdf_label(plbl_raw or f"{title} Notes")
        pp = _build_protected_pdf_payload(enc_pu, plbl) if is_allowed_media_url(enc_pu) else {}
        pdfs.append({
            "title": plbl,
            "url": enc_pu,
            "viewerUrl": pp.get("viewerUrl", ""),
            "downloadUrl": pp.get("downloadUrl", ""),
        })

    for p in raw_pdfs:
        if isinstance(p, dict):
            pu = str(p.get("url") or p.get("pdf_link") or p.get("pdfUrl") or p.get("file_url") or p.get("fileUrl") or p.get("link") or "").strip()
            if pu:
                _add_rwa_pdf(pu, p.get("title") or p.get("name") or f"{title} Notes")
        elif isinstance(p, str) and p.strip():
            _add_rwa_pdf(p.strip(), f"{title} Notes")

    for src in (v, raw, d):
        if isinstance(src, dict):
            for sk in ("pdf_link", "pdf_url", "pdfUrl", "notes_url"):
                spdf = str(src.get(sk) or "").strip()
                if spdf:
                    _add_rwa_pdf(spdf, f"{title} Notes")

    stream_raw = _rwa_extract_stream_url(raw, d, v)
    if stream_raw:
        yt_id = extract_youtube_id(stream_raw)
        if yt_id and ("youtu" in stream_raw.lower() or not stream_raw.startswith("http")):
            yt_full = f"https://www.youtube.com/watch?v={yt_id}"
            return {
                "ok": True,
                "success": True,
                "type": "youtube",
                "title": title,
                "thumbnail": thumb,
                "duration": duration,
                "youtubeId": yt_id,
                "stream_url": yt_full,
                "fallback_url": yt_full,
                "qualities": [],
                "pdfs": pdfs,
            }

    hls_upstream_u = _rwa_wrap_hls(stream_raw) if stream_raw else ""

    def _wrap_for_browser(u):
        norm = _rwa_wrap_hls(_rwa_normalize_url(u))
        if not norm:
            return ""
        if is_allowed_media_url(norm):
            return _build_protected_stream_payload(norm, {
                "title": title,
                "thumbnail": thumb,
                "duration": duration,
                "doubt_pdf": pdfs[0]["url"] if pdfs else "",
            }).get("stream_url", "")
        return norm

    # Primary stream_url MUST be Render-proxied because rwa.studybeepro.site blocks cross-origin CORS from GitHub Pages
    proxied_primary = _wrap_for_browser(hls_upstream_u) if hls_upstream_u else ""
    direct_cdn_fallback = ""
    if stream_raw and "rwa.studybeepro.site" not in stream_raw.lower() and is_allowed_media_url(stream_raw):
        direct_cdn_fallback = _build_protected_stream_payload(stream_raw, {
            "title": title,
            "thumbnail": thumb,
            "duration": duration,
            "doubt_pdf": pdfs[0]["url"] if pdfs else "",
        }).get("stream_url", "")

    qualities = []
    seen_q = set()
    raw_qs = v.get("qualities") or raw.get("qualities") or d.get("qualities") or v.get("sources") or []
    if isinstance(raw_qs, list):
        for q in raw_qs:
            if isinstance(q, dict) and (q.get("url") or q.get("path") or q.get("src")):
                qlbl = str(q.get("label") or q.get("quality") or "HD").strip()
                qu_proxied = _wrap_for_browser(q.get("url") or q.get("path") or q.get("src"))
                if qlbl.lower() not in seen_q and qu_proxied:
                    seen_q.add(qlbl.lower())
                    qualities.append({"label": qlbl, "url": qu_proxied, "fallbackUrl": proxied_primary})

    if not qualities and hls_upstream_u and ".m3u8" in unquote(hls_upstream_u).lower():
        variants = _parse_hls_master_variants(hls_upstream_u, timeout=6)
        if not variants and stream_raw and stream_raw != hls_upstream_u:
            variants = _parse_hls_master_variants(stream_raw, timeout=5)
        if variants and proxied_primary:
            qualities.append({"label": "Auto", "url": proxied_primary, "fallbackUrl": direct_cdn_fallback})
            for mv in variants:
                mv_proxied = _wrap_for_browser(mv["url"])
                if mv_proxied and mv["label"].lower() not in seen_q:
                    seen_q.add(mv["label"].lower())
                    qualities.append({"label": mv["label"], "url": mv_proxied, "fallbackUrl": proxied_primary})

    return {
        "ok": True,
        "success": True,
        "type": "hls" if ".m3u8" in unquote(hls_upstream_u or stream_raw).lower() else "mp4",
        "title": title,
        "thumbnail": thumb,
        "duration": duration,
        "stream_url": proxied_primary or direct_cdn_fallback,
        "fallback_url": direct_cdn_fallback or proxied_primary,
        "qualities": qualities,
        "pdfs": pdfs,
    }

def dispatch_gateway_action(action, params):
    # -------------------- PW B2 SUITE --------------------
    if action == "pw_b2_batches":
        try:
            res = fetch_pw_ar2_batches()
            if res.get("batches"):
                return res
        except Exception as exc:
            print(f"[PW_AR2_BATCHES_FB] {exc}")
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

        try:
            ar2 = fetch_pw_ar2_batch_details(batch_id)
            if ar2.get("batch", {}).get("subjects"):
                return ar2
        except Exception as exc:
            print(f"[PW_AR2_DETAILS_FB] bid={batch_id} err={exc}")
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
                    st_tok = encode_proxy_token(target)
                    _ts_s = str(int(time.time()))
                    _sig_s = make_media_sig(st_tok, _ts_s, kind="stream")
                    _ori = backend_origin()
                    _rel_s = f"/api/protected/stream/{st_tok}/playlist.m3u8?ts={_ts_s}&sig={_sig_s}"
                    lec["protectedStreamToken"] = st_tok
                    lec["protectedStreamUrl"] = f"{_ori}{_rel_s}" if _ori else _rel_s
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

        if slug:
            try:
                ar2_t = fetch_pw_ar2_topics(batch_id, slug)
                if ar2_t.get("folders"):
                    return ar2_t
            except Exception as exc:
                print(f"[PW_AR2_TOPICS_FB] bid={batch_id} slug={slug} err={exc}")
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
        slug = str(params.get("subject_slug") or params.get("slug") or "").strip()
        topic_id = str(params.get("topic_id", "")).strip()
        tag_slug = str(params.get("tag_slug") or topic_id).strip()
        ctype = str(params.get("content_type", "videos")).strip()
        page = str(params.get("page", "1")).strip()

        cache_key = f"pw_b2_tc_{batch_id}_{subject_id}_{slug}_{tag_slug}_{ctype}_{page}"
        cached = cache_get(cache_key, ttl=180)
        if cached is not None:
            return cached

        if slug and tag_slug:
            try:
                ar2_c = fetch_pw_ar2_contents(batch_id, slug, tag_slug, ctype=ctype, page=page, topic_id=topic_id)
                if ar2_c.get("lectures") or ar2_c.get("rawData"):
                    return ar2_c
            except Exception as exc:
                print(f"[PW_AR2_CONTENTS_FB] bid={batch_id} tag={tag_slug} err={exc}")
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

            if lec.get("protectedStreamToken"):
                _st = lec["protectedStreamToken"]
                _ssig = make_media_sig(_st, ts_str, kind="stream")
                _srel = f"/api/protected/stream/{_st}/playlist.m3u8?ts={ts_str}&sig={_ssig}"
                lec["protectedStreamUrl"] = f"{origin}{_srel}" if origin else _srel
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

    # -------------------- NEXT TOPPER (STUDYFARM PRIMARY + FALLBACKS) --------------------
    if action == "batches":
        cached = cache_get("nt_batches_all", ttl=240)
        if cached is not None:
            return cached
        rows = fetch_nt_batches()
        payload = {"ok": True, "success": True, "batches": rows}
        if rows:
            cache_set("nt_batches_all", payload)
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
        tab_type = str(params.get("tab_type") or "content")
        items, used_tid = fetch_nt_content(
            course_id,
            folder_id=folder_id,
            limit=limit,
            tab_id=tab_id,
            tab_type=tab_type,
        )
        return {
            "ok": True,
            "success": True,
            "tab_id_used": used_tid,
            "content": {"data": items},
            "items": items,
            "folder_icon": YELLOW_FOLDER_ICON,
        }

    if action in ("item", "pdf"):
        course_id = clean_course_id(_pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"]))
        content_id = _pick_nested(params, ["content_id", "contentId", "entity_id", "entityId", "id"])
        if course_id and content_id:
            # 1. Try studyfarm.cv/api/nt/stream directly (handles both video & PDF cleanly)
            sf = fetch_studyfarm_stream_details(course_id, content_id)
            if sf:
                sf_url = str(sf.get("file_url") or "").strip()
                sf_title = clean_pdf_label(sf.get("title") or params.get("title") or "LERNIX Content")
                if sf_url:
                    if ".pdf" in sf_url.lower() and is_allowed_media_url(sf_url):
                        return _build_protected_pdf_payload(sf_url, sf_title)
                    yt_cand = extract_youtube_id(sf_url)
                    if yt_cand and ("youtu" in sf_url.lower() or not sf_url.startswith("http")):
                        yt_full = f"https://www.youtube.com/watch?v={yt_cand}"
                        return {
                            "ok": True,
                            "success": True,
                            "type": "youtube",
                            "title": sf_title,
                            "thumbnail": sf.get("thumbnail") or "",
                            "duration": sf.get("duration") or 0,
                            "youtubeId": yt_cand,
                            "stream_url": yt_full,
                            "url": yt_full,
                        }
                    if is_allowed_media_url(sf_url):
                        return _build_protected_stream_payload(sf_url, sf)
                if sf.get("vdc_id"):
                    merged_params = {**params, "vdc_id": sf["vdc_id"], "content_id": content_id, "course_id": course_id}
                    st = resolve_nt_stream(merged_params)
                    st["title"] = sf_title
                    return st

            # 2. Fallback: learntopper content-details
            cd = nt_get_worker_content_details(course_id, content_id)
            dec = cd.get("decrypted_data") if isinstance(cd.get("decrypted_data"), dict) else {}
            vdc = _pick_nested(dec, ["vdc_id", "vdcId", "vdcid"]) or _pick_nested(params, ["vdc_id", "vdcId", "vdcid"])
            if vdc:
                merged_params = {**params, "vdc_id": vdc, "content_id": content_id, "course_id": course_id}
                st = resolve_nt_stream(merged_params)
                st["title"] = clean_pdf_label(dec.get("title") or cd.get("title") or params.get("title") or "Lecture")
                return st

        pdf_res = resolve_nt_pdf(params)
        if pdf_res.get("ok"):
            return pdf_res
        dyn = _pick_nested(params, ["dynamic_link", "dynamicLink"])
        if dyn and dyn.startswith(("http://", "https://")):
            return {"ok": True, "success": True, "dynamic_link": dyn, "title": params.get("title") or "External Link"}
        return pdf_res

    if action == "nt_wrap_media":
        raw_url = _pick_nested(params, ["url", "file_url", "fileUrl", "stream_url", "pdf_url"])
        kind = str(params.get("kind") or "").strip().lower()
        title_lbl = clean_pdf_label(params.get("title") or params.get("name") or "LERNIX_WITH_SK_Document")
        if not raw_url:
            return {"ok": False, "success": False, "error": "Missing media URL"}
        yt_cand = extract_youtube_id(raw_url)
        if yt_cand and ("youtu" in raw_url.lower() or not raw_url.startswith("http")):
            yt_full = f"https://www.youtube.com/watch?v={yt_cand}"
            return {
                "ok": True,
                "success": True,
                "type": "youtube",
                "title": params.get("title") or title_lbl,
                "thumbnail": params.get("thumbnail") or "",
                "duration": params.get("duration") or 0,
                "youtubeId": yt_cand,
                "stream_url": yt_full,
                "url": yt_full,
            }
        enc_u = safe_encode_media_url(raw_url)
        if not is_allowed_media_url(enc_u):
            return {"ok": False, "success": False, "error": "Host not allowed"}
        if kind == "pdf" or ".pdf" in enc_u.lower():
            return _build_protected_pdf_payload(enc_u, title_lbl)
        return _build_protected_stream_payload(enc_u, {
            "title": params.get("title") or title_lbl,
            "thumbnail": params.get("thumbnail") or "",
            "duration": params.get("duration") or 0,
            "doubt_pdf": params.get("doubt_pdf") or "",
        })

    # -------------------- MISSION JEET --------------------
    if action == "mj_batches":
        return fetch_mj_batches()

    if action == "mj_overview":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_mj_overview(cid)

    if action == "mj_content":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        tid = str(params.get("tab_id") or "")
        fid = str(params.get("folder_id") or "0")
        page = str(params.get("page") or "1")
        limit = str(params.get("limit") or "100")
        return fetch_mj_content(cid, tab_id=tid, folder_id=fid, page=page, limit=limit)

    if action == "mj_item":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        content_id = _pick_nested(params, ["content_id", "contentId", "id"])
        title_hint = str(params.get("title") or "")
        return fetch_mj_item(cid, content_id, title_hint=title_hint)

    if action == "mj_test_instructions":
        tid = _pick_nested(params, ["test_id", "testId", "id"])
        return fetch_mj_test_api("test_instructions", tid)

    if action == "mj_test_data":
        tid = _pick_nested(params, ["test_id", "testId", "id"])
        return fetch_mj_test_api("test_data", tid)

    # -------------------- SCIENCE & FUN --------------------
    if action == "snf_batches":
        return fetch_snf_batches()

    if action == "snf_live":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_snf_live(
            cid,
            start=str(params.get("start") or "-1"),
            live_status=str(params.get("live_status") or "1,2"),
        )

    if action == "snf_folder":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        pid = str(params.get("parent_id") or "")
        st = str(params.get("start") or "0")
        return fetch_snf_folder(cid, parent_id=pid, start=st)

    if action == "snf_play":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        vid = _pick_nested(params, ["video_id", "videoId", "content_id", "id"])
        return fetch_snf_play(cid, vid)

    if action == "pw_b2_resolve_stream":
        bid = str(params.get("batch_id") or "").strip()
        sid = str(params.get("subject_id") or "").strip()
        sched_id = str(params.get("schedule_id") or params.get("child_id") or "").strip()
        return fetch_pw_ar2_resolve_stream(bid, sid, sched_id)

    if action == "pw_b2_schedule_details":
        bid = str(params.get("batch_id") or "").strip()
        sslug = str(params.get("subject_slug") or params.get("subject_id") or "").strip()
        sched_id = str(params.get("schedule_id") or "").strip()
        return fetch_pw_ar2_schedule_details(bid, sslug, sched_id)

    if action == "pw_b2_get_pdf":
        bid = str(params.get("batch_id") or "").strip()
        sid = str(params.get("subject_slug") or params.get("subject_id") or "").strip()
        pid = str(params.get("pdf_id") or "").strip()
        aid = str(params.get("attachment_id") or "").strip()
        title = clean_pdf_label(params.get("title") or "PW Notes")
        try:
            resp = pw_ar2_session.get(
                f"{PW_AR2_BASE}/api/get-pdf",
                params={"BatchId": bid, "SubjectId": sid, "PdfId": pid, "AttachmentId": aid},
                timeout=16,
            )
            resp.raise_for_status()
            raw = sanitize_obj(resp.json())
            d = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else {}
            pdf_url = _pw_build_pdf_url(d.get("baseUrl"), d.get("key"))
            if not pdf_url and params.get("fallback_key"):
                pdf_url = _pw_build_pdf_url(d.get("baseUrl") or "https://static.pw.live/", params.get("fallback_key"))
            if pdf_url:
                return _build_protected_pdf_payload(pdf_url, d.get("name") or title)
        except Exception as exc:
            print(f"[PW_GET_PDF_ERR] {exc}")
        return {"ok": False, "error": "PDF not found"}

    # -------------------- VIDYAGRAM --------------------
    if action == "vg_batches":
        return fetch_vg_batches()

    if action == "vg_folder":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        uid = str(params.get("user_id") or params.get("userId") or VG_DEFAULT_USER_ID).strip()
        raw_path = params.get("path")
        if isinstance(raw_path, str) and raw_path.strip():
            try:
                raw_path = json.loads(raw_path)
            except Exception:
                raw_path = [raw_path]
        plist = raw_path if isinstance(raw_path, list) else []
        return fetch_vg_folder(cid, path_list=plist, user_id=uid)

    if action == "vg_play":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        vid = _pick_nested(params, ["video_id", "videoId", "class_id", "classId", "content_id", "id"])
        title_hint = str(params.get("title") or "")
        return fetch_vg_play(cid, vid, title_hint=title_hint)

    if action == "vg_pdf":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        pid = _pick_nested(params, ["pdf_id", "pdfId", "id"])
        title_hint = str(params.get("title") or "Vidyagram Notes")
        return fetch_vg_pdf(cid, pid, title_hint=title_hint)

    # -------------------- SELECTIONWAY --------------------
    if action == "sw_batches":
        return fetch_sw_batches()

    if action == "sw_classes":
        bid = _pick_nested(params, ["batch_id", "batchId", "course_id", "courseId", "id"])
        force = bool(params.get("force"))
        return fetch_sw_batch_classes(bid, force=force)

    if action == "sw_topic_classes":
        bid = _pick_nested(params, ["batch_id", "batchId", "course_id", "courseId"])
        tid = _pick_nested(params, ["topic_id", "topicId", "subject_id", "subjectId", "id"])
        return fetch_sw_topic_classes(bid, tid)

    if action == "sw_video_details":
        return fetch_sw_video_details(params)

    # -------------------- VIBRANT --------------------
    if action == "vib_batches":
        return fetch_vib_batches()

    if action == "vib_live":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_vib_live(
            cid,
            start=str(params.get("start") or "-1"),
            live_status=str(params.get("live_status") or "1,2"),
        )

    if action == "vib_folder":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        pid = str(params.get("parent_id") or "")
        st = str(params.get("start") or "0")
        return fetch_vib_folder(cid, parent_id=pid, start=st)

    if action == "vib_play":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        vid = _pick_nested(params, ["video_id", "videoId", "content_id", "id"])
        return fetch_vib_play(cid, vid)

    # -------------------- YES OFFICER --------------------
    if action == "yes_batches":
        return fetch_yes_batches()

    if action == "yes_live":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_yes_live(
            cid,
            start=str(params.get("start") or "-1"),
            live_status=str(params.get("live_status") or "1,2"),
        )

    if action == "yes_folder":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        pid = str(params.get("parent_id") or "-1")
        st = str(params.get("start") or "0")
        return fetch_yes_folder(cid, parent_id=pid, start=st)

    if action == "yes_play":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        vid = _pick_nested(params, ["video_id", "videoId", "content_id", "id"])
        return fetch_yes_play(cid, vid)

    # -------------------- ROJGAR W/ ANKIT (RWA) --------------------
    if action == "rwa_batches":
        return fetch_rwa_batches()

    if action == "rwa_combo":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_rwa_combo(cid)

    if action == "rwa_subjects":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        return fetch_rwa_owned("subjects", cid, cursor=str(params.get("cursor") or ""), limit=str(params.get("limit") or "50"))

    if action == "rwa_chapters":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        sid = _pick_nested(params, ["subject_id", "subjectId"])
        return fetch_rwa_owned("chapters", cid, subject_id=sid, cursor=str(params.get("cursor") or ""), limit=str(params.get("limit") or "50"))

    if action == "rwa_lessons":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        sid = _pick_nested(params, ["subject_id", "subjectId"])
        chid = _pick_nested(params, ["chapter_id", "chapterId"])
        return fetch_rwa_owned("lessons", cid, subject_id=sid, chapter_id=chid, cursor=str(params.get("cursor") or ""), limit=str(params.get("limit") or "50"))

    if action == "rwa_play":
        cid = _pick_nested(params, ["course_id", "courseId", "batch_id", "batchId"])
        lid = _pick_nested(params, ["lesson_id", "lessonId", "video_id", "videoId", "id"])
        title_hint = str(params.get("title") or "")
        return fetch_rwa_play(cid, lid, title_hint=title_hint)

    if action == "stream":
        return resolve_nt_stream(params)

    return {"ok": False, "error": "Unknown gateway action"}


# ==============================================================================
# PROTECTED HLS PLAYLIST, SEGMENT & PDF PROXY ROUTES (HMAC + ORIGIN LOCKED)
# ==============================================================================
@app.route("/api/protected/stream/<token>/playlist.m3u8", methods=["GET", "HEAD"])
def proxy_protected_playlist(token):
    if not verify_media_access(token, kind="stream", max_age=21600):
        return Response("Unauthorized stream access", status=403)

    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid stream token", status=400)
    target_url = safe_encode_media_url(target_url)

    if request.method == "HEAD":
        return Response(status=200, content_type="application/vnd.apple.mpegurl", headers=_add_cors_media_headers({}))

    try:
        client = pick_media_client(target_url)
        upstream = None
        for attempt in range(2):
            try:
                resp_try = client.get(target_url, timeout=(7, 20))
                if resp_try.ok or attempt == 1:
                    upstream = resp_try
                    break
            except Exception:
                if attempt == 1:
                    raise
        if (upstream is None or not upstream.ok) and "hls.php" in urlparse(target_url).path.lower():
            qs_inner = parse_qs(urlparse(target_url).query)
            inner_m3u8 = unquote((qs_inner.get("url") or [""])[0]).strip()
            if inner_m3u8 and is_allowed_media_url(inner_m3u8):
                try:
                    fb_try = cdn_session.get(safe_encode_media_url(inner_m3u8), timeout=(7, 20))
                    if fb_try.ok:
                        upstream = fb_try
                except Exception:
                    pass
        if upstream is None or not upstream.ok:
            st_c = upstream.status_code if upstream is not None else 502
            print(f"[HLS_UPSTREAM_ERR] status={st_c} host={urlparse(target_url).netloc}")
            return Response(f"Upstream HLS {st_c}", status=502)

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
                    abs_uri = safe_encode_media_url(urljoin(base_url, match.group(1)))
                    tok = encode_proxy_token(abs_uri)
                    if ".m3u8" in unquote(abs_uri).lower():
                        msig = make_media_sig(tok, ts_str, kind="stream")
                        return f'URI="{origin}/api/protected/stream/{tok}/playlist.m3u8?ts={ts_str}&sig={msig}"'
                    seg_sig = make_media_sig(tok, ts_str, kind="segment")
                    return f'URI="{origin}/api/protected/segment/{tok}?ts={ts_str}&sig={seg_sig}"'

                rewritten.append(re.sub(r'URI="([^"]+)"', repl_uri, line))
                continue

            abs_line = safe_encode_media_url(urljoin(base_url, stripped))
            tok = encode_proxy_token(abs_line)
            if ".m3u8" in unquote(abs_line).lower():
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
    if not verify_media_access(token, kind="segment", max_age=21600):
        return Response("Unauthorized segment access", status=403)

    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid segment token", status=400)
    target_url = safe_encode_media_url(target_url)

    if request.method == "HEAD":
        return Response(status=200, content_type="video/mp2t", headers=_add_cors_media_headers({}))

    range_hdr = request.headers.get("Range") or ""
    tok_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cache_key = f"seg:{tok_hash}:{range_hdr}"
    if not range_hdr:
        cached = media_cache_get(cache_key, ttl=90)
        if cached is not None:
            ctype, raw_data = cached
            headers = _add_cors_media_headers({
                "Cache-Control": "private, max-age=60",
                "X-Content-Type-Options": "nosniff",
            })
            return Response(raw_data, status=200, content_type=ctype, headers=headers)

    try:
        client = pick_media_client(target_url)
        req_headers = {
            "Accept": "*/*",
            "Connection": "keep-alive",
        }
        if range_hdr:
            req_headers["Range"] = range_hdr

        upstream = None
        for attempt in range(3):
            try:
                resp_try = client.get(target_url, headers=req_headers, stream=True, timeout=(7, 25))
                if resp_try.ok or attempt == 2:
                    upstream = resp_try
                    break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(0.15 * (attempt + 1))

        if (upstream is None or not upstream.ok) and "hls.php" in urlparse(target_url).path.lower():
            qs_inner = parse_qs(urlparse(target_url).query)
            inner_seg = unquote((qs_inner.get("url") or [""])[0]).strip()
            if inner_seg and is_allowed_media_url(inner_seg):
                try:
                    fb_seg = cdn_session.get(safe_encode_media_url(inner_seg), headers=req_headers, stream=True, timeout=(7, 25))
                    if fb_seg.ok:
                        upstream = fb_seg
                except Exception:
                    pass
        if upstream is None or not upstream.ok:
            st = upstream.status_code if upstream is not None else 502
            print(f"[SEG_UPSTREAM_ERR] status={st} host={urlparse(target_url).netloc}")
            return Response(f"Upstream segment {st}", status=502)

        ctype = upstream.headers.get("Content-Type", "video/mp2t")
        clen = upstream.headers.get("Content-Length")
        body_bytes = upstream.content

        if not range_hdr and len(body_bytes) <= 1_500_000:
            media_cache_set(cache_key, ctype, body_bytes)

        headers = _add_cors_media_headers({
            "Cache-Control": "private, max-age=60",
            "X-Content-Type-Options": "nosniff",
        })
        if clen:
            headers["Content-Length"] = str(len(body_bytes))
        if upstream.status_code == 206 and upstream.headers.get("Content-Range"):
            headers["Content-Range"] = upstream.headers["Content-Range"]
        return Response(body_bytes, status=upstream.status_code if upstream.status_code == 206 else 200, content_type=ctype, headers=headers)
    except Exception as exc:
        print(f"[SEG_PROXY_ERR] {exc}")
        return Response(f"Segment error: {str(exc)}", status=502)


def _build_pdf_candidates(target_url):
    parsed = urlparse(str(target_url or ""))
    host = (parsed.hostname or "").lower()
    candidates = []
    if host in ("snf.studybeepro.site", "vibrante.studybeepro.site", "vibrant.studybeepro.site", "yes.studybeepro.site") and "pdf.php" in parsed.path.lower():
        _sess_map = {
            "snf.studybeepro.site": (snf_session, SNF_BASE),
            "vibrante.studybeepro.site": (vib_session, VIB_BASE),
            "vibrant.studybeepro.site": (vib_session, VIB_BASE),
            "yes.studybeepro.site": (yes_session, YES_BASE),
        }
        _p_sess, _p_base = _sess_map[host]
        candidates.append((_p_sess, target_url, {"Referer": f"{_p_base}/"}))
        qs = parse_qs(parsed.query)
        inner_raw = unquote((qs.get("url") or [""])[0]).strip()
        if inner_raw and is_allowed_media_url(inner_raw):
            inner_enc = safe_encode_media_url(inner_raw)
            candidates.append((cdn_session, inner_enc, {}))
            candidates.append((_p_sess, inner_enc, {"Referer": f"{_p_base}/"}))
    elif host.endswith(".rojgarwithankit.co.in") or host == "rwa.studybeepro.site":
        candidates.append((cdn_session, target_url, {}))
        candidates.append((rwa_session, target_url, {"Referer": f"{RWA_BASE}/"}))
    elif host.endswith(".appx.co.in") or host.endswith(".classx.co.in"):
        snf_wrapped = f"{SNF_BASE}/pdf.php?url={quote(target_url, safe='')}"
        candidates.append((snf_session, snf_wrapped, {"Referer": f"{SNF_BASE}/"}))
        candidates.append((cdn_session, target_url, {}))
        candidates.append((snf_session, target_url, {"Referer": f"{SNF_BASE}/"}))
    elif host.endswith(".b-cdn.net") or host == "vidyagram.studybeepro.site":
        candidates.append((cdn_session, target_url, {}))
        candidates.append((vg_session, target_url, {"Referer": f"{VG_BASE}/"}))
    elif host == "swstudyhulk.edgeone.dev" and "/api/file" in parsed.path.lower():
        candidates.append((sw_session, target_url, {"Referer": f"{SW_BASE}/"}))
        qs = parse_qs(parsed.query)
        inner_raw = unquote((qs.get("url") or [""])[0]).strip()
        if inner_raw and is_allowed_media_url(inner_raw):
            candidates.append((cdn_session, safe_encode_media_url(inner_raw), {}))
    elif host.endswith(".hranker.com"):
        sw_wrapped = f"{SW_BASE}/api/file?url={quote(target_url, safe='')}"
        candidates.append((sw_session, sw_wrapped, {"Referer": f"{SW_BASE}/"}))
        candidates.append((cdn_session, target_url, {}))
    elif host == "static.pw.live":
        candidates.append((cdn_session, target_url, {}))
        if not target_url.lower().endswith(".pdf"):
            candidates.append((cdn_session, f"{target_url}-small.pdf", {}))
            candidates.append((cdn_session, f"{target_url}.pdf", {}))
    else:
        candidates.append((pick_media_client(target_url), target_url, {}))
    return candidates


def _snf_browser_pdf_fallback(target_url):
    parsed = urlparse(str(target_url or ""))
    host = (parsed.hostname or "").lower()
    if host in ("snf.studybeepro.site", "vibrante.studybeepro.site", "vibrant.studybeepro.site", "yes.studybeepro.site") and "pdf.php" in parsed.path.lower():
        return target_url
    if host.endswith(".rojgarwithankit.co.in") and ".pdf" in target_url.lower():
        return target_url
    if host.endswith(".appx.co.in") or host.endswith(".classx.co.in"):
        return f"{SNF_BASE}/pdf.php?url={quote(target_url, safe='')}"
    if host.endswith(".b-cdn.net") and ".pdf" in target_url.lower():
        return target_url
    if host == "swstudyhulk.edgeone.dev" and "/api/file" in parsed.path.lower():
        return target_url
    if host.endswith(".hranker.com") and ".pdf" in target_url.lower():
        return f"{SW_BASE}/api/file?url={quote(target_url, safe='')}"
    return ""


def _fetch_pdf_upstream_with_fallback(target_url, range_hdr=""):
    last_resp = None
    last_err = None
    for client, cand_url, extra_hdrs in _build_pdf_candidates(target_url):
        req_headers = dict(extra_hdrs)
        if range_hdr:
            req_headers["Range"] = range_hdr
        try:
            resp = client.get(cand_url, headers=req_headers, stream=True, timeout=30)
            last_resp = resp
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if resp.ok and "text/html" not in ctype:
                return resp, None
            resp.close()
        except Exception as exc:
            last_err = exc
    return last_resp, last_err


@app.route("/api/protected/pdf/<token>", methods=["GET", "HEAD"])
def proxy_protected_pdf(token):
    if not verify_media_access(token, kind="pdf", allow_iframe_referer=True, max_age=3600):
        return Response("Unauthorized PDF access", status=403)

    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid PDF token", status=400)
    target_url = safe_encode_media_url(target_url)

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
        browser_fallback_url = _snf_browser_pdf_fallback(target_url)
        html = f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,minimum-scale=1,maximum-scale=5,user-scalable=yes">
<meta name="robots" content="noindex,nofollow,noarchive">
<title>{escaped_label}</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"></script>
<style>
  *{{box-sizing:border-box}}
  html,body{{margin:0;padding:0;width:100%;height:100%;background:#0b0f19;color:#fff;font-family:system-ui,sans-serif;user-select:none;-webkit-user-select:none;overflow:hidden}}
  #scrollWrap{{width:100%;height:100%;overflow:auto;-webkit-overflow-scrolling:touch;touch-action:pan-x pan-y pinch-zoom}}
  #status{{padding:28px 16px;text-align:center;font-size:14px;color:#94a3b8;font-weight:600}}
  #pages{{display:flex;flex-direction:column;align-items:center;gap:12px;padding:12px 8px 72px;min-width:100%;width:max-content;margin:0 auto}}
  canvas{{border-radius:6px;box-shadow:0 4px 18px rgba(0,0,0,0.55);background:#fff;display:block;transition:width 0.08s ease-out}}
  .zoom-dock{{position:fixed;right:12px;bottom:14px;z-index:30;display:flex;align-items:center;gap:4px;background:rgba(15,23,42,0.92);border:1px solid rgba(56,189,248,0.45);border-radius:999px;padding:5px 8px;box-shadow:0 8px 24px rgba(0,0,0,0.6)}}
  .zoom-btn{{width:32px;height:32px;border-radius:50%;border:none;background:rgba(255,255,255,0.12);color:#fff;font-size:17px;font-weight:800;cursor:pointer;display:inline-flex;align-items:center;justify-content:center}}
  .zoom-btn:active{{background:#0284c7}}
  .zoom-pct{{min-width:46px;text-align:center;font-size:12px;font-weight:800;color:#e0f2fe;cursor:pointer}}
</style></head>
<body oncontextmenu="return false">
  <div id="scrollWrap">
    <div id="status">Loading {escaped_label}...</div>
    <div id="pages"></div>
  </div>
  <div class="zoom-dock" aria-label="Zoom controls">
    <button class="zoom-btn" id="zOut" type="button" aria-label="Zoom out">−</button>
    <span class="zoom-pct" id="zPct" title="Reset zoom">100%</span>
    <button class="zoom-btn" id="zIn" type="button" aria-label="Zoom in">+</button>
  </div>
  <script>
    (async function() {{
      const pdfUrl = {json.dumps(inline_url)};
      const fallbackPdfUrl = {json.dumps(browser_fallback_url)};
      const scrollWrap = document.getElementById('scrollWrap');
      const statusEl = document.getElementById('status');
      const pagesEl = document.getElementById('pages');
      const zPct = document.getElementById('zPct');
      let zoom = 1;
      const MIN_Z = 1, MAX_Z = 3.5;
      const baseW = Math.max(280, Math.min(window.innerWidth - 16, 860));

      function applyZoom(newZoom) {{
        zoom = Math.max(MIN_Z, Math.min(MAX_Z, Math.round(newZoom * 100) / 100));
        zPct.textContent = Math.round(zoom * 100) + '%';
        const targetW = Math.floor(baseW * zoom);
        pagesEl.querySelectorAll('canvas').forEach(c => {{
          c.style.width = targetW + 'px';
          c.style.height = 'auto';
        }});
      }}

      document.getElementById('zIn').addEventListener('click', () => applyZoom(zoom + 0.35));
      document.getElementById('zOut').addEventListener('click', () => applyZoom(zoom - 0.35));
      zPct.addEventListener('click', () => applyZoom(1));

      // Two-finger pinch-to-zoom & double-tap zoom
      let pinchStartDist = 0, pinchStartZoom = 1, lastTap = 0;
      const dist = (t1, t2) => Math.hypot(t1.clientX - t2.clientX, t1.clientY - t2.clientY);
      scrollWrap.addEventListener('touchstart', (e) => {{
        if (e.touches.length === 2) {{
          pinchStartDist = dist(e.touches[0], e.touches[1]);
          pinchStartZoom = zoom;
        }} else if (e.touches.length === 1) {{
          const now = Date.now();
          if (now - lastTap < 280) {{
            applyZoom(zoom > 1.25 ? 1 : 2.1);
            lastTap = 0;
          }} else {{
            lastTap = now;
          }}
        }}
      }}, {{ passive: true }});
      scrollWrap.addEventListener('touchmove', (e) => {{
        if (e.touches.length === 2 && pinchStartDist > 0) {{
          e.preventDefault();
          const curDist = dist(e.touches[0], e.touches[1]);
          applyZoom(pinchStartZoom * (curDist / pinchStartDist));
        }}
      }}, {{ passive: false }});
      scrollWrap.addEventListener('touchend', () => {{ pinchStartDist = 0; }}, {{ passive: true }});

      try {{
        if (!window.pdfjsLib) throw new Error('PDF engine unavailable');
        pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
        let pdf = null;
        try {{
          pdf = await pdfjsLib.getDocument({{ url: pdfUrl, withCredentials: false }}).promise;
        }} catch (firstErr) {{
          if (fallbackPdfUrl) {{
            pdf = await pdfjsLib.getDocument({{ url: fallbackPdfUrl, withCredentials: false }}).promise;
          }} else {{
            throw firstErr;
          }}
        }}
        statusEl.textContent = pdf.numPages + ' Pages';
        const renderMult = Math.min(Math.max(window.devicePixelRatio || 1.5, 2), 2.5);
        for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {{
          const page = await pdf.getPage(pageNum);
          const unscaled = page.getViewport({{ scale: 1 }});
          const scale = (baseW / unscaled.width) * renderMult;
          const viewport = page.getViewport({{ scale }});
          const canvas = document.createElement('canvas');
          const ctx = canvas.getContext('2d');
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          canvas.style.width = Math.floor(baseW * zoom) + 'px';
          canvas.style.height = 'auto';
          pagesEl.appendChild(canvas);
          await page.render({{ canvasContext: ctx, viewport }}).promise;
        }}
        statusEl.style.display = 'none';
      }} catch (err) {{
        statusEl.innerHTML = 'Opening PDF...';
        const emb = document.createElement('iframe');
        emb.src = (fallbackPdfUrl || pdfUrl) + '#toolbar=0&navpanes=0';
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
        upstream, fetch_err = _fetch_pdf_upstream_with_fallback(target_url, request.headers.get("Range") or "")
        if upstream is None or not upstream.ok:
            st = upstream.status_code if upstream is not None else 502
            print(f"[PDF_UPSTREAM_ERR] status={st} host={urlparse(target_url).netloc} err={fetch_err}")
            return Response(f"Upstream PDF {st}", status=502)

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
    ip = _client_ip()
    if _is_ip_cooled_down(ip):
        return Response("Rate limit exceeded", status=429)
    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    referer = (request.headers.get("Referer") or "").strip()
    if origin and origin not in ALLOWED_ORIGINS:
        _record_auth_fail(ip, threshold=6, cooldown_sec=300)
        return Response("Unauthorized download access", status=403)
    if referer:
        parsed_ref = urlparse(referer)
        ref_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/")
        if ref_origin and ref_origin not in ALLOWED_ORIGINS:
            _record_auth_fail(ip, threshold=6, cooldown_sec=300)
            return Response("Unauthorized download access", status=403)
    raw_url = safe_encode_media_url(unquote(request.args.get("url", "").strip()))
    label = clean_pdf_label(request.args.get("title", "LERNIX_WITH_SK_Notes"))
    if not is_allowed_media_url(raw_url):
        return Response("Invalid URL", status=400)
    if not _verify_signed_query(raw_url, "dl", 7200):
        _record_auth_fail(ip, threshold=10, cooldown_sec=240)
        return Response("Unauthorized download signature", status=403)
    safe_file = f"{re.sub(r'[^A-Za-z0-9._-]+', '_', label)}.pdf"
    try:
        upstream, fetch_err = _fetch_pdf_upstream_with_fallback(raw_url, "")
        if upstream is None or not upstream.ok:
            st = upstream.status_code if upstream is not None else 502
            return Response(f"Download upstream error {st}", status=502)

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



@app.route("/api/img", methods=["GET", "HEAD"])
def proxy_allowed_image():
    ip = _client_ip()
    if _is_ip_cooled_down(ip) or not _rate_allow(f"img:{ip}", 300, 60):
        return Response("Rate limit exceeded", status=429)
    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    referer = (request.headers.get("Referer") or "").strip()
    if origin and origin not in ALLOWED_ORIGINS:
        return Response("Unauthorized", status=403)
    if referer:
        parsed_ref = urlparse(referer)
        ref_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/")
        if ref_origin and ref_origin not in ALLOWED_ORIGINS:
            return Response("Unauthorized", status=403)

    raw_url = safe_encode_media_url(unquote(request.args.get("u", "").strip()))
    if not raw_url or not is_allowed_media_url(raw_url):
        return Response("Invalid image URL", status=400)

    if request.method == "HEAD":
        return Response(status=200, content_type="image/jpeg", headers=_add_cors_media_headers({"Cache-Control": "public, max-age=86400"}))

    url_hash = hashlib.sha256(raw_url.encode("utf-8")).hexdigest()
    cache_key = f"img:{url_hash}"
    cached = media_cache_get(cache_key, ttl=1800)
    if cached is not None:
        ctype, raw_data = cached
        return Response(raw_data, status=200, content_type=ctype, headers=_add_cors_media_headers({"Cache-Control": "public, max-age=86400"}))

    referer_attempts = [
        "",
        f"{SW_BASE}/",
        f"{VG_BASE}/",
        f"{VIB_BASE}/",
        f"{RWA_BASE}/",
        f"{YES_BASE}/",
        "https://vidyagram.in/",
        "https://hranker.com/",
        "https://app.vidyagram.in/",
    ]
    for ref_val in referer_attempts:
        hdrs = {
            "User-Agent": _UA_MOBILE,
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        }
        if ref_val:
            hdrs["Referer"] = ref_val
        try:
            resp = cdn_session.get(raw_url, headers=hdrs, timeout=10)
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if resp.ok and (ctype.startswith("image/") or raw_url.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp"))):
                final_ctype = ctype if ctype.startswith("image/") else "image/jpeg"
                body = resp.content
                if len(body) <= 1_500_000:
                    media_cache_set(cache_key, final_ctype, body)
                return Response(
                    body,
                    status=200,
                    content_type=final_ctype,
                    headers=_add_cors_media_headers({"Cache-Control": "public, max-age=86400"}),
                )
        except Exception as exc:
            print(f"[IMG_PROXY_TRY_ERR] ref={ref_val} err={exc}")

    return Response("Image unavailable", status=404)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
