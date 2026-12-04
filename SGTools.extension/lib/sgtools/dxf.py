# -*- coding: utf-8 -*-
"""Read the lines, polylines and texts of a DXF file, with their layers.

Plain Python with no Revit and no extra libraries, so it runs in pyRevit's
IronPython 2.7 and can also be tested outside Revit.

A DXF file is a long list of pairs of lines: a number called the group code,
then a value. The code says what the value is, for example 8 = layer name,
10 = X, 20 = Y, 1 = text. Each drawing object starts with code 0 and its
kind, for example "0 / LINE".
"""

import io
import re

# What the $INSUNITS number in the file's header means.
UNIT_NAMES = {
    0: "no units", 1: "inches", 2: "feet", 4: "millimetres",
    5: "centimetres", 6: "metres",
}
MILLIMETRES = 4
# How many millimetres one drawing unit is, for each $INSUNITS number.
MM_PER_UNIT = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}


class Path(object):
    """A line or polyline: its layer and its corner points in plan."""

    def __init__(self, layer, points):
        self.layer = layer
        self.points = points  # [(x, y), (x, y), ...]


class Text(object):
    """A piece of text: its layer, what it says, and where it is."""

    def __init__(self, layer, value, point):
        self.layer = layer
        self.value = value
        self.point = point  # (x, y)


class Drawing(object):
    """Everything this tool needs from one DXF file."""

    def __init__(self):
        self.units = None  # the $INSUNITS number, or None if not given
        self.paths = []
        self.texts = []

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
        copy.texts = [Text(t.layer, t.value, convert(t.point)) for t in self.texts]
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
    """Every (x, y) in a new-style polyline: each 10 (X) is followed by its 20 (Y)."""
    points = []
    for c, value in data:
        if c == 10:
            x = float(value)
        elif c == 20:
            points.append((x, float(value)))
    return points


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

    old_polyline = None  # an old-style polyline whose vertices are being read
    old_closed = False
    for kind, data in split_objects(pairs, "ENTITIES"):
        layer = first(data, 8, "0")

        if kind == "LINE":
            drawing.paths.append(Path(layer, [point(data, 10, 20), point(data, 11, 21)]))

        elif kind == "LWPOLYLINE":
            # New-style polyline: all its points are in the one object.
            points = all_points(data)
            if int(first(data, 70, "0")) & 1:  # closed: go back to the start
                points.append(points[0])
            drawing.paths.append(Path(layer, points))

        elif kind == "POLYLINE":
            # Old-style polyline: its points follow as VERTEX objects,
            # and a SEQEND object ends it.
            old_polyline = Path(layer, [])
            old_closed = int(first(data, 70, "0")) & 1
        elif kind == "VERTEX" and old_polyline is not None:
            old_polyline.points.append(point(data, 10, 20))
        elif kind == "SEQEND" and old_polyline is not None:
            if old_closed and old_polyline.points:
                old_polyline.points.append(old_polyline.points[0])
            drawing.paths.append(old_polyline)
            old_polyline = None

        elif kind == "TEXT":
            # A text that is not left-aligned is placed by its second point.
            justified = first(data, 72, "0") != "0" or first(data, 73, "0") != "0"
            where = point(data, 11, 21) if justified else point(data, 10, 20)
            drawing.texts.append(Text(layer, first(data, 1, ""), where))

        elif kind == "MTEXT":
            # Long text is split into pieces: code 3 for each full piece,
            # then code 1 for the last one.
            value = "".join(v for c, v in data if c == 3) + first(data, 1, "")
            drawing.texts.append(Text(layer, clean_mtext(value), point(data, 10, 20)))

    return drawing
