# -*- coding: utf-8 -*-
"""The maths of looking at boxes from any side, for a 3D picture.

Plain Python with no Revit and no window, so it can be checked outside
Revit and moved to C# later. It knows nothing about cabinets: to it, a
panel is just a box. preview.py uses it to draw.

A point is (x, y, z): x to the right, y to the back, z up.
A box is [(left, right), (front, back), (bottom, top)].
"""

import math

TOUCHING = 0.001  # boxes that overlap by less than this only touch


class View(object):
    """From where you look.

    'turn' is how far you walked around the boxes, in degrees: 0 is in
    front of them, 90 at their left side, 180 behind them, and -90 at
    their right side.
    'tilt' is how far you look down on them: 0 is level, 90 is from
    straight above. Below 0 you look up at them."""

    def __init__(self, turn, tilt):
        turn, tilt = math.radians(turn), math.radians(tilt)
        # Three arrows, each 1 long, in the x, y and z of the boxes:
        # what is to the right and what is up on the picture, and which
        # way your eye is.
        self.right = (math.cos(turn), -math.sin(turn), 0)
        self.up = (math.sin(tilt) * math.sin(turn),
                   math.sin(tilt) * math.cos(turn),
                   math.cos(tilt))
        self.to_eye = (-math.cos(tilt) * math.sin(turn),
                       -math.cos(tilt) * math.cos(turn),
                       math.sin(tilt))

        # Which sides of a box you see. For x, y and z: True for the side
        # where that number is highest (right, back, top), False for the
        # other one (left, front, bottom).
        self.sides = tuple(along > 0 for along in self.to_eye)

    def on_picture(self, point):
        """Where a point lands on the flat picture: (how far to the
        right, how far down)."""
        x, y, z = point
        return (x * self.right[0] + y * self.right[1] + z * self.right[2],
                -(x * self.up[0] + y * self.up[1] + z * self.up[2]))


# ---------------------------------------------------------------- boxes

def nearness(box, sides):
    """The box, measured towards you: (farthest, nearest) for x, y and z.
    A higher number is always nearer to your eye."""
    return [(first, last) if towards_you else (-last, -first)
            for (first, last), towards_you in zip(box, sides)]


def is_behind(box, other):
    """True if 'box' can't hide any of 'other', because along x, y or z
    all of it is farther away. Both come from nearness."""
    return (box[0][1] < other[0][0] + TOUCHING
            or box[1][1] < other[1][0] + TOUCHING
            or box[2][1] < other[2][0] + TOUCHING)


def back_to_front(boxes, sides):
    """The names in 'boxes', {name: box}, in the order to draw them. Each
    one is drawn over the ones before it, so what is nearer hides what is
    behind it. It depends only on which sides you see, so it stays the
    same while you turn, until another side comes into view."""
    near = dict((name, nearness(box, sides)) for name, box in boxes.items())
    left_to_draw = sorted(boxes)
    order = []
    while left_to_draw:
        for name in left_to_draw:
            # It can be drawn now if it hides none of the others.
            if all(is_behind(near[name], near[other])
                   for other in left_to_draw if other != name):
                break
        order.append(name)
        left_to_draw.remove(name)
    return order


def groups_back_to_front(groups, sides):
    """Like back_to_front, for boxes that come in groups: {group: {name:
    box}}, such as the cabinets of a kitchen. It puts the groups in order
    first, by the room that each one takes, and then the boxes in each
    group. With many boxes that is much faster. No group may reach into
    another."""
    rooms = {}
    for group, boxes in groups.items():
        rooms[group] = [(min(box[direction][0] for box in boxes.values()),
                         max(box[direction][1] for box in boxes.values()))
                        for direction in (0, 1, 2)]
    order = []
    for group in back_to_front(rooms, sides):
        order += back_to_front(groups[group], sides)
    return order


def seen_sides(box, sides):
    """The three sides of a box that you see: a list of (side, corners),
    with 'side' "top", "side" or "front" and 'corners' four points. The
    bottom is called "top" and the back "front": they are drawn in the
    same colour."""
    (left, right), (front, back), (bottom, top) = box
    x = right if sides[0] else left
    y = back if sides[1] else front
    z = top if sides[2] else bottom
    return [
        ("top", [(left, front, z), (right, front, z),
                 (right, back, z), (left, back, z)]),
        ("side", [(x, front, bottom), (x, back, bottom),
                  (x, back, top), (x, front, top)]),
        ("front", [(left, y, bottom), (right, y, bottom),
                   (right, y, top), (left, y, top)])]


# ---------------------------------------------------------------- dimensions

def edges(box, along):
    """The four edges of a box that run along x (0), y (1) or z (2), each
    as (start point, end point)."""
    found = []
    others = [direction for direction in (0, 1, 2) if direction != along]
    for first in box[others[0]]:
        for second in box[others[1]]:
            start, end = [0, 0, 0], [0, 0, 0]
            start[along], end[along] = box[along]
            start[others[0]] = end[others[0]] = first
            start[others[1]] = end[others[1]] = second
            found.append((tuple(start), tuple(end)))
    return found


# Where a dimension would like to be on the picture: (to the right, down).
# The small numbers decide when two edges suit equally well.
PLACES = {
    "bottom": (-0.1, 1),
    "top": (0.1, -1),
    "left": (-1, 0.1),
    "right": (1, 0.1),
}

# An edge that looks shorter than this part of its real length is seen
# almost end-on. A dimension along it could not be read.
END_ON = 0.15


def outer_edge(some_edges, place, view):
    """Where to draw a dimension, so that it is never in front of the
    boxes: along the outermost of these parallel edges, on the side that
    suits 'place' ("bottom", "top", "left" or "right") best.

    Returns (start, end, outwards) on the picture. 'outwards' is an arrow
    1 long, away from the boxes. Returns None if the edges are seen
    end-on."""
    lines = [(view.on_picture(start), view.on_picture(end))
             for start, end in some_edges]

    # The edges are parallel, so the first one gives the direction of all.
    (start_right, start_down), (end_right, end_down) = lines[0]
    along_right, along_down = end_right - start_right, end_down - start_down
    length = math.hypot(along_right, along_down)
    start, end = some_edges[0]
    if length < END_ON * max(abs(b - a) for a, b in zip(start, end)):
        return None

    # A quarter turn from that direction points away from the boxes, on
    # one side or the other. Take the side that suits 'place'.
    out_right, out_down = -along_down / length, along_right / length
    want_right, want_down = PLACES[place]
    if out_right * want_right + out_down * want_down < 0:
        out_right, out_down = -out_right, -out_down

    start, end = max(lines, key=lambda line: (line[0][0] * out_right
                                              + line[0][1] * out_down))
    return start, end, (out_right, out_down)
