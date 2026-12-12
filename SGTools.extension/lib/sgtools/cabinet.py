# -*- coding: utf-8 -*-
"""The maths of a base cabinet: reading its sizes, checking them, and
where each panel goes.

Plain Python with no Revit, so it can be checked outside Revit and moved
to C# later. Every size here is in millimetres. millworkrevit.py turns
them into feet, the unit Revit works in inside.

The cabinet is described with four lists:
- PLANES: the reference planes, each measured from another plane.
- PANELS: the panels, each lying between six of those planes.
- SHELVES: the shelves, described like the panels.
- FORMULAS: the sizes Revit works out itself, so that the shelves stay
  evenly spaced when a size changes.
To move or add a panel, change the lists. Nothing else has to know.

Where the cabinet sits, measured from the point you place it by:
- x runs across the width. The middle of the cabinet is x = 0.
- y runs from front to back. The back of the cabinet is y = 0, and the
  front is at a negative y.
- z runs up from the floor, which is z = 0.
"""

import math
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
SHELF_SETBACK = "Shelf Setback"
SHELF_GAP = "Shelf Side Gap"

# How many shelves there are. A count, not a size in mm, so it is kept
# apart from the sizes.
SHELF_COUNT = "Shelf Count"
MAX_SHELVES = 5
START_SHELVES = '1'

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
    BACK: 6.35,             # 1/4"
    RAIL: 101.6,            # 4"
    SHELF_SETBACK: 25.4,    # 1", from the front edge of the sides
    SHELF_GAP: 1.5875,      # 1/16", on each side of a shelf
}

# Revit cannot draw an edge much shorter than 0.8 mm, so no panel, and
# no gap between two panels, may be smaller than this.
MIN_MM = 1.0


# ---------------------------------------------------------------- shelf formulas

# Every cabinet family has MAX_SHELVES shelves drawn in it. Shelf Count
# decides how many of them show, and formulas in the family work out
# where they go. These are the parameters with a formula. Revit shows
# them greyed out in Edit Type, because nobody can type in them.
SHELVES_SHOWN = "Shelves Shown"
SHELF_OPENING = "Shelf Opening"


def height_name(number):
    """The parameter for how high a shelf is above the bottom panel."""
    return "Shelf {0} Height".format(number)


def show_name(number):
    """The yes/no parameter that shows or hides a shelf."""
    return "Show Shelf {0}".format(number)


# (parameter, what it holds, formula). A formula can only use a
# parameter that is above it in this list, or a size.
FORMULAS = [
    # Shelf Count, kept between 0 and MAX_SHELVES whatever is typed.
    (SHELVES_SHOWN, "count",
     "if({0} > {1}, {1}, if({0} < 0, 0, {0}))".format(SHELF_COUNT, MAX_SHELVES)),
    # The free height between two shelves: what is left of the height,
    # shared out equally. Two shelves make three openings.
    (SHELF_OPENING, "length",
     "({0} - {1} - 2 * {2} - {3} * {2}) / ({3} + 1)".format(
         HEIGHT, TOE_HEIGHT, PANEL, SHELVES_SHOWN)),
]
for number in range(1, MAX_SHELVES + 1):
    # Below shelf 2 there are two openings and one shelf, and so on. A
    # shelf that is hidden waits low in the cabinet, out of the way.
    FORMULAS.append(
        (height_name(number), "length",
         "if({0} > {1}, {2} * {3} + {1} * {4}, {2} * {4})".format(
             SHELVES_SHOWN, number - 1, number, SHELF_OPENING, PANEL)))
    FORMULAS.append(
        (show_name(number), "yes/no",
         "{0} > {1}".format(SHELVES_SHOWN, number - 1)))


def shelf_opening(sizes, shelf_count):
    """The formula of Shelf Opening, worked out here, in mm."""
    free = (sizes[HEIGHT] - sizes[TOE_HEIGHT] - 2 * sizes[PANEL]
            - shelf_count * sizes[PANEL])
    return free / (shelf_count + 1)


