"""Small made-up examples for the dashboard numbers."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
import results

LEFT = [[0, 0], [100, 0], [100, 100], [0, 100]]
RIGHT = [[200, 0], [300, 0], [300, 100], [200, 100]]


def person(person_id, x, feet_y):
    return {"id": person_id, "box": [x - 10, feet_y - 40, x + 10, feet_y]}


def test_dashboard_gives_numbers_for_each_zone():
    one_left_two_right = [person(1, 50, 50), person(2, 250, 50), person(3, 260, 60)]
    tracks = {"fps": 1, "frames": [one_left_two_right] * 4}
    info = {
        "features": ["queue", "heatmap"],
        "queue": {"person_point": "feet", "zones": [
            {"name": "Left", "area": LEFT, "people": 1, "seconds": 2},
            {"name": "Right", "area": RIGHT, "people": 3, "seconds": 2},
        ]},
        "heatmap": {"spread": 30, "strength": 65, "person_point": "feet", "zones": [
            {"name": "Left", "area": LEFT, "leave_out": False},
            {"name": "Right", "area": RIGHT, "leave_out": True},
        ]},
    }
    numbers = results.summary(info, tracks)

    assert numbers["people_now"] == 3
    assert [(q["name"], q["now"], q["alert_now"]) for q in numbers["queue"]] == [("Left", 1, True), ("Right", 2, False)]
    # The right zone is left out of the heatmap, so only the person on the left is counted
    assert numbers["heatmap"] == [{"name": "Left", "average": 1.0, "share": 100}]
    assert "footfall" not in numbers


def test_people_over_time_is_cut_into_equal_steps():
    one, three = [person(1, 50, 50)], [person(1, 50, 50), person(2, 60, 50), person(3, 70, 50)]
    frames = [one] * 80 + [three] * 80  # 160 frames at 2 a second: 80 seconds, drawn as 40 steps of 4 frames
    trend = results.people_over_time(frames, 2)
    assert len(trend) == 40
    assert trend[0] == {"seconds": 0, "people": 1}
    assert trend[-1] == {"seconds": 78, "people": 3}
    assert results.people_over_time([], 2) == []
