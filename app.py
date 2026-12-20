import os
import re
import time
import hmac
import hashlib
import base64
import json
import secrets
from urllib.parse import urljoin, quote

import requests
from flask import Flask, request, jsonify, Response, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

# ==============================================================================
# SECURITY & SECRET KEY CONFIGURATION
# ==============================================================================
SECRET_KEY = os.environ.get(
    "LERNIX_SECRET_KEY",
    "LX_SK_99482_SUHAIL_KHAN_2026_SECURE_KEY"
)

PW_B2_BASE = "https://studyhulkxpw.ai.studio"
NT_API_BASE = os.environ.get("NT_API_BASE", "https://nexttopper-api.vercel.app")

pw_session = requests.Session()
pw_session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Referer": f"{PW_B2_BASE}/study/batches-2",
    "Origin": PW_B2_BASE,
})

nt_session = requests.Session()
nt_session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
})

_CACHE = {}


def cache_get(key, ttl=180):
    item = _CACHE.get(key)
    if not item:
        return None
    ts, val = item
    if time.time() - ts > ttl:
        _CACHE.pop(key, None)
        return None
    return val


def cache_set(key, val):
    if len(_CACHE) > 500:
        oldest = sorted(_CACHE.items(), key=lambda x: x[1][0])[:100]
        for k, _ in oldest:
            _CACHE.pop(k, None)
    _CACHE[key] = (time.time(), val)


# ==============================================================================
# XOR + HMAC GATEWAY CRYPTO HELPERS (MATCHES INDEX.HTML)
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


def extract_session_year(batch):
    text = f"{batch.get('name', '')} {batch.get('byName', '')} {batch.get('slug', '')}"
    years = [int(y) for y in re.findall(r"\b(202[2-9])\b", text)]
    if years:
        return max(years)
    start = str(batch.get("startDate", ""))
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
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if raw.startswith("/"):
        return f"{PW_B2_BASE}{raw}"
    return f"{PW_B2_BASE}/{raw}"


# ==============================================================================
# STATIC, HEALTH & CHALLENGE ROUTES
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
# MAIN ENCRYPTED GATEWAY (HANDLES BOTH NEXT TOPPER & PW B2 ACTIONS)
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
        result = {"ok": False, "error": str(exc)}

    resp_bytes = json.dumps(result, separators=(",", ":")).encode("utf-8")
    enc_resp = base64.b64encode(xor_bytes(resp_bytes, key)).decode("ascii")
    return jsonify({"r": enc_resp})


def dispatch_gateway_action(action, params):
    # -------------------- PW B2 SUITE --------------------
    if action == "pw_b2_batches":
        cached = cache_get("pw_b2_batches_all", ttl=300)
        if cached is None:
            resp = pw_session.get(f"{PW_B2_BASE}/api/b2/batches", timeout=22)
            resp.raise_for_status()
            data = sanitize_obj(resp.json())
            raw_batches = data.get("batches") or data.get("data") or []
            sorted_batches = sort_batches_current_first(raw_batches)
            for b in sorted_batches:
                b["_sessionYear"] = extract_session_year(b)
            cached = {"success": True, "batches": sorted_batches}
            cache_set("pw_b2_batches_all", cached)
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
        payload = {"success": True, "batch": batch}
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
            "success": True,
            "date": data.get("date", ""),
            "todayClasses": data.get("todayClasses") or [],
            "weeklyClasses": data.get("weeklyClasses") or [],
        }

    if action == "pw_b2_topics":
        batch_id = str(params.get("batch_id", "")).strip()
        subject_id = str(params.get("subject_id", "")).strip()
        cache_key = f"pw_b2_topics_{batch_id}_{subject_id}"
        cached = cache_get(cache_key, ttl=240)
        if cached is not None:
            return cached

        resp = pw_session.get(
            f"{PW_B2_BASE}/api/b2/batch/{batch_id}/topics",
            params={"subjectId": subject_id},
            timeout=20,
        )
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        payload = {"success": True, "folders": data.get("folders") or data.get("data") or []}
        cache_set(cache_key, payload)
        return payload

    if action == "pw_b2_topic_content":
        batch_id = str(params.get("batch_id", "")).strip()
        subject_id = str(params.get("subject_id", "")).strip()
        topic_id = str(params.get("topic_id", "")).strip()
        ctype = str(params.get("content_type", "videos")).strip()
        page = str(params.get("page", "1")).strip()

        cache_key = f"pw_b2_tc_{batch_id}_{subject_id}_{topic_id}_{ctype}_{page}"
        cached = cache_get(cache_key, ttl=180)
        if cached is not None:
            return cached

        resp = pw_session.get(
            f"{PW_B2_BASE}/api/b2/batch/{batch_id}/topic-content",
            params={
                "subjectId": subject_id,
                "topicId": topic_id,
                "type": ctype,
                "page": page,
            },
            timeout=22,
        )
        resp.raise_for_status()
        data = sanitize_obj(resp.json())
        lectures = data.get("lectures") or data.get("data") or []

        for lec in lectures:
            vid = lec.get("videoId") or lec.get("scheduleId") or lec.get("id")
            sid = lec.get("subjectId") or subject_id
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

            for att in lec.get("attachments") or []:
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

        payload = {"success": True, "lectures": lectures}
        cache_set(cache_key, payload)
        return payload

    # -------------------- NEXT TOPPER ORIGINAL UNTOUCHED ACTIONS --------------------
    if action == "batches":
        resp = nt_session.get(f"{NT_API_BASE}/batches", timeout=20)
        return resp.json()

    if action == "details":
        resp = nt_session.get(f"{NT_API_BASE}/details", params=params, timeout=20)
        return resp.json()

    if action == "content":
        resp = nt_session.get(f"{NT_API_BASE}/content", params=params, timeout=20)
        return resp.json()

    if action == "live":
        resp = nt_session.get(f"{NT_API_BASE}/live", params=params, timeout=20)
        return resp.json()

    if action == "item":
        resp = nt_session.get(f"{NT_API_BASE}/item", params=params, timeout=20)
        return resp.json()

    if action == "stream":
        resp = nt_session.get(f"{NT_API_BASE}/stream", params=params, timeout=20)
        return resp.json()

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
        upstream = pw_session.get(target_url, timeout=20)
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
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
    except Exception as exc:
        return Response(f"Stream proxy error: {str(exc)}", status=502)


@app.route("/api/protected/segment/<token>", methods=["GET"])
def proxy_protected_segment(token):
    target_url = decode_proxy_token(token)
    if not target_url:
        return Response("Invalid segment token", status=400)

    try:
        upstream = pw_session.get(target_url, stream=True, timeout=25)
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
            headers={"Cache-Control": "private, max-age=120"},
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
        upstream = pw_session.get(target_url, stream=True, timeout=30)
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
                "Cache-Control": "no-store, must-revalidate",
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
            headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
        )
    except Exception as exc:
        return Response(f"Download error: {str(exc)}", status=502)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
