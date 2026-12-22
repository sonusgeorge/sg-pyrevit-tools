# -*- coding: utf-8 -*-
"""The maths of a millwork set: base cabinets in one, two or three rows,
with a countertop over each row. A straight kitchen, an L, a U or an island.

Plain Python with no Revit, like cabinet.py and countertop.py. Those two
know everything about ONE cabinet and ONE countertop. This file only
decides where each of them goes. Every size here is in millimetres.

How a set lies on the floor, seen from above:

        (0, 0) corner
           +--------- side A --------->  x
           |  [corner] [A1] [A2] [A3]
         side [B1]                 [C1]
           B  [B2]                 [C2]   side C, only in a U
           |
           v  (a negative y)

- The corner of the set is x = 0, y = 0, on the floor.
- Side A runs to the right. Its backs are on the line y = 0, and its
  fronts look down the page, at a negative y, like one cabinet does in
  cabinet.py.
- Side B comes towards you from the corner, and side C from the other end
  of side A. Their fronts look at each other.
- Cabinets are numbered from the corner outwards, and side A from the left.
"""

import math

from sgtools import boxview, cabinet, countertop
from sgtools.cabinet import SAME_MM, cut_text, read_size, size_text

# ---------------------------------------------------------------- shapes

STRAIGHT, L_SHAPE, U_SHAPE, ISLAND = "straight", "l", "u", "island"
SHAPES = [(STRAIGHT, "Straight"), (L_SHAPE, "L"), (U_SHAPE, "U"),
          (ISLAND, "Island")]

# The sides that each shape has.
SIDES = {STRAIGHT: "A", L_SHAPE: "AB", U_SHAPE: "ABC", ISLAND: "A"}

# Which way each side runs away from its corner, and which way its fronts
# look, as (x, y). These four numbers are all that makes a side different.
AWAY = {"A": (1, 0), "B": (0, -1), "C": (0, -1)}
FRONT = {"A": (0, -1), "B": (1, 0), "C": (-1, 0)}

# At a corner, the first cabinet of a side starts this far past the doors
# of the other side, so that the doors and drawers there can open.
CORNER_GAP_MM = 50.0
CORNER_GAP_IMPERIAL_MM = 50.8  # 2"

# ---------------------------------------------------------------- cabinets

DOORS, DRAWERS, SINK = "doors", "drawers", "sink"

# (kind, its name in the window, what its number counts, the most of them)
KINDS = [
    (DOORS, "Doors", "Doors", cabinet.MAX_DOORS),
    (DRAWERS, "Drawers", "Drawers", cabinet.MAX_DRAWERS),
    (SINK, "Sink base", "Doors", cabinet.MAX_DOORS),
]

# A cabinet up to this wide usually has one door: 600 mm or 24".
ONE_DOOR_MM = 610.0
USUAL_DRAWERS = "3"


class Item(object):
    """One cabinet as it is chosen in the window: its kind, and its width
    and its number of doors or drawers as typed."""

    def __init__(self, kind, width, count):
        self.kind = kind
        self.width = width
        self.count = count

    def copy(self):
        return Item(self.kind, self.width, self.count)


def usual_count(kind, width, imperial):
    """How many doors or drawers such a cabinet usually has, as a text."""
    if kind == DRAWERS:
        return USUAL_DRAWERS
    mm = read_size(width, imperial)
    return "1" if mm is not None and mm <= ONE_DOOR_MM else "2"


def new_item(kind, imperial):
    """A new cabinet of this kind, with its usual width and number."""
    if kind == SINK:
        width = "36" if imperial else "900"
    else:
        width = "24" if imperial else "600"
    return Item(kind, width, usual_count(kind, width, imperial))


# What each side starts with, so that the window opens with a whole set.
STARTS = {"A": [DOORS, SINK, DRAWERS], "B": [DRAWERS, DOORS],
          "C": [DOORS, DOORS]}


