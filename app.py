import difflib
import hashlib
import json
import os
import re
from urllib.parse import quote, urlparse

from flask import Flask, Response, jsonify, request, send_from_directory
import requests

app = Flask(__name__, static_folder=".", static_url_path="")

BRAND_NAME = "LEARNIX WITH SK"
BRAND_TAGLINE = "Direct Learning • No Locks • Zero Shorteners"
DEFAULT_THOUGHT = (
    "Seekhne ki koi seema nahi — roz ek naya kadam, har din ek nayi udaan."
)

BASE_CDN = "https://s4-cdn.samfygros.com"
DEFAULT_BATCH_URL = "https://semfy-gros.github.io/batches/batcha.json"
DEFAULT_EXAMS_URL = (
    f"{BASE_CDN}/armani/student-engagement-core/private/v1/"
    "study-material/exams-with-categories"
)

STATE_FILE = os.environ.get("USER_STATE_FILE", "user_batches_state.json")

ALLOWED_PROXY_HOSTS = {
    "s4-cdn.samfygros.com",
    "semfy-gros.github.io",
    "static.pw.live",
    "d2bps9p1kiy4ka.cloudfront.net",
    "i.ibb.co",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
    ),
    "Referer": f"{BASE_CDN}/",
    "Accept": "application/json, text/plain, */*",
}


def build_batch_svg(title: str, batch_id: str) -> tuple[str, str]:
    """Generate a clean inline SVG and data URI logo using batch initials & name."""
    words = re.findall(r"[A-Za-z0-9]+", title)
    if len(words) >= 2:
        initials = (words[0][0] + words[1][0]).upper()
    elif words:
        initials = words[0][:2].upper()
    else:
        initials = "LS"

    digest = hashlib.md5(f"{batch_id}:{title}".encode("utf-8")).hexdigest()
    palettes = [
        ("#2563eb", "#7c3aed"),
        ("#0ea5e9", "#2563eb"),
        ("#4f46e5", "#db2777"),
        ("#059669", "#0284c7"),
        ("#d97706", "#dc2626"),
    ]
    c1, c2 = palettes[int(digest[:2], 16) % len(palettes)]
    grad_id = f"g_{digest[:8]}"

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" '
        f'width="64" height="64" role="img" aria-label="{title}">'
        f"<defs><linearGradient id=\"{grad_id}\" x1=\"0%\" y1=\"0%\" "
        f'x2="100%" y2="100%"><stop offset="0%" stop-color="{c1}"/>'
        f'<stop offset="100%" stop-color="{c2}"/></linearGradient></defs>'
        f'<rect width="64" height="64" rx="16" fill="url(#{grad_id})"/>'
        f'<circle cx="52" cy="12" r="8" fill="rgba(255,255,255,0.16)"/>'
        f'<text x="32" y="39" text-anchor="middle" fill="#ffffff" '
        f'font-family="system-ui,-apple-system,Segoe UI,Roboto,sans-serif" '
        f'font-size="22" font-weight="800" letter-spacing="1">{initials}</text>'
        f"</svg>"
    )
    data_uri = f"data:image/svg+xml;utf8,{quote(svg)}"
    return svg, data_uri


def load_user_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {
                    "my_batches": list(dict.fromkeys(data.get("my_batches", []))),
                    "favourite_batches": list(
                        dict.fromkeys(data.get("favourite_batches", []))
                    ),
                }
        except (OSError, json.JSONDecodeError):
            pass
    return {"my_batches": [], "favourite_batches": []}


def save_user_state(state: dict) -> None:
    clean = {
        "my_batches": list(dict.fromkeys(state.get("my_batches", []))),
        "favourite_batches": list(dict.fromkeys(state.get("favourite_batches", []))),
    }
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)


