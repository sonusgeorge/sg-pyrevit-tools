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

The drawers have lists of their own (DRAWER_FORMULAS, DRAWER_PLANES,
DRAWERS and DRAWER_RAIL), because millworkrevit.py adds them to the family
last, after everything else. See "drawers" below for why.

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
DRAWER_COUNT = "Drawer Count"
MAX_DRAWERS = 4
START_DRAWERS = '1'

# How high the top drawer front is. It is a size, but it is not in FIELDS,
# because it only counts when there are drawers. (Name of its box in the
# window, family parameter, start in a metric and in an imperial project.)
TOP_DRAWER_HEIGHT = "Top Drawer Height"
TOP_DRAWER_FIELD = ("top_drawer_height", TOP_DRAWER_HEIGHT, '150', '6')

# Whether all the drawers of a stack are equally high. It is a yes/no, not
# a size, but it is kept in 'sizes' (as 1 or 0) beside the top drawer's
# height, because both are only used where the drawer heights are worked
# out. Without it in 'sizes' it counts as 0. (Name of its tick box.)
EQUAL_DRAWERS = "Equal Drawers"
EQUAL_FIELD = "equal_drawers"

# Whether the cabinet is a sink base: no back, no top rails and no shelves,
# because the sink bowl and its pipes take that space, and a false front at
# the top (drawer 1's front, without a box). A yes/no like Equal Drawers,
# and kept in 'sizes' (as 1 or 0) in the same way. (Name of its tick box.)
SINK_BASE = "Sink Base"
SINK_FIELD = "sink_base"

# The sizes of the drawer boxes. The window does not ask for them, like
# FIXED, but they depend on the project, like the door gap. In mm.
SLIDE_CLEARANCE = "Slide Clearance"          # for a slide, on each side
DRAWER_BOX_THICKNESS = "Drawer Box Thickness"  # sides, box front and back
DRAWER_BOTTOM_THICKNESS = "Drawer Bottom Thickness"
DRAWER_BOX_GAP = "Drawer Box Gap"  # above and below the panel a box passes
DRAWER_BOX_REAR_GAP = "Drawer Box Rear Gap"  # between the box and the back
SLIDE_STEP = "Slide Length Step"  # a box is a whole number of these deep
BOX_SIZES = [SLIDE_CLEARANCE, DRAWER_BOX_THICKNESS, DRAWER_BOTTOM_THICKNESS,
             DRAWER_BOX_GAP, DRAWER_BOX_REAR_GAP, SLIDE_STEP]
METRIC_BOX_SIZES = {
    SLIDE_CLEARANCE: 12.7,
    DRAWER_BOX_THICKNESS: 15.0,
    DRAWER_BOTTOM_THICKNESS: 6.0,
    DRAWER_BOX_GAP: 6.0,
    DRAWER_BOX_REAR_GAP: 10.0,
    SLIDE_STEP: 50.0,
}
IMPERIAL_BOX_SIZES = {
    SLIDE_CLEARANCE: 12.7,          # 1/2"
    DRAWER_BOX_THICKNESS: 12.7,     # 1/2"
    DRAWER_BOTTOM_THICKNESS: 6.35,  # 1/4"
    DRAWER_BOX_GAP: 6.35,           # 1/4"
    DRAWER_BOX_REAR_GAP: 9.525,     # 3/8"
    SLIDE_STEP: 50.8,               # 2"
}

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

# No door or drawer front may be lower than this, about 2", when there are
# drawers. A lower one would leave no room for a handle.
MIN_FRONT_MM = 50.0

# No drawer box may be lower or narrower than this, about 2".
MIN_BOX_MM = 50.0

# No size may be larger than this, about 118". It catches a size typed
# in the wrong unit, such as 600 in an imperial project (50 feet).
MAX_MM = 3000.0

# Sums of decimals can end a hair off, such as 1681.0800000001. Sizes
# closer together than this count as equal.
SAME_MM = 0.001


# ---------------------------------------------------------------- materials

