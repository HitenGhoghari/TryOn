"""
Tests that run WITHOUT the internet and WITHOUT a Hugging Face token.
The AI model is replaced by a fake one.

Run:  pytest
"""
import io
import os
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Settings must be set BEFORE app.py is imported.
os.environ["TRYON_RATE_LIMIT"] = "2 per hour"
os.environ["MAX_CONCURRENT"] = "1"

import db  # noqa: E402

import app as app_module  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


class FakeClient:
    """Pretends to be the Hugging Face model."""

    def __init__(self, tmp_path, fail_with=None):
        self.tmp_path = tmp_path
        self.fail_with = fail_with
        self.calls = []
        self.last_output = None

    def predict(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail_with:
            raise self.fail_with
        self.last_output = self.tmp_path / "model_output.png"
        self.last_output.write_bytes(PNG)
        return (str(self.last_output), "masked.png")


@pytest.fixture(autouse=True)
def clean_state(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    app_module.limiter.reset()
    app_module.reset_client()
    yield


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def post(client, **overrides):
    data = {
        "human": (io.BytesIO(JPG), "me.jpg"),
        "garment": (io.BytesIO(PNG), "top.png"),
        "description": "red shirt",
        "consent": "1",
    }
    data.update(overrides)
    data = {k: v for k, v in data.items() if v is not None}
    return client.post("/api/tryon", data=data, content_type="multipart/form-data")


def log_rows():
    with sqlite3.connect(db.DB_PATH) as conn:
        return conn.execute("SELECT status, error_type, seed FROM tryon_log").fetchall()


def test_success_deletes_files_and_logs(client, monkeypatch, tmp_path):
    fake = FakeClient(tmp_path)
    monkeypatch.setattr(app_module, "get_client", lambda: fake)
    res = post(client)
    body = res.get_json()
    assert res.status_code == 200 and body["ok"]
    assert body["image_data"].startswith("data:image/png;base64,")
    assert body["ext"] == "png" and body["seed"] == 42
    assert not fake.last_output.exists()                      # model output deleted
    assert list(app_module.UPLOAD_DIR.iterdir()) == []        # uploads deleted
    assert log_rows() == [("success", None, 42)]


def test_random_seed(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    seeds = {post(client, seed="random").get_json()["seed"] for _ in range(2)}
    assert all(0 <= s <= app_module.MAX_SEED for s in seeds)


def test_needs_consent(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    res = post(client, consent=None)
    assert res.status_code == 400 and "confirm" in res.get_json()["error"].lower()


def test_rejects_fake_image(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    res = post(client, human=(io.BytesIO(b"not an image at all"), "me.jpg"))
    assert res.status_code == 400 and "not a valid image" in res.get_json()["error"]
    assert list(app_module.UPLOAD_DIR.iterdir()) == []


def test_rejects_bad_seed(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    assert post(client, seed="abc").status_code == 400


def test_model_error_is_friendly_and_logged(client, monkeypatch, tmp_path):
    fake = FakeClient(tmp_path, fail_with=RuntimeError("ZeroGPU quota exceeded"))
    monkeypatch.setattr(app_module, "get_client", lambda: fake)
    res = post(client)
    assert res.status_code == 502 and "GPU limit" in res.get_json()["error"]
    assert log_rows()[0][:2] == ("error", "gpu_quota")
    assert list(app_module.UPLOAD_DIR.iterdir()) == []


def test_busy_when_no_free_slot(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    assert app_module._slots.acquire(blocking=False)          # use the only slot
    try:
        res = post(client)
    finally:
        app_module._slots.release()
    assert res.status_code == 503
    assert log_rows()[0][:2] == ("busy", "no_free_slot")
    assert list(app_module.UPLOAD_DIR.iterdir()) == []


def test_rate_limit(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    assert post(client).status_code == 200
    assert post(client).status_code == 200
    res = post(client)                                        # 3rd request, limit is 2
    assert res.status_code == 429 and "limit" in res.get_json()["error"].lower()
    assert any(r[0] == "rate_limited" for r in log_rows())


def test_invalid_uploads_do_not_use_the_limit(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "get_client", lambda: FakeClient(tmp_path))
    for _ in range(5):
        assert post(client, consent=None).status_code == 400
    assert post(client).status_code == 200


def test_pages(client):
    page = client.get("/")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert html.count('class="sample"') == len(app_module.sample_tops()) == 30
    assert "Hoodie" in html and "Navy" in html
    assert client.get("/health").get_json()["ok"] is True


def test_classify_error():
    f = app_module.classify_error
    assert f(Exception("GPU quota"))[0] == "gpu_quota"
    assert f(Exception("request timed out"))[0] == "timeout"
    assert f(Exception("queue is full"))[0] == "busy"
    assert f(Exception("something odd"))[0] == "model_error"
