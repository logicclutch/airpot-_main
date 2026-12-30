"""Checks for adding a camera. None of these need a real camera."""

import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parent.parent))
import videos


def test_a_camera_can_be_renamed(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text('{"gate": {"title": "Gate"}, "shop": {"title": "Shop"}}')
    monkeypatch.setattr(videos, "CONFIG", config)

    videos.rename_video("gate", "  Gate 4  ")
    assert videos.load_all()["gate"]["title"] == "Gate 4"  # the id stays "gate", only the name changes

    with pytest.raises(ValueError, match="already has that name"):
        videos.rename_video("gate", "shop")


def test_a_camera_can_be_put_in_a_zone(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text('{"gate": {"title": "Gate"}}')
    monkeypatch.setattr(videos, "CONFIG", config)

    videos.set_side("gate", "North")
    assert videos.load_all()["gate"]["side"] == "North"
    videos.set_side("gate", "")  # no zone again
    assert videos.load_all()["gate"]["side"] == ""

    with pytest.raises(ValueError, match="North, South, East or West"):
        videos.set_side("gate", "Up")


def test_a_new_camera_needs_a_known_zone():
    with pytest.raises(ValueError, match="North, South, East or West"):
        videos.add_video("Gate", "/Users/name/clip.mp4", "", [], seconds=0, detail="fast", side="Middle")


def test_no_camera_gets_the_id_that_means_every_camera():
    assert videos.make_id("All", {}) == "all_2"


def test_tells_cameras_and_files_apart():
    assert videos.is_rtsp("rtsp://192.168.1.64:554/stream")
    assert not videos.is_rtsp("/Users/name/Desktop/rtsp.mp4")


def test_recorded_camera_needs_a_recording_time():
    with pytest.raises(ValueError, match="between 1 and 300"):
        videos.add_video("Gate", "rtsp://192.168.1.64/stream", "", [], seconds=0, detail="fast")


def test_only_a_camera_can_be_live():
    with pytest.raises(ValueError, match="Only an RTSP camera"):
        videos.add_video("Gate", "/Users/name/clip.mp4", "", [], seconds=0, detail="fast", live_camera=True)


def test_password_never_reaches_the_message():
    message = "Error opening input file rtsp://admin:secret@192.168.1.64: 401 Unauthorized"
    assert videos.explain_rtsp_problem(message) == "The camera refused the user name or password."


def test_missing_file_is_refused():
    with pytest.raises(ValueError, match="No file found"):
        videos.check_file("/nowhere/clip.mp4")
