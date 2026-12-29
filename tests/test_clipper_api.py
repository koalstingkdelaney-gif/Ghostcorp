from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import clipper_api


def owner_gate():
    return True


def pause_gate():
    return None


def setup_api(tmp_path, monkeypatch):
    source_root = tmp_path / "sources"
    output_root = tmp_path / "outputs"
    source_root.mkdir(mode=0o700)
    output_root.mkdir(mode=0o700)
    source = source_root / "authorized-source.mp4"
    source.write_bytes(b"synthetic media placeholder")
    app = FastAPI()
    app.include_router(clipper_api.build_clipper_router(
        owner_gate, pause_gate, source_root, output_root
    ))
    return TestClient(app), source_root, output_root, source


def test_plan_endpoint_returns_ranked_plans_and_srt(tmp_path):
    client, _, _, _ = setup_api(tmp_path, None)
    response = client.post("/api/clipper/plan", json={
        "title": "A useful lesson",
        "platforms": ["youtube_shorts", "tiktok"],
        "segments": [
            {"start": 0, "end": 12, "text": "Today I want to explain a surprising mistake."},
            {"start": 12, "end": 25, "text": "Why does it happen? Because the first step is wrong."},
            {"start": 25, "end": 40, "text": "We tested 3 approaches, but only one worked."},
        ],
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["captions_srt"].startswith("1\n00:00:00,000")
    assert payload["items"]
    assert payload["auto_publish"] is False
    assert payload["requires_human_review"] is True


def test_plan_endpoint_rejects_unsupported_platform(tmp_path):
    client, _, _, _ = setup_api(tmp_path, None)
    response = client.post("/api/clipper/plan", json={
        "title": "Clip", "platforms": ["unknown"],
        "segments": [{"start": 0, "end": 30, "text": "A complete useful thought."}],
    })
    assert response.status_code == 422


def test_render_endpoint_uses_only_configured_local_source_and_output(tmp_path, monkeypatch):
    client, _, output_root, source = setup_api(tmp_path, monkeypatch)
    monkeypatch.setattr(clipper_api, "probe_media", lambda _: {
        "duration_seconds": 90, "size_bytes": 1024,
        "streams": [{"codec_type": "video", "codec_name": "h264"}],
    })
    monkeypatch.setattr(clipper_api, "render_clip", lambda src, out, title, candidate: {
        "output_path": str(out / "lesson.mp4"), "size_bytes": 1234,
        "source_start": candidate.start, "source_end": candidate.end,
        "requires_human_review": True, "auto_publish": False,
    })
    response = client.post("/api/clipper/render", json={
        "source_name": source.name, "title": "lesson", "start": 10, "end": 40,
    })
    assert response.status_code == 200
    assert response.json()["source_name"] == source.name
    assert response.json()["auto_publish"] is False
    assert output_root.exists()


def test_render_endpoint_rejects_traversal_and_symlink_source(tmp_path):
    client, source_root, _, source = setup_api(tmp_path, None)
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"outside")
    (source_root / "linked.mp4").symlink_to(outside)
    base = {"title": "clip", "start": 0, "end": 20}
    traversal = client.post("/api/clipper/render", json={
        **base, "source_name": "../outside.mp4",
    })
    linked = client.post("/api/clipper/render", json={
        **base, "source_name": "linked.mp4",
    })
    assert traversal.status_code == 422
    assert linked.status_code == 422


def test_render_endpoint_rejects_clip_outside_source_duration(tmp_path, monkeypatch):
    client, _, _, source = setup_api(tmp_path, monkeypatch)
    monkeypatch.setattr(clipper_api, "probe_media", lambda _: {
        "duration_seconds": 15, "size_bytes": 1024, "streams": [{"codec_type": "video"}],
    })
    response = client.post("/api/clipper/render", json={
        "source_name": source.name, "title": "clip", "start": 0, "end": 20,
    })
    assert response.status_code == 422


def test_clipper_status_reports_missing_source_and_output_directories(tmp_path):
    app = FastAPI()
    app.include_router(clipper_api.build_clipper_router(
        owner_gate, pause_gate, tmp_path / "missing-sources", tmp_path / "missing-output"
    ))
    response = TestClient(app).get("/api/clipper/status")
    assert response.status_code == 200
    assert response.json()["source_directory"] == "NOT_CONFIGURED"
    assert response.json()["publishing"] == "DISABLED"



def test_owner_gate_is_enforced_for_clipper_routes(tmp_path):
    def deny_owner():
        raise HTTPException(403, "owner access required")

    source_root = tmp_path / "sources"
    output_root = tmp_path / "outputs"
    source_root.mkdir(mode=0o700)
    output_root.mkdir(mode=0o700)
    app = FastAPI()
    app.include_router(clipper_api.build_clipper_router(
        deny_owner, pause_gate, source_root, output_root
    ))
    response = TestClient(app).get("/api/clipper/status")
    assert response.status_code == 403


def test_global_pause_gate_blocks_clip_planning(tmp_path):
    def paused():
        raise HTTPException(503, "global pause is active")

    source_root = tmp_path / "sources"
    output_root = tmp_path / "outputs"
    source_root.mkdir(mode=0o700)
    output_root.mkdir(mode=0o700)
    app = FastAPI()
    app.include_router(clipper_api.build_clipper_router(
        owner_gate, paused, source_root, output_root
    ))
    response = TestClient(app).post("/api/clipper/plan", json={
        "title": "Clip", "platforms": ["youtube_shorts"],
        "segments": [{"start": 0, "end": 30, "text": "A complete useful thought."}],
    })
    assert response.status_code == 503