def start_items(imperial):
    """The cabinets the window starts with: {side: [Item]}."""
    return dict((side, [new_item(kind, imperial) for kind in kinds])
                for side, kinds in STARTS.items())


# ---------------------------------------------------------------- the sizes of the whole set

BACK_OVERHANG = "back_overhang"

# The boxes for the whole set: (key, name in the window, start in mm, start
# in an imperial project). The countertop's depth is not here, because it
# follows from the cabinets.
FIELDS = [
    ("height", "Cabinet height", "870", "34 1/2"),
    ("depth", "Cabinet depth", "560", "24"),
    ("thickness", "Countertop thickness", "30", "1 1/4"),
    (BACK_OVERHANG, "Overhang at the back", "300", "12"),
]

# The names of all the material boxes. They are the same as in cabinet.py
# and countertop.py.
MATERIAL_FIELDS = cabinet.MATERIAL_FIELDS + countertop.MATERIAL_FIELDS


class Problem(object):
    """What is wrong. 'key' is the box to fix, and 'side' and 'number' the
    cabinet it belongs to (number 0 is the first), or None when it is about
    the whole set."""

    def __init__(self, key, message, side=None, number=None):
        self.key = key
        self.message = message
        self.side = side
        self.number = number


# ---------------------------------------------------------------- what a set is made of

def add(point, direction, distance):
    """The point that is this far from another one, in a direction."""
    return (point[0] + direction[0] * distance,
            point[1] + direction[1] * distance)


class Placed(object):
    """A cabinet or a countertop and where it goes.

    'point' is where its own point goes, (x, y): the middle of its back
    edge. 'height' is how high that is above the floor. 'front' is the way
    its front looks."""

    def __init__(self, side, number, what, point, height):
        self.side = side
        self.number = number
        self.what = what  # a cabinet.BaseCabinet or countertop.Countertop
        self.point = point
        self.height = height
        self.front = FRONT[side]

    def name(self):
        """What it is called in the window, such as "A2"."""
        return "{0}{1}".format(self.side, self.number + 1)

    def turned(self, box):
        """A box of the cabinet or countertop itself, moved and turned to
        where it is in the set. Fronts look along x or y, so a box still
        stands square after turning."""
        (left, right), (front, back), (bottom, top) = box
        # Seen from its front, "to the right" is a quarter turn from the
        # way it looks. "To the back" is the opposite of the way it looks.
        to_right = (-self.front[1], self.front[0])
        corners = []
        for x, y in ((left, front), (right, back)):
            corners.append(add(add(self.point, to_right, x), self.front, -y))
        (x1, y1), (x2, y2) = corners
        return [(min(x1, x2), max(x1, x2)), (min(y1, y2), max(y1, y2)),
                (bottom + self.height, top + self.height)]


class MillworkSet(object):
    """A set whose sizes have been checked.

    'cabinets' and 'tops' are lists of Placed. 'lengths' is how long each
    side is, {side: mm}, measured from the corner."""

    def __init__(self, shape, imperial, cabinets, tops, lengths, warnings):
        self.shape = shape
        self.imperial = imperial
        self.cabinets = cabinets
        self.tops = tops
        self.lengths = lengths
        self.warnings = warnings


# ---------------------------------------------------------------- checking

def cabinet_texts(item, texts, imperial):
    """The texts that cabinet.check wants, for one cabinet of the set. What
    this window does not ask for gets the Base Cabinet's start size."""
    column = 3 if imperial else 2
    wanted = dict((field[0], field[column]) for field in cabinet.FIELDS)
    top_drawer = cabinet.TOP_DRAWER_FIELD
    wanted[top_drawer[0]] = top_drawer[column]
    for key, _parameter in cabinet.MATERIAL_FIELDS:
        wanted[key] = texts.get(key, "")
    wanted["height"] = texts.get("height", "")
    wanted["depth"] = texts.get("depth", "")
    wanted["width"] = item.width
    wanted["shelf_count"] = "1" if item.kind == DOORS else "0"
    wanted["door_count"] = "0" if item.kind == DRAWERS else item.count
    # A sink base counts its false front as a drawer.
    wanted["drawer_count"] = {DOORS: "0", DRAWERS: item.count, SINK: "1"}[item.kind]
    wanted[cabinet.SINK_FIELD] = "1" if item.kind == SINK else "0"
    return wanted


