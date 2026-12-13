# -*- coding: utf-8 -*-
"""The maths of a base cabinet: reading its sizes, checking them, where
each panel goes, what it is made of, the cut list, the dimensions of the
3D picture, and what is drawn and written on the cabinet sheet.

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

# The six drawings of a cabinet. The front and the plan look at it from
# outside, and the plan looks down from above. Each section is cut: A from
# side to side and seen from the front, B from front to back and seen from
# the right, C level and seen from above.
FRONT_VIEW, PLAN_VIEW, VIEW_3D = "front", "plan", "3d"
SECTION_A, SECTION_B, SECTION_C = "section a", "section b", "section c"

# What runs across the paper in each flat drawing, and what runs up it. The
# numbers are directions: x is 0, y is 1, z is 2.
ON_PAPER = {
    FRONT_VIEW: (0, 2),
    SECTION_A: (0, 2),
    SECTION_B: (1, 2),
    PLAN_VIEW: (0, 1),
    SECTION_C: (0, 1),
}


def outside(sizes, shelf_count, door_count):
    """The space the whole cabinet takes, doors included, in mm:
    [(left, right), (front, back), (bottom, top)]."""
    boxes = panel_boxes(sizes, shelf_count, door_count).values()
    return [(min(box[along][0] for box in boxes),
             max(box[along][1] for box in boxes)) for along in (0, 1, 2)]


def on_paper(view, point):
    """Where a point (x, y, z) of the cabinet is in a drawing, as (across,
    up). It is in mm of the cabinet, so before the scale."""
    if view != VIEW_3D:
        across, up = ON_PAPER[view]
        return point[across], point[up]
    # The 3D view looks from above the front right corner, the same angle
    # to all three directions. This is the usual sum for such a picture.
    x, y, z = point
    return ((x + y) * math.sqrt(1.0 / 2),
            z * math.sqrt(2.0 / 3) + (y - x) * math.sqrt(1.0 / 6))


def box_on_paper(view, box):
    """The space that a box [(x, x), (y, y), (z, z)] takes in a drawing:
    [(left, right), (bottom, top)]. In mm, like on_paper()."""
    corners = [on_paper(view, (x, y, z))
               for x in box[0] for y in box[1] for z in box[2]]
    return [(min(places), max(places)) for places in zip(*corners)]


# ------------------------------------------------ where the sections are cut

def section_cuts(sizes, shelf_count, door_count):
    """Where each section is cut, in mm: {section: y, x or z}.

    A (a y) goes between the two top rails. B (an x) goes a little left of
    the middle, so that it cuts a door and not the gap between two doors.
    C (a z) goes half way between a shelf and what is above it, so that you
    look down on that shelf. It takes the shelf nearest below the middle of
    the cabinet, or else the lowest one."""
    shelf_count = shown(shelf_count, MAX_SHELVES)
    positions = plane_positions(sizes, shelf_count, door_count)
    below, above = "Bottom Panel Top", "Rail Underside"
    if shelf_count:
        number = max(1, shelf_count // 2)
        below = "Shelf {0} Top".format(number)
        if number < shelf_count:
            above = "Shelf {0} Bottom".format(number + 1)
    return {
        SECTION_A: (positions["Front Rail Rear"]
                    + positions["Back Rail Front"]) / 2.0,
        SECTION_B: -sizes[WIDTH] / 10.0,
        SECTION_C: (positions[below] + positions[above]) / 2.0,
    }


def cut_marks(sizes, shelf_count, door_count):
    """The lines that show where the sections are cut: a list of (view,
    letter, start, end). 'view' is the drawing the line goes in. 'start' and
    'end' are points (x, y, z) on the outside of the cabinet."""
    (left, right), (front, back), _height = outside(
        sizes, shelf_count, door_count)
    cuts = section_cuts(sizes, shelf_count, door_count)
    y, x, z = cuts[SECTION_A], cuts[SECTION_B], cuts[SECTION_C]
    return [
        (PLAN_VIEW, "A", (left, y, 0), (right, y, 0)),
        (PLAN_VIEW, "B", (x, front, 0), (x, back, 0)),
        (FRONT_VIEW, "C", (left, 0, z), (right, 0, z)),
    ]


def opening_lines(sizes, shelf_count, door_count):
    """The dashed lines in the front view that show how the doors open: a
    list of (start, end), both points (x, y, z). On each door two lines
    come together at the side with the hinges.

    Two doors have their hinges on the outside. For one door there are no
    lines, because the cabinet does not know which side its hinges are."""
    if shown(door_count, MAX_DOORS) < 2:
        return []
    boxes = panel_boxes(sizes, shelf_count, door_count)
    lines = []
    for name, hinge, opens in [("Door 1", 0, 1), ("Door 2", 1, 0)]:
        sides, (front, _back), (bottom, top) = boxes[name]
        point = (sides[hinge], front, (bottom + top) / 2.0)
        for corner in (bottom, top):
            lines.append(((sides[opens], front, corner), point))
    return lines


# ------------------------------------------------ dimensions

def sheet_dimensions(sizes, shelf_count, door_count):
    """The dimension lines of a cabinet sheet: a list of (view, side, row,
    planes, values).

    'side' is the side of the cabinet the line is drawn on: "below",
    "above" or "left". The right is for the labels. 'row' is 1 for the line
    nearest to the cabinet, 2 for the next one out. 'planes' are the planes
    the line measures between, in order. 'values' are the sizes it should
    show, in mm, one for each step from a plane to the next."""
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
        (PLAN_VIEW, "above", [LEFT, RIGHT]),
        (PLAN_VIEW, "left", [FRONT, "Front Rail Rear", "Back Rail Front",
                             "Back Panel Front"]),
        (PLAN_VIEW, "left", door_face + [FRONT, REAR]),
        (SECTION_A, "below", [LEFT, "Left Side Inner", "Right Side Inner",
                              RIGHT]),
        (SECTION_A, "left", [FLOOR, "Box Bottom"] + shelf_bottoms + [TOP]),
        (SECTION_B, "below", door_face + [FRONT, REAR]),
        (SECTION_B, "below", [FRONT, "Toe Kick Front"]),
        (SECTION_B, "left", [FLOOR, TOP]),
        (SECTION_C, "above", [LEFT, RIGHT]),
        (SECTION_C, "left", door_face + [FRONT, REAR]),
    ]
    if shelf_count:
        # How deep a shelf is
        lines.append((SECTION_B, "above", ["Shelf Front", "Back Panel Front"]))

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


# ------------------------------------------------ labels

# The labels in the flat drawings: (view, text, the panels it can point at).
# The texts all stand on the right of the cabinet. Of the panels that the
# cabinet has, the label points at the middle one, and of two at the first.
# So it takes the middle shelf, and the door nearest to the text.
ALL_SHELVES = [shelf[0] for shelf in SHELVES]
LABELS = [
    (FRONT_VIEW, "DOOR", ["Door 2", "Door 1"]),
    (FRONT_VIEW, "TOE KICK", ["Toe Kick Front"]),
    (PLAN_VIEW, "TOP RAIL", ["Back Rail"]),
    (PLAN_VIEW, "SIDE", ["Right Side"]),
    (PLAN_VIEW, "DOOR", ["Door 2", "Door 1"]),
    (SECTION_A, "TOP RAIL", ["Back Rail"]),
    (SECTION_A, "SIDE", ["Right Side"]),
    (SECTION_A, "SHELF", ALL_SHELVES),
    (SECTION_A, "BOTTOM", ["Bottom"]),
    (SECTION_B, "TOP RAIL", ["Back Rail"]),
    (SECTION_B, "BACK", ["Back Panel"]),
    (SECTION_B, "SHELF", ALL_SHELVES),
    (SECTION_B, "TOE KICK", ["Toe Kick Back"]),
    (SECTION_C, "BACK", ["Back Panel"]),
    (SECTION_C, "SIDE", ["Right Side"]),
    (SECTION_C, "SHELF", ALL_SHELVES),
    (SECTION_C, "BOTTOM", ["Bottom"]),
    (SECTION_C, "DOOR", ["Door 2", "Door 1"]),
]

# The labels in the 3D view have only a name. There a panel is partly
# hidden behind others, so each label has its own spot on its panel: how
# far along x, y and z, from 0 (left, front, bottom) to 1.
LABELS_3D = [
    ("TOP RAIL", ["Back Rail"], (0.93, 0.5, 1)),
    ("SIDE", ["Right Side"], (1, 0.65, 0.5)),
    ("TOE KICK", ["Toe Kick Right End"], (1, 0.8, 0.5)),
    ("DOOR", ["Door 2", "Door 1"], (0.99, 0, 0.02)),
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


def panel_for(names, boxes):
    """The panel a label points at: the middle one of these that the
    cabinet has, or the first of two. None if it has none of them."""
    names = [name for name in names if name in boxes]
    return names[(len(names) - 1) // 2] if names else None


def sheet_labels(sizes, shelf_count, door_count, imperial, materials=None,
                 own_line=False):
    """The labels of a cabinet sheet: a list of (view, text, box).

    'box' is where the arrow may end: [(x, x), (y, y), (z, z)] in mm. In a
    flat drawing that is the whole panel, and in the 3D view one spot on
    it. A part the cabinet does not have gets no label. Without 'materials'
    the labels show only the thickness."""
    boxes = panel_boxes(sizes, shelf_count, door_count)
    thin_in = {}  # {panel name: the direction it is thin in}
    for _part, thin, names in CUT_PARTS:
        for name in names:
            thin_in[name] = thin

    found = []
    for view, part, names in LABELS:
        panel = panel_for(names, boxes)
        if panel is None:
            continue
        if view == SECTION_C and panel == "Bottom" and shelf_count > 0:
            continue  # a shelf lies over it
        first, last = boxes[panel]["xyz".index(thin_in[panel])]
        text = label_text(part, last - first,
                          panel_material(panel, materials or {}),
                          imperial, own_line)
        found.append((view, text, boxes[panel]))
    for part, names, spot in LABELS_3D:
        panel = panel_for(names, boxes)
        if panel is None:
            continue
        place = [first + share * (last - first)
                 for share, (first, last) in zip(spot, boxes[panel])]
        found.append((VIEW_3D, part, [(mm, mm) for mm in place]))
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


# The columns of the cut list, in the window, the CSV file and the table
# on the sheet.
CUT_HEADINGS = ["Part", "Material", "Pieces", "Length", "Width", "Thickness"]


def cut_texts(row, imperial):
    """A row of the cut list as texts, one for each of CUT_HEADINGS. 'row' is
    (part, material, pieces, length, width, thickness), with the sizes in
    mm. A part without a material gets a dash."""
    part, material, pieces = row[:3]
    return [part, material or "-", str(pieces)] + [
        cut_text(mm, imperial) for mm in row[3:]]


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
