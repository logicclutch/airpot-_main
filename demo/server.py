"""The dashboard's server. It runs on this Mac only.

Start: python server.py
Then open http://localhost:8100
"""
import json
import math
import re
import time
from datetime import date
from typing import Annotated, Literal

import cv2
import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import auth
import live
import measures
import plates
import reports
import results
import videos

app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

COOKIE = "session"
# The sign-in page and what it needs to draw itself. Everything else is for signed-in people.
OPEN_TO_ALL = ("/login.html", "/login.js", "/style.css", "/logo.png", "/flight.jpg", "/fonts/",
               "/api/session", "/api/login", "/api/first-user")


@app.middleware("http")
async def only_signed_in(request, call_next):
    path = request.url.path
    if path.startswith(OPEN_TO_ALL) or auth.who(request.cookies.get(COOKIE)):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Please sign in."}, status_code=401)
    return RedirectResponse("/login.html")


@app.middleware("http")
async def check_for_new_files(request, call_next):
    """Make the browser ask for the latest page, so it never shows an old one."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response


# ---------- What the dashboard is allowed to send ----------

Feature = Literal["footfall", "heatmap", "dwell", "queue", "anpr"]
ALL = "all"  # on the Reports page: every camera, or every analytic
ReportFeature = Literal["footfall", "heatmap", "dwell", "queue", "anpr", "all"]
PersonPoint = Literal["feet", "middle"]
Point = tuple[int, int]
Line = Annotated[list[Point], Field(min_length=2, max_length=30)]
Area = Annotated[list[Point], Field(min_length=3, max_length=30)]
Name = Annotated[str, Field(min_length=1, max_length=60)]


class NewVideo(BaseModel):
    title: Name
    path: Annotated[str, Field(min_length=1)]
    note: Annotated[str, Field(max_length=100)] = ""
    features: list[Feature]
    seconds: Annotated[int, Field(ge=0)] = 0  # 0 means the whole video
    detail: Literal["best", "fast"] = "best"
    live: bool = False  # for an RTSP camera: watch it live instead of recording a clip
    side: str = ""      # North, South, East, West, or "" for no zone


class NewTitle(BaseModel):
    title: Name


class NewSide(BaseModel):
    side: str


Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=100)]


class SignIn(BaseModel):
    email: Email
    password: Annotated[str, Field(min_length=1, max_length=200)]


class FirstUser(BaseModel):
    name: Name
    email: Email
    password: Annotated[str, Field(min_length=8, max_length=200)]


# Each feature has a list of zones. A zone has a name, its own line or area, and maybe its own rule.

class FootfallZone(BaseModel):
    name: Name
    line: Line
    in_name: Name
    out_name: Name


class AreaZone(BaseModel):
    name: Name
    area: Area


class HeatmapZone(AreaZone):
    leave_out: bool = False  # for a screen, a poster or a mirror


class QueueZone(AreaZone):
    people: Annotated[int, Field(ge=1)]
    seconds: Annotated[float, Field(ge=0)]


def zones(kind):
    return Annotated[list[kind], Field(min_length=1, max_length=20)]


class FootfallSettings(BaseModel):
    person_point: PersonPoint
    zones: zones(FootfallZone)


class HeatmapSettings(BaseModel):
    spread: Annotated[int, Field(ge=5, le=80)]
    strength: Annotated[int, Field(ge=20, le=90)]
    person_point: PersonPoint
    zones: zones(HeatmapZone)


class DwellSettings(BaseModel):
    minimum_seconds: Annotated[float, Field(ge=0)]
    person_point: PersonPoint
    zones: zones(AreaZone)


class QueueSettings(BaseModel):
    person_point: PersonPoint
    zones: zones(QueueZone)


class AnprSettings(BaseModel):
    watchlist: Annotated[str, Field(max_length=2000)] = ""  # plates, one per line or split by commas
    longest_minutes: Annotated[float, Field(gt=0)]
    zones: zones(AreaZone)


# ---------- Helpers ----------

def get_info(video_id):
    info = videos.load_all().get(video_id)
    if info is None:
        raise HTTPException(404, "This camera is not on the list.")
    return info


def get_tracks(video_id, start=None, upto=None):
    """Everyone's position. A live camera page says which frames it wants, so they match its picture."""
    get_info(video_id)
    if not videos.is_ready(video_id):
        raise HTTPException(409, "This camera is not ready yet.")
    if video_id in live.cameras:
        return live.cameras[video_id].tracks(start, upto)
    return json.loads(videos.tracks_file(video_id).read_text())


