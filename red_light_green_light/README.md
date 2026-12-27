# Red Light, Green Light

Move during **green**, freeze during **red**. The first player to reach the camera wins.

## Run

    python -m pip install ultralytics pyttsx3
    python game.py 1

Use your webcam's number in place of 1. Close `person_alert.py` first, as only one
program should use the camera.

## Play

1. Put the webcam on a table at about waist to chest height, facing a clear room.
2. Players stand side by side, 3 to 4 metres back.
3. Press SPACE. Press r for a new game and q to quit (click the game window first).

## Tune (top of game.py)

- Out without moving: raise `MOVE_LIMIT` (try 0.10).
- Movement not caught: lower `MOVE_LIMIT` (try 0.03).
- Wins too early or too late: change `FINISH_HEIGHT`.

## Limits

- Players are followed by position, so numbers can swap if people cross or overlap.
- Keep the camera still and the lighting steady.
- Clear the floor before playing, and stop before reaching the table.
