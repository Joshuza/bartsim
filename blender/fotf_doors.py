"""How the passenger doors of the Fleet of the Future cars open and close, as glTF animations.

Imported by fotf_door_leaves.py for both the D and the E car; nothing here
runs on its own. Each door leaf is its own object (door_<side>_<n><a|b>, with its glass
door_glass_... as a child), and this file keys its movement into four clips that the glTF
export writes as named animations:

  door_open_left, door_close_left, door_open_right, door_close_right

"left" and "right" are the car's own sides (glTF +X is the car's left). The simulator plays
them with three.js (sim/src/doors.js) on the platform side.

THE MOTION
  BART calls these "microplug" doors: "They open on the outside of the train in a tiny space,
  less than an inch outward, and slide open" (bart.gov news, 2015-10-28, "Three doors on new
  train cars to reduce noise, improve reliability, increase capacity",
  https://www.bart.gov/node/22131). So each leaf first moves straight out, then slides along
  the outside of the body, away from the door's centre, by most of its width; closing is the
  same path backward.
  The leaves hang outside the body, 5 cm proud of it when shut (fotf_layout.DOOR_PROUD), so
  PLUG_OUT_M only has to carry them clear of the window frames: 2 cm, inside BART's "less than
  an inch".
  No published opening or closing time was found. OPEN_S and CLOSE_S are 3 s each, an
  assumption shared with the simulator: sim/src/config.js STOP.doorOpenS is 3 s, and the
  leaves close in the first 3 s of STOP.doorCloseS (5.7 s from the door chime until the train
  may move, measured on the film), so they meet as the 3.3 s chime ends.
"""
from __future__ import annotations

import bpy

PLUG_OUT_M = 0.02
OPEN_S = 3.0  # assumption, see above
CLOSE_S = 3.0  # assumption, see above
PLUG_S = 0.5  # of each clip, the part spent moving straight out (or back in); assumption
FPS = 24
SIDES = {1: "left", -1: "right"}


def _frame(seconds: float) -> float:
    return 1 + seconds * FPS


def _clip(obj: bpy.types.Object, name: str, keys: list[tuple[float, tuple[float, float, float]]]) -> None:
    """Key obj's location at (seconds, offset) points and store the result as an NLA track
    called `name`. The glTF exporter (NLA_TRACKS mode) merges tracks of the same name across
    objects into one animation."""
    for seconds, offset in keys:
        obj.location = offset
        obj.keyframe_insert("location", frame=_frame(seconds))
    action = obj.animation_data.action
    action.name = f"{obj.name}_{name}"
    track = obj.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, int(_frame(0)), action)
    strip.extrapolation = "NOTHING"  # outside its clip a track does nothing, so frame 0 is the closed rest pose
    obj.animation_data.action = None
    obj.location = (0.0, 0.0, 0.0)  # the rest pose, which the export writes, is closed


def animate_leaf(leaf: bpy.types.Object, side: int, along: int, travel: float) -> None:
    """Give one leaf its open and close clips. side: +1 on the car's left (+x), -1 right.
    along: -1 for the leaf that slides toward the front (-y), +1 toward the rear."""
    out = (side * PLUG_OUT_M, 0.0, 0.0)
    slid = (side * PLUG_OUT_M, along * travel, 0.0)
    shut = (0.0, 0.0, 0.0)
    _clip(leaf, f"door_open_{SIDES[side]}", [(0.0, shut), (PLUG_S, out), (OPEN_S, slid)])
    _clip(leaf, f"door_close_{SIDES[side]}", [(0.0, slid), (CLOSE_S - PLUG_S, out), (CLOSE_S, shut)])


def pose(objects: list[bpy.types.Object], clip: str | None, seconds: float = 0.0) -> None:
    """Show the doors as `clip` has them `seconds` in, for a render; clip None is the rest pose."""
    for obj in objects:
        if obj.animation_data is not None:
            for track in obj.animation_data.nla_tracks:
                track.mute = clip is not None and track.name != clip
    bpy.context.scene.frame_set(int(round(_frame(seconds))) if clip else 0)


def clip_names() -> list[str]:
    return [f"door_{verb}_{side}" for side in SIDES.values() for verb in ("open", "close")]
