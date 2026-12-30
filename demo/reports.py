"""Reports: one feature, one camera, one day, for every zone or just one.
Or one report over every camera, every feature, or both.
Shown on the Reports page and downloaded as PDF or CSV.

Live cameras are read from their saved history (see history.py).
A recorded video is reported on the day it was added, with its times counted from then.
A day is gone through one hour at a time, so a long day never has to fit in memory at once.
"""
import csv
import io
import json
import math
import statistics
import threading
from datetime import datetime
from itertools import chain, groupby

import cv2
import numpy as np
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

import history
import measures
import plates
import results
import videos

NAMES = {"footfall": "Footfall", "heatmap": "Heatmap", "dwell": "Dwell time", "queue": "Queue alert", "anpr": "Number plates"}
LOGO = videos.HERE / "web" / "logo.png"

# The dashboard's colours, as red, green, blue
INK = (15, 34, 57)
GREY = (90, 107, 128)
RULE = (220, 229, 238)
FLOOR = (237, 242, 248)
BLUE = (27, 100, 190)
ZONE_BLUE = (76, 195, 255)  # brighter, to stand out on a camera picture
BAR_COLOURS = [BLUE, (0, 184, 148), (242, 166, 0), (106, 76, 226)]  # one for each series of a graph


# ---------- Which days, and the frames of a day ----------

def added_time(video_id, info):
    """When a recorded video was added. Older videos didn't save this, so use the file's date."""
    return info.get("added") or videos.video_file(video_id).stat().st_mtime


def days(video_id, info):
    """The days that can be reported, newest first, like "2026-12-18"."""
    if info.get("live"):
        return history.days(video_id)
    if not videos.is_ready(video_id):
        return []
    return [datetime.fromtimestamp(added_time(video_id, info)).date().isoformat()]


def frames_of_day(video_id, info, day):
    """(time, people) for every frame of the day, oldest first."""
    if info.get("live"):
        yield from history.read_day(video_id, day)
        return

    tracks = json.loads(videos.tracks_file(video_id).read_text())
    start = added_time(video_id, info)
    for number, people in enumerate(tracks["frames"]):
        time = start + number / tracks["fps"]
        if datetime.fromtimestamp(time).date().isoformat() == day:  # a video added near midnight runs into the next day
            yield time, people


def vehicles_of_day(video_id, info, day):
    """The vehicles read that day, with clock times."""
    if info.get("live"):
        return plates.read_live_day(video_id, day)
    start = added_time(video_id, info)
    vehicles = [{**vehicle, "first": start + vehicle["first"], "last": start + vehicle["last"]}
                for vehicle in plates.read_recorded(video_id)]
    return [vehicle for vehicle in vehicles if datetime.fromtimestamp(vehicle["first"]).date().isoformat() == day]


def load_photo(video_id, info):
    if info.get("live"):
        return history.load_photo(video_id)
    return cv2.VideoCapture(str(videos.video_file(video_id))).read()[1]


def by_hour(frames):
    """Split the frames into hours. Gives (hour, times, people) for each hour that has frames."""
    for hour, group in groupby(frames, key=lambda frame: datetime.fromtimestamp(frame[0]).hour):
        times, people = zip(*group)
        yield hour, times, list(people)


def pictures_a_second(times):
    """A live camera is checked as fast as the Mac can, so work it out from the gaps between pictures."""
    gaps = [later - earlier for earlier, later in zip(times, times[1:])]
    if not gaps:
        return 1
    return 1 / max(statistics.median(gaps), 0.01)


def hour_label(hour):
    return f"{hour:02d}:00 - {hour + 1:02d}:00"


def average(numbers):
    return round(statistics.mean(numbers), 1) if numbers else 0


def busiest(chart):
    """The hour with the highest value in the chart."""
    return hour_label(max(chart, key=lambda bar: bar[1])[0])


def as_time(seconds):
    """42 -> "42 s", 125 -> "2 min 5 s"."""
    seconds = round(seconds)
    if seconds < 60:
        return f"{seconds} s"
    return f"{seconds // 60} min {seconds % 60} s"


def long_date(day):
    """ "2026-12-18" -> "18 December 2026"."""
    return datetime.fromisoformat(day).strftime("%-d %B %Y")


# ---------- Graphs ----------
# Every graph has the shape charts.js draws: labels along the bottom, and series with a value for each label.
# A graph of dots is the one exception, see dot_chart.

TIME_POINTS = 30  # points on a "through the day" graph, however long the day was

# Each group is (name, the first number that is too big for it)
STAY_GROUPS = [("Under 10 s", 10), ("10 to 30 s", 30), ("30 to 60 s", 60), ("1 to 5 min", 300), ("Over 5 min", math.inf)]
QUEUE_GROUPS = [("Empty", 1), ("1 to 2 people", 3), ("3 to 5 people", 6), ("6 to 10 people", 11), ("Over 10 people", math.inf)]

# The heat grid of a camera's view: three blocks down, five across
VIEW_DOWN = ["Top", "Middle", "Bottom"]
VIEW_ACROSS = ["Far left", "Left", "Centre", "Right", "Far right"]

