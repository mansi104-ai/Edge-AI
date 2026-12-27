"""Statue Challenge: copy the pose and hold it like a statue.

Run:   python game.py 1       (1 = your webcam number)
Keys:  SPACE = start, q = quit
"""
import queue
import random
import subprocess
import sys
import threading
import time

import cv2
import numpy as np

VOICE = "Zira"
SPEECH_RATE = 160
COPY_SECONDS = 8    # time to get into the pose
HOLD_SECONDS = 3    # time to hold it

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 0, 5, 6, 9, 10

messages = queue.Queue()

SPEAK_CODE = """
import sys, pyttsx3
engine = pyttsx3.init()
for voice in engine.getProperty("voices"):
    if sys.argv[2].lower() in voice.name.lower():
        engine.setProperty("voice", voice.id)
        break
engine.setProperty("rate", int(sys.argv[3]))
engine.say(sys.argv[1])
engine.runAndWait()
"""


def speaker():
    while True:
        text = messages.get()
        subprocess.run([sys.executable, "-c", SPEAK_CODE, text, VOICE, str(SPEECH_RATE)])
        messages.task_done()


def speak(text):
    print(text)
    messages.put(text)


def speaking():
    return messages.unfinished_tasks > 0


# Each check gets the body points and the shoulder width. Smaller y is higher.
def hands_up(p, w):
    return all(p[i][1] < p[NOSE][1] - 0.5 * w for i in (L_WRIST, R_WRIST))


def left_hand_up(p, w):
    return p[L_WRIST][1] < p[NOSE][1] - 0.5 * w and p[R_WRIST][1] > p[R_SHOULDER][1]


def right_hand_up(p, w):
    return p[R_WRIST][1] < p[NOSE][1] - 0.5 * w and p[L_WRIST][1] > p[L_SHOULDER][1]


def aeroplane(p, w):
    return all(abs(p[wr][1] - p[sh][1]) < 0.5 * w and abs(p[wr][0] - p[sh][0]) > 0.8 * w
               for wr, sh in ((L_WRIST, L_SHOULDER), (R_WRIST, R_SHOULDER)))


def hands_on_head(p, w):
    return all(np.linalg.norm(p[wr] - p[NOSE]) < 0.9 * w and p[wr][1] < p[sh][1] - 0.2 * w
               and p[wr][1] > p[NOSE][1] - 0.7 * w
               for wr, sh in ((L_WRIST, L_SHOULDER), (R_WRIST, R_SHOULDER)))


POSES = {
    "Put both hands up": hands_up,
    "Raise only your left hand": left_hand_up,
    "Raise only your right hand": right_hand_up,
    "Make an aeroplane with your arms": aeroplane,
    "Put both hands on your head": hands_on_head,
}


def matches(name, points, seen):
    """points: 17 (x, y) body points. seen: how sure the model is about each."""
    if any(seen[i] < 0.5 for i in (NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST)):
        return False
    width = np.linalg.norm(points[L_SHOULDER] - points[R_SHOULDER])
    return bool(width > 0 and POSES[name](points, width))


class Game:
    def __init__(self):
        self.playing = False
        self.banner = "Press SPACE to start"

    def start(self):
        self.playing = True
        self.score = 0
        self.rounds = random.sample(list(POSES), len(POSES))
        self.next_round()

    def next_round(self):
        if not self.rounds:
            self.playing = False
            text = f"Game over. You scored {self.score} out of {10 * len(POSES)}."
            self.banner = text
            speak(text)
            return
        self.pose = self.rounds.pop()
        self.deadline = self.held_since = None
        self.banner = self.pose
        speak(self.pose)

    def update(self, good, now):
        if not self.playing:
            return
        if self.deadline is None:  # wait until the instruction has been spoken
            if speaking():
                return
            self.deadline = now + COPY_SECONDS
        if good:
            self.held_since = self.held_since or now
            left = HOLD_SECONDS - (now - self.held_since)
            self.banner = f"{self.pose}: hold {max(left, 0):.0f}"
            if left <= 0:
                self.score += 10
                speak("Great statue!")
                self.next_round()
        else:
            self.held_since = None
            self.banner = f"{self.pose} ({max(self.deadline - now, 0):.0f}s)"
            if now >= self.deadline:
                speak("Time is up.")
                self.next_round()


def main():
    from ultralytics import YOLO

    camera = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(camera, backend)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {camera}. Close other programs using it.")

    model = YOLO("yolo11n-pose.pt")  # downloads once, on the first run
    threading.Thread(target=speaker, daemon=True).start()
    game = Game()

    while True:
        ok, frame = cap.read()
        if not ok:
            print("No picture from the camera.")
            break
        result = model(frame, conf=0.5, imgsz=416, verbose=False)[0]

        good = False
        if len(result.boxes) and game.playing:
            # the player is the largest person in view
            sizes = [float(w * h) for _, _, w, h in result.boxes.xywh.tolist()]
            player = sizes.index(max(sizes))
            points = result.keypoints.xy[player].cpu().numpy()
            seen = result.keypoints.conf[player].cpu().numpy()
            good = matches(game.pose, points, seen)
        game.update(good, time.time())

        view = cv2.flip(result.plot(boxes=False), 1)  # act like a mirror
        cv2.rectangle(view, (0, 0), (view.shape[1], 80), (0, 0, 0), -1)
        cv2.putText(view, game.banner, (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (0, 255, 0) if good else (0, 220, 255), 2)
        if game.playing:
            cv2.putText(view, f"Score {game.score}", (10, 65),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.imshow("Statue Challenge", view)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord(" ") and not game.playing:
            game.start()

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
