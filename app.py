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
        "course_id": "6a071d17f84ddfb496a59f76",
        "title": "Udaan 2.0 2027 (Class 10th)",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "1999",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/721e3c3a-3d81-4ad4-ade3-2ca8d13888c2.png",
        "target": "For Class 10th CBSE Students",
        "schedule": "Starts: 07 Jun 2026 • Ends: 31 Mar 2027",
    },
    {
        "course_id": "69cdf7920b1dda3ad04e6faa",
        "title": "Vidyapeeth 48-AJ201MA 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/e027cb72-02d4-4b8f-b6d4-e9428e54b92e.PNG",
        "target": "Target for JEE Mains/ Advance 2028",
        "schedule": "Starts: 13 Apr 2026 • Ends: 30 Jun 2028",
    },
    {
        "course_id": "pw-cs-sarv-june-2027-m2",
        "title": "CS Executive Sarv June 2027 Module 2",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "5000",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/31d4fdad-b2a2-49a2-9e8e-e7a6f184a5f8.png",
        "target": "Targeted Batch for Cs Executive Jun 2027/ Dec 2027 Aspirants",
        "schedule": "Starts: 12 Oct 2026 • Ends: 30 Jun 2027",
    },
    {
        "course_id": "pw-cs-sarv-infinity-june-2027-m2",
        "title": "CS Executive Sarv Infinity June 2027 Module 2",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "7500",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/9e497663-cc71-4767-b4c2-502dd0a3b86c.png",
        "target": "Targeted Batch for Cs Executive Jun 2027/ Dec 2027 Aspirants",
        "schedule": "Starts: 12 Oct 2026 • Ends: 30 Jun 2027",
    },
    {
        "course_id": "pw-cs-sarv-2-june-2027-m2",
        "title": "CS Executive Sarv 2.0 June 2027 Module 2",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "4500",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/901dcb95-7b84-4234-a9a5-6e7bd3167d7f.png",
        "target": "Targeted Batch for CS Executive June 27 Aspirants",
        "schedule": "Starts: 25 Nov 2026 • Ends: 30 Jun 2027",
    },
    {
        "course_id": "pw-vidyapeeth-13-ln203ma-2024",
        "title": "Vidyapeeth 13-LN203MA 2024",
        "is_new": True,
        "lang": "Bilingual",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/5610a3da-e563-4dbe-a6a3-b3b03a0ce2ad.png",
        "target": "Target for NEET 2025",
        "schedule": "Starts: 02 Apr 2024 • Ends: 31 Jul 2026",
    },
    {
        "course_id": "pw-vidyapeeth-44-an102ms-2027",
        "title": "Vidyapeeth 44-AN102MS 2027",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/cdd2fa32-7eea-49c2-a7d8-13da352c12d3.PNG",
        "target": "Target for NEET 2029",
        "schedule": "Starts: 30 Nov 2026 • Ends: 30 Jun 2029",
    },
    {
        "course_id": "pw-fundamentals-gen-ai",
        "title": "Fundamentals Of Gen AI",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/8cb36160-189f-4f65-b6aa-b50a29ae4232.png",
        "target": "Basics_ON_3_July_26",
        "schedule": "Starts: 03 Jul 2026 • Ends: 31 Dec 2026",
    },
    {
        "course_id": "pw-vidyapeeth-48-aj301na-2026",
        "title": "Vidyapeeth 48-AJ301NA 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/352f831b-a4bc-402a-b04b-62330993dc99.PNG",
        "target": "Target for JEE Mains/ Advance 2028",
        "schedule": "Starts: 11 May 2026 • Ends: 30 Jun 2028",
    },
    {
        "course_id": "pw-pathshala-an21md-2026",
        "title": "Pathshala AN21MD 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/64e42b63-1d53-469a-8cfd-cbd265c64982.png",
        "target": "Target for NEET 2028",
        "schedule": "Starts: 01 Jun 2026 • Ends: 30 Jun 2028",
    },
    {
        "course_id": "pw-vidyapeeth-20-ya601eh-2026-merged",
        "title": "Vidyapeeth 20-YA601EH 2026 (Merged)",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/6c797111-d7d6-4155-aa57-7e2268691371.PNG",
        "target": "Target for NEET 2027",
        "schedule": "Starts: 13 Jul 2026 • Ends: 30 Jun 2027",
    },
    {
        "course_id": "pw-vidyapeeth-20-ya602eh-2026",
        "title": "Vidyapeeth 20-YA602EH 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/ADMIN/c8f521f6-0451-49f9-8838-d1f5a388e1b9.PNG",
        "target": "Target for NEET 2027",
        "schedule": "Starts: 08 Jun 2026 • Ends: 30 Jun 2027",
    },
    {
        "course_id": "pw-vidyapeeth-91-aj201ea-2026",
        "title": "Vidyapeeth 91-AJ201EA 2026",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://static.pw.live/5eb393ee95fab7468a79d189/bae1419e-0016-484e-ba78-ed1ffebe8922.png",
        "target": "Target for JEE Mains/ Advance 2028",
        "schedule": "Starts: 21 Apr 2026 • Ends: 30 Jun 2028",
    },
    {
        "course_id": "pw-study-championship",
        "title": "PW STUDY CHAMPIONSHIP",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "0",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/d3df0305-b10b-4a1e-8e5b-8a293a606626.png",
        "target": "class 9th and class 10th",
        "schedule": "Starts: 16 Jul 2023 • Ends: 30 Sep 2023",
    },
    {
        "course_id": "pw-vidyapeeth-yn39eb-b",
        "title": "Vidyapeeth YN39EB(B)",
        "is_new": True,
        "lang": "Hinglish",
        "mrp": "3385",
        "price": "FREE",
        "image": "https://d2bps9p1kiy4ka.cloudfront.net/5eb393ee95fab7468a79d189/9b3eef5c-c15b-4c26-8222-259d186ebbbf.png",
        "target": "Batch Details",
        "schedule": "Starts: 16 Aug 2022 • Ends: 09 Jul 2023",
    },
]

