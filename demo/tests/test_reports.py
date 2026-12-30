"""Small made-up examples for the Reports page."""
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

sys.path.append(str(Path(__file__).resolve().parent.parent))
import reports


def at(hour, minute=0, second=0):
    return datetime(2026, 12, 18, hour, minute, second).timestamp()


def person(person_id, x, feet_y):
    return {"id": person_id, "box": [x - 10, feet_y - 40, x + 10, feet_y]}


def test_times_are_easy_to_read():
    assert reports.as_time(42) == "42 s"
    assert reports.as_time(125) == "2 min 5 s"
    assert reports.hour_label(9) == "09:00 - 10:00"


def test_frames_are_split_into_hours():
    frames = [(at(9, 10), ["a"]), (at(9, 50), ["b"]), (at(11, 5), ["c"])]
    hours = [(hour, people) for hour, times, people in reports.by_hour(frames)]
    assert hours == [(9, [["a"], ["b"]]), (11, [["c"]])]  # each frame keeps its own list of people


def test_pictures_a_second_comes_from_the_gaps():
    assert reports.pictures_a_second([0, 0.5, 1.0, 1.5]) == 2
    assert reports.pictures_a_second([0]) == 1


LOW_LINE = {"name": "Gate", "line": [[0, 100], [200, 100]], "in_name": "In", "out_name": "Out"}
HIGH_LINE = {"name": "Shop", "line": [[0, 60], [200, 60]], "in_name": "In", "out_name": "Out"}


def test_footfall_report_adds_up_each_hour_and_zone():
    walking_out = [[person(1, 50, 140)], [person(1, 50, 80)]]  # going up the picture counts as "out"
    hours = [(9, [], walking_out), (10, [], [])]
    settings = {"person_point": "feet", "zones": [LOW_LINE, HIGH_LINE]}

    report = reports.footfall_report(hours, settings, settings["zones"])
    assert report["rows"] == [
        ["09:00 - 10:00", "Gate", 0, 1, 1],
        ["09:00 - 10:00", "Shop", 0, 0, 0],  # the person stopped before the higher line
        ["10:00 - 11:00", "Gate", 0, 0, 0],
        ["10:00 - 11:00", "Shop", 0, 0, 0],
    ]
    assert report["zone_rows"] == [["Gate", 0, 1, 1], ["Shop", 0, 0, 0]]
    assert ("Busiest line", "Gate") in report["summary"]
    assert report["compare"] == ("People crossing", {"In": 0, "Out": 1})

    charts = {chart["title"]: chart for chart in report["charts"]}
    assert charts["People crossing by hour"]["labels"] == ["09:00", "10:00"]
    assert charts["People crossing by hour"]["series"] == [{"name": "People", "values": [1, 0]}]
    assert charts["In and out"]["series"] == [{"name": "People", "values": [0, 1]}]
    assert charts["People crossing by line"]["labels"] == ["Gate", "Shop"]


def test_queue_report_uses_each_zone_rule():
    left = {"name": "Left", "area": [[0, 0], [100, 0], [100, 100], [0, 100]], "people": 2, "seconds": 1}
    right = {"name": "Right", "area": [[200, 0], [300, 0], [300, 100], [200, 100]], "people": 1, "seconds": 1}
    two_on_left = [person(1, 20, 50), person(2, 60, 50)]
    hours = [(9, [0, 1, 2], [two_on_left] * 3)]  # one picture a second, nobody on the right
    settings = {"person_point": "feet", "zones": [left, right]}

    report = reports.queue_report(hours, settings, settings["zones"])
    assert report["zone_rows"] == [["Left", "2 people for 1 s", 2, 3], ["Right", "1 people for 1 s", 0, 0]]

    # Three pictures, one a second, so the graph through the day has three points and a line for each zone
    through_the_day = report["charts"][0]
    assert through_the_day["title"] == "Queue length through the day"
    assert through_the_day["series"] == [{"name": "Left", "values": [2, 2, 2]}, {"name": "Right", "values": [0, 0, 0]}]

    # Two zones watched for three seconds each: Left was over its limit all the time, Right was empty
    charts = {chart["title"]: chart for chart in report["charts"]}
    assert charts["Time over the limit"]["series"] == [{"name": "Time", "values": [3, 3]}]
    assert charts["Time at each queue length"]["series"] == [{"name": "Time", "values": [3, 3, 0, 0, 0]}]


