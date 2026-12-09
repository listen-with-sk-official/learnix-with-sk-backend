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
SR_BASE = "https://studyratna.cc"

BRAND_NAME = "Learnix With Sk"
BRAND_REGEX = re.compile(
    r"(study\s*ratna|studyratna\.cc|anmol\s*ratna|ratna\s*bhai|study\s*bee|studybeepro)",
    flags=re.IGNORECASE,
)

SR_BATCH_CACHE = {"data": [], "ts": 0}
SR_DETAIL_CACHE = {}
SR_CACHE_TTL = 600


def safe_json_from_response(resp):
    """Safely parse JSON; return None if response is HTML, empty, or non-JSON."""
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


def make_sr_headers():
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 15; Mobile) AppleWebKit/537.36 "
            "Chrome/130.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{SR_BASE}/",
        "Origin": SR_BASE,
    }
    env_cookie = os.environ.get("SR_COOKIE", "").strip()
    if env_cookie:
        headers["Cookie"] = env_cookie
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


def sr_slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "item"


def sr_format_duration(seconds_val) -> str:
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


def extract_rows(payload, keys=("batches", "data", "subjects", "topics", "contents", "items", "list", "results")):
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    for k in keys:
        val = payload.get(k)
        if isinstance(val, list) and val and isinstance(val[0], dict):
            return val
        if isinstance(val, dict):
            nested = extract_rows(val, keys)
            if nested:
                return nested
    return []


@app.get("/")
def home():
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
# PW ROUTES (STUDY RATNA - LEARNIX WITH SK)
# =========================================================

def sr_format_batch(b: dict) -> dict:
    bid = str(b.get("id") or b.get("_id") or b.get("batchId") or "").strip()
    title = clean_txt(b.get("name") or b.get("title") or b.get("batchName") or "Untitled Batch")
    cls_match = re.search(r"\bClass\s*(\d{1,2}(?:th)?)\b", title, re.IGNORECASE)
    cls_label = f"Class {cls_match.group(1)}" if cls_match else clean_txt(b.get("class") or b.get("exam") or "")
    thumb = b.get("image") or b.get("thumbnail") or b.get("banner") or b.get("previewImage") or ""
    if isinstance(thumb, dict):
        base = thumb.get("baseUrl") or ""
        key = thumb.get("key") or ""
        thumb = f"{base}{key}" if (base and key) else (thumb.get("url") or "")
    return {
        "id": bid,
        "name": title,
        "slug": sr_slugify(title),
        "image": clean_image_url(str(thumb)),
        "class": cls_label,
        "language": clean_txt(b.get("language") or b.get("lang") or "Hinglish"),
        "startDate": str(b.get("startDate") or b.get("createdAt") or "")[:10],
        "endDate": str(b.get("endDate") or "")[:10],
        "price": "FREE",
        "onDemand": bool(b.get("onDemand") or b.get("isPurchased") or True),
    }


def sr_fetch_all_batches():
    now = time.time()
    if SR_BATCH_CACHE["data"] and (now - SR_BATCH_CACHE["ts"] < SR_CACHE_TTL):
        return SR_BATCH_CACHE["data"]

    seen = set()
    merged = []
    endpoints = [
        f"{SR_BASE}/api/pw/batches",
        f"{SR_BASE}/api/batches",
        f"{SR_BASE}/api/local-batches",
        f"{SR_BASE}/api/pwpro/batches",
    ]

    for ep in endpoints:
        page_num = 1
        while page_num <= 25:
            try:
                r = requests.get(
                    ep,
                    params={"page": page_num, "limit": 50, "q": ""},
                    headers=make_sr_headers(),
                    timeout=15,
                )
                payload = safe_json_from_response(r)
                if payload is None:
                    break
                rows = extract_rows(payload)
                if not rows:
                    break

                added = 0
                for idx, b in enumerate(rows):
                    fmt = sr_format_batch(b)
                    if not fmt["id"]:
                        fmt["id"] = f"sr-{page_num}-{idx}"
                    if fmt["id"] not in seen:
                        seen.add(fmt["id"])
                        merged.append(fmt)
                        added += 1

                total_pages = int(
                    (payload.get("totalPages") or payload.get("pages") or 1)
                    if isinstance(payload, dict) else 1
                )
                if added == 0 or page_num >= total_pages:
                    break
                page_num += 1
            except Exception as exc:
                print(f"SR batches error ({ep}):", exc)
                break

        if merged:
            break

    if merged:
        SR_BATCH_CACHE["data"] = merged
        SR_BATCH_CACHE["ts"] = now
    return merged or SR_BATCH_CACHE["data"] or []


