import json
import os
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

app = Flask(__name__, static_folder=None)

PW_BASE = "https://pw.delta-verse.xyz/api"
NT_BATCHES_URL = "https://learntopper.pages.dev/api/nt/batches.json"
NT_LECTURES_URL = "https://nt.lrnt.ccwu.cc/api/course/lectures"
NT_VIDEO_URL = "https://api.learn-topper.workers.dev/api/video/nt"

NT_HEADERS = {
    "x-platform": "next-toppers",
    "User-Agent": "Mozilla/5.0",
}


def pw_headers():
    h = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://pw.delta-verse.xyz/",
    }
    cookie_hdr = request.headers.get("X-PW-Cookie") or os.environ.get("PW_COOKIE", "").strip()
    if cookie_hdr:
        h["Cookie"] = cookie_hdr
    return h


def read_local_json(rel_path):
    p = DATA_DIR / rel_path
    if p.exists() and p.is_file():
        with p.open("r", encoding="utf-8") as f:
            return json.load(f)
    return None


@app.route("/")
def index():
    if (BASE_DIR / "index.html").exists():
        return send_from_directory(BASE_DIR, "index.html")
    return "index.html not found", 404


@app.route("/<path:filename>")
def static_files(filename):
    target = BASE_DIR / filename
    if target.exists() and target.is_file():
        return send_from_directory(BASE_DIR, filename)
    return jsonify({"error": "Not found"}), 404


def forward_get(url, params=None, headers=None):
    try:
        r = requests.get(url, params=params, headers=headers, timeout=12)
        ctype = r.headers.get("Content-Type", "")
        if "application/json" in ctype or r.text.lstrip().startswith(("{", "[")):
            return jsonify(r.json()), r.status_code
        return jsonify({"error": f"Non-JSON response (HTTP {r.status_code})", "raw": r.text[:300]}), 502
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/pw/all-batches")
def pw_all_batches():
    page = request.args.get("page", "1")
    return forward_get(f"{PW_BASE}/AllBatches", params={"page": page}, headers=pw_headers())


@app.route("/api/pw/subject-progress")
def pw_subject_progress():
    return forward_get(f"{PW_BASE}/subject-progress", params=request.args.to_dict(), headers=pw_headers())


@app.route("/api/pw/subject-info")
def pw_subject_info():
    return forward_get(f"{PW_BASE}/SubjectInfo", params=request.args.to_dict(), headers=pw_headers())


@app.route("/api/pw/topic-info")
def pw_topic_info():
    return forward_get(f"{PW_BASE}/TopicInfo", params=request.args.to_dict(), headers=pw_headers())


@app.route("/api/pw/get-video-url")
def pw_get_video_url():
    return forward_get(f"{PW_BASE}/get-video-url", params=request.args.to_dict(), headers=pw_headers())


@app.route("/api/pw/get-pdf")
def pw_get_pdf():
    return forward_get(f"{PW_BASE}/GetPdf", params=request.args.to_dict(), headers=pw_headers())


@app.route("/api/nt/batches")
def nt_batches():
    local = read_local_json("batches.json")
    try:
        r = requests.get(NT_BATCHES_URL, headers=NT_HEADERS, timeout=10)
        r.raise_for_status()
        return jsonify({"live": r.json(), "local": local})
    except Exception as e:
        if local is not None:
            return jsonify({"live": None, "local": local, "warning": str(e)})
        return jsonify({"error": str(e)}), 502


@app.route("/api/nt/lectures")
def nt_lectures():
    return forward_get(NT_LECTURES_URL, params=request.args.to_dict(), headers=NT_HEADERS)


@app.route("/api/nt/video")
def nt_video():
    return forward_get(NT_VIDEO_URL, params=request.args.to_dict(), headers=NT_HEADERS)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
