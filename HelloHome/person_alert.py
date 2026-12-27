"""Announce and record a person seen by the webcam.

Needs Python 3.8 or newer.
Install:  python -m pip install ultralytics pyttsx3
Run:      python person_alert.py 1     (1 = your webcam number)
Keys:     q = quit
"""
import csv
import os
import queue
import subprocess
import sys
import threading
import time

import cv2
from ultralytics import YOLO

from conversation import busy, speak_replies, take_message
from family import Family, open_camera

CONFIDENCE = 0.6       # ignore weaker detections
CONFIRM_SECONDS = 1.0  # must be visible this long before we announce
IDENTIFY_SECONDS = 5   # time allowed to recognise a face
ATTEND_SECONDS = 20    # remind if the person is still there
VOICE = "Zira"         # part of the voice name; Zira is a female Windows voice
SPEECH_RATE = 145      # words per minute; the default is about 200
GONE_SECONDS = 5       # absent this long = the visit is over


messages = queue.Queue()

SPEAK_CODE = """
import sys, pyttsx3
text, wanted, rate = sys.argv[1], sys.argv[2].lower(), int(sys.argv[3])
engine = pyttsx3.init()
for voice in engine.getProperty("voices"):
    if wanted in voice.name.lower():
        engine.setProperty("voice", voice.id)
        break
engine.setProperty("rate", rate)
engine.say(text)
engine.runAndWait()
"""


def speaker():
    # Speaks one message at a time, in separate processes, so video keeps running
    while True:
        subprocess.run([sys.executable, "-c", SPEAK_CODE, messages.get(),
                        VOICE, str(SPEECH_RATE)])
        messages.task_done()


def speak(text):
    print(text)
    messages.put(text)


def record(frame, who):
    os.makedirs("visitors", exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    photo = os.path.join("visitors", stamp + ".jpg")
    cv2.imwrite(photo, frame)
    with open("arrivals.csv", "a", newline="") as log:
        csv.writer(log).writerow([stamp, who, photo])
    return photo


def main():
    camera = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    cap = open_camera(camera)

    threading.Thread(target=speaker, daemon=True).start()
    threading.Thread(target=speak_replies, args=(speak,), daemon=True).start()
    model = YOLO("yolo11n.pt")  # downloads once, on the first run
    family = Family()
    print(f"Loaded {len(family.known)} family photos")
    first_seen = last_seen = None
    announced = decided = reminded = False
    names = set()
    score = 0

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
            waited = now - first_seen

            # keep checking the face until we have decided who it is
            if not decided:
                names = family.recognise(frame)
                score = max(score, family.best_score)

            if not announced and waited >= CONFIRM_SECONDS:
                speak("A person is standing at the door.")
                announced = True

            if announced and not decided:
                if names:
                    who = " and ".join(sorted(names))
                    speak(f"Hi {who}! Welcome to the room.")
                elif waited >= IDENTIFY_SECONDS:
                    who = "unknown"
                    speak("The person is unknown.")
                if names or waited >= IDENTIFY_SECONDS:
                    print(f"Best face match: {score:.2f}")
                    photo = record(frame, who)
                    cv2.imshow("At the door", frame)  # stays until the next visitor
                    decided = True
                    if not busy.locked():
                        threading.Thread(target=take_message, daemon=True,
                                         args=(who, photo, speak, messages.join)).start()
            elif decided and not names and not reminded and not busy.locked() and waited >= ATTEND_SECONDS:
                speak("Please attend the person standing at the door.")
                reminded = True
        elif last_seen and now - last_seen >= GONE_SECONDS:
            first_seen = last_seen = None
            announced = decided = reminded = False
            names = set()
            score = 0

        cv2.imshow("Entry camera (q = quit)", result.plot())
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    messages.join()  # finish speaking before the program exits


if __name__ == "__main__":
    main()