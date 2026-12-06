import os
import re
from html import unescape
from urllib.parse import parse_qs, unquote, urljoin, urlparse
from flask import Flask, jsonify, request
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

PLATFORM_SOURCES = {
    "next-topper": "https://nt.studybeepro.site",
    "vidyagram": "https://studybeepro.site/vidyagram",
    "mission-jeet": "https://missionjeet.studybeepro.site",
    "sf": "https://sf.studybeepro.site",
    "studypanda-sf": "https://studypanda.live",
    "yes-officer": "https://studybeepro.site/yesoff",
    "bee-books": "https://books.studybeepro.site",
    "futurekul": "https://studybeepro.site/futurekul/",
    "master-sahab": "https://studybeepro.site/mastersahab",
    "unc-offline": "https://studybeepro.site/of-unc",
    "unc": "https://unc-bee.pages.dev/",
    "rwa": "https://studybeepro.site/rwax",
    "selection-bee": "https://selectionway.studybeepro.site",
    "vibrant": "https://studybeepro.site/vibrante",
    "pw": "https://physicswallah.studybeepro.in",
    "sachin-academy": "https://studybeepro.site/sachinacademy",
}

PW_EXTRACTED_BATCHES = [
    {
        "course_id": "6a5f6e0daefa796e272bc2ed",
        "title": "Vidyapeeth 14-YA601NA 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/5ac87f80-b72f-4864-bcee-54ad5661838f.PNG",
        "target": "Target for NEET 2027",
        "schedule": "Starts: 2026-08-02 • Ends: 2027-06-30",
    },
    {
        "course_id": "6a49e912d83490462d5564a5",
        "title": "Vidyapeeth 14-YA601MA 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/4cd6169f-7304-4a02-8775-fcd1ebc606ef.PNG",
        "target": "Target for NEET 2027",
        "schedule": "Starts: 2026-08-09 • Ends: 2027-06-30",
    },
    {
        "course_id": "698dab7b4ff4e993979698c0",
        "title": "Vidyapeeth 1B-AN201WA 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/2cd65bf4-d0cd-4003-9e5b-c69708240374.PNG",
        "target": "Target for NEET 2028",
        "schedule": "Starts: 2026-03-27 • Ends: 2028-06-30",
    },
    {
        "course_id": "6a071d17f84ddfb496a59f76",
        "title": "Udaan 2.0 2027 (Class 10th)",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "1999.2",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/721e3c3a-3d81-4ad4-ade3-2ca8d13888c2.png",
        "target": "For Class 10th CBSE Students",
        "schedule": "Starts: 2026-06-07 • Ends: 2027-03-31",
    },
    {
        "course_id": "68830b367cf3fbf646137f5e",
        "title": "Parakram 2.0 GATE 2026 Batch F (Hinglish) - Electronics",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "7200",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/f90be027-b136-41f7-9abb-f33dc78e50f5.png",
        "target": "For GATE Aspirants",
        "schedule": "Starts: 2025-08-19 • Ends: 2026-04-07",
    },
    {
        "course_id": "69f5d24b8fe8d417cc207bca",
        "title": "UPSSSC PET Foundation 2.0 Batch",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "499",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/e7f702aa-1532-4303-b944-43b13fc04934.png",
        "target": "UPSSSC PET Foundation 2.0",
        "schedule": "Starts: 2026-05-17 • Ends: 2027-03-31",
    },
    {
        "course_id": "6ab212a030ab0a409214c298",
        "title": "UP Practical 30 Class 10th Hindi Medium",
        "is_new": True,
        "lang": "Hindi",
        "mrp": "200",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/295bc65f-13a6-4360-9076-0d7080ba099d.png",
        "target": "For Class 10th",
        "schedule": "Starts: 2026-11-01 • Ends: 2027-03-31",
    },
    {
        "course_id": "6690bdbcd9637c00187bb139",
        "title": "BSC Nursing (UG 2025) 2nd year Batch",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "1599.2",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/ed8587e1-7b54-4968-9288-d4d58fe187df.png",
        "target": "Targeted Batch for BSC 2nd year Aspirants",
        "schedule": "Starts: 2024-09-19 • Ends: 2025-12-31",
    },
    {
        "course_id": "6a6c68706e6c82f15c99336e",
        "title": "Excel & SQL for Beginners (Free)",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/84ee1895-c455-40a3-bde9-8167102d04b1.png",
        "target": "Only counselling is free for this batch",
        "schedule": "Starts: 2026-10-22 • Ends: 2027-06-04",
    },
    {
        "course_id": "67a0646b69a8ef93f9104cfa",
        "title": "Bihar Para Medical PMM Course Group 2025 Batch",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "499.2",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/9220de0c-d31d-4214-a49f-4a6e18b3c85f.png",
        "target": "Bihar Para Medical PMM Course Group 2025 Batch",
        "schedule": "Starts: 2025-02-23 • Ends: 2025-12-31",
    },
    {
        "course_id": "67e910130a0670f206be7d19",
        "title": "Pathshala LN21EA 2025",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/0d7bcefb-f5df-4d06-a089-268abc57470d.png",
        "target": "Target for NEET 2026",
        "schedule": "Starts: 2025-04-13 • Ends: 2026-07-31",
    },
    {
        "course_id": "67ec1ad2c43fd6bbf02a36b2",
        "title": "Pathshala P50-LN21EA 2025",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/abcb5397-d5b2-4edd-ada0-9dc2f98c0114.png",
        "target": "Target for NEET 2026",
        "schedule": "Starts: 2025-04-13 • Ends: 2026-07-31",
    },
    {
        "course_id": "6a225f8d09a6281fe46e4839",
        "title": "Special Interaction Session (Lakshya MHTCET 2.0 2027)",
        "is_new": True,
        "lang": "Bilingual",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/b97b7631-42d3-44e8-8eb1-021e226a4dac.png",
        "target": "Targeted Batch for 12th MHT-CET Student",
        "schedule": "Starts: 2026-06-11 • Ends: 2027-05-31",
    },
    {
        "course_id": "67e66b665339f7847c214b2f",
        "title": "Spark 2026 (Class 6th)",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "4000.2",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/a42f3ecc-65d7-4fb8-ba65-3bdbaebae19a.png",
        "target": "Targeted Batch for Class 6th",
        "schedule": "Starts: 2025-06-22 • Ends: 2026-07-15",
    },
    {
        "course_id": "6956276c968e8d4b23448070",
        "title": "Spark 2027 (Class 6th) ICSE",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "4200",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/1a942e71-d46a-4811-907e-713223bf7172.png",
        "target": "Targeted Batch for Class 6th",
        "schedule": "Starts: 2026-04-19 • Ends: 2027-03-31",
    },
]

