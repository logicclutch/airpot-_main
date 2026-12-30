"""Live cameras. Each one reads its RTSP camera all the time and finds the people in the newest picture.

This Mac checks about 2 pictures a second, so pictures that arrive while it is busy are skipped.
The people from the last few minutes are kept in memory, in the same shape track.py saves,
so the four measures work the same way for live cameras and recorded videos.
With ANPR on, a third thread reads the number plates too.
"""
import math
import os
import threading
import time
from collections import deque

import cv2
from ultralytics import YOLO

import anpr
import history
import plates
import track

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"  # same as the recorded cameras
KEEP_SECONDS = 300    # the pages show the last 5 minutes
SPARE_SECONDS = 60    # kept a bit longer, so a page can still ask for the frames it was just given
PICTURES_KEPT = 20    # recent pictures, so a page can get the one that matches its boxes
WAIT_SECONDS = 10     # give up on a silent camera after this long, then try again
PHOTO_SECONDS = 60    # how often the picture for heatmap reports is saved

cameras = {}  # video id -> LiveCamera


class LiveCamera:
    def __init__(self, video_id, address, picture_size):
        self.video_id = video_id
        self.address = address        # can hold the camera's password, so never print it
        self.picture_size = picture_size
        self.problem = None           # a message for the dashboard when the camera is lost
        self.stopped = False
        self.newest = None            # the newest picture from the camera
        self.reads_plates = False     # set when ANPR is ticked for this camera

        self.lock = threading.Lock()  # the two threads below both use what follows
        self.frames = deque()         # (time, people) for every picture checked
        self.first = 0                # the number of frames[0]; older frames are dropped
        self.pictures = {}            # frame number -> JPEG
        self.photo = None             # the newest checked picture
        self.photo_saved = 0          # when the picture for reports was last saved

        threading.Thread(target=self.read_camera, daemon=True).start()
        threading.Thread(target=self.find_people_forever, daemon=True).start()
        threading.Thread(target=self.read_plates_forever, daemon=True).start()

    def stop(self):
        self.stopped = True

    def read_camera(self):
        """Keep self.newest up to date. If the camera stops sending, try again every few seconds."""
        waits = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, WAIT_SECONDS * 1000,
                 cv2.CAP_PROP_READ_TIMEOUT_MSEC, WAIT_SECONDS * 1000]
        while not self.stopped:
            camera = cv2.VideoCapture(self.address, cv2.CAP_FFMPEG, waits)
            while not self.stopped:
                ok, picture = camera.read()
                if not ok:
                    break
                self.newest = picture
                self.problem = None
            camera.release()
            if not self.stopped:
                self.problem = "Lost the camera. Trying again."
                time.sleep(5)

    def find_people_forever(self):
        model = YOLO(str(track.HERE / "models" / "yolo26m.pt"))
        checked = None
        while not self.stopped:
            picture = self.newest
            if picture is None or picture is checked:
                time.sleep(0.01)  # nothing new yet
                continue
            checked = picture
            # No need to make the picture bigger than the camera sends it
            size = min(self.picture_size, math.ceil(max(picture.shape[:2]) / 32) * 32)
            self.add(picture, track.find_people(model, picture, size))

    def read_plates_forever(self):
        reader = vehicles = checked = None
        while not self.stopped:
            picture = self.newest
            if not self.reads_plates or picture is None or picture is checked:
                time.sleep(0.05)
                continue
            checked = picture
            if reader is None:  # loaded the first time it is needed
                reader = anpr.load_reader()
                vehicles = anpr.Vehicles(picture.shape[1])
            for vehicle in vehicles.add(time.time(), anpr.read_plates(reader, picture), picture):
                plates.save_live(self.video_id, vehicle)

    def add(self, picture, people):
        jpeg = cv2.imencode(".jpg", picture)[1].tobytes()
        now = time.time()
        with self.lock:
            self.frames.append((now, people))
            number = self.first + len(self.frames) - 1
            self.pictures[number] = jpeg
            self.pictures.pop(number - PICTURES_KEPT, None)
            self.photo = picture
            while now - self.frames[0][0] > KEEP_SECONDS + SPARE_SECONDS:
                self.frames.popleft()
                self.first += 1

        # Keep everything on disk too, for reports
        history.save(self.video_id, now, people)
        if now - self.photo_saved > PHOTO_SECONDS:
            history.save_photo(self.video_id, picture)
            self.photo_saved = now

    def picture(self, number):
        """The JPEG for one frame number, or None if it is too old."""
        with self.lock:
            return self.pictures.get(number)

    def tracks(self, start=None, upto=None):
        """Frames "start" to "upto", shaped like track.py's file. With no numbers, the last 5 minutes."""
        with self.lock:
            kept = list(self.frames)
            first = self.first
            height, width = self.photo.shape[:2]

        if start is None:
            newest = kept[-1][0]
            start = first + next(i for i, (seen, _) in enumerate(kept) if newest - seen <= KEEP_SECONDS)
        if upto is None:
            upto = first + len(kept) - 1
        start = max(start, first)  # in case the page asked for frames that are gone
        frames = kept[start - first:upto - first + 1] or kept[-1:]

        # Pictures are checked as fast as the Mac can, so work out how many that was a second
        seconds = frames[-1][0] - frames[0][0]
        fps = (len(frames) - 1) / seconds if seconds > 0 else 1
        return {"fps": fps, "first": start, "width": width, "height": height,
                "frames": [people for _, people in frames]}
