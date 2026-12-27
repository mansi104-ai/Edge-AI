"""Colour Hunt: the first player to show the called colour scores.

Run (from the color_hunt folder):   python game.py 1     (1 = your webcam number)
Players are loaded from HelloHome/family/<name>/ photos.
Keys:  s = start, SPACE = add a guest, r = new game, q = quit
"""
import os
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
ROUND_SECONDS = 30    # skip the colour after this long
HOLD_SECONDS = 0.5    # how long the item must stay in the box
MIN_ITEM = 0.05       # the item must cover this share of the box
MATCH = 0.363         # face match score needed
MEMORY_SECONDS = 4    # remember a face this long, so the item may hide it
SAMPLES = 5           # face pictures taken when a guest registers

# OpenCV colour ranges: (hue 0-179, saturation, brightness), lowest and highest
COLOURS = {
    "red": [((0, 140, 70), (8, 255, 255)), ((172, 140, 70), (179, 255, 255))],
    "orange": [((9, 160, 160), (21, 255, 255))],
    "yellow": [((22, 100, 100), (35, 255, 255))],
    "green": [((40, 70, 50), (85, 255, 255))],
    "blue": [((95, 100, 50), (125, 255, 255))],
    "purple": [((126, 60, 50), (145, 255, 255))],
    "pink": [((146, 60, 110), (171, 255, 255)), ((172, 50, 150), (179, 139, 255))],
    "brown": [((8, 110, 40), (21, 255, 159))],
    "black": [((0, 0, 0), (179, 255, 50))],
    "white": [((0, 0, 190), (179, 40, 255))],
}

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


def item_box(frame):
    """The area where players show their item."""
    height, width = frame.shape[:2]
    w, h = width // 2, height * 11 // 20
    x, y = (width - w) // 2, height - h - 5
    return x, y, x + w, y + h


def find_item(patch, background, colour):
    """Largest new patch of this colour: (share of the box, centre x) ."""
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    mask = np.zeros(patch.shape[:2], np.uint8)
    for low, high in COLOURS[colour]:
        mask |= cv2.inRange(hsv, low, high)
    mask[cv2.absdiff(patch, background).max(axis=2) <= 30] = 0  # ignore what was there before
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    count, _, stats, centres = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return 0.0, 0.0
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return stats[biggest, cv2.CC_STAT_AREA] / mask.size, float(centres[biggest][0])