PW_COOKIE = os.getenv("PW_COOKIE", "").strip()
STUDYPANDA_TOKEN = os.getenv("STUDYPANDA_TOKEN", "").strip()
STUDYPANDA_USERID = os.getenv("STUDYPANDA_USERID", "").strip()


def make_headers(base_url: str, course_id: str = "", token: str = "", userid: str = ""):
    root = base_url.rstrip("/") + "/"
    ref = f"{root}content.html?course_id={course_id}" if course_id else root
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
            "Chrome/120.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": ref,
        "Origin": base_url.rstrip("/"),
    }
    if "physicswallah.studybeepro.in" in base_url and PW_COOKIE:
        headers["Cookie"] = PW_COOKIE
    if "studypanda.live" in base_url:
        headers["Referer"] = (
            f"{root}scienceandfun/content?id={course_id}"
            if course_id
            else f"{root}scienceandfun/batches"
        )
        eff_token = (token or STUDYPANDA_TOKEN).strip()
        eff_user = (userid or STUDYPANDA_USERID).strip()
        if eff_token:
            headers["Authorization"] = f"Bearer {eff_token}"
            headers["X-Session-Token"] = eff_token
        if eff_user:
            headers["X-User-Id"] = eff_user
    return headers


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


def extract_title_from_url(raw_url: str) -> str:
    decoded = safe_decode_str(raw_url)
    if not decoded:
        return ""
    m = re.search(r"[?&]title=([^&]+)", decoded, flags=re.IGNORECASE)
    if m and m.group(1):
        return safe_decode_str(m.group(1)).replace("+", " ").strip()
    return ""


def get_base_url(platform_key: str):
    return PLATFORM_SOURCES.get(platform_key)


def get_studypanda_creds(body: dict = None):
    body = body or {}
    token = (
        body.get("token")
        or request.args.get("token")
        or request.headers.get("X-Session-Token")
        or STUDYPANDA_TOKEN
        or ""
    ).strip()
    userid = (
        body.get("userid")
        or body.get("user_id")
        or request.args.get("userid")
        or request.args.get("user_id")
        or request.headers.get("X-User-Id")
        or STUDYPANDA_USERID
        or ""
    ).strip()
    return token, userid


def fetch_studypanda_sf_check_session(token: str = "", userid: str = ""):
    sp_base = PLATFORM_SOURCES["studypanda-sf"].rstrip("/")
    params = {"action": "check_session"}
    if token:
        params["token"] = token
    if userid:
        params["userid"] = userid
    resp = requests.get(
        f"{sp_base}/api/scienceandfun/login",
        params=params,
        headers=make_headers(sp_base, token=token, userid=userid),
        timeout=15,
    )
    resp.raise_for_status()
    return sanitize_json_tree(resp.json())


def fetch_studypanda_sf_active_batches(token: str = "", userid: str = ""):
    sp_base = PLATFORM_SOURCES["studypanda-sf"].rstrip("/")
    params = {"action": "active_batches"}
    if token:
        params["token"] = token
    if userid:
        params["userid"] = userid
    resp = requests.get(
        f"{sp_base}/api/scienceandfun/login",
        params=params,
        headers=make_headers(sp_base, token=token, userid=userid),
        timeout=15,
    )
    resp.raise_for_status()
    return sanitize_json_tree(resp.json())


def fetch_studypanda_sf_course(
    course_id: str,
    action: str = "folder",
    video_id: str = "",
    parent_id: str = "",
    start: str = "0",
    token: str = "",
    userid: str = "",
):
    sp_base = PLATFORM_SOURCES["studypanda-sf"].rstrip("/")
    params = {"action": action, "course_id": str(course_id)}
    if action == "folder":
        params["parent_id"] = str(parent_id if parent_id != "" else "-1")
        params["start"] = str(start if start != "" else "0")
    else:
        if parent_id != "":
            params["parent_id"] = str(parent_id)
    if video_id:
        params["video_id"] = str(video_id)
    if token:
        params["token"] = token
    if userid:
        params["userid"] = userid

    resp = requests.get(
        f"{sp_base}/api/scienceandfun/course",
        params=params,
        headers=make_headers(sp_base, course_id=str(course_id), token=token, userid=userid),
        timeout=15,
    )
    resp.raise_for_status()
    return sanitize_json_tree(resp.json())


def build_pw_asset_url(asset):
    if isinstance(asset, str):
        return asset.strip()
    if not isinstance(asset, dict):
        return ""
    base = (asset.get("baseUrl") or "").strip()
    key = (asset.get("key") or "").strip()
    if not base:
        return ""
    if not key:
        return base
    return f"{base.rstrip('/')}/{key.lstrip('/')}"


