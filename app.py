import json
import os
import re
import time
from html import unescape
from urllib.parse import parse_qs, unquote, urljoin, urlparse
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

NEXT_TOPPER_BASE = "https://nt.studybeepro.site"
PW_BATCHES_JSON_URL = "https://semfy-gros.github.io/batches/batcha.json"
SR_STREAM_BASE = "https://stream.aryavidya.cc/arshya"
SR_CDN_BASE = "https://s2-cdn.studyratna.cc"

BRAND_NAME = "Learnix With Sk"
BRAND_REGEX = re.compile(
    r"(study\s*bee|study\s*ratna|studyratna\.cc|anmol\s*ratna|ratna\s*bhai|aryavidya)",
    flags=re.IGNORECASE,
)

PW_BATCH_CACHE = {"data": [], "raw_map": {}, "ts": 0}
PW_DETAIL_CACHE = {}
PW_CACHE_TTL = 600


def safe_json_from_response(resp):
    if not resp or not resp.ok:
        return None
    txt = (resp.text or "").lstrip("\ufeff \t\r\n")
    if not txt or txt[0] not in ("{", "["):
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None


def make_headers(course_id: str = ""):
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    ref = f"{root}content.html?course_id={course_id}" if course_id else root
    return {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 15; Mobile) AppleWebKit/537.36 "
            "Chrome/124.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": ref,
        "Origin": NEXT_TOPPER_BASE.rstrip("/"),
    }


def make_pw_headers():
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 15; Mobile) AppleWebKit/537.36 "
            "Chrome/130.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Origin": SR_CDN_BASE,
        "Referer": f"{SR_CDN_BASE}/",
    }
    env_cookie = os.environ.get("SR_COOKIE", "").strip()
    if env_cookie:
        headers["Cookie"] = env_cookie
    env_token = os.environ.get("SR_TOKEN", "").strip()
    if env_token:
        headers["Authorization"] = (
            f"Bearer {env_token}" if not env_token.lower().startswith("bearer ") else env_token
        )
    return headers


def clean_txt(val) -> str:
    s = re.sub(r"<[^>]+>", " ", str(val or ""))
    s = BRAND_REGEX.sub(BRAND_NAME, unescape(s))
    return re.sub(r"\s+", " ", s).strip()


def clean_image_url(url: str) -> str:
    u = str(url or "").strip()
    if not u or not u.startswith(("http://", "https://")):
        return ""
    low = u.lower()
    if "studyratna" in low or "studybee" in low:
        return ""
    return u


def sanitize_text_only(val):
    if isinstance(val, str):
        if val.startswith(("http://", "https://")):
            return val
        return BRAND_REGEX.sub(BRAND_NAME, val)
    if isinstance(val, list):
        return [sanitize_text_only(x) for x in val]
    if isinstance(val, dict):
        return {k: sanitize_text_only(v) for k, v in val.items()}
    return val


def safe_decode_str(val: str) -> str:
    cur = str(val or "").strip()
    for _ in range(4):
        nxt = unquote(cur).strip()
        if nxt == cur:
            break
        cur = nxt
    return cur


def unwrap_stream_url(raw_url: str) -> str:
    current = safe_decode_str(raw_url)
    if not current:
        return ""
    for _ in range(4):
        m = re.search(
            r"[?&](?:url|video_url|videoUrl|stream_url|streamUrl|src)=([^&]+)",
            current,
            flags=re.IGNORECASE,
        )
        if m and m.group(1):
            inner = safe_decode_str(m.group(1))
            if inner and inner != current:
                current = inner
                continue
        try:
            parsed = urlparse(current)
            qs = parse_qs(parsed.query, keep_blank_values=False)
            found_inner = ""
            for k in ("url", "video_url", "videoUrl", "stream_url", "streamUrl", "src", "file_link", "m3u8", "mpd"):
                if k in qs and qs[k]:
                    cand = safe_decode_str(qs[k][0])
                    if cand:
                        found_inner = cand
                        break
            if found_inner and found_inner != current:
                current = found_inner
                continue
        except Exception:
            pass
        break
    return current


@app.get("/")
def home():
    return jsonify({"ok": True, "brand": BRAND_NAME, "platforms": ["next-topper", "pw"], "status": "Backend running"})


