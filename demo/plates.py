"""Where the number plates are kept, for recorded videos and live cameras.

A recorded video: output/<video>_plates.json, with a photo of each vehicle in output/<video>_plates/
A live camera: output/history/<camera>/plates/<day>.jsonl, one line per vehicle, photos next to it.

Each vehicle is {"plate", "sure", "first", "last", "path", "photo"}.
A recorded video's times are seconds from its start. A live camera's are clock times.
"""
import json
from datetime import datetime
from pathlib import Path

import history

OUTPUT = Path(__file__).resolve().parent / "output"


def recorded_file(video_id):
    return OUTPUT / f"{video_id}_plates.json"


def live_folder(video_id):
    return history.FOLDER / video_id / "plates"


def photo_file(video_id, live, photo):
    folder = live_folder(video_id) if live else OUTPUT / f"{video_id}_plates"
    return folder / f"{photo}.jpg"


def read_recorded(video_id):
    return json.loads(recorded_file(video_id).read_text())["vehicles"]


def read_live_day(video_id, day):
    path = live_folder(video_id) / f"{day}.jsonl"
    if not path.exists():
        return []
    with path.open() as file:
        return [json.loads(line) for line in file if line.endswith("\n")]  # skip a line still being written


def save_live(video_id, vehicle):
    """Keep one vehicle a live camera has finished seeing."""
    folder = live_folder(video_id)
    folder.mkdir(parents=True, exist_ok=True)
    photo = str(round(vehicle["first"] * 1000))
    (folder / f"{photo}.jpg").write_bytes(vehicle["photo"])

    day = datetime.fromtimestamp(vehicle["first"]).date().isoformat()
    with (folder / f"{day}.jsonl").open("a") as file:
        file.write(json.dumps({**vehicle, "photo": photo}) + "\n")
