import os
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
import requests

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=None)

HEADERS = {
    "x-platform": "next-toppers",
    "User-Agent": "Mozilla/5.0",
}

LIVE_BATCHES_URL = "https://learntopper.pages.dev/api/nt/batches.json"
LECTURES_API_URL = "https://nt.lrnt.ccwu.cc/api/course/lectures"
VIDEO_API_URL = "https://api.learn-topper.workers.dev/api/video/nt"


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/batches")
def api_batches():
    try:
        r = requests.get(LIVE_BATCHES_URL, headers=HEADERS, timeout=8)
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/lectures")
def api_lectures():
    course_id = request.args.get("courseId", "55")
    topic_id = request.args.get("topicId", "0")
    try:
        r = requests.get(
            LECTURES_API_URL,
            params={"courseId": course_id, "topicId": topic_id},
            headers=HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/video")
def api_video():
    vdc_id = request.args.get("id", "").strip()
    if not vdc_id:
        return jsonify({"error": "Missing id"}), 400
    try:
        r = requests.get(
            VIDEO_API_URL,
            params={"id": vdc_id},
            headers=HEADERS,
            timeout=10,
        )
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"error": str(e)}), 502


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
