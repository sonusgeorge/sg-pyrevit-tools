# -*- coding: utf-8 -*-
"""The maths of a base cabinet: reading its sizes, checking them, where
each panel goes, what it is made of, the cut list, and the dimensions of
the 3D picture and of the cabinet sheet, with its labels.

Plain Python with no Revit, so it can be checked outside Revit and moved
to C# later. Every size here is in millimetres. millworkrevit.py turns
them into feet, the unit Revit works in inside.

Only the texts people read and type follow the project: inches in an
imperial project, mm in a metric one. The functions that read or write
such a text are told which with 'imperial' (True or False).

The cabinet is described with five lists:
- PLANES: the reference planes, each measured from another plane.
- PANELS: the panels, each lying between six of those planes.
- SHELVES and DOORS: the shelves and the doors, described like the panels.
- FORMULAS: the sizes Revit works out itself, so that the shelves stay
  evenly spaced, and the doors fill the front, when a size changes.
To move a panel, change the lists. Nothing else has to know. A new panel
also needs a line in CUT_PARTS, the names for the cut list.

Where the cabinet sits, measured from the point you place it by:
- x runs across the width. The middle of the cabinet is x = 0.
- y runs from front to back. The back of the cabinet is y = 0, and the
  front is at a negative y. The doors stand in front of that.
- z runs up from the floor, which is z = 0.
"""

import math
import re

from sgtools import boxview, units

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
DOOR_GAP = "Door Gap"

# How many shelves and doors there are. These are counts, not sizes in
# mm, so they are kept apart from the sizes.
SHELF_COUNT = "Shelf Count"
MAX_SHELVES = 5
START_SHELVES = '1'
DOOR_COUNT = "Door Count"
MAX_DOORS = 2
START_DOORS = '1'

# The sizes the window asks for: (name of its box in the window, family
# parameter, what the box starts with in a metric project, and in an
# imperial one). A start text is read in the same way as a typed one.
FIELDS = [
    ("width", WIDTH, '600', '24'),
    ("height", HEIGHT, '870', '34 1/2'),
    ("depth", DEPTH, '560', '24'),
    ("toe_kick_height", TOE_HEIGHT, '100', '4'),
    ("toe_kick_setback", TOE_SETBACK, '50', '3'),
    ("panel_thickness", PANEL, '20', '3/4'),
]

# The sizes the window does not ask for, in mm. They can be changed in
# Revit afterwards, like all the others.
FIXED = {
    BACK: 6.35,             # 1/4"
    RAIL: 101.6,            # 4"
    SHELF_SETBACK: 25.4,    # 1", from the front edge of the sides
    SHELF_GAP: 1.5875,      # 1/16", on each side of a shelf
}

# The gap between two doors, in mm. This one depends on the project.
METRIC_DOOR_GAP = 3.0
IMPERIAL_DOOR_GAP = 3.175   # 1/8"

# Revit cannot draw an edge much shorter than 0.8 mm, so no panel, and
# no gap between two panels, may be smaller than this.
MIN_MM = 1.0

# No size may be larger than this, about 118". It catches a size typed
# in the wrong unit, such as 600 in an imperial project (50 feet).
MAX_MM = 3000.0

# Sums of decimals can end a hair off, such as 1681.0800000001. Sizes
# closer together than this count as equal.
SAME_MM = 0.001


# ---------------------------------------------------------------- materials

# The two materials of a cabinet: (name of its box in the window, family
# parameter). The doors have their own, and all the other panels share
# one. In this file a material is only its name. The materials of a
# cabinet are {family parameter: name}, with "" where none was chosen.
CABINET_MATERIAL = "Cabinet Material"
DOOR_MATERIAL = "Door Material"
MATERIAL_FIELDS = [
    ("cabinet_material", CABINET_MATERIAL),
    ("door_material", DOOR_MATERIAL),
]

# What the window shows for "no material".
NO_MATERIAL = "None"

# Revit does not accept these in the name of a material.
NOT_IN_NAMES = "\\:{}[]|;<>?`~"


# ---------------------------------------------------------------- formulas

