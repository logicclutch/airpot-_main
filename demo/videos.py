"""The list of videos and their settings, plus the work of preparing a new video.

Everything is kept in config.json. New videos wait in line and are prepared one at a time.
A live camera is "prepared" by connecting to it, and then it keeps running (see live.py).
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2

import live
import plates

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
FILE_TYPES = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm"}
RTSP_OPTIONS = ["-rtsp_transport", "tcp", "-timeout", "10000000"]  # give up after 10 silent seconds
RTSP_FPS = 15           # pictures a second to record from a camera
RTSP_LONGEST = 300      # seconds
PICTURE_SIZES = {"best": 1280, "fast": 640}

lock = threading.Lock()   # stops two changes to config.json at the same time
waiting = queue.Queue()   # videos that still need preparing
progress = {}             # video id -> what is happening to it now
trackers = {}             # video id -> its running track.py


# ---------- config.json ----------

def load_all():
    return json.loads(CONFIG.read_text())


def save_all(videos):
    unfinished = CONFIG.with_suffix(".partial")
    unfinished.write_text(json.dumps(videos, indent=2))
    unfinished.chmod(0o600)  # camera passwords are in here, so only this Mac user may read it
    unfinished.rename(CONFIG)


def change(video_id, changes):
    with lock:
        videos = load_all()
        videos[video_id].update(changes)
        save_all(videos)


def video_file(video_id):
    return HERE / "input" / f"{video_id}.mp4"


def tracks_file(video_id):
    return HERE / "output" / f"{video_id}_tracks.json"


def is_ready(video_id):
    if video_id in progress:
        return False
    if video_id in live.cameras:
        return live.cameras[video_id].photo is not None
    return tracks_file(video_id).exists()


# ---------- RTSP cameras ----------

# An RTSP address can hold the camera's password, so never print it or put it in a message.

def is_rtsp(source):
    return source.startswith(("rtsp://", "rtsps://"))


def explain_rtsp_problem(ffmpeg_message):
    if "401" in ffmpeg_message or "403" in ffmpeg_message:
        return "The camera refused the user name or password."
    if "404" in ffmpeg_message:
        return "The camera answered, but the last part of the address is wrong."
    return "Could not reach the camera. Check the address and the network."


def run_rtsp(command, seconds):
    """Run an ffmpeg or ffprobe command on a camera. Raises ValueError if it does not work."""
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        raise ValueError("The camera took too long to answer.") from None
    if result.returncode != 0:
        raise ValueError(explain_rtsp_problem(result.stderr))
    return result.stdout


def check_rtsp(address):
    found = run_rtsp(["ffprobe", "-v", "error", *RTSP_OPTIONS, "-select_streams", "v",
                      "-show_entries", "stream=codec_type", "-of", "csv=p=0", "-i", address], seconds=25)
    if "video" not in found:
        raise ValueError("The camera answered, but it sent no video.")


# ---------- Add and remove ----------

def make_id(title, videos):
    """"Food Court" becomes "food_court", or "food_court_2" if that is taken."""
    name = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "video"
    video_id = name
    number = 2
    # "all" is taken: on the Reports page it means every camera
    while video_id == "all" or video_id in videos or video_file(video_id).exists() or tracks_file(video_id).exists():
        video_id = f"{name}_{number}"
        number += 1
    return video_id


def rename_video(video_id, title):
    """Changes the name shown on every page. The id and the files on disk stay as they are."""
    title = title.strip()
    if not title:
        raise ValueError("Type a name for the camera.")
    with lock:
        videos = load_all()
        if any(info["title"].lower() == title.lower() for other, info in videos.items() if other != video_id):
            raise ValueError("Another camera already has that name.")
        videos[video_id]["title"] = title
        save_all(videos)


# ---------- Zones of the airport ----------
# Each camera can be in one part of the airport. "" means no zone yet; such a camera
# is only shown when every zone is chosen. The code calls it a side, because "zone"
# already means an area drawn on the picture.

SIDES = ["North", "South", "East", "West"]


def check_side(side):
    if side not in ["", *SIDES]:
        raise ValueError("Choose North, South, East or West for the zone.")


def set_side(video_id, side):
    check_side(side)
    change(video_id, {"side": side})


def check_file(path):
    """Return the full path of a video file. Raises ValueError if the file is no good."""
    source = Path(path.strip("'\"")).expanduser()
    if source.suffix.lower() not in FILE_TYPES:
        raise ValueError("That is not a video file. Use MP4, MOV, AVI, MKV, M4V or WEBM.")
    if not source.is_file():
        raise ValueError(f"No file found at {source}")
    if not cv2.VideoCapture(str(source)).read()[0]:
        raise ValueError("The file is there, but it could not be opened as a video.")
    return str(source)


def add_video(title, path, note, features, seconds, detail, live_camera=False, side=""):
    """Check the file or camera and put it in line. Raises ValueError if it does not work."""
    check_side(side)
    source = path.strip()
    if is_rtsp(source):
        if not live_camera and not 1 <= seconds <= RTSP_LONGEST:
            raise ValueError(f"For an RTSP camera, record between 1 and {RTSP_LONGEST} seconds.")
        check_rtsp(source)
    elif live_camera:
        raise ValueError("Only an RTSP camera can be live.")
    else:
        source = check_file(source)

    with lock:
        videos = load_all()
        video_id = make_id(title, videos)
        videos[video_id] = {
            "title": title, "note": note, "features": features,
            "source": source, "seconds": seconds, "detail": detail, "live": live_camera, "side": side,
            "added": time.time(),  # recorded videos are reported on this day
        }
        save_all(videos)
    wait_in_line(video_id)
    return video_id


def remove_video(video_id):
    """Take a video off the list. Its files stay in the input and output folders."""
    with lock:
        videos = load_all()
        del videos[video_id]
        save_all(videos)
    if video_id in trackers:
        trackers[video_id].terminate()
    if video_id in live.cameras:
        live.cameras.pop(video_id).stop()


# ---------- Prepare a new video ----------

def wait_in_line(video_id):
    progress[video_id] = {"text": "Waiting"}
    waiting.put(video_id)


def copy_video(source, target, seconds):
    """Make an MP4 that every browser can play, at most 1920 wide. A camera is recorded live."""
    from_camera = is_rtsp(source)
    fps = RTSP_FPS if from_camera else min(cv2.VideoCapture(source).get(cv2.CAP_PROP_FPS) or 25, 30)
    unfinished = target.with_suffix(".partial.mp4")
    command = ["ffmpeg", "-v", "error", "-y", *(RTSP_OPTIONS if from_camera else []), "-i", source]
    if seconds:
        command += ["-t", str(seconds)]
    command += [
        "-vf", "scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-r", str(fps), "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(unfinished),
    ]
    if from_camera:
        run_rtsp(command, seconds=seconds + 60)
    else:
        subprocess.run(command, check=True, stdin=subprocess.DEVNULL)
    unfinished.rename(target)


def default_settings(width, height):
    """Starting settings for a new video: one zone for each feature.
    The user moves them, renames them and adds more on the dashboard."""
    def box(left, top, right, bottom):
        left, right = round(left * width), round(right * width)
        top, bottom = round(top * height), round(bottom * height)
        return [[left, top], [right, top], [right, bottom], [left, bottom]]

    middle = round(height * 0.6)
    walkway = {"name": "Walkway", "line": [[round(width * 0.1), middle], [round(width * 0.9), middle]],
               "in_name": "In", "out_name": "Out"}
    return {
        "width": width,
        "height": height,
        "footfall": {"person_point": "feet", "zones": [walkway]},
        "heatmap": {"spread": 30, "strength": 65, "person_point": "feet",
                    "zones": [{"name": "Whole view", "area": box(0, 0, 1, 1), "leave_out": False}]},
        "dwell": {"minimum_seconds": 1, "person_point": "feet",
                  "zones": [{"name": "Shop front", "area": box(0.3, 0.4, 0.7, 0.9)}]},
        "queue": {"person_point": "middle",
                  "zones": [{"name": "Queue", "area": box(0.2, 0.3, 0.8, 0.9), "people": 6, "seconds": 5}]},
        "anpr": {"watchlist": "", "longest_minutes": 30,
                 "zones": [{"name": "Road", "area": box(0, 0, 1, 1)}]},
    }


def add_missing_settings(video_id, info, width, height):
    """A new camera gets every starting setting. An older one only gets the ones it is missing."""
    starting = default_settings(width, height)
    change(video_id, {key: value for key, value in starting.items() if key not in info})


def needs_plates(video_id, info):
    return "anpr" in info["features"] and not info.get("live") and not plates.recorded_file(video_id).exists()


def run_script(video_id, text, script, *extra):
    """Run track.py or read_plates.py and pass its progress to the dashboard."""
    progress[video_id] = {"text": text}
    tracker = subprocess.Popen([sys.executable, script, video_id, *extra], cwd=HERE,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    trackers[video_id] = tracker
    subprocess.Popen(["caffeinate", "-i", "-w", str(tracker.pid)])  # keeps the Mac awake until it ends
    last_line = ""
    for line in tracker.stdout:
        last_line = line.strip()
        count = re.fullmatch(r"(\d+) of (\d+)", last_line)
        if count:
            progress[video_id] = {"text": text, "done": int(count[1]), "total": int(count[2])}
    del trackers[video_id]
    if tracker.wait() != 0:
        raise RuntimeError(last_line)


def start_live(video_id, info):
    """Connect to a live camera and leave it running. Raises ValueError if it does not work."""
    progress[video_id] = {"text": "Connecting to the camera"}
    check_rtsp(info["source"])
    camera = live.LiveCamera(video_id, info["source"], PICTURE_SIZES[info["detail"]])
    live.cameras[video_id] = camera

    for _ in range(60):  # loading the model and checking the first picture takes a while
        if camera.photo is not None or camera.stopped:
            break
        time.sleep(1)
    if camera.stopped:
        return  # it was removed while connecting
    if camera.photo is None:
        live.cameras.pop(video_id).stop()
        raise ValueError("The camera answered, but no pictures came through.")

    height, width = camera.photo.shape[:2]
    add_missing_settings(video_id, info, width, height)
    camera.reads_plates = "anpr" in info["features"]
    subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])  # keeps the Mac awake while the server runs


def prepare(video_id):
    info = load_all().get(video_id)
    if info is None:
        return  # it was removed while waiting
    if info.get("live"):
        start_live(video_id, info)
        return

    from_camera = is_rtsp(info.get("source", ""))
    progress[video_id] = {"text": "Recording the camera" if from_camera else "Copying the video"}
    target = video_file(video_id)
    if not target.exists():
        copy_video(info["source"], target, info["seconds"])

    video = cv2.VideoCapture(str(target))
    width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
    add_missing_settings(video_id, info, width, height)

    if not tracks_file(video_id).exists():
        run_script(video_id, "Finding people", "track.py", str(PICTURE_SIZES[info["detail"]]))
    if needs_plates(video_id, info):
        run_script(video_id, "Reading number plates", "read_plates.py")


def prepare_forever():
    while True:
        video_id = waiting.get()
        try:
            prepare(video_id)
            progress.pop(video_id, None)
        except ValueError as error:  # a problem with the camera
            progress[video_id] = {"text": str(error), "failed": True}
        except Exception as error:
            print(f"{video_id} failed: {error}")
            progress[video_id] = {"text": "Failed. See the Terminal for the reason.", "failed": True}


def start():
    """Start the worker. Videos left unfinished last time go back in line."""
    for video_id, info in load_all().items():
        if not tracks_file(video_id).exists() or needs_plates(video_id, info):
            wait_in_line(video_id)
    threading.Thread(target=prepare_forever, daemon=True).start()