def test_a_long_day_is_drawn_as_about_thirty_points():
    every_second = {}
    reports.add_up(every_second, range(120), [4] * 60 + [8] * 60)  # two minutes, one picture a second
    chart = reports.time_chart("People in view through the day", {"People": every_second})
    assert len(chart["labels"]) == 30
    assert chart["series"][0]["values"][0] == 4 and chart["series"][0]["values"][-1] == 8


def test_stays_are_counted_in_groups():
    assert reports.count_in_groups([3, 12, 25, 45, 200, 900], reports.STAY_GROUPS) == [1, 2, 1, 1, 1]


def test_queue_lengths_are_counted_in_groups():
    assert reports.count_in_groups([0, 0, 1, 2, 3, 10, 11], reports.QUEUE_GROUPS) == [2, 2, 1, 1, 1]


def test_every_stay_keeps_the_time_it_began():
    # Person 1 is there for all three pictures, person 2 only for the last one
    seconds_so_far = [{1: 1.0}, {1: 2.0}, {1: 3.0, 2: 1.0}]
    assert reports.stays_with_start(seconds_so_far, [100, 101, 102], minimum=0) == [(100, 3.0), (102, 1.0)]
    assert reports.stays_with_start(seconds_so_far, [100, 101, 102], minimum=2) == [(100, 3.0)]


def test_empty_graphs_are_left_out_but_dots_are_kept():
    dots = reports.dot_chart("Visits: when and how long", {"Gate": [(at(9, 0, 5), 40)]})
    no_dots = reports.dot_chart("Visits: when and how long", {"Gate": []})
    bars = reports.make_chart("Visitors by hour", ["09:00"], {"Visitors": [3]})
    no_bars = reports.make_chart("Visitors by hour", [], {"Visitors": []})
    assert [reports.has_something(chart) for chart in (dots, no_dots, bars, no_bars)] == [True, False, True, False]


def test_a_graph_of_dots_counts_from_the_first_stay():
    start = at(9, 0, 5)
    chart = reports.dot_chart("Visits: when and how long", {"Shop": [(start, 12), (start + 20, 40)], "Gate": []})
    assert chart["types"] == ["dots"]
    assert chart["x_unit"] == "Seconds after 09:00:05"
    assert chart["dots"] == [{"name": "Shop", "points": [[0, 12, "09:00:05"], [20, 40, "09:00:25"]]},
                             {"name": "Gate", "points": []}]

    # Over more than half an hour, across is in minutes
    long_day = reports.dot_chart("Visits", {"Shop": [(start, 12), (start + 3600, 40)]})
    assert long_day["x_unit"] == "Minutes after 09:00:05"
    assert long_day["dots"][0]["points"][1][0] == 60


def test_the_view_is_cut_into_blocks_with_shares():
    counts = np.zeros((30, 50), np.float32)
    counts[0, 0] = 3      # top, far left
    counts[29, 49] = 1    # bottom, far right
    chart = reports.view_grid("Busiest parts of the view", counts)
    assert chart["labels"] == ["Far left", "Left", "Centre", "Right", "Far right"]
    assert chart["series"] == [{"name": "Top", "values": [75.0, 0.0, 0.0, 0.0, 0.0]},
                               {"name": "Middle", "values": [0.0, 0.0, 0.0, 0.0, 0.0]},
                               {"name": "Bottom", "values": [0.0, 0.0, 0.0, 0.0, 25.0]}]