# The shapes a graph may be drawn in. The first one is used until the user chooses another.
# "bars" are upright columns and "rows" are bars lying down. charts.js explains every shape.
BY_HOUR = ("bars", "line", "area", "rows", "grid")
BY_NAME = ("rows", "bars", "grid")              # a value for each zone, camera or plate
SHARES = ("ring", "pie", "rows", "bars")        # counts that add up to a whole
ROUND = ("ring", "pie")
ONE_LINE = ("area", "line", "bars", "grid")     # one value through the day
SEVERAL_LINES = ("line", "area", "bars", "grid")


def make_chart(title, labels, series, types=BY_HOUR, unit=""):
    """series is {name: [a value for each label]}. The first of types is the shape drawn until the user chooses."""
    return {"title": title, "labels": list(labels), "types": list(types), "unit": unit,
            "series": [{"name": name, "values": list(values)} for name, values in series.items()]}


def hour_chart(title, name, bars):
    """One value for every hour. bars is [(hour, value)]."""
    return make_chart(title, [f"{hour:02d}:00" for hour, value in bars], {name: [value for hour, value in bars]})


def zone_chart(title, zone_rows, columns, types=BY_NAME, unit=""):
    """One bar for every zone. columns is {name: which column of zone_rows holds it}."""
    series = {name: [row[column] for row in zone_rows] for name, column in columns.items()}
    return make_chart(title, [row[0] for row in zone_rows], series, types, unit)


def add_up(per_second, times, values):
    """Adds one hour's values to per_second, which is {second: [values added up, how many values]}."""
    for time, value in zip(times, values):
        total = per_second.setdefault(int(time), [0, 0])
        total[0] += value
        total[1] += 1


def time_chart(title, lines):
    """Averages through the day, as about 30 points. A clip of a few seconds gets a point every second.
    lines is {name: per_second}, all made from the same pictures."""
    seconds = sorted(next(iter(lines.values())))
    size = max(1, math.ceil(len(seconds) / TIME_POINTS))
    clock = "%H:%M" if seconds and seconds[-1] - seconds[0] > 30 * 60 else "%H:%M:%S"

    labels, series = [], {name: [] for name in lines}
    for start in range(0, len(seconds), size):
        group = seconds[start:start + size]
        labels.append(datetime.fromtimestamp(group[0]).strftime(clock))
        for name, per_second in lines.items():
            total = sum(per_second[second][0] for second in group)
            count = sum(per_second[second][1] for second in group)
            series[name].append(round(total / count, 1))
    return make_chart(title, labels, series, ONE_LINE if len(lines) == 1 else SEVERAL_LINES)


def count_in_groups(numbers, groups):
    """How many of the numbers fall in each group, for groups like STAY_GROUPS."""
    counts, smallest = [], 0
    for name, limit in groups:
        counts.append(sum(smallest <= number < limit for number in numbers))
        smallest = limit
    return counts


def stays_with_start(seconds_so_far, times, minimum):
    """(when it began, seconds) for every stay of at least the minimum.
    seconds_so_far comes from measures.measure_dwell, and times has the clock time of each of its pictures."""
    began, totals = {}, {}
    for time, people in zip(times, seconds_so_far):
        for person_id, seconds in people.items():
            began.setdefault(person_id, time)
            totals[person_id] = seconds
    return [(began[person_id], seconds) for person_id, seconds in totals.items() if seconds >= minimum]


def dot_chart(title, groups):
    """A dot for every stay: across is when it began, up is how many seconds it lasted.
    groups is {name: [(when it began, seconds)]}. A short clip counts across in seconds, a long day in minutes."""
    began = [time for stays in groups.values() for time, seconds in stays]
    first = min(began, default=0)
    size, word = (60, "Minutes") if max(began, default=0) - first > 30 * 60 else (1, "Seconds")
    clock = lambda time: datetime.fromtimestamp(time).strftime("%H:%M:%S")
    dots = [{"name": name, "points": [[round((time - first) / size, 1), seconds, clock(time)] for time, seconds in stays]}
            for name, stays in groups.items()]
    return {"title": title, "labels": [], "series": [], "types": ["dots"], "unit": "s",
            "x_unit": f"{word} after {clock(first)}", "dots": dots}


def has_something(chart):
    """False for a graph that would come out empty, like vehicles by hour on a day with no vehicles."""
    return bool(chart["labels"]) or any(group["points"] for group in chart.get("dots", []))


def view_grid(title, counts):
    """The camera's view cut into 3 by 5 blocks. Each block gets the share of everyone seen who stood in it, in percent.
    counts is how many times someone was seen on each pixel."""
    total = max(float(counts.sum()), 1)
    series = {}
    for name, band in zip(VIEW_DOWN, np.array_split(counts, len(VIEW_DOWN), axis=0)):
        blocks = np.array_split(band, len(VIEW_ACROSS), axis=1)
        series[name] = [round(float(block.sum()) / total * 100, 1) for block in blocks]
    return make_chart(title, VIEW_ACROSS, series, ("grid", "bars"), "%")


