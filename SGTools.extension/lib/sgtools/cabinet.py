# -*- coding: utf-8 -*-
"""The maths of a base cabinet: reading its sizes, checking them, and
where each panel goes.

Plain Python with no Revit, so it can be checked outside Revit and moved
to C# later. Every size here is in millimetres. millworkrevit.py turns
them into feet, the unit Revit works in inside.

The cabinet is described with two lists:
- PLANES: the reference planes, each measured from another plane.
- PANELS: the panels, each lying between six of those planes.
To move or add a panel, change the lists. Nothing else has to know.

Where the cabinet sits, measured from the point you place it by:
- x runs across the width. The middle of the cabinet is x = 0.
- y runs from front to back. The back of the cabinet is y = 0, and the
  front is at a negative y.
- z runs up from the floor, which is z = 0.
"""

import re

from sgtools import units

FAMILY_NAME = "Base Cabinet"

# ---------------------------------------------------------------- sizes

# The family parameters. Width, Depth and Height are already in Revit's
# Metric Casework template. The others are added by millworkrevit.py.
WIDTH = "Width"
HEIGHT = "Height"
DEPTH = "Depth"
TOE_HEIGHT = "Toe Kick Height"
TOE_SETBACK = "Toe Kick Setback"
PANEL = "Panel Thickness"
BACK = "Back Thickness"
RAIL = "Rail Width"

# The sizes the window asks for: (name of its box in the window, family
# parameter, what the box starts with). A start text is read in the same
# way as a typed one, so it can be in inches or in mm.
FIELDS = [
    ("width", WIDTH, '600'),
    ("height", HEIGHT, '870'),
    ("depth", DEPTH, '560'),
    ("toe_kick_height", TOE_HEIGHT, '100'),
    ("toe_kick_setback", TOE_SETBACK, '50'),
    ("panel_thickness", PANEL, '3/4"'),
]

# The sizes the window does not ask for, in mm. They can be changed in
# Revit afterwards, like all the others.
FIXED = {
    BACK: 6.35,    # 1/4"
    RAIL: 101.6,   # 4"
}

# Revit cannot draw an edge much shorter than 0.8 mm, so no panel, and
# no gap between two panels, may be smaller than this.
MIN_MM = 1.0


# ---------------------------------------------------------------- planes

# The planes that are in the template already. FLOOR is not a reference
# plane there but the level the family stands on ("Ref. Level").
LEFT, RIGHT = "Left", "Right"
FRONT, REAR = "Front", "Back"
FLOOR, TOP = "Floor", "Top"

# The planes to add: (name, direction, measured from, + or -, parameter).
# The first line reads: "Left Side Inner" runs across x, and lies one
# Panel Thickness to the right (+) of "Left".
# A plane can only be measured from one that is above it in this list,
# or from one of the template's.
PLANES = [
    ("Left Side Inner",      "x", LEFT,               +1, PANEL),
    ("Right Side Inner",     "x", RIGHT,              -1, PANEL),
    ("Back Panel Front",     "y", REAR,               -1, BACK),
    ("Front Rail Rear",      "y", FRONT,              +1, RAIL),
    ("Back Rail Front",      "y", "Back Panel Front", -1, RAIL),
    ("Toe Kick Front",       "y", FRONT,              +1, TOE_SETBACK),
    ("Toe Kick Front Inner", "y", "Toe Kick Front",   +1, PANEL),
    ("Toe Kick Back Inner",  "y", REAR,               -1, PANEL),
    ("Box Bottom",           "z", FLOOR,              +1, TOE_HEIGHT),
    ("Bottom Panel Top",     "z", "Box Bottom",       +1, PANEL),
    ("Rail Underside",       "z", TOP,                -1, PANEL),
]


# ---------------------------------------------------------------- panels

# The ten panels: (name, left and right plane, front and back plane,
# bottom and top plane).
PANELS = [
    # The box
    ("Left Side",
     (LEFT, "Left Side Inner"),
     (FRONT, "Back Panel Front"), ("Box Bottom", TOP)),
    ("Right Side",
     ("Right Side Inner", RIGHT),
     (FRONT, "Back Panel Front"), ("Box Bottom", TOP)),
    ("Bottom",
     ("Left Side Inner", "Right Side Inner"),
     (FRONT, "Back Panel Front"), ("Box Bottom", "Bottom Panel Top")),
    ("Front Rail",
     ("Left Side Inner", "Right Side Inner"),
     (FRONT, "Front Rail Rear"), ("Rail Underside", TOP)),
    ("Back Rail",
     ("Left Side Inner", "Right Side Inner"),
     ("Back Rail Front", "Back Panel Front"), ("Rail Underside", TOP)),
    ("Back Panel",
     (LEFT, RIGHT),
     ("Back Panel Front", REAR), ("Box Bottom", TOP)),
    # The base it stands on
    ("Toe Kick Front",
     (LEFT, RIGHT),
     ("Toe Kick Front", "Toe Kick Front Inner"), (FLOOR, "Box Bottom")),
    ("Toe Kick Back",
     (LEFT, RIGHT),
     ("Toe Kick Back Inner", REAR), (FLOOR, "Box Bottom")),
    ("Toe Kick Left End",
     (LEFT, "Left Side Inner"),
     ("Toe Kick Front Inner", "Toe Kick Back Inner"), (FLOOR, "Box Bottom")),
    ("Toe Kick Right End",
     ("Right Side Inner", RIGHT),
     ("Toe Kick Front Inner", "Toe Kick Back Inner"), (FLOOR, "Box Bottom")),
]


