import json
import os
import re
import sys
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


def log_msg(msg: str):
    print(f"[LWS] {msg}", file=sys.stdout, flush=True)


log_msg("Booting Learnix With Sk backend...")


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


def make_pw_headers(batch_id: str = ""):
    ref = f"{SR_CDN_BASE}/"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 15; Mobile) AppleWebKit/537.36 "
            "Chrome/130.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Origin": SR_CDN_BASE,
        "Referer": ref,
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

    nested_keys = (
        "url", "video_url", "videoUrl", "stream_url",
        "streamUrl", "src", "file_link", "m3u8", "mpd"
    )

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
            for k in nested_keys:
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


def parse_duration_to_sec(val) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val or "").strip()
    if not s:
        return 0.0
    if s.replace(".", "", 1).isdigit():
        return float(s)
    parts = [p for p in s.split(":") if p.isdigit()]
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    return 0.0


def format_duration_sec(seconds_val) -> str:
    try:
        total = int(float(seconds_val or 0))
    except Exception:
        return ""
    if total <= 0:
        return ""
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


@app.get("/")
def home():
    log_msg("GET / hit")
    return jsonify({
        "ok": True,
        "brand": BRAND_NAME,
        "platforms": ["next-topper", "pw"],
        "status": "Backend running",
    })


# =========================================================
# NEXT TOPPER ROUTES
# =========================================================

@app.get("/api/batches")
@app.get("/api/batches/next-topper")
def get_batches():
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    json_url = urljoin(root, "batches.json")

    try:
        r = requests.get(json_url, headers=make_headers(), timeout=15)
        payload = safe_json_from_response(r)
        if payload is None:
            return jsonify({
                "ok": False,
                "brand": BRAND_NAME,
                "platform": "next-topper",
                "error": "Upstream batches.json returned non-JSON",
                "batches": [],
            }), 502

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
                "image": clean_image_url(item.get("image") or item.get("thumbnail") or item.get("banner") or ""),
            })

        return jsonify({
            "ok": True,
            "brand": BRAND_NAME,
            "platform": "next-topper",
            "count": len(batches),
            "batches": batches,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": BRAND_NAME,
            "platform": "next-topper",
            "error": str(exc),
            "batches": [],
        }), 502


@app.get("/api/course/<course_id>")
@app.get("/api/course/next-topper/<course_id>")
def get_course_detail(course_id):
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    hdrs = make_headers(course_id)

    requested_tab = request.args.get("tab_id")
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
            timeout=15,
        )
        parsed_ov = safe_json_from_response(ov_resp)
        overview_data = sanitize_text_only(parsed_ov) if parsed_ov is not None else {"error": f"Non-JSON overview ({ov_resp.status_code})"}
    except Exception as e:
        overview_data = {"error": str(e)}

    tab_candidates = []
    if requested_tab:
        tab_candidates.append(str(requested_tab))
    for tid in ("118", "0", "1", "2", "3", "119"):
        if tid not in tab_candidates:
            tab_candidates.append(tid)

    for tid in tab_candidates:
        try:
            ct_params = {
                "action": "content",
                "course_id": course_id,
                "tab_id": tid,
                "folder_id": folder_id,
                "page": page,
                "limit": limit,
            }
            for k, v in request.args.items():
                if k not in ct_params and k != "tab_id":
                    ct_params[k] = v

            ct_resp = requests.get(api_url, params=ct_params, headers=hdrs, timeout=15)
            parsed = safe_json_from_response(ct_resp)
            if parsed is not None:
                parsed = sanitize_text_only(parsed)
                items = parsed.get("data") if isinstance(parsed, dict) else []
                content_data = parsed
                if isinstance(items, list) and len(items) > 0:
                    break
        except Exception as e:
            content_data = {"error": str(e)}

    return jsonify({
        "ok": True,
        "brand": BRAND_NAME,
        "platform": "next-topper",
        "course_id": course_id,
        "overview": overview_data,
        "content": content_data,
    })


