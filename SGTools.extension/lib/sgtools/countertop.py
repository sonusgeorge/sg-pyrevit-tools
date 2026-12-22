# -*- coding: utf-8 -*-
"""The maths of a countertop: reading its sizes, checking them, where its
planes and solids go, the cut list, and the boxes and dimensions of the 3D
picture.

Plain Python with no Revit, like cabinet.py, whose helpers for reading and
writing sizes it uses. Every size here is in millimetres.

A countertop is a slab that lies on base cabinets, with or without a hole
for a sink. There are two kinds of sink:
- a simple bowl, rectangular or round, that is part of the countertop.
- a real sink: a family from the project, such as a manufacturer's. The
  countertop then has only the hole, made to the size of that sink's bowl.

Where the countertop sits, measured from the point you place it by, as in
cabinet.py:
- x runs along its length. The middle is x = 0.
- y runs from front to back. The back edge, at the wall, is y = 0, and the
  front edge is at a negative y.
- z runs up. The underside, which lies on the cabinets, is z = 0. The bowl
  hangs below that.
"""

import math

from sgtools import boxview
from sgtools import cabinet
from sgtools.cabinet import (cut_text, least_text, most_text, read_material,
                             read_size, number_text, inch_text, size_text,
                             SAME_MM)

FAMILY_NAME = "Countertop"

# ---------------------------------------------------------------- sizes

# The family parameters. Width, Depth and Height are already in Revit's
# Metric Casework template: here Width is the length along the wall and
# Height is the thickness of the slab.
LENGTH = cabinet.WIDTH
DEPTH = cabinet.DEPTH
THICKNESS = cabinet.HEIGHT
SINK_WIDTH = "Sink Width"    # the hole, along the length
SINK_DEPTH = "Sink Depth"    # the hole, from front to back
BOWL_DEPTH = "Bowl Depth"    # from the underside down to the bowl's bottom
BOWL_WALL = "Bowl Wall"      # how thick the bowl's sides and bottom are

# Three yes/no parameters, kept in 'sizes' as 1 or 0, like Sink Base in
# cabinet.py: is there a hole, is it round, and does our own bowl show
# under it. With a real sink there is a hole but no simple bowl.
HAS_SINK = "Has Sink"
ROUND_SINK = "Round Sink"
SIMPLE_BOWL = "Simple Bowl"
SWITCHES = [HAS_SINK, ROUND_SINK, SIMPLE_BOWL]

# A text parameter with the name of the real sink, for the cut list.
SINK_NAME = "Sink Name"

# How far the hole is from the middle of the countertop: to the right, and
# towards the front. A negative number goes the other way. They are
# instance parameters, not type parameters: each countertop placed has its
# own, so the sink can sit over the sink base in every kitchen run.
#
# A new countertop starts with 0, the middle, which fits every length.
# Before version 0.2 the place was measured from the left end and started
# at 600 mm. On a countertop of 600 the hole then ran off the end, and
# Revit left out the slab.
SINK_OFFSET = "Sink Offset"
SINK_OFFSET_FRONT = "Sink Offset To Front"
OFFSETS = [SINK_OFFSET, SINK_OFFSET_FRONT]

# The fields of the window: (key, family parameter, start in mm, start in
# an imperial project). The keys are the names of the boxes, like in
# cabinet.FIELDS.
FIELDS = [
    ("length", LENGTH, "1200", '48"'),
    ("depth", DEPTH, "600", '25"'),
    ("thickness", THICKNESS, "30", '1 1/4"'),
]
SINK_FIELDS = [
    ("sink_width", SINK_WIDTH),
    ("sink_depth", SINK_DEPTH),
    ("bowl_depth", BOWL_DEPTH),
]

# What the Sink list can say. The two simple bowls start with these sizes:
# (width, depth, bowl depth) in mm and as typed in an imperial project.
NO_SINK, SQUARE_BOWL, ROUND_BOWL, REAL_SINK = "none", "square", "round", "real"
SINK_STARTS = {
    SQUARE_BOWL: (("760", "450", "200"), ('30"', '18"', '8"')),
    ROUND_BOWL: (("400", "400", "150"), ('16"', '16"', '6"')),
}

BOWL_WALL_MM = 10.0

# The names of the sizes in the window and its messages. Length is Width
# in the family, so the family names would confuse.
LABELS = {
    "length": "Length", "depth": "Depth", "thickness": "Thickness",
    "sink_width": "Sink width", "sink_depth": "Sink depth",
    "bowl_depth": "Bowl depth",
}