# ---------- The five reports ----------
# Each one gives:
#   rows       a row for every hour and zone (this is also the CSV)
#   zone_rows  a row for every zone, for the whole day
#   charts     the graphs
#   summary    a few headline numbers
#   compare    a title and the numbers that put this camera beside the others, like ("Visitors", {"Visitors": 12})

def footfall_report(hours, settings, zones):
    rows, chart, in_view = [], [], {}
    for hour, times, people in hours:
        add_up(in_view, times, [len(frame) for frame in people])
        hour_total = 0
        for zone in zones:
            crossings = measures.count_footfall(people, zone["line"], settings["person_point"])
            went_in = sum(crossing["direction"] == "in" for crossing in crossings)
            went_out = len(crossings) - went_in
            rows.append([hour_label(hour), zone["name"], went_in, went_out, went_in + went_out])
            hour_total += went_in + went_out
        chart.append((hour, hour_total))

    zone_rows = []
    for zone in zones:
        of_zone = [row for row in rows if row[1] == zone["name"]]
        zone_rows.append([zone["name"], sum(row[2] for row in of_zone), sum(row[3] for row in of_zone),
                          sum(row[4] for row in of_zone)])

    went_in, went_out = sum(row[1] for row in zone_rows), sum(row[2] for row in zone_rows)
    summary = [("In", went_in), ("Out", went_out), ("Busiest hour", busiest(chart))]
    charts = [
        time_chart("People in view through the day", {"People": in_view}),
        hour_chart("People crossing by hour", "People", chart),
        make_chart("In and out", ["In", "Out"], {"People": [went_in, went_out]}, SHARES),
    ]
    if len(zones) > 1:
        summary.append(("Busiest line", max(zone_rows, key=lambda row: row[3])[0]))
        charts.append(zone_chart("People crossing by line", zone_rows, {"In": 1, "Out": 2}))

    # In and Out follow each line's arrow. Say what they mean when the user gave them names.
    notes = [f"{zone['name']}: In means {zone['in_name']}, Out means {zone['out_name']}."
             for zone in zones if (zone["in_name"], zone["out_name"]) != ("In", "Out")]
    return {
        "summary": summary,
        "columns": ["Hour", "Zone", "In", "Out", "Total"],
        "rows": rows,
        "zone_columns": ["Zone", "In", "Out", "Total"],
        "zone_rows": zone_rows,
        "charts": charts,
        "compare": ("People crossing", {"In": went_in, "Out": went_out}),
        "notes": notes,
    }


def heatmap_report(hours, settings, zones, photo):
    height, width = photo.shape[:2]
    counts = np.zeros((height, width), np.float32)
    rows, chart, over_time = [], [], {}
    in_zone = {zone["name"]: 0 for zone in zones}  # people added up over every picture
    people_in_view = 0
    pictures = 0

    for hour, times, people in hours:
        people = results.without_left_out(people, settings)
        counts += measures.count_spots(people, width, height, settings["person_point"])
        in_view = [len(frame) for frame in people]
        add_up(over_time, times, in_view)
        chart.append((hour, average(in_view)))
        people_in_view += sum(in_view)
        pictures += len(in_view)

        for zone in zones:
            inside = measures.find_inside(people, zone["area"], settings["person_point"])
            everyone = {person_id for ids in inside for person_id in ids}
            in_zone[zone["name"]] += sum(len(ids) for ids in inside)
            rows.append([hour_label(hour), zone["name"], len(everyone), average([len(ids) for ids in inside])])

    zone_rows = [[name, round(total / pictures, 1), f"{round(total / max(people_in_view, 1) * 100)}%"]
                 for name, total in in_zone.items()]
    in_view = round(people_in_view / pictures, 1)
    summary = [("Busiest hour", busiest(chart)), ("Average people in view", in_view)]
    charts = [time_chart("People in view through the day", {"People": over_time}),
              hour_chart("Average people in view by hour", "People", chart),
              view_grid("Busiest parts of the view", counts)]
    if len(zones) > 1:
        summary.append(("Busiest zone", max(in_zone, key=in_zone.get)))
        charts.append(zone_chart("Average people by zone", zone_rows, {"People": 1}, BY_NAME + ROUND))

    heat = measures.smooth_heat(counts, settings["spread"])
    picture = measures.paint_heatmap(photo, heat, settings["strength"])
    return {
        "summary": summary,
        "columns": ["Hour", "Zone", "People seen", "Average in zone"],
        "rows": rows,
        "zone_columns": ["Zone", "Average people", "Share of everyone seen"],
        "zone_rows": zone_rows,
        "charts": charts,
        "compare": ("Average people in view", {"People": in_view}),
        "picture": draw_zones(picture, zones, "area"),
        "picture_title": "Where people spent their time (red is busiest)",
        "notes": [],
    }