# The three materials of a cabinet: (name of its box in the window, family
# parameter). The doors and drawer fronts have one, the drawer boxes one,
# and all the other panels share one. In this file a material is only its name. The materials of a
# cabinet are {family parameter: name}, with "" where none was chosen.
CABINET_MATERIAL = "Cabinet Material"
DOOR_MATERIAL = "Door Material"
DRAWER_BOX_MATERIAL = "Drawer Box Material"
MATERIAL_FIELDS = [
    ("cabinet_material", CABINET_MATERIAL),
    ("door_material", DOOR_MATERIAL),
    ("drawer_box_material", DRAWER_BOX_MATERIAL),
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


def door_width(sizes, door_count):
    """The formula of Door Width, worked out here, in mm."""
    if door_count > 1:
        return (sizes[WIDTH] - 2 * sizes[DOOR_GAP]) / 2.0
    return sizes[WIDTH] - sizes[DOOR_GAP]


# ---------------------------------------------------------------- planes

# The planes that are in the template already. FLOOR is not a reference
# plane there but the level the family stands on ("Ref. Level").
LEFT, RIGHT = "Left", "Right"
CENTRE = "Center (Left/Right)"  # through the middle, at x = 0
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


# ---------------------------------------------------------------- drawers

# Revit gives every new part of a family the next free number (its id),
# and a cabinet sheet in a project remembers the ids of the planes and
# panels it dimensions. So the drawers come last: millworkrevit.py first
# builds the family exactly as before, then adds what is here, so that
# nothing that was there before gets another id. Anything new for the
# drawers goes at the end of these lists too.
#
# A cabinet has two layouts. Over doors: one drawer at the top, the doors
# below it, and a rail between them. A stack: no doors, only drawers.
# Drawer 1 is the top one. Its height is Top Drawer Height, and the drawers
# below it share the rest of the front equally. With Equal Drawers ticked,
# all the drawers of a stack share the front equally, and Top Drawer Height
# is not used. One drawer without doors fills the whole front.

DRAWERS_SHOWN = "Drawers Shown"
FRONT_HEIGHT = "Front Height"
DRAWER_1_HEIGHT = "Drawer 1 Height"
EQUAL_DRAWER_HEIGHT = "Equal Drawer Height"
LOWER_DRAWER_HEIGHT = "Lower Drawer Height"
DOORS_TOP_GAP = "Doors Top Gap"
DRAWER_RAIL_DROP = "Drawer Rail Drop"
SHELF_SPACE_TOP = "Shelf Space Top"
SHOW_DRAWER_RAIL = "Show Drawer Rail"


def show_drawer_name(number):
    """The yes/no parameter that shows or hides a drawer front."""
    return "Show Drawer {0}".format(number)


# The test, in a formula, for "a drawer over doors".
OVER_DOORS = "and({0} > 0, {1} > 0)".format(DRAWERS_SHOWN, DOORS_SHOWN)
# The test, in a formula, for "a stack of equal drawers".
EQUAL_STACK = "and({0}, {1} > 1)".format(EQUAL_DRAWERS, DRAWERS_SHOWN)

# (parameter, what it holds, formula), like FORMULAS.
DRAWER_FORMULAS = [
    # With doors there is at most one drawer.
    (DRAWERS_SHOWN, "count",
     "if({0} > 0, {1}, {2})".format(
         DOORS_SHOWN, shown_formula(DRAWER_COUNT, 1),
         shown_formula(DRAWER_COUNT, MAX_DRAWERS))),
    # From the bottom of the doors to the top of the doors: what all the
    # fronts share, with a gap between each two.
    (FRONT_HEIGHT, "length",
     "{0} - {1} - {2}".format(HEIGHT, TOE_HEIGHT, DOOR_GAP)),
    # Each front of a stack of equal drawers. With 0 or 1 drawers there is
    # nothing to share (and no dividing by 0): the top drawer's height.
    (EQUAL_DRAWER_HEIGHT, "length",
     "if({0} > 1, ({1} - ({0} - 1) * {2}) / {0}, {3})".format(
         DRAWERS_SHOWN, FRONT_HEIGHT, DOOR_GAP, TOP_DRAWER_HEIGHT)),
    (DRAWER_1_HEIGHT, "length",
     "if(and({0} = 1, {1} = 0), {2}, if({3}, {4}, {5}))".format(
         DRAWERS_SHOWN, DOORS_SHOWN, FRONT_HEIGHT, EQUAL_STACK,
         EQUAL_DRAWER_HEIGHT, TOP_DRAWER_HEIGHT)),
    # A hidden drawer is as high as the top one.
    (LOWER_DRAWER_HEIGHT, "length",
     "if({0} > 1, if({4}, {5}, ({1} - {2} - ({0} - 1) * {3}) / ({0} - 1)), {2})"
     .format(DRAWERS_SHOWN, FRONT_HEIGHT, TOP_DRAWER_HEIGHT, DOOR_GAP,
             EQUAL_DRAWERS, EQUAL_DRAWER_HEIGHT)),
    # How far the top of the doors is below the top of the cabinet. Without
    # a drawer this is Door Edge Gap, as before.
    (DOORS_TOP_GAP, "length",
     "if({0}, {1} + {2} * 1.5, {2} / 2)".format(
         OVER_DOORS, TOP_DRAWER_HEIGHT, DOOR_GAP)),
    # How far the top of the drawer rail is below the top of the cabinet.
    # The rail sits in the middle behind the gap between drawer and doors.
    (DRAWER_RAIL_DROP, "length",
     "{0} + {1} - {2} / 2".format(TOP_DRAWER_HEIGHT, DOOR_GAP, PANEL)),
    # How far the space for the shelves ends below the top of the cabinet:
    # under the drawer rail, or else under the top rails, as before.
    (SHELF_SPACE_TOP, "length",
     "if({0}, {1} + {2}, {2})".format(OVER_DOORS, DRAWER_RAIL_DROP, PANEL)),
    (SHOW_DRAWER_RAIL, "yes/no", OVER_DOORS),
]
for number in range(1, MAX_DRAWERS + 1):
    DRAWER_FORMULAS.append(
        (show_drawer_name(number), "yes/no",
         "{0} > {1}".format(DRAWERS_SHOWN, number - 1)))

# Two shelf parameters get a new formula once the drawers are in: a stack
# has no shelves, and below a drawer the shelves end under its rail. Before
# the drawers are in, the family has the formulas in FORMULAS, because these
# use parameters it does not have yet. Without drawers both give the same.
SHELF_FORMULAS_WITH_DRAWERS = [
    (SHELVES_SHOWN,
     "if(and({0} > 0, {1} = 0), 0, {2})".format(
         DRAWERS_SHOWN, DOORS_SHOWN, shown_formula(SHELF_COUNT, MAX_SHELVES))),
    (SHELF_OPENING,
     "({0} - {1} - {2} - {3} - {4} * {2}) / ({4} + 1)".format(
         HEIGHT, TOE_HEIGHT, PANEL, SHELF_SPACE_TOP, SHELVES_SHOWN)),
]

# One plane gets a new parameter on its dimension once the drawers are in:
# the top of the doors moves down below a drawer. {plane: new parameter}.
# Without drawers the old and the new parameter are the same size.
RELABELLED = {"Doors Top": DOORS_TOP_GAP}


def drawer_planes(number):
    """The bottom and the top plane of a drawer front. The top of drawer
    1 is "Drawers Top"."""
    if number == 1:
        return "Drawer 1 Bottom", "Drawers Top"
    return ("Drawer {0} Bottom".format(number),
            "Drawer {0} Top".format(number))


# The planes, like PLANES. Each drawer is measured from the one above it.
DRAWER_PLANES = [
    ("Drawers Top",     "z", TOP,           -1, DOOR_EDGE_GAP),
    ("Drawer 1 Bottom", "z", "Drawers Top", -1, DRAWER_1_HEIGHT),
]
for number in range(2, MAX_DRAWERS + 1):
    bottom, top = drawer_planes(number)
    above, _top = drawer_planes(number - 1)
    DRAWER_PLANES.append((top, "z", above, -1, DOOR_GAP))
    DRAWER_PLANES.append((bottom, "z", top, -1, LOWER_DRAWER_HEIGHT))
DRAWER_PLANES += [
    ("Drawer Rail Top",    "z", TOP,               -1, DRAWER_RAIL_DROP),
    ("Drawer Rail Bottom", "z", "Drawer Rail Top", -1, PANEL),
]

# The drawer fronts, like the doors: as wide as one door, and in the same
# place front to back.
DRAWERS = []
for number in range(1, MAX_DRAWERS + 1):
    DRAWERS.append(
        ("Drawer Front {0}".format(number),
         ("Doors Left", "Doors Right"), ("Doors Front", FRONT),
         drawer_planes(number)))

# The rail between a drawer and the doors below it. It lies flat like the
# front top rail, as deep as Rail Width.
DRAWER_RAIL = ("Drawer Rail",
               ("Left Side Inner", "Right Side Inner"),
               (FRONT, "Front Rail Rear"),
               ("Drawer Rail Bottom", "Drawer Rail Top"))


# ---------------------------------------------------------------- drawer boxes

# Behind each drawer front is a box: two sides, a box front and a back
# between them, and a bottom under all four. They come after the drawers,
# for the same reason as the drawers come last (see above).
#
# The box runs on two slides, one on each side, so it is Slide Clearance
# narrower than the space between the cabinet's sides on each side. Its
# front is at the front edge of the cabinet, right behind the drawer front.
# It is as deep as fits in front of the back, in whole Slide Length Steps,
# because slides are sold in such lengths.
#
# Above and below, each box stays Drawer Box Margin inside the edges of
# its front. That is a panel thickness, less half the gap around the
# front, plus Drawer Box Gap: so the box passes over the bottom panel,
# under the top rails and over the drawer rail, with that gap to spare.

DRAWER_BOX_MARGIN = "Drawer Box Margin"
DRAWER_BOX_HALF_WIDTH = "Drawer Box Half Width"
DRAWER_BOX_SPACE = "Drawer Box Space"
DRAWER_BOX_DEPTH = "Drawer Box Depth"
DRAWER_1_BOX_HEIGHT = "Drawer 1 Box Height"
LOWER_DRAWER_BOX_HEIGHT = "Lower Drawer Box Height"

# Revit draws every box, the hidden ones too. So that it can, no box is
# made smaller than this, even when there is no room for it: in a cabinet
# without drawers, or after sizes were changed in Edit Type. A box that
# shows was checked to be MIN_BOX_MM, so this changes nothing there.
SMALLEST_BOX = "1 mm"
SMALLEST_BOX_MM = 1.0


def at_least(size, least):
    """A formula that gives 'size', or 'least' if 'size' is smaller."""
    return "if({0} > {1}, {0}, {1})".format(size, least)


# (parameter, what it holds, formula), like FORMULAS.
BOX_FORMULAS = [
    (DRAWER_BOX_MARGIN, "length",
     "{0} - {1} / 2 + {2}".format(PANEL, DOOR_GAP, DRAWER_BOX_GAP)),
    # From the middle of the cabinet to the outside of a box side.
    (DRAWER_BOX_HALF_WIDTH, "length",
     at_least("{0} / 2 - {1} - {2}".format(WIDTH, PANEL, SLIDE_CLEARANCE),
              "{0} + {1}".format(DRAWER_BOX_THICKNESS, SMALLEST_BOX))),
    # From the front edge of the cabinet to the gap in front of the back.
    (DRAWER_BOX_SPACE, "length",
     "{0} - {1} - {2}".format(DEPTH, BACK, DRAWER_BOX_REAR_GAP)),
    # That space rounded down to whole steps. Dividing a length by a
    # length gives a number, and rounddown() drops what is after the
    # point. The 0.0001 keeps a space of exactly 10 steps at 10, where
    # Revit's arithmetic could make it 9.99999999.
    (DRAWER_BOX_DEPTH, "length",
     "if({0} < {1}, {1}, rounddown({0} / {1} + 0.0001) * {1})".format(
         DRAWER_BOX_SPACE, SLIDE_STEP)),
    (DRAWER_1_BOX_HEIGHT, "length",
     at_least("{0} - 2 * {1}".format(DRAWER_1_HEIGHT, DRAWER_BOX_MARGIN),
              "{0} + {1}".format(DRAWER_BOTTOM_THICKNESS, SMALLEST_BOX))),
    (LOWER_DRAWER_BOX_HEIGHT, "length",
     at_least("{0} - 2 * {1}".format(LOWER_DRAWER_HEIGHT, DRAWER_BOX_MARGIN),
              "{0} + {1}".format(DRAWER_BOTTOM_THICKNESS, SMALLEST_BOX))),
]


def box_planes(number):
    """The three planes of a drawer's box, from the bottom up: under its
    bottom, on top of its bottom, and on top of its sides."""
    return ("Drawer {0} Box Bottom".format(number),
            "Drawer {0} Box Floor".format(number),
            "Drawer {0} Box Top".format(number))


# The planes, like PLANES. All the boxes share their sides, front and back.
BOX_PLANES = [
    ("Drawer Box Left",        "x", CENTRE,             -1, DRAWER_BOX_HALF_WIDTH),
    ("Drawer Box Right",       "x", CENTRE,             +1, DRAWER_BOX_HALF_WIDTH),
    ("Drawer Box Left Inner",  "x", "Drawer Box Left",  +1, DRAWER_BOX_THICKNESS),
    ("Drawer Box Right Inner", "x", "Drawer Box Right", -1, DRAWER_BOX_THICKNESS),
    ("Drawer Box Front Inner", "y", FRONT,              +1, DRAWER_BOX_THICKNESS),
    ("Drawer Box Back",        "y", FRONT,              +1, DRAWER_BOX_DEPTH),
    ("Drawer Box Back Inner",  "y", "Drawer Box Back",  -1, DRAWER_BOX_THICKNESS),
]
for number in range(1, MAX_DRAWERS + 1):
    bottom, floor, top = box_planes(number)
    height = DRAWER_1_BOX_HEIGHT if number == 1 else LOWER_DRAWER_BOX_HEIGHT
    BOX_PLANES += [
        (bottom, "z", drawer_planes(number)[0], +1, DRAWER_BOX_MARGIN),
        (floor,  "z", bottom,                   +1, DRAWER_BOTTOM_THICKNESS),
        (top,    "z", bottom,                   +1, height),
    ]


def box_parts(number):
    """The five panels of a drawer's box, in the same form as the panels.
    The sides stand on the bottom, and the box front and back stand on it
    between the sides."""
    bottom, floor, top = box_planes(number)
    name = "Drawer {0} Box ".format(number)
    sides = ("Drawer Box Left Inner", "Drawer Box Right Inner")
    deep = (FRONT, "Drawer Box Back")
    return [
        (name + "Left Side", ("Drawer Box Left", "Drawer Box Left Inner"),
         deep, (floor, top)),
        (name + "Right Side", ("Drawer Box Right Inner", "Drawer Box Right"),
         deep, (floor, top)),
        (name + "Front", sides, (FRONT, "Drawer Box Front Inner"), (floor, top)),
        (name + "Back", sides, ("Drawer Box Back Inner", "Drawer Box Back"),
         (floor, top)),
        (name + "Bottom", ("Drawer Box Left", "Drawer Box Right"), deep,
         (bottom, floor)),
    ]


# The boxes: DRAWER_BOXES[0] holds the five panels of drawer 1's box.
DRAWER_BOXES = [box_parts(number) for number in range(1, MAX_DRAWERS + 1)]
ALL_BOX_PARTS = [part[0] for box in DRAWER_BOXES for part in box]


def has_boxes(sizes):
    """True if these sizes are of a cabinet with drawer boxes. A family
    from before there were boxes has none of their sizes."""
    return DRAWER_BOX_THICKNESS in sizes


def box_margin(sizes):
    """The formula of Drawer Box Margin, worked out here."""
    return sizes[PANEL] - sizes[DOOR_GAP] / 2.0 + sizes[DRAWER_BOX_GAP]


def least_drawer_front(sizes):
    """The lowest a drawer front may be: its box at least MIN_BOX_MM high,
    with Drawer Box Margin above and below it, and never below MIN_FRONT_MM."""
    return max(MIN_FRONT_MM, MIN_BOX_MM + 2 * box_margin(sizes))


# ---------------------------------------------------------------- sink base

# A sink base is a cabinet with doors and one drawer front at the top, like
# any other, with Sink Base ticked. Formulas then hide what the sink bowl
# and its pipes would run into: the back, the two top rails, the drawer rail
# and the shelves. Drawer 1's front stays as a false front, and its box is
# hidden. Nothing new is drawn, so a sink base needs no new planes or
# panels. Like the drawers, all of this is added to the family last.

SHOW_BACK = "Show Back"
SHOW_TOP_RAILS = "Show Top Rails"
SHOW_DRAWER_1_BOX = "Show Drawer 1 Box"

# Drawer 1's front, in a sink base. It is the same panel; only its name in
# the cut list and on the sheet changes.
FALSE_FRONT = "False Front"

NOT_SINK = "not({0})".format(SINK_BASE)

# (parameter, what it holds, formula), like FORMULAS.
SINK_FORMULAS = [
    (SHOW_BACK, "yes/no", NOT_SINK),
    (SHOW_TOP_RAILS, "yes/no", NOT_SINK),
    (SHOW_DRAWER_1_BOX, "yes/no",
     "and({0} > 0, {1})".format(DRAWERS_SHOWN, NOT_SINK)),
]

# Four parameters get a new formula once Sink Base is in. A sink base always
# has 1 or 2 doors, one front at the top, no shelves and no drawer rail.
# Without Sink Base ticked they give what they gave before.
FORMULAS_WITH_SINK = [
    (DOORS_SHOWN,
     "if({0}, if({1} > 2, 2, if({1} < 1, 1, {1})), {2})".format(
         SINK_BASE, DOOR_COUNT, shown_formula(DOOR_COUNT, MAX_DOORS))),
    (DRAWERS_SHOWN, "if({0}, 1, {1})".format(SINK_BASE, DRAWER_FORMULAS[0][2])),
    (SHELVES_SHOWN,
     "if({0}, 0, {1})".format(SINK_BASE, SHELF_FORMULAS_WITH_DRAWERS[0][1])),
    (SHOW_DRAWER_RAIL, "and({0}, {1})".format(OVER_DOORS, NOT_SINK)),
]

# The panels that a sink base hides, with the yes/no parameter that does it.
# Drawer 1's box was shown with Show Drawer 1 before.
SINK_LINKS = ([("Back Panel", SHOW_BACK),
               ("Front Rail", SHOW_TOP_RAILS),
               ("Back Rail", SHOW_TOP_RAILS)]
              + [(part[0], SHOW_DRAWER_1_BOX) for part in DRAWER_BOXES[0]])
SINK_HIDDEN = [panel for panel, _shown_by in SINK_LINKS]


def is_sink(sizes):
    """True if these sizes are of a sink base."""
    return bool(sizes.get(SINK_BASE, 0))


def sink_counts(sizes, shelf_count, door_count, drawer_count):
    """The numbers of shelves, doors and drawers that show. For a sink base
    that is what FORMULAS_WITH_SINK give: no shelves, 1 or 2 doors and one
    front, whatever was typed in Edit Type. Other cabinets keep theirs."""
    if not is_sink(sizes):
        return shelf_count, door_count, drawer_count
    return 0, max(1, min(door_count, MAX_DOORS)), 1


# ---------------------------------------------------------------- the formulas, worked out

def shown(count, most):
    """A count kept between 0 and 'most', like shown_formula."""
    return max(0, min(count, most))


def drawers_shown(door_count, drawer_count):
    """The formula of Drawers Shown, worked out here."""
    if shown(door_count, MAX_DOORS) > 0:
        return shown(drawer_count, 1)
    return shown(drawer_count, MAX_DRAWERS)


def is_over_doors(door_count, drawer_count):
    """True for a drawer over doors, False for a stack or no drawers.
    This is also the formula of Show Drawer Rail."""
    return (drawers_shown(door_count, drawer_count) > 0
            and shown(door_count, MAX_DOORS) > 0)


def is_equal_stack(sizes, door_count, drawer_count):
    """True for a stack of 2 or more drawers that are all equally high: the
    formula EQUAL_STACK, worked out here."""
    return (bool(sizes.get(EQUAL_DRAWERS, 0))
            and drawers_shown(door_count, drawer_count) > 1)


def shelves_shown(shelf_count, door_count, drawer_count):
    """The formula of Shelves Shown, worked out here. A stack of drawers
    has no shelves."""
    if (drawers_shown(door_count, drawer_count) > 0
            and shown(door_count, MAX_DOORS) == 0):
        return 0
    return shown(shelf_count, MAX_SHELVES)


def formula_sizes(sizes, shelf_count, door_count, drawer_count):
    """'sizes' with the sizes that Revit works out with formulas added, in
    mm: those in FORMULAS, DRAWER_FORMULAS and SHELF_FORMULAS_WITH_DRAWERS,
    worked out here. The counts are as typed."""
    sizes = dict(sizes)
    doors = shown(door_count, MAX_DOORS)
    drawers = drawers_shown(door_count, drawer_count)
    shelves = shelves_shown(shelf_count, door_count, drawer_count)
    over_doors = is_over_doors(door_count, drawer_count)
    gap, panel = sizes[DOOR_GAP], sizes[PANEL]
    top_drawer = sizes[TOP_DRAWER_HEIGHT]

    sizes[DOOR_EDGE_GAP] = gap / 2.0
    sizes[DOOR_WIDTH] = door_width(sizes, doors)

    front = sizes[HEIGHT] - sizes[TOE_HEIGHT] - gap
    sizes[FRONT_HEIGHT] = front
    equal = is_equal_stack(sizes, door_count, drawer_count)
    if drawers > 1:
        sizes[EQUAL_DRAWER_HEIGHT] = (front - (drawers - 1) * gap) / float(drawers)
    else:
        sizes[EQUAL_DRAWER_HEIGHT] = top_drawer
    if drawers == 1 and doors == 0:
        sizes[DRAWER_1_HEIGHT] = front
    elif equal:
        sizes[DRAWER_1_HEIGHT] = sizes[EQUAL_DRAWER_HEIGHT]
    else:
        sizes[DRAWER_1_HEIGHT] = top_drawer
    if drawers > 1 and equal:
        sizes[LOWER_DRAWER_HEIGHT] = sizes[EQUAL_DRAWER_HEIGHT]
    elif drawers > 1:
        sizes[LOWER_DRAWER_HEIGHT] = ((front - top_drawer - (drawers - 1) * gap)
                                      / float(drawers - 1))
    else:
        sizes[LOWER_DRAWER_HEIGHT] = top_drawer
    if over_doors:
        sizes[DOORS_TOP_GAP] = top_drawer + gap * 1.5
    else:
        sizes[DOORS_TOP_GAP] = gap / 2.0
    sizes[DRAWER_RAIL_DROP] = top_drawer + gap - panel / 2.0
    if over_doors:
        sizes[SHELF_SPACE_TOP] = sizes[DRAWER_RAIL_DROP] + panel
    else:
        sizes[SHELF_SPACE_TOP] = panel

    # The drawer boxes, if the cabinet has them. max() is at_least().
    if has_boxes(sizes):
        margin = box_margin(sizes)
        sizes[DRAWER_BOX_MARGIN] = margin
        sizes[DRAWER_BOX_HALF_WIDTH] = max(
            sizes[WIDTH] / 2.0 - panel - sizes[SLIDE_CLEARANCE],
            sizes[DRAWER_BOX_THICKNESS] + SMALLEST_BOX_MM)
        space = sizes[DEPTH] - sizes[BACK] - sizes[DRAWER_BOX_REAR_GAP]
        step = sizes[SLIDE_STEP]
        sizes[DRAWER_BOX_SPACE] = space
        if space < step:
            sizes[DRAWER_BOX_DEPTH] = step
        else:
            sizes[DRAWER_BOX_DEPTH] = math.floor(space / step + 0.0001) * step
        lowest = sizes[DRAWER_BOTTOM_THICKNESS] + SMALLEST_BOX_MM
        sizes[DRAWER_1_BOX_HEIGHT] = max(
            sizes[DRAWER_1_HEIGHT] - 2 * margin, lowest)
        sizes[LOWER_DRAWER_BOX_HEIGHT] = max(
            sizes[LOWER_DRAWER_HEIGHT] - 2 * margin, lowest)

    # The free height between two shelves: what is left between the bottom
    # panel and the top of the shelf space, shared out equally.
    opening = ((sizes[HEIGHT] - sizes[TOE_HEIGHT] - panel
                - sizes[SHELF_SPACE_TOP] - shelves * panel) / float(shelves + 1))
    sizes[SHELF_OPENING] = opening
    for number in range(1, MAX_SHELVES + 1):
        if shelves > number - 1:
            sizes[height_name(number)] = number * opening + (number - 1) * panel
        else:
            sizes[height_name(number)] = number * panel
    return sizes


# ---------------------------------------------------------------- where things are

def plane_positions(sizes, shelf_count, door_count, drawer_count):
    """Where every plane is, in mm: {plane name: x, y or z}, the drawers'
    planes included. 'sizes' is {family parameter: mm}."""
    sizes = formula_sizes(sizes, shelf_count, door_count, drawer_count)
    positions = {
        LEFT: -sizes[WIDTH] / 2.0,
        RIGHT: sizes[WIDTH] / 2.0,
        FRONT: -sizes[DEPTH],
        REAR: 0.0,
        FLOOR: 0.0,
        TOP: sizes[HEIGHT],
        CENTRE: 0.0,
    }
    boxes = BOX_PLANES if has_boxes(sizes) else []
    for name, _direction, measured_from, sign, parameter in (
            PLANES + DRAWER_PLANES + boxes):
        parameter = RELABELLED.get(name, parameter)
        positions[name] = positions[measured_from] + sign * sizes[parameter]
    return positions


def panel_boxes(sizes, shelf_count, door_count, drawer_count):
    """Where each panel that shows begins and ends, in mm: {panel name:
    [(left, right), (front, back), (bottom, top)]}. Hidden shelves, doors,
    drawers, drawer boxes and rail are left out."""
    positions = plane_positions(sizes, shelf_count, door_count, drawer_count)
    shelves = shelves_shown(shelf_count, door_count, drawer_count)
    doors = shown(door_count, MAX_DOORS)
    drawers = drawers_shown(door_count, drawer_count)
    sink = is_sink(sizes)
    rail = []
    if is_over_doors(door_count, drawer_count) and not sink:
        rail = [DRAWER_RAIL]
    drawer_boxes = []
    if has_boxes(sizes):
        for box in DRAWER_BOXES[:drawers]:
            drawer_boxes += box
    boxes = {}
    for panel in (PANELS + SHELVES[:shelves] + DOORS[:doors]
                  + DRAWERS[:drawers] + rail + drawer_boxes):
        if sink and panel[0] in SINK_HIDDEN:
            continue  # the back, the top rails and drawer 1's box
        boxes[panel[0]] = [(positions[first], positions[last])
                           for first, last in panel[1:]]
    # In a sink base, drawer 1's front is the false front.
    if sink and DRAWERS[0][0] in boxes:
        boxes[FALSE_FRONT] = boxes.pop(DRAWERS[0][0])
    return boxes


def material_parameter(panel):
    """The family parameter that holds the material of this panel."""
    if panel in [front[0] for front in DOORS + DRAWERS] + [FALSE_FRONT]:
        return DOOR_MATERIAL
    if panel in ALL_BOX_PARTS:
        return DRAWER_BOX_MATERIAL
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
    ("Drawer rail", "z", ["Drawer Rail"]),
    ("Back", "y", ["Back Panel"]),
    ("Shelf", "z", [shelf[0] for shelf in SHELVES]),
    ("Door", "y", [door[0] for door in DOORS]),
    ("Drawer front", "y", [drawer[0] for drawer in DRAWERS]),
    ("False front", "y", [FALSE_FRONT]),
    ("Drawer side", "x", [name for name in ALL_BOX_PARTS if name.endswith("Side")]),
    ("Drawer box front", "y", [box[2][0] for box in DRAWER_BOXES]),
    ("Drawer back", "y", [box[3][0] for box in DRAWER_BOXES]),
    ("Drawer bottom", "z", [box[4][0] for box in DRAWER_BOXES]),
    ("Toe kick front/back", "y", ["Toe Kick Front", "Toe Kick Back"]),
    ("Toe kick end", "x", ["Toe Kick Left End", "Toe Kick Right End"]),
]