# What a countertop may be: (least, most) in mm.
LIMITS = {
    LENGTH: (300.0, 4200.0),
    DEPTH: (200.0, 1200.0),
    THICKNESS: (10.0, 100.0),
    SINK_WIDTH: (200.0, 1500.0),
    SINK_DEPTH: (200.0, 900.0),
    BOWL_DEPTH: (50.0, 400.0),
}

# The least the slab may be beside the hole, on every side. Narrower, it
# would break. The formulas below keep the hole this far from the edges.
MIN_EDGE_MM = 50.0

# Without a sink the hole is hidden, but its planes are still in the
# family. It then gets this size, which fits the smallest countertop.
HIDDEN_HOLE_MM = 100.0

# How far the front edge reaches past the cabinet doors, when the depth is
# worked out from the cabinets it lies on.
OVERHANG_MM = 20.0
OVERHANG_IMPERIAL_MM = 12.7  # 1/2"

# The two materials: (name of its box in the window, family parameter).
COUNTERTOP_MATERIAL = "Countertop Material"
SINK_MATERIAL = "Sink Material"
MATERIAL_FIELDS = [
    ("countertop_material", COUNTERTOP_MATERIAL),
    ("sink_material", SINK_MATERIAL),
]

# ---------------------------------------------------------------- formulas

# Sizes Revit works out itself. worked_out() does the same sums in Python,
# for the 3D picture: change both together.
HALF_SINK = "Half Sink Width"
HALF_SINK_DEPTH = "Half Sink Depth"
ROUND_RADIUS = "Round Radius"
ROUND_INSIDE = "Round Inside Radius"
SINK_POSITION = "Sink Position"  # from the left end to the hole's middle
SINK_SETBACK = "Sink Setback"    # from the back edge to the hole
SHOW_PLAIN_TOP = "Show Plain Top"
SHOW_SQUARE_HOLE = "Show Square Hole"
SHOW_ROUND_HOLE = "Show Round Hole"
SHOW_SQUARE_BOWL = "Show Square Bowl"
SHOW_ROUND_BOWL = "Show Round Bowl"


def between_formula(wanted, least, most):
    """A Revit formula for 'wanted', but never under 'least' or over
    'most'. Revit's if(a, b, c) means: b when a is true, or else c."""
    return "if({0} < {1}, {1}, if({0} > {2}, {2}, {0}))".format(
        wanted, least, most)


EDGE = "{0:.0f} mm".format(MIN_EDGE_MM)

# (parameter, what it holds, formula), like cabinet.FORMULAS. A formula
# may only use what stands above it.
FORMULAS = [
    (HALF_SINK, "length", "{0} / 2".format(SINK_WIDTH)),
    (HALF_SINK_DEPTH, "length", "{0} / 2".format(SINK_DEPTH)),
    # The round hole is drawn even when it is hidden, and is small then,
    # so that it fits beside any size of rectangular hole.
    (ROUND_RADIUS, "length", "if({0}, {1}, {2:.0f} mm)".format(
        ROUND_SINK, HALF_SINK, HIDDEN_HOLE_MM / 2)),
    (ROUND_INSIDE, "length", "{0} - {1}".format(ROUND_RADIUS, BOWL_WALL)),
    (SHOW_PLAIN_TOP, "yes/no", "not({0})".format(HAS_SINK)),
    (SHOW_SQUARE_HOLE, "yes/no", "and({0}, not({1}))".format(
        HAS_SINK, ROUND_SINK)),
    (SHOW_ROUND_HOLE, "yes/no", "and({0}, {1})".format(HAS_SINK, ROUND_SINK)),
    (SHOW_SQUARE_BOWL, "yes/no", "and({0}, {1})".format(
        SHOW_SQUARE_HOLE, SIMPLE_BOWL)),
    (SHOW_ROUND_BOWL, "yes/no", "and({0}, {1})".format(
        SHOW_ROUND_HOLE, SIMPLE_BOWL)),
]

# These two use the offsets, so they are instance parameters as well.
INSTANCE_FORMULAS = [
    (SINK_POSITION, "length", between_formula(
        "({0} / 2 + {1})".format(LENGTH, SINK_OFFSET),
        "({0} + {1})".format(HALF_SINK, EDGE),
        "({0} - {1} - {2})".format(LENGTH, HALF_SINK, EDGE))),
    (SINK_SETBACK, "length", between_formula(
        "(({0} - {1}) / 2 + {2})".format(DEPTH, SINK_DEPTH, SINK_OFFSET_FRONT),
        EDGE,
        "({0} - {1} - {2})".format(DEPTH, SINK_DEPTH, EDGE))),
]


