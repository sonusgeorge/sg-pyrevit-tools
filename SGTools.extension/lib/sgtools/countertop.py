# -*- coding: utf-8 -*-
"""The maths of a countertop: reading its sizes, checking them, where its
planes and solids go, the cut list, and the boxes and dimensions of the 3D
picture.

Plain Python with no Revit, like cabinet.py, whose helpers for reading and
writing sizes it uses. Every size here is in millimetres.

A countertop is a slab that lies on base cabinets, with or without a
rectangular cut-out for a sink. A kitchen sink and a washbasin are the same
thing here, a cut-out with a bowl under it; they only start with other
sizes. Taps and pipes are not drawn.

Where the countertop sits, measured from the point you place it by, as in
cabinet.py:
- x runs along its length. The middle is x = 0.
- y runs from front to back. The back edge, at the wall, is y = 0, and the
  front edge is at a negative y.
- z runs up. The underside, which lies on the cabinets, is z = 0. The bowl
  hangs below that.
"""

from sgtools import boxview
from sgtools import cabinet
from sgtools.cabinet import (cut_text, least_text, most_text, read_material,
                             read_size, number_text, inch_text, SAME_MM)

FAMILY_NAME = "Countertop"

# ---------------------------------------------------------------- sizes

# The family parameters. Width, Depth and Height are already in Revit's
# Metric Casework template: here Width is the length along the wall and
# Height is the thickness of the slab.
LENGTH = cabinet.WIDTH
DEPTH = cabinet.DEPTH
THICKNESS = cabinet.HEIGHT
SINK_WIDTH = "Sink Width"    # the cut-out, along the length
SINK_DEPTH = "Sink Depth"    # the cut-out, from front to back
BOWL_DEPTH = "Bowl Depth"    # from the underside down to the bowl's bottom
BOWL_WALL = "Bowl Wall"      # how thick the bowl's sides and bottom are

# Whether there is a cut-out and a bowl: a yes/no, kept in 'sizes' as 1 or
# 0, like Sink Base in cabinet.py.
HAS_SINK = "Has Sink"

# Where the middle of the cut-out is, from the left end. It is an instance
# parameter, not a type parameter: each countertop placed has its own, so
# the sink can sit over the sink base in every kitchen run.
SINK_POSITION = "Sink Position"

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

# The kinds of sink, with the sizes they start with: (width, depth, bowl
# depth) in mm and as typed in an imperial project.
NO_SINK, KITCHEN_SINK, WASHBASIN = "none", "kitchen", "washbasin"
SINK_STARTS = {
    KITCHEN_SINK: (("760", "450", "200"), ('30"', '18"', '8"')),
    WASHBASIN: (("500", "400", "150"), ('20"', '16"', '6"')),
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

# The least the slab may be beside the cut-out, on every side. Narrower,
# it would break.
MIN_EDGE_MM = 50.0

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

# ---------------------------------------------------------------- planes and solids

# The template's planes, with the names they have there (see cabinet.py).
LEFT, RIGHT = cabinet.LEFT, cabinet.RIGHT
FRONT, REAR = cabinet.FRONT, cabinet.REAR
FLOOR, TOP = cabinet.FLOOR, cabinet.TOP

# The planes of the cut-out and the bowl.
SINK_CENTRE = "Sink Centre"
CUT_LEFT, CUT_RIGHT = "Cut-out Left", "Cut-out Right"
CUT_BACK, CUT_FRONT = "Cut-out Back", "Cut-out Front"
BOWL_BOTTOM, BOWL_FLOOR = "Bowl Bottom", "Bowl Floor"
BOWL_LEFT, BOWL_RIGHT = "Bowl Inside Left", "Bowl Inside Right"
BOWL_BACK, BOWL_FRONT = "Bowl Inside Back", "Bowl Inside Front"

# Sizes Revit works out itself: (parameter, what it holds, formula), like
# cabinet.FORMULAS. The cut-out is in the middle from front to back.
HALF_SINK = "Half Sink Width"
SINK_SETBACK = "Sink Setback"
SHOW_PLAIN_TOP = "Show Plain Top"
FORMULAS = [
    (HALF_SINK, "length", "{0} / 2".format(SINK_WIDTH)),
    (SINK_SETBACK, "length", "({0} - {1}) / 2".format(DEPTH, SINK_DEPTH)),
    (SHOW_PLAIN_TOP, "yes/no", "not({0})".format(HAS_SINK)),
]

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
]