def fetch_sf_courses():
    sf_base = PLATFORM_SOURCES["sf"].rstrip("/")
    resp = requests.get(f"{sf_base}/api/courses", headers=make_headers(sf_base), timeout=15)
    resp.raise_for_status()
    return sanitize_json_tree(resp.json())


def fetch_sf_folder_contents(course_id: str, parent_id: str = "-1"):
    sf_base = PLATFORM_SOURCES["sf"].rstrip("/")
    resp = requests.post(
        f"{sf_base}/api/folder-contents",
        json={"course_id": str(course_id), "parent_id": str(parent_id)},
        headers=make_headers(sf_base, str(course_id)),
        timeout=15,
    )
    resp.raise_for_status()
    return sanitize_json_tree(resp.json())


def fetch_sf_video_details(course_id: str, video_id: str):
    sf_base = PLATFORM_SOURCES["sf"].rstrip("/")
    resp = requests.post(
        f"{sf_base}/api/video-details",
        json={"course_id": str(course_id), "video_id": str(video_id)},
        headers=make_headers(sf_base, str(course_id)),
        timeout=15,
    )
    resp.raise_for_status()
    return sanitize_json_tree(resp.json())


def fetch_pw_batches_live(search_query: str = "", page: str = "1"):
    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")
    headers = make_headers(pw_base)
    headers["Referer"] = f"{pw_base}/study/batches"

    if search_query:
        url = f"{pw_base}/api/searchBatch"
        params = {"name": search_query, "page": page}
    else:
        url = f"{pw_base}/api/AllBatches"
        params = {"page": page}

    resp = requests.get(url, params=params, headers=headers, timeout=15)
    resp.raise_for_status()
    payload = resp.json()

    raw_list = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(raw_list, list):
        raw_list = []

    out = []
    for idx, item in enumerate(raw_list):
        if not isinstance(item, dict):
            continue
        batch_id = str(
            item.get("batchId")
            or item.get("_id")
            or item.get("course_id")
            or ""
        ).strip()
        if not batch_id:
            continue

        title = clean_txt(
            item.get("batchName")
            or item.get("name")
            or item.get("title")
            or f"PW Batch {idx + 1}"
        )
        img = (
            str(item.get("batchImage") or item.get("image") or item.get("thumbnail") or "").strip()
            or build_pw_asset_url(item.get("previewImage"))
        )
        start_d = str(item.get("startDate") or "")[:10]
        end_d = str(item.get("endDate") or "")[:10]
        schedule = f"Starts: {start_d} • Ends: {end_d}" if (start_d or end_d) else ""

        out.append({
            "course_id": batch_id,
            "title": title,
            "is_new": bool(item.get("batchStatus", True)),
            "lang": clean_txt(item.get("language") or item.get("lang") or "Hinglish"),
            "mrp": str(item.get("batchPrice") if item.get("batchPrice") is not None else "0"),
            "price": str(item.get("BatchType") or "FREE"),
            "image": img,
            "target": clean_txt(item.get("byName") or ""),
            "schedule": schedule,
        })

    pagination = {
        "currentPage": payload.get("currentPage", int(page) if page.isdigit() else 1) if isinstance(payload, dict) else 1,
        "totalPages": payload.get("totalPages", 1) if isinstance(payload, dict) else 1,
        "totalItems": payload.get("totalItems", len(out)) if isinstance(payload, dict) else len(out),
    }
    return out, pagination


