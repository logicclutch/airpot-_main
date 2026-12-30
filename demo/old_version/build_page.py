"""Fill the dashboard with the latest videos and numbers.

Run track.py and analyze.py on both clips first, then: python build_page.py
Open dashboard/index.html to see it.
"""
import json
import shutil

from analyze import HERE, load_clip, measure_clip

CONCOURSE = "airport_concourse"
QUEUE = "airport_security_queue"


def measure(clip):
    settings, tracks = load_clip(clip)
    results = measure_clip(tracks["frames"], tracks["fps"], tracks["width"], tracks["height"], settings)
    summary = json.loads((HERE / "output" / f"{clip}_results.json").read_text())
    return tracks["fps"], results, summary


def concourse_data():
    fps, results, summary = measure(CONCOURSE)
    crossings = [{"second": c["frame"] / fps, "direction": c["direction"]} for c in results["crossings"]]
    return {
        "length": summary["video_seconds"],
        "crossings": crossings,
        "dwell": summary["dwell_seconds_per_person"],
    }


def queue_data():
    fps, results, summary = measure(QUEUE)
    return {
        "fps": fps,
        "people": results["queue"],
        "alerts": results["alerts"],
        "rule": summary["alert_rule"],
        "longest": summary["longest_queue"],
        "alert_seconds": summary["alert_seconds"],
    }


def main():
    dashboard = HERE / "dashboard"
    for name in [f"{CONCOURSE}_demo.mp4", f"{CONCOURSE}_heatmap.jpg", f"{QUEUE}_demo.mp4"]:
        shutil.copy(HERE / "output" / name, dashboard / name)

    data = {"concourse": concourse_data(), "queue": queue_data()}
    (dashboard / "data.js").write_text(f"const DATA = {json.dumps(data)};\n")
    print("Ready: open dashboard/index.html")


if __name__ == "__main__":
    main()
