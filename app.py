import base64
import logging
import os
import random
import threading
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from gradio_client import Client, handle_file
from werkzeug.middleware.proxy_fix import ProxyFix

import db

load_dotenv()

# ---------------------------------------------------------------- settings
HF_TOKEN = os.getenv("HF_TOKEN")
MODEL_ID = "yisol/IDM-VTON"
MAX_MB = 8
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}
KEEP_SECONDS = 60 * 60            # safety net: remove stray upload files older than 1 hour
DEFAULT_SEED = 42
MAX_SEED = 2**31 - 1

# Rate limit per visitor. Examples: "5 per hour", "2 per minute;10 per day", "off"
RATE_LIMIT = os.getenv("TRYON_RATE_LIMIT", "5 per hour")
# How many try-ons may run at the same time. Keep this LOWER than gunicorn --threads.
MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "3"))

BASE = Path(__file__).parent
UPLOAD_DIR = BASE / "tmp" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR = BASE / "static" / "samples"

# ---------------------------------------------------------------- app
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = (MAX_MB * 2 + 1) * 1024 * 1024

# Behind a host like Render or Railway, every visitor looks like the same IP
# unless we trust the proxy header. Set TRUST_PROXY=1 on such hosts.
if os.getenv("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    storage_uri="memory://",        # works with ONE gunicorn worker (see README)
    enabled=RATE_LIMIT.strip().lower() != "off",
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("tryon")
if not HF_TOKEN:
    log.warning("HF_TOKEN is not set. Try-ons will probably fail. See .env.example")

db.init_db()

_slots = threading.BoundedSemaphore(MAX_CONCURRENT)
_client = None
_client_lock = threading.Lock()


class InputError(Exception):
    """The visitor sent something we cannot use. The message is safe to show them."""


# ---------------------------------------------------------------- model client
def get_client():
    """Connect to the model once. The lock stops two threads connecting at the same time."""
    global _client
    with _client_lock:
        if _client is None:
            log.info("Connecting to %s ...", MODEL_ID)
            _client = Client(MODEL_ID, token=HF_TOKEN)
        return _client


def reset_client():
    """Forget the connection so the next request makes a fresh one."""
    global _client
    with _client_lock:
        _client = None


# ---------------------------------------------------------------- helpers
def sniff_image(header: bytes):
    """Return (mime, extension) from the first bytes of a file, or None if it is not JPG/PNG/WEBP."""
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def save_upload(file_storage, label: str) -> Path:
    ext = Path(file_storage.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise InputError(f"{label}: use a JPG, PNG or WEBP image.")
    header = file_storage.stream.read(12)
    file_storage.stream.seek(0)
    if sniff_image(header) is None:
        raise InputError(f"{label}: this file is not a valid image.")
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    file_storage.save(path)
    if path.stat().st_size > MAX_MB * 1024 * 1024:
        path.unlink(missing_ok=True)
        raise InputError(f"{label}: image is bigger than {MAX_MB} MB.")
    return path


def cleanup_old_files():
    """Safety net. Normal requests delete their own files, this catches crashes."""
    cutoff = time.time() - KEEP_SECONDS
    for f in UPLOAD_DIR.iterdir():
        try:
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def parse_seed(raw) -> int:
    raw = (raw or "").strip().lower()
    if raw == "":
        return DEFAULT_SEED
    if raw == "random":
        return random.randint(0, MAX_SEED)
    try:
        seed = int(raw)
    except ValueError:
        raise InputError("Seed must be a whole number.")
    if not 0 <= seed <= MAX_SEED:
        raise InputError("Seed is out of range.")
    return seed


def classify_error(exc: Exception):
    """Turn a model error into (short_key_for_the_log, message_for_the_user)."""
    text = str(exc).lower()
    if "quota" in text or "gpu" in text:
        return "gpu_quota", "The free GPU limit is used up for now. Wait a few minutes and try again."
    if "timeout" in text or "timed out" in text:
        return "timeout", "The model took too long. Wait a minute and try again."
    if "queue" in text or "busy" in text or "limit" in text:
        return "busy", "The model server is busy. Wait a minute and try again."
    return "model_error", "The model could not finish this try-on. Try different photos or try again."


def sample_tops():
    """All sample photos in static/samples, with a nice label made from the file name."""
    words_fix = {"nevy": "navy", "huddie": "hoodie"}
    items = []
    for p in sorted(SAMPLES_DIR.glob("*")):
        if p.suffix.lower() not in ALLOWED_EXT:
            continue
        words = [words_fix.get(w, w) for w in p.stem.split("_")]
        items.append({"file": p.name, "label": " ".join(words).title()})
    return items


# ---------------------------------------------------------------- routes
@app.get("/")
def home():
    return render_template("index.html", samples=sample_tops(), rate_limit=RATE_LIMIT)


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(app.static_folder, "favicon.png", mimetype="image/png")


@app.get("/health")
def health():
    return jsonify(ok=True, token_configured=bool(HF_TOKEN))


@app.post("/api/tryon")
@limiter.limit(RATE_LIMIT, deduct_when=lambda resp: resp.status_code in (200, 502))
def tryon():
    started = time.monotonic()
    cleanup_old_files()

    human = request.files.get("human")
    garment = request.files.get("garment")
    description = (request.form.get("description") or "").strip()[:200] or "upper wear"
    has_description = bool((request.form.get("description") or "").strip())
    seed = None
    saved = []
    got_slot = False

    try:
        if request.form.get("consent") != "1":
            raise InputError("Please confirm that your photos may be sent to the AI service.")
        if not human or not garment:
            raise InputError("Upload your photo and the top first.")
        seed = parse_seed(request.form.get("seed"))

        saved.append(save_upload(human, "Your photo"))
        saved.append(save_upload(garment, "The top"))
        human_path, garment_path = saved

        # Only valid requests take a slot. If every slot is used, say so and stop.
        if not _slots.acquire(blocking=False):
            db.log_try("busy", "no_free_slot", time.monotonic() - started, seed, has_description)
            return jsonify(ok=False, error="All fitting rooms are busy right now. Wait a minute and try again."), 503
        got_slot = True

        result = get_client().predict(
            dict={"background": handle_file(str(human_path)), "layers": [], "composite": None},
            garm_img=handle_file(str(garment_path)),
            garment_des=description,
            is_checked=True,
            is_checked_crop=True,
            denoise_steps=30,
            seed=seed,
            api_name="/tryon",
        )

        # The model gives us a file path on OUR server. Read it, then delete it.
        output_path = Path(result[0] if isinstance(result, (tuple, list)) else result)
        try:
            data = output_path.read_bytes()
        finally:
            output_path.unlink(missing_ok=True)

        mime, ext = sniff_image(data[:12]) or ("image/png", "png")
        encoded = base64.b64encode(data).decode("utf-8")
        duration = time.monotonic() - started
        db.log_try("success", None, duration, seed, has_description)
        return jsonify(
            ok=True,
            image_data=f"data:{mime};base64,{encoded}",
            ext=ext,
            seed=seed,
            duration=round(duration, 1),
        )

    except InputError as exc:
        db.log_try("invalid", "input", time.monotonic() - started, seed, has_description)
        return jsonify(ok=False, error=str(exc)), 400
    except Exception as exc:
        log.exception("Try-on failed")
        reset_client()  # the connection may be broken, so the next request starts fresh
        key, message = classify_error(exc)
        db.log_try("error", key, time.monotonic() - started, seed, has_description)
        return jsonify(ok=False, error=message), 502
    finally:
        if got_slot:
            _slots.release()
        for path in saved:  # delete the uploaded photos right away
            path.unlink(missing_ok=True)


@app.errorhandler(413)
def too_large(_):
    db.log_try("invalid", "too_large")
    return jsonify(ok=False, error=f"Files are too large. Keep each image under {MAX_MB} MB."), 413


@app.errorhandler(429)
def rate_limited(_):
    db.log_try("rate_limited", "rate_limit")
    return jsonify(ok=False, error=f"Try-on limit reached ({RATE_LIMIT}). Please try again later."), 429


if __name__ == "__main__":
    # Debug mode shows secrets and lets visitors run code if the site is public.
    # It is OFF unless you ask for it:  set FLASK_DEBUG=1 in your .env on your own computer.
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=int(os.getenv("PORT", "5000")))