def fetch_pw_batch_detail(batch_id: str):
    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")
    url = f"{pw_base}/api/BatchInfo"
    headers = make_headers(pw_base)
    headers["Referer"] = f"{pw_base}/study/batches/{batch_id}"
    resp = requests.get(
        url,
        params={"BatchId": batch_id, "Type": "details"},
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def parse_pw_subjects(batch_detail_json: dict):
    data = batch_detail_json.get("data") if isinstance(batch_detail_json, dict) else {}
    raw_subjects = data.get("subjects") if isinstance(data, dict) else []
    subjects = []

    for subj in raw_subjects or []:
        if not isinstance(subj, dict):
            continue
        teachers = []
        for t in subj.get("teacherIds") or []:
            if not isinstance(t, dict):
                continue
            name = f"{t.get('firstName', '').strip()} {t.get('lastName', '').strip()}".strip()
            teachers.append({
                "id": t.get("_id"),
                "name": name,
                "subject": t.get("subject") or "",
                "qualification": t.get("qualification") or "",
                "image": build_pw_asset_url(t.get("imageId")),
            })

        subjects.append({
            "id": subj.get("_id"),
            "subject_id": subj.get("subjectId"),
            "slug": subj.get("slug"),
            "title": subj.get("subject") or "Subject",
            "lecture_count": subj.get("lectureCount", 0),
            "tag_count": subj.get("tagCount", 0),
            "display_order": subj.get("displayOrder", 0),
            "image": build_pw_asset_url(subj.get("imageId")),
            "syllabus_pdf": build_pw_asset_url(subj.get("fileId")),
            "teachers": teachers,
        })

    subjects.sort(key=lambda x: x.get("display_order", 0))
    return data if isinstance(data, dict) else {}, subjects


def fetch_pw_topic_content(
    batch_id: str,
    subject_slug: str,
    topic_id: str = "all",
    content_type: str = "videos",
    page: str = "1",
):
    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")
    url = f"{pw_base}/api/TopicInfo"
    headers = make_headers(pw_base)
    headers["Referer"] = (
        f"{pw_base}/study/batches/{batch_id}/subjects/{subject_slug}/subject-topics/{topic_id}"
    )
    resp = requests.get(
        url,
        params={
            "BatchId": batch_id,
            "SubjectId": subject_slug,
            "TopicId": topic_id,
            "ContentType": content_type,
            "page": page,
        },
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    payload = resp.json()
    raw_items = payload.get("data") if isinstance(payload, dict) else []
    lectures = []

    for item in raw_items or []:
        if not isinstance(item, dict):
            continue
        v_details = item.get("videoDetails") if isinstance(item.get("videoDetails"), dict) else {}
        tags = [t.get("name") for t in (item.get("tags") or []) if isinstance(t, dict) and t.get("name")]
        raw_stream = item.get("url") or v_details.get("videoUrl") or ""
        lectures.append({
            "child_id": item.get("_id"),
            "title": item.get("topic") or v_details.get("name") or "Lecture",
            "lecture_type": item.get("lectureType") or "",
            "status": item.get("status") or "",
            "date": item.get("date") or "",
            "duration": v_details.get("duration") or "",
            "thumbnail": v_details.get("image") or "",
            "stream_url": unwrap_stream_url(raw_stream) or raw_stream,
            "url_type": item.get("urlType") or "",
            "is_locked": bool(item.get("isLocked", False)),
            "has_attachment": bool(item.get("hasAttachment", False)),
            "tags": tags,
        })

    return lectures


def fetch_pw_schedule(batch_id: str, subject_slug: str, content_id: str):
    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")
    headers = make_headers(pw_base)
    headers["Referer"] = f"{pw_base}/watch?batchId={batch_id}&SubjectId={subject_slug}&ChildId={content_id}"
    resp = requests.get(
        f"{pw_base}/api/Schedule",
        params={
            "BatchId": batch_id,
            "SubjectId": subject_slug,
            "ContentId": content_id,
        },
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


@app.get("/")
def home():
    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "status": "Backend running",
        "routes": {
            "batches": "/api/batches/<platform_key>",
            "course": "/api/course/<platform_key>/<course_id>?tab_id=118&folder_id=0&page=1&limit=100",
            "media": "/api/media/<platform_key>?course_id=<id>&content_id=<id>",
            "sf_courses": "/api/sf/courses",
            "sf_folder_contents": "POST /api/sf/folder-contents",
            "sf_video_details": "POST /api/sf/video-details",
            "studypanda_sf_check_session": "/api/studypanda/sf/check-session?token=<jwt>&userid=<id>",
            "studypanda_sf_batches": "/api/studypanda/sf/batches",
            "studypanda_sf_course": "/api/studypanda/sf/course?course_id=<id>&parent_id=-1&action=folder",
            "studypanda_sf_video": "/api/studypanda/sf/video?url=<encoded_or_wrapped_url>",
            "pw_subjects": "/api/pw/subjects/<batch_id>",
            "pw_lectures": "/api/pw/lectures?batchId=<id>&subjectId=<slug>&topicId=all&contentType=videos&page=1",
            "pw_video_url": "/api/pw/video-url?batchId=<id>&subjectId=<slug>&childId=<id>&topicId=all",
            "pw_parse_watch": "/api/pw/parse-watch?url=<watch_url>",
            "test_instructions": "/api/test/<platform_key>/instructions?test_id=<id>&attempt_mode=practice",
            "test_data": "/api/test/<platform_key>/data?test_id=<id>&attempt_mode=practice",
            "test_submit": "POST /api/test/<platform_key>/submit",
            "test_result": "/api/test/<platform_key>/result?test_id=<id>",
            "test_solution": "/api/test/<platform_key>/solution?test_id=<id>",
        },
    })


@app.get("/api/studypanda/sf/check-session")
def studypanda_sf_check_session():
    token, userid = get_studypanda_creds()
    try:
        data = fetch_studypanda_sf_check_session(token=token, userid=userid)
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "studypanda-sf",
            "session": data,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "studypanda-sf",
            "error": str(exc),
        }), 502


@app.get("/api/studypanda/sf/batches")
def studypanda_sf_batches():
    token, userid = get_studypanda_creds()
    try:
        payload = fetch_studypanda_sf_active_batches(token=token, userid=userid)
        raw_list = (
            payload.get("data")
            if isinstance(payload, dict) and isinstance(payload.get("data"), list)
            else (payload.get("batches") if isinstance(payload, dict) and isinstance(payload.get("batches"), list) else [])
        )
        batches = []
        for idx, item in enumerate(raw_list):
            if not isinstance(item, dict):
                continue
            cid = str(item.get("course_id") or item.get("id") or item.get("batch_id") or idx)
            batches.append({
                "course_id": cid,
                "title": clean_txt(item.get("title") or item.get("course_name") or item.get("name") or f"S&F Batch {idx + 1}"),
                "is_new": True,
                "lang": clean_txt(item.get("lang") or item.get("language") or "Hinglish"),
                "mrp": str(item.get("mrp") or item.get("price") or "0"),
                "price": "FREE",
                "image": str(item.get("image") or item.get("cover_image") or item.get("thumbnail") or ""),
                "raw": item,
            })
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "studypanda-sf",
            "count": len(batches),
            "batches": batches,
            "raw": payload,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "studypanda-sf",
            "error": str(exc),
            "batches": [],
        }), 502


@app.get("/api/studypanda/sf/course")
def studypanda_sf_course():
    course_id = (request.args.get("course_id") or "").strip()
    video_id = (request.args.get("video_id") or "").strip()
    parent_id = (request.args.get("parent_id") or request.args.get("folder_id") or "").strip()
    start = (request.args.get("start") or "0").strip()
    action = (request.args.get("action") or ("video" if video_id else "folder")).strip()
    if not course_id:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "course_id is required"}), 400

    token, userid = get_studypanda_creds()
    try:
        payload = fetch_studypanda_sf_course(
            course_id=course_id,
            action=action,
            video_id=video_id,
            parent_id=parent_id,
            start=start,
            token=token,
            userid=userid,
        )
        raw_str = str(payload)
        url_matches = re.findall(r"https?://[^\s'\"<>]+", raw_str)
        unwrapped_urls = []
        for u in url_matches:
            dec = unwrap_stream_url(u)
            if dec and dec not in unwrapped_urls:
                unwrapped_urls.append(dec)

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "studypanda-sf",
            "course_id": course_id,
            "parent_id": parent_id,
            "video_id": video_id,
            "stream_urls": unwrapped_urls,
            "stream_url": unwrapped_urls[0] if unwrapped_urls else "",
            "data": payload,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "studypanda-sf",
            "error": str(exc),
        }), 502