@app.get("/api/batches")
@app.get("/api/batches/next-topper")
def get_batches():
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    try:
        r = requests.get(urljoin(root, "batches.json"), headers=make_headers(), timeout=15)
        payload = safe_json_from_response(r)
        if payload is None:
            return jsonify({"ok": False, "brand": BRAND_NAME, "platform": "next-topper", "batches": []}), 502
        raw_list = []
        if isinstance(payload, dict):
            for section in ("new", "old", "batches", "data"):
                arr = payload.get(section)
                if isinstance(arr, list):
                    for item in arr:
                        if isinstance(item, dict):
                            d = dict(item)
                            d["_section"] = section
                            raw_list.append(d)
        elif isinstance(payload, list):
            raw_list = [x for x in payload if isinstance(x, dict)]
        batches = []
        for idx, item in enumerate(raw_list):
            batches.append({
                "course_id": str(item.get("course_id") or item.get("courseId") or item.get("id") or idx),
                "title": clean_txt(item.get("title") or item.get("name") or f"Batch {idx + 1}"),
                "is_new": item.get("_section") == "new" or bool(item.get("isNew")),
                "lang": clean_txt(item.get("lang") or item.get("language") or "Hinglish"),
                "mrp": str(item.get("mrp") or item.get("original_price") or "2999"),
                "price": "FREE",
                "image": clean_image_url(item.get("image") or item.get("thumbnail") or item.get("banner") or ""),
            })
        return jsonify({"ok": True, "brand": BRAND_NAME, "platform": "next-topper", "count": len(batches), "batches": batches})
    except Exception as exc:
        return jsonify({"ok": False, "brand": BRAND_NAME, "platform": "next-topper", "error": str(exc), "batches": []}), 502


@app.get("/api/course/<course_id>")
@app.get("/api/course/next-topper/<course_id>")
def get_course_detail(course_id):
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    hdrs = make_headers(course_id)
    overview_data = None
    content_data = None
    try:
        ov_resp = requests.get(api_url, params={"action": "overview", "course_id": course_id}, headers=hdrs, timeout=15)
        parsed_ov = safe_json_from_response(ov_resp)
        overview_data = sanitize_text_only(parsed_ov) if parsed_ov is not None else {"error": f"Non-JSON overview ({ov_resp.status_code})"}
    except Exception as e:
        overview_data = {"error": str(e)}
    for tid in ("118", "0", "1", "2", "3", "119"):
        try:
            ct_resp = requests.get(
                api_url,
                params={"action": "content", "course_id": course_id, "tab_id": tid, "folder_id": request.args.get("folder_id", "0"), "page": request.args.get("page", "1"), "limit": request.args.get("limit", "100")},
                headers=hdrs,
                timeout=15,
            )
            parsed = safe_json_from_response(ct_resp)
            if parsed is not None:
                parsed = sanitize_text_only(parsed)
                content_data = parsed
                if isinstance(parsed.get("data"), list) and len(parsed["data"]) > 0:
                    break
        except Exception as e:
            content_data = {"error": str(e)}
    return jsonify({"ok": True, "brand": BRAND_NAME, "platform": "next-topper", "course_id": course_id, "overview": overview_data, "content": content_data})


@app.get("/api/media")
@app.get("/api/media/next-topper")
def get_media_details():
    course_id = request.args.get("course_id", "")
    content_id = request.args.get("content_id", "")
    if not course_id or not content_id:
        return jsonify({"ok": False, "brand": BRAND_NAME, "error": "course_id and content_id are required"}), 400
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    try:
        resp = requests.get(urljoin(root, "mj.php"), params={"content_id": content_id, "course_id": course_id}, headers=make_headers(course_id), timeout=15)
        payload = safe_json_from_response(resp)
        if payload is None:
            return jsonify({"ok": False, "brand": BRAND_NAME, "error": "Upstream media endpoint returned non-JSON"}), 502
        payload = sanitize_text_only(payload)
        media_obj = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        raw_url = str(media_obj.get("file_url") or "").strip()
        return jsonify({"ok": True, "brand": BRAND_NAME, "platform": "next-topper", "course_id": course_id, "content_id": content_id, "stream_url": unwrap_stream_url(raw_url) or raw_url, "media": payload})
    except Exception as exc:
        return jsonify({"ok": False, "brand": BRAND_NAME, "error": str(exc)}), 502


def pw_get_all_batches():
    now = time.time()
    if PW_BATCH_CACHE["data"] and (now - PW_BATCH_CACHE["ts"] < PW_CACHE_TTL):
        return PW_BATCH_CACHE["data"]
    try:
        r = requests.get(PW_BATCHES_JSON_URL, headers=make_pw_headers(), timeout=20)
        raw = safe_json_from_response(r)
        items = raw if isinstance(raw, list) else (raw.get("data") or raw.get("batches") or [] if isinstance(raw, dict) else [])
        raw_map = {}
        for item in items:
            if isinstance(item, dict):
                for k in ("batch_id", "_id", "id", "slug"):
                    v = str(item.get(k) or "").strip()
                    if v:
                        raw_map[v] = item
        PW_BATCH_CACHE["data"] = items
        PW_BATCH_CACHE["raw_map"] = raw_map
        PW_BATCH_CACHE["ts"] = now
        return items
    except Exception:
        return PW_BATCH_CACHE["data"] or []


