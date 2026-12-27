"""Red Light, Green Light with a webcam.

Run:   python game.py 1       (1 = your webcam number)
Keys:  SPACE = start, r = back to the lobby, q = quit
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
GREEN_SECONDS = (2, 5)   # random length of each green light
RED_SECONDS = (3, 5)     # random length of each red light
GRACE_SECONDS = 0.8      # time to freeze after "Red light" is spoken
MOVE_LIMIT = 0.06        # share of a player's box that may change; raise if unfair
FINISH_HEIGHT = 0.80     # win when your box is this tall compared with the screen
TIME_LIMIT = 120         # seconds per game

GREEN, RED, WHITE, YELLOW = (0, 200, 0), (0, 0, 230), (255, 255, 255), (0, 220, 255)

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


def centre(box):
    x1, y1, x2, y2 = box
    return (x1 + x2) / 2, (y1 + y2) / 2


def movement(before, after, box):
    """Share of pixels inside the box that changed between two grey frames."""
    x1, y1, x2, y2 = box
    a, b = before[y1:y2, x1:x2], after[y1:y2, x1:x2]
    if a.size == 0:
        return 0.0
    return float(np.mean(cv2.absdiff(a, b) > 25))


class Game:
    def __init__(self):
        self.reset()

    def reset(self):
        self.state = "lobby"  # lobby, green, red, over
        self.players = []
        self.banner = "Stand back, then press SPACE"

    def start(self, boxes, height, now):
        boxes = [b for b in boxes if b[3] - b[1] < FINISH_HEIGHT * height]
        if not boxes:
            self.banner = "No players found. Step further back."
            return
        boxes.sort(key=lambda b: b[0])  # number players from left to right
        self.players = [{"number": i + 1, "box": b, "out": False, "strikes": 0}
                        for i, b in enumerate(boxes)]
        self.end_time = now + TIME_LIMIT
        speak(f"{len(self.players)} players. Reach the camera to win.")
        self.change("green", now)

    def change(self, state, now):
        self.state = state
        self.banner = "GREEN LIGHT" if state == "green" else "RED LIGHT"
        speak("Green light" if state == "green" else "Red light")
        self.phase_end = None  # timing starts once the words have been spoken
        for player in self.players:
            player["strikes"] = 0

    def finish(self, text):
        self.state = "over"
        self.banner = text + "  (press r)"
        speak(text)

    def follow(self, boxes, width):
        """Give each player the nearest detected box."""
        pairs = sorted(
            (np.hypot(*np.subtract(centre(p["box"]), centre(b))), i, j)
            for i, p in enumerate(self.players) for j, b in enumerate(boxes))
        used_players, used_boxes, seen = set(), set(), []
        for distance, i, j in pairs:
            if i in used_players or j in used_boxes or distance > width / 4:
                continue
            used_players.add(i)
            used_boxes.add(j)
            self.players[i]["box"] = boxes[j]
            seen.append(self.players[i])
        return seen

    def update(self, boxes, before, grey, now):
        if self.state not in ("green", "red"):
            return
        height, width = grey.shape
        seen = self.follow(boxes, width)

        if now >= self.end_time:
            self.finish("Time is up. Nobody wins.")
            return

        if self.phase_end is None:
            if not speaking():
                low, high = GREEN_SECONDS if self.state == "green" else RED_SECONDS
                self.watch_from = now + (GRACE_SECONDS if self.state == "red" else 0)
                self.phase_end = self.watch_from + random.uniform(low, high)

        if self.state == "green":
            for player in seen:
                box = player["box"]
                if not player["out"] and box[3] - box[1] >= FINISH_HEIGHT * height:
                    self.finish(f"Player {player['number']} wins!")
                    return
        elif self.phase_end is not None and now >= self.watch_from:
            for player in seen:
                if player["out"]:
                    continue
                moved = movement(before, grey, player["box"]) > MOVE_LIMIT
                player["strikes"] = player["strikes"] + 1 if moved else 0
                if player["strikes"] >= 2:  # two frames in a row, to ignore flicker
                    player["out"] = True
                    speak(f"Player {player['number']}, you are out.")
            if all(p["out"] for p in self.players):
                self.finish("Everyone is out. Game over.")
                return

        if self.phase_end is not None and now >= self.phase_end:
            self.change("red" if self.state == "green" else "green", now)

    def draw(self, frame, boxes):
        if self.state == "lobby":
            for x1, y1, x2, y2 in boxes:
                cv2.rectangle(frame, (x1, y1), (x2, y2), WHITE, 2)
        for p in self.players:
            x1, y1, x2, y2 = p["box"]
            colour = RED if p["out"] else GREEN
            label = f"P{p['number']}" + (" OUT" if p["out"] else "")
            cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 3)
            cv2.putText(frame, label, (x1 + 5, y1 + 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, colour, 2)
        colour = {"green": GREEN, "red": RED}.get(self.state, YELLOW)
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 60), (0, 0, 0), -1)
        cv2.putText(frame, self.banner, (15, 42),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, colour, 2)


def main():
    from ultralytics import YOLO

    camera = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(camera, backend)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {camera}")

    model = YOLO("yolo11n.pt")
    threading.Thread(target=speaker, daemon=True).start()
    game = Game()
    before = None

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        grey = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (7, 7), 0)
        result = model(frame, classes=[0], conf=0.5, imgsz=416, verbose=False)[0]
        boxes = [tuple(max(0, int(v)) for v in b) for b in result.boxes.xyxy.tolist()]

        now = time.time()
        if before is not None:
            game.update(boxes, before, grey, now)
        before = grey

        game.draw(frame, boxes)
        cv2.imshow("Red Light, Green Light", frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            game.reset()
        if key == ord(" ") and game.state == "lobby":
            game.start(boxes, frame.shape[0], now)

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