@app.get("/api/studypanda/sf/video")
def studypanda_sf_video():
    raw_url = (request.args.get("url") or "").strip()
    if not raw_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "url parameter is required"}), 400

    unwrapped = unwrap_stream_url(raw_url)
    title = extract_title_from_url(raw_url)
    token, userid = get_studypanda_creds()

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": "studypanda-sf",
        "title": title,
        "original_url": raw_url,
        "stream_url": unwrapped,
        "proxy_endpoint": f"{PLATFORM_SOURCES['studypanda-sf'].rstrip('/')}/api/scienceandfun/video?url={unquote(raw_url)}",
        "has_token": bool(token),
        "has_userid": bool(userid),
    })


@app.get("/api/sf/courses")
def sf_courses():
    try:
        payload = fetch_sf_courses()
        raw_list = payload.get("data") if isinstance(payload, dict) else []
        if not isinstance(raw_list, list):
            raw_list = []

        batches = []
        for idx, item in enumerate(raw_list):
            if not isinstance(item, dict):
                continue
            cid = str(item.get("id") or item.get("course_id") or idx)
            batches.append({
                "course_id": cid,
                "id": cid,
                "title": clean_txt(item.get("course_name") or item.get("title") or f"SF Batch {idx + 1}"),
                "course_name": clean_txt(item.get("course_name") or item.get("title") or f"SF Batch {idx + 1}"),
                "is_new": True,
                "lang": "Hinglish",
                "mrp": str(item.get("price") or "0"),
                "price": "FREE",
                "image": str(item.get("cover_image") or ""),
                "cover_image": str(item.get("cover_image") or ""),
                "video_count": item.get("video_count", 0),
                "pdf_count": item.get("pdf_count", 0),
                "root_folder_id": str(item.get("root_folder_id") or "-1"),
                "raw": item,
            })

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "count": len(batches),
            "batches": batches,
            "data": raw_list,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "error": str(exc),
            "batches": [],
            "data": [],
        }), 502


@app.post("/api/sf/folder-contents")
def sf_folder_contents():
    body = request.get_json(silent=True) or {}
    course_id = str(body.get("course_id") or request.args.get("course_id") or "").strip()
    parent_id = str(body.get("parent_id") or request.args.get("parent_id") or "-1").strip()

    if not course_id:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "error": "course_id is required",
            "data": [],
        }), 400

    try:
        payload = fetch_sf_folder_contents(course_id=course_id, parent_id=parent_id)
        items = payload.get("data") if isinstance(payload, dict) else []
        if not isinstance(items, list):
            items = []

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "course_id": course_id,
            "parent_id": parent_id,
            "count": len(items),
            "data": items,
            "raw": payload,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "error": str(exc),
            "data": [],
        }), 502


@app.post("/api/sf/video-details")
def sf_video_details():
    body = request.get_json(silent=True) or {}
    course_id = str(body.get("course_id") or request.args.get("course_id") or "").strip()
    video_id = str(body.get("video_id") or request.args.get("video_id") or "").strip()

    if not course_id or not video_id:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "error": "course_id and video_id are required",
            "proxied_stream_url": "",
            "decrypted_stream_url": "",
            "decrypted_links": [],
        }), 400

    try:
        payload = fetch_sf_video_details(course_id=course_id, video_id=video_id)
        data_obj = payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else payload
        if not isinstance(data_obj, dict):
            data_obj = {}

        raw_candidate = str(
            payload.get("proxied_stream_url")
            or payload.get("decrypted_stream_url")
            or payload.get("stream_url")
            or payload.get("video_url")
            or payload.get("url")
            or data_obj.get("proxied_stream_url")
            or data_obj.get("decrypted_stream_url")
            or data_obj.get("stream_url")
            or data_obj.get("video_url")
            or data_obj.get("video_player_url")
            or data_obj.get("file_link")
            or data_obj.get("url")
            or ""
        ).strip()

        unwrapped = unwrap_stream_url(raw_candidate) or raw_candidate
        extracted_title = extract_title_from_url(raw_candidate)

        decrypted_links = (
            payload.get("decrypted_links")
            if isinstance(payload, dict) and isinstance(payload.get("decrypted_links"), list)
            else (data_obj.get("decrypted_links") if isinstance(data_obj.get("decrypted_links"), list) else [])
        )

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "course_id": course_id,
            "video_id": video_id,
            "title": extracted_title,
            "proxied_stream_url": unwrapped,
            "decrypted_stream_url": unwrapped,
            "stream_url": unwrapped,
            "decrypted_links": decrypted_links,
            "data": data_obj,
            "raw": payload,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "sf",
            "error": str(exc),
        }), 502