def between(wanted, least, most):
    """The same as between_formula, in Python."""
    if wanted < least:
        return least
    if wanted > most:
        return most
    return wanted


def worked_out(sizes, offset=0.0, to_front=0.0):
    """All the sizes that planes use, in mm: the ones in 'sizes', and what
    the formulas above make of them."""
    found = dict(sizes)
    half = sizes[SINK_WIDTH] / 2.0
    found[HALF_SINK] = half
    found[HALF_SINK_DEPTH] = sizes[SINK_DEPTH] / 2.0
    found[ROUND_RADIUS] = half if is_round(sizes) else HIDDEN_HOLE_MM / 2
    found[ROUND_INSIDE] = found[ROUND_RADIUS] - sizes[BOWL_WALL]
    found[SINK_POSITION] = between(
        sizes[LENGTH] / 2.0 + offset, half + MIN_EDGE_MM,
        sizes[LENGTH] - half - MIN_EDGE_MM)
    found[SINK_SETBACK] = between(
        (sizes[DEPTH] - sizes[SINK_DEPTH]) / 2.0 + to_front, MIN_EDGE_MM,
        sizes[DEPTH] - sizes[SINK_DEPTH] - MIN_EDGE_MM)
    return found


# --------------------------------------------------------------- planes and solids

# The template's planes, with the names they have there (see cabinet.py).
LEFT, RIGHT = cabinet.LEFT, cabinet.RIGHT
FRONT, REAR = cabinet.FRONT, cabinet.REAR
FLOOR, TOP = cabinet.FLOOR, cabinet.TOP

# The planes of the hole and the bowl.
SINK_CENTRE, SINK_MIDDLE = "Sink Centre", "Sink Middle"
CUT_LEFT, CUT_RIGHT = "Cut-out Left", "Cut-out Right"
CUT_BACK, CUT_FRONT = "Cut-out Back", "Cut-out Front"
BOWL_BOTTOM, BOWL_FLOOR = "Bowl Bottom", "Bowl Floor"
BOWL_LEFT, BOWL_RIGHT = "Bowl Inside Left", "Bowl Inside Right"
BOWL_BACK, BOWL_FRONT = "Bowl Inside Back", "Bowl Inside Front"
ROUND_LEFT, ROUND_RIGHT = "Round Left", "Round Right"
ROUND_IN_LEFT, ROUND_IN_RIGHT = "Round Inside Left", "Round Inside Right"

# (name, direction, measured from, which way, parameter), like
# cabinet.PLANES: 'which way' is 1 when the plane is further along x, y or
# z than the one it is measured from, -1 when it is before it.
PLANES = [
    (SINK_CENTRE, "x", LEFT, 1, SINK_POSITION),
    (CUT_LEFT, "x", SINK_CENTRE, -1, HALF_SINK),
    (CUT_RIGHT, "x", SINK_CENTRE, 1, HALF_SINK),
    (CUT_BACK, "y", REAR, -1, SINK_SETBACK),
    (CUT_FRONT, "y", CUT_BACK, -1, SINK_DEPTH),
    (BOWL_BOTTOM, "z", FLOOR, -1, BOWL_DEPTH),
    (BOWL_FLOOR, "z", BOWL_BOTTOM, 1, BOWL_WALL),
    (BOWL_LEFT, "x", CUT_LEFT, 1, BOWL_WALL),
    (BOWL_RIGHT, "x", CUT_RIGHT, -1, BOWL_WALL),
    (BOWL_BACK, "y", CUT_BACK, -1, BOWL_WALL),
    (BOWL_FRONT, "y", CUT_FRONT, 1, BOWL_WALL),
    # The round hole: its middle, and its left and right side.
    (SINK_MIDDLE, "y", CUT_BACK, -1, HALF_SINK_DEPTH),
    (ROUND_LEFT, "x", SINK_CENTRE, -1, ROUND_RADIUS),
    (ROUND_RIGHT, "x", SINK_CENTRE, 1, ROUND_RADIUS),
    (ROUND_IN_LEFT, "x", SINK_CENTRE, -1, ROUND_INSIDE),
    (ROUND_IN_RIGHT, "x", SINK_CENTRE, 1, ROUND_INSIDE),
]

