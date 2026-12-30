"""Find people in a clip and give each one an ID number.

Run: python track.py airport_concourse
It saves a video with the boxes drawn on it, and a file with every person's position.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
PERSON = 0  # the model's number for "person"

# Each ID gets one of these colours (blue, green, red)
COLOURS = [(80, 80, 255), (80, 220, 80), (255, 160, 60), (0, 210, 255), (255, 100, 220), (230, 230, 60)]


def video_writer(path, width, height, fps):
    """Start ffmpeg. We send it pictures one by one and it makes an MP4."""
    command = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path),
    ]
    return subprocess.Popen(command, stdin=subprocess.PIPE)


def find_people(model, image):
    """Return the people in one picture. persist=True keeps the same IDs from the last picture."""
    result = model.track(image, persist=True, tracker="ultralytics-tracker.yaml",
                         classes=[PERSON], imgsz=1280, device="cpu", verbose=False)[0]
    if result.boxes.id is None:
        return []

    ids = result.boxes.id.int().tolist()
    boxes = result.boxes.xyxy.tolist()
    return [{"id": person_id, "box": [round(v, 1) for v in box]} for person_id, box in zip(ids, boxes)]


def draw_person(image, person):
    left, top, right, bottom = [int(v) for v in person["box"]]
    colour = COLOURS[person["id"] % len(COLOURS)]
    cv2.rectangle(image, (left, top), (right, bottom), colour, 2)
    cv2.putText(image, str(person["id"]), (left, top - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python track.py airport_concourse")
    clip = sys.argv[1]

    video = cv2.VideoCapture(str(HERE / "input" / f"{clip}.mp4"))
    if not video.isOpened():
        raise SystemExit(f"Could not open input/{clip}.mp4")
    fps = video.get(cv2.CAP_PROP_FPS)
    width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))

    output = HERE / "output"
    output.mkdir(exist_ok=True)
    unfinished = output / f"{clip}_tracked.partial.mp4"
    writer = video_writer(unfinished, width, height, fps)
    model = YOLO(str(HERE / "models" / "yolo26m.pt"))
    frames = []

    while True:
        ok, image = video.read()
        if not ok:
            break

        people = find_people(model, image)
        frames.append(people)
        for person in people:
            draw_person(image, person)
        writer.stdin.write(image.tobytes())

        if len(frames) % 50 == 0:
            print(len(frames), "frames done", flush=True)

    writer.stdin.close()
    if writer.wait() != 0:
        raise SystemExit("ffmpeg could not save the video")
    unfinished.rename(output / f"{clip}_tracked.mp4")

    tracks = {"fps": fps, "width": width, "height": height, "frames": frames}
    (output / f"{clip}_tracks.json").write_text(json.dumps(tracks))
    print("Finished:", len(frames), "frames")


if __name__ == "__main__":
    main()