@app.get("/api/media")
@app.get("/api/media/next-topper")
def get_media_details():
    course_id = request.args.get("course_id", "")
    content_id = request.args.get("content_id", "")
    if not course_id or not content_id:
        return jsonify({"ok": False, "brand": BRAND_NAME, "error": "course_id and content_id are required"}), 400

    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    mj_url = urljoin(root, "mj.php")

    try:
        resp = requests.get(
            mj_url,
            params={"content_id": content_id, "course_id": course_id},
            headers=make_headers(course_id),
            timeout=15,
        )
        payload = safe_json_from_response(resp)
        if payload is None:
            return jsonify({"ok": False, "brand": BRAND_NAME, "error": "Upstream media endpoint returned non-JSON"}), 502

        payload = sanitize_text_only(payload)
        media_obj = payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else {}
        raw_url = str(media_obj.get("file_url") or "").strip()
        unwrapped_url = unwrap_stream_url(raw_url) or raw_url

        return jsonify({
            "ok": True,
            "brand": BRAND_NAME,
            "platform": "next-topper",
            "course_id": course_id,
            "content_id": content_id,
            "stream_url": unwrapped_url,
            "media": payload,
        })
    except Exception as exc:
        return jsonify({"ok": False, "brand": BRAND_NAME, "error": str(exc)}), 502


def pick_hls_variant_url(master_url: str, target_height: int, headers: dict) -> str:
    resp = requests.get(master_url, headers=headers, timeout=15)
    resp.raise_for_status()
    lines = resp.text.splitlines()
    variants = []
    for idx, line in enumerate(lines):
        line_s = line.strip()
        if line_s.startswith("#EXT-X-STREAM-INF"):
            res_m = re.search(r"RESOLUTION=\d+x(\d+)", line_s)
            bw_m = re.search(r"BANDWIDTH=(\d+)", line_s)
            h = int(res_m.group(1)) if res_m else 0
            bw = int(bw_m.group(1)) if bw_m else 0
            for nxt in lines[idx + 1:]:
                nxt_s = nxt.strip()
                if nxt_s and not nxt_s.startswith("#"):
                    variants.append((h, bw, urljoin(master_url, nxt_s)))
                    break
    if not variants:
        return master_url
    if target_height > 0:
        exact = [v for v in variants if v[0] == target_height]
        if exact:
            return exact[0][2]
        variants.sort(key=lambda x: abs((x[0] or 9999) - target_height))
        return variants[0][2]
    variants.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return variants[0][2]


@app.get("/api/download-video")
def download_video():
    raw_url = (request.args.get("url") or "").strip()
    title = (request.args.get("title") or "lecture").strip()
    quality_str = (request.args.get("quality") or "0").strip()

    stream_url = unwrap_stream_url(raw_url)
    if not stream_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Invalid video URL"}), 400

    target_h = int(quality_str) if quality_str.isdigit() else 0
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", title).strip("_")[:60] or "lecture"
    if target_h > 0:
        safe_name = f"{safe_name}_{target_h}p"

    dl_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 15; Mobile) AppleWebKit/537.36 "
            "Chrome/124.0.0.0 Mobile Safari/537.36"
        ),
        "Referer": NEXT_TOPPER_BASE.rstrip("/") + "/",
    }

    if ".m3u8" in stream_url.lower():
        try:
            variant_url = pick_hls_variant_url(stream_url, target_h, dl_headers)
            pl_resp = requests.get(variant_url, headers=dl_headers, timeout=20)
            pl_resp.raise_for_status()
            segment_urls = []
            init_segment_url = ""
            for line in pl_resp.text.splitlines():
                s = line.strip()
                if not s:
                    continue
                if s.startswith("#EXT-X-MAP:"):
                    uri_m = re.search(r'URI="([^"]+)"', s)
                    if uri_m:
                        init_segment_url = urljoin(variant_url, uri_m.group(1))
                    continue
                if s.startswith("#"):
                    continue
                segment_urls.append(urljoin(variant_url, s))
            if not segment_urls:
                return jsonify({"ok": False, "error": "No video segments found in stream"}), 502

            all_parts = ([init_segment_url] if init_segment_url else []) + segment_urls

            def fetch_segment_with_retry(seg_url: str, retries: int = 3):
                last_err = None
                for _ in range(retries):
                    try:
                        r = requests.get(seg_url, headers=dl_headers, stream=True, timeout=25)
                        r.raise_for_status()
                        return r
                    except Exception as err:
                        last_err = err
                raise last_err

            def generate_ts_stream():
                for seg_url in all_parts:
                    seg_r = fetch_segment_with_retry(seg_url, retries=3)
                    with seg_r:
                        for chunk in seg_r.iter_content(chunk_size=131072):
                            if chunk:
                                yield chunk

            return Response(
                stream_with_context(generate_ts_stream()),
                mimetype="video/mp2t",
                headers={
                    "Content-Disposition": f'attachment; filename="{safe_name}.ts"',
                    "Cache-Control": "no-store",
                },
            )
        except Exception as exc:
            return jsonify({"ok": False, "error": f"HLS download failed: {exc}"}), 502

    try:
        upstream = requests.get(stream_url, headers=dl_headers, stream=True, timeout=25)
        upstream.raise_for_status()
        content_type = upstream.headers.get("Content-Type", "video/mp4")

        def generate_file():
            for chunk in upstream.iter_content(chunk_size=131072):
                if chunk:
                    yield chunk

        return Response(
            stream_with_context(generate_file()),
            mimetype=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}.mp4"',
                "Cache-Control": "no-store",
            },
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Download failed: {exc}"}), 502