# The solids: (name, outline, hole or None, bottom and top, shown by). An
# outline is a rectangle, ((left, right), (front, back)), or a circle,
# (left, right, middle from front to back, radius). A hole is drawn the
# same way, inside the outline. The three tops lie in the same place, and
# so do the two bowls: only one of each shows.
PLAIN_TOP = "Countertop"
SQUARE_TOP = "Countertop With Square Hole"
ROUND_TOP = "Countertop With Round Hole"
BOWL_SIDES = "Bowl Sides"
BOWL_BASE = "Bowl Bottom Panel"
ROUND_BOWL_SIDES = "Round Bowl Sides"
ROUND_BOWL_BASE = "Round Bowl Bottom"
WHOLE = ((LEFT, RIGHT), (FRONT, REAR))
SQUARE_HOLE = ((CUT_LEFT, CUT_RIGHT), (CUT_FRONT, CUT_BACK))
BOWL_INSIDE = ((BOWL_LEFT, BOWL_RIGHT), (BOWL_FRONT, BOWL_BACK))
ROUND_HOLE = (ROUND_LEFT, ROUND_RIGHT, SINK_MIDDLE, ROUND_RADIUS)
ROUND_BOWL_INSIDE = (ROUND_IN_LEFT, ROUND_IN_RIGHT, SINK_MIDDLE, ROUND_INSIDE)
SOLIDS = [
    (PLAIN_TOP, WHOLE, None, (FLOOR, TOP), SHOW_PLAIN_TOP),
    (SQUARE_TOP, WHOLE, SQUARE_HOLE, (FLOOR, TOP), SHOW_SQUARE_HOLE),
    (ROUND_TOP, WHOLE, ROUND_HOLE, (FLOOR, TOP), SHOW_ROUND_HOLE),
    (BOWL_SIDES, SQUARE_HOLE, BOWL_INSIDE, (BOWL_FLOOR, FLOOR),
     SHOW_SQUARE_BOWL),
    (BOWL_BASE, SQUARE_HOLE, None, (BOWL_BOTTOM, BOWL_FLOOR),
     SHOW_SQUARE_BOWL),
    (ROUND_BOWL_SIDES, ROUND_HOLE, ROUND_BOWL_INSIDE, (BOWL_FLOOR, FLOOR),
     SHOW_ROUND_BOWL),
    (ROUND_BOWL_BASE, ROUND_HOLE, None, (BOWL_BOTTOM, BOWL_FLOOR),
     SHOW_ROUND_BOWL),
]
BOWLS = (BOWL_SIDES, BOWL_BASE, ROUND_BOWL_SIDES, ROUND_BOWL_BASE)


def is_circle(outline):
    """True for a circle, which has four parts. A rectangle has two."""
    return len(outline) == 4


def material_parameter(solid):
    """The material parameter of this solid."""
    if solid in BOWLS:
        return SINK_MATERIAL
    return COUNTERTOP_MATERIAL


def has_sink(sizes):
    return bool(sizes.get(HAS_SINK, 0))


def is_round(sizes):
    return bool(sizes.get(ROUND_SINK, 0))


def shows_bowl(sizes):
    """True if our own simple bowl shows. A countertop from version 0.1
    has no Simple Bowl parameter: its bowl always showed."""
    return has_sink(sizes) and bool(sizes.get(SIMPLE_BOWL, 1))


def shown_solids(sizes):
    """The names of the solids that show, as the yes/no formulas decide."""
    if not has_sink(sizes):
        return [PLAIN_TOP]
    names = [ROUND_TOP if is_round(sizes) else SQUARE_TOP]
    if shows_bowl(sizes):
        names += ([ROUND_BOWL_SIDES, ROUND_BOWL_BASE] if is_round(sizes)
                  else [BOWL_SIDES, BOWL_BASE])
    return names


def plane_positions(sizes, offset=0.0, to_front=0.0):
    """Where every plane is, in mm along its direction: {plane: mm}. The
    two offsets are those of one countertop."""
    found = {
        LEFT: -sizes[LENGTH] / 2.0, RIGHT: sizes[LENGTH] / 2.0,
        REAR: 0.0, FRONT: -sizes[DEPTH],
        FLOOR: 0.0, TOP: sizes[THICKNESS],
    }
    values = worked_out(sizes, offset, to_front)
    for name, _direction, measured_from, sign, parameter in PLANES:
        found[name] = found[measured_from] + sign * values[parameter]
    return found


