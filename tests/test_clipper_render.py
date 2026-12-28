from pathlib import Path

import pytest

from app.clipper import Candidate
from app.clipper_render import RenderError, build_ffmpeg_command


def candidate():
    return Candidate(12.5, 42.5, 4.2, "A useful clip", ("complete thought",))


def test_ffmpeg_command_is_argument_list_and_vertical():
    source = Path("source file.mp4")
    # The command builder validates a real local file; create a tiny fixture.
    source.write_bytes(b"fixture")
    output = Path("out file.mp4")
    command = build_ffmpeg_command(source, output, candidate())
    assert isinstance(command, list)
    assert "-ss" in command and "12.500" in command
    assert "-t" in command and "30.000" in command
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
