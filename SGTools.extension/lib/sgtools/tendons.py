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


def support_heights(supports, texts, problems, read_value=first_number):
    """Step 5.1: give each support line the number of its nearest text.
    A text with a leader counts where its arrow points, not where it is
    written. read_value turns a text into a height in mm (or None).
    Returns two lists with one entry per support line: its height (None
    if it has no text, or texts that disagree), and its (number, text)
    pairs."""
    found = [[] for _ in supports]
    for text in texts:
        value = read_value(text.value)
        if value is None:
            problems.append("Text '{}' at {} has no number.".format(text.value, place(text.point)))
            continue
        nearest = min(range(len(supports)),
                      key=lambda i: distance_to_path(text.target(), supports[i]))
        found[nearest].append((value, text))
    heights = []
    for pairs in found:
        values = set(round(value, 3) for value, _ in pairs)
        # The same height written twice is no conflict.
        heights.append(pairs[0][0] if len(values) == 1 else None)
    return heights, found


def written(pairs):
    """The texts of (number, text) pairs as words, for example
    "'75' or '50' (by a leader)"."""
    return " or ".join("'{}'{}".format(text.value.strip(),
                                       "" if text.arrow is None else " (by a leader)")
                       for _, text in pairs)


def why_no_height(pairs):
    """Why a support line has no height. pairs: its (number, text) pairs.
    (The window can show where the point and its texts are.)"""
    if not pairs:
        return "no height text on this support line"
    return "texts disagree: " + written(pairs)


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


def share_cgs_texts(drawing, families):
    """Give each CGS text to its family. families: [(tendon layer, CGS
    layer)], one pair per family. A CGS layer that only one family uses
    gives that family all its texts. A CGS layer shared by several
    families gives each text to the family whose tendon line is nearest,
    so that, at a slab corner, a beam tendon cannot take the CGS written
    for a slab tendon. Returns {tendon layer: [its CGS texts]}."""
    shared = dict((tendon, []) for tendon, _ in families)
    for cgs_layer in set(cgs for _, cgs in families):
        users = [tendon for tendon, cgs in families if cgs == cgs_layer]
        lines = [p for p in drawing.paths if p.layer in users]
        for text in drawing.texts:
            if text.layer != cgs_layer:
                continue
            if len(users) == 1:
                shared[users[0]].append(text)
            elif lines:
                nearest = min(lines, key=lambda p: distance_to_path(text.target(), p))
                shared[nearest.layer].append(text)
    return shared


def near_cgs(end, cgs_texts, read_value=first_number):
    """The (number, text) pairs of the CGS texts within ANCHOR_REACH of a
    tendon end."""
    pairs = []
    for text in cgs_texts:
        value = read_value(text.value)
        if value is not None and distance(text.target(), end) <= ANCHOR_REACH:
            pairs.append((value, text))
    return pairs


def anchor_cgs(pairs):
    """Step 5.4: the CGS at a tendon end, from its CGS texts (from
    near_cgs). Returns (number in mm, None), or (None, the reason)."""
    values = set(round(value, 3) for value, _ in pairs)
    if not values:
        return None, "no CGS text near this end"
    if len(values) > 1:
        return None, "CGS texts disagree: " + written(pairs)
    return pairs[0][0], None


def numbered_texts(drawing, read_value=first_number):
    """Every text on the drawing with a number in it, on any layer, as
    (text, number in mm): the texts a user may click to take a height."""
    found = []
    for text in drawing.texts:
        value = read_value(text.value)
        if value is not None:
            found.append((text, value))
    return found


def text_at(point, numbered, reach=1.2):
    """The (text, number) the user clicked at point (x, y): the nearest
    text whose letters are around the point (within 'reach' times the
    size of the text), or None if the click is not on a text."""
    best = None
    for text, value in numbered:
        far = distance(point, text.middle)
        if far <= max(text.size, text.height) * reach and (best is None or far < best[0]):
            best = (far, text, value)
    return None if best is None else (best[1], best[2])


def reading_order(path):
    """Sort tendons that run along X from bottom to top, and tendons that
    run along Y from left to right."""
    xs = [p[0] for p in path.points]
    ys = [p[1] for p in path.points]
    if max(xs) - min(xs) >= max(ys) - min(ys):
        return (0, min(ys), min(xs))
    return (1, min(xs), min(ys))