# ---------------------------------------------------------------- the 3D picture

def preview_boxes(sizes, offset=0.0, to_front=0.0):
    """The boxes of the 3D picture by name, as preview.Preview.show wants
    them: {name: box}, where a box is [(x from, to), (y from, to), (z from,
    to)].

    The picture can only draw boxes. So a round hole shows as the square
    around it, and a real sink as a simple bowl of the same size."""
    at = plane_positions(sizes, offset, to_front)
    boxes = {}
    for name, outline, hole, (bottom, top), _shown_by in SOLIDS:
        if name in (ROUND_TOP, ROUND_BOWL_SIDES, ROUND_BOWL_BASE):
            continue
        if (name == PLAIN_TOP) == has_sink(sizes):
            continue
        z = (at[bottom], at[top])
        (left, right), (front, back) = [[at[plane] for plane in pair]
                                        for pair in outline]
        if hole is None:
            boxes[name] = [(left, right), (front, back), z]
            continue
        # A solid with a hole is drawn as the four boxes around it.
        (h_left, h_right), (h_front, h_back) = [[at[plane] for plane in pair]
                                                for pair in hole]
        around = [
            [(left, h_left), (front, back), z],        # left of the hole
            [(h_right, right), (front, back), z],      # right of it
            [(h_left, h_right), (front, h_front), z],  # in front of it
            [(h_left, h_right), (h_back, back), z],    # behind it
        ]
        for number, box in enumerate(around):
            boxes["{0} {1}".format(name, number + 1)] = box
    return boxes


def dimensions(top):
    """The dimensions for the 3D picture, like cabinet.dimensions."""
    sizes = top.sizes
    at = plane_positions(sizes, top.offset, top.to_front)
    whole = [(at[LEFT], at[RIGHT]), (at[FRONT], at[REAR]), (0, at[TOP])]
    found = []
    for name, parameter, place, box, along in [
            ("length", LENGTH, "bottom", whole, 0),
            ("depth", DEPTH, "bottom", whole, 1),
            ("thickness", THICKNESS, "left", whole, 2)]:
        found.append((name, place, boxview.edges(box, along),
                      cut_text(sizes[parameter], top.imperial)))
    if has_sink(sizes):
        cut = [(at[CUT_LEFT], at[CUT_RIGHT]), (at[CUT_FRONT], at[CUT_BACK]),
               (at[BOWL_BOTTOM], 0)]
        for name, parameter, place, along in [
                ("sink_width", SINK_WIDTH, "top", 0),
                ("bowl_depth", BOWL_DEPTH, "right", 2)]:
            found.append((name, place, boxview.edges(cut, along),
                          cut_text(sizes[parameter], top.imperial)))
    return found


# ---------------------------------------------------------------- the cut list

CUT_OUT_ROW = "Sink cut-out"
ROUND_CUT_OUT_ROW = "Round sink cut-out"


def cut_list(sizes, how_many=1):
    """The countertop's rows for the cut list: (part, pieces, length,
    width, thickness), like cabinet.cut_list. The hole is a row of its
    own, with the bowl depth as its thickness."""
    # Length is always the longer side, as in cabinet.cut_list.
    def sides(one, other):
        return max(one, other), min(one, other)
    rows = [("Countertop", how_many)
            + sides(sizes[LENGTH], sizes[DEPTH]) + (sizes[THICKNESS],)]
    if has_sink(sizes):
        rows.append((ROUND_CUT_OUT_ROW if is_round(sizes) else CUT_OUT_ROW,
                     how_many)
                    + sides(sizes[SINK_WIDTH], sizes[SINK_DEPTH])
                    + (sizes[BOWL_DEPTH],))
    return rows


def part_material(part, materials):
    """What the Material column says for a row of the cut list. The hole of
    a real sink gets the name of that sink, so the workshop knows which
    one it is for."""
    if part in (CUT_OUT_ROW, ROUND_CUT_OUT_ROW):
        return materials.get(SINK_NAME) or materials.get(SINK_MATERIAL, "")
    return materials.get(COUNTERTOP_MATERIAL, "")


# ---------------------------------------------------------------- a real sink

# The hole is a little larger than the bowl, so that the sink goes in: this
# much on every side.
HOLE_GAP_MM = 2.0


