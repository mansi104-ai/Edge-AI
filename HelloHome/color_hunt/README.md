# Colour Hunt

10 turns. The speaker calls a colour, and the first registered player to show
something of that colour gets the point. 2 to 4 players.

## Run

This folder must sit inside `HelloHome`, next to `family.py`.

    cd color_hunt
    python game.py 1

## Play

1. Players are loaded from the photos in `HelloHome/family/<name>/`.
2. For a guest without photos, have them face the camera, then press SPACE.
3. Press s to start.
4. Look at the camera, then hold your item inside the yellow box.

## Tips

- The screen shows each face with its name and match score, and how much of the colour it sees.
- Item missed: lower `MIN_ITEM`. False points: raise it.
- Wrong or unknown name: add more photos with `python family.py add <name> 1`.
- Stand side by side, as the item goes to the nearest recently seen face.
- Guests are not saved after the game closes.