def same_size(size, other):
    """True if two panels have the same length, width and thickness. Sums
    of decimals can end a hair off, so this allows SAME_MM."""
    return all(abs(a - b) < SAME_MM for a, b in zip(size, other))


def cut_list(sizes, shelf_count, door_count, drawer_count, cabinets=1):
    """The parts to cut for a number of cabinets of one type, as rows of
    (part, pieces, length, width, thickness). The sizes are in mm, and
    the length is the longer side. Hidden panels are left out."""
    # How big each panel is along x, y and z.
    spans = {}
    for name, box in panel_boxes(sizes, shelf_count, door_count,
                                 drawer_count).items():
        spans[name] = dict((direction, last - first)
                           for direction, (first, last) in zip("xyz", box))

    rows = []
    for part, thin, names in CUT_PARTS:
        sizes_found = []  # one (length, width, thickness) for each panel
        for name in names:
            if name not in spans:
                continue  # a hidden shelf, door, drawer or rail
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
    left_side = panel_boxes(sizes, 0, 0, 0)["Left Side"]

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

    # The top drawer's height, on the drawer itself. A single drawer without
    # doors fills the front, and equal drawers share it, so neither has
    # that height.
    door_count, drawer_count = base_cabinet.door_count, base_cabinet.drawer_count
    drawers = drawers_shown(door_count, drawer_count)
    equal = is_equal_stack(sizes, door_count, drawer_count)
    if (drawers > 1 and not equal) or is_over_doors(door_count, drawer_count):
        boxes = panel_boxes(sizes, base_cabinet.shelf_count, door_count,
                            drawer_count)
        top_drawer = boxes.get(DRAWERS[0][0]) or boxes[FALSE_FRONT]
        found.append((TOP_DRAWER_FIELD[0], "right",
                      boxview.edges(top_drawer, 2),
                      cut_text(sizes[TOP_DRAWER_HEIGHT], base_cabinet.imperial)))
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


