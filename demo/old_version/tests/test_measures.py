"""Small made-up examples where we already know the right answer."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
import measures

LINE = {"y": 100, "x_start": 0, "x_end": 200}
SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]


def person(person_id, x, feet_y):
    return {"id": person_id, "box": [x - 10, feet_y - 40, x + 10, feet_y]}


def walk(*feet, x=50):
    return [[person(1, x, y)] for y in feet]


def directions(frames):
    return [c["direction"] for c in measures.count_footfall(frames, LINE, "feet")]


def test_footfall_counts_both_directions():
    assert directions(walk(140, 120, 80)) == ["up"]
    assert directions(walk(60, 80, 120)) == ["down"]


def test_footfall_counts_a_person_once_per_direction():
    assert directions(walk(120, 80, 120, 80, 120)) == ["up", "down"]


def test_footfall_counts_someone_who_stops_on_the_line():
    assert directions(walk(120, 100, 100, 80)) == ["up"]


def test_footfall_ignores_a_shaking_box():
    assert directions(walk(120, 98, 103, 97, 104, 120)) == []


def test_footfall_ignores_people_beside_the_line():
    assert directions(walk(120, 80, x=300)) == []


def test_ignored_area_is_left_out():
    frames = [[person(1, 50, 50), person(2, 250, 50)]]
    assert measures.remove_ignored(frames, SQUARE, "feet") == [[person(2, 250, 50)]]


def test_dwell_only_counts_time_inside():
    frames = walk(50, 50, 50, 50, 150, 150)
    assert measures.measure_dwell(frames, SQUARE, fps=2, where="feet") == {1: 2.0}


def test_queue_ignores_one_missed_frame():
    two_people = [person(1, 20, 50), person(2, 60, 50)]
    frames = [two_people, two_people, two_people, [], two_people]
    assert measures.measure_queue(frames, SQUARE, fps=3, where="feet") == [2, 2, 2, 2, 2]


def test_queue_alert_waits_and_then_clears():
    lengths = [5, 5, 5, 5, 2, 5]
    alerts = measures.find_queue_alerts(lengths, people_limit=5, seconds=3, fps=1)
    assert alerts == [False, False, True, True, False, False]


def test_heatmap_is_hottest_where_people_stand():
    heat = measures.make_heatmap(walk(150, 150, 150), 300, 200, "feet")
    assert heat[150, 50] == 1
    assert heat[20, 280] < 0.01


def test_heatmap_with_nobody_is_empty():
    assert measures.make_heatmap([[], []], 100, 100, "feet").max() == 0