def dwell_report(hours, settings, zones):
    rows, chart = [], []
    stays = {zone["name"]: [] for zone in zones}
    visits = {zone["name"]: [] for zone in zones}  # (when it began, seconds) for every stay, for the graph of dots
    over_time = {zone["name"]: {} for zone in zones}
    for hour, times, people in hours:
        fps = pictures_a_second(times)
        visitors = 0
        for zone in zones:
            inside = measures.find_inside(people, zone["area"], settings["person_point"])
            add_up(over_time[zone["name"]], times, [len(ids) for ids in inside])
            seconds_so_far = measures.measure_dwell(inside, fps)
            hour_stays = measures.total_dwell(seconds_so_far, settings["minimum_seconds"])
            stays[zone["name"]] += hour_stays
            visits[zone["name"]] += stays_with_start(seconds_so_far, times, settings["minimum_seconds"])
            visitors += len(hour_stays)
            rows.append([hour_label(hour), zone["name"], len(hour_stays), average(hour_stays), max(hour_stays, default=0)])
        chart.append((hour, visitors))

    zone_rows = [[name, len(times), average(times), max(times, default=0)] for name, times in stays.items()]
    every_stay = [seconds for times in stays.values() for seconds in times]
    summary = [
        ("Visitors", len(every_stay)),
        ("Average time", as_time(statistics.mean(every_stay)) if every_stay else "None"),
        ("Longest time", as_time(max(every_stay)) if every_stay else "None"),
    ]
    charts = [
        time_chart("People in each zone through the day", over_time),
        hour_chart("Visitors by hour", "Visitors", chart),
        make_chart("How long people stayed", [name for name, limit in STAY_GROUPS],
                   {"Visitors": count_in_groups(every_stay, STAY_GROUPS)}, SHARES),
        dot_chart("Visits: when and how long", visits),
    ]
    if len(zones) > 1:
        summary.append(("Busiest zone", max(zone_rows, key=lambda row: row[1])[0]))
        charts.append(zone_chart("Visitors by zone", zone_rows, {"Visitors": 1}, BY_NAME + ROUND))
        charts.append(zone_chart("Average stay by zone", zone_rows, {"Average stay": 2}, ("bars", "rows"), "s"))
    return {
        "summary": summary,
        "columns": ["Hour", "Zone", "Visitors", "Average (seconds)", "Longest (seconds)"],
        "rows": rows,
        "zone_columns": ["Zone", "Visitors", "Average (seconds)", "Longest (seconds)"],
        "zone_rows": zone_rows,
        "charts": charts,
        "compare": ("Visitors", {"Visitors": len(every_stay)}),
        "notes": [],
    }


def queue_report(hours, settings, zones):
    rows, chart = [], []
    over_time = {zone["name"]: {} for zone in zones}
    watched = 0                          # seconds of queue watched, added up over the zones
    at_length = [0] * len(QUEUE_GROUPS)  # how many of those seconds the queue was in each of the QUEUE_GROUPS
    for hour, times, people in hours:
        fps = pictures_a_second(times)
        longest = 0
        for zone in zones:
            inside = measures.find_inside(people, zone["area"], settings["person_point"])
            lengths = measures.measure_queue(inside, fps)
            add_up(over_time[zone["name"]], times, lengths)
            watched += len(lengths) / fps
            for place, count in enumerate(count_in_groups(lengths, QUEUE_GROUPS)):
                at_length[place] += count / fps
            alerts = measures.find_queue_alerts(lengths, zone["people"], zone["seconds"], fps)
            rows.append([hour_label(hour), zone["name"], max(lengths), average(lengths), round(sum(alerts) / fps)])
            longest = max(longest, max(lengths))
        chart.append((hour, longest))

    zone_rows = []
    for zone in zones:
        of_zone = [row for row in rows if row[1] == zone["name"]]
        zone_rows.append([zone["name"], f"{zone['people']} people for {zone['seconds']:g} s",
                          max(row[2] for row in of_zone), sum(row[4] for row in of_zone)])

    on_alert = [row for row in zone_rows if row[3] > 0]
    longest = max(row[2] for row in zone_rows)
    alert_seconds = sum(row[3] for row in zone_rows)
    charts = [
        time_chart("Queue length through the day", over_time),
        hour_chart("Longest queue by hour", "People", chart),
        make_chart("Time over the limit", ["Within the limit", "Over the limit"],
                   {"Time": [max(round(watched) - alert_seconds, 0), alert_seconds]}, SHARES, "s"),
        make_chart("Time at each queue length", [name for name, limit in QUEUE_GROUPS],
                   {"Time": [round(seconds) for seconds in at_length]}, BY_NAME, "s"),
    ]
    if len(zones) > 1:
        charts.append(zone_chart("Longest queue by zone", zone_rows, {"People": 2}))
        charts.append(zone_chart("Time on alert by zone", zone_rows, {"On alert": 3}, ("bars", "rows"), "s"))
    return {
        "summary": [
            ("Longest queue", f"{longest} people"),
            ("Time on alert", as_time(sum(row[3] for row in zone_rows))),
            ("Queues with alerts", f"{len(on_alert)} of {len(zone_rows)}"),
        ],
        "columns": ["Hour", "Zone", "Longest queue", "Average queue", "On alert (seconds)"],
        "rows": rows,
        "zone_columns": ["Zone", "Alert rule", "Longest queue", "On alert (seconds)"],
        "zone_rows": zone_rows,
        "charts": charts,
        "compare": ("Longest queue", {"People": longest}),
        "notes": [],
    }


