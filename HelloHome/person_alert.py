"""Announce and record a person seen by the webcam.

Needs Python 3.8 or newer.
Install:  python -m pip install ultralytics pyttsx3
Run:      python person_alert.py 1     (1 = your webcam number)
Keys:     q = quit
"""
import csv
import os
import subprocess
import sys
import time

import cv2
from ultralytics import YOLO

from family import Family, open_camera

CONFIDENCE = 0.6       # ignore weaker detections
CONFIRM_SECONDS = 2.0  # time allowed to recognise a face before "someone"
WELCOME_DELAY = 2      # seconds before greeting a family member
ATTEND_SECONDS = 20    # remind if the person is still there
GONE_SECONDS = 5       # absent this long = the visit is over


def speak(text):
    print(text)
    # Speak in a separate process so the video does not freeze
    code = "import sys, pyttsx3; e = pyttsx3.init(); e.say(sys.argv[1]); e.runAndWait()"
    subprocess.Popen([sys.executable, "-c", code, text])


def record(frame, who):
    os.makedirs("visitors", exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    photo = os.path.join("visitors", stamp + ".jpg")
    cv2.imwrite(photo, frame)
    with open("arrivals.csv", "a", newline="") as log:
        csv.writer(log).writerow([stamp, who, photo])


def main():
    camera = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    cap = open_camera(camera)

    model = YOLO("yolo11n.pt")  # downloads once, on the first run
    family = Family()
    print(f"Loaded {len(family.known)} family photos")
    first_seen = last_seen = welcome_at = None
    announced = reminded = False
    names = set()

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        # class 0 is "person"
        result = model(frame, classes=[0], conf=CONFIDENCE, imgsz=416, verbose=False)[0]
        now = time.time()

        if len(result.boxes) > 0:
            first_seen = first_seen or now
            last_seen = now
            if not announced:
                names |= family.recognise(frame)
                if names or now - first_seen >= CONFIRM_SECONDS:
                    record(frame, ", ".join(sorted(names)) or "visitor")
                    announced = True
                    if names:
                        welcome_at = first_seen + WELCOME_DELAY
                    else:
                        speak("Hi, someone is at the door.")
            elif not names and not reminded and now - first_seen >= ATTEND_SECONDS:
                speak("Hi, please attend the person standing at the door.")
                reminded = True
        elif last_seen and now - last_seen >= GONE_SECONDS and not welcome_at:
            first_seen = last_seen = None
            announced = reminded = False
            names = set()

        # greet even if they have already walked inside
        if welcome_at and now >= welcome_at:
            speak(f"Hi {' and '.join(sorted(names))}, welcome home.")
            welcome_at = None

        cv2.imshow("Entry camera (q = quit)", result.plot())
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()