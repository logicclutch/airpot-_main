"""Small made-up examples where we already know the right answer."""
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))
import measures

START, END = [0, 100], [200, 100]
SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]


def person(person_id, x, feet_y):
    return {"id": person_id, "box": [x - 10, feet_y - 40, x + 10, feet_y]}


def walk(*feet, x=50):
    return [[person(1, x, y)] for y in feet]


def directions(frames, start=START, end=END):
    return [c["direction"] for c in measures.count_footfall(frames, [start, end], "feet")]


def test_footfall_counts_both_directions():
    assert directions(walk(140, 120, 80)) == ["out"]
    assert directions(walk(60, 80, 120)) == ["in"]


def test_swapping_the_line_ends_swaps_the_directions():
    assert directions(walk(60, 80, 120), start=END, end=START) == ["out"]


def test_footfall_works_with_an_upright_line():
    frames = [[person(1, x, 50)] for x in (60, 80, 120, 140)]
    assert directions(frames, start=[100, 0], end=[100, 100]) == ["out"]


def test_footfall_counts_a_person_once_per_direction():
    assert directions(walk(80, 120, 80, 120, 80)) == ["in", "out"]


def test_footfall_counts_someone_who_stops_on_the_line():
    assert directions(walk(120, 100, 100, 80)) == ["out"]


def test_footfall_ignores_a_shaking_box():
    assert directions(walk(120, 98, 103, 97, 104, 120)) == []


def test_footfall_ignores_people_beside_the_line():
    assert directions(walk(120, 80, x=300)) == []


def test_dwell_counts_time_inside_only():
    inside = measures.find_inside(walk(50, 50, 50, 150, 150), SQUARE, "feet")
    so_far = measures.measure_dwell(inside, fps=2)
    assert so_far == [{1: 0.5}, {1: 1.0}, {1: 1.5}, {}, {}]
    assert measures.total_dwell(so_far, minimum=1) == [1.5]
    assert measures.total_dwell(so_far, minimum=2) == []


def test_queue_ignores_one_missed_frame():
    assert measures.measure_queue([[1, 2], [1, 2], [1, 2], [], [1, 2]], fps=3) == [2, 2, 2, 2, 2]


def test_queue_alert_waits_and_then_clears():
    alerts = measures.find_queue_alerts([5, 5, 5, 5, 2, 5], people_limit=5, seconds=3, fps=1)
    assert alerts == [False, False, True, True, False, False]


def test_queue_works_for_a_slow_live_camera():
    # A busy Mac can manage less than one picture a second from a live camera
    assert measures.measure_queue([[1], [1, 2], []], fps=0.4) == [1, 2, 0]
    alerts = measures.find_queue_alerts([5, 2], people_limit=5, seconds=0, fps=0.4)
    assert alerts == [True, False]


def test_heatmap_is_hottest_where_people_stand():
    heat = measures.make_heatmap(walk(150, 150, 150), 300, 200, "feet")
    assert heat[150, 50] == 1
    assert heat[20, 280] < 0.01


def test_heatmap_with_nobody_is_empty():
    assert measures.make_heatmap([[], []], 100, 100, "feet").max() == 0


def test_heat_layer_over_a_photo_looks_like_the_painted_heatmap():
    heat = measures.make_heatmap(walk(150, 150, 150), 300, 200, "feet")
    photo = np.full((200, 300, 3), 90, np.uint8)
    layer = measures.heat_layer(heat, strength=65)
    assert layer.shape == (200, 300, 4)
    assert layer[20, 280, 3] == 0  # nobody there, so the video shows through
    cover = layer[..., 3:] / 255  # what the browser does when it lays the layer over the video
    laid_over = photo * (1 - cover) + layer[..., :3] * cover
    assert np.abs(laid_over - measures.paint_heatmap(photo, heat, 65)).max() <= 2


def test_heatmap_can_leave_out_areas():
    frames = [[person(1, 50, 50), person(2, 250, 50), person(3, 450, 50)]]
    other_square = [[400, 0], [500, 0], [500, 100], [400, 100]]
    assert measures.leave_out(frames, [SQUARE, other_square], "feet") == [[person(2, 250, 50)]]
    assert measures.leave_out(frames, [], "feet") == frames


# A line with a bend:  down from (100, 0) to (100, 100), then right to (200, 100)
BENT_LINE = [[100, 0], [100, 100], [200, 100]]


def bent_directions(*places):
    frames = [[person(1, x, y)] for x, y in places]
    return [c["direction"] for c in measures.count_footfall(frames, BENT_LINE, "feet")]


def test_bent_line_counts_on_both_pieces():
    assert bent_directions((150, 50), (50, 50)) == ["in"]
    assert bent_directions((150, 50), (150, 150)) == ["in"]
    assert bent_directions((150, 150), (150, 50)) == ["out"]


def test_bent_line_counts_at_the_corner():
    assert bent_directions((130, 70), (70, 130)) == ["in"]


def test_walking_around_a_bent_line_is_not_a_crossing():
    assert bent_directions((50, 50), (50, 150), (150, 150), (250, 150), (250, 50), (150, 50)) == []


def test_cutting_past_a_bend_is_not_a_crossing():
    assert bent_directions((80, 60), (140, 130)) == []


def test_area_can_have_any_shape():
    l_shape = [[0, 0], [100, 0], [100, 50], [50, 50], [50, 100], [0, 100]]
    frames = [[person(1, 25, 75), person(2, 75, 75)]]
    assert measures.find_inside(frames, l_shape, "feet") == [[1]]
