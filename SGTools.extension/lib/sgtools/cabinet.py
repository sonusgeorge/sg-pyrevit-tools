# -*- coding: utf-8 -*-
"""The maths of a base cabinet: its sizes, the checks on them, and where
each solid goes.

Plain Python with no Revit calls, apart from the unit conversion at the
bottom, so the maths can be checked outside Revit and moved to C# later.
All sizes are in millimetres until mm_to_feet() turns them into feet,
the unit Revit works in inside.

Where the cabinet sits in its family, seen in the Ref. Level plan:
- x runs across the width. The cabinet is centred on x = 0.
- y runs from front to back. The back of the cabinet is on y = 0 and
  the front faces down the screen (negative y), towards the Front view.
- z runs up from the floor, which is z = 0.
So the family's origin, the point you place it by, is the middle of the
cabinet's back edge, at floor level.
"""

import math

# The sizes the window asks for, in order: (key, label, default in mm).
FIELDS = [
    ("width", "Width", 600.0),
    ("height", "Height", 870.0),
    ("depth", "Depth", 560.0),
    ("toe_kick_height", "Toe kick height", 100.0),
    ("toe_kick_setback", "Toe kick setback", 50.0),
]

# Revit cannot draw an edge much shorter than 0.8 mm, so no piece of the
# cabinet may be thinner than this.
MIN_MM = 1.0

# Sizes are rounded to this many decimal places (0.1 mm), so the file
# name always shows the exact size that was drawn.
DECIMALS = 1


def mm_text(mm):
    """A size written for a name: 600.0 -> "600", 600.5 -> "600.5"."""
    text = ("%." + str(DECIMALS) + "f") % mm
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def read_number(text):
    """The number in a text box, or None if it is not a number.
    "600" -> 600.0, " 600.5 " -> 600.5, "600 mm" -> 600.0, "abc" -> None.
    Infinity and "not a number" also give None."""
    text = text.strip().lower()
    if text.endswith("mm"):
        text = text[:-2].strip()
    try:
        value = float(text)
    except ValueError:
        return None
    if math.isnan(value) or math.isinf(value):
        return None
    return round(value, DECIMALS)


class BaseCabinet(object):
    """A base cabinet of fixed size. All sizes in mm."""

    def __init__(self, width, height, depth, toe_kick_height, toe_kick_setback):
        self.width = width
        self.height = height
        self.depth = depth
        self.toe_kick_height = toe_kick_height
        self.toe_kick_setback = toe_kick_setback

    def name(self):
        """The family name, for example "Base Cabinet W600 H870 D560"."""
        return "Base Cabinet W{0} H{1} D{2}".format(
            mm_text(self.width), mm_text(self.height), mm_text(self.depth))

    def file_name(self):
        """The family file name, for example "Base Cabinet W600 H870 D560.rfa"."""
        return self.name() + ".rfa"

    def solids(self):
        """The two blocks the cabinet is drawn with, in mm:
        the carcass (the box) sitting on top of the toe kick, and the
        toe kick, set back from the front by the setback."""
        half = self.width / 2.0
        carcass = Box("Carcass",
                      -half, half,
                      -self.depth, 0.0,
                      self.toe_kick_height, self.height)
        toe_kick = Box("Toe kick",
                       -half, half,
                       -(self.depth - self.toe_kick_setback), 0.0,
                       0.0, self.toe_kick_height)
        return [carcass, toe_kick]


class Box(object):
    """A rectangular block, square to the axes: from x_min to x_max across,
    y_min to y_max front to back, and z_min to z_max up."""

    def __init__(self, name, x_min, x_max, y_min, y_max, z_min, z_max):
        self.name = name
        self.x_min, self.x_max = x_min, x_max
        self.y_min, self.y_max = y_min, y_max
        self.z_min, self.z_max = z_min, z_max

    def plan_corners(self):
        """The four corners seen from above, (x, y), in order around the
        box (anticlockwise), ready to be joined into a closed outline."""
        return [(self.x_min, self.y_min), (self.x_max, self.y_min),
                (self.x_max, self.y_max), (self.x_min, self.y_max)]

    def to_feet(self):
        """The same box with every size changed from mm to feet."""
        return Box(self.name,
                   mm_to_feet(self.x_min), mm_to_feet(self.x_max),
                   mm_to_feet(self.y_min), mm_to_feet(self.y_max),
                   mm_to_feet(self.z_min), mm_to_feet(self.z_max))


def check(texts):
    """Check what was typed in the window.

    'texts' is {key: text} for every key in FIELDS.
    Returns (cabinet, None) when every size is fine, or
    (None, (key, message)) for the first size that is not, where key
    says which box to point at."""
    sizes = {}
    for key, label, default in FIELDS:
        value = read_number(texts.get(key, ""))
        if value is None:
            return None, (key, "{0} must be a number in mm, for example {1}."
                          .format(label, mm_text(default)))
        if value <= 0:
            return None, (key, "{0} must be a positive number, more than 0 mm."
                          .format(label))
        if value < MIN_MM:
            return None, (key, "{0} must be at least {1} mm. Revit cannot "
                               "draw anything thinner."
                          .format(label, mm_text(MIN_MM)))
        sizes[key] = value

    # The carcass sits on the toe kick, so the toe kick must be lower
    # than the whole cabinet. The toe kick is set back from the front,
    # so the setback must be less than the depth.
    if sizes["toe_kick_height"] > sizes["height"] - MIN_MM:
        return None, ("toe_kick_height",
                      "Toe kick height must be at least {0} mm less than the "
                      "height ({1} mm).".format(mm_text(MIN_MM),
                                                mm_text(sizes["height"])))
    if sizes["toe_kick_setback"] > sizes["depth"] - MIN_MM:
        return None, ("toe_kick_setback",
                      "Toe kick setback must be at least {0} mm less than the "
                      "depth ({1} mm).".format(mm_text(MIN_MM),
                                               mm_text(sizes["depth"])))
    return BaseCabinet(**sizes), None


# ---------------------------------------------------------------- units

# Inside Revit, Revit's own UnitUtils does the conversion. Outside Revit
# (checking the maths on its own) pyrevit cannot be imported, so the
# same conversion is done by hand: 1 foot is exactly 304.8 mm.
try:
    from pyrevit import DB
except ImportError:
    DB = None

MM_PER_FOOT = 304.8


def mm_to_feet(mm):
    """A length in mm, in feet (Revit's internal unit)."""
    if DB is not None:
        return DB.UnitUtils.ConvertToInternalUnits(mm, DB.UnitTypeId.Millimeters)
    return mm / MM_PER_FOOT