def extract_batch_list(raw_payload) -> list[dict]:
    if isinstance(raw_payload, list):
        items = raw_payload
    elif isinstance(raw_payload, dict):
        for key in ("batches", "data", "items", "results", "courses"):
            val = raw_payload.get(key)
            if isinstance(val, list):
                items = val
                break
            if isinstance(val, dict):
                for inner_key in ("batches", "data", "items", "results"):
                    if isinstance(val.get(inner_key), list):
                        items = val[inner_key]
                        break
                else:
                    continue
                break
        else:
            items = []
    else:
        items = []

    normalized = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        batch_id = str(
            item.get("id")
            or item.get("_id")
            or item.get("slug")
            or item.get("batchId")
            or f"batch-{idx}"
        )
        title = str(
            item.get("name")
            or item.get("title")
            or item.get("batchName")
            or item.get("course_name")
            or f"{BRAND_NAME} Batch {idx + 1}"
        ).strip()
        subtitle = str(
            item.get("target")
            or item.get("description")
            or item.get("subtitle")
            or ""
        ).strip()
        image = str(
            item.get("image")
            or item.get("thumbnail")
            or item.get("poster")
            or item.get("icon")
            or "https://i.ibb.co/5Xx3MwkC/IMG-20261208-173001-151.jpg"
        ).strip()

        combined_text = f"{title} {subtitle} {json.dumps(item, ensure_ascii=False)}"
        years = re.findall(r"\b(202[4-9]|2030)\b", combined_text)
        year = years[0] if years else ""

        svg_code, svg_data_uri = build_batch_svg(title, batch_id)

        normalized.append(
            {
                "id": batch_id,
                "title": title,
                "subtitle": subtitle,
                "image": image,
                "svg_logo": svg_code,
                "svg_logo_url": svg_data_uri,
                "platform": BRAND_NAME,
                "year": year,
                "raw": item,
            }
        )
    return normalized


def typo_score(query: str, batch: dict) -> float:
    q = query.strip().lower()
    if not q:
        return 1.0

    title = batch["title"].lower()
    sub = batch["subtitle"].lower()
    haystack = f"{title} {sub}".strip()

    if q in title:
        return 1.0
    if q in haystack:
        return 0.92

    q_tokens = re.findall(r"[a-z0-9]+", q)
    h_tokens = re.findall(r"[a-z0-9]+", haystack)
    if not q_tokens:
        return 0.0

    token_scores = []
    for qt in q_tokens:
        best = difflib.SequenceMatcher(None, qt, title).ratio()
        for ht in h_tokens:
            if ht.startswith(qt) or qt.startswith(ht):
                best = max(best, 0.85)
            ratio = difflib.SequenceMatcher(None, qt, ht).ratio()
            if ratio > best:
                best = ratio
        token_scores.append(best)

    avg_score = sum(token_scores) / len(token_scores)
    full_ratio = difflib.SequenceMatcher(None, q, haystack[: len(q) + 25]).ratio()
    return max(avg_score, full_ratio)


def fetch_all_batches(batch_url: str = DEFAULT_BATCH_URL) -> list[dict]:
    resp = requests.get(batch_url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    return extract_batch_list(resp.json())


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
        f"<!doctype html><html><head><meta charset='utf-8'><title>{BRAND_NAME}</title></head>"
        f"<body style='font-family:system-ui,sans-serif;padding:24px;max-width:680px;margin:auto'>"
        f"<h2>{BRAND_NAME}</h2>"
        f"<p><strong>Aaj ka Thought:</strong> {DEFAULT_THOUGHT}</p>"
        f"<p><code>index.html</code> abhi hold par hai. Jab aap <code>index.html</code> bhejenge, "
        f"yeh route seedha usse kholega — bina kisi registration ya shortener ke.</p>"
        f"</body></html>",
        200,
    )


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "brand": BRAND_NAME,
            "thought": DEFAULT_THOUGHT,
            "index_present": os.path.exists("index.html"),
        }
    )


@app.route("/api/brand-config")
def api_brand_config():
    return jsonify(
        {
            "ok": True,
            "brand_name": BRAND_NAME,
            "tagline": BRAND_TAGLINE,
            "thought": DEFAULT_THOUGHT,
            "registration_required": False,
            "shortener_enabled": False,
        }
    )