@app.get("/api/pw/parse-watch")
def parse_pw_watch():
    raw_input = (request.args.get("url") or "").strip()
    if not raw_input:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": "url query parameter is required",
        }), 400

    parsed = urlparse(raw_input)
    query_str = parsed.query if parsed.query else raw_input.lstrip("?")
    qs = parse_qs(query_str, keep_blank_values=True)

    def first_val(*keys):
        for k in keys:
            if k in qs and qs[k]:
                return unquote(qs[k][0]).strip()
        return ""

    batch_id = first_val("batchId", "batch_id", "courseId", "course_id")
    subject_id = first_val("SubjectId", "subjectId", "subject_id")
    child_id = first_val("ChildId", "childId", "child_id", "contentId", "content_id")
    stream_type = first_val("Type", "type")
    raw_vid_url = first_val("VideoUrl", "videoUrl", "video_url", "url")
    video_url = unwrap_stream_url(raw_vid_url) or raw_vid_url
    is_locked = first_val("isLocked", "is_locked").lower()
    topic_id = first_val("topicId", "topic_id")

    is_dash = video_url.lower().endswith(".mpd") or "master.mpd" in video_url.lower()

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": "pw",
        "batch_id": batch_id,
        "subject_id": subject_id,
        "child_id": child_id,
        "type": stream_type,
        "topic_id": topic_id,
        "is_locked": is_locked == "true",
        "video_url": video_url,
        "is_dash_mpd": is_dash,
    })


@app.get("/api/pw/subjects/<batch_id>")
def get_pw_subjects(batch_id):
    try:
        detail_json = fetch_pw_batch_detail(batch_id)
        batch_data, subjects = parse_pw_subjects(detail_json)
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "batch_id": batch_id,
            "batch_name": batch_data.get("batchName") or batch_data.get("name") or "",
            "language": batch_data.get("language") or "Hinglish",
            "count": len(subjects),
            "subjects": subjects,
        })
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 400
        msg = (
            "Is batch ka data abhi available nahi hai."
            if code == 400
            else "PW batch details abhi load nahi ho pa rahi hain."
        )
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "batch_id": batch_id,
            "error": msg,
            "subjects": [],
        }), 200
    except Exception:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "batch_id": batch_id,
            "error": "Is batch ka data abhi available nahi hai.",
            "subjects": [],
        }), 200


@app.get("/api/pw/lectures")
def get_pw_lectures():
    batch_id = (request.args.get("batchId") or request.args.get("batch_id") or "").strip()
    subject_slug = (request.args.get("subjectId") or request.args.get("subject_id") or "").strip()
    topic_id = (request.args.get("topicId") or request.args.get("topic_id") or "all").strip()
    content_type = (request.args.get("contentType") or request.args.get("content_type") or "videos").strip()
    page = (request.args.get("page") or "1").strip()

    if not batch_id or not subject_slug:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": "batchId and subjectId are required",
        }), 400

    try:
        lectures = fetch_pw_topic_content(
            batch_id=batch_id,
            subject_slug=subject_slug,
            topic_id=topic_id,
            content_type=content_type,
            page=page,
        )
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "batch_id": batch_id,
            "subject_id": subject_slug,
            "topic_id": topic_id,
            "content_type": content_type,
            "page": page,
            "count": len(lectures),
            "lectures": lectures,
        })
    except Exception:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "error": "Is subject ke lectures abhi available nahi hain.",
            "lectures": [],
        }), 200


@app.get("/api/pw/video-url")
def get_pw_video_url():
    batch_id = (request.args.get("batchId") or request.args.get("batch_id") or "").strip()
    subject_slug = (request.args.get("subjectId") or request.args.get("subject_id") or "").strip()
    child_id = (request.args.get("childId") or request.args.get("child_id") or "").strip()
    topic_id = (request.args.get("topicId") or request.args.get("topic_id") or "all").strip()
    video_id = (request.args.get("videoId") or request.args.get("video_id") or "").strip()
    raw_video_url = (request.args.get("videoUrl") or request.args.get("video_url") or "").strip()

    if not batch_id or not subject_slug or not child_id:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": "batchId, subjectId, and childId are required",
        }), 400

    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")

    if not raw_video_url or not video_id:
        try:
            sched = fetch_pw_schedule(batch_id, subject_slug, child_id)
            s_data = sched.get("data") if isinstance(sched, dict) and isinstance(sched.get("data"), dict) else sched
            if isinstance(s_data, dict):
                v_det = s_data.get("videoDetails") if isinstance(s_data.get("videoDetails"), dict) else {}
                if not video_id:
                    video_id = str(v_det.get("id") or v_det.get("_id") or s_data.get("videoId") or child_id).strip()
                if not raw_video_url:
                    raw_video_url = str(
                        v_det.get("videoUrl")
                        or s_data.get("videoUrl")
                        or s_data.get("url")
                        or ""
                    ).strip()
        except Exception:
            pass

    if not video_id:
        video_id = child_id

    watch_url = (
        f"{pw_base}/watch?batchId={batch_id}&SubjectId={subject_slug}"
        f"&ChildId={child_id}&Type=penpencilvdo&VideoUrl={raw_video_url}&isLocked=false&topicId={topic_id}"
    )

    try:
        headers = make_headers(pw_base)
        headers["Referer"] = watch_url
        params = {
            "batchId": batch_id,
            "subjectId": subject_slug,
            "childId": child_id,
            "videoId": video_id,
            "topicId": topic_id,
        }
        if raw_video_url:
            params["videoUrl"] = raw_video_url

        resp = requests.get(
            f"{pw_base}/api/get-video-url",
            params=params,
            headers=headers,
            timeout=15,
        )
        try:
            payload = resp.json()
        except ValueError:
            payload = {"success": False, "message": resp.text[:500]}

        msg = str(payload.get("message") or "") if isinstance(payload, dict) else ""
        if resp.status_code == 403 or "handshake" in msg.lower():
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": "pw",
                "requires_handshake": True,
                "message": msg or "Forbidden: Secure player handshake required.",
                "watch_url": watch_url,
                "upstream": payload,
            }), 403

        signed_url = ""
        if isinstance(payload, dict):
            d_obj = payload.get("data") if isinstance(payload.get("data"), dict) else {}
            signed_url = unwrap_stream_url(
                payload.get("url")
                or payload.get("videoUrl")
                or payload.get("stream_url")
                or d_obj.get("url")
                or d_obj.get("videoUrl")
                or d_obj.get("streamUrl")
                or ""
            )

        return jsonify({
            "ok": resp.ok,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "requires_handshake": False,
            "stream_url": signed_url,
            "watch_url": watch_url,
            "result": sanitize_json_tree(payload),
        }), resp.status_code
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "error": str(exc),
        }), 502


