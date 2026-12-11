import os
from urllib.parse import urlparse
from flask import Flask, jsonify, request, send_from_directory, Response
import requests

app = Flask(__name__, static_folder=".", static_url_path="")

BASE_CDN = "https://s4-cdn.samfygros.com"
DEFAULT_BATCH_URL = "https://semfy-gros.github.io/batches/batcha.json"
DEFAULT_EXAMS_URL = (
    f"{BASE_CDN}/armani/student-engagement-core/private/v1/"
    "study-material/exams-with-categories"
)

ALLOWED_PROXY_HOSTS = {
    "s4-cdn.samfygros.com",
    "semfy-gros.github.io",
    "static.pw.live",
    "d2bps9p1kiy4ka.cloudfront.net",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
    ),
    "Referer": f"{BASE_CDN}/",
    "Accept": "application/json, text/plain, */*",
}


def forward_request(url: str, params: dict | None = None):
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
        content_type = resp.headers.get("Content-Type", "application/json")
        return Response(resp.content, status=resp.status_code, content_type=content_type)
    except requests.RequestException as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.route("/")
def home():
    if os.path.exists("index.html"):
        return send_from_directory(".", "index.html")
    return (
        "<h3>app.py is running</h3>"
        "<p>index.html abhi add nahi hui hai. Jab aap index.html doge, "
        "yeh route usse serve karega.</p>",
        200,
    )


@app.route("/health")
def health():
    return jsonify({"status": "ok", "index_present": os.path.exists("index.html")})


@app.route("/api/batch")
def get_batch():
    batch_url = request.args.get("url", DEFAULT_BATCH_URL)
    parsed = urlparse(batch_url)
    if parsed.netloc not in ALLOWED_PROXY_HOSTS:
        return jsonify({"ok": False, "error": "Host not allowed"}), 400
    params = {}
    if "v" in request.args:
        params["v"] = request.args["v"]
    return forward_request(batch_url, params=params)


@app.route("/api/exams")
def get_exams():
    params = {
        "page": request.args.get("page", "1"),
        "limit": request.args.get("limit", "100"),
    }
    return forward_request(DEFAULT_EXAMS_URL, params=params)


@app.route("/api/settings")
def get_settings():
    url = f"{BASE_CDN}/api/get_settings.php"
    params = {k: v for k, v in request.args.items()}
    return forward_request(url, params=params)


@app.route("/api/community/<action>")
def community_endpoint(action: str):
    if action == "settings":
        url = f"{BASE_CDN}/api/community_settings.php"
        params = {"action": request.args.get("action", "get")}
        return forward_request(url, params=params)
    if action == "unseen":
        url = f"{BASE_CDN}/api/channel-community.php"
        params = {"action": "unseen_count"}
        return forward_request(url, params=params)
    return jsonify({"ok": False, "error": "Unknown community action"}), 404


@app.route("/api/fetch")
def generic_fetch():
    target_url = request.args.get("url", "").strip()
    if not target_url:
        return jsonify({"ok": False, "error": "Missing url parameter"}), 400
    parsed = urlparse(target_url)
    if parsed.scheme not in ("http", "https") or parsed.netloc not in ALLOWED_PROXY_HOSTS:
        return jsonify({"ok": False, "error": "URL not allowed"}), 400
    return forward_request(target_url)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