def check_cabinet(item, side, number, texts, imperial):
    """One cabinet of the set, checked: (BaseCabinet, None), or (None,
    Problem)."""
    name = "{0}{1}".format(side, number + 1)
    if item.kind == DRAWERS and item.count.strip() == "0":
        return None, Problem("count", "{0}: type how many drawers, from 1 to "
                             "{1}.".format(name, cabinet.MAX_DRAWERS), side, number)
    if item.kind != DRAWERS and item.count.strip() == "0":
        return None, Problem("count", "{0}: type how many doors, 1 or 2.".format(
            name), side, number)
    result, problem = cabinet.check(cabinet_texts(item, texts, imperial), imperial)
    if problem is None:
        return result, None
    key, message = problem
    if key in ("height", "depth") or key in dict(MATERIAL_FIELDS):
        return None, Problem(key, message)  # it is the same for every cabinet
    if key in ("shelf_count", "top_drawer_height") or (
            key == "drawer_count" and
            cabinet.read_count(item.count, cabinet.MAX_DRAWERS) is not None):
        # This window has no boxes for those: the height is what is wrong.
        return None, Problem("height", "{0} does not fit in this height. Make "
                             "the cabinets higher, or change {0}.".format(name))
    key = "width" if key == "width" else "count"
    return None, Problem(key, "{0}: {1}".format(name, message), side, number)


def exact(mm):
    """A size as a text that means the same in every project."""
    return "{0:.4f} mm".format(mm)


def check(shape, items, texts, imperial, real_sink=None):
    """Check everything that was chosen and typed, and work out where it all
    goes: (MillworkSet, None), or (None, Problem).

    'items' is {side: [Item]}. 'texts' has a text for each key in FIELDS and
    MATERIAL_FIELDS, "sink" (a kind of sink from countertop.py) and the
    countertop's three sink sizes. 'real_sink' is a countertop.RealSink."""
    overhang = 0.0
    if shape == ISLAND:
        overhang = read_size(texts.get(BACK_OVERHANG, ""), imperial)
        if overhang is None:
            return None, Problem(BACK_OVERHANG, "Type how far the countertop "
                                 "reaches past the back. 0 is allowed.")

    # 1. Check every cabinet by itself.
    checked = {}
    for side in SIDES[shape]:
        if not items[side]:
            return None, Problem("add", "Side {0} has no cabinets. Add one, or "
                                 "choose another shape.".format(side), side)
        checked[side] = []
        for number, item in enumerate(items[side]):
            result, problem = check_cabinet(item, side, number, texts, imperial)
            if problem is not None:
                return None, problem
            checked[side].append(result)
        sinks = [number for number, item in enumerate(items[side])
                 if item.kind == SINK]
        if len(sinks) > 1:
            return None, Problem("kind", "Side {0} has two sink bases, but its "
                                 "countertop can have one sink. Give one of them "
                                 "another kind.".format(side), side, sinks[1])

    # 2. Where the first cabinet of each side starts. All the cabinets are
    #    equally deep, and their doors are one panel thick.
    sizes = checked["A"][0].sizes
    doors_at = sizes[cabinet.DEPTH] + sizes[cabinet.PANEL]
    has_corner = len(SIDES[shape]) > 1
    corner_gap = CORNER_GAP_IMPERIAL_MM if imperial else CORNER_GAP_MM
    first = doors_at + corner_gap if has_corner else 0.0

    # 3. How long each side is. In a U, side A has a corner at both ends.
    lengths, ends = {}, {}
    for side in SIDES[shape]:
        ends[side] = first + sum(each.sizes[cabinet.WIDTH] for each in checked[side])
        lengths[side] = ends[side]
    if shape == U_SHAPE:
        lengths["A"] += first
    corners = {"A": (0.0, 0.0), "B": (0.0, 0.0), "C": (lengths["A"], 0.0)}

    # 4. The cabinets of each side, one after the other, and its countertop.
    cabinets, tops, warnings = [], [], []
    for side in SIDES[shape]:
        runs, at = [], first
        for number, each in enumerate(checked[side]):
            width = each.sizes[cabinet.WIDTH]
            middle = add(corners[side], AWAY[side], at + width / 2.0)
            cabinets.append(Placed(side, number, each, middle, 0.0))
            runs.append((at, at + width, each.sizes[cabinet.DEPTH],
                         each.sizes[cabinet.PANEL], cabinet.is_sink(each.sizes)))
            at += width
        top, warning, problem = check_top(shape, side, runs, lengths[side],
                                          overhang, corners[side], texts,
                                          imperial, real_sink,
                                          sizes[cabinet.HEIGHT])
        if problem is not None:
            return None, problem
        tops.append(top)
        if warning:
            warnings.append("Side {0}: {1}".format(side, warning))
    return MillworkSet(shape, imperial, cabinets, tops, lengths, warnings), None


