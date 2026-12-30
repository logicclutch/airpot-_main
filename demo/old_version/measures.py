"""The four measures: footfall, heatmap, dwell time and queue alert.

"frames" is the list saved by track.py. Each frame is a list of people,
and each person has an "id" and a "box" (left, top, right, bottom).
"""
import statistics

import cv2
import numpy as np

# Boxes shake a little, so a person must be this many pixels past the line to count
LINE_MARGIN = 15


def get_point(person, where):
    """Turn a person's box into one point: their feet or their middle."""
    left, top, right, bottom = person["box"]
    x = (left + right) / 2
    if where == "feet":
        return x, bottom
    return x, (top + bottom) / 2


def is_inside(point, corners):
    return cv2.pointPolygonTest(np.array(corners, np.int32), point, False) >= 0


def remove_ignored(frames, corners, where):
    """Leave out people in an area we don't want, like another floor."""
    return [[p for p in people if not is_inside(get_point(p, where), corners)] for people in frames]


def count_footfall(frames, line, where):
    """List everyone who crosses the line. A person counts once per direction."""
    crossings = []
    already_counted = set()
    last_side = {}

    for frame_number, people in enumerate(frames):
        for person in people:
            person_id = person["id"]
            x, y = get_point(person, where)

            if y < line["y"] - LINE_MARGIN:
                side = "above"
            elif y > line["y"] + LINE_MARGIN:
                side = "below"
            else:
                continue  # too close to the line to be sure

            old_side = last_side.get(person_id, side)
            last_side[person_id] = side
            if side == old_side:
                continue

            direction = "up" if side == "above" else "down"
            on_line = line["x_start"] <= x <= line["x_end"]
            if on_line and (person_id, direction) not in already_counted:
                already_counted.add((person_id, direction))
                crossings.append({"frame": frame_number, "id": person_id, "direction": direction})

    return crossings


def make_heatmap(frames, width, height, where):
    """Add up where people were. Returns values from 0 (nobody) to 1 (busiest)."""
    heat = np.zeros((height, width), np.float32)
    for people in frames:
        for person in people:
            x, y = get_point(person, where)
            x = min(max(int(x), 0), width - 1)
            y = min(max(int(y), 0), height - 1)
            heat[y, x] += 1

    heat = cv2.GaussianBlur(heat, (0, 0), 30)
    if heat.max() > 0:
        heat = heat / heat.max()
    return heat


def measure_dwell(frames, corners, fps, where):
    """How many seconds each person was seen inside the zone."""
    frames_inside = {}
    for people in frames:
        for person in people:
            if is_inside(get_point(person, where), corners):
                person_id = person["id"]
                frames_inside[person_id] = frames_inside.get(person_id, 0) + 1

    return {person_id: count / fps for person_id, count in frames_inside.items()}


def measure_queue(frames, corners, fps, where):
    """Queue length in every frame.

    The detector misses someone now and then, so we use the middle value
    of the last second. This stops the number from jumping around.
    """
    one_second = round(fps)
    counts = []
    lengths = []
    for people in frames:
        inside = [p for p in people if is_inside(get_point(p, where), corners)]
        counts.append(len(inside))
        lengths.append(int(statistics.median(counts[-one_second:])))
    return lengths


def find_queue_alerts(lengths, people_limit, seconds, fps):
    """True for each frame where the queue has been too long for too long."""
    frames_needed = round(seconds * fps)
    alerts = []
    busy_frames = 0
    for length in lengths:
        if length >= people_limit:
            busy_frames += 1
        else:
            busy_frames = 0
        alerts.append(busy_frames >= frames_needed)
    return alerts