PW_COOKIE = os.getenv("PW_COOKIE", "").strip()


def make_headers(base_url: str, course_id: str = ""):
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


def get_base_url(platform_key: str):
    return PLATFORM_SOURCES.get(platform_key)


def build_pw_asset_url(asset):
    if not isinstance(asset, dict):
        return ""
    base = (asset.get("baseUrl") or "").strip()
    key = (asset.get("key") or "").strip()
    if not base:
        return ""
    if not key:
        return base
    return f"{base.rstrip('/')}/{key.lstrip('/')}"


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


def fetch_pw_topic_content(batch_id: str, subject_slug: str, topic_id: str = "all", content_type: str = "videos", page: str = "1"):
    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")
    url = f"{pw_base}/api/TopicInfo"
    headers = make_headers(pw_base)
    headers["Referer"] = f"{pw_base}/study/batches/{batch_id}/subjects/{subject_slug}/subject-topics/{topic_id}"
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
        lectures.append({
            "child_id": item.get("_id"),
            "title": item.get("topic") or v_details.get("name") or "Lecture",
            "lecture_type": item.get("lectureType") or "",
            "status": item.get("status") or "",
            "date": item.get("date") or "",
            "duration": v_details.get("duration") or "",
            "thumbnail": v_details.get("image") or "",
            "stream_url": item.get("url") or v_details.get("videoUrl") or "",
            "url_type": item.get("urlType") or "",
            "is_locked": bool(item.get("isLocked", False)),
            "has_attachment": bool(item.get("hasAttachment", False)),
            "tags": tags,
        })

    return lectures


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
    video_url = first_val("VideoUrl", "videoUrl", "video_url", "url")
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
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "batch_id": batch_id,
            "error": str(exc),
            "subjects": [],
        }), 502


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
    except Exception as exc:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "error": str(exc),
            "lectures": [],
        }), 502


@app.get("/api/pw/video-url")
def get_pw_video_url():
    batch_id = (request.args.get("batchId") or request.args.get("batch_id") or "").strip()
    subject_slug = (request.args.get("subjectId") or request.args.get("subject_id") or "").strip()
    child_id = (request.args.get("childId") or request.args.get("child_id") or "").strip()
    topic_id = (request.args.get("topicId") or request.args.get("topic_id") or "all").strip()
    video_id = (request.args.get("videoId") or request.args.get("video_id") or "").strip()

    if not batch_id or not subject_slug or not child_id:
        return jsonify({
            "ok": False,
            "brand": "Learnix With Sk",
            "error": "batchId, subjectId, and childId are required",
        }), 400

    pw_base = PLATFORM_SOURCES["pw"].rstrip("/")
    watch_url = (
        f"{pw_base}/watch?batchId={batch_id}&SubjectId={subject_slug}"
        f"&ChildId={child_id}&Type=penpencilvdo&VideoUrl=&isLocked=false&topicId={topic_id}"
    )

    try:
        headers = make_headers(pw_base)
        headers["Referer"] = watch_url
        resp = requests.get(
            f"{pw_base}/api/get-video-url",
            params={
                "batchId": batch_id,
                "subjectId": subject_slug,
                "childId": child_id,
                "videoId": video_id,
                "topicId": topic_id,
            },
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

        return jsonify({
            "ok": resp.ok,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "requires_handshake": False,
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
    if platform_key == "pw":
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": "pw",
            "count": len(PW_EXTRACTED_BATCHES),
            "batches": PW_EXTRACTED_BATCHES,
        })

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
            note = "PW subjects and lectures fetched from BatchInfo & TopicInfo; /api/get-video-url requires player handshake."
        except Exception as exc:
            note = f"Fallback PW batch info shown ({exc})."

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
        return jsonify({
            "ok": True,
            "brand": "Learnix With Sk",
            "platform": platform_key,
            "course_id": course_id,
            "content_id": content_id,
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
