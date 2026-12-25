"""Webcam test.

Install:  pip install opencv-python
Run:      python test_webcam.py       (finds the cameras)
          python test_webcam.py 1     (opens camera number 1)
Keys:     s = save a snapshot, q = quit
"""
import sys
import time

import cv2

# DirectShow opens USB cameras more reliably on Windows
BACKEND = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


def find_cameras(limit=5):
    found = []
    for index in range(limit):
        cap = cv2.VideoCapture(index, BACKEND)
        ok, frame = cap.read()
        cap.release()
        if ok:
            height, width = frame.shape[:2]
            print(f"Camera {index}: working ({width}x{height})")
            found.append(index)
    return found


def preview(index):
    cap = cv2.VideoCapture(index, BACKEND)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {index}")

    # Ask for 720p; the camera may give a different size
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    last = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            print("Lost the video feed. Check the USB connection.")
            break

        now = time.time()
        fps = 1 / max(now - last, 1e-6)
        last = now

        view = frame.copy()
        height, width = view.shape[:2]
        cv2.putText(view, f"{width}x{height}  {fps:.0f} fps", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow("Webcam test (s = snapshot, q = quit)", view)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s"):
            name = f"snapshot_{int(now)}.jpg"
            cv2.imwrite(name, frame)
            print(f"Saved {name}")

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        preview(int(sys.argv[1]))
    else:
        cameras = find_cameras()
        if not cameras:
            sys.exit("No working camera found.")
        # A USB webcam usually gets the highest number on a laptop
        preview(cameras[-1])