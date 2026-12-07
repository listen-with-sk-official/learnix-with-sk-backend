import re
from html import unescape
from urllib.parse import parse_qs, unquote, urljoin, urlparse
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

NEXT_TOPPER_BASE = "https://nt.studybeepro.site"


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


def clean_txt(val) -> str:
    s = re.sub(r"<[^>]+>", " ", str(val or ""))
    s = re.sub(r"study\s*bee", "Learnix With Sk", unescape(s), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip()


def sanitize_json_tree(obj):
    if isinstance(obj, str):
        return re.sub(r"study\s*bee", "Learnix With Sk", obj, flags=re.IGNORECASE)
    if isinstance(obj, list):
        return [sanitize_json_tree(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_json_tree(v) for k, v in obj.items()}
    return obj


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

    nested_keys = ("url", "video_url", "videoUrl", "stream_url", "streamUrl", "src", "file_link", "m3u8", "mpd")

    for _ in range(4):
        m = re.search(r"[?&](?:url|video_url|videoUrl|stream_url|streamUrl|src)=([^&]+)", current, flags=re.IGNORECASE)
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
        "brand": "Learnix With Sk",
        "platform": "next-topper",
        "status": "Backend running",
    })


@app.get("/api/batches")
@app.get("/api/batches/next-topper")
def get_batches():
    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    json_url = urljoin(root, "batches.json")

    try:
        r = requests.get(json_url, headers=make_headers(), timeout=12)
        r.raise_for_status()
        payload = r.json()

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
                "image": str(item.get("image") or item.get("thumbnail") or item.get("banner") or ""),
            })

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "next-topper",
            "count": len(batches),
            "batches": batches,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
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
            timeout=12,
        )
        if ov_resp.ok:
            overview_data = sanitize_json_tree(ov_resp.json())
        else:
            overview_data = {"error": f"HTTP {ov_resp.status_code}", "body": ov_resp.text[:300]}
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
                timeout=12,
            )
            if ct_resp.ok:
                parsed = sanitize_json_tree(ct_resp.json())
                items = parsed.get("data") if isinstance(parsed, dict) else []
                content_data = parsed
                if isinstance(items, list) and len(items) > 0:
                    break
        except Exception as e:
            content_data = {"error": str(e)}

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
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
            "brand": "Learnix With Sk",
            "error": "course_id and content_id are required",
        }), 400

    root = NEXT_TOPPER_BASE.rstrip("/") + "/"
    mj_url = urljoin(root, "mj.php")

    try:
        resp = requests.get(
            mj_url,
            params={"content_id": content_id, "course_id": course_id},
            headers=make_headers(course_id),
            timeout=12,
        )
        resp.raise_for_status()
        payload = sanitize_json_tree(resp.json())
        media_obj = payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else {}
        raw_url = str(media_obj.get("file_url") or "").strip()
        unwrapped_url = unwrap_stream_url(raw_url) or raw_url

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "next-topper",
            "course_id": course_id,
            "content_id": content_id,
            "stream_url": unwrapped_url,
            "media": payload,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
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

            est_total_bytes = 0
            try:
                head_r = requests.head(all_parts[0], headers=dl_headers, timeout=10)
                first_len = int(head_r.headers.get("Content-Length") or 0)
                if first_len > 0:
                    est_total_bytes = first_len * len(all_parts)
            except Exception:
                est_total_bytes = 0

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

            out_headers = {
                "Content-Disposition": f'attachment; filename="{safe_name}.ts"',
                "Cache-Control": "no-store",
            }
            if est_total_bytes > 0:
                out_headers["Content-Length"] = str(est_total_bytes)

            return Response(
                stream_with_context(generate_ts_stream()),
                mimetype="video/mp2t",
                headers=out_headers,
            )
        except Exception as exc:
            return jsonify({"ok": False, "error": f"HLS download failed: {exc}"}), 502

    try:
        upstream = requests.get(stream_url, headers=dl_headers, stream=True, timeout=25)
        upstream.raise_for_status()
        content_type = upstream.headers.get("Content-Type", "video/mp4")
        content_length = upstream.headers.get("Content-Length")

        resp_headers = {
            "Content-Disposition": f'attachment; filename="{safe_name}.mp4"',
            "Cache-Control": "no-store",
        }
        if content_length:
            resp_headers["Content-Length"] = content_length

        def generate_file():
            for chunk in upstream.iter_content(chunk_size=131072):
                if chunk:
                    yield chunk

        return Response(
            stream_with_context(generate_file()),
            mimetype=content_type,
            headers=resp_headers,
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Download failed: {exc}"}), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
