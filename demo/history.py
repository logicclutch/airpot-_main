"""What live cameras saw, saved day by day so reports can look back.

Each live camera gets a folder: output/history/<camera>/
  2026-12-18.jsonl   one line for every checked picture: {"time": ..., "people": [...]}
  photo.jpg          a recent picture, to lay the heatmap over

The people are shaped like track.py's file, so the four measures work on them as they are.
"""
import json
from datetime import datetime
from pathlib import Path

import cv2

FOLDER = Path(__file__).resolve().parent / "output" / "history"


def save(video_id, seen, people):
    day = datetime.fromtimestamp(seen).date().isoformat()
    path = FOLDER / video_id / f"{day}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as file:
        file.write(json.dumps({"time": round(seen, 2), "people": people}) + "\n")


def save_photo(video_id, photo):
    cv2.imwrite(str(FOLDER / video_id / "photo.jpg"), photo)


def load_photo(video_id):
    return cv2.imread(str(FOLDER / video_id / "photo.jpg"))


def days(video_id):
    """The days with something saved, newest first, like "2026-12-18"."""
    return sorted((path.stem for path in (FOLDER / video_id).glob("*.jsonl")), reverse=True)


def read_day(video_id, day):
    """(time, people) for every saved picture of one day, oldest first."""
    with (FOLDER / video_id / f"{day}.jsonl").open() as file:
        for line in file:
            if not line.endswith("\n"):
                break  # the camera is still writing this line
            saved = json.loads(line)
            yield saved["time"], saved["people"]
