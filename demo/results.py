"""The numbers for each zone, worked out from the tracked people.

Used by the feature pages and the dashboard. "tracks" is track.py's file,
or the last few minutes of a live camera. Every function gives one result per zone,
in the same order as the zones in the settings.
Number plates are worked out from the vehicles in plates.py instead.
"""
import math
import statistics

import anpr
import measures


def measured_zones(settings):
    """Heatmap zones can be left out of the picture. All the others are measured."""
    return [zone for zone in settings["zones"] if not zone.get("leave_out")]


def without_left_out(frames, settings):
    areas = [zone["area"] for zone in settings["zones"] if zone.get("leave_out")]
    return measures.leave_out(frames, areas, settings["person_point"])


def footfall(tracks, settings):
    return [{"name": zone["name"],
             "crossings": measures.count_footfall(tracks["frames"], zone["line"], settings["person_point"])}
            for zone in settings["zones"]]


def dwell(tracks, settings):
    results = []
    for zone in settings["zones"]:
        inside = measures.find_inside(tracks["frames"], zone["area"], settings["person_point"])
        so_far = measures.measure_dwell(inside, tracks["fps"])
        totals = measures.total_dwell(so_far, settings["minimum_seconds"])
        results.append({"name": zone["name"], "so_far": so_far, "totals": totals})
    return results


def queue(tracks, settings):
    results = []
    for zone in settings["zones"]:
        inside = measures.find_inside(tracks["frames"], zone["area"], settings["person_point"])
        lengths = measures.measure_queue(inside, tracks["fps"])
        alerts = measures.find_queue_alerts(lengths, zone["people"], zone["seconds"], tracks["fps"])
        results.append({"name": zone["name"], "inside": inside, "lengths": lengths, "alerts": alerts})
    return results


def heatmap(tracks, settings):
    """How busy each zone was: the average number of people in it, and its share of everyone seen."""
    frames = without_left_out(tracks["frames"], settings)
    everyone = sum(len(people) for people in frames) or 1
    results = []
    for zone in measured_zones(settings):
        inside = measures.find_inside(frames, zone["area"], settings["person_point"])
        in_zone = sum(len(ids) for ids in inside)
        results.append({"name": zone["name"],
                        "average": round(in_zone / max(len(frames), 1), 1),
                        "share": round(in_zone / everyone * 100)})
    return results


# ---------- Number plates ----------

def zone_of(vehicle, zones):
    """The number of the zone a vehicle was seen in most, or None if it was never in one."""
    counts = [sum(measures.is_inside((x, y), zone["area"]) for _, x, y in vehicle["path"]) for zone in zones]
    most = max(counts)
    return counts.index(most) if most else None


def number_plates(vehicles, settings):
    """For each zone, its vehicles: when each plate came in, when it left and how long it stayed.
    A plate seen twice, like a car that drops someone off and comes back, is one stay."""
    watched = anpr.watchlist(settings["watchlist"])
    longest = settings["longest_minutes"] * 60
    seen_in = [{} for _ in settings["zones"]]  # for each zone: plate -> its vehicles
    for vehicle in vehicles:
        zone = zone_of(vehicle, settings["zones"])
        if zone is not None:
            seen_in[zone].setdefault(vehicle["plate"], []).append(vehicle)

    results = []
    for zone, plates in zip(settings["zones"], seen_in):
        rows = []
        for plate, seen in plates.items():
            came = min(vehicle["first"] for vehicle in seen)
            left = max(vehicle["last"] for vehicle in seen)
            rows.append({"plate": plate, "sure": any(vehicle["sure"] for vehicle in seen),
                         "came": came, "left": left, "seconds": round(left - came, 1), "passes": len(seen),
                         "photo": seen[-1]["photo"], "watched": anpr.is_watched(plate, watched),
                         "path": [point for vehicle in seen for point in vehicle["path"]],
                         "too_long": left - came > longest})
        rows.sort(key=lambda row: row["came"])
        results.append({"name": zone["name"], "vehicles": rows})
    return results


# ---------- Dashboard ----------

TREND_STEPS = 40


def people_over_time(frames, fps):
    """The average number of people in view, in at most 40 equal steps. Used to draw a chart."""
    step = max(1, math.ceil(len(frames) / TREND_STEPS))
    trend = []
    for start in range(0, len(frames), step):
        people = [len(frame) for frame in frames[start:start + step]]
        trend.append({"seconds": round(start / fps), "people": round(statistics.mean(people), 1)})
    return trend


def summary(info, tracks, vehicles=()):
    """The headline numbers of one camera. For a live camera they cover the last few minutes."""
    frames = tracks["frames"]
    fps = tracks["fps"]
    numbers = {"people_now": len(frames[-1]) if frames else 0, "seconds": round(len(frames) / fps),
               "trend": people_over_time(frames, fps)}

    if "footfall" in info["features"]:
        numbers["footfall"] = []
        for zone, result in zip(info["footfall"]["zones"], footfall(tracks, info["footfall"])):
            went_in = sum(crossing["direction"] == "in" for crossing in result["crossings"])
            numbers["footfall"].append({"name": zone["name"], "in_name": zone["in_name"], "in": went_in,
                                        "out_name": zone["out_name"], "out": len(result["crossings"]) - went_in})

    if "dwell" in info["features"]:
        numbers["dwell"] = []
        for result in dwell(tracks, info["dwell"]):
            totals = result["totals"]
            numbers["dwell"].append({"name": result["name"],
                                     "now": len(result["so_far"][-1]) if frames else 0,
                                     "visitors": len(totals),
                                     "average": round(statistics.mean(totals), 1) if totals else 0,
                                     "longest": totals[0] if totals else 0})

    if "queue" in info["features"]:
        numbers["queue"] = []
        for zone, result in zip(info["queue"]["zones"], queue(tracks, info["queue"])):
            lengths, alerts = result["lengths"], result["alerts"]
            numbers["queue"].append({"name": zone["name"],
                                     "now": lengths[-1] if frames else 0,
                                     "longest": max(lengths, default=0),
                                     "limit": zone["people"],
                                     "alert_now": alerts[-1] if frames else False,
                                     "alert_seconds": round(sum(alerts) / fps),
                                     "rule": f"{zone['people']} people for {zone['seconds']:g} s"})

    if "heatmap" in info["features"]:
        numbers["heatmap"] = heatmap(tracks, info["heatmap"])

    if "anpr" in info["features"]:
        numbers["anpr"] = []
        for zone in number_plates(vehicles, info["anpr"]):
            rows = zone["vehicles"]
            numbers["anpr"].append({"name": zone["name"], "vehicles": len(rows),
                                    "watched": [row["plate"] for row in rows if row["watched"]],
                                    "too_long": [row["plate"] for row in rows if row["too_long"]],
                                    "latest": [row["plate"] for row in rows[-3:]]})
    return numbers