def pw_extract_image(b) -> str:
    if not isinstance(b, dict):
        return ""
    img = b.get("previewImage") or b.get("image") or b.get("poster") or b.get("photo")
    if isinstance(img, dict):
        base = str(img.get("baseUrl") or "").rstrip("/")
        key = str(img.get("key") or "").lstrip("/")
        if base and key:
            return clean_image_url(f"{base}/{key}")
    elif isinstance(img, str):
        return clean_image_url(img)
    return ""


def pw_format_batch(b):
    bid = str(b.get("batch_id") or b.get("_id") or b.get("id") or "")
    return {
        "id": bid,
        "name": clean_txt(b.get("name") or "Untitled Batch"),
        "slug": str(b.get("slug") or ""),
        "image": pw_extract_image(b),
        "class": clean_txt(b.get("class") or b.get("exam") or ""),
        "language": clean_txt(b.get("language") or "Hinglish"),
        "startDate": str(b.get("startDate") or b.get("start_date") or "")[:10],
        "endDate": str(b.get("endDate") or b.get("end_date") or "")[:10],
        "price": "FREE",
    }


@app.get("/api/pw/batches")
def pw_list_batches():
    q = (request.args.get("q") or "").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    limit = min(50, max(1, int(request.args.get("limit", 20))))
    all_batches = pw_get_all_batches()
    if q:
        filtered = [b for b in all_batches if q in " ".join([str(b.get("name", "")), str(b.get("slug", "")), str(b.get("class", "")), str(b.get("exam", "")), str(b.get("language", ""))]).lower()]
    else:
        filtered = [b for b in all_batches if any("2026" in str(b.get(k, "")) for k in ("name", "slug", "startDate", "start_date", "endDate", "end_date", "year"))]
        filtered.sort(key=lambda x: str(x.get("startDate") or x.get("start_date") or ""), reverse=True)
    total = len(filtered)
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "platform": "pw", "query": q, "page": page, "limit": limit, "total": total, "has_more": end_idx < total, "batches": [pw_format_batch(b) for b in filtered[start_idx:end_idx]]})


@app.get("/api/pw/batch/<batch_id>")
def pw_batch_details(batch_id):
    pw_get_all_batches()
    raw_batch = PW_BATCH_CACHE["raw_map"].get(str(batch_id), {})
    subjects = []
    try:
        r = requests.get(f"{SR_STREAM_BASE}/v3/batches/{batch_id}/details", headers=make_pw_headers(), timeout=15)
        j = safe_json_from_response(r)
        if isinstance(j, dict):
            data = j.get("data") if isinstance(j.get("data"), dict) else j
            for s in (data.get("subjects") or []):
                if isinstance(s, dict):
                    sid = str(s.get("subjectId") or s._id or s.slug or "")
                    if sid:
                        subjects.append({"id": sid, "name": clean_txt(s.get("subject") or s.get("name") or "Subject"), "slug": str(s.get("slug") or sid), "lectureCount": s.get("lectureCount") or 0, "tagCount": s.get("tagCount") or 0})
    except Exception:
        pass
    return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "batch": {"id": str(batch_id), "name": clean_txt(raw_batch.get("name") or "")}, "subjects": subjects})


@app.get("/api/pw/topics")
def pw_subject_topics():
    batch_id = request.args.get("batch_id", "")
    key = request.args.get("subject_id") or request.args.get("subject_slug") or ""
    topics = []
    try:
        r = requests.get(f"{SR_STREAM_BASE}/v1/batches/{batch_id}/subject/{key}/topics?page={request.args.get('page', '1')}&limit={request.args.get('limit', '20')}", headers=make_pw_headers(), timeout=15)
        raw = safe_json_from_response(r)
        arr = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else []
        for t in arr:
            if isinstance(t, dict) and (t.get("_id") or t.get("id")):
                topics.append({"id": str(t.get("_id") or t.get("id")), "name": clean_txt(t.get("name") or t.get("topic") or "Chapter"), "slug": str(t.get("slug") or ""), "videos": t.get("videos") or 0, "notes": t.get("notes") or 0, "dpps": t.get("exercises") or 0})
    except Exception:
        pass
    return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "topics": topics})


