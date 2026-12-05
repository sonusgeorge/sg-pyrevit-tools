# -*- coding: utf-8 -*-
"""Read the lines, polylines, arcs, texts and leaders of a DXF file,
with their layers.

Plain Python with no Revit and no extra libraries, so it runs in pyRevit's
IronPython 2.7 and can also be tested outside Revit.

A DXF file is a long list of pairs of lines: a number called the group code,
then a value. The code says what the value is, for example 8 = layer name,
10 = X, 20 = Y, 1 = text. Each drawing object starts with code 0 and its
kind, for example "0 / LINE".
"""

import io
import math
import re

# What the $INSUNITS number in the file's header means.
UNIT_NAMES = {
    0: "no units", 1: "inches", 2: "feet", 4: "millimetres",
    5: "centimetres", 6: "metres",
}
MILLIMETRES = 4
# How many millimetres one drawing unit is, for each $INSUNITS number.
MM_PER_UNIT = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}

# An arc is read as short straight pieces, each turning this much or less.
ARC_STEP = math.radians(2.0)
# A leader that does not name its text belongs to the nearest text, if it
# ends this many text heights or less from where that text is placed.
LEADER_REACH = 5.0
# How wide a letter is, in text heights, and how far apart lines of a
# multi-line text are, in text heights. Only for drawing a ring around a
# text, so a rough size is enough.
LETTER_WIDTH = 0.8
LINE_SPACING = 1.67


class Path(object):
    """A line or polyline: its layer and its corner points in plan."""

    def __init__(self, layer, points):
        self.layer = layer
        self.points = points  # [(x, y), (x, y), ...]


class Text(object):
    """A piece of text: its layer, what it says, and where it is.
    A text with a leader also has 'arrow': the point its arrow points
    at, which is where the text belongs. 'middle' and 'size' say roughly
    where its letters are: a circle of radius 'size' around 'middle'
    holds them."""

    def __init__(self, layer, value, point, handle=None, height=0.0, arrow=None,
                 middle=None, size=0.0):
        self.layer = layer
        self.value = value
        self.point = point  # (x, y)
        self.handle = handle  # the file's own name for the text, or None
        self.height = height  # the height of its letters, in drawing units
        self.arrow = arrow  # (x, y), or None if it has no leader
        self.middle = middle if middle is not None else point
        self.size = size

    def target(self):
        """Where the text belongs: where its leader points, if it has
        one, otherwise where it is written."""
        return self.arrow if self.arrow is not None else self.point


class Leader(object):
    """A leader line (an arrow from a text to what the text is about):
    its points, the arrow tip first, and the handle of its text if the
    file says which text it belongs to."""

    def __init__(self, layer, points, text_handle):
        self.layer = layer
        self.points = points
        self.text_handle = text_handle


class Drawing(object):
    """Everything this tool needs from one DXF file."""

    def __init__(self):
        self.units = None  # the $INSUNITS number, or None if not given
        self.paths = []
        self.texts = []
        self.leaders = []

    def layers(self):
        """Every layer name used by a path or a text, sorted."""
        names = set(p.layer for p in self.paths)
        names.update(t.layer for t in self.texts)
        return sorted(names)

    def converted(self, convert):
        """A copy with every point passed through convert((x, y)) -> (x, y),
        for example to change the units or follow a link's position."""
        copy = Drawing()
        copy.units = self.units
        copy.paths = [Path(p.layer, [convert(q) for q in p.points]) for p in self.paths]
        # How much longer a length becomes, for the text sizes.
        a, b = convert((0.0, 0.0)), convert((1.0, 0.0))
        scale = math.hypot(b[0] - a[0], b[1] - a[1])
        copy.texts = [Text(t.layer, t.value, convert(t.point), t.handle, t.height * scale,
                           None if t.arrow is None else convert(t.arrow),
                           convert(t.middle), t.size * scale)
                      for t in self.texts]
        copy.leaders = [Leader(l.layer, [convert(q) for q in l.points], l.text_handle)
                        for l in self.leaders]
        return copy


def read_pairs(file_path):
    """The file as a list of (code, value) pairs."""
    # errors="replace" so an odd character in a note cannot stop the tool.
    with io.open(file_path, encoding="utf-8", errors="replace") as f:
        lines = [line.strip() for line in f]
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        pairs.append((int(lines[i]), lines[i + 1]))
    return pairs


