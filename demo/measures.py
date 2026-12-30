"""The four measures: footfall, heatmap, dwell time and queue alert.

"frames" is the list saved by track.py. Each frame is a list of people,
and each person has an "id" and a "box" (left, top, right, bottom).
"""
import math
import statistics

import cv2
import numpy as np

# Boxes shake a little, so a person must be this many pixels past the line to count.
LINE_MARGIN = 15


def get_point(person, where):
    """Turn a person's box into one point: their feet or their middle."""
    left, top, right, bottom = person["box"]
    x = (left + right) / 2
    if where == "feet":
        return x, bottom
    return x, (top + bottom) / 2


def is_inside(point, area):
    return cv2.pointPolygonTest(np.array(area, np.int32), point, False) >= 0


def find_inside(frames, area, where):
    """For every frame, list the IDs of the people inside the area."""
    return [[p["id"] for p in people if is_inside(get_point(p, where), area)] for people in frames]


def leave_out(frames, areas, where):
    """Remove the people standing in any of these areas, like a screen or a poster."""
    return [[p for p in people if not any(is_inside(get_point(p, where), area) for area in areas)]
            for people in frames]


# ---------- Footfall ----------

# The line is a list of points, so it can bend. Each pair of points makes one straight piece.

def side_of(point, start, end):
    """Above 0 on the "in" side of a straight line, below 0 on the "out" side."""
    return (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (point[0] - start[0])


def is_near(point, start, end):
    """True if the point is almost touching this piece of the line."""
    piece_x, piece_y = end[0] - start[0], end[1] - start[1]
    from_start_x, from_start_y = point[0] - start[0], point[1] - start[1]
    length_squared = piece_x ** 2 + piece_y ** 2 or 1

    # How far along the piece the closest spot is: 0 = start, 1 = end
    along = (from_start_x * piece_x + from_start_y * piece_y) / length_squared
    along = min(max(along, 0), 1)
    distance = math.hypot(from_start_x - along * piece_x, from_start_y - along * piece_y)
    return distance <= LINE_MARGIN


def find_direction(before, now, pieces):
    """Did this step cross the line? Returns "in", "out" or None."""
    total = 0
    for start, end in pieces:
        was_in, is_in = side_of(before, start, end) > 0, side_of(now, start, end) > 0
        step_hits_piece = (side_of(start, before, now) > 0) != (side_of(end, before, now) > 0)
        if was_in != is_in and step_hits_piece:
            total += 1 if is_in else -1

    # Crossing in and straight out again at a bend adds up to 0
    if total == 0:
        return None
    return "in" if total > 0 else "out"


def count_footfall(frames, line, where):
    """List everyone who crosses the line. A person counts once per direction."""
    pieces = list(zip(line, line[1:]))
    crossings = []
    already_counted = set()
    last_point = {}

    for frame_number, people in enumerate(frames):
        for person in people:
            person_id = person["id"]
            point = get_point(person, where)
            if any(is_near(point, start, end) for start, end in pieces):
                continue  # too close to the line to be sure

            before = last_point.get(person_id, point)
            last_point[person_id] = point
            direction = find_direction(before, point, pieces)
            if direction and (person_id, direction) not in already_counted:
                already_counted.add((person_id, direction))
                crossings.append({"frame": frame_number, "direction": direction})

    return crossings


# ---------- Heatmap ----------

def make_heatmap(frames, width, height, where, spread=30):
    """Add up where people were. Returns values from 0 (nobody) to 1 (busiest)."""
    return smooth_heat(count_spots(frames, width, height, where), spread)


def count_spots(frames, width, height, where):
    """How many times someone was seen on each pixel. Reports add these up hour by hour."""
    counts = np.zeros((height, width), np.float32)
    for people in frames:
        for person in people:
            x, y = get_point(person, where)
            x = min(max(int(x), 0), width - 1)
            y = min(max(int(y), 0), height - 1)
            counts[y, x] += 1
    return counts


def smooth_heat(counts, spread):
    """Spread each spot out a little, then scale so the busiest place is 1."""
    heat = cv2.GaussianBlur(counts, (0, 0), spread)
    if heat.max() > 0:
        heat = heat / heat.max()
    return heat


def heat_colours(heat, strength):
    """The colour of every pixel, and how much of the picture it covers (0 to strength / 100)."""
    heat = np.sqrt(heat)  # makes the quieter areas easier to see
    colours = cv2.applyColorMap((heat * 255).astype(np.uint8), cv2.COLORMAP_JET)
    cover = np.clip(heat * 1.5, 0, strength / 100)
    return colours, cover


def paint_heatmap(photo, heat, strength):
    """Lay the heatmap over a photo. Empty areas keep the normal picture."""
    colours, cover = heat_colours(heat, strength)
    cover = cover[..., None]
    return (photo * (1 - cover) + colours * cover).astype(np.uint8)


def heat_layer(heat, strength):
    """Only the heatmap colours, see-through where nobody was. The page lays it over the playing video."""
    colours, cover = heat_colours(heat, strength)
    return np.dstack([colours, np.round(cover * 255).astype(np.uint8)])


# ---------- Dwell time ----------

def measure_dwell(inside, fps):
    """For every frame, how many seconds each person in the area has spent there so far."""
    frames_inside = {}
    seconds_so_far = []
    for ids in inside:
        for person_id in ids:
            frames_inside[person_id] = frames_inside.get(person_id, 0) + 1
        seconds_so_far.append({person_id: round(frames_inside[person_id] / fps, 1) for person_id in ids})
    return seconds_so_far


def total_dwell(seconds_so_far, minimum):
    """Each person's total time, longest first. Short visits are left out."""
    totals = {}
    for people in seconds_so_far:
        totals.update(people)
    return sorted((seconds for seconds in totals.values() if seconds >= minimum), reverse=True)


# ---------- Queue ----------

def measure_queue(inside, fps):
    """Queue length in every frame.

    The detector misses someone now and then, so we use the middle value
    of the last second. This stops the number from jumping around.
    A slow live camera can send less than one picture a second, so a
    "second" is always at least one picture.
    """
    one_second = max(1, round(fps))
    counts = [len(ids) for ids in inside]
    return [int(statistics.median(counts[max(0, i + 1 - one_second):i + 1])) for i in range(len(counts))]


def find_queue_alerts(lengths, people_limit, seconds, fps):
    """True for each frame where the queue has been too long for too long."""
    frames_needed = max(1, round(seconds * fps))  # never 0, or a short queue would count as an alert
    alerts = []
    busy_frames = 0
    for length in lengths:
        if length >= people_limit:
            busy_frames += 1
        else:
            busy_frames = 0
        alerts.append(busy_frames >= frames_needed)
    return alerts