# =========================================================
# PW ROUTES (BATCHA.JSON + STREAM.ARYAVIDYA.CC/ARSHYA)
# =========================================================

def pw_get_all_batches():
    now = time.time()
    if PW_BATCH_CACHE["data"] and (now - PW_BATCH_CACHE["ts"] < PW_CACHE_TTL):
        return PW_BATCH_CACHE["data"]

    try:
        r = requests.get(PW_BATCHES_JSON_URL, headers=make_pw_headers(), timeout=20)
        raw = safe_json_from_response(r)
        if raw is None:
            log_msg(f"batcha.json non-JSON status={r.status_code}")
            return PW_BATCH_CACHE["data"] or []

        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, dict):
            items = raw.get("data") or raw.get("batches") or []
        else:
            items = []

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
        log_msg(f"Loaded {len(items)} batches from batcha.json")
        return items
    except Exception as exc:
        log_msg(f"PW batcha.json fetch error: {exc}")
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


def pw_is_2026_batch(b) -> bool:
    fields = (
        str(b.get("name", "")),
        str(b.get("slug", "")),
        str(b.get("startDate", "") or b.get("start_date", "")),
        str(b.get("endDate", "") or b.get("end_date", "")),
        str(b.get("year", "")),
    )
    return any("2026" in f for f in fields)


def pw_format_batch(b):
    bid = str(b.get("batch_id") or b.get("_id") or b.get("id") or "")
    s_date = str(b.get("startDate") or b.get("start_date") or "")[:10]
    e_date = str(b.get("endDate") or b.get("end_date") or "")[:10]
    return {
        "id": bid,
        "name": clean_txt(b.get("name") or "Untitled Batch"),
        "slug": str(b.get("slug") or ""),
        "image": pw_extract_image(b),
        "class": clean_txt(b.get("class") or b.get("exam") or ""),
        "language": clean_txt(b.get("language") or "Hinglish"),
        "startDate": s_date,
        "endDate": e_date,
        "price": "FREE",
    }


def pw_parse_subjects_list(raw_subjects):
    out = []
    if not isinstance(raw_subjects, list):
        return out
    seen_ids = set()
    for s in raw_subjects:
        if not isinstance(s, dict):
            continue
        raw_sid = str(s.get("subjectId") or "").strip()
        raw_oid = str(s.get("_id") or s.get("id") or "").strip()
        slug = str(s.get("slug") or s.get("subjectSlug") or "").strip()
        primary_id = raw_sid or raw_oid or slug
        if not primary_id or primary_id in seen_ids:
            continue
        seen_ids.add(primary_id)
        name = clean_txt(s.get("subject") or s.get("name") or s.get("title") or "Subject")
        out.append({
            "id": primary_id,
            "altId": raw_oid if raw_oid and raw_oid != primary_id else raw_sid,
            "name": name,
            "slug": slug or primary_id,
            "lectureCount": s.get("lectureCount") or s.get("videos") or 0,
            "tagCount": s.get("tagCount") or s.get("topics") or 0,
        })
    return out


