"""Enroll family members and recognise their faces.

Add someone:  python family.py add Mansi 1     (1 = your webcam number)
              SPACE = take a photo, q = finish
Photos are stored in family/<name>/
"""
import os
import sys
import time
import urllib.request

import cv2

BASE = "https://github.com/opencv/opencv_zoo/raw/main/models/"
DETECTOR = "face_detection_yunet_2023mar.onnx"
RECOGNIZER = "face_recognition_sface_2021dec.onnx"
URLS = {
    DETECTOR: BASE + "face_detection_yunet/" + DETECTOR,
    RECOGNIZER: BASE + "face_recognition_sface/" + RECOGNIZER,
}
MATCH = 0.40  # higher = stricter (OpenCV's suggested value is 0.363)


def open_camera(index):
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {index}")
    # higher resolution helps with faces further away
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return cap


class Family:
    def __init__(self, folder="family"):
        for name, url in URLS.items():
            if not os.path.exists(name):
                print("Downloading", name)
                urllib.request.urlretrieve(url, name + ".part")
                os.replace(name + ".part", name)
        self.detector = cv2.FaceDetectorYN.create(DETECTOR, "", (320, 320), 0.8)
        self.recognizer = cv2.FaceRecognizerSF.create(RECOGNIZER, "")
        self.folder = folder
        self.known = []  # (name, face feature)
        self.best_score = 0  # highest match score in the last image
        self._load()

    def faces(self, image):
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        found = self.detector.detect(image)[1]
        return [] if found is None else found

    def feature(self, image, face):
        return self.recognizer.feature(self.recognizer.alignCrop(image, face))

    def _load(self):
        if not os.path.isdir(self.folder):
            return
        for person in os.listdir(self.folder):
            path = os.path.join(self.folder, person)
            if not os.path.isdir(path):
                continue
            for filename in os.listdir(path):
                image = cv2.imread(os.path.join(path, filename))
                if image is None:
                    continue
                faces = self.faces(image)
                if len(faces) == 1:
                    self.known.append((person, self.feature(image, faces[0])))

    def recognise(self, image):
        """Return the names of family members seen in the image."""
        names = set()
        self.best_score = 0
        for face in self.faces(image):
            feature = self.feature(image, face)
            best_score, best_name = 0, None
            for name, known in self.known:
                score = self.recognizer.match(
                    feature, known, cv2.FaceRecognizerSF_FR_COSINE)
                if score > best_score:
                    best_score, best_name = score, name
            self.best_score = max(self.best_score, best_score)
            if best_score >= MATCH:
                names.add(best_name)
        return names


def enroll(name, camera):
    family = Family()
    folder = os.path.join("family", name)
    os.makedirs(folder, exist_ok=True)
    cap = open_camera(camera)
    saved = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        view = frame.copy()
        cv2.putText(view, f"{name}: {saved} photos (SPACE, q)", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow("Add family member", view)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord(" "):
            count = len(family.faces(frame))
            if count != 1:
                print(f"Need exactly one face, saw {count}. Try again.")
                continue
            cv2.imwrite(os.path.join(folder, f"{int(time.time() * 1000)}.jpg"), frame)
            saved += 1
            print("Saved photo", saved)

    cap.release()
    cv2.destroyAllWindows(50)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "add":
        sys.exit("Usage: python family.py add <name> [camera]")
    enroll(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)