# The solids: (name, outline, hole or None, bottom and top, shown by). An
# outline is ((left, right), (front, back)); a hole is drawn the same way,
# inside the outline. The plain top and the top with its cut-out lie in the
# same place: one is shown, the other hidden, by Has Sink.
PLAIN_TOP = "Countertop"
CUT_TOP = "Countertop With Cut-out"
BOWL_SIDES = "Bowl Sides"
BOWL_BASE = "Bowl Bottom Panel"
WHOLE = ((LEFT, RIGHT), (FRONT, REAR))
CUT_OUT = ((CUT_LEFT, CUT_RIGHT), (CUT_FRONT, CUT_BACK))
BOWL_INSIDE = ((BOWL_LEFT, BOWL_RIGHT), (BOWL_FRONT, BOWL_BACK))
SOLIDS = [
    (PLAIN_TOP, WHOLE, None, (FLOOR, TOP), SHOW_PLAIN_TOP),
    (CUT_TOP, WHOLE, CUT_OUT, (FLOOR, TOP), HAS_SINK),
    (BOWL_SIDES, CUT_OUT, BOWL_INSIDE, (BOWL_FLOOR, FLOOR), HAS_SINK),
    (BOWL_BASE, CUT_OUT, None, (BOWL_BOTTOM, BOWL_FLOOR), HAS_SINK),
]


def material_parameter(solid):
    """The material parameter of this solid."""
    if solid in (BOWL_SIDES, BOWL_BASE):
        return SINK_MATERIAL
    return COUNTERTOP_MATERIAL


def has_sink(sizes):
    return bool(sizes.get(HAS_SINK, 0))


def plane_positions(sizes, position):
    """Where every plane is, in mm along its direction: {plane: mm}.
    'position' is the Sink Position of one countertop."""
    found = {
        LEFT: -sizes[LENGTH] / 2.0, RIGHT: sizes[LENGTH] / 2.0,
        REAR: 0.0, FRONT: -sizes[DEPTH],
        FLOOR: 0.0, TOP: sizes[THICKNESS],
    }
    values = {SINK_POSITION: position, HALF_SINK: sizes[SINK_WIDTH] / 2.0,
              SINK_SETBACK: (sizes[DEPTH] - sizes[SINK_DEPTH]) / 2.0,
              SINK_DEPTH: sizes[SINK_DEPTH], BOWL_DEPTH: sizes[BOWL_DEPTH],
              BOWL_WALL: sizes[BOWL_WALL]}
    for name, _direction, measured_from, sign, parameter in PLANES:
        found[name] = found[measured_from] + sign * values[parameter]
    return found


def solid_boxes(sizes, position):
    """The solids that show, each as boxes for the 3D picture: {solid:
    [box, ...]}, where a box is [(x from, to), (y from, to), (z from, to)].
    A solid with a hole is drawn as the four boxes around it."""
    at = plane_positions(sizes, position)
    shown = []
    for name, outline, hole, (bottom, top), shown_by in SOLIDS:
        if (shown_by == HAS_SINK) != has_sink(sizes):
            continue
        z = (at[bottom], at[top])
        (left, right), (front, back) = [[at[plane] for plane in pair]
                                        for pair in outline]
        if hole is None:
            shown.append((name, [[(left, right), (front, back), z]]))
            continue
        (h_left, h_right), (h_front, h_back) = [[at[plane] for plane in pair]
                                                for pair in hole]
        shown.append((name, [
            [(left, h_left), (front, back), z],        # left of the hole
            [(h_right, right), (front, back), z],      # right of it
            [(h_left, h_right), (front, h_front), z],  # in front of it
            [(h_left, h_right), (h_back, back), z],    # behind it
        ]))
    return dict(shown)


def preview_boxes(sizes, position):
    """The boxes of the 3D picture by name, as preview.Preview.show wants
    them: {name: box}."""
    boxes = {}
    for solid, parts in solid_boxes(sizes, position).items():
        for number, box in enumerate(parts):
            boxes["{0} {1}".format(solid, number + 1)] = box
    return boxes


def dimensions(top):
    """The dimensions for the 3D picture, like cabinet.dimensions."""
    sizes = top.sizes
    at = plane_positions(sizes, top.sink_position())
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

def cut_list(sizes, how_many=1):
    """The countertop's rows for the cut list: (part, pieces, length,
    width, thickness), like cabinet.cut_list. The cut-out is a row of its
    own, with the bowl depth as its thickness, so the workshop knows the
    sink to order."""
    # Length is always the longer side, as in cabinet.cut_list.
    def sides(one, other):
        return max(one, other), min(one, other)
    rows = [("Countertop", how_many)
            + sides(sizes[LENGTH], sizes[DEPTH]) + (sizes[THICKNESS],)]
    if has_sink(sizes):
        rows.append(("Sink cut-out", how_many)
                    + sides(sizes[SINK_WIDTH], sizes[SINK_DEPTH])
                    + (sizes[BOWL_DEPTH],))
    return rows


def part_material(part, materials):
    """The material of a row of the cut list."""
    if part == "Sink cut-out":
        return materials.get(SINK_MATERIAL, "")
    return materials.get(COUNTERTOP_MATERIAL, "")


# ---------------------------------------------------------------- checking