def pw_extract_pdfs(item):
    pdfs = []
    for hw in item.get("homeworkIds", []) or []:
        if not isinstance(hw, dict):
            continue
        topic_label = clean_txt(hw.get("topic") or hw.get("note") or "PDF Document")
        for att in hw.get("attachmentIds", []) or []:
            if not isinstance(att, dict):
                continue
            base = str(att.get("baseUrl") or "").rstrip("/")
            key = str(att.get("key") or "").lstrip("/")
            if base and key:
                pdfs.append({
                    "name": clean_txt(att.get("name") or topic_label),
                    "url": f"{base}/{key}",
                })
    for att in item.get("attachmentIds", []) or []:
        if not isinstance(att, dict):
            continue
        base = str(att.get("baseUrl") or "").rstrip("/")
        key = str(att.get("key") or "").lstrip("/")
        if base and key:
            pdfs.append({
                "name": clean_txt(att.get("name") or item.get("topic") or "PDF Document"),
                "url": f"{base}/{key}",
            })
    return pdfs


def _candidate_subject_keys(subject_id: str, subject_slug: str):
    keys = []
    for k in (subject_id, subject_slug):
        k = str(k or "").strip()
        if k and k not in keys:
            keys.append(k)
    return keys


@app.get("/api/pw/batches")
def pw_list_batches():
    q = (request.args.get("q") or "").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    limit = min(50, max(1, int(request.args.get("limit", 20))))

    all_batches = pw_get_all_batches()

    if q:
        filtered = [
            b for b in all_batches
            if q in " ".join([
                str(b.get("name", "")),
                str(b.get("slug", "")),
                str(b.get("class", "")),
                str(b.get("exam", "")),
                str(b.get("language", "")),
            ]).lower()
        ]
    else:
        filtered = [b for b in all_batches if pw_is_2026_batch(b)]
        filtered.sort(
            key=lambda x: str(x.get("startDate") or x.get("start_date") or ""),
            reverse=True,
        )

    total = len(filtered)
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    page_items = [pw_format_batch(b) for b in filtered[start_idx:end_idx]]

    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "platform": "pw",
        "query": q,
        "page": page,
        "limit": limit,
        "total": total,
        "has_more": end_idx < total,
        "batches": page_items,
    })


@app.get("/api/pw/batch/<batch_id>")
def pw_batch_details(batch_id):
    log_msg(f"GET /api/pw/batch/{batch_id}")
    now = time.time()
    cache_key = f"details:{batch_id}"
    cached = PW_DETAIL_CACHE.get(cache_key)
    if cached and (now - cached["ts"] < PW_CACHE_TTL):
        return jsonify(cached["data"])

    pw_get_all_batches()
    raw_batch = PW_BATCH_CACHE["raw_map"].get(str(batch_id), {})
    batch_name = clean_txt(raw_batch.get("name") or "")
    subjects = []
    attempts = []

    id_candidates = [str(batch_id)]
    for alt_k in ("batch_id", "_id", "id", "slug"):
        alt_v = str(raw_batch.get(alt_k) or "").strip()
        if alt_v and alt_v not in id_candidates:
            id_candidates.append(alt_v)

    for bid_try in id_candidates:
        urls = [
            f"{SR_STREAM_BASE}/v3/batches/{bid_try}/details",
            f"{SR_STREAM_BASE}/v2/batches/{bid_try}/details",
            f"{SR_STREAM_BASE}/v1/batches/{bid_try}/details",
            f"{SR_STREAM_BASE}/v1/batches/{bid_try}/subjects",
        ]
        for url in urls:
            try:
                r = requests.get(url, headers=make_pw_headers(bid_try), timeout=15)
                j = safe_json_from_response(r)
                attempts.append({"url": url, "status": r.status_code, "json": isinstance(j, dict)})
                if not isinstance(j, dict):
                    continue
                data = j.get("data") if isinstance(j.get("data"), dict) else j
                if isinstance(data.get("batch"), dict):
                    data = data["batch"]

                batch_name = clean_txt(data.get("name") or data.get("batchName") or data.get("title") or batch_name)
                cand = (
                    data.get("subjects")
                    or data.get("subjectList")
                    or (j.get("data") if isinstance(j.get("data"), list) else None)
                    or []
                )
                subjects = pw_parse_subjects_list(cand)
                if subjects:
                    break
            except Exception as exc:
                attempts.append({"url": url, "error": str(exc)})
                continue
        if subjects:
            break

    if not subjects and raw_batch:
        subjects = pw_parse_subjects_list(raw_batch.get("subjects") or raw_batch.get("subjectList") or [])

    log_msg(f"Batch {batch_id} subjects count={len(subjects)}")
    out = {
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "batch": {
            "id": str(batch_id),
            "name": batch_name,
        },
        "subjects": subjects,
    }
    if not subjects:
        out["debug"] = attempts[-3:] if attempts else []

    if subjects:
        PW_DETAIL_CACHE[cache_key] = {"data": out, "ts": now}
    return jsonify(out)


