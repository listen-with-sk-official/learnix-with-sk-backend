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
ST_BASE = "https://studytalk.online"

BRAND_NAME = "Learnix With Sk"
BRAND_REGEX = re.compile(
    r"(study\s*bee|study\s*ratna|studyratna\.cc|anmol\s*ratna|ratna\s*bhai|study\s*talk|arjuna\s*media)",
    flags=re.IGNORECASE,
)

PW_BATCH_CACHE = {"data": [], "ts": 0}
PW_DETAIL_CACHE = {}
PW_CACHE_TTL = 600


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


def make_st_headers():
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 15; Mobile) AppleWebKit/537.36 "
            "Chrome/130.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{ST_BASE}/",
        "Origin": ST_BASE,
    }
    env_cookie = os.environ.get("ST_COOKIE", "").strip()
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
        if parsed_ov is not None:
            overview_data = sanitize_text_only(parsed_ov)
        else:
            overview_data = {"error": f"Non-JSON overview ({ov_resp.status_code})"}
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

            ct_resp = requests.get(
                api_url,
                params=ct_params,
                headers=hdrs,
                timeout=15,
            )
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
        return jsonify({
            "ok": False,
            "brand": BRAND_NAME,
            "error": "course_id and content_id are required",
        }), 400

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
            return jsonify({
                "ok": False,
                "brand": BRAND_NAME,
                "error": "Upstream media endpoint returned non-JSON",
            }), 502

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
        return jsonify({
            "ok": False,
            "brand": BRAND_NAME,
            "error": str(exc),
        }), 502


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
# PW ROUTES (LEARNIX WITH SK - SERVER 1 STREAM + PDF PROXY)
# =========================================================

def st_slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "item"


def st_format_duration(seconds_val) -> str:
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


def st_classify_material(item: dict) -> str:
    mk = str(item.get("materialKind") or "").lower()
    if item.get("kind") == "video" or mk == "video":
        return "video"
    title = str(item.get("title") or "")
    if mk == "dpp" or re.search(r"\b(?:DPP|DHA)\b", title, re.IGNORECASE):
        return "dpp"
    if mk == "notes" or re.search(r"\bnotes?\b", title, re.IGNORECASE):
        return "notes"
    return "other"


def st_format_batch(b: dict) -> dict:
    bid = str(b.get("id") or b.get("_id") or "")
    title = clean_txt(b.get("title") or b.get("name") or "Untitled Batch")
    cls_match = re.search(r"\bClass\s*(\d{1,2}(?:th)?)\b", title, re.IGNORECASE)
    cls_label = f"Class {cls_match.group(1)}" if cls_match else clean_txt(b.get("class") or b.get("exam") or "")
    return {
        "id": bid,
        "name": title,
        "slug": st_slugify(title),
        "image": clean_image_url(b.get("image") or ""),
        "class": cls_label,
        "language": clean_txt(b.get("language") or "Hinglish"),
        "startDate": str(b.get("startDate") or "")[:10],
        "endDate": "",
        "price": "FREE",
        "onDemand": bool(b.get("onDemand")),
    }


def st_get_all_batches():
    now = time.time()
    if PW_BATCH_CACHE["data"] and (now - PW_BATCH_CACHE["ts"] < PW_CACHE_TTL):
        return PW_BATCH_CACHE["data"]

    seen = set()
    merged = []

    try:
        r_local = requests.get(f"{ST_BASE}/api/local-batches", headers=make_st_headers(), timeout=15)
        j_local = safe_json_from_response(r_local) or {}
        for b in j_local.get("batches") or []:
            if not isinstance(b, dict):
                continue
            bid = str(b.get("id") or "")
            if bid and bid not in seen:
                seen.add(bid)
                merged.append(st_format_batch(b))
    except Exception as exc:
        print("ST local-batches fetch error:", exc)

    page_num = 1
    max_pages = 35
    while page_num <= max_pages:
        try:
            r_cat = requests.get(
                f"{ST_BASE}/api/pwpro/batches",
                params={"q": "", "exam": "", "class": "", "page": page_num},
                headers=make_st_headers(),
                timeout=15,
            )
            j_cat = safe_json_from_response(r_cat) or {}
            rows = j_cat.get("data") or []
            if not rows:
                break
            for b in rows:
                if not isinstance(b, dict):
                    continue
                bid = str(b.get("id") or "")
                if bid and bid not in seen:
                    seen.add(bid)
                    merged.append(st_format_batch(b))
            total_pages = int(j_cat.get("pages") or 1)
            if page_num >= total_pages:
                break
            page_num += 1
        except Exception:
            break

    if merged:
        PW_BATCH_CACHE["data"] = merged
        PW_BATCH_CACHE["ts"] = now
    return merged or PW_BATCH_CACHE["data"] or []