@app.get("/api/batches/<platform_key>")
def get_batches(platform_key):
    if platform_key == "studypanda-sf":
        token, userid = get_studypanda_creds()
        try:
            payload = fetch_studypanda_sf_active_batches(token=token, userid=userid)
            raw_list = (
                payload.get("data")
                if isinstance(payload, dict) and isinstance(payload.get("data"), list)
                else (payload.get("batches") if isinstance(payload, dict) and isinstance(payload.get("batches"), list) else [])
            )
            batches = []
            for idx, item in enumerate(raw_list):
                if not isinstance(item, dict):
                    continue
                cid = str(item.get("course_id") or item.get("id") or item.get("batch_id") or idx)
                batches.append({
                    "course_id": cid,
                    "title": clean_txt(item.get("title") or item.get("course_name") or item.get("name") or f"S&F Batch {idx + 1}"),
                    "is_new": True,
                    "lang": clean_txt(item.get("lang") or item.get("language") or "Hinglish"),
                    "mrp": str(item.get("mrp") or item.get("price") or "0"),
                    "price": "FREE",
                    "image": str(item.get("image") or item.get("cover_image") or item.get("thumbnail") or ""),
                    "raw": item,
                })
            return jsonify({
                "ok": True,
                "brand": "Learnix With Sk",
                "platform": "studypanda-sf",
                "count": len(batches),
                "batches": batches,
            })
        except Exception as exc:
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": "studypanda-sf",
                "error": str(exc),
                "batches": [],
            }), 502

    if platform_key == "sf":
        try:
            payload = fetch_sf_courses()
            raw_list = payload.get("data") if isinstance(payload, dict) else []
            if not isinstance(raw_list, list):
                raw_list = []

            batches = []
            for idx, item in enumerate(raw_list):
                if not isinstance(item, dict):
                    continue
                cid = str(item.get("id") or item.get("course_id") or idx)
                batches.append({
                    "course_id": cid,
                    "title": clean_txt(item.get("course_name") or item.get("title") or f"SF Batch {idx + 1}"),
                    "is_new": True,
                    "lang": "Hinglish",
                    "mrp": str(item.get("price") or "0"),
                    "price": "FREE",
                    "image": str(item.get("cover_image") or ""),
                    "raw": item,
                })

            return jsonify({
                "ok": True,
                "brand": "Learnix With Sk",
                "platform": "sf",
                "count": len(batches),
                "batches": batches,
            })
        except Exception as exc:
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": "sf",
                "error": str(exc),
                "batches": [],
            }), 502

    if platform_key == "pw":
        search_q = (request.args.get("search") or "").strip()
        page_q = (request.args.get("page") or "1").strip()
        debug_q = (request.args.get("debug") or "").strip() == "1"
        live_err = None

        try:
            live_batches, pagination = fetch_pw_batches_live(search_query=search_q, page=page_q)
            if live_batches:
                out = {
                    "ok": True,
                    "brand": "Learnix With Sk",
                    "platform": "pw",
                    "source": "live",
                    "count": len(live_batches),
                    "pagination": pagination,
                    "batches": live_batches,
                }
                if debug_q:
                    out["debug"] = {"live_count": len(live_batches), "error": None}
                return jsonify(out)
            live_err = "Live /api/AllBatches returned empty list"
        except Exception as exc:
            live_err = str(exc)

        fallback = PW_EXTRACTED_BATCHES
        if search_q:
            q_low = search_q.lower()
            fallback = [b for b in fallback if q_low in b.get("title", "").lower()]
        out = {
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "source": "extracted_fallback",
            "count": len(fallback),
            "pagination": {"currentPage": 1, "totalPages": 1, "totalItems": len(fallback)},
            "batches": fallback,
        }
        if debug_q:
            out["debug"] = {"live_count": 0, "error": live_err}
        return jsonify(out)

    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    json_url = urljoin(root, "batches.json")

    try:
        r = requests.get(json_url, headers=make_headers(base_url), timeout=12)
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
                "raw": sanitize_json_tree(item),
            })

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "count": len(batches),
            "batches": batches,
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "error": str(exc),
            "batches": [],
        }), 502