def test_a_report_can_be_for_one_zone():
    info = {"footfall": {"person_point": "feet", "zones": [LOW_LINE, HIGH_LINE]}}
    assert reports.chosen_zones(info, "footfall", None) == [LOW_LINE, HIGH_LINE]
    assert reports.chosen_zones(info, "footfall", "Shop") == [HIGH_LINE]
    with pytest.raises(ValueError):
        reports.chosen_zones(info, "footfall", "Removed zone")


def test_heatmap_zones_left_out_are_not_reported():
    shown = {"name": "Floor", "area": [[0, 0], [1, 0], [1, 1]], "leave_out": False}
    hidden = {"name": "Screen", "area": [[0, 0], [1, 0], [1, 1]], "leave_out": True}
    info = {"heatmap": {"zones": [shown, hidden]}}
    assert reports.chosen_zones(info, "heatmap", None) == [shown]


def example_report(camera="Gate 4 café", went_in=3):
    return {
        "title": "Footfall report", "camera": camera, "zone": "All zones",
        "day": "2026-12-18", "day_text": "18 December 2026",
        "summary": [("In", went_in), ("Out", 1)],
        "columns": ["Hour", "Zone", "In", "Out"], "rows": [["09:00 - 10:00", "Gate", went_in, 1]],
        "zone_columns": ["Zone", "In", "Out"], "zone_rows": [["Gate", went_in, 1]],
        "charts": [reports.hour_chart("People crossing by hour", "People", [(9, went_in + 1)]),
                   reports.make_chart("In and out", ["In", "Out"], {"People": [went_in, 1]}, ("ring", "bars"))],
        "compare": ("People crossing", {"In": went_in, "Out": 1}),
        "picture": None, "notes": ["Counts are approximate."],
    }


def example_of_two_cameras():
    """What reports.build_all gives for two cameras and one feature."""
    both = [example_report("Gate 4"), example_report("Food court", went_in=9)]
    group = {"feature": "footfall", "title": "Footfall", "reports": both, "overview": reports.side_by_side(both)}
    return {"title": "Footfall report", "camera": "All cameras", "zone": "All zones",
            "day": "2026-12-18", "day_text": "18 December 2026", "groups": [group], "notes": []}


def test_cameras_are_put_side_by_side():
    overview = reports.side_by_side([example_report("Gate 4"), example_report("Food court", went_in=9)])
    assert overview["summary"] == [("Cameras", 2), ("Busiest camera", "Food court")]
    assert overview["columns"] == ["Camera", "Day", "In", "Out"]
    assert overview["rows"] == [["Gate 4", "18 December 2026", 3, 1], ["Food court", "18 December 2026", 9, 1]]

    chart = overview["charts"][0]
    assert chart["title"] == "People crossing by camera"
    assert chart["labels"] == ["Gate 4", "Food court"]
    assert chart["series"] == [{"name": "In", "values": [3, 9]}, {"name": "Out", "values": [1, 1]}]


def test_one_csv_and_one_pdf_hold_every_camera():
    report = example_of_two_cameras()
    lines = reports.make_csv(report).splitlines()
    assert lines[0] == "\ufeffAnalytic,Camera,Day,Hour,Zone,In,Out"
    assert lines[1:] == ["Footfall,Gate 4,2026-12-18,09:00 - 10:00,Gate,3,1",
                         "Footfall,Food court,2026-12-18,09:00 - 10:00,Gate,9,1"]
    assert reports.make_pdf(report).startswith(b"%PDF")


def test_csv_opens_in_excel_with_the_right_letters():
    text = reports.make_csv(example_report())
    assert text.startswith("\ufeffHour,Zone,In,Out")
    assert "09:00 - 10:00,Gate,3,1" in text


def test_pdf_is_made_even_with_unusual_letters():
    report = example_report()
    report["camera"] = "Terminal 2 — 北"  # the PDF font can't draw these, so they become "?"
    assert reports.make_pdf(report).startswith(b"%PDF")
