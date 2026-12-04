# -*- coding: utf-8 -*-
"""Work out the 3D points of PT tendons from a DXF drawing (Outline step 5).

Plain Python with no Revit, so it can be checked outside Revit.
All lengths are in millimetres. Heights are measured from the level.
"""

import re

# How far from a tendon end its anchor CGS text may be.
ANCHOR_REACH = 1000.0
# Two points closer than this are treated as the same point.
SAME_POINT = 1.0


class Tendon(object):
    """A tendon that is ready to be built."""

    def __init__(self, name, points):
        self.name = name
        self.points = points  # [(x, y, height above level), ...] along the tendon


def first_number(text):
    """The first number in a text: "75" -> 75.0, "H=75" -> 75.0, "abc" -> None."""
    found = re.search(r"-?\d+(\.\d+)?", text)
    return float(found.group()) if found else None


def place(p):
    """A point written for the problem list, for example "(1200, 7500)"."""
    return "({:.0f}, {:.0f})".format(p[0], p[1])


def distance(p, q):
    return ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5


def distance_to_segment(p, a, b):
    """The shortest distance from point p to the straight piece a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return distance(p, a)
    # How far along a-b the closest point is, from 0 (at a) to 1 (at b).
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2
    t = max(0.0, min(1.0, t))
    return distance(p, (a[0] + t * dx, a[1] + t * dy))


def distance_to_path(p, path):
    pts = path.points
    return min(distance_to_segment(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def crossing(a, b, c, d):
    """Where piece a-b crosses piece c-d, as a fraction along a-b
    (0 at a, 1 at b), or None if they do not cross."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    across = rx * sy - ry * sx
    if abs(across) < 1e-9:
        return None  # parallel: they never cross at one point
    qx, qy = c[0] - a[0], c[1] - a[1]
    t = (qx * sy - qy * sx) / across  # fraction along a-b
    u = (qx * ry - qy * rx) / across  # fraction along c-d
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return t
    return None


def support_heights(supports, texts, problems):
    """Step 5.1: give each support line the number of its nearest text.
    Returns two lists with one entry per support line: its height (None
    if it has no text or more than one), and all the numbers found for it."""
    found = [[] for _ in supports]
    for text in texts:
        value = first_number(text.value)
        if value is None:
            problems.append("Text '{}' at {} has no number.".format(text.value, place(text.point)))
            continue
        nearest = min(range(len(supports)), key=lambda i: distance_to_path(text.point, supports[i]))
        found[nearest].append(value)
    return [values[0] if len(values) == 1 else None for values in found], found


def crossings(tendon, supports):
    """Step 5.2: every place the tendon crosses a support line, as
    (distance along the tendon, (x, y), support number), in order."""
    result = []
    walked = 0.0
    pts = tendon.points
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        piece = distance(a, b)
        for s, support in enumerate(supports):
            sp = support.points
            for j in range(len(sp) - 1):
                t = crossing(a, b, sp[j], sp[j + 1])
                if t is None:
                    continue
                along = walked + t * piece
                # A crossing exactly on a tendon corner is found twice.
                if any(s == r[2] and abs(along - r[0]) < SAME_POINT for r in result):
                    continue
                result.append((along, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), s))
        walked += piece
    result.sort(key=lambda r: r[0])
    return result, walked


def share_cgs_texts(drawing, cgs_layer, tendon_layers):
    """Give each CGS text to the family whose tendon line is nearest to it,
    so that, at a slab corner, a beam tendon cannot take the CGS written
    for a slab tendon. Returns {tendon layer: [its CGS texts]}."""
    lines = [p for p in drawing.paths if p.layer in tendon_layers]
    shared = dict((layer, []) for layer in tendon_layers)
    for text in drawing.texts:
        if text.layer == cgs_layer and lines:
            nearest = min(lines, key=lambda p: distance_to_path(text.point, p))
            shared[nearest.layer].append(text)
    return shared


def anchor_cgs(end, cgs_texts):
    """Step 5.4: the CGS at a tendon end, from its family's CGS texts within
    ANCHOR_REACH. Returns (number, None), or (None, the reason)."""
    values = set()
    for text in cgs_texts:
        value = first_number(text.value)
        if value is not None and distance(text.point, end) <= ANCHOR_REACH:
            values.add(value)
    if not values:
        return None, "no CGS text near the tendon end at {}".format(place(end))
    if len(values) > 1:
        found = ", ".join("{:g}".format(v) for v in sorted(values))
        return None, "CGS texts that disagree ({}) near the tendon end at {}".format(found, place(end))
    return values.pop(), None


def reading_order(path):
    """Sort tendons that run along X from bottom to top, and tendons that
    run along Y from left to right."""
    xs = [p[0] for p in path.points]
    ys = [p[1] for p in path.points]
    if max(xs) - min(xs) >= max(ys) - min(ys):
        return (0, min(ys), min(xs))
    return (1, min(xs), min(ys))


def family_tendons(drawing, label, tendon_layer, support_layer, height_layer,
                   cgs_texts, base, cgs_add):
    """Step 5 for one family (banded, uniform or beam).

    cgs_texts: this family's CGS texts, from share_cgs_texts.
    base: the height of the soffit the heights are measured from, relative
    to the level (for example -250 for a slab soffit 250 below the level).
    cgs_add: what to add to a chair height to get the CGS.
    Returns the tendons that can be built, and a list of problems.
    """
    problems = []
    tendon_paths = [p for p in drawing.paths if p.layer == tendon_layer]
    supports = [p for p in drawing.paths if p.layer == support_layer]
    height_texts = [t for t in drawing.texts if t.layer == height_layer]
    if not supports:
        problems.append("{}: no support lines on layer {}.".format(label, support_layer))
        return [], problems

    heights, found = support_heights(supports, height_texts, problems)

    tendons = []
    tendon_paths.sort(key=reading_order)
    for number, path in enumerate(tendon_paths, 1):
        name = "{} {}".format(label, number)
        missing = []
        hits, length = crossings(path, supports)
        points = []

        # Step 5.4: the anchor at the start.
        start, end = path.points[0], path.points[-1]
        cgs, why = anchor_cgs(start, cgs_texts)
        if why:
            missing.append(why)
        else:
            points.append((start[0], start[1], base + cgs))

        # Step 5.3: a height at every support line it crosses.
        if not hits:
            missing.append("it crosses no support line")
        for along, (x, y), s in hits:
            if along < SAME_POINT or along > length - SAME_POINT:
                continue  # on an anchor: the anchor's CGS is used there
            if heights[s] is None:
                why = "no height text" if not found[s] else "{} height texts".format(len(found[s]))
                missing.append("{} on the support line at {}".format(why, place((x, y))))
            else:
                points.append((x, y, base + heights[s] + cgs_add))

        # The anchor at the end.
        cgs, why = anchor_cgs(end, cgs_texts)
        if why:
            missing.append(why)
        else:
            points.append((end[0], end[1], base + cgs))

        # Step 5.5: skip a tendon with a missing height. Never guess.
        if missing:
            problems.append("{} (starts at {}) skipped: {}.".format(name, place(start), "; ".join(missing)))
        else:
            tendons.append(Tendon(name, points))
    return tendons, problems
