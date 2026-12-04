import io
import time

from neondrop.web.app import create_app


def test_index_lists_styles(tmp_path):
    client = create_app(tmp_path).test_client()
    html = client.get("/").get_data(as_text=True)
    assert "Neon Pulse" in html and "Smoke Club" in html


def test_rejects_bad_uploads(tmp_path):
    client = create_app(tmp_path).test_client()
    assert client.post("/api/render", data={}).status_code == 400
    bad = {"audio": (io.BytesIO(b"x"), "song.txt")}
    assert client.post("/api/render", data=bad, content_type="multipart/form-data").status_code == 400


def test_preview_job_completes(tmp_path, beat_wav):
    client = create_app(tmp_path).test_client()
    data = {"audio": (open(beat_wav, "rb"), "beat.wav"), "style": "shockwave",
            "colors": ["#ff0000", "#00ffff"], "preview": "1", "start": "0"}
    res = client.post("/api/render", data=data, content_type="multipart/form-data")
    job = res.get_json()["job"]
    for _ in range(120):
        status = client.get(f"/api/jobs/{job}").get_json()
        if status["status"] in ("done", "error"):
            break
        time.sleep(0.5)
    assert status["status"] == "done", status["message"]
    assert client.get(status["video"]).status_code == 200