@app.get("/api/pw/topics")
def pw_subject_topics():
    batch_id = request.args.get("batch_id", "")
    subject_slug = request.args.get("subject_slug", "")
    subject_id = request.args.get("subject_id", "")
    page = request.args.get("page", "1")
    limit = request.args.get("limit", "20")

    keys = _candidate_subject_keys(subject_id, subject_slug)
    urls = []
    for k in keys:
        urls.append(f"{SR_STREAM_BASE}/v1/batches/{batch_id}/subject/{k}/topics?page={page}&limit={limit}")
        urls.append(f"{SR_STREAM_BASE}/v2/batches/{batch_id}/subject/{k}/topics?page={page}&limit={limit}")

    for url in urls:
        try:
            r = requests.get(url, headers=make_pw_headers(batch_id), timeout=15)
            raw = safe_json_from_response(r)
            if raw is None:
                continue
            arr = (
                raw.get("data")
                if isinstance(raw, dict) and isinstance(raw.get("data"), list)
                else (raw if isinstance(raw, list) else [])
            )
            topics = []
            for t in arr:
                if not isinstance(t, dict):
                    continue
                tid = str(t.get("_id") or t.get("id") or t.get("tagId") or "")
                if not tid:
                    continue
                topics.append({
                    "id": tid,
                    "name": clean_txt(t.get("name") or t.get("topic") or t.get("title") or "Chapter"),
                    "slug": str(t.get("slug") or ""),
                    "videos": t.get("videos") or t.get("lectureVideos") or 0,
                    "notes": t.get("notes") or 0,
                    "dpps": t.get("exercises") or t.get("dppNotes") or 0,
                })
            if topics:
                return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "topics": topics})
        except Exception:
            continue

    return jsonify({"ok": True, "success": True, "brand": BRAND_NAME, "topics": []})


@app.get("/api/pw/contents")
def pw_topic_contents():
    batch_id = request.args.get("batch_id", "")
    subject_id = request.args.get("subject_id", "")
    subject_slug = request.args.get("subject_slug", "")
    topic_id = request.args.get("topic_id", "")
    content_type = request.args.get("content_type", "LECTURES")
    skip = request.args.get("skip", "0")
    limit = request.args.get("limit", "20")

    if not topic_id:
        return jsonify({
            "ok": True,
            "success": True,
            "brand": BRAND_NAME,
            "items": [],
            "has_more": False,
        })

    sub_keys = _candidate_subject_keys(subject_id, subject_slug)
    rows = []

    for sk in sub_keys:
        urls = [
            f"{SR_STREAM_BASE}/batch-service/v3/batch-subject-schedules/{batch_id}"
            f"/subject/{sk}/contents?skip={skip}&limit={limit}&contentType={content_type}&tagId={topic_id}",
            f"{SR_STREAM_BASE}/v2/batches/{batch_id}/subject/{sk}/contents"
            f"?tag={topic_id}&contentType={content_type}&page={(int(skip or 0) // max(1, int(limit or 20))) + 1}",
        ]
        for url in urls:
            try:
                r = requests.get(url, headers=make_pw_headers(batch_id), timeout=15)
                raw = safe_json_from_response(r)
                if not isinstance(raw, dict):
                    continue
                data_field = raw.get("data")
                if isinstance(data_field, list):
                    rows = data_field
                elif isinstance(data_field, dict):
                    rows = data_field.get("contents") or data_field.get("items") or data_field.get("data") or []
                if rows:
                    break
            except Exception:
                continue
        if rows:
            break

    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        vd = row.get("videoDetails") or {}
        vid_id = str(row.get("_id") or vd.get("_id") or row.get("id") or "")
        poster = clean_image_url(vd.get("image") or row.get("image") or "")
        title = clean_txt(row.get("topic") or vd.get("name") or row.get("title") or "Untitled")
        pdfs = pw_extract_pdfs(row)

        raw_vurl = ""
        for cand in (
            vd.get("hls_url"),
            vd.get("videoUrl"),
            vd.get("embedCode"),
            row.get("videoUrl"),
            row.get("url"),
        ):
            if isinstance(cand, str) and cand.strip().startswith("http"):
                raw_vurl = unwrap_stream_url(cand.strip())
                break

        raw_dur = vd.get("duration") or row.get("duration") or 0
        dur_sec = parse_duration_to_sec(raw_dur)
        dur_str = format_duration_sec(dur_sec) or (str(raw_dur).strip() if isinstance(raw_dur, str) else "")

        items.append({
            "id": vid_id,
            "title": title,
            "poster": poster,
            "videoUrl": raw_vurl,
            "date": str(row.get("date") or row.get("startTime") or "")[:10],
            "duration": dur_str,
            "durationSec": dur_sec,
            "hasVideo": bool(raw_vurl or content_type in ("LECTURES", "DppVideos")),
            "pdfs": pdfs,
        })

    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "items": items,
        "has_more": len(rows) >= int(limit),
    })