def shelf_height(sizes, shelf_count, number):
    """The formula of a shelf's Height, worked out here, in mm."""
    if shelf_count > number - 1:
        return (number * shelf_opening(sizes, shelf_count)
                + (number - 1) * sizes[PANEL])
    return number * sizes[PANEL]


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
    ("Shelf Left",           "x", "Left Side Inner",  +1, SHELF_GAP),
    ("Shelf Right",          "x", "Right Side Inner", -1, SHELF_GAP),
    ("Shelf Front",          "y", FRONT,              +1, SHELF_SETBACK),
]
# And two for every shelf: "Shelf 1 Bottom" and "Shelf 1 Top".
for number in range(1, MAX_SHELVES + 1):
    bottom = "Shelf {0} Bottom".format(number)
    top = "Shelf {0} Top".format(number)
    PLANES.append((bottom, "z", "Bottom Panel Top", +1, height_name(number)))
    PLANES.append((top, "z", bottom, +1, PANEL))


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

# The shelves, all of them, in the same form as the panels. Shelf 1 is
# the lowest.
SHELVES = []
for number in range(1, MAX_SHELVES + 1):
    SHELVES.append(
        ("Shelf {0}".format(number),
         ("Shelf Left", "Shelf Right"),
         ("Shelf Front", "Back Panel Front"),
         ("Shelf {0} Bottom".format(number), "Shelf {0} Top".format(number))))


def plane_positions(sizes, shelf_count):
    """Where every plane is, in mm: {plane name: x, y or z}.
    'sizes' is {family parameter: mm}."""
    # The heights of the shelves are not typed sizes, so add them first.
    sizes = dict(sizes)
    for number in range(1, MAX_SHELVES + 1):
        sizes[height_name(number)] = shelf_height(sizes, shelf_count, number)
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


def read_count(text):
    """A typed number of shelves, or None if it is not a whole number
    from 0 to MAX_SHELVES: "2" -> 2, "2.5" -> None, "6" -> None."""
    text = text.strip()
    for count in range(MAX_SHELVES + 1):
        if text == str(count):
            return count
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
    'sizes' is {family parameter: mm}, and 'shelf_count' a whole number."""

    def __init__(self, sizes, shelf_count):
        self.sizes = sizes
        self.shelf_count = shelf_count

    def type_name(self):
        """The name of its type in Revit, such as "W600 H870 D560 S1".
        S is the number of shelves."""
        return "W{0} H{1} D{2} S{3}".format(mm_text(self.sizes[WIDTH]),
                                            mm_text(self.sizes[HEIGHT]),
                                            mm_text(self.sizes[DEPTH]),
                                            self.shelf_count)


def check(texts):
    """Check what was typed in the window.

    'texts' is {box name: text} for every box in FIELDS, and for the
    box "shelf_count".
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
        ("width", WIDTH, two_panels + 2 * sizes[SHELF_GAP],
         "the two sides and a shelf between them"),
        ("height", HEIGHT, sizes[TOE_HEIGHT] + two_panels,
         "the toe kick, the bottom and the top rail"),
        ("depth", DEPTH, 2 * sizes[RAIL] + sizes[BACK],
         "the two top rails and the back"),
        ("depth", DEPTH, sizes[TOE_SETBACK] + two_panels,
         "the toe kick setback and two toe kick boards"),
    ]
    for key, parameter, needed, what in fits:
        least = needed + MIN_MM
        if sizes[parameter] < least:
            # Round up to 0.01 mm, so the size in the message is accepted
            # when it is typed. (The tiny 0.0001 keeps 39.1 at 39.1.)
            least = math.ceil(least * 100 - 0.0001) / 100
            return None, (key, "{0} must be at least {1} mm, to fit {2}."
                               .format(parameter, mm_text(least, 2), what))

    shelf_count = read_count(texts.get("shelf_count", ""))
    if shelf_count is None:
        return None, ("shelf_count", "{0} must be a whole number from 0 to {1}."
                                     .format(SHELF_COUNT, MAX_SHELVES))
    if shelf_opening(sizes, shelf_count) < MIN_MM:
        # Find the highest number that does fit, to say it. 0 always
        # does, because the height was checked above.
        most = shelf_count
        while shelf_opening(sizes, most) < MIN_MM:
            most = most - 1
        return None, ("shelf_count", "{0} can be at most {1} at this height."
                                     .format(SHELF_COUNT, most))
    return BaseCabinet(sizes, shelf_count), None