class RealSink(object):
    """A sink family from the project, as measured in Revit.

    'name' is its family and type. 'bowl' and 'whole' are ((left, right),
    (front, back)) in mm, measured from the point the sink is placed by:
    'bowl' is what hangs below the rim, and 'whole' is all of it, with its
    rim and tap. 'rim' is how high the rim is above that point: Revit's own
    kitchen sinks are drawn 900 mm up. 'bowl_depth' is how far the bowl
    hangs below the rim, and 'reach' how far the bowl's outline gets from
    its own middle."""

    def __init__(self, name, bowl, whole, rim, bowl_depth, reach):
        self.name = name
        self.bowl = bowl
        self.whole = whole
        self.rim = rim
        self.bowl_depth = bowl_depth
        width, depth = [last - first for first, last in bowl]
        # A circle reaches equally far everywhere: half its width. The
        # corners of a square reach 1.41 times as far as that.
        self.is_round = (abs(width - depth) < 2.0
                         and reach < 1.03 * width / 2.0)

    def bowl_middle(self):
        """The middle of the bowl from the sink's point: (x, y)."""
        return tuple((first + last) / 2.0 for first, last in self.bowl)

    def hole(self, imperial):
        """The size of the hole for it, (width, depth), rounded up to a
        whole mm or 1/16"."""
        step = 25.4 / 16 if imperial else 1.0
        width, depth = [
            math.ceil((last - first + 2 * HOLE_GAP_MM) / step - 0.0001) * step
            for first, last in self.bowl]
        if self.is_round:
            width = depth = max(width, depth)
        return width, depth

    def to_front(self):
        """How far the hole is in front of the middle, when the whole sink
        is centred from front to back. A ledge for the tap behind the bowl
        pushes the bowl forward. The front is at a negative y."""
        front, back = self.whole[1]
        return (front + back) / 2.0 - self.bowl_middle()[1]


# ---------------------------------------------------------------- checking

class Countertop(object):
    """A countertop whose sizes have been checked. 'sizes' is {family
    parameter: mm}, with the SWITCHES as 1 or 0. 'offset' and 'to_front'
    say how far the hole is from the middle. 'materials' is {family
    parameter: name, or ""}. 'real_sink' is a RealSink, or None."""

    def __init__(self, sizes, imperial, materials, offset=0.0, to_front=0.0,
                 real_sink=None):
        self.sizes = sizes
        self.imperial = imperial
        self.materials = materials
        self.offset = offset
        self.to_front = to_front
        self.real_sink = real_sink

    def sink_name(self):
        return self.real_sink.name if self.real_sink else ""

    def sink_point(self):
        """Where the real sink's point goes, from the countertop's own
        point: (x, y, z) in mm. Its bowl then hangs in the middle of the
        hole, and its rim is level with the top."""
        at = plane_positions(self.sizes, self.offset, self.to_front)
        x, y = self.real_sink.bowl_middle()
        return (at[SINK_CENTRE] - x, at[SINK_MIDDLE] - y,
                at[TOP] - self.real_sink.rim)

    def type_name(self):
        """Its type name in Revit: "L1800 D600 T30", and then the sink. A
        simple bowl adds "SINK 760x450x200" or "ROUND SINK 400x150", and a
        real sink only its hole: "HOLE 700x400" or "ROUND HOLE 461". In an
        imperial project the sizes are in inches."""
        def text(parameter):
            mm = self.sizes[parameter]
            return inch_text(mm) if self.imperial else number_text(mm, 1)
        name = "L{0} D{1} T{2}".format(text(LENGTH), text(DEPTH),
                                       text(THICKNESS))
        if not has_sink(self.sizes):
            return name
        parts = [text(SINK_WIDTH)]
        if not is_round(self.sizes):
            parts.append(text(SINK_DEPTH))
        if shows_bowl(self.sizes):
            parts.append(text(BOWL_DEPTH))
        return "{0} {1}{2} {3}".format(
            name, "ROUND " if is_round(self.sizes) else "",
            "SINK" if shows_bowl(self.sizes) else "HOLE", "x".join(parts))


def starting_countertop():
    """The countertop that the family file is made with. It is always the
    same one, so the file never depends on what was made first. Its round
    hole is smaller than the rectangular one, so no two planes lie in the
    same place while Revit locks the solids to them."""
    sizes = {LENGTH: 1200.0, DEPTH: 600.0, THICKNESS: 30.0,
             SINK_WIDTH: 600.0, SINK_DEPTH: 400.0, BOWL_DEPTH: 200.0,
             BOWL_WALL: BOWL_WALL_MM,
             HAS_SINK: 1, ROUND_SINK: 0, SIMPLE_BOWL: 1}
    return Countertop(sizes, False, {COUNTERTOP_MATERIAL: "",
                                     SINK_MATERIAL: ""})