def check_top(shape, side, runs, length, overhang, corner, texts, imperial,
              real_sink, height):
    """The countertop of one side: (Placed, warning, None), or (None, None,
    Problem). 'runs' says where its cabinets are, see
    countertop.over_cabinets."""
    _length, depth, middle, offset, inside = countertop.over_cabinets(runs, imperial)

    # Side A goes through the corner. The other sides stop against its front
    # edge, so the pieces meet without a gap and don't overlap.
    start = 0.0 if side == "A" else depth
    long_ = length - start
    deep = depth + overhang

    for size, parameter, what in [(long_, countertop.LENGTH, "long"),
                                  (deep, countertop.DEPTH, "deep")]:
        least, most = countertop.LIMITS[parameter]
        if least - SAME_MM <= size <= most + SAME_MM:
            continue
        key = "add"
        if what == "deep":
            key = BACK_OVERHANG if shape == ISLAND else "depth"
        limit = "It can be at most " + cabinet.most_text(most, imperial)
        if size < least:
            limit = "It must be at least " + cabinet.least_text(least, imperial)
        return None, None, Problem(key, "The countertop of side {0} would be {1} "
                                   "{2}. {3}.".format(
                                       side, size_text(size, imperial), what, limit),
                                   side if key == "add" else None)

    top_texts = dict((key, texts.get(key, "")) for key in
                     ["thickness"] + [field[0] for field in countertop.SINK_FIELDS
                                      + countertop.MATERIAL_FIELDS])
    top_texts["length"], top_texts["depth"] = exact(long_), exact(deep)
    top_texts["sink"] = countertop.NO_SINK
    to_right = 0.0
    if offset is not None:
        top_texts["sink"] = texts.get("sink", countertop.NO_SINK)
        # How far the sink base is from the middle of this countertop, away
        # from the corner. The countertop wants it "to the right", seen from
        # the front. For side B that is the other way: towards the corner.
        away = middle + offset - (start + long_ / 2.0)
        to_right = -away if side == "B" else away
    result, problem = countertop.check(top_texts, imperial, to_right, real_sink)
    if problem is not None:
        key, message = problem
        # The countertop's size follows from the cabinets, so say it in words
        # that fit this window.
        if key == "depth":
            key, message = "sink", (
                "This sink is too deep for the countertop of side {0}. Choose a "
                "smaller one, or make the cabinets deeper.".format(side))
        elif key == "length":
            key, message = "sink", (
                "The sink does not fit over the sink base of side {0}. Choose a "
                "smaller sink, make that sink base wider, or put a cabinet "
                "between it and the end.".format(side))
        return None, None, Problem(key, message)

    if countertop.has_sink(result.sizes) and overhang:
        # The sink stays over the cabinets: in front of the middle of a
        # countertop that reaches past their back.
        result.to_front += overhang / 2.0
        at = countertop.worked_out(result.sizes, result.offset, result.to_front)
        wanted = ((deep - result.sizes[countertop.SINK_DEPTH]) / 2.0
                  + result.to_front)
        if abs(at[countertop.SINK_SETBACK] - wanted) > SAME_MM:
            return None, None, Problem("sink", "This sink is too deep for the "
                                       "cabinets. Choose a smaller one, or make "
                                       "the cabinets deeper.")
    point = add(corner, AWAY[side], start + long_ / 2.0)
    point = add(point, FRONT[side], -overhang)  # its back edge
    return (Placed(side, 0, result, point, height),
            countertop.bowl_warning(result, inside), None)


