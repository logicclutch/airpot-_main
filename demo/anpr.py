"""Number plates: find them in a picture, read them, and join the readings of each vehicle.

One reading is often a little wrong, so a vehicle is read several times as it drives past,
and the plate most readings agree on is kept. Made for Indian plates, like KA01MV6663.
"""
import math
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import cv2

MODELS = Path(__file__).resolve().parent / "models" / "anpr"
INDIAN_PLATE = re.compile(r"[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{4}|\d{2}BH\d{4}[A-Z]{1,2}")
GONE_SECONDS = 3   # a plate not seen for this long has left
NEAR = 0.2         # how far a plate can move between two checks, as a share of the picture width
ALIKE = 0.5        # how alike two readings must be to belong to the same vehicle, from 0 to 1
SHORTEST = 6       # fewer letters than this is a broken reading


def load_reader():
    """The plate finder and the plate reader. Both run on this Mac, from the files in models/anpr."""
    from fast_alpr import ALPR
    from fast_alpr.default_ocr import DefaultOCR
    from open_image_models.detection.factory import create_detector

    finder = create_detector(str(MODELS / "yolo-v9-t-384-license-plates-end2end.onnx"), backend="yolo_v9",
                             class_labels=["License Plate"], conf_thresh=0.4, providers=["CPUExecutionProvider"])
    reader = DefaultOCR(model_path=MODELS / "cct_s_v2_global.onnx",
                        config_path=MODELS / "cct_s_v2_global_plate_config.yaml", device="cpu")
    return ALPR(detector=finder, ocr=reader)


def read_plates(reader, picture):
    """Every plate in the picture as (text, confidence, box)."""
    found = []
    for result in reader.predict(picture):
        if result.ocr is None:
            continue
        text = re.sub("[^A-Z0-9]", "", result.ocr.text.upper())
        confidence = result.ocr.confidence
        if isinstance(confidence, list):  # one number for each letter
            confidence = sum(confidence) / len(confidence)
        box = result.detection.bounding_box
        if len(text) >= 4:
            found.append((text, round(float(confidence), 2), [box.x1, box.y1, box.x2, box.y2]))
    return found


def clean(text):
    return re.sub("[^A-Z0-9]", "", text.upper())


def watchlist(text):
    """The plates typed in Settings, one per line or split by commas."""
    return {clean(plate) for plate in re.split(r"[,\n]", text) if clean(plate)}


def is_watched(plate, watched):
    """True if the plate is on the watchlist. One wrong letter still counts, as readings are not perfect."""
    for other in watched:
        if len(other) == len(plate) and sum(a != b for a, b in zip(other, plate)) <= 1:
            return True
    return False


AS_LETTER = str.maketrans("0125846", "OIZSBAG")
AS_DIGIT = str.maketrans("OQDIZSBG", "00012586")


def fix(text):
    """Indian plates start with 2 letters and 2 digits and end with 4 digits, like KA01MV6663.
    So a 0 at the start must be an O, and a Z at the end must be a 2."""
    if not 8 <= len(text) <= 10 or text[2:4] == "BH":
        return text
    return text[:2].translate(AS_LETTER) + text[2:4].translate(AS_DIGIT) + text[4:-4].translate(AS_LETTER) + \
        text[-4:].translate(AS_DIGIT)


def best_plate(readings):
    """Vote on the plate: first on its length, then letter by letter. Each reading counts by its confidence.
    Gives the plate and whether it looks like a proper Indian plate."""
    readings = [(fix(text), confidence) for text, confidence in readings]
    proper = [(text, confidence) for text, confidence in readings if INDIAN_PLATE.fullmatch(text)]
    readings = proper or readings  # if some readings look like a real plate, only they vote
    lengths = Counter()
    for text, confidence in readings:
        lengths[len(text)] += confidence
    length = lengths.most_common(1)[0][0]
    plate = ""
    for place in range(length):
        letters = Counter()
        for text, confidence in readings:
            if len(text) == length:
                letters[text[place]] += confidence
        plate += letters.most_common(1)[0][0]
    plate = fix(plate)
    return plate, bool(INDIAN_PLATE.fullmatch(plate))


def photo_of(picture, box):
    """A small picture of the vehicle's front or back, with the plate in the middle."""
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    height_all, width_all = picture.shape[:2]
    left, right = max(0, left - 2 * width), min(width_all, right + 2 * width)
    top, bottom = max(0, top - 4 * height), min(height_all, bottom + 2 * height)
    crop = picture[top:bottom, left:right]
    scale = min(1, 320 / max(crop.shape[1], 1))
    return cv2.imencode(".jpg", cv2.resize(crop, None, fx=scale, fy=scale))[1].tobytes()


class Vehicles:
    """Joins plate readings into vehicles.
    Times are seconds: from the start of a video, or the clock time for a live camera."""

    def __init__(self, width):
        self.near = width * NEAR
        self.passing = []

    def add(self, time, plates, picture):
        """Add the plates read in one picture. Gives back the vehicles that have now left."""
        recent = [vehicle for vehicle in self.passing if vehicle["path"][-1][0] >= time - GONE_SECONDS]
        middles = [((box[0] + box[2]) / 2, (box[1] + box[3]) / 2) for _, _, box in plates]
        # Cars drive close together, so a reading joins the nearby vehicle whose plate it looks most like.
        # The best matches are joined first, so two cars side by side don't swap readings.
        pairs = []
        for plate, (text, _, _) in enumerate(plates):
            for number, vehicle in enumerate(recent):
                if math.dist(middles[plate], vehicle["path"][-1][1:]) < self.near:
                    alike = max(SequenceMatcher(None, fix(text), fix(old)).ratio() for old, _ in vehicle["readings"][-5:])
                    pairs.append((alike, plate, number))
        joined, used = {}, set()
        for alike, plate, number in sorted(pairs, reverse=True):
            if alike >= ALIKE and plate not in joined and number not in used:
                joined[plate] = recent[number]
                used.add(number)

        for plate, (text, confidence, box) in enumerate(plates):
            vehicle = joined.get(plate)
            if vehicle is None:
                vehicle = {"readings": [], "path": [], "confidence": -1}
                self.passing.append(vehicle)
            x, y = middles[plate]
            vehicle["readings"].append((text, confidence))
            vehicle["path"].append([round(time, 2), round(x), round(y)])
            if confidence > vehicle["confidence"]:
                vehicle["confidence"] = confidence
                vehicle["photo"] = photo_of(picture, box)
        return self.finish(lambda vehicle: vehicle["path"][-1][0] < time - GONE_SECONDS)

    def finish(self, has_left=lambda vehicle: True):
        """Take out the vehicles that have left and decide their plates. Broken readings are dropped."""
        left = [vehicle for vehicle in self.passing if has_left(vehicle)]
        self.passing = [vehicle for vehicle in self.passing if not has_left(vehicle)]
        done = []
        for vehicle in left:
            plate, sure = best_plate(vehicle["readings"])
            if len(plate) >= SHORTEST and len(vehicle["readings"]) >= 2:  # one reading alone is often a mistake
                done.append({"plate": plate, "sure": sure, "first": vehicle["path"][0][0],
                             "last": vehicle["path"][-1][0], "path": vehicle["path"], "photo": vehicle["photo"]})
        return done