def outside(sizes, shelf_count, door_count, drawer_count):
    """The space the whole cabinet takes, doors included, in mm:
    [(left, right), (front, back), (bottom, top)]."""
    boxes = panel_boxes(sizes, shelf_count, door_count, drawer_count).values()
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

def section_cuts(sizes, shelf_count, door_count, drawer_count):
    """Where each section is cut, in mm: {section: y, x or z}.

    A (a y) goes between the two top rails. B (an x) goes a little left of
    the middle, so that it cuts a door and not the gap between two doors.
    C (a z) goes half way between a shelf and what is above it, so that you
    look down on that shelf. It takes the shelf nearest below the middle of
    the cabinet, or else the lowest one. Below a drawer the space for the
    shelves ends under the drawer rail."""
    positions = plane_positions(sizes, shelf_count, door_count, drawer_count)
    shelf_count = shelves_shown(shelf_count, door_count, drawer_count)
    below, above = "Bottom Panel Top", "Rail Underside"
    if is_over_doors(door_count, drawer_count):
        above = "Drawer Rail Bottom"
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


def cut_marks(sizes, shelf_count, door_count, drawer_count):
    """The lines that show where the sections are cut: a list of (view,
    letter, start, end). 'view' is the drawing the line goes in. 'start' and
    'end' are points (x, y, z) on the outside of the cabinet."""
    (left, right), (front, back), _height = outside(
        sizes, shelf_count, door_count, drawer_count)
    cuts = section_cuts(sizes, shelf_count, door_count, drawer_count)
    y, x, z = cuts[SECTION_A], cuts[SECTION_B], cuts[SECTION_C]
    return [
        (PLAN_VIEW, "A", (left, y, 0), (right, y, 0)),
        (PLAN_VIEW, "B", (x, front, 0), (x, back, 0)),
        (FRONT_VIEW, "C", (left, 0, z), (right, 0, z)),
    ]