# ---------------------------------------------------------------- the 3D picture

def group_boxes(millwork_set):
    """The boxes of the 3D picture in groups: {group: {box name: box}}. Each
    cabinet is a group, called A1, and so is each slab, called "Top A".

    preview.py works out which group is in front of which, and then the
    order of the boxes in each group. That is much faster than comparing
    every box with every other one. It only works if no group reaches into
    another. A simple bowl hangs inside its sink base, so it is put in the
    group of that cabinet."""
    groups, sink_bases = {}, {}
    for placed in millwork_set.cabinets:
        base = placed.what
        boxes = cabinet.panel_boxes(base.sizes, base.shelf_count,
                                    base.door_count, base.drawer_count)
        groups[placed.name()] = dict(
            ("{0} {1}".format(placed.name(), panel), placed.turned(box))
            for panel, box in boxes.items())
        if cabinet.is_sink(base.sizes):
            sink_bases[placed.side] = placed.name()
    for placed in millwork_set.tops:
        top = placed.what
        slab = {}
        for name, box in countertop.preview_boxes(
                top.sizes, top.offset, top.to_front).items():
            full_name = "Top {0} {1}".format(placed.side, name)
            if name.startswith(countertop.BOWLS):
                groups[sink_bases[placed.side]][full_name] = placed.turned(box)
            else:
                slab[full_name] = placed.turned(box)
        groups["Top " + placed.side] = slab
    return groups


def see_through(millwork_set):
    """The names of the boxes to see through: doors and drawer fronts."""
    fronts = ([front[0] for front in cabinet.DOORS + cabinet.DRAWERS]
              + [cabinet.FALSE_FRONT])
    return set("{0} {1}".format(placed.name(), front)
               for placed in millwork_set.cabinets for front in fronts)


def room(boxes):
    """The box around all of these boxes."""
    return [(min(box[direction][0] for box in boxes),
             max(box[direction][1] for box in boxes)) for direction in (0, 1, 2)]


def dimensions(millwork_set):
    """The dimensions of the 3D picture, like cabinet.dimensions: how long
    each side is, along its back."""
    around = room([box for boxes in group_boxes(millwork_set).values()
                   for box in boxes.values()])
    (left, right), (front, back), (bottom, top) = around
    found = []
    for side in SIDES[millwork_set.shape]:
        length = millwork_set.lengths[side]
        text = "{0}: {1}".format(side, cut_text(length, millwork_set.imperial))
        if side == "A":
            box, along, place = [(0.0, length), (front, back), (bottom, top)], 0, "bottom"
        else:
            # Only the edges at its own back, so that it is never drawn at
            # the other side of the set.
            x = left if side == "B" else right
            box, along = [(x, x), (-length, 0.0), (bottom, top)], 1
            place = "bottom" if side == "B" else "top"
        found.append(("side_" + side.lower(), place, boxview.edges(box, along), text))
    return found


# ---------------------------------------------------------------- the plan