def get_vehicles(video_id):
    """The vehicles read: all of a recorded video, or today's for a live camera."""
    info = get_info(video_id)
    if not videos.is_ready(video_id):
        raise HTTPException(409, "This camera is not ready yet.")
    if info.get("live"):
        return plates.read_live_day(video_id, date.today().isoformat())
    return plates.read_recorded(video_id)


def jpeg(picture):
    return Response(picture, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


# ---------- Videos ----------

@app.get("/api/videos")
def list_videos():
    result = []
    for video_id, info in videos.load_all().items():
        info.pop("source", None)  # it can hold a camera password, and the pages don't need it
        camera = live.cameras.get(video_id)
        result.append({**info, "id": video_id, "ready": videos.is_ready(video_id),
                       "progress": videos.progress.get(video_id), "problem": camera and camera.problem})
    return result


@app.post("/api/videos")
def add_video(new: NewVideo):
    try:
        video_id = videos.add_video(new.title, new.path, new.note, new.features, new.seconds, new.detail, new.live, new.side)
    except ValueError as error:
        raise HTTPException(400, str(error))
    return {"id": video_id}


@app.delete("/api/videos/{video_id}")
def remove_video(video_id: str):
    get_info(video_id)
    videos.remove_video(video_id)


@app.put("/api/videos/{video_id}/title")
def rename_video(video_id: str, new: NewTitle):
    get_info(video_id)
    try:
        videos.rename_video(video_id, new.title)
    except ValueError as error:
        raise HTTPException(400, str(error))


@app.put("/api/videos/{video_id}/side")
def set_side(video_id: str, new: NewSide):
    """Puts a camera in the North, South, East or West zone of the airport."""
    get_info(video_id)
    try:
        videos.set_side(video_id, new.side)
    except ValueError as error:
        raise HTTPException(400, str(error))


@app.put("/api/videos/{video_id}/features")
def save_features(video_id: str, features: list[Feature]):
    info = get_info(video_id)
    videos.change(video_id, {"features": features})
    if "width" in info:  # a camera made before ANPR existed has no ANPR settings yet
        videos.add_missing_settings(video_id, info, info["width"], info["height"])
    if video_id in live.cameras:
        live.cameras[video_id].reads_plates = "anpr" in features
    elif videos.needs_plates(video_id, {**info, "features": features}) and video_id not in videos.progress:
        videos.wait_in_line(video_id)  # read the plates of a video that is already tracked


# ---------- Settings, one address for each feature ----------

def save_settings(video_id, feature, settings):
    get_info(video_id)
    names = [zone.name.strip().lower() for zone in settings.zones]
    if len(set(names)) < len(names):
        raise HTTPException(400, "Two zones have the same name. Give each zone its own name.")
    videos.change(video_id, {feature: settings.model_dump()})


@app.put("/api/videos/{video_id}/settings/footfall")
def save_footfall(video_id: str, settings: FootfallSettings):
    for zone in settings.zones:
        if sum(math.dist(a, b) for a, b in zip(zone.line, zone.line[1:])) < 20:
            raise HTTPException(400, f"The line of {zone.name} is too short.")
    save_settings(video_id, "footfall", settings)


@app.put("/api/videos/{video_id}/settings/heatmap")
def save_heatmap(video_id: str, settings: HeatmapSettings):
    if all(zone.leave_out for zone in settings.zones):
        raise HTTPException(400, "Keep at least one zone that is not left out.")
    save_settings(video_id, "heatmap", settings)


@app.put("/api/videos/{video_id}/settings/dwell")
def save_dwell(video_id: str, settings: DwellSettings):
    save_settings(video_id, "dwell", settings)


@app.put("/api/videos/{video_id}/settings/queue")
def save_queue(video_id: str, settings: QueueSettings):
    save_settings(video_id, "queue", settings)


@app.put("/api/videos/{video_id}/settings/anpr")
def save_anpr(video_id: str, settings: AnprSettings):
    save_settings(video_id, "anpr", settings)


# ---------- Results ----------

@app.get("/api/videos/{video_id}/people")
def people(video_id: str):
    tracks = get_tracks(video_id)
    camera = live.cameras.get(video_id)
    # "first" is the number of the first frame. Only a live camera drops old frames.
    return {"fps": tracks["fps"], "frames": tracks["frames"], "first": tracks.get("first", 0),
            "problem": camera and camera.problem}


@app.get("/api/videos/{video_id}/picture.jpg")
def picture(video_id: str, number: int):
    """One recent picture from a live camera."""
    get_info(video_id)
    camera = live.cameras.get(video_id)
    found = camera and camera.picture(number)
    if not found:
        raise HTTPException(404, "That picture is not kept any more.")
    return jpeg(found)


@app.get("/api/videos/{video_id}/footfall")
def footfall(video_id: str, start: int | None = None, upto: int | None = None):
    return results.footfall(get_tracks(video_id, start, upto), get_info(video_id)["footfall"])


@app.get("/api/videos/{video_id}/dwell")
def dwell(video_id: str, start: int | None = None, upto: int | None = None):
    return results.dwell(get_tracks(video_id, start, upto), get_info(video_id)["dwell"])


@app.get("/api/videos/{video_id}/queue")
def queue(video_id: str, start: int | None = None, upto: int | None = None):
    return results.queue(get_tracks(video_id, start, upto), get_info(video_id)["queue"])


@app.get("/api/videos/{video_id}/anpr")
def number_plates(video_id: str):
    return results.number_plates(get_vehicles(video_id), get_info(video_id)["anpr"])


@app.get("/api/videos/{video_id}/plates/{photo}.jpg")
def plate_photo(video_id: str, photo: str):
    """The photo of one vehicle."""
    path = plates.photo_file(video_id, get_info(video_id).get("live"), photo)
    if not photo.isdigit() or not path.exists():
        raise HTTPException(404, "There is no such photo.")
    return Response(path.read_bytes(), media_type="image/jpeg")


@app.get("/api/videos/{video_id}/heatmap")
def heatmap_zones(video_id: str):
    return results.heatmap(get_tracks(video_id), get_info(video_id)["heatmap"])


def get_heat(video_id):
    """Where people were on this camera, from 0 (nobody) to 1 (busiest), and the heatmap settings."""
    tracks = get_tracks(video_id)
    settings = get_info(video_id)["heatmap"]
    frames = results.without_left_out(tracks["frames"], settings)
    heat = measures.make_heatmap(frames, tracks["width"], tracks["height"],
                                 settings["person_point"], settings["spread"])
    return heat, settings


@app.get("/api/videos/{video_id}/heatmap.jpg")
def heatmap(video_id: str):
    """The heatmap painted on a picture from the camera. Used for live cameras."""
    heat, settings = get_heat(video_id)
    if video_id in live.cameras:
        photo = live.cameras[video_id].photo
    else:
        photo = cv2.VideoCapture(str(videos.video_file(video_id))).read()[1]
    painted = measures.paint_heatmap(photo, heat, settings["strength"])
    return jpeg(cv2.imencode(".jpg", painted)[1].tobytes())


@app.get("/api/videos/{video_id}/heat.png")
def heat_layer(video_id: str):
    """Only the heatmap colours, see-through elsewhere. A recorded video plays underneath it."""
    heat, settings = get_heat(video_id)
    layer = measures.heat_layer(heat, settings["strength"])
    return Response(cv2.imencode(".png", layer)[1].tobytes(), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


# ---------- Signing in ----------

def remember(response, email, name):
    """Give the browser a cookie that pages can't read and other sites can't send."""
    response.set_cookie(COOKIE, auth.sign_in(email, name), max_age=auth.SIGNED_IN_HOURS * 3600,
                        httponly=True, samesite="strict")


@app.get("/api/session")
def session(request: Request):
    """Who is signed in, and whether nobody has made an account yet."""
    return {
        "user": auth.who(request.cookies.get(COOKIE)),
        "first_time": not auth.load_users(),
    }


@app.post("/api/login")
def login(details: SignIn, response: Response):
    if auth.must_wait():
        raise HTTPException(429, "Too many wrong tries. Wait a minute, then try again.")
    name = auth.check(details.email, details.password)
    if name is None:
        raise HTTPException(401, "That email and password do not match.")
    remember(response, details.email, name)
    return {"name": name}


@app.post("/api/first-user")
def first_user(details: FirstUser, response: Response):
    """Works once only, while nobody can sign in yet."""
    if auth.load_users():
        raise HTTPException(403, "A sign-in already exists. Use it to sign in.")
    auth.add_user(details.name, details.email, details.password)
    remember(response, details.email, details.name)
    return {"name": details.name}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    auth.sign_out(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    return {}


# ---------- Dashboard ----------

LIVE_SUMMARY_SECONDS = 4
saved_summaries = {}  # camera id -> (what the numbers were worked out from, the numbers)


def camera_summary(camera):
    """Working the numbers out is slow, so keep them until the settings or the people change.
    A recorded video only changes when it is tracked again. A live camera changes all the time."""
    video_id = camera["id"]
    if video_id in live.cameras:
        changes = int(time.time() // LIVE_SUMMARY_SECONDS)
    else:
        changes = videos.tracks_file(video_id).stat().st_mtime
    key = (json.dumps(camera, sort_keys=True, default=str), changes)

    saved = saved_summaries.get(video_id)
    if saved and saved[0] == key:
        return saved[1]
    vehicles = get_vehicles(video_id) if "anpr" in camera["features"] else ()
    numbers = results.summary(camera, get_tracks(video_id), vehicles)
    saved_summaries[video_id] = (key, numbers)
    return numbers


@app.get("/api/summary")
def summary():
    """Every camera with its headline numbers. Cameras that aren't ready have no numbers yet."""
    cameras = list_videos()
    for camera in cameras:
        if camera["ready"] and camera["features"]:
            camera["numbers"] = camera_summary(camera)
    return cameras


# ---------- Reports ----------
# The PDF, CSV and picture addresses come first, so "footfall.pdf" isn't taken for a feature name.

def get_report(video_id, feature, day, zone):
    """One camera and one feature give a plain report. "all" for either gives one report over several."""
    try:
        if ALL in (video_id, feature):
            cameras = videos.load_all() if video_id == ALL else {video_id: get_info(video_id)}
            features = list(reports.NAMES) if feature == ALL else [feature]
            return reports.build_all(cameras, features, day.isoformat())

        info = get_info(video_id)
        if feature not in info["features"]:
            raise HTTPException(404, "This camera is not used for that feature.")
        if day.isoformat() not in reports.days(video_id, info):
            raise HTTPException(404, "Nothing was saved for this camera on that day.")
        return reports.build(video_id, info, feature, day.isoformat(), zone)
    except ValueError as error:
        raise HTTPException(404, str(error))


def without_pictures(report):
    """A copy for the page, which fetches each picture on its own. True or False says whether there is one."""
    if "groups" in report:
        groups = [{**group, "reports": [without_pictures(one) for one in group["reports"]]}
                  for group in report["groups"]]
        return {**report, "groups": groups}
    return {**report, "picture": report["picture"] is not None}


def download(content, media_type, video_id, feature, day, zone, ending):
    """Saved as, for example, food_court_queue_gate_4_2026-12-18.pdf or all_cameras_heatmap_2026-12-18.pdf"""
    parts = ["all_cameras" if video_id == ALL else video_id, "all_analytics" if feature == ALL else feature]
    if zone:
        parts.append(re.sub(r"[^a-z0-9]+", "_", zone.lower()).strip("_"))  # only plain letters in a file name
    parts.append(str(day))
    name = "_".join(part for part in parts if part) + f".{ending}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/reports/{video_id}/days")
def report_days(video_id: str):
    if video_id == ALL:
        cameras = videos.load_all().items()
        return sorted({day for camera_id, info in cameras for day in reports.days(camera_id, info)}, reverse=True)
    return reports.days(video_id, get_info(video_id))


@app.get("/api/reports/{video_id}/{feature}.pdf")
def report_pdf(video_id: str, feature: ReportFeature, day: date, zone: str | None = None):
    report = get_report(video_id, feature, day, zone)
    return download(reports.make_pdf(report), "application/pdf", video_id, feature, day, zone, "pdf")


@app.get("/api/reports/{video_id}/{feature}.csv")
def report_csv(video_id: str, feature: ReportFeature, day: date, zone: str | None = None):
    report = get_report(video_id, feature, day, zone)
    return download(reports.make_csv(report), "text/csv; charset=utf-8", video_id, feature, day, zone, "csv")


@app.get("/api/reports/{video_id}/{feature}.jpg")
def report_picture(video_id: str, feature: Feature, day: date, zone: str | None = None):
    report = get_report(video_id, feature, day, zone)
    if not report["picture"]:
        raise HTTPException(404, "This report has no picture.")
    return jpeg(report["picture"])


@app.get("/api/reports/{video_id}/{feature}")
def report_numbers(video_id: str, feature: ReportFeature, day: date, zone: str | None = None):
    """The report for the page. The pictures are fetched on their own, one camera at a time."""
    return without_pictures(get_report(video_id, feature, day, zone))


# ---------- Pages and video files ----------

app.mount("/video", StaticFiles(directory=videos.HERE / "input"))
app.mount("/", StaticFiles(directory=videos.HERE / "web", html=True))

if __name__ == "__main__":
    videos.start()
    uvicorn.run(app, host="127.0.0.1", port=8100, log_level="warning")