@app.get("/api/pw/proxy-stream")
def pw_proxy_stream():
    raw_url = (request.args.get("url") or "").strip()
    stream_url = unwrap_stream_url(raw_url)
    if not stream_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Invalid stream URL"}), 400

    fwd_headers = make_pw_headers()
    if request.headers.get("Range"):
        fwd_headers["Range"] = request.headers.get("Range")

    try:
        upstream = requests.get(stream_url, headers=fwd_headers, stream=True, timeout=30)
        if not upstream.ok:
            return jsonify({"ok": False, "error": f"Stream status {upstream.status_code}"}), upstream.status_code

        ct = upstream.headers.get("Content-Type") or "application/octet-stream"
        resp_headers = {
            "Cache-Control": "no-store",
            "Accept-Ranges": upstream.headers.get("Accept-Ranges", "bytes"),
        }
        if upstream.headers.get("Content-Length"):
            resp_headers["Content-Length"] = upstream.headers["Content-Length"]
        if upstream.headers.get("Content-Range"):
            resp_headers["Content-Range"] = upstream.headers["Content-Range"]

        def generate():
            try:
                for chunk in upstream.iter_content(chunk_size=131072):
                    if chunk:
                        yield chunk
            finally:
                upstream.close()

        return Response(
            stream_with_context(generate()),
            status=upstream.status_code,
            mimetype=ct,
            headers=resp_headers,
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.get("/api/pw/proxy-pdf")
def pw_proxy_pdf():
    raw_url = (request.args.get("url") or "").strip()
    if not raw_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Invalid PDF URL"}), 400

    try:
        upstream = requests.get(raw_url, headers=make_pw_headers(), stream=True, timeout=25)
        if not upstream.ok:
            return jsonify({"ok": False, "error": f"PDF status {upstream.status_code}"}), upstream.status_code

        first_chunk = next(upstream.iter_content(chunk_size=1024), b"")
        sniff = first_chunk.lstrip().lower()
        ct_header = (upstream.headers.get("Content-Type") or "").lower()
        if b"<!doctype html" in sniff or b"<html" in sniff or "text/html" in ct_header:
            upstream.close()
            return jsonify({"ok": False, "error": "Direct PDF file available nahi hai."}), 404

        def generate():
            try:
                if first_chunk:
                    yield first_chunk
                for chunk in upstream.iter_content(chunk_size=65536):
                    if chunk:
                        yield chunk
            finally:
                upstream.close()

        return Response(
            stream_with_context(generate()),
            status=200,
            mimetype="application/pdf",
            headers={"Content-Disposition": 'inline; filename="lecture.pdf"', "Cache-Control": "no-store"},
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