def split_objects(pairs, section):
    """The objects in one section of the file (for example "ENTITIES"),
    each as its kind and its list of (code, value) pairs."""
    objects = []
    inside = False
    for code, value in pairs:
        if code == 2 and value == section:
            inside = True
        elif not inside:
            continue
        elif code == 0 and value == "ENDSEC":
            break
        elif code == 0:
            objects.append((value, []))
        elif objects:
            objects[-1][1].append((code, value))
    return objects


def first(data, code, default=None):
    """The value of the first pair with this code."""
    for c, value in data:
        if c == code:
            return value
    return default


def point(data, x_code, y_code):
    return (float(first(data, x_code)), float(first(data, y_code)))


def all_points(data):
    """Every (x, y) in an object: each 10 (X) is followed by its 20 (Y)."""
    points = []
    for c, value in data:
        if c == 10:
            x = float(value)
        elif c == 20:
            points.append((x, float(value)))
    return points


def text_box(insert, lines, height, angle, fx, fy):
    """Roughly where the middle of a written text is, and the radius of a
    circle around it that holds its letters. insert: the point the text
    is placed by. fx: where that point is along the text (0 at its start,
    0.5 in its middle, 1 at its end); fy: where it is up the text (0 at
    its bottom, 1 at its top). angle: the text's direction, in radians."""
    width = LETTER_WIDTH * height * max([len(line) for line in lines] + [1])
    tall = height * (1 + LINE_SPACING * (len(lines) - 1))
    along, up = (0.5 - fx) * width, (0.5 - fy) * tall
    c, s = math.cos(angle), math.sin(angle)
    middle = (insert[0] + c * along - s * up, insert[1] + s * along + c * up)
    return middle, 0.5 * math.hypot(width, tall) + 0.3 * height


def ocs(data, points):
    """Points written in the object's own plane, as plan points. An arc or
    polyline copied with AutoCAD's Mirror command is often written
    upside down (its plane faces down, code 230 is -1): its X is reversed."""
    if float(first(data, 230, "1")) < 0:
        return [(-x, y) for x, y in points]
    return points


def arc_points(center, radius, start, sweep):
    """Points along an arc as short straight pieces: from angle `start`,
    turning `sweep` (radians, counterclockwise when positive)."""
    steps = max(1, int(math.ceil(abs(sweep) / ARC_STEP)))
    points = []
    for k in range(steps + 1):
        angle = start + sweep * float(k) / steps
        points.append((center[0] + radius * math.cos(angle),
                       center[1] + radius * math.sin(angle)))
    return points


def bulge_points(a, b, bulge):
    """The points of one polyline piece from a to b. A bulge of 0 is a
    straight piece. Otherwise the piece is an arc: the bulge is tan of a
    quarter of the arc's angle, positive when the arc turns counterclockwise."""
    half = math.hypot(b[0] - a[0], b[1] - a[1]) / 2.0
    if abs(bulge) < 1e-9 or half == 0:
        return [a, b]
    sweep = 4 * math.atan(bulge)
    # The centre is on the line square to a-b through its middle.
    left = (-(b[1] - a[1]) / (2 * half), (b[0] - a[0]) / (2 * half))
    off = half / math.tan(sweep / 2)
    center = ((a[0] + b[0]) / 2.0 + left[0] * off, (a[1] + b[1]) / 2.0 + left[1] * off)
    radius = math.hypot(a[0] - center[0], a[1] - center[1])
    start = math.atan2(a[1] - center[1], a[0] - center[0])
    points = arc_points(center, radius, start, sweep)
    points[0], points[-1] = a, b  # end exactly on the polyline's corners
    return points


def polyline_points(corners, closed):
    """The points of a polyline from its corners [(x, y, bulge), ...].
    Each corner's bulge is for the piece from it to the next corner."""
    if closed and corners:
        corners = corners + [corners[0]]  # the last bulge is for the closing piece
    if len(corners) == 1:
        return [(corners[0][0], corners[0][1])]
    points = []
    for i in range(len(corners) - 1):
        piece = bulge_points(tuple(corners[i][:2]), tuple(corners[i + 1][:2]), corners[i][2])
        points += piece if not points else piece[1:]
    return points