def st_get_batch_catalog(batch_id: str) -> dict:
    now = time.time()
    cached = PW_DETAIL_CACHE.get(batch_id)
    if cached and (now - cached["ts"] < PW_CACHE_TTL):
        return cached["data"]

    batch_title = ""
    for b in st_get_all_batches():
        if b["id"] == str(batch_id):
            batch_title = b["name"]
            break

    subjects_map = {}

    try:
        r = requests.get(
            f"{ST_BASE}/api/local-batches/{batch_id}",
            headers=make_st_headers(),
            timeout=20,
        )
        raw = safe_json_from_response(r)
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            for idx, item in enumerate(raw["items"]):
                if not isinstance(item, dict):
                    continue
                subj_name = clean_txt(item.get("subject") or "Other")
                subj_slug = st_slugify(subj_name)
                chap_name = clean_txt(item.get("chapter") or "General")
                chap_id = str(item.get("chapterId") or st_slugify(chap_name))

                subj_bucket = subjects_map.setdefault(subj_slug, {
                    "id": subj_slug,
                    "name": subj_name,
                    "slug": subj_slug,
                    "chapters": {},
                })

                chap_bucket = subj_bucket["chapters"].setdefault(chap_id, {
                    "id": chap_id,
                    "name": chap_name,
                    "slug": st_slugify(chap_name),
                    "items": [],
                })

                mat_type = st_classify_material(item)
                item_id = str(item.get("id") or idx)
                try:
                    dur_sec = float(item.get("duration") or 0)
                except Exception:
                    dur_sec = 0.0

                chap_bucket["items"].append({
                    "id": item_id,
                    "title": clean_txt(item.get("title") or "Untitled"),
                    "kind": item.get("kind") or ("video" if mat_type == "video" else "pdf"),
                    "materialType": mat_type,
                    "number": int(item.get("number") or 0),
                    "poster": clean_image_url(item.get("thumbnail") or ""),
                    "date": str(item.get("releaseDate") or ""),
                    "duration": st_format_duration(dur_sec),
                    "durationSec": dur_sec,
                    "streamUrl": f"{ST_BASE}/arjuna-media/{item_id}" if mat_type == "video" else "",
                    "pdfUrl": f"{ST_BASE}/pdf/{item_id}" if mat_type != "video" else "",
                })
    except Exception as exc:
        print(f"ST batch {batch_id} detail error:", exc)

    if not subjects_map:
        try:
            r_sub = requests.get(
                f"{ST_BASE}/api/pwpro/batches/{batch_id}/subjects",
                headers=make_st_headers(),
                timeout=15,
            )
            j_sub = safe_json_from_response(r_sub) or {}
            batch_title = batch_title or clean_txt(j_sub.get("title") or "")
            for s in j_sub.get("data") or []:
                if not isinstance(s, dict):
                    continue
                sid = str(s.get("id") or st_slugify(s.get("title") or "subject"))
                sname = clean_txt(s.get("title") or "Subject")
                subjects_map[sid] = {
                    "id": sid,
                    "name": sname,
                    "slug": sid,
                    "chapters": {},
                }
        except Exception:
            pass

    catalog = {
        "batch_id": str(batch_id),
        "batch_name": batch_title,
        "subjects": subjects_map,
    }
    if subjects_map:
        PW_DETAIL_CACHE[batch_id] = {"data": catalog, "ts": now}
    return catalog


@app.get("/api/pw/batches")
def pw_list_batches():
    q = (request.args.get("q") or "").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    limit = min(50, max(1, int(request.args.get("limit", 20))))

    all_batches = st_get_all_batches()

    if q:
        filtered = [
            b for b in all_batches
            if q in " ".join([
                b.get("name", ""),
                b.get("slug", ""),
                b.get("class", ""),
                b.get("language", ""),
            ]).lower()
        ]
    else:
        filtered = list(all_batches)

    total = len(filtered)
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    page_items = filtered[start_idx:end_idx]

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
    catalog = st_get_batch_catalog(batch_id)
    subjects_out = []

    for subj in catalog["subjects"].values():
        chaps = list(subj["chapters"].values())
        lec_count = sum(
            1 for c in chaps for it in c["items"] if it["materialType"] == "video"
        )
        subjects_out.append({
            "id": subj["id"],
            "name": subj["name"],
            "slug": subj["slug"],
            "lectureCount": lec_count,
            "tagCount": len(chaps),
        })

    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "batch": {
            "id": str(batch_id),
            "name": catalog["batch_name"],
        },
        "subjects": subjects_out,
    })