# Every cabinet family has MAX_SHELVES shelves and MAX_DOORS doors drawn
# in it. Shelf Count and Door Count decide how many of them show, and
# formulas in the family work out where they go. These are the parameters
# with a formula. Revit shows them greyed out in Edit Type, because
# nobody can type in them.
SHELVES_SHOWN = "Shelves Shown"
SHELF_OPENING = "Shelf Opening"
DOORS_SHOWN = "Doors Shown"
DOOR_EDGE_GAP = "Door Edge Gap"
DOOR_WIDTH = "Door Width"


def height_name(number):
    """The parameter for how high a shelf is above the bottom panel."""
    return "Shelf {0} Height".format(number)


def show_name(number):
    """The yes/no parameter that shows or hides a shelf."""
    return "Show Shelf {0}".format(number)


def show_door_name(number):
    """The yes/no parameter that shows or hides a door."""
    return "Show Door {0}".format(number)


def shown_formula(count, most):
    """The formula that keeps a count between 0 and 'most', whatever is
    typed in Edit Type."""
    return "if({0} > {1}, {1}, if({0} < 0, 0, {0}))".format(count, most)


# (parameter, what it holds, formula). A formula can only use a
# parameter that is above it in this list, or a size.
FORMULAS = [
    (SHELVES_SHOWN, "count", shown_formula(SHELF_COUNT, MAX_SHELVES)),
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

FORMULAS += [
    (DOORS_SHOWN, "count", shown_formula(DOOR_COUNT, MAX_DOORS)),
    # Half the gap goes at each outer edge. Two cabinets side by side
    # then have one whole gap between their doors.
    (DOOR_EDGE_GAP, "length", "{0} / 2".format(DOOR_GAP)),
    # Two doors: the width without the gap between them and the two half
    # gaps at the edges, shared by two. One door: without the two half
    # gaps. A hidden door is as wide as one door.
    (DOOR_WIDTH, "length",
     "if({0} > 1, ({1} - 2 * {2}) / 2, {1} - {2})".format(
         DOORS_SHOWN, WIDTH, DOOR_GAP)),
]
for number in range(1, MAX_DOORS + 1):
    FORMULAS.append(
        (show_door_name(number), "yes/no",
         "{0} > {1}".format(DOORS_SHOWN, number - 1)))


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


def door_width(sizes, door_count):
    """The formula of Door Width, worked out here, in mm."""
    if door_count > 1:
        return (sizes[WIDTH] - 2 * sizes[DOOR_GAP]) / 2.0
    return sizes[WIDTH] - sizes[DOOR_GAP]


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
    # The outside of the doors, together
    ("Doors Left",           "x", LEFT,               +1, DOOR_EDGE_GAP),
    ("Doors Right",          "x", RIGHT,              -1, DOOR_EDGE_GAP),
    ("Doors Bottom",         "z", "Box Bottom",       +1, DOOR_EDGE_GAP),
    ("Doors Top",            "z", TOP,                -1, DOOR_EDGE_GAP),
    ("Doors Front",          "y", FRONT,              -1, PANEL),
    # Where door 1 ends and door 2 starts
    ("Door 1 Right",         "x", "Doors Left",       +1, DOOR_WIDTH),
    ("Door 2 Left",          "x", "Doors Right",      -1, DOOR_WIDTH),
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

# The doors. Door 1 is on the left, and fills the whole front when it is
# the only one.
DOORS = [
    ("Door 1",
     ("Doors Left", "Door 1 Right"),
     ("Doors Front", FRONT), ("Doors Bottom", "Doors Top")),
    ("Door 2",
     ("Door 2 Left", "Doors Right"),
     ("Doors Front", FRONT), ("Doors Bottom", "Doors Top")),
]


def plane_positions(sizes, shelf_count, door_count):
    """Where every plane is, in mm: {plane name: x, y or z}.
    'sizes' is {family parameter: mm}."""
    # The sizes that Revit works out with formulas are not in 'sizes', so
    # add them first.
    sizes = dict(sizes)
    sizes[DOOR_EDGE_GAP] = sizes[DOOR_GAP] / 2.0
    sizes[DOOR_WIDTH] = door_width(sizes, door_count)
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


def shown(count, most):
    """The formula of Shelves Shown and Doors Shown, worked out here: a
    count, kept between 0 and 'most'."""
    return max(0, min(count, most))


def panel_boxes(sizes, shelf_count, door_count):
    """Where each panel that shows begins and ends, in mm: {panel name:
    [(left, right), (front, back), (bottom, top)]}. Hidden shelves and
    doors are left out."""
    shelf_count = shown(shelf_count, MAX_SHELVES)
    door_count = shown(door_count, MAX_DOORS)
    positions = plane_positions(sizes, shelf_count, door_count)
    boxes = {}
    for panel in PANELS + SHELVES[:shelf_count] + DOORS[:door_count]:
        boxes[panel[0]] = [(positions[first], positions[last])
                           for first, last in panel[1:]]
    return boxes


def material_parameter(panel):
    """The family parameter that holds the material of this panel."""
    if panel in [door[0] for door in DOORS]:
        return DOOR_MATERIAL
    return CABINET_MATERIAL


def panel_material(panel, materials):
    """The name of the material this panel is made of, or "" if it has
    none. 'materials' is {family parameter: name}."""
    return materials.get(material_parameter(panel), "")


# ---------------------------------------------------------------- the cut list

# The parts of the cut list: (its name there, the direction it is thin
# in, the panels it covers). Panels of the same size share a name, so
# that they share a row.
CUT_PARTS = [
    ("Side", "x", ["Left Side", "Right Side"]),
    ("Bottom", "z", ["Bottom"]),
    ("Top rail", "z", ["Front Rail", "Back Rail"]),
    ("Back", "y", ["Back Panel"]),
    ("Shelf", "z", [shelf[0] for shelf in SHELVES]),
    ("Door", "y", [door[0] for door in DOORS]),
    ("Toe kick front/back", "y", ["Toe Kick Front", "Toe Kick Back"]),
    ("Toe kick end", "x", ["Toe Kick Left End", "Toe Kick Right End"]),
]


def same_size(size, other):
    """True if two panels have the same length, width and thickness. Sums
    of decimals can end a hair off, so this allows SAME_MM."""
    return all(abs(a - b) < SAME_MM for a, b in zip(size, other))


def cut_list(sizes, shelf_count, door_count, cabinets=1):
    """The parts to cut for a number of cabinets of one type, as rows of
    (part, pieces, length, width, thickness). The sizes are in mm, and
    the length is the longer side. Hidden shelves and doors are left
    out."""
    # How big each panel is along x, y and z.
    spans = {}
    for name, box in panel_boxes(sizes, shelf_count, door_count).items():
        spans[name] = dict((direction, last - first)
                           for direction, (first, last) in zip("xyz", box))

    rows = []
    for part, thin, names in CUT_PARTS:
        sizes_found = []  # one (length, width, thickness) for each panel
        for name in names:
            if name not in spans:
                continue  # a hidden shelf or door
            span = dict(spans[name])
            thickness = span.pop(thin)
            width, length = sorted(span.values())
            sizes_found.append((length, width, thickness))
        # Panels of the same size share a row.
        while sizes_found:
            size = sizes_found[0]
            others = [other for other in sizes_found if not same_size(size, other)]
            pieces = len(sizes_found) - len(others)
            rows.append((part, pieces * cabinets) + size)
            sizes_found = others
    return rows


def part_material(part, materials):
    """The name of the material of a part in the cut list, such as "Side",
    or "" if it has none. The panels of one part all have the same
    material, so it looks at the first of them."""
    for name, _thin, panels in CUT_PARTS:
        if name == part:
            return panel_material(panels[0], materials)
    return ""


# ---------------------------------------------------------------- the 3D picture

def dimensions(base_cabinet):
    """The dimensions for the 3D picture: a list of (name, place, edges,
    text).

    'name' is the name of the size in FIELDS. 'edges' are the edges it
    can be drawn along, and 'place' is where on the picture it would like
    to be: boxview.outer_edge picks the best edge with them. 'text' is
    the size, in the unit of the project."""
    sizes = base_cabinet.sizes
    width = (-sizes[WIDTH] / 2.0, sizes[WIDTH] / 2.0)
    depth = (-sizes[DEPTH], 0)
    height = (0, sizes[HEIGHT])
    toe_kick = (0, sizes[TOE_HEIGHT])
    # From the front of the sides to the toe kick. It is measured along
    # the same edges as the depth, so the two are always on one line.
    setback = (-sizes[DEPTH], -sizes[DEPTH] + sizes[TOE_SETBACK])

    whole = [width, depth, height]  # without the doors
    left_side = panel_boxes(sizes, 0, 0)["Left Side"]

    found = []
    # The numbers are the direction to measure in: x is 0, y is 1, z is 2.
    for name, parameter, place, box, along in [
            ("width", WIDTH, "bottom", whole, 0),
            ("height", HEIGHT, "left", whole, 2),
            ("depth", DEPTH, "bottom", whole, 1),
            ("toe_kick_height", TOE_HEIGHT, "right",
             [width, depth, toe_kick], 2),
            ("toe_kick_setback", TOE_SETBACK, "bottom",
             [width, setback, height], 1),
            ("panel_thickness", PANEL, "top", left_side, 0)]:
        found.append((name, place, boxview.edges(box, along),
                      cut_text(sizes[parameter], base_cabinet.imperial)))
    return found


# ---------------------------------------------------------------- the sheet

# The views on a cabinet sheet that get dimensions. The 3D view has none.
FRONT_VIEW, SIDE_VIEW, PLAN_VIEW = "front", "side", "plan"


def outside(sizes, shelf_count, door_count):
    """The space the whole cabinet takes, doors included, in mm:
    [(left, right), (front, back), (bottom, top)]."""
    boxes = panel_boxes(sizes, shelf_count, door_count).values()
    return [(min(box[along][0] for box in boxes),
             max(box[along][1] for box in boxes)) for along in (0, 1, 2)]


def sheet_dimensions(sizes, shelf_count, door_count):
    """The dimension lines of a cabinet sheet: a list of (view, side, row,
    planes, values).

    'side' is the side of the cabinet the line is drawn on: "below",
    "above", "left" or "right". 'row' is 1 for the line nearest to the
    cabinet, 2 for the next one out. 'planes' are the planes the line
    measures between, in order. 'values' are the sizes it should show, in
    mm, one for each step from a plane to the next."""
    shelf_count = shown(shelf_count, MAX_SHELVES)
    door_count = shown(door_count, MAX_DOORS)

    # The planes that depend on how many doors and shelves there are.
    door_edges = []
    for _name, sides, _depth, _height in DOORS[:door_count]:
        door_edges += sides
    door_face = ["Doors Front"] if door_count else []
    shelf_bottoms = [shelf[3][0] for shelf in SHELVES[:shelf_count]]

    # On each side of a view, the line nearest to the cabinet comes first.
    lines = [
        (FRONT_VIEW, "below", door_edges),
        (FRONT_VIEW, "below", [LEFT, RIGHT]),
        (FRONT_VIEW, "left", [FLOOR, "Box Bottom", TOP]),
        (FRONT_VIEW, "left", [FLOOR, TOP]),
        (SIDE_VIEW, "below", door_face + [FRONT, REAR]),
        (SIDE_VIEW, "below", [FRONT, "Toe Kick Front"]),
        (PLAN_VIEW, "above", [LEFT, RIGHT]),
        (PLAN_VIEW, "left", [FRONT, REAR]),
    ]
    if shelf_count:
        lines.append((SIDE_VIEW, "right",
                      ["Box Bottom"] + shelf_bottoms + [TOP]))
        # How deep a shelf is
        lines.append((SIDE_VIEW, "above", ["Shelf Front", "Back Panel Front"]))

    positions = plane_positions(sizes, shelf_count, door_count)
    found = []
    rows = {}  # {(view, side): how many lines it has so far}
    for view, side, names in lines:
        # Revit cannot dimension between two planes in the same place,
        # such as both sides of a door gap of 0. Keep only one of them.
        planes = []
        for name in names:
            if (not planes or
                    positions[name] - positions[planes[-1]] > SAME_MM):
                planes.append(name)
        if len(planes) < 2:
            continue  # nothing to measure, such as a cabinet without doors
        row = rows.get((view, side), 0) + 1
        rows[(view, side)] = row
        values = [positions[second] - positions[first]
                  for first, second in zip(planes, planes[1:])]
        found.append((view, side, row, planes, values))
    return found


# The labels on the sheet: (view, side of the cabinet the text stands on,
# text, the panels it can point at). It points at the first of them that
# the cabinet has. So of the shelves only the lowest gets a label, and of
# the doors the one nearest to the text.
LABELS = [
    (SIDE_VIEW, "left", "TOP RAIL", ["Front Rail"]),
    (SIDE_VIEW, "left", "SHELF", ["Shelf 1"]),
    (SIDE_VIEW, "left", "BOTTOM", ["Bottom"]),
    (SIDE_VIEW, "left", "TOE KICK", ["Toe Kick Front"]),
    (PLAN_VIEW, "right", "BACK", ["Back Panel"]),
    (PLAN_VIEW, "right", "SIDE", ["Right Side"]),
    (PLAN_VIEW, "right", "DOOR", ["Door 2", "Door 1"]),
]


def label_text(part, thickness, material, imperial, own_line=False):
    """The text of a label. It has two lines, the part and its thickness
    in brackets: SHELF and (20 MM THICK). A material goes in the same
    brackets: (20 MM THICK, PLYWOOD). With own_line=True the material
    starts a third line, which makes the label narrower."""
    inside = "{0}{1} THICK".format(cut_text(thickness, imperial),
                                   "" if imperial else " MM")
    if material:
        inside += ("," + ("\n" if own_line else " ") + material.upper())
    return part + "\n(" + inside + ")"


def is_label(text, part):
    """True if this text is a label of this part, with any thickness and
    any material. The text must be on one line."""
    return re.match(re.escape(part) + r" \([^()]+ THICK(, .+)?\)$",
                    text) is not None


def sheet_labels(sizes, shelf_count, door_count, imperial, materials=None,
                 own_line=False):
    """The labels of a cabinet sheet: a list of (view, side, text, point).

    'text' is made by label_text. 'point' is where the arrow ends, in mm:
    (x, y, z). It is inside the panel: half way up on the paper, and a
    quarter of the way in from the side the text stands on. A part the
    cabinet does not have gets no label. Without 'materials' the labels
    show only the thickness."""
    boxes = panel_boxes(sizes, shelf_count, door_count)
    thin_in = {}  # {panel name: the direction it is thin in}
    for _part, thin, names in CUT_PARTS:
        for name in names:
            thin_in[name] = thin

    found = []
    for view, side, part, names in LABELS:
        names = [name for name in names if name in boxes]
        if not names:
            continue
        box = boxes[names[0]]
        first, last = box["xyz".index(thin_in[names[0]])]
        text = label_text(part, last - first,
                          panel_material(names[0], materials or {}),
                          imperial, own_line)

        point = [(start + end) / 2.0 for start, end in box]
        # Left to right on the paper is y in the side section, from front
        # to back, and x in the others.
        across = 1 if view == SIDE_VIEW else 0
        start, end = box[across]
        quarter = (end - start) / 4.0
        point[across] = start + quarter if side == "left" else end - quarter
        found.append((view, side, text, tuple(point)))
    return found


# ---------------------------------------------------------------- reading

# A plain number, with or without "mm": 600, 600.5, 600 mm.
NUMBER_TEXT = re.compile(r"^(\d+(?:\.\d+)?)\s*(mm)?$")

# A length in feet and inches. Every part may be left out:
#   feet 2'   whole inches 24   fraction 3/4   the mark "
INCH_TEXT = re.compile(
    r"""^(?:\d+(?:\.\d+)?\s*'[\s-]*)?"""            # feet
    r"""(?:\d+(?:\.\d+)?(?:[\s-]+\d+/[1-9]\d*)?"""  # inches, maybe + fraction
    r"""|\d+/[1-9]\d*)?"""                          # or only a fraction
    r"""\s*"?$""")                                  # the inch mark


def read_size(text, imperial):
    """A typed size in mm, or None if it can't be read.

    A plain number is in the project's unit:
    "24" -> 609.6 in an imperial project, 24.0 in a metric one.
    These are the same in every project, because the text itself says
    what it is. "mm" makes it mm. A " or ' mark or a fraction makes it
    inches: "18 mm" -> 18.0, '24"' -> 609.6, "3/4" -> 19.05,
    '34 1/2"' -> 876.3, "2' 6" -> 762.0. And "abc" -> None."""
    text = text.lower()
    for symbol, written in units.FRACTIONS.items():
        text = text.replace(symbol, written)  # one-letter fractions
    text = text.strip()
    if not text:
        return None
    plain = NUMBER_TEXT.match(text)
    if plain:
        number = float(plain.group(1))
        if imperial and not plain.group(2):  # group 2 is the "mm"
            return number * units.MM_PER_INCH
        return number
    if INCH_TEXT.match(text):
        return units.inch_text_to_mm(text)
    return None


def read_count(text, most):
    """A typed number of shelves or doors, or None if it is not a whole
    number from 0 to 'most'. With most=5: "2" -> 2, "2.5" -> None,
    "6" -> None."""
    text = text.strip()
    for count in range(most + 1):
        if text == str(count):
            return count
    return None


def read_material(text):
    """A typed or chosen material name without the spaces around it, or ""
    for no material: an empty box, or "None"."""
    text = text.strip()
    if text.lower() == NO_MATERIAL.lower():
        return ""
    return text


def find_name(wanted, names):
    """The name in 'names' that is the same as 'wanted', or None. Capitals
    don't count, because to Revit "plywood" and "Plywood" are the same
    name."""
    for name in names:
        if name.strip().lower() == wanted.strip().lower():
            return name
    return None


# ---------------------------------------------------------------- writing

def number_text(number, decimals):
    """A number as text, without zeros at the end: 600.0 -> "600",
    and with decimals=2, 19.05 -> "19.05"."""
    text = "{0:.{1}f}".format(number, decimals)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def inch_text(mm):
    """A size in mm, written in inches: 609.6 -> 24", 876.3 -> 34 1/2",
    19.05 -> 3/4". A size that is not a whole number of 1/32" is written
    in decimals: 600 -> 23.622"."""
    inches = mm / units.MM_PER_INCH
    parts = int(round(inches * 32))  # how many 1/32" it is
    if parts == 0 or abs(parts / 32.0 - inches) > 0.0002:
        return number_text(inches, 3) + '"'
    whole, top = divmod(parts, 32)  # 1104 parts -> 34 and 16 left over
    bottom = 32
    while top and top % 2 == 0:  # 16/32 -> 8/16 -> 4/8 -> 2/4 -> 1/2
        top, bottom = top // 2, bottom // 2
    if not top:
        return '{0}"'.format(whole)
    if not whole:
        return '{0}/{1}"'.format(top, bottom)
    return '{0} {1}/{2}"'.format(whole, top, bottom)


def size_text(mm, imperial):
    """A size in mm, written in the project's unit: 24" or 609.6 mm."""
    if imperial:
        return inch_text(mm)
    return number_text(mm, 2) + " mm"


def cut_text(mm, imperial):
    """A size for the cut list: 23 7/8" or 553.65. There is no "mm",
    because the heading of the column says it."""
    if imperial:
        return inch_text(mm)
    return number_text(mm, 2)


def least_text(mm, imperial):
    """Like size_text, for the least a size may be. Rounded up, to 1/16" or
    0.01 mm, so that the size in the message is accepted when it is
    typed. (The tiny 0.0001 keeps 39.1 at 39.1.)"""
    if imperial:
        step = units.MM_PER_INCH / 16
    else:
        step = 0.01
    return size_text(math.ceil(mm / step - 0.0001) * step, imperial)


def most_text(mm, imperial):
    """Like size_text, for the most a size may be. Rounded down, to a whole
    inch or mm."""
    if imperial:
        step = units.MM_PER_INCH
    else:
        step = 1.0
    return size_text(math.floor(mm / step + 0.0001) * step, imperial)


# ---------------------------------------------------------------- checking

class BaseCabinet(object):
    """A base cabinet whose sizes have been checked.
    'sizes' is {family parameter: mm}. 'shelf_count' and 'door_count' are
    whole numbers. 'imperial' only decides how its type name is written.
    'materials' is {family parameter: name of the material, or ""}."""

    def __init__(self, sizes, shelf_count, door_count, imperial, materials):
        self.sizes = sizes
        self.shelf_count = shelf_count
        self.door_count = door_count
        self.imperial = imperial
        self.materials = materials

    def type_name(self):
        """The name of its type in Revit: "W600 H870 D560 S1 DR2", or
        W24" H34 1/2" D24" S1 DR2 in an imperial project. S is the number
        of shelves and DR the number of doors. Without doors there is no
        DR, so a cabinet from before there were doors keeps its name."""
        texts = []
        for parameter in (WIDTH, HEIGHT, DEPTH):
            mm = self.sizes[parameter]
            if self.imperial:
                texts.append(inch_text(mm))
            else:
                texts.append(number_text(mm, 1))
        name = "W{0} H{1} D{2} S{3}".format(texts[0], texts[1], texts[2],
                                            self.shelf_count)
        if self.door_count:
            name += " DR{0}".format(self.door_count)
        return name


def check(texts, imperial):
    """Check what was typed in the window.

    'texts' is {box name: text} for every box in FIELDS and in
    MATERIAL_FIELDS, and for the boxes "shelf_count" and "door_count".
    A material that is not in 'texts' counts as none.
    Returns (cabinet, None) when everything is fine, or
    (None, (box name, message)) for the first box that is not."""
    sizes = dict(FIXED)
    if imperial:
        sizes[DOOR_GAP] = IMPERIAL_DOOR_GAP
        example = '24, 34 1/2 or 600 mm'
    else:
        sizes[DOOR_GAP] = METRIC_DOOR_GAP
        example = '600, 18.5 or 24"'
    for key, parameter, _metric, _imperial in FIELDS:
        mm = read_size(texts.get(key, ""), imperial)
        if mm is None:
            return None, (key, "{0} must be a size such as {1}."
                               .format(parameter, example))
        if mm < MIN_MM:
            return None, (key, "{0} must be at least {1}."
                               .format(parameter, least_text(MIN_MM, imperial)))
        if mm > MAX_MM:
            return None, (key, "{0} can be at most {1}."
                               .format(parameter, most_text(MAX_MM, imperial)))
        sizes[parameter] = mm

    # The panels must fit inside the cabinet with some room left over:
    # (box to point at, its parameter, what has to fit, what that is).
    two_panels = 2 * sizes[PANEL]
    fits = [
        ("width", WIDTH, two_panels + 2 * sizes[SHELF_GAP],
         "the two sides and a shelf between them"),
        ("height", HEIGHT, sizes[TOE_HEIGHT] + two_panels,
         "the toe kick, the bottom and the top rail"),
        ("height", HEIGHT, sizes[TOE_HEIGHT] + sizes[DOOR_GAP],
         "the toe kick and a door"),
        ("depth", DEPTH, 2 * sizes[RAIL] + sizes[BACK],
         "the two top rails and the back"),
        ("depth", DEPTH, sizes[TOE_SETBACK] + two_panels,
         "the toe kick setback and two toe kick boards"),
    ]
    for key, parameter, needed, what in fits:
        least = needed + MIN_MM
        if sizes[parameter] < least - SAME_MM:
            return None, (key, "{0} must be at least {1}, to fit {2}."
                               .format(parameter, least_text(least, imperial),
                                       what))

    shelf_count = read_count(texts.get("shelf_count", ""), MAX_SHELVES)
    if shelf_count is None:
        return None, ("shelf_count", "{0} must be a whole number from 0 to {1}."
                                     .format(SHELF_COUNT, MAX_SHELVES))
    # Find the highest number that fits. 0 always does, because the height
    # was checked above.
    most = shelf_count
    while most > 0 and shelf_opening(sizes, most) < MIN_MM:
        most = most - 1
    if most < shelf_count:
        return None, ("shelf_count", "{0} can be at most {1} at this height."
                                     .format(SHELF_COUNT, most))

    door_count = read_count(texts.get("door_count", ""), MAX_DOORS)
    if door_count is None:
        return None, ("door_count", "{0} must be a whole number from 0 to {1}."
                                    .format(DOOR_COUNT, MAX_DOORS))
    # One door always fits, because the width was checked above.
    if door_width(sizes, door_count) < MIN_MM:
        return None, ("door_count", "{0} can be at most 1 at this width."
                                    .format(DOOR_COUNT))

    materials = {}
    for key, parameter in MATERIAL_FIELDS:
        name = read_material(texts.get(key, ""))
        if any(letter in NOT_IN_NAMES for letter in name):
            return None, (key, "{0} can't have any of these in its name: {1}"
                               .format(parameter, " ".join(NOT_IN_NAMES)))
        materials[parameter] = name
    return (BaseCabinet(sizes, shelf_count, door_count, imperial, materials),
            None)
