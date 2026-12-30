"""Read the number plates in a recorded video.

Run: python read_plates.py bengaluru_road
It reads input/bengaluru_road.mp4 and saves output/bengaluru_road_plates.json,
with a photo of each vehicle in output/bengaluru_road_plates/.
"""
import json
import shutil
import sys
from pathlib import Path

import cv2

import anpr
import plates

HERE = Path(__file__).resolve().parent
CHECKS_A_SECOND = 4


def main():
    clip = sys.argv[1]
    video = cv2.VideoCapture(str(HERE / "input" / f"{clip}.mp4"))
    if not video.isOpened():
        raise SystemExit(f"Could not open input/{clip}.mp4")
    fps = video.get(cv2.CAP_PROP_FPS)
    total = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
    step = max(1, round(fps / CHECKS_A_SECOND))

    reader = anpr.load_reader()
    vehicles = anpr.Vehicles(width)
    found = []
    number = 0
    while True:
        ok, picture = video.read()
        if not ok:
            break
        if number % step == 0:
            found += vehicles.add(number / fps, anpr.read_plates(reader, picture), picture)
            print(f"{number + 1} of {total}", flush=True)
        number += 1
    found += vehicles.finish()
    found.sort(key=lambda vehicle: vehicle["first"])

    photos = plates.photo_file(clip, False, 0).parent
    shutil.rmtree(photos, ignore_errors=True)
    photos.mkdir(parents=True)
    for number, vehicle in enumerate(found):
        plates.photo_file(clip, False, number).write_bytes(vehicle["photo"])
        vehicle["photo"] = str(number)

    saved = plates.recorded_file(clip)
    unfinished = saved.with_suffix(".partial")
    unfinished.write_text(json.dumps({"fps": fps, "vehicles": found}))
    unfinished.rename(saved)


if __name__ == "__main__":
    main()