class Plan(object):
    """The set seen from straight above, for the picture you click.

    'cabinets' is a list of (Placed, (x from, to), (y from, to)), 'tops'
    and 'adds' the same for the countertops and for the "+" places at the
    open end of each side, where 'adds' has the side instead of a Placed.
    'bowls' are only the rectangles."""

    def __init__(self, millwork_set):
        def flat(placed, box):
            return tuple(placed.turned(box)[:2])

        self.cabinets, self.tops, self.bowls, self.adds = [], [], [], []
        for placed in millwork_set.cabinets:
            sizes = placed.what.sizes
            half = sizes[cabinet.WIDTH] / 2.0
            deep = sizes[cabinet.DEPTH] + sizes[cabinet.PANEL]
            x, y = flat(placed, [(-half, half), (-deep, 0), (0, 1)])
            self.cabinets.append((placed, x, y))
        for placed in millwork_set.tops:
            top = placed.what
            at = countertop.plane_positions(top.sizes, top.offset, top.to_front)
            x, y = flat(placed, [(at[countertop.LEFT], at[countertop.RIGHT]),
                                 (at[countertop.FRONT], at[countertop.REAR]), (0, 1)])
            self.tops.append((placed, x, y))
            if countertop.has_sink(top.sizes):
                self.bowls.append(flat(placed, [
                    (at[countertop.CUT_LEFT], at[countertop.CUT_RIGHT]),
                    (at[countertop.CUT_FRONT], at[countertop.CUT_BACK]), (0, 1)]))
        for side in SIDES[millwork_set.shape]:
            _placed, x, y = [each for each in self.cabinets
                             if each[0].side == side][-1]
            if side == "A" and millwork_set.shape == U_SHAPE:
                # Both ends of side A are corners. Its "+" goes in front of
                # its last cabinet.
                middle, across = (x[0] + x[1]) / 2.0, ADD_MM / 2.0
                self.adds.append((side, (middle - across, middle + across),
                                  (y[0] - ADD_GAP_MM - ADD_MM, y[0] - ADD_GAP_MM)))
            elif side == "A":
                middle, across = (y[0] + y[1]) / 2.0, ADD_MM / 2.0
                self.adds.append((side, (x[1] + ADD_GAP_MM, x[1] + ADD_GAP_MM + ADD_MM),
                                  (middle - across, middle + across)))
            else:
                middle, across = (x[0] + x[1]) / 2.0, ADD_MM / 2.0
                self.adds.append((side, (middle - across, middle + across),
                                  (y[0] - ADD_GAP_MM - ADD_MM, y[0] - ADD_GAP_MM)))

    def room(self):
        """All that has to fit on the plan: ((x from, to), (y from, to))."""
        flat = [each[-2:] for each in self.cabinets + self.tops + self.adds]
        return ((min(x[0] for x, _y in flat), max(x[1] for x, _y in flat)),
                (min(y[0] for _x, y in flat), max(y[1] for _x, y in flat)))


# The "+" on the plan: how large it is, and how far from the last cabinet.
ADD_MM = 400.0
ADD_GAP_MM = 120.0


# ---------------------------------------------------------------- the way side A runs

# A second click by hand is never exactly straight. This close to straight
# across or straight up the page, it is taken as straight.
STRAIGHT_DEGREES = 3.0


def straighten(way, across):
    """The way side A runs, from the corner to the second click, as (x, y)
    with length 1. 'across' is the way that runs to the right on the page:
    a plan can be turned. If 'way' is nearly the same as one of the page's
    four directions, that one is returned."""
    length = math.hypot(way[0], way[1])
    way = (way[0] / length, way[1] / length)
    up = (-across[1], across[0])
    for page in (across, up, (-across[0], -across[1]), (-up[0], -up[1])):
        # Two arrows of length 1, multiplied like this, give the cosine of
        # the angle between them: 1 when they point the same way.
        if (way[0] * page[0] + way[1] * page[1]
                > math.cos(math.radians(STRAIGHT_DEGREES))):
            return page
    return way