@app.get("/api/pw/contents")
def pw_topic_contents():
    batch_id = request.args.get("batch_id", "")
    key = request.args.get("subject_id") or request.args.get("subject_slug") or ""
    topic_id = request.args.get("topic_id", "")
    content_type = request.args.get("content_type", "LECTURES")
    skip = request.args.get("skip", "0")
    limit = request.args.get("limit", "20")
    if not topic_id:
        return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "items": [], "has_more": False})
    rows = []
    try:
        r = requests.get(f"{SR_STREAM_BASE}/batch-service/v3/batch-subject-schedules/{batch_id}/subject/{key}/contents?skip={skip}&limit={limit}&contentType={content_type}&tagId={topic_id}", headers=make_pw_headers(), timeout=15)
        raw = safe_json_from_response(r)
        if isinstance(raw, dict) and isinstance(raw.get("data"), list):
            rows = raw["data"]
    except Exception:
        pass
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        vd = row.get("videoDetails") or {}
        items.append({
            "id": str(row.get("_id") or vd.get("_id") or ""),
            "title": clean_txt(row.get("topic") or vd.get("name") or "Untitled"),
            "poster": clean_image_url(vd.get("image") or row.get("image") or ""),
            "videoUrl": unwrap_stream_url(str(vd.get("hls_url") or vd.get("videoUrl") or row.get("url") or "")),
            "date": str(row.get("date") or row.get("startTime") or "")[:10],
            "duration": str(vd.get("duration") or ""),
            "hasVideo": bool(vd.get("hls_url") or vd.get("videoUrl") or content_type in ("LECTURES", "DppVideos")),
            "pdfs": [],
        })
    return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "items": items, "has_more": len(rows) >= int(limit)})


@app.get("/api/pw/video-url")
@app.post("/api/pw/video-url")
def pw_resolve_video_url():
    req_data = request.get_json(silent=True) if request.is_json else {}
    if not isinstance(req_data, dict):
        req_data = {}

    def pick_arg(name):
        return str(request.args.get(name) or request.form.get(name) or req_data.get(name) or "").strip()

    video_url = pick_arg("video_url")
    video_id = pick_arg("video_id")
    batch_id = pick_arg("batch_id")
    subject_id = pick_arg("subject_id")
    topic_id = pick_arg("topic_id")

    if video_url.startswith(("http://", "https://")) and ".php" not in video_url.lower():
        return jsonify({
            "ok": True,
            "success": True,
            "brand": BRAND_NAME,
            "stream_url": unwrap_stream_url(video_url),
        })

    params = {
        "video_url": video_url,
        "video_id": video_id,
        "video_key": video_id,
        "batch_id": batch_id,
        "subject_id": subject_id,
        "topic_id": topic_id,
    }

    try:
        r = requests.post(f"{SR_CDN_BASE}/api/video-url-details.php", data=params, headers=make_pw_headers(), timeout=20)
        if not r.text or not r.text.strip():
            r = requests.get(f"{SR_CDN_BASE}/api/video-url-details.php", params=params, headers=make_pw_headers(), timeout=20)

        raw_txt = (r.text or "").strip()
        j = safe_json_from_response(r)
        found_url = ""

        if isinstance(j, dict):
            for k in ("stream_url", "video_url", "videoUrl", "hls_url", "url", "file_url"):
                val = j.get(k)
                if isinstance(val, str) and val.strip().startswith("http"):
                    found_url = unwrap_stream_url(val.strip())
                    break
            if not found_url and isinstance(j.get("data"), dict):
                d = j["data"]
                for k in ("stream_url", "video_url", "videoUrl", "hls_url", "url", "file_url"):
                    val = d.get(k)
                    if isinstance(val, str) and val.strip().startswith("http"):
                        found_url = unwrap_stream_url(val.strip())
                        break

        if not found_url and raw_txt:
            m = re.search(r"https?://[^\s\"'<>\\]+(?:\.m3u8|\.mp4|\.mpd)[^\s\"'<>\\]*", raw_txt, re.IGNORECASE)
            if m:
                found_url = unwrap_stream_url(m.group(0))

        if found_url:
            return jsonify({
                "ok": True,
                "success": True,
                "brand": BRAND_NAME,
                "stream_url": found_url,
            })

        return jsonify({
            "ok": False,
            "success": False,
            "brand": BRAND_NAME,
            "error": "Stream URL nahi mila",
        }), 404
    except Exception as exc:
        return jsonify({
            "ok": False,
            "success": False,
            "brand": BRAND_NAME,
            "error": str(exc),
        }), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