def sink_starts(kind, imperial):
    """The sizes a simple bowl starts with, as texts for the window."""
    metric, inches = SINK_STARTS[kind]
    return inches if imperial else metric


def check_size(key, parameter, text, imperial):
    """One typed size in mm, or (None, problem)."""
    mm = read_size(text, imperial)
    label = LABELS[key]
    if mm is None:
        return None, (key, "Type a number for {0}.".format(label.lower()))
    least, most = LIMITS[parameter]
    if mm < least - SAME_MM:
        return None, (key, "{0} must be at least {1}.".format(
            label, least_text(least, imperial)))
    if mm > most + SAME_MM:
        return None, (key, "{0} can be at most {1}.".format(
            label, most_text(most, imperial)))
    return mm, None


def check(texts, imperial, offset=0.0, real_sink=None):
    """Read and check the typed sizes, like cabinet.check: (Countertop,
    None), or (None, (key of the box to fix, what is wrong)).

    'texts' has a text for each key in FIELDS and SINK_FIELDS, "sink"
    (NO_SINK, SQUARE_BOWL, ROUND_BOWL or REAL_SINK) and the material boxes.
    'offset' is how far the sink base is from the middle of the countertop,
    to the right. 'real_sink' is the RealSink that goes with REAL_SINK."""
    sizes = {BOWL_WALL: BOWL_WALL_MM}
    for key, parameter, _metric, _inches in FIELDS:
        mm, problem = check_size(key, parameter, texts.get(key, ""), imperial)
        if problem:
            return None, problem
        sizes[parameter] = mm

    kind = texts.get("sink", NO_SINK)
    if kind == REAL_SINK and real_sink is None:
        return None, ("sink", "Choose a sink.")
    is_real = kind == REAL_SINK
    is_a_round = kind == ROUND_BOWL or (is_real and real_sink.is_round)
    sizes[HAS_SINK] = 0 if kind == NO_SINK else 1
    sizes[ROUND_SINK] = 1 if is_a_round else 0
    sizes[SIMPLE_BOWL] = 0 if is_real else 1

    to_front = 0.0
    if kind == NO_SINK:
        sizes[SINK_WIDTH] = sizes[SINK_DEPTH] = HIDDEN_HOLE_MM
        sizes[BOWL_DEPTH] = LIMITS[BOWL_DEPTH][0]
        offset = 0.0
    elif is_real:
        sizes[SINK_WIDTH], sizes[SINK_DEPTH] = real_sink.hole(imperial)
        # It is measured from the rim, but Bowl Depth from the underside.
        sizes[BOWL_DEPTH] = max(real_sink.bowl_depth - sizes[THICKNESS],
                                2 * BOWL_WALL_MM)
        to_front = real_sink.to_front()
    else:
        for key, parameter in SINK_FIELDS:
            # A round bowl is as deep as it is wide: one box is enough.
            if is_a_round and parameter == SINK_DEPTH:
                sizes[SINK_DEPTH] = sizes[SINK_WIDTH]
                continue
            mm, problem = check_size(key, parameter, texts.get(key, ""),
                                     imperial)
            if problem:
                return None, problem
            sizes[parameter] = mm

    problem = check_hole(sizes, imperial, is_real)
    if problem is None and is_real:
        problem = check_rim(sizes, imperial, real_sink)
    if problem is None and kind != NO_SINK:
        # The formula would push the hole away from the end. Then it would
        # not be over the sink base any more, so say it instead.
        position = worked_out(sizes, offset)[SINK_POSITION]
        if abs(position - (sizes[LENGTH] / 2.0 + offset)) > SAME_MM:
            problem = ("length", "The sink base is too close to an end of "
                       "the countertop for this sink. Make the countertop "
                       "longer or choose a narrower sink.")
    if problem is None and is_real:
        problem = check_place(sizes, imperial, real_sink, offset, to_front)
    if problem is not None:
        return None, problem

    materials = {}
    for key, parameter in MATERIAL_FIELDS:
        materials[parameter] = read_material(texts.get(key, ""))
    return Countertop(sizes, imperial, materials, offset, to_front,
                      real_sink if is_real else None), None