def lw_corners(data):
    """The corners of a new-style polyline as [x, y, bulge]: each 10 (X)
    is followed by its 20 (Y), then maybe a 42 (the bulge)."""
    corners = []
    for c, value in data:
        if c == 10:
            x = float(value)
        elif c == 20:
            corners.append([x, float(value), 0.0])
        elif c == 42 and corners:
            corners[-1][2] = float(value)
    return corners


def multileader_texts(layer, data):
    """The texts of a multileader, one for each of its leader lines, each
    with the arrow tip of its line. A multileader keeps its parts between
    markers: CONTEXT_DATA{ ... }, inside it LEADER{ ... }, and inside that
    LEADER_LINE{ ... }, whose first point is the arrow tip."""
    value = location = height = None
    direction = (1.0, 0.0)
    arrows = []
    part = []  # the markers we are inside, outermost first
    line = None  # the points of the leader line being read
    for c, v in data:
        if c in (300, 302, 304) and v in ("CONTEXT_DATA{", "LEADER{", "LEADER_LINE{"):
            part.append(v)
            if v == "LEADER_LINE{":
                line = []
            continue
        if c in (301, 303, 305) and v == "}":
            if part and part[-1] == "LEADER_LINE{" and line:
                arrows.append(line[0])
            if part:
                part.pop()
            if not part:
                break  # the context data is over
            continue
        if not part:
            continue
        where = part[-1]
        if where == "CONTEXT_DATA{":
            if c == 304:
                value = v
            elif c == 41:
                height = float(v)
            elif c == 12:
                x = float(v)
            elif c == 22:
                location = (x, float(v))
            elif c == 13:
                dx = float(v)
            elif c == 23:
                direction = (dx, float(v))
        elif where == "LEADER_LINE{":
            if c == 10:
                x = float(v)
            elif c == 20:
                line.append((x, float(v)))
    if value is None or location is None:
        return []  # no text: for example a multileader with a block
    lines = [clean_mtext(line) for line in value.split("\\P")]
    height = height or 0.0
    # The text hangs down from its location (its top left corner).
    middle, size = text_box(location, lines, height,
                            math.atan2(direction[1], direction[0]), 0.0, 1.0)
    return [Text(layer, " ".join(lines), location, height=height, arrow=arrow,
                 middle=middle, size=size)
            for arrow in (arrows or [None])]


def join_leaders(drawing):
    """Give each text the arrow tip of its leader. A leader that names its
    text (AutoCAD's QLEADER does this) goes to that text. Otherwise it
    goes to the nearest text, if it ends near it (LEADER_REACH)."""
    by_handle = dict((t.handle, t) for t in drawing.texts if t.handle)
    for leader in drawing.leaders:
        if len(leader.points) < 2:
            continue
        text = by_handle.get(leader.text_handle)
        if text is None:
            tail = leader.points[-1]
            near = [(math.hypot(t.point[0] - tail[0], t.point[1] - tail[1]), i)
                    for i, t in enumerate(drawing.texts) if t.arrow is None]
            if near:
                gap, i = min(near)
                if gap <= LEADER_REACH * max(drawing.texts[i].height, 1e-9):
                    text = drawing.texts[i]
        if text is not None and text.arrow is None:
            text.arrow = leader.points[0]


def clean_mtext(value):
    """Remove the formatting codes from multi-line text, for example
    "{\\fArial|b0;75}" becomes "75" and "\\P" (new line) becomes a space."""
    value = value.replace("\\P", " ")
    value = re.sub(r"\\[A-Za-z][^;\\{}]*;", "", value)
    return value.replace("{", "").replace("}", "")


