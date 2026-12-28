// Where the live parts of the legacy C car's console are: legacyCabLamps.js says what each entry means, and this file is read
// the same way, by legacyCab.js and by blender/legacy_c_cab_layout.py. The lamp panel is the A car's, but its ten lamps are
// evenly spaced and stand in another order, and only their words light up, on black caps.
export const LAMPS_C =
{
  "canvas": [1024, 256],
  "panel": {"mm": [470, 77], "at": [0, 0, 1024, 168]},
  "lcd": {"mm": [78, 59], "at": [4, 176, 92, 248]},
  "leds": {"mm": [32, 9], "at": [100, 176, 212, 208]},
  "radio": {"mm": [62, 30], "at": [220, 176, 380, 254]},
  "power": {"at": [390, 180, 450, 216]},
  "pa": {"at": [390, 218, 450, 254]},
  "mode": {"at": [460, 176, 520, 254]},
  "radio_keys": {"at": [710, 176, 800, 254]},
  "caps": {
    "brk2": [25.5, 42, 56, 63], "blank_a": [69, 42, 99.5, 63],
    "brk3": [25.5, 14.5, 56, 36], "blank_b": [69, 14.5, 99.5, 36],
    "brake_on": [234, 44, 266, 65], "friction_brake": [276.5, 44, 308.5, 65], "dynamic_brake": [319, 44, 351, 65],
    "bypass": [361.5, 44, 393.5, 65], "blank_c": [404, 44, 436, 65],
    "door_open": [234, 15, 266, 36], "auxiliaries": [276.5, 15, 308.5, 36], "propulsion": [319, 15, 351, 36],
    "cut_out": [361.5, 15, 393.5, 36], "blank_d": [404, 15, 436, 36]
  },
  "words": {
    "brk2": "BRK 2", "brk3": "BRK 3", "brake_on": "BRAKE\nON", "friction_brake": "FRICTION\nBRAKE", "dynamic_brake": "DYNAMIC\nBRAKE",
    "bypass": "BYPASS\nACTIVATED", "door_open": "DOOR\nOPEN", "auxiliaries": "AUXILIARIES", "propulsion": "PROPULSION",
    "cut_out": "DYNAMIC\nAND\nPROPULSION\nCUT-OUT"
  },
  "command": [112, 23, 153, 54],
  "actual": [171, 23, 212, 54],
  "digit": {"width": 13.5, "height": 24, "gap": 6, "stroke": 2.6},
  "handle_m": {"stop": -0.031, "neutral": 0.0, "run": 0.026}
}
;
