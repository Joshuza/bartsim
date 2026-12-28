// Where the live parts of the legacy A car's console are. Read by legacyCab.js, which lights them, and by
// blender/legacy_cab_layout.py, which builds them: everything after the "=" is plain JSON so that Python can read it.
//
// Sizes are millimetres on the lamp panel, from its lower left corner as the operator sees it, [x0, y0, x1, y1],
// measured on Pi.1415926535's photo of car 1164. "canvas" holds the picture the lamps are drawn
// on; each "at" is the part of it, in pixels from the top left, that lies over that piece of the console.
export const LAMPS =
{
  "canvas": [1024, 256],
  "panel": {"mm": [470, 77], "at": [0, 0, 1024, 168]},
  "lcd": {"mm": [98.7, 72.6], "at": [4, 176, 92, 248]},
  "leds": {"mm": [32, 9], "at": [100, 176, 212, 208]},
  "radio": {"mm": [62, 30], "at": [220, 176, 380, 254]},
  "power": {"at": [390, 180, 450, 216]},
  "pa": {"at": [390, 218, 450, 254]},
  "mode": {"at": [460, 176, 520, 254]},
  "cluster": {"at": [530, 176, 700, 220]},
  "radio_keys": {"at": [710, 176, 800, 254]},
  "caps": {
    "brk2": [25.5, 42, 56, 63], "blank_a": [69, 42, 99.5, 63],
    "brk3": [25.5, 14.5, 56, 36], "blank_b": [69, 14.5, 99.5, 36],
    "brake_on": [227, 43, 274, 66], "friction_brake": [279, 43, 324, 66], "auxiliaries": [328, 43, 359, 66],
    "bypass": [363, 43, 394, 66], "blank_c": [405, 43, 436, 66],
    "door_open": [227, 14.5, 274, 38], "dynamic_brake": [279, 14.5, 324, 38], "propulsion": [328, 14.5, 359, 38],
    "cut_out": [363, 14.5, 394, 38], "blank_d": [405, 14.5, 436, 38]
  },
  "command": [112, 23, 153, 54],
  "actual": [171, 23, 212, 54],
  "digit": {"width": 13.5, "height": 24, "gap": 6, "stroke": 2.6},
  "handle_m": {"stop": -0.031, "neutral": 0.0, "run": 0.026}
}
;
