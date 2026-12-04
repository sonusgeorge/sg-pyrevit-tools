# -*- coding: utf-8 -*-
"""The 3D points of every tendon in a bundle.

A bundle follows one tendon line on the drawing. Along the span its
tendons sit side by side, touching. Over the transition length at each
end they spread apart in plan, centred on the line, until their centres
are `spread` apart at the anchors. Every tendon keeps the line's heights.

Plain Python with no Revit, so it can be checked outside Revit.
All lengths in millimetres; heights are measured from the level.
"""

import math

# Points closer than this along the line are merged into one.
MERGE = 25.0
# How many pieces each transition is cut into, so the spread is smooth.
TRANSITION_STEPS = 6


def distance(p, q):
    return math.hypot(q[0] - p[0], q[1] - p[1])


def line_length(line):
    return sum(distance(line[i], line[i + 1]) for i in range(len(line) - 1))


def corner_distances(line):
    """How far along the line each of its inner corners is."""
    result = []
    walked = 0.0
    for i in range(len(line) - 2):
        walked += distance(line[i], line[i + 1])
        result.append(walked)
    return result


def place_on_line(line, along):
    """The (x, y) point at a distance along the line, and the sideways
    direction (to the left of the line) to offset tendons in. At a corner
    the sideways direction splits the angle, and is longer so that the
    offset tendons stay parallel to both pieces."""
    walked = 0.0
    last = len(line) - 2
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        piece = distance(a, b)
        if walked + piece >= along - 1e-6 or i == last:
            t = 0.0 if piece == 0 else (along - walked) / piece
            t = max(0.0, min(1.0, t))
            point = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            left = (-(b[1] - a[1]) / piece, (b[0] - a[0]) / piece)
            if t > 1 - 1e-6 and i < last:  # exactly on a corner
                c = line[i + 2]
                nxt = distance(b, c)
                left2 = (-(c[1] - b[1]) / nxt, (c[0] - b[0]) / nxt)
                mid = (left[0] + left2[0], left[1] + left2[1])
                size = math.hypot(mid[0], mid[1])
                cos_half = size / 2.0
                left = (mid[0] / size / cos_half, mid[1] / size / cos_half)
            return point, left
        walked += piece
    return line[-1], (0.0, 0.0)


def height_curve(stations):
    """A smooth curve of height along the line through (along, height)
    pairs: returns a function along -> height. Between two pairs it is a
    cubic whose slope at each pair is set by the pairs on either side."""
    pts = []
    for along, z in sorted(stations):
        if pts and along - pts[-1][0] < 1.0:
            continue  # two heights at the same place: keep the first
        pts.append((along, z))
    n = len(pts)
    slopes = []
    for k in range(n):
        before = pts[max(k - 1, 0)]
        after = pts[min(k + 1, n - 1)]
        slopes.append((after[1] - before[1]) / (after[0] - before[0]) if n > 1 else 0.0)

    def height(along):
        if along <= pts[0][0]:
            return pts[0][1]
        for k in range(n - 1):
            (s0, z0), (s1, z1) = pts[k], pts[k + 1]
            if along <= s1:
                h = s1 - s0
                t = (along - s0) / h
                return ((2 * t ** 3 - 3 * t ** 2 + 1) * z0
                        + (t ** 3 - 2 * t ** 2 + t) * h * slopes[k]
                        + (-2 * t ** 3 + 3 * t ** 2) * z1
                        + (t ** 3 - t ** 2) * h * slopes[k + 1])
        return pts[-1][1]
    return height


def spacing_at(along, length, diameter, spread, transition):
    """How far apart the tendon centres are at a distance along the line:
    `diameter` (touching) along the span, `spread` at the ends, changing
    smoothly over the transition length."""
    from_end = min(along, length - along)
    if transition <= 0 or from_end >= transition:
        return diameter
    t = from_end / transition
    return spread + (diameter - spread) * (1 - math.cos(math.pi * t)) / 2


def bundle_tendons(line, stations, count, diameter, spread, transition):
    """Every tendon of a bundle, as a list of (x, y, z) points.

    line: the bundle's line in plan [(x, y), ...].
    stations: (distance along the line, height above level) pairs.
    Returns a list with one point list per tendon, ordered from the right
    of the line to its left (looking from its start)."""
    length = line_length(line)
    height = height_curve(stations)

    # Where to put points: at every height, every corner, and through
    # each transition, so the spread is drawn smoothly.
    wanted = [s for s, _ in stations] + corner_distances(line) + [0.0, length]
    if count > 1 and transition > 0:
        for k in range(TRANSITION_STEPS + 1):
            step = min(transition, length / 2) * k / TRANSITION_STEPS
            wanted += [step, length - step]
    alongs = []
    for along in sorted(wanted):
        along = max(0.0, min(length, along))
        if alongs and along - alongs[-1] < MERGE:
            continue
        alongs.append(along)
    if length - alongs[-1] < MERGE:
        alongs[-1] = length  # always end exactly at the anchor
    else:
        alongs.append(length)

    tendons = [[] for _ in range(count)]
    for along in alongs:
        (x, y), left = place_on_line(line, along)
        z = height(along)
        gap = spacing_at(along, length, diameter, spread, transition)
        for i in range(count):
            offset = (i - (count - 1) / 2.0) * gap
            tendons[i].append((x + left[0] * offset, y + left[1] * offset, z))
    return tendons


def end_direction(points, at_start):
    """The direction in plan pointing out of the slab at one end of a
    tendon: from its second point to its first (or from its second-last
    point to its last)."""
    a, b = (points[1], points[0]) if at_start else (points[-2], points[-1])
    size = distance(a, b)
    return ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