class Countertop(object):
    """A countertop whose sizes have been checked. 'sizes' is {family
    parameter: mm}, with Has Sink as 1 or 0. 'position' is the Sink
    Position in mm, or None for the middle. 'materials' is {family
    parameter: name, or ""}."""

    def __init__(self, sizes, position, imperial, materials):
        self.sizes = sizes
        self.position = position
        self.imperial = imperial
        self.materials = materials

    def sink_position(self):
        if self.position is None:
            return self.sizes[LENGTH] / 2.0
        return self.position

    def type_name(self):
        """Its type name in Revit: "L1800 D600 T30", with the cut-out and
        the bowl depth after SINK: "L1800 D600 T30 SINK 760x450x200". In an
        imperial project the sizes are in inches."""
        def text(parameter):
            mm = self.sizes[parameter]
            return inch_text(mm) if self.imperial else number_text(mm, 1)
        name = "L{0} D{1} T{2}".format(text(LENGTH), text(DEPTH),
                                       text(THICKNESS))
        if has_sink(self.sizes):
            name += " SINK {0}x{1}x{2}".format(
                text(SINK_WIDTH), text(SINK_DEPTH), text(BOWL_DEPTH))
        return name


def sink_starts(kind, imperial):
    """The sizes a kind of sink starts with, as texts for the window."""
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


def check(texts, imperial, position=None):
    """Read and check the typed sizes, like cabinet.check: (Countertop,
    None), or (None, (key of the box to fix, what is wrong)). 'texts' has
    a text for each key in FIELDS and SINK_FIELDS, "sink" (NO_SINK,
    KITCHEN_SINK or WASHBASIN) and the material boxes. 'position' is the
    Sink Position worked out from the cabinets, or None for the middle."""
    sizes = {BOWL_WALL: BOWL_WALL_MM}
    for key, parameter, _metric, _inches in FIELDS:
        mm, problem = check_size(key, parameter, texts.get(key, ""), imperial)
        if problem:
            return None, problem
        sizes[parameter] = mm

    sink = texts.get("sink", NO_SINK) != NO_SINK
    sizes[HAS_SINK] = 1 if sink else 0
    if sink:
        for key, parameter in SINK_FIELDS:
            mm, problem = check_size(key, parameter, texts.get(key, ""),
                                     imperial)
            if problem:
                return None, problem
            sizes[parameter] = mm
    else:
        # Without a sink the cut-out is hidden, but its planes are still
        # in the family, so they get sizes that always fit.
        sizes[SINK_WIDTH] = sizes[SINK_DEPTH] = LIMITS[SINK_WIDTH][0]
        sizes[BOWL_DEPTH] = LIMITS[BOWL_DEPTH][0]

    edge = least_text(MIN_EDGE_MM, imperial)
    if sizes[SINK_WIDTH] > sizes[LENGTH] - 2 * MIN_EDGE_MM + SAME_MM:
        return None, ("sink_width", "Sink width can be at most {0}, so that "
                      "{1} of countertop stays on each side.".format(
                          most_text(sizes[LENGTH] - 2 * MIN_EDGE_MM, imperial),
                          edge))
    if sizes[SINK_DEPTH] > sizes[DEPTH] - 2 * MIN_EDGE_MM + SAME_MM:
        return None, ("sink_depth", "Sink depth can be at most {0}, so that "
                      "{1} of countertop stays in front and behind.".format(
                          most_text(sizes[DEPTH] - 2 * MIN_EDGE_MM, imperial),
                          edge))
    if sink and position is not None:
        half = sizes[SINK_WIDTH] / 2.0
        if (position - half < MIN_EDGE_MM - SAME_MM
                or position + half > sizes[LENGTH] - MIN_EDGE_MM + SAME_MM):
            return None, ("length", "The sink base is too close to an end of "
                          "the countertop for this sink. Make the countertop "
                          "longer or the sink narrower.")

    materials = {}
    for key, parameter in MATERIAL_FIELDS:
        materials[parameter] = read_material(texts.get(key, ""))
    return Countertop(sizes, position, imperial, materials), None


# ---------------------------------------------------------------- over cabinets

def over_cabinets(runs, imperial):
    """Where a countertop goes over some cabinets in a row.

    'runs' is a list of (start, end, depth, door, is_sink) for each
    cabinet: where it starts and ends along the row in mm, its Depth and
    door thickness, and whether it is a sink base. Returns (length, depth,
    middle, sink middle), where 'middle' is the middle of the row and
    'sink middle' the middle of the first sink base, or None."""
    start = float(min(run[0] for run in runs))
    end = float(max(run[1] for run in runs))
    overhang = OVERHANG_IMPERIAL_MM if imperial else OVERHANG_MM
    depth = max(run[2] + run[3] for run in runs) + overhang
    sinks = [(run[0] + run[1]) / 2.0 for run in runs if run[4]]
    return end - start, depth, (start + end) / 2.0, (sinks[0] if sinks else None)