@app.get("/api/pw/topics")
def pw_subject_topics():
    batch_id = request.args.get("batch_id", "")
    subject_slug = request.args.get("subject_slug", "")
    subject_id = request.args.get("subject_id", "")

    catalog = st_get_batch_catalog(batch_id)
    subj = (
        catalog["subjects"].get(subject_slug)
        or catalog["subjects"].get(subject_id)
    )
    if not subj:
        for s in catalog["subjects"].values():
            if s["slug"] == subject_slug or s["id"] == subject_id:
                subj = s
                break

    topics = []
    if subj:
        for ch in subj["chapters"].values():
            vids = sum(1 for it in ch["items"] if it["materialType"] == "video")
            notes = sum(1 for it in ch["items"] if it["materialType"] == "notes")
            dpps = sum(1 for it in ch["items"] if it["materialType"] in ("dpp", "other"))
            topics.append({
                "id": ch["id"],
                "name": ch["name"],
                "slug": ch["slug"],
                "videos": vids,
                "notes": notes,
                "dpps": dpps,
            })

    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "topics": topics,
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

    if not topic_id:
        return jsonify({
            "ok": True,
            "success": True,
            "brand": BRAND_NAME,
            "items": [],
            "has_more": False,
        })

    catalog = st_get_batch_catalog(batch_id)
    subj = (
        catalog["subjects"].get(subject_slug)
        or catalog["subjects"].get(subject_id)
    )
    if not subj:
        for s in catalog["subjects"].values():
            if s["slug"] == subject_slug or s["id"] == subject_id:
                subj = s
                break

    chapter = subj["chapters"].get(topic_id) if subj else None
    raw_items = chapter["items"] if chapter else []

    videos = [x for x in raw_items if x["materialType"] == "video"]
    notes = [x for x in raw_items if x["materialType"] == "notes"]
    dpps = [x for x in raw_items if x["materialType"] in ("dpp", "other")]

    pdfs_by_num = {}
    for doc in notes + dpps:
        num = doc.get("number") or 0
        if num > 0:
            pdfs_by_num.setdefault(num, []).append({
                "name": doc["title"],
                "url": doc["pdfUrl"],
            })

    items = []
    if content_type in ("LECTURES", "DPPVIDEOS"):
        videos_sorted = sorted(videos, key=lambda x: (x.get("number") or 9999, x.get("title", "")))
        for v in videos_sorted:
            attached = pdfs_by_num.get(v.get("number") or 0, [])
            items.append({
                "id": v["id"],
                "title": v["title"],
                "poster": v["poster"],
                "videoUrl": v["streamUrl"],
                "date": v["date"],
                "duration": v["duration"],
                "durationSec": v.get("durationSec", 0),
                "hasVideo": True,
                "pdfs": attached,
            })
    else:
        target_docs = notes if "NOTE" in content_type else (dpps if "DPP" in content_type else (notes + dpps))
        for doc in target_docs:
            items.append({
                "id": doc["id"],
                "title": doc["title"],
                "poster": "",
                "videoUrl": "",
                "date": doc["date"],
                "duration": "",
                "durationSec": 0,
                "hasVideo": False,
                "pdfs": [{"name": doc["title"], "url": doc["pdfUrl"]}],
            })

    sliced = items[skip:skip + limit]
    return jsonify({
        "ok": True,
        "success": True,
        "brand": BRAND_NAME,
        "items": sliced,
        "has_more": (skip + limit) < len(items),
    })


@app.get("/api/pw/stream/<media_id>")
def pw_proxy_stream(media_id):
    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(media_id or ""))
    if not clean_id:
        return jsonify({"ok": False, "error": "Invalid media_id"}), 400

    target_url = f"{ST_BASE}/arjuna-media/{clean_id}"
    fwd_headers = make_st_headers()
    if request.headers.get("Range"):
        fwd_headers["Range"] = request.headers.get("Range")

    try:
        upstream = requests.get(target_url, headers=fwd_headers, stream=True, timeout=30)
        if not upstream.ok:
            return jsonify({
                "ok": False,
                "error": f"Upstream stream status {upstream.status_code}"
            }), upstream.status_code

        content_type = upstream.headers.get("Content-Type") or "video/mp4"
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
            mimetype=content_type,
            headers=resp_headers,
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.get("/api/pw/pdf/<doc_id>")
def pw_proxy_pdf(doc_id):
    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(doc_id or ""))
    if not clean_id:
        return jsonify({"ok": False, "error": "Invalid doc_id"}), 400

    target_url = f"{ST_BASE}/pdf/{clean_id}"
    try:
        upstream = requests.get(target_url, headers=make_st_headers(), stream=True, timeout=25)
        if not upstream.ok:
            return jsonify({
                "ok": False,
                "error": f"Upstream PDF status {upstream.status_code}"
            }), upstream.status_code

        first_chunk = next(upstream.iter_content(chunk_size=1024), b"")
        sniff = first_chunk.lstrip().lower()
        ct_header = (upstream.headers.get("Content-Type") or "").lower()

        if b"<!doctype html" in sniff or b"<html" in sniff or "text/html" in ct_header:
            upstream.close()
            return jsonify({
                "ok": False,
                "error": "Is item ki direct PDF file upstream par available nahi hai."
            }), 404

        headers = {
            "Content-Disposition": f'inline; filename="lecture_{clean_id}.pdf"',
            "Cache-Control": "no-store",
        }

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
            headers=headers,
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
