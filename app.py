import json
import os
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

app = Flask(__name__, static_folder=None)

HEADERS = {
    "x-platform": "next-toppers",
    "User-Agent": "Mozilla/5.0",
}

LIVE_BATCHES_URL = "https://learntopper.pages.dev/api/nt/batches.json"
LECTURES_API_URL = "https://nt.lrnt.ccwu.cc/api/course/lectures"
VIDEO_API_URL = "https://api.learn-topper.workers.dev/api/video/nt"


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


@app.route("/api/batches")
def api_batches():
    local_batches = read_local_json("batches.json")
    try:
        r = requests.get(LIVE_BATCHES_URL, headers=HEADERS, timeout=8)
        r.raise_for_status()
        live_data = r.json()
        return jsonify({"success": True, "live": live_data, "local": local_batches})
    except Exception as e:
        if local_batches is not None:
            return jsonify({"success": True, "live": None, "local": local_batches, "warning": str(e)})
        return jsonify({"success": False, "error": str(e)}), 502


@app.route("/api/bundle/<batch_id>")
def api_bundle(batch_id):
    safe_id = "".join(ch for ch in str(batch_id) if ch.isalnum() or ch in ("-", "_"))
    bundled = read_local_json(f"d/{safe_id}.json")
    if bundled is None:
        try:
            r = requests.get(f"https://runx.codexstudy.us.ci/nt/d/{safe_id}.json", headers=HEADERS, timeout=8)
            r.raise_for_status()
            bundled = r.json()
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 404
    return jsonify(bundled)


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
        return jsonify({"success": False, "error": str(e)}), 502


@app.route("/api/video")
def api_video():
    vdc_id = request.args.get("id", "").strip()
    if not vdc_id:
        return jsonify({"success": False, "error": "Missing id"}), 400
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
        return jsonify({"success": False, "error": str(e)}), 502


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