def opening_lines(sizes, shelf_count, door_count, drawer_count):
    """The dashed lines in the front view that show how the doors open: a
    list of (start, end), both points (x, y, z). On each door two lines
    come together at the side with the hinges.

    Two doors have their hinges on the outside. For one door there are no
    lines, because the cabinet does not know which side its hinges are.
    A drawer pulls straight out, so it has no lines."""
    if shown(door_count, MAX_DOORS) < 2:
        return []
    boxes = panel_boxes(sizes, shelf_count, door_count, drawer_count)
    lines = []
    for name, hinge, opens in [("Door 1", 0, 1), ("Door 2", 1, 0)]:
        sides, (front, _back), (bottom, top) = boxes[name]
        point = (sides[hinge], front, (bottom + top) / 2.0)
        for corner in (bottom, top):
            lines.append(((sides[opens], front, corner), point))
    return lines


# ------------------------------------------------ dimensions

def sheet_dimensions(sizes, shelf_count, door_count, drawer_count):
    """The dimension lines of a cabinet sheet: a list of (view, side, row,
    planes, values).

    'side' is the side of the cabinet the line is drawn on: "below",
    "above" or "left". The right is for the labels. 'row' is 1 for the line
    nearest to the cabinet, 2 for the next one out. 'planes' are the planes
    the line measures between, in order. 'values' are the sizes it should
    show, in mm, one for each step from a plane to the next."""
    positions = plane_positions(sizes, shelf_count, door_count, drawer_count)
    drawers = drawers_shown(door_count, drawer_count)
    shelf_count = shelves_shown(shelf_count, door_count, drawer_count)
    door_count = shown(door_count, MAX_DOORS)

    # The planes that depend on how many doors, drawers and shelves there
    # are. Drawer fronts are as wide as one door.
    door_edges = []
    for _name, sides, _depth, _height in DOORS[:door_count]:
        door_edges += sides
    if drawers and not door_count:
        door_edges = ["Doors Left", "Doors Right"]
    door_face = ["Doors Front"] if door_count or drawers else []
    shelf_bottoms = [shelf[3][0] for shelf in SHELVES[:shelf_count]]
    # The height of each door and drawer front, from the bottom up. Only
    # with drawers, so that a sheet without them stays as it was.
    front_heights = []
    if drawers:
        if door_count:
            front_heights += ["Doors Bottom", "Doors Top"]
        for number in range(drawers, 0, -1):
            front_heights += list(drawer_planes(number))

    # On each side of a view, the line nearest to the cabinet comes first.
    lines = [
        (FRONT_VIEW, "left", front_heights),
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
    if is_sink(sizes):
        # A sink base has no top rails to measure.
        lines = [line for line in lines if "Front Rail Rear" not in line[2]]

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
ALL_DRAWERS = [drawer[0] for drawer in DRAWERS]
LABELS = [
    (FRONT_VIEW, "DOOR", ["Door 2", "Door 1"]),
    (FRONT_VIEW, "DRAWER FRONT", ALL_DRAWERS),
    (FRONT_VIEW, "FALSE FRONT", [FALSE_FRONT]),
    (FRONT_VIEW, "TOE KICK", ["Toe Kick Front"]),
    (PLAN_VIEW, "TOP RAIL", ["Back Rail"]),
    (PLAN_VIEW, "SIDE", ["Right Side"]),
    (PLAN_VIEW, "DOOR", ["Door 2", "Door 1"]),
    (PLAN_VIEW, "DRAWER FRONT", ALL_DRAWERS[:1]),
    (PLAN_VIEW, "FALSE FRONT", [FALSE_FRONT]),
    (SECTION_A, "TOP RAIL", ["Back Rail"]),
    (SECTION_A, "SIDE", ["Right Side"]),
    (SECTION_A, "SHELF", ALL_SHELVES),
    (SECTION_A, "BOTTOM", ["Bottom"]),
    (SECTION_B, "TOP RAIL", ["Back Rail"]),
    (SECTION_B, "BACK", ["Back Panel"]),
    (SECTION_B, "SHELF", ALL_SHELVES),
    (SECTION_B, "TOE KICK", ["Toe Kick Back"]),
    (SECTION_B, "DRAWER RAIL", ["Drawer Rail"]),
    (SECTION_B, "DRAWER BOX", [box[3][0] for box in DRAWER_BOXES]),
    (SECTION_C, "BACK", ["Back Panel"]),
    (SECTION_C, "SIDE", ["Right Side"]),
    (SECTION_C, "SHELF", ALL_SHELVES),
    (SECTION_C, "BOTTOM", ["Bottom"]),
    (SECTION_C, "DOOR", ["Door 2", "Door 1"]),
    (SECTION_C, "DRAWER FRONT", ALL_DRAWERS),
]

# The labels in the 3D view have only a name. There a panel is partly
# hidden behind others, so each label has its own spot on its panel: how
# far along x, y and z, from 0 (left, front, bottom) to 1.
LABELS_3D = [
    ("TOP RAIL", ["Back Rail"], (0.93, 0.5, 1)),
    ("SIDE", ["Right Side"], (1, 0.65, 0.5)),
    ("TOE KICK", ["Toe Kick Right End"], (1, 0.8, 0.5)),
    ("DOOR", ["Door 2", "Door 1"], (0.99, 0, 0.02)),
    ("DRAWER FRONT", ALL_DRAWERS[:1], (0.99, 0, 0.5)),
    ("FALSE FRONT", [FALSE_FRONT], (0.99, 0, 0.5)),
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


def sheet_labels(sizes, shelf_count, door_count, drawer_count, imperial,
                 materials=None, own_line=False):
    """The labels of a cabinet sheet: a list of (view, text, box).

    'box' is where the arrow may end: [(x, x), (y, y), (z, z)] in mm. In a
    flat drawing that is the whole panel, and in the 3D view one spot on
    it. A part the cabinet does not have gets no label. Without 'materials'
    the labels show only the thickness."""
    boxes = panel_boxes(sizes, shelf_count, door_count, drawer_count)
    shelf_count = shelves_shown(shelf_count, door_count, drawer_count)
    cut = section_cuts(sizes, shelf_count, door_count,
                       drawer_count)[SECTION_C]
    thin_in = {}  # {panel name: the direction it is thin in}
    for _part, thin, names in CUT_PARTS:
        for name in names:
            thin_in[name] = thin

    found = []
    for view, part, names in LABELS:
        if view == SECTION_C and part == "DRAWER FRONT":
            # Section C looks down, so only a front that it cuts shows.
            names = [name for name in names if name in boxes
                     and boxes[name][2][0] < cut < boxes[name][2][1]]
        panel = panel_for(names, boxes)
        if panel is None:
            continue
        if view == SECTION_C and panel == "Bottom" and shelf_count > 0:
            continue  # a shelf lies over it
        if (view == PLAN_VIEW and part == "DOOR"
                and (ALL_DRAWERS[0] in boxes or FALSE_FRONT in boxes)):
            continue  # seen from above, the drawer front hides the doors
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
    'sizes' is {family parameter: mm}. 'shelf_count', 'door_count' and
    'drawer_count' are whole numbers. 'imperial' only decides how its type
    name is written. 'materials' is {family parameter: name of the
    material, or ""}."""

    def __init__(self, sizes, shelf_count, door_count, drawer_count, imperial,
                 materials):
        self.sizes = sizes
        self.shelf_count = shelf_count
        self.door_count = door_count
        self.drawer_count = drawer_count
        self.imperial = imperial
        self.materials = materials

    def type_name(self):
        """The name of its type in Revit: "W600 H870 D560 S1 DR1 DW1", or
        W24" H34 1/2" D24" S1 DR1 DW1 in an imperial project. S is the number
        of shelves, DR the number of doors and DW of drawers, with an E for
        equal drawers (DW3E). A sink base ends in SINK. Without doors there is no DR, and without
        drawers no DW, so a cabinet from before there were doors or drawers
        keeps its name."""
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
        if self.drawer_count:
            name += " DW{0}".format(self.drawer_count)
            if is_equal_stack(self.sizes, self.door_count, self.drawer_count):
                name += "E"
        if is_sink(self.sizes):
            name += " SINK"
        return name


def check(texts, imperial):
    """Check what was typed in the window.

    'texts' is {box name: text} for every box in FIELDS and in
    MATERIAL_FIELDS, for the box of TOP_DRAWER_FIELD, and for the boxes
    "shelf_count", "door_count" and "drawer_count". EQUAL_FIELD and
    SINK_FIELD are "1" when their box is ticked. A material that is not in 'texts' counts as none.
    Returns (cabinet, None) when everything is fine, or
    (None, (box name, message)) for the first box that is not."""
    sizes = dict(FIXED)
    if imperial:
        sizes[DOOR_GAP] = IMPERIAL_DOOR_GAP
        sizes.update(IMPERIAL_BOX_SIZES)
        example = '24, 34 1/2 or 600 mm'
    else:
        sizes[DOOR_GAP] = METRIC_DOOR_GAP
        sizes.update(METRIC_BOX_SIZES)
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

    sink = texts.get(SINK_FIELD, "") == "1"
    sizes[SINK_BASE] = 1 if sink else 0

    shelf_count = read_count(texts.get("shelf_count", ""), MAX_SHELVES)
    if shelf_count is None:
        return None, ("shelf_count", "{0} must be a whole number from 0 to {1}."
                                     .format(SHELF_COUNT, MAX_SHELVES))

    door_count = read_count(texts.get("door_count", ""), MAX_DOORS)
    if door_count is None:
        return None, ("door_count", "{0} must be a whole number from 0 to {1}."
                                    .format(DOOR_COUNT, MAX_DOORS))
    # One door always fits, because the width was checked above.
    if door_width(sizes, door_count) < MIN_MM:
        return None, ("door_count", "{0} can be at most 1 at this width."
                                    .format(DOOR_COUNT))

    if sink and not door_count:
        return None, ("door_count", "A sink base has doors below its false "
                                    "front. Set {0} to 1 or 2."
                                    .format(DOOR_COUNT))

    drawer_count, problem = check_drawers(texts, sizes, door_count, imperial)
    if problem is not None:
        return None, problem
    if sink and drawer_count != 1:
        return None, ("drawer_count", "A sink base has one false front at the "
                                      "top, so {0} must be 1."
                                      .format(DRAWER_COUNT))
    if sink and shelf_count:
        return None, ("shelf_count", "A sink base has no shelves: the sink and "
                                     "its pipes take the space. Set {0} to 0."
                                     .format(SHELF_COUNT))
    if shelf_count and drawer_count and not door_count:
        return None, ("shelf_count", "A cabinet with only drawers has no "
                                     "shelves. Set {0} to 0."
                                     .format(SHELF_COUNT))
    # Find the highest number of shelves that fits. 0 always does, because
    # the height was checked above.
    most = shelf_count
    while most > 0 and formula_sizes(sizes, most, door_count, drawer_count)[
            SHELF_OPENING] < MIN_MM:
        most = most - 1
    if most < shelf_count:
        return None, ("shelf_count", "{0} can be at most {1} at this height."
                                     .format(SHELF_COUNT, most))

    materials = {}
    for key, parameter in MATERIAL_FIELDS:
        name = read_material(texts.get(key, ""))
        if any(letter in NOT_IN_NAMES for letter in name):
            return None, (key, "{0} can't have any of these in its name: {1}"
                               .format(parameter, " ".join(NOT_IN_NAMES)))
        materials[parameter] = name
    return (BaseCabinet(sizes, shelf_count, door_count, drawer_count, imperial,
                        materials),
            None)


def check_drawers(texts, sizes, door_count, imperial):
    """The part of check() for the drawers and their boxes. Puts the top
    drawer's height and Equal Drawers in 'sizes'. Returns (drawer count,
    None) when everything is fine, or (None, (box name, message))."""
    drawer_count = read_count(texts.get("drawer_count", ""), MAX_DRAWERS)
    if drawer_count is None:
        return None, ("drawer_count", "{0} must be a whole number from 0 to {1}."
                                      .format(DRAWER_COUNT, MAX_DRAWERS))
    if door_count and drawer_count > 1:
        return None, ("drawer_count", "With doors, {0} can be at most 1. Set {1} "
                                      "to 0 for a stack of drawers."
                                      .format(DRAWER_COUNT, DOOR_COUNT))

    # Equal drawers only mean something in a stack of 2 or more.
    equal = texts.get(EQUAL_FIELD, "") == "1" and drawer_count > 1
    sizes[EQUAL_DRAWERS] = 1 if equal else 0

    # A drawer front must have room for its box. A door needs less, and so
    # does the false front of a sink base, which has no box.
    sink = is_sink(sizes)
    least = MIN_FRONT_MM if sink else least_drawer_front(sizes)
    box_text = least_text(MIN_BOX_MM, imperial)
    key, parameter, metric_start, imperial_start = TOP_DRAWER_FIELD
    mm = read_size(texts.get(key, ""), imperial)
    if not drawer_count or equal:
        # Without drawers, or with equal ones, the height is not used, but
        # the family still gets it. Keep what was typed if it can be read,
        # or else the start, but never so low that its box would not fit.
        if mm is None or not least <= mm <= MAX_MM:
            mm = max(least, read_size(imperial_start if imperial
                                      else metric_start, imperial))
    else:
        if mm is None:
            example = '6, 5 1/2 or 150 mm' if imperial else '150, 140.5 or 6"'
            return None, (key, "{0} must be a size such as {1}."
                               .format(parameter, example))
        if mm < least - SAME_MM and sink:
            return None, (key, "{0} must be at least {1}."
                               .format(parameter, least_text(least, imperial)))
        if mm < least - SAME_MM:
            return None, (key, "{0} must be at least {1}, so that its drawer "
                               "box is at least {2} high."
                               .format(parameter, least_text(least, imperial),
                                       box_text))
    sizes[parameter] = mm
    if not drawer_count:
        return drawer_count, None

    # The box must fit between the sides. (It always fits in the depth:
    # the two top rails need more than one slide length.)
    wide = 2 * (sizes[PANEL] + sizes[SLIDE_CLEARANCE]) + MIN_BOX_MM
    if sizes[WIDTH] < wide - SAME_MM and not sink:
        return None, ("width", "{0} must be at least {1}, so that a drawer box "
                               "of at least {2} fits between the sides."
                               .format(WIDTH, least_text(wide, imperial),
                                       box_text))

    # Below the top drawer: one door over doors, or the other drawers in a
    # stack. Each has a gap above it.
    front = sizes[HEIGHT] - sizes[TOE_HEIGHT] - sizes[DOOR_GAP]
    below = 1 if door_count else drawer_count - 1
    if not below:
        # One drawer fills the whole front.
        if front < least - SAME_MM:
            tall = least + sizes[TOE_HEIGHT] + sizes[DOOR_GAP]
            return None, ("height", "{0} must be at least {1}, so that the "
                                    "drawer box is at least {2} high."
                                    .format(HEIGHT, least_text(tall, imperial),
                                            box_text))
        return drawer_count, None
    below_least = MIN_FRONT_MM if door_count else least
    room = front - below * (sizes[DOOR_GAP] + below_least)  # for the top one
    if room < least - SAME_MM:
        if sink:
            what = "The false front and the doors must each be at least " \
                   "{0}.".format(least_text(MIN_FRONT_MM, imperial))
        elif door_count:
            what = "The drawer front must be at least {0}, for its box, and " \
                   "the doors at least {1}.".format(
                       least_text(least, imperial),
                       least_text(MIN_FRONT_MM, imperial))
        else:
            what = "Each drawer front must be at least {0}, so that its box " \
                   "is at least {1} high.".format(
                       least_text(least, imperial), box_text)
        return None, ("drawer_count",
                      "There is no room for so many fronts at this height. "
                      + what)
    if not equal and mm > room + SAME_MM:
        return None, (key, "{0} can be at most {1}, so that each front below "
                           "it is at least {2}."
                           .format(parameter, most_text(room, imperial),
                                   least_text(below_least, imperial)))
    return drawer_count, None