@app.get("/api/course/<platform_key>/<course_id>")
def get_course_detail(platform_key, course_id):
    if platform_key == "studypanda-sf":
        parent_id = str(request.args.get("parent_id") or request.args.get("folder_id") or "-1").strip()
        video_id = str(request.args.get("video_id") or "").strip()
        action = str(request.args.get("action") or ("video" if video_id else "folder")).strip()
        token, userid = get_studypanda_creds()
        try:
            course_payload = fetch_studypanda_sf_course(
                course_id=course_id,
                action=action,
                video_id=video_id,
                parent_id=parent_id,
                token=token,
                userid=userid,
            )
            items = []
            if isinstance(course_payload, dict):
                if isinstance(course_payload.get("data"), list):
                    items = course_payload.get("data")
                elif isinstance(course_payload.get("videos"), list):
                    items = course_payload.get("videos")
                elif isinstance(course_payload.get("lectures"), list):
                    items = course_payload.get("lectures")
            return jsonify({
                "ok": True,
                "brand": "Learnix With Sk",
                "platform": "studypanda-sf",
                "course_id": course_id,
                "parent_id": parent_id,
                "content": course_payload,
                "data": items,
            })
        except Exception as exc:
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": "studypanda-sf",
                "course_id": course_id,
                "error": str(exc),
                "data": [],
            }), 502

    if platform_key == "sf":
        parent_id = str(request.args.get("parent_id") or request.args.get("folder_id") or "-1").strip()
        try:
            folder_payload = fetch_sf_folder_contents(course_id=course_id, parent_id=parent_id)
            items = folder_payload.get("data") if isinstance(folder_payload, dict) else []
            if not isinstance(items, list):
                items = []

            return jsonify({
                "ok": True,
                "brand": "Learnix With Sk",
                "platform": "sf",
                "course_id": course_id,
                "parent_id": parent_id,
                "content": folder_payload,
                "data": items,
            })
        except Exception as exc:
            return jsonify({
                "ok": False,
                "brand": "Learnix With Sk",
                "platform": "sf",
                "course_id": course_id,
                "parent_id": parent_id,
                "error": str(exc),
                "data": [],
            }), 502

    if platform_key == "pw":
        matched = next((b for b in PW_EXTRACTED_BATCHES if b["course_id"] == course_id), None)
        title = matched["title"] if matched else "PW Batch"
        target = matched.get("target", "") if matched else ""
        schedule = matched.get("schedule", "") if matched else ""
        thumb = matched.get("image", "") if matched else ""
        desc_parts = [p for p in [target, schedule] if p]
        desc_html = "<br>".join(desc_parts) if desc_parts else "Batch overview loaded."

        subjects = []
        lectures = []
        note = "PW batch overview loaded."
        try:
            detail_json = fetch_pw_batch_detail(course_id)
            batch_data, subjects = parse_pw_subjects(detail_json)
            if batch_data.get("batchName") or batch_data.get("name"):
                title = batch_data.get("batchName") or batch_data.get("name")
            if batch_data.get("batchImage"):
                thumb = batch_data.get("batchImage")
            if subjects:
                first_slug = subjects[0].get("slug") or "physics-095174"
                lectures = fetch_pw_topic_content(
                    batch_id=course_id,
                    subject_slug=first_slug,
                    topic_id="all",
                    content_type="videos",
                    page="1",
                )
            note = "PW subjects and lectures fetched from BatchInfo & TopicInfo."
        except Exception:
            note = "Is batch ka data abhi available nahi hai."

        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "course_id": course_id,
            "subjects": subjects,
            "lectures": lectures,
            "overview": {
                "data": [
                    {
                        "data": [
                            {
                                "layout_type": "details",
                                "layout_data": [
                                    {
                                        "title": title,
                                        "thumbnail": thumb,
                                        "description": desc_html,
                                    }
                                ],
                            }
                        ]
                    }
                ]
            },
            "content": {"data": lectures},
            "note": note,
        })

    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    hdrs = make_headers(base_url, course_id)

    tab_id = request.args.get("tab_id", "118")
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
    except Exception as e:
        overview_data = {"error": str(e)}

    try:
        ct_params = {
            "action": "content",
            "course_id": course_id,
            "tab_id": tab_id,
            "folder_id": folder_id,
            "page": page,
            "limit": limit,
        }
        for k, v in request.args.items():
            if k not in ct_params:
                ct_params[k] = v

        ct_resp = requests.get(
            api_url,
            params=ct_params,
            headers=hdrs,
            timeout=12,
        )
        if ct_resp.ok:
            content_data = sanitize_json_tree(ct_resp.json())
    except Exception as e:
        content_data = {"error": str(e)}

    return jsonify({
        "ok": True,
        "brand": "Learnix With Sk",
        "platform": platform_key,
        "course_id": course_id,
        "params": {
            "tab_id": tab_id,
            "folder_id": folder_id,
            "page": page,
            "limit": limit,
        },
        "overview": overview_data,
        "content": content_data,
    })


@app.get("/api/media/<platform_key>")
def get_media_details(platform_key):
    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    course_id = request.args.get("course_id", "")
    content_id = request.args.get("content_id", "")
    if not course_id or not content_id:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": "course_id and content_id are required",
        }), 400

    root = base_url.rstrip("/") + "/"
    mj_url = urljoin(root, "mj.php")

    try:
        resp = requests.get(
            mj_url,
            params={"content_id": content_id, "course_id": course_id},
            headers=make_headers(base_url, course_id),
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
            "platform": platform_key,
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


@app.get("/api/test/<platform_key>/<action_name>")
def proxy_test_get(platform_key, action_name):
    allowed_actions = {
        "instructions": "test_instructions",
        "data": "test_data",
        "result": "test_result",
        "solution": "test_solution",
    }
    api_action = allowed_actions.get(action_name)
    if not api_action:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Invalid test action"}), 400

    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    course_id = request.args.get("course_id", "")

    params = {"action": api_action}
    for k, v in request.args.items():
        params[k] = v

    try:
        resp = requests.get(
            api_url,
            params=params,
            headers=make_headers(base_url, course_id),
            timeout=15,
        )
        resp.raise_for_status()
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "action": api_action,
            "result": sanitize_json_tree(resp.json()),
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": str(exc),
        }), 502


@app.post("/api/test/<platform_key>/submit")
def proxy_test_submit(platform_key):
    base_url = get_base_url(platform_key)
    if not base_url:
        return jsonify({"ok": False, "brand": "Learnix With Sk", "error": "Unknown platform"}), 404

    root = base_url.rstrip("/") + "/"
    api_url = urljoin(root, "api.php")
    body = request.get_json(silent=True) or {}
    course_id = str(body.get("course_id") or "")

    try:
        resp = requests.post(
            api_url,
            params={"action": "test_submit"},
            json=body,
            headers=make_headers(base_url, course_id),
            timeout=15,
        )
        resp.raise_for_status()
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "action": "test_submit",
            "result": sanitize_json_tree(resp.json()),
        })
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": str(exc),
        }), 502


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
