"""Measure one clip and draw the results on the video.

Run track.py on the clip first, then: python analyze.py airport_concourse
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

import measures
from track import video_writer

HERE = Path(__file__).resolve().parent
FONT = cv2.FONT_HERSHEY_SIMPLEX

# OpenCV colours are blue, green, red
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GREEN = (90, 200, 60)
YELLOW = (0, 210, 255)
RED = (50, 50, 230)


def measure_clip(frames, fps, width, height, settings):
    where = settings["person_point"]
    corners = settings["zone"]["corners"]

    results = {
        "dwell": measures.measure_dwell(frames, corners, fps, where),
        "heatmap": measures.make_heatmap(frames, width, height, where),
    }
    if "line" in settings:
        results["crossings"] = measures.count_footfall(frames, settings["line"], where)
    if "queue_alert" in settings:
        rule = settings["queue_alert"]
        results["queue"] = measures.measure_queue(frames, corners, fps, where)
        results["alerts"] = measures.find_queue_alerts(results["queue"], rule["people"], rule["seconds"], fps)
    return results


def count_so_far(crossings, frame_number, direction):
    return sum(c["direction"] == direction and c["frame"] <= frame_number for c in crossings)


def draw_people(image, people, seconds_inside, settings):
    for person in people:
        left, top, right, bottom = [int(v) for v in person["box"]]
        point = measures.get_point(person, settings["person_point"])
        colour = WHITE
        if measures.is_inside(point, settings["zone"]["corners"]):
            colour = YELLOW
            if settings["show_dwell"]:
                label = f"{seconds_inside[person['id']]:.0f}s"
                cv2.putText(image, label, (left, top - 8), FONT, 0.8, BLACK, 5)
                cv2.putText(image, label, (left, top - 8), FONT, 0.8, YELLOW, 2)
        cv2.rectangle(image, (left, top), (right, bottom), colour, 2)


def draw_panel(image, lines, alert):
    """Show the numbers in the bottom left corner, where the floor is mostly empty."""
    bottom = image.shape[0] - 20
    top = bottom - 25 - 45 * len(lines)
    cv2.rectangle(image, (20, top), (520, bottom), BLACK, -1)
    for i, text in enumerate(lines):
        cv2.putText(image, text, (40, top + 45 + 45 * i), FONT, 1, WHITE, 2)
    if alert:
        cv2.rectangle(image, (20, top - 80), (520, top - 10), RED, -1)
        cv2.putText(image, "QUEUE ALERT", (40, top - 28), FONT, 1.4, WHITE, 3)


def draw_video(clip, frames, fps, width, height, settings, results):
    video = cv2.VideoCapture(str(HERE / "input" / f"{clip}.mp4"))
    writer = video_writer(HERE / "output" / f"{clip}_demo.mp4", width, height, fps)
    zone = settings["zone"]
    seconds_inside = {}

    for frame_number, people in enumerate(frames):
        ok, image = video.read()
        if not ok:
            break

        for person in people:
            person_id = person["id"]
            seconds_inside.setdefault(person_id, 0)
            if measures.is_inside(measures.get_point(person, settings["person_point"]), zone["corners"]):
                seconds_inside[person_id] += 1 / fps

        cv2.polylines(image, [np.array(zone["corners"], np.int32)], True, YELLOW, 3)
        draw_people(image, people, seconds_inside, settings)

        lines = ["Stock footage - demo only"]
        alert = False
        if "line" in settings:
            line = settings["line"]
            cv2.line(image, (line["x_start"], line["y"]), (line["x_end"], line["y"]), GREEN, 4)
            lines.append(f"Walking away: {count_so_far(results['crossings'], frame_number, 'up')}")
            lines.append(f"Walking closer: {count_so_far(results['crossings'], frame_number, 'down')}")
        if "queue_alert" in settings:
            lines.append(f"People in queue: {results['queue'][frame_number]}")
            alert = results["alerts"][frame_number]
        draw_panel(image, lines, alert)
        writer.stdin.write(image.tobytes())

    writer.stdin.close()
    if writer.wait() != 0:
        raise SystemExit("ffmpeg could not save the video")


def save_heatmap(clip, heat):
    """Lay the heatmap over the first frame. Empty areas keep the normal picture."""
    ok, photo = cv2.VideoCapture(str(HERE / "input" / f"{clip}.mp4")).read()
    heat = np.sqrt(heat)  # makes the quieter areas easier to see
    colours = cv2.applyColorMap((heat * 255).astype(np.uint8), cv2.COLORMAP_JET)
    strength = np.clip(heat * 1.5, 0, 0.65)[..., None]
    picture = photo * (1 - strength) + colours * strength
    cv2.imwrite(str(HERE / "output" / f"{clip}_heatmap.jpg"), picture.astype(np.uint8))


def make_summary(clip, frames, fps, settings, results):
    summary = {
        "clip": clip,
        "video_seconds": round(len(frames) / fps, 1),
        "zone": settings["zone"]["name"],
    }
    if settings["show_dwell"]:
        times = sorted(results["dwell"].values(), reverse=True)
        summary["dwell_seconds_per_person"] = [round(t, 1) for t in times]
    if "line" in settings:
        last_frame = len(frames)
        summary["walking_away"] = count_so_far(results["crossings"], last_frame, "up")
        summary["walking_closer"] = count_so_far(results["crossings"], last_frame, "down")
    if "queue_alert" in settings:
        summary["longest_queue"] = max(results["queue"])
        summary["alert_rule"] = settings["queue_alert"]
        summary["alert_seconds"] = round(sum(results["alerts"]) / fps, 1)
    return summary


def load_clip(clip):
    """Read the settings and the tracked people for one clip."""
    settings = json.loads((HERE / "config.json").read_text())[clip]
    tracks = json.loads((HERE / "output" / f"{clip}_tracks.json").read_text())
    if "ignore" in settings:
        tracks["frames"] = measures.remove_ignored(tracks["frames"], settings["ignore"], settings["person_point"])
    return settings, tracks


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python analyze.py airport_concourse")
    clip = sys.argv[1]
    settings, tracks = load_clip(clip)
    frames = tracks["frames"]
    fps, width, height = tracks["fps"], tracks["width"], tracks["height"]

    results = measure_clip(frames, fps, width, height, settings)
    draw_video(clip, frames, fps, width, height, settings, results)
    save_heatmap(clip, results["heatmap"])

    summary = make_summary(clip, frames, fps, settings, results)
    (HERE / "output" / f"{clip}_results.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