def anpr_report(vehicles, settings, zones):
    zone_results = results.number_plates(vehicles, {**settings, "zones": zones})
    clock = lambda time: datetime.fromtimestamp(time).strftime("%H:%M:%S")
    rows, zone_rows, hours = [], [], []
    for zone in zone_results:
        for row in zone["vehicles"]:
            notes = ["On watchlist"] * row["watched"] + ["Stayed too long"] * row["too_long"]
            rows.append([row["plate"], zone["name"], clock(row["came"]), clock(row["left"]),
                         as_time(row["seconds"]), row["passes"], ", ".join(notes) or "-"])
            hours.append(datetime.fromtimestamp(row["came"]).hour)
        stays = [row["seconds"] for row in zone["vehicles"]]
        zone_rows.append([zone["name"], len(stays), as_time(average(stays)),
                          sum(row["watched"] for row in zone["vehicles"]),
                          sum(row["too_long"] for row in zone["vehicles"])])
    rows.sort(key=lambda row: row[2])

    chart = [(hour, hours.count(hour)) for hour in sorted(set(hours))]
    summary = [("Vehicles", len(rows)),
               ("On watchlist", sum(row[3] for row in zone_rows)),
               ("Stayed too long", sum(row[4] for row in zone_rows))]
    if chart:
        summary.append(("Busiest hour", busiest(chart)))

    every_stay = [row for zone in zone_results for row in zone["vehicles"]]
    longest = sorted(every_stay, key=lambda row: row["seconds"], reverse=True)[:10]
    charts = [
        hour_chart("Vehicles by hour", "Vehicles", chart),
        make_chart("Longest stays", [row["plate"] for row in longest],
                   {"Stay": [round(row["seconds"]) for row in longest]}, BY_NAME, "s"),
        dot_chart("Vehicles: when and how long", {zone["name"]: [(row["came"], round(row["seconds"])) for row in zone["vehicles"]]
                                                  for zone in zone_results}),
    ]
    if len(zone_rows) > 1:
        charts.append(zone_chart("Vehicles by zone", zone_rows, {"Vehicles": 1}, BY_NAME + ROUND))
    return {
        "summary": summary,
        "columns": ["Plate", "Zone", "Came in", "Left", "Stayed", "Times seen", "Alert"],
        "rows": rows,
        "rows_title": "Plate log",
        "zone_columns": ["Zone", "Vehicles", "Average stay", "On watchlist", "Stayed too long"],
        "zone_rows": zone_rows,
        "charts": charts,
        "compare": ("Vehicles", {"Vehicles": len(rows)}),
        "notes": [f"Too long means more than {settings['longest_minutes']:g} minutes. "
                  "Plates are read by AI and can have a wrong letter. A plate seen again is one stay."],
    }