def sr_fetch_batch_details(batch_id: str) -> dict:
    now = time.time()
    cached = SR_DETAIL_CACHE.get(batch_id)
    if cached and (now - cached["ts"] < SR_CACHE_TTL):
        return cached["data"]

    batch_name = ""
    for b in sr_fetch_all_batches():
        if b["id"] == str(batch_id):
            batch_name = b["name"]
            break

    subjects_out = []
    detail_urls = [
        f"{SR_BASE}/api/pw/batch/{batch_id}",
        f"{SR_BASE}/api/pwpro/batches/{batch_id}/subjects",
        f"{SR_BASE}/api/local-batches/{batch_id}",
    ]

    for u in detail_urls:
        try:
            r = requests.get(u, headers=make_sr_headers(), timeout=20)
            payload = safe_json_from_response(r)
            if not payload:
                continue
            data_obj = payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else payload
            b_obj = payload.get("batch") if isinstance(payload, dict) and isinstance(payload.get("batch"), dict) else data_obj
            batch_name = batch_name or clean_txt((b_obj or {}).get("name") or (b_obj or {}).get("title") or "")

            rows = extract_rows(data_obj, ("subjects", "subjectList", "data", "items"))
            for idx, s in enumerate(rows):
                sid = str(s.get("_id") or s.get("id") or s.get("slug") or f"subj-{idx}")
                slug = str(s.get("slug") or sid)
                sname = clean_txt(s.get("subject") or s.get("name") or s.get("title") or f"Subject {idx + 1}")
                subjects_out.append({
                    "id": sid,
                    "name": sname,
                    "slug": slug,
                    "lectureCount": int(s.get("lectureCount") or s.get("totalLectures") or 0),
                    "tagCount": int(s.get("tagCount") or s.get("chapterCount") or 0),
                })
            if subjects_out:
                break
        except Exception as exc:
            print(f"SR batch {batch_id} detail error ({u}):", exc)

    out = {"batch_id": str(batch_id), "batch_name": batch_name, "subjects": subjects_out}
    if subjects_out:
        SR_DETAIL_CACHE[batch_id] = {"data": out, "ts": now}
    return out


@app.get("/api/pw/batches")
def pw_list_batches():
    q = (request.args.get("q") or "").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    limit = min(50, max(1, int(request.args.get("limit", 20))))

    all_batches = sr_fetch_all_batches()
    if q:
        filtered = [
            b for b in all_batches
            if q in " ".join([b.get("name", ""), b.get("slug", ""), b.get("class", ""), b.get("language", "")]).lower()
        ]
    else:
        filtered = list(all_batches)

    total = len(filtered)
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit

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
        "batches": filtered[start_idx:end_idx],
    })


@app.get("/api/pw/batch/<batch_id>")
def pw_batch_details(batch_id):
    details = sr_fetch_batch_details(batch_id)
    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "batch": {"id": details["batch_id"], "name": details["batch_name"]},
        "subjects": details["subjects"],
    })


@app.get("/api/pw/topics")
def pw_subject_topics():
    batch_id = request.args.get("batch_id", "")
    subject_slug = request.args.get("subject_slug", "")
    subject_id = request.args.get("subject_id", "")

    topics_out = []
    try:
        r = requests.get(
            f"{SR_BASE}/api/pw/topics",
            params={
                "batch_id": batch_id,
                "subject_slug": subject_slug,
                "subject_id": subject_id,
                "page": request.args.get("page", "1"),
            },
            headers=make_sr_headers(),
            timeout=20,
        )
        payload = safe_json_from_response(r) or {}
        rows = extract_rows(payload, ("topics", "data", "items", "list", "results"))
        for idx, t in enumerate(rows):
            tid = str(t.get("_id") or t.get("id") or t.get("slug") or f"topic-{idx}")
            tname = clean_txt(t.get("name") or t.get("title") or t.get("topic") or f"Chapter {idx + 1}")
            topics_out.append({
                "id": tid,
                "name": tname,
                "slug": str(t.get("slug") or tid),
                "videos": int(t.get("videos") or t.get("lectureCount") or 0),
                "notes": int(t.get("notes") or t.get("notesCount") or 0),
                "dpps": int(t.get("dpps") or t.get("dppCount") or 0),
            })
    except Exception as exc:
        print("SR topics error:", exc)

    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "topics": topics_out,
    })