class Family(object):
    """One family of tendons (banded, uniform or beam) read from a drawing:
    its tendon lines, and the heights of its support lines."""

    def __init__(self, drawing, label, tendon_layer, support_layer,
                 height_layer, cgs_texts, read_value=first_number):
        self.label = label
        self.tendon_layer = tendon_layer
        self.cgs_texts = cgs_texts
        self.read_value = read_value
        self.problems = []
        self.lines = sorted([p for p in drawing.paths if p.layer == tendon_layer],
                            key=reading_order)
        self.supports = [p for p in drawing.paths if p.layer == support_layer]
        texts = [t for t in drawing.texts if t.layer == height_layer]
        if not self.supports:
            self.problems.append("{}: no support lines on layer {}.".format(label, support_layer))
            self.heights, self.found = [], []
        else:
            self.heights, self.found = support_heights(
                self.supports, texts, self.problems, read_value)

    def name(self, path):
        """For example "Banded 3": the family and the line's place in reading order."""
        return "{} {}".format(self.label, self.lines.index(path) + 1)

    def profile(self, path):
        """The heights along one tendon line, as written on the drawing.
        Returns rows [distance along the line, value in mm or None, kind,
        why it is missing], where kind is "CGS" (an anchor) or "chair"."""
        return self.profile_details(path)[0]

    def profile_details(self, path):
        """The profile rows, and for each row the (number, text) pairs of
        the texts on the drawing its height comes from (two or more that
        disagree when the height is missing for that reason)."""
        hits, length = crossings(path, self.supports)
        start, end = path.points[0], path.points[-1]
        rows, sources = [], []

        # Step 5.4: the anchor at the start.
        pairs = near_cgs(start, self.cgs_texts, self.read_value)
        cgs, why = anchor_cgs(pairs)
        rows.append([0.0, cgs, "CGS", why])
        sources.append(pairs)

        # Step 5.3: a height at every support line it crosses.
        if not hits:
            rows.append([length / 2, None, "chair", "it crosses no support line"])
            sources.append([])
        for along, (x, y), s in hits:
            if along < SAME_POINT or along > length - SAME_POINT:
                continue  # on an anchor: the anchor's CGS is used there
            why = None
            if self.heights[s] is None:
                why = why_no_height(self.found[s])
            rows.append([along, self.heights[s], "chair", why])
            sources.append(self.found[s])

        # The anchor at the end.
        pairs = near_cgs(end, self.cgs_texts, self.read_value)
        cgs, why = anchor_cgs(pairs)
        rows.append([length, cgs, "CGS", why])
        sources.append(pairs)
        return rows, sources


def heights_above_level(rows, base, cgs_add):
    """Turn profile rows into (distance along, height above the level) pairs.
    'base' is the soffit, as a height above the level: one number for the
    whole line, or a list with one number per row (soffits from floors).
    A chair height gets cgs_add; an anchor's CGS is already a CGS."""
    bases = base if isinstance(base, list) else [base] * len(rows)
    return [(along, soffit + value + (cgs_add if kind == "chair" else 0))
            for (along, value, kind, _), soffit in zip(rows, bases)]


def point_at(path, along):
    """The (x, y) point at a distance along a line."""
    pts = path.points if hasattr(path, "points") else path
    walked = 0.0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        piece = distance(a, b)
        if piece > 0 and walked + piece >= along - 1e-9:
            t = (along - walked) / piece
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        walked += piece
    return pts[-1]


def family_tendons(drawing, label, tendon_layer, support_layer, height_layer,
                   cgs_texts, base, cgs_add, read_value=first_number):
    """Step 5 for one whole family (Round 1): every tendon line becomes one
    tendon. Returns the tendons that can be built, and a list of problems.

    cgs_texts: this family's CGS texts, from share_cgs_texts.
    base: the height of the soffit the heights are measured from, relative
    to the level (for example -250 for a slab soffit 250 below the level).
    cgs_add: what to add to a chair height to get the CGS.
    """
    family = Family(drawing, label, tendon_layer, support_layer,
                    height_layer, cgs_texts, read_value)
    problems = list(family.problems)
    tendons = []
    for path in family.lines:
        rows = family.profile(path)
        missing = [row[3] for row in rows if row[1] is None]
        # Step 5.5: skip a tendon with a missing height. Never guess.
        if missing:
            problems.append("{} (starts at {}) skipped: {}.".format(
                family.name(path), place(path.points[0]), "; ".join(missing)))
            continue
        points = [point_at(path, along) + (z,)
                  for along, z in heights_above_level(rows, base, cgs_add)]
        tendons.append(Tendon(family.name(path), points))
    return tendons, problems