def read(file_path):
    """Read a DXF file into a Drawing."""
    pairs = read_pairs(file_path)
    drawing = Drawing()

    # The units: in the header, "9 / $INSUNITS" is followed by "70 / number".
    for i, (code, value) in enumerate(pairs):
        if code == 9 and value == "$INSUNITS":
            drawing.units = int(pairs[i + 1][1])
            break

    old_polyline = None  # an old-style polyline whose corners are being read
    for kind, data in split_objects(pairs, "ENTITIES"):
        layer = first(data, 8, "0")

        if kind == "LINE":
            drawing.paths.append(Path(layer, [point(data, 10, 20), point(data, 11, 21)]))

        elif kind == "LWPOLYLINE":
            # New-style polyline: all its corners are in the one object.
            closed = int(first(data, 70, "0")) & 1
            points = polyline_points(lw_corners(data), closed)
            drawing.paths.append(Path(layer, ocs(data, points)))

        elif kind == "ARC":
            # Turns counterclockwise from the start angle to the end angle.
            start = math.radians(float(first(data, 50, "0")))
            end = math.radians(float(first(data, 51, "360")))
            sweep = (end - start) % (2 * math.pi) or 2 * math.pi
            points = arc_points(point(data, 10, 20), float(first(data, 40)), start, sweep)
            drawing.paths.append(Path(layer, ocs(data, points)))

        elif kind == "POLYLINE":
            # Old-style polyline: its corners follow as VERTEX objects,
            # and a SEQEND object ends it. Flag 8 is a 3D polyline, whose
            # points are already plan points.
            flags = int(first(data, 70, "0"))
            old_polyline = (layer, data, flags & 1, flags & 8, [])
        elif kind == "VERTEX" and old_polyline is not None:
            x, y = point(data, 10, 20)
            old_polyline[4].append([x, y, float(first(data, 42, "0"))])
        elif kind == "SEQEND" and old_polyline is not None:
            layer_, owner, closed, is_3d, corners = old_polyline
            if corners:
                points = polyline_points(corners, closed)
                drawing.paths.append(Path(layer_, points if is_3d else ocs(owner, points)))
            old_polyline = None

        elif kind == "TEXT":
            # A text that is not left-aligned is placed by its second point.
            # 72 says how it is aligned along (0 left, 1 centre, 2 right,
            # 3 and 5 stretched between its points, 4 middle), 73 up (0 on
            # its base line, 1 bottom, 2 middle, 3 top). 50 is its angle.
            value, height = first(data, 1, ""), float(first(data, 40, "0"))
            across, up = int(first(data, 72, "0")), int(first(data, 73, "0"))
            justified = across != 0 or up != 0
            where = point(data, 11, 21) if justified else point(data, 10, 20)
            angle = math.radians(float(first(data, 50, "0")))
            if across in (3, 5):
                a, b = point(data, 10, 20), point(data, 11, 21)
                middle, size = text_box(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), [value],
                                        height, math.atan2(b[1] - a[1], b[0] - a[0]), 0.5, 0.0)
            else:
                fx = {1: 0.5, 2: 1.0, 4: 0.5}.get(across, 0.0)
                fy = 0.5 if across == 4 else {2: 0.5, 3: 1.0}.get(up, 0.0)
                middle, size = text_box(where, [value], height, angle, fx, fy)
            where, middle = ocs(data, [where, middle])
            drawing.texts.append(Text(layer, value, where, first(data, 5), height,
                                      middle=middle, size=size))

        elif kind == "MTEXT":
            # Long text is split into pieces: code 3 for each full piece,
            # then code 1 for the last one. "\\P" starts a new line.
            raw = "".join(v for c, v in data if c == 3) + first(data, 1, "")
            lines = [clean_mtext(line) for line in raw.split("\\P")]
            height = float(first(data, 40, "0"))
            # 71 says which point of the text it is placed by: 1 top left,
            # 2 top centre ... 9 bottom right. 11/21 is its direction; if
            # not given, 50 is its angle in degrees.
            place_by = min(max(int(first(data, 71, "1")), 1), 9)
            fx = [0.0, 0.5, 1.0][(place_by - 1) % 3]
            fy = [1.0, 0.5, 0.0][(place_by - 1) // 3]
            if first(data, 11) is not None:
                angle = math.atan2(float(first(data, 21, "0")), float(first(data, 11)))
            else:
                angle = math.radians(float(first(data, 50, "0")))
            where = point(data, 10, 20)
            middle, size = text_box(where, lines, height, angle, fx, fy)
            drawing.texts.append(Text(layer, " ".join(lines), where, first(data, 5), height,
                                      middle=middle, size=size))

        elif kind in ("MULTILEADER", "MLEADER"):
            drawing.texts += multileader_texts(layer, data)

        elif kind == "LEADER":
            # Its points: the arrow tip first. Code 340 names its text.
            drawing.leaders.append(Leader(layer, all_points(data), first(data, 340)))

    join_leaders(drawing)
    return drawing