def check_hole(sizes, imperial, is_real):
    """What is wrong with the size of the hole, or None: enough countertop
    must stay on every side of it."""
    edge = least_text(MIN_EDGE_MM, imperial)
    for parameter, across, key, where in [
            (SINK_WIDTH, LENGTH, "sink_width", "on each side"),
            (SINK_DEPTH, DEPTH, "sink_depth", "in front and behind")]:
        most = sizes[across] - 2 * MIN_EDGE_MM
        if sizes[parameter] <= most + SAME_MM:
            continue
        if is_real:
            return ("sink", "This sink needs a hole of {0}. The countertop "
                    "has room for {1}, so that {2} stays {3}.".format(
                        size_text(sizes[parameter], imperial),
                        most_text(most, imperial), edge, where))
        if is_round(sizes):
            key = "sink_width"  # the only box of a round bowl
        return (key, "{0} can be at most {1}, so that {2} of countertop "
                "stays {3}.".format(LABELS[key], most_text(most, imperial),
                                    edge, where))
    return None


def check_rim(sizes, imperial, real_sink):
    """What is wrong if the whole sink, with its rim, is larger than the
    countertop, or None."""
    for (first, last), across, key in zip(real_sink.whole, (LENGTH, DEPTH),
                                          ("length", "depth")):
        if last - first > sizes[across] + SAME_MM:
            return (key, "This sink is {0} {1} with its rim, more than the "
                    "countertop.".format(size_text(last - first, imperial),
                                         "wide" if key == "length" else "deep"))
    return None


def check_place(sizes, imperial, real_sink, offset, to_front):
    """What is wrong if a part of the sink sticks out past the countertop,
    or None. check_rim only compares sizes. The hole has to stay away from
    the edges, and that can push the rim, a tap or a drainer over the back
    or past an end."""
    at = plane_positions(sizes, offset, to_front)
    bowl_x, bowl_y = real_sink.bowl_middle()
    (left, right), (front, back) = real_sink.whole
    # Where the sink's own point goes, like in Countertop.sink_point.
    x, y = at[SINK_CENTRE] - bowl_x, at[SINK_MIDDLE] - bowl_y
    for key, past, edge, more in [
            ("length", at[LEFT] - (x + left), "the left end", "longer"),
            ("length", x + right - at[RIGHT], "the right end", "longer"),
            ("depth", at[FRONT] - (y + front), "the front", "deeper"),
            ("depth", y + back - at[REAR], "the back", "deeper")]:
        if past > SAME_MM:
            return (key, "This sink would stick out {0} past {1} of the "
                    "countertop. Make the countertop {2} or choose a smaller "
                    "sink.".format(size_text(past, imperial), edge, more))
    return None


def bowl_warning(top, inside):
    """A sentence if the sink is wider than the inside of the sink base,
    or None. It is only a warning: a cabinet's side can be notched.
    'inside' is that width in mm, or None without a sink base."""
    if inside is None or not has_sink(top.sizes):
        return None
    if top.sizes[SINK_WIDTH] <= inside + SAME_MM:
        return None
    return ("The sink needs {0}, but the sink base is only {1} wide inside. "
            "It will cut into the sides of the cabinet.".format(
                size_text(top.sizes[SINK_WIDTH], top.imperial),
                size_text(inside, top.imperial)))


# ---------------------------------------------------------------- over cabinets

def over_cabinets(runs, imperial):
    """Where a countertop goes over some cabinets in a row.

    'runs' is a list of (start, end, depth, panel, is_sink) for each
    cabinet: where it starts and ends along the row in mm, its Depth, how
    thick its panels and doors are, and whether it is a sink base. Returns
    (length, depth, middle, offset, inside): 'middle' is the middle of the
    row, 'offset' how far the first sink base is to the right of that, and
    'inside' how wide that sink base is inside. The last two are None
    without a sink base."""
    start = float(min(run[0] for run in runs))
    end = float(max(run[1] for run in runs))
    middle = (start + end) / 2.0
    overhang = OVERHANG_IMPERIAL_MM if imperial else OVERHANG_MM
    depth = max(run[2] + run[3] for run in runs) + overhang
    for run_start, run_end, _depth, panel, is_sink in runs:
        if is_sink:
            return (end - start, depth, middle,
                    (run_start + run_end) / 2.0 - middle,
                    run_end - run_start - 2 * panel)
    return end - start, depth, middle, None, None