def draw_zones(photo, zones, shape):
    """The camera picture with each zone drawn on it and its name written beside it."""
    picture = photo.copy()
    thickness = max(2, picture.shape[1] // 400)
    font_size = picture.shape[1] / 1400
    for zone in zones:
        points = np.array(zone[shape], np.int32)
        cv2.polylines(picture, [points], shape == "area", ZONE_BLUE[::-1], thickness)  # OpenCV wants blue, green, red
        x, y = points[0]
        name = zone["name"].encode("ascii", "replace").decode()
        place = (int(x) + 8, int(y) + int(40 * font_size))
        cv2.putText(picture, name, place, cv2.FONT_HERSHEY_SIMPLEX, font_size, (0, 0, 0), thickness * 3)
        cv2.putText(picture, name, place, cv2.FONT_HERSHEY_SIMPLEX, font_size, ZONE_BLUE[::-1], thickness)
    return picture


def chosen_zones(info, feature, zone_name):
    """Every zone, or just the one asked for. Heatmap zones that are left out can't be chosen."""
    settings = info[feature]
    zones = results.measured_zones(settings) if feature == "heatmap" else settings["zones"]
    if zone_name:
        zones = [zone for zone in zones if zone["name"] == zone_name]
    if not zones:
        raise ValueError("That zone is not in this camera's settings any more.")
    return zones


def people_report(video_id, info, feature, day, zones, photo):
    frames = frames_of_day(video_id, info, day)
    first = next(frames, None)
    if first is None:
        raise ValueError("Nothing was saved for this camera on that day.")
    hours = by_hour(chain([first], frames))
    settings = info[feature]

    if feature == "footfall":
        return footfall_report(hours, settings, zones)
    if feature == "heatmap":
        return heatmap_report(hours, settings, zones, photo)
    if feature == "dwell":
        return dwell_report(hours, settings, zones)
    return queue_report(hours, settings, zones)


KEEP_SECONDS = 60
kept = {}  # what was asked for -> (when it was built, the report)
lock = threading.Lock()


def build(video_id, info, feature, day, zone_name=None):
    """One whole report. Raises ValueError if nothing was saved that day, or the zone is gone.

    A report takes seconds to work out, and the page asks for the numbers, then the picture, then maybe the PDF.
    So each report is kept for a minute. Changing the camera's settings makes a new one."""
    asked = (video_id, feature, day, zone_name, json.dumps(info, sort_keys=True, default=str))
    with lock:
        now = datetime.now().timestamp()
        for old in [key for key, (built, report) in kept.items() if now - built > KEEP_SECONDS]:
            del kept[old]
        if asked not in kept:
            kept[asked] = (now, build_new(video_id, info, feature, day, zone_name))
        return kept[asked][1]


def build_new(video_id, info, feature, day, zone_name):
    zones = chosen_zones(info, feature, zone_name)
    photo = load_photo(video_id, info)
    if feature == "anpr":
        report = anpr_report(vehicles_of_day(video_id, info, day), info["anpr"], zones)
    else:
        report = people_report(video_id, info, feature, day, zones, photo)

    # The other reports show where their zones are, if there is a picture to draw on
    if "picture" not in report and photo is not None:
        report["picture"] = draw_zones(photo, zones, "line" if feature == "footfall" else "area")
        report["picture_title"] = "Where the zones are"

    if info.get("live"):
        about = "Live camera. Times use this Mac's clock. Hours when the camera or server was off are left out."
    else:
        added = datetime.fromtimestamp(added_time(video_id, info)).strftime("%H:%M")
        about = f"Recorded video, added at {added}. Its times are counted from then."

    picture = report.get("picture")
    report.update({
        "id": video_id,
        "feature": feature,
        "title": f"{NAMES[feature]} report",
        "camera": info["title"],
        "zone": zone_name or "All zones",
        "day": day,
        "day_text": long_date(day),
        "charts": [chart for chart in report["charts"] if has_something(chart)],
        "picture": None if picture is None else cv2.imencode(".jpg", picture)[1].tobytes(),
        "notes": report["notes"] + [about, "Counts are approximate. People get a temporary number. No face recognition."
                                    if feature != "anpr" else "Plates are kept on this Mac only."],
    })
    return report


# ---------- One report over several cameras, several features, or both ----------

def build_or_none(video_id, info, feature, day):
    """A camera's own report, or None if it has nothing to show."""
    saved = days(video_id, info)
    if not info.get("live"):
        day = saved[0] if saved else None  # a recorded video only has the day it was added, so it is always in
    if day not in saved:
        return None
    try:
        return build(video_id, info, feature, day)
    except ValueError:  # no zone is drawn for this feature
        return None


def side_by_side(reports):
    """The cameras of one feature next to each other: a graph, and a table of their headline numbers."""
    title, numbers = reports[0]["compare"]
    cameras = [report["camera"] for report in reports]
    series = {name: [report["compare"][1][name] for report in reports] for name in numbers}
    headlines = list(dict.fromkeys(label for report in reports for label, value in report["summary"]))  # each one once
    busiest_camera = max(reports, key=lambda report: sum(report["compare"][1].values()))
    return {
        "summary": [("Cameras", len(reports)), ("Busiest camera", busiest_camera["camera"])],
        "charts": [make_chart(f"{title} by camera", cameras, series, BY_NAME)],
        "columns": ["Camera", "Day"] + headlines,
        "rows": [[report["camera"], report["day_text"]] + [dict(report["summary"]).get(label, "-") for label in headlines]
                 for report in reports],
    }


def build_all(cameras, features, day):
    """cameras is {id: info}. Gives a group for each feature.
    A group holds every camera's own report and, with two cameras or more, an overview of them side by side."""
    groups, left_out = [], []
    for feature in features:
        reports = []
        for video_id, info in cameras.items():
            if feature not in info["features"]:
                continue
            report = build_or_none(video_id, info, feature, day)
            if report:
                reports.append(report)
            else:
                left_out.append(f"{info['title']} ({NAMES[feature].lower()})")
        if reports:
            groups.append({"feature": feature, "title": NAMES[feature], "reports": reports,
                           "overview": side_by_side(reports) if len(reports) > 1 else None})
    if not groups:
        raise ValueError("Nothing was saved for these cameras on that day.")

    notes = ["A recorded video is reported on the day it was added, so each camera's own day is shown beside it."]
    if left_out:
        notes.append(f"Nothing to show for: {', '.join(left_out)}.")
    return {
        "title": f"{NAMES[features[0]]} report" if len(features) == 1 else "All analytics report",
        "camera": next(iter(cameras.values()))["title"] if len(cameras) == 1 else "All cameras",
        "zone": "All zones",
        "day": day,
        "day_text": long_date(day),
        "groups": groups,
        "notes": notes,
    }


# ---------- Downloads ----------

def make_csv(report):
    text = io.StringIO()
    writer = csv.writer(text)
    if "groups" in report:
        # Every camera's rows in one file. The first three columns say whose rows they are.
        for number, group in enumerate(report["groups"]):
            if number > 0:
                writer.writerow([])
            writer.writerow(["Analytic", "Camera", "Day"] + group["reports"][0]["columns"])
            for one in group["reports"]:
                writer.writerows([group["title"], one["camera"], one["day"]] + row for row in one["rows"])
    else:
        writer.writerow(report["columns"])
        writer.writerows(report["rows"])
    return "\ufeff" + text.getvalue()  # the mark at the start tells Excel the file is UTF-8


def plain(text):
    """The PDF's built-in font only has Western European letters. Others become "?"."""
    return str(text).encode("latin-1", "replace").decode("latin-1")


class ReportPDF(FPDF):
    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", size=8)
        self.set_text_color(*GREY)
        self.cell(0, 5, "Vision AI by Logic Clutch", new_x=XPos.LMARGIN)
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def make_pdf(report):
    pdf = ReportPDF()
    pdf.set_margins(15, 15)
    pdf.set_auto_page_break(True, margin=20)

    if "groups" in report:
        draw_front_page(pdf, report)
        for group in report["groups"]:
            if group["overview"]:
                draw_overview(pdf, report, group)
            for one in group["reports"]:
                draw_report(pdf, one)
    else:
        draw_report(pdf, report)
    return bytes(pdf.output())


def draw_report(pdf, report):
    """One camera's report, starting on a new page."""
    pdf.add_page()
    draw_top(pdf, report)
    draw_summary(pdf, report)
    draw_charts(pdf, report["charts"])
    draw_table(pdf, "Zone by zone", report["zone_columns"], report["zone_rows"])
    draw_table(pdf, report.get("rows_title", "Hour by hour"), report["columns"], report["rows"])
    if report["picture"]:
        draw_picture(pdf, report["picture_title"], report["picture"])
    draw_notes(pdf, report["notes"])


def draw_front_page(pdf, report):
    """The first page of a report over several cameras says what is inside."""
    pdf.add_page()
    draw_top(pdf, report)
    rows = [[group["title"], one["camera"], one["day_text"]] for group in report["groups"] for one in group["reports"]]
    draw_table(pdf, "In this report", ["Analytic", "Camera", "Day"], rows)
    draw_notes(pdf, report["notes"])


def draw_overview(pdf, report, group):
    """The cameras of one feature side by side."""
    pdf.add_page()
    draw_top(pdf, {**report, "title": f"{group['title']}: cameras side by side"})
    draw_summary(pdf, group["overview"])
    draw_charts(pdf, group["overview"]["charts"])
    draw_table(pdf, "Camera by camera", group["overview"]["columns"], group["overview"]["rows"])


def draw_notes(pdf, notes):
    pdf.ln(6)
    pdf.set_font("Helvetica", size=9)
    pdf.set_text_color(*GREY)
    for note in notes:
        pdf.multi_cell(0, 5, plain(note), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def draw_top(pdf, report):
    pdf.image(str(LOGO), x=15, y=12, h=11)
    pdf.set_xy(100, 12)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*INK)
    pdf.cell(95, 5, "Vision AI", align="R", new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", size=9)
    pdf.set_text_color(*GREY)
    pdf.cell(95, 5, "Passenger analytics for airports", align="R")

    pdf.set_fill_color(*BLUE)
    pdf.rect(15, 27, pdf.epw, 1.5, style="F")

    pdf.set_xy(15, 34)
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(*INK)
    pdf.cell(0, 10, plain(report["title"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", size=10)
    pdf.set_text_color(*GREY)
    made = datetime.now().strftime("%-d %b %Y, %H:%M")
    pdf.cell(0, 6, plain(f"{report['camera']}   |   {report['zone']}   |   {report['day_text']}   |   Made {made}"),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(6)


def draw_summary(pdf, report):
    """The headline numbers, in boxes side by side."""
    gap = 4
    width = (pdf.epw - gap * (len(report["summary"]) - 1)) / len(report["summary"])
    top = pdf.get_y()
    for i, (label, value) in enumerate(report["summary"]):
        left = pdf.l_margin + i * (width + gap)
        pdf.set_fill_color(*FLOOR)
        pdf.rect(left, top, width, 22, style="F")
        pdf.set_fill_color(*BLUE)
        pdf.rect(left, top, width, 1.2, style="F")

        pdf.set_xy(left + 4, top + 4)
        pdf.set_font("Helvetica", size=9)
        pdf.set_text_color(*GREY)
        pdf.cell(width - 8, 5, plain(label))
        pdf.set_xy(left + 4, top + 10)
        pdf.set_font("Helvetica", "B", 15)
        pdf.set_text_color(*INK)
        pdf.cell(width - 8, 8, plain(value))
    pdf.set_y(top + 32)


CHART_ROOM = 78  # how much of the page one row of graphs takes, in mm


def draw_charts(pdf, charts):
    """Two graphs on every row."""
    gap = 8
    width = (pdf.epw - gap) / 2
    for start in range(0, len(charts), 2):
        if pdf.get_y() + CHART_ROOM > pdf.page_break_trigger:
            pdf.add_page()
        top = pdf.get_y()
        for place, chart in enumerate(charts[start:start + 2]):
            draw_chart(pdf, chart, pdf.l_margin + place * (width + gap), top, width)
        pdf.set_y(top + CHART_ROOM)


def draw_chart(pdf, chart, left, top, width):
    """One graph with its title. On paper every graph is drawn as bars, except a graph of dots."""
    series = chart.get("dots") or chart["series"]
    height = 36
    bottom = top + 20 + height

    pdf.set_xy(left, top)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*INK)
    pdf.cell(width, 6, plain(chart["title"]))

    # Which colour is which series
    pdf.set_font("Helvetica", size=8)
    pdf.set_text_color(*GREY)
    pdf.set_xy(left, top + 7)
    for number, one in enumerate(series if len(series) > 1 else []):
        pdf.set_fill_color(*BAR_COLOURS[number % len(BAR_COLOURS)])
        pdf.rect(pdf.get_x(), pdf.get_y() + 1, 2.5, 2.5, style="F")
        pdf.set_x(pdf.get_x() + 4)
        pdf.cell(pdf.get_string_width(plain(one["name"])) + 6, 4.5, plain(one["name"]))

    if "dots" in chart:
        draw_dots(pdf, chart, left, bottom, width, height)
    else:
        draw_bars(pdf, chart, left, bottom, width, height)
    pdf.set_draw_color(*RULE)
    pdf.line(left, bottom, left + width, bottom)


def draw_dots(pdf, chart, left, bottom, width, height):
    """A dot for every point. The line under the graph says what left to right and bottom to top mean."""
    points = [point for group in chart["dots"] for point in group["points"]]
    furthest = max([1] + [across for across, up, words in points])
    highest = max([1] + [up for across, up, words in points])
    for number, group in enumerate(chart["dots"]):
        pdf.set_fill_color(*BAR_COLOURS[number % len(BAR_COLOURS)])
        for across, up, words in group["points"]:
            pdf.ellipse(left + across / furthest * (width - 2), bottom - up / highest * (height - 2) - 2, 2, 2, style="F")

    words = f"Left to right: {furthest:g} {chart['x_unit'].lower()}. Bottom to top: {highest:g} {chart['unit']}."
    pdf.set_text_color(*GREY)
    pdf.set_xy(left, bottom + 1.5)
    pdf.cell(width, 3.5, plain(words if points else "Nothing to show."))


def draw_bars(pdf, chart, left, bottom, width, height):
    """Bars for every label. Several series stand next to each other, each in its own colour."""
    labels, series = chart["labels"], chart["series"]
    highest = max([1] + [value for one in series for value in one["values"]])
    slot = width / max(len(labels), 4)     # a few bars shouldn't be giant
    bar = slot * 0.7 / len(series)
    every = math.ceil(len(labels) / 6)     # with many bars, only some get their label written

    for i, label in enumerate(labels):
        for number, one in enumerate(series):
            value = one["values"][i]
            tall = height * value / highest
            x = left + i * slot + slot * 0.15 + number * bar
            pdf.set_fill_color(*BAR_COLOURS[number % len(BAR_COLOURS)])
            pdf.rect(x, bottom - tall, bar, tall, style="F")
            if bar >= 7:  # room to write the number above the bar
                pdf.set_text_color(*INK)
                pdf.set_xy(x, bottom - tall - 4.5)
                pdf.cell(bar, 4, f"{value:g}", align="C")
        if i % every == 0:
            wide = slot * every
            pdf.set_text_color(*GREY)
            pdf.set_xy(left + i * slot, bottom + 1.5)
            pdf.multi_cell(wide, 3.5, plain(label), align="L" if every > 1 else "C")


def draw_table(pdf, title, columns, rows):
    heading(pdf, title)
    pdf.set_font("Helvetica", size=9)
    pdf.set_text_color(*INK)
    pdf.set_draw_color(*RULE)
    if not rows:  # a day with no vehicles
        pdf.set_text_color(*GREY)
        pdf.cell(0, 6, "Nothing to show.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(8)
        return
    pdf.set_fill_color(255, 255, 255)  # the graphs left the fill colour set
    align = ["RIGHT" if isinstance(value, (int, float)) else "LEFT" for value in rows[0]]  # numbers on the right
    header = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=INK)
    with pdf.table(headings_style=header, borders_layout="HORIZONTAL_LINES",
                   line_height=7, text_align=align) as table:
        table.row([plain(name) for name in columns])
        for row in rows:
            table.row([plain(value) for value in row])
    pdf.ln(8)


def draw_picture(pdf, title, jpeg):
    picture = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    height = pdf.epw * picture.shape[0] / picture.shape[1]
    if pdf.get_y() + height + 14 > pdf.page_break_trigger:
        pdf.add_page()
    heading(pdf, title)
    pdf.image(io.BytesIO(jpeg), x=pdf.l_margin, y=pdf.get_y() + 4, w=pdf.epw)
    pdf.set_y(pdf.get_y() + 4 + height)


def heading(pdf, text, room=30):
    """A small title. Starts a new page if what follows (room, in mm) won't fit."""
    if pdf.get_y() + room > pdf.page_break_trigger:
        pdf.add_page()
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*INK)
    pdf.cell(0, 6, plain(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