def plane_positions(sizes):
    """Where every plane is, in mm: {plane name: x, y or z}.
    'sizes' is {family parameter: mm}."""
    positions = {
        LEFT: -sizes[WIDTH] / 2.0,
        RIGHT: sizes[WIDTH] / 2.0,
        FRONT: -sizes[DEPTH],
        REAR: 0.0,
        FLOOR: 0.0,
        TOP: sizes[HEIGHT],
    }
    for name, _direction, measured_from, sign, parameter in PLANES:
        positions[name] = positions[measured_from] + sign * sizes[parameter]
    return positions


# ---------------------------------------------------------------- reading

# A plain number, with or without "mm": 600, 600.5, 600 mm.
MM_TEXT = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:mm)?$")

# A length in feet and inches. Every part may be left out:
#   feet 2'   whole inches 24   fraction 3/4   the mark "
INCH_TEXT = re.compile(
    r"""^(?:\d+(?:\.\d+)?\s*'[\s-]*)?"""            # feet
    r"""(?:\d+(?:\.\d+)?(?:[\s-]+\d+/[1-9]\d*)?"""  # inches, maybe + fraction
    r"""|\d+/[1-9]\d*)?"""                          # or only a fraction
    r"""\s*"?$""")                                  # the inch mark


def read_size(text):
    """A typed size in mm, or None if it can't be read.

    A plain number is mm. A " or ' mark or a fraction makes it inches:
    "600" -> 600.0, "18 mm" -> 18.0, '24"' -> 609.6, "3/4" -> 19.05,
    '34 1/2"' -> 876.3, "2' 6" -> 762.0, "abc" -> None."""
    text = text.lower()
    for symbol, written in units.FRACTIONS.items():
        text = text.replace(symbol, written)  # one-letter fractions
    text = text.strip()
    if not text:
        return None
    plain = MM_TEXT.match(text)
    if plain:
        return float(plain.group(1))
    if INCH_TEXT.match(text):
        return units.inch_text_to_mm(text)
    return None


def mm_text(mm, decimals=1):
    """A size as text, without zeros at the end: 600.0 -> "600",
    609.6 -> "609.6". With decimals=2, 19.05 -> "19.05"."""
    text = "{0:.{1}f}".format(mm, decimals)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


# ---------------------------------------------------------------- checking

class BaseCabinet(object):
    """A base cabinet whose sizes have been checked.
    'sizes' is {family parameter: mm}."""

    def __init__(self, sizes):
        self.sizes = sizes

    def type_name(self):
        """The name of its type in Revit, such as "W600 H870 D560"."""
        return "W{0} H{1} D{2}".format(mm_text(self.sizes[WIDTH]),
                                       mm_text(self.sizes[HEIGHT]),
                                       mm_text(self.sizes[DEPTH]))


def check(texts):
    """Check what was typed in the window.

    'texts' is {box name: text} for every box in FIELDS.
    Returns (cabinet, None) when every size is fine, or
    (None, (box name, message)) for the first size that is not."""
    sizes = dict(FIXED)
    for key, parameter, _start in FIELDS:
        mm = read_size(texts.get(key, ""))
        if mm is None:
            return None, (key, "{0} must be a size such as 600 (mm), "
                               "24\" or 3/4\".".format(parameter))
        if mm < MIN_MM:
            return None, (key, "{0} must be at least {1} mm."
                               .format(parameter, mm_text(MIN_MM)))
        sizes[parameter] = mm

    # The panels must fit inside the cabinet with some room left over:
    # (box to point at, its parameter, what has to fit, what that is).
    two_panels = 2 * sizes[PANEL]
    fits = [
        ("width", WIDTH, two_panels, "the two sides"),
        ("height", HEIGHT, sizes[TOE_HEIGHT] + two_panels,
         "the toe kick, the bottom and the top rail"),
        ("depth", DEPTH, 2 * sizes[RAIL] + sizes[BACK],
         "the two top rails and the back"),
        ("depth", DEPTH, sizes[TOE_SETBACK] + two_panels,
         "the toe kick setback and two toe kick boards"),
    ]
    for key, parameter, needed, what in fits:
        if sizes[parameter] < needed + MIN_MM:
            return None, (key, "{0} must be at least {1} mm, to fit {2}."
                               .format(parameter,
                                       mm_text(needed + MIN_MM, 2), what))
    return BaseCabinet(sizes), None
