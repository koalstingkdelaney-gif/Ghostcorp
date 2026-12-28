from pathlib import Path

import pytest

from app.clipper import Candidate
from app import clipper_render
from app.clipper_render import RenderError, build_ffmpeg_command, verify_rendered_media


def candidate():
    return Candidate(12.5, 42.5, 4.2, "A useful clip", ("complete thought",))


def test_ffmpeg_command_is_argument_list_and_vertical(tmp_path):
    source = tmp_path / "source file.mp4"
    source.write_bytes(b"fixture")
    output = tmp_path / "out file.mp4"
    command = build_ffmpeg_command(source, output, candidate())
    assert isinstance(command, list)
    assert "-ss" in command and "12.500" in command
    assert "-t" in command and "30.000" in command
    assert "-n" in command
    assert "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" in command
    assert str(source.resolve()) in command
    assert not any("&&" in arg or ";" in arg for arg in command)


def test_rejects_missing_source_and_bad_output_extension(tmp_path):
    with pytest.raises(RenderError):
        build_ffmpeg_command(tmp_path / "missing.mp4", tmp_path / "out.mp4", candidate())
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    with pytest.raises(RenderError):
        build_ffmpeg_command(source, tmp_path / "out.mov", candidate())


def test_rejects_overlong_candidate(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    too_long = Candidate(0, 181, 1, "long", ())
    with pytest.raises(RenderError):
        build_ffmpeg_command(source, tmp_path / "out.mp4", too_long)


def test_rejects_non_finite_candidate_times(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    invalid = Candidate(float("nan"), 42.5, 1, "invalid", ())
    with pytest.raises(RenderError):
        build_ffmpeg_command(source, tmp_path / "out.mp4", invalid)


def test_verify_rendered_media_requires_vertical_h264_and_matching_duration(monkeypatch):
    monkeypatch.setattr(clipper_render, "probe_media", lambda _: {
        "duration_seconds": 30.2,
        "size_bytes": 1000,
        "streams": [{"codec_type": "video", "codec_name": "h264",
                     "width": 1080, "height": 1920}],
    })
    metadata = verify_rendered_media("render.mp4", 30)
    assert metadata["duration_seconds"] == 30.2


@pytest.mark.parametrize("streams,duration", [
    ([{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080}], 30),
    ([{"codec_type": "video", "codec_name": "hevc", "width": 1080, "height": 1920}], 30),
    ([{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920}], 34),
])
def test_verify_rendered_media_rejects_bad_output(monkeypatch, streams, duration):
    monkeypatch.setattr(clipper_render, "probe_media", lambda _: {
        "duration_seconds": duration, "size_bytes": 1000, "streams": streams,
    })
    with pytest.raises(RenderError):
        verify_rendered_media("render.mp4", 30)


def test_rejects_symlink_output_destination(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    outside = tmp_path / "outside.mp4"
    destination = tmp_path / "linked.mp4"
    try:
        destination.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable on this platform")
    with pytest.raises(RenderError):
        build_ffmpeg_command(source, destination, candidate())