class Game:
    def __init__(self, faces):
        self.faces = faces  # finds faces and turns them into features
        self.family = {}    # name -> face features from the family folder
        for name, feature in faces.known:
            self.family.setdefault(name, []).append(feature)
        self.reset()

    def reset(self):
        self.players = {name: list(f) for name, f in self.family.items()}
        self.scores = {name: 0 for name in self.players}
        self.seen = {}      # name -> (time last seen, face centre x)
        self.visible = []   # (face box, label) for drawing
        self.samples = None
        self.share = 0.0
        self.state = "register"
        self.banner = "s = start, SPACE = add a guest"

    def who(self, feature):
        best_name, best = None, 0.0
        for name, features in self.players.items():
            for known in features:
                score = self.faces.recognizer.match(feature, known, cv2.FaceRecognizerSF_FR_COSINE)
                if score > best:
                    best_name, best = name, score
        return (best_name if best >= MATCH else None), best

    def look(self, frame, now):
        """Recognise every face in view and remember who was where."""
        self.visible = []
        features = []
        for face in self.faces.faces(frame):
            feature = self.faces.feature(frame, face)
            name, score = self.who(feature)
            x, y, w, h = (int(v) for v in face[:4])
            self.visible.append(((x, y, w, h), f"{name or 'unknown'} {score:.2f}"))
            features.append((w * h, feature))
            if name:
                self.seen[name] = (now, x + w / 2)
        return features

    def register(self):
        self.samples = []
        self.banner = "Look at the camera..."

    def collect(self, features, now):
        """Take several pictures of the largest face for a new guest."""
        if not features or (self.samples and now - self.sampled_at < 0.3):
            return
        feature = max(features, key=lambda f: f[0])[1]
        if not self.samples:
            name = self.who(feature)[0]
            if name:
                speak(f"You are already registered as {name}.")
                self.samples, self.banner = None, "s = start, SPACE = add a guest"
                return
        self.samples.append(feature)
        self.sampled_at = now
        if len(self.samples) == SAMPLES:
            name = f"Player {len(self.players) - len(self.family) + 1}"
            self.players[name], self.scores[name] = self.samples, 0
            self.samples, self.banner = None, "s = start, SPACE = add a guest"
            speak(f"{name} registered.")

    def start(self):
        if len(self.players) < 2:
            speak("I need at least two players.")
            return
        self.colours = random.sample(list(COLOURS), 10)
        self.turn = 0
        self.next_turn()

    def next_turn(self):
        if self.turn == len(self.colours):
            self.finish()
            return
        self.colour = self.colours[self.turn]
        self.turn += 1
        self.state = "turn"
        self.background = self.deadline = self.holder = None
        self.banner = f"Turn {self.turn}/10: {self.colour.upper()}"
        speak(f"Turn {self.turn}. Bring something {self.colour}.")

    def finish(self):
        self.state = "over"
        best = max(self.scores.values())
        winners = [n for n, s in self.scores.items() if s == best]
        if best == 0:
            text = "Game over. Nobody scored."
        elif len(winners) == 1:
            text = f"Game over. {winners[0]} wins with {best} points!"
        else:
            text = f"Game over. It is a tie between {' and '.join(winners)}."
        self.banner = text + " (r)"
        speak(text)

    def holder_of_item(self, x, now):
        """The recently seen player closest to the item."""
        recent = [(abs(face_x - x), name) for name, (when, face_x) in self.seen.items()
                  if now - when <= MEMORY_SECONDS]
        return min(recent)[1] if recent else None

    def update(self, frame, now):
        features = self.look(frame, now)
        if self.state == "register":
            if self.samples is not None:
                self.collect(features, now)
            return
        if self.state == "pause":
            if now >= self.resume_at and not speaking():
                self.next_turn()
            return
        if self.state != "turn" or speaking():
            return

        x1, y1, x2, y2 = item_box(frame)
        patch = frame[y1:y2, x1:x2]
        if self.background is None:  # remember the box before anyone brings an item
            self.background = patch.copy()
            self.deadline = now + ROUND_SECONDS
            return

        self.share, x = find_item(patch, self.background, self.colour)
        name = self.holder_of_item(x1 + x, now) if self.share >= MIN_ITEM else None

        if name is None:
            self.holder = None
        elif self.holder is None or self.holder[0] != name:
            self.holder = (name, now)
        elif now - self.holder[1] >= HOLD_SECONDS:
            self.scores[name] += 1
            speak(f"{name} gets the point!")
            self.pause(now)
            return

        if now >= self.deadline:
            speak("Time is up. No point this turn.")
            self.pause(now)

    def pause(self, now):
        self.state = "pause"
        self.resume_at = now + 3  # time to clear the box

    def scoreboard(self):
        return "  ".join(f"{name}: {score}" for name, score in self.scores.items())


def load_faces():
    """Reuse the face models from the main HelloHome folder."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, root)
    os.chdir(root)
    from family import Family
    faces = Family()  # reads the photos in HelloHome/family
    faces.detector.setScoreThreshold(0.7)  # find faces a little more easily
    names = sorted({name for name, _ in faces.known})
    print("Players from the family folder:", ", ".join(names) or "none found")
    return faces


def main():
    camera = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(camera, backend)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {camera}. Close other programs using it.")

    game = Game(load_faces())
    threading.Thread(target=speaker, daemon=True).start()

    while True:
        ok, frame = cap.read()
        if not ok:
            print("No picture from the camera.")
            break
        game.update(frame, time.time())

        x1, y1, x2, y2 = item_box(frame)
        view = frame.copy()
        cv2.rectangle(view, (x1, y1), (x2, y2), (0, 255, 255), 3)
        view = cv2.flip(view, 1)  # act like a mirror
        for (x, y, w, h), label in game.visible:
            left = view.shape[1] - x - w
            cv2.rectangle(view, (left, y), (left + w, y + h), (0, 200, 0), 2)
            cv2.putText(view, label, (left, max(y - 8, 100)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 0), 2)
        if game.state == "turn":
            cv2.putText(view, f"item {game.share:.0%} (need {MIN_ITEM:.0%})",
                        (10, view.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 220, 255), 2)
        cv2.rectangle(view, (0, 0), (view.shape[1], 80), (0, 0, 0), -1)
        cv2.putText(view, game.banner, (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (0, 220, 255), 2)
        cv2.putText(view, game.scoreboard(), (10, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (255, 255, 255), 2)
        cv2.imshow("Colour Hunt", view)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            game.reset()
        if game.state == "register":
            if key == ord(" "):
                game.register()
            elif key == ord("s"):
                game.start()

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