@app.get("/api/pw/contents")
def pw_topic_contents():
    batch_id = request.args.get("batch_id", "")
    subject_id = request.args.get("subject_id", "")
    subject_slug = request.args.get("subject_slug", "")
    topic_id = request.args.get("topic_id", "")
    content_type = (request.args.get("content_type") or "LECTURES").upper()
    skip = max(0, int(request.args.get("skip", 0)))
    limit = max(1, int(request.args.get("limit", 20)))

    items_out = []
    has_more = False

    try:
        r = requests.get(
            f"{SR_BASE}/api/pw/contents",
            params={
                "batch_id": batch_id,
                "subject_id": subject_id,
                "subject_slug": subject_slug,
                "topic_id": topic_id,
                "content_type": content_type,
                "skip": skip,
                "limit": limit,
            },
            headers=make_sr_headers(),
            timeout=20,
        )
        payload = safe_json_from_response(r) or {}
        rows = extract_rows(payload, ("items", "data", "contents", "list", "results"))
        has_more = bool(payload.get("has_more"))

        for idx, row in enumerate(rows):
            item_id = str(row.get("id") or row.get("_id") or f"item-{idx}")
            title = clean_txt(row.get("title") or row.get("topic") or row.get("name") or f"Lecture {idx + 1}")
            dur_sec = float(row.get("durationSec") or row.get("duration") or 0) if str(row.get("durationSec") or row.get("duration") or "0").replace(".", "", 1).isdigit() else 0.0
            dur_str = str(row.get("duration") or "") or sr_format_duration(dur_sec)
            date_str = str(row.get("date") or row.get("releaseDate") or "")[:10]

            vid_url = ""
            for cand in (row.get("videoUrl"), row.get("streamUrl"), row.get("url")):
                if isinstance(cand, str) and cand.strip().startswith("http"):
                    vid_url = unwrap_stream_url(cand.strip())
                    break

            pdfs = []
            raw_pdfs = row.get("pdfs") or []
            if isinstance(raw_pdfs, list):
                for p_idx, p in enumerate(raw_pdfs):
                    if isinstance(p, dict):
                        p_url = str(p.get("url") or p.get("pdfUrl") or "").strip()
                        if p_url:
                            pdfs.append({
                                "name": clean_txt(p.get("name") or p.get("title") or f"PDF {p_idx + 1}"),
                                "url": p_url,
                            })
                    elif isinstance(p, str) and p.startswith("http"):
                        pdfs.append({"name": f"PDF {p_idx + 1}", "url": p})

            has_video = bool(row.get("hasVideo")) or bool(vid_url) or content_type in ("LECTURES", "DPPVIDEOS")

            items_out.append({
                "id": item_id,
                "title": title,
                "poster": clean_image_url(str(row.get("poster") or row.get("thumbnail") or "")),
                "videoUrl": vid_url,
                "date": date_str,
                "duration": dur_str,
                "durationSec": dur_sec,
                "hasVideo": has_video,
                "pdfs": pdfs,
            })
    except Exception as exc:
        print("SR contents error:", exc)

    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "items": items_out,
        "has_more": has_more,
    })


@app.get("/api/pw/proxy-stream")
@app.get("/api/pw/stream/<media_id>")
def pw_proxy_stream(media_id=None):
    raw_url = (request.args.get("url") or "").strip()
    if raw_url:
        stream_url = unwrap_stream_url(raw_url)
    else:
        clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(media_id or ""))
        if not clean_id:
            return jsonify({"ok": False, "error": "Invalid stream URL or media_id"}), 400
        stream_url = f"{SR_BASE}/api/pw/stream/{clean_id}"

    if not stream_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Invalid stream URL"}), 400

    fwd_headers = make_sr_headers()
    if request.headers.get("Range"):
        fwd_headers["Range"] = request.headers.get("Range")

    try:
        upstream = requests.get(stream_url, headers=fwd_headers, stream=True, timeout=30)
        if not upstream.ok:
            return jsonify({"ok": False, "error": f"Stream status {upstream.status_code}"}), upstream.status_code

        ct = upstream.headers.get("Content-Type") or "video/mp4"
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
@app.get("/api/pw/pdf/<doc_id>")
def pw_proxy_pdf(doc_id=None):
    raw_url = (request.args.get("url") or "").strip()
    if raw_url:
        target_url = raw_url
    else:
        clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(doc_id or ""))
        if not clean_id:
            return jsonify({"ok": False, "error": "Invalid PDF URL or doc_id"}), 400
        target_url = f"{SR_BASE}/api/pw/pdf/{clean_id}"

    if not target_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Invalid PDF URL"}), 400

    try:
        upstream = requests.get(target_url, headers=make_sr_headers(), stream=True, timeout=25)
        if not upstream.ok:
            return jsonify({"ok": False, "error": f"PDF status {upstream.status_code}"}), upstream.status_code

        first_chunk = next(upstream.iter_content(chunk_size=1024), b"")
        sniff = first_chunk.lstrip().lower()
        ct_header = (upstream.headers.get("Content-Type") or "").lower()
        if b"<!doctype html" in sniff or b"<html" in sniff or "text/html" in ct_header:
            upstream.close()
            return jsonify({"ok": False, "error": "Is item ki direct PDF file upstream par available nahi hai."}), 404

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
