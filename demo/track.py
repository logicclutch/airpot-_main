"""Find the people in a video and give each one an ID number.

Run: python track.py airport_concourse
It reads input/airport_concourse.mp4 and saves everyone's position
in output/airport_concourse_tracks.json. The dashboard runs this for new videos.
"""
import json
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
PERSON = 0  # the model's number for "person"


def find_people(model, image, picture_size):
    """Return the people in one picture. persist=True keeps the same IDs from the last picture."""
    result = model.track(image, persist=True, tracker="ultralytics-tracker.yaml",
                         classes=[PERSON], imgsz=picture_size, device="cpu", verbose=False)[0]
    if result.boxes.id is None:
        return []
    ids = result.boxes.id.int().tolist()
    boxes = result.boxes.xyxy.tolist()
    return [{"id": person_id, "box": [round(v, 1) for v in box]} for person_id, box in zip(ids, boxes)]


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python track.py airport_concourse [picture size]")
    clip = sys.argv[1]
    # A bigger picture size finds more people but takes longer.
    picture_size = int(sys.argv[2]) if len(sys.argv) == 3 else 1280

    video = cv2.VideoCapture(str(HERE / "input" / f"{clip}.mp4"))
    if not video.isOpened():
        raise SystemExit(f"Could not open input/{clip}.mp4")
    total = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    model = YOLO(str(HERE / "models" / "yolo26m.pt"))

    frames = []
    while True:
        ok, image = video.read()
        if not ok:
            break
        frames.append(find_people(model, image, picture_size))
        print(f"{len(frames)} of {total}", flush=True)

    tracks = {
        "fps": video.get(cv2.CAP_PROP_FPS),
        "width": int(video.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(video.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "frames": frames,
    }
    unfinished = HERE / "output" / f"{clip}_tracks.partial"
    unfinished.parent.mkdir(exist_ok=True)
    unfinished.write_text(json.dumps(tracks))
    unfinished.rename(HERE / "output" / f"{clip}_tracks.json")


if __name__ == "__main__":
    main()