@app.route("/api/batches")
def api_batches():
    """
    Query params:
      - q: search string (supports typo tolerance across all batches)
      - year: '2026', '2025', or 'all' (default 'all')
      - tab: 'all', 'my', or 'fav' (default 'all')
      - offset: int (default 0)
      - limit: int (default 15)
    """
    q = request.args.get("q", "").strip()
    year = request.args.get("year", "all").strip().lower()
    tab = request.args.get("tab", "all").strip().lower()

    try:
        offset = max(0, int(request.args.get("offset", 0)))
        limit = max(1, min(100, int(request.args.get("limit", 15))))
    except ValueError:
        offset, limit = 0, 15

    batch_url = request.args.get("url", DEFAULT_BATCH_URL)
    parsed = urlparse(batch_url)
    if parsed.netloc not in ALLOWED_PROXY_HOSTS:
        return jsonify({"ok": False, "error": "Host not allowed"}), 400

    try:
        all_batches = fetch_all_batches(batch_url)
    except requests.RequestException as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502

    state = load_user_state()
    my_set = set(state["my_batches"])
    fav_set = set(state["favourite_batches"])

    filtered = []
    for b in all_batches:
        b_copy = {
            **b,
            "is_my_batch": b["id"] in my_set,
            "is_favourite": b["id"] in fav_set,
            "direct_open": True,
        }

        if tab == "my" and not b_copy["is_my_batch"]:
            continue
        if tab == "fav" and not b_copy["is_favourite"]:
            continue

        # Search ke dauran jab query (q) di gayi ho, tab sabhi years ke batches search honge
        if not q and year in ("2026", "2025"):
            if b["year"] != year:
                continue

        if q:
            score = typo_score(q, b)
            if score < 0.56:
                continue
            b_copy["_score"] = round(score, 3)

        filtered.append(b_copy)

    if q:
        filtered.sort(key=lambda x: x.get("_score", 0), reverse=True)

    total = len(filtered)
    sliced = filtered[offset : offset + limit]
    has_more = (offset + limit) < total

    return jsonify(
        {
            "ok": True,
            "brand": BRAND_NAME,
            "thought": DEFAULT_THOUGHT,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": has_more,
            "batches": sliced,
            "counts": {
                "all": len(all_batches),
                "2026": sum(1 for x in all_batches if x["year"] == "2026"),
                "2025": sum(1 for x in all_batches if x["year"] == "2025"),
                "my": len(my_set),
                "fav": len(fav_set),
            },
        }
    )


@app.route("/api/batch/<path:batch_id>")
def api_batch_detail(batch_id: str):
    """Direct batch detail/content payload without registration or shortener."""
    try:
        all_batches = fetch_all_batches()
    except requests.RequestException as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502

    for b in all_batches:
        if b["id"] == batch_id:
            state = load_user_state()
            return jsonify(
                {
                    "ok": True,
                    "brand": BRAND_NAME,
                    "batch": {
                        **b,
                        "is_my_batch": b["id"] in set(state["my_batches"]),
                        "is_favourite": b["id"] in set(state["favourite_batches"]),
                        "direct_access": True,
                    },
                }
            )
    return jsonify({"ok": False, "error": "Batch not found"}), 404


@app.route("/api/user-state", methods=["GET", "POST"])
def api_user_state():
    """
    POST payload:
      {
        "list": "my_batches" | "favourite_batches",
        "batch_id": "123",
        "action": "add" | "remove" | "toggle"
      }
    """
    state = load_user_state()
    if request.method == "GET":
        return jsonify({"ok": True, "brand": BRAND_NAME, **state})

    body = request.get_json(silent=True) or {}
    target_list = body.get("list")
    batch_id = str(body.get("batch_id", "")).strip()
    action = body.get("action", "toggle").strip().lower()

    if target_list not in ("my_batches", "favourite_batches") or not batch_id:
        return jsonify({"ok": False, "error": "Invalid list or batch_id"}), 400

    current = state[target_list]
    exists = batch_id in current

    if action == "add" or (action == "toggle" and not exists):
        if not exists:
            current.append(batch_id)
        active = True
    elif action == "remove" or (action == "toggle" and exists):
        current = [x for x in current if x != batch_id]
        active = False
    else:
        return jsonify({"ok": False, "error": "Invalid action"}), 400

    state[target_list] = current
    save_user_state(state)

    return jsonify(
        {
            "ok": True,
            "brand": BRAND_NAME,
            "list": target_list,
            "batch_id": batch_id,
            "active": active,
            **state,
        }
    )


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
