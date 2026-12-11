# -*- coding: utf-8 -*-
"""The Revit side of PT Tendons: the linked CAD, units, solids, anchors,
and each bundle's saved settings.

Each bundle is one Generic Model DirectShape holding all its tendons.
Its settings (line, heights, count, spread, anchors...) are saved on it
as text (JSON) in Revit's extensible storage, so the tool can open it
again for editing and rebuild it without the drawing.
"""

import json
import math
import os
import re

import clr
import System
from System import Guid, Int64
from System.Collections.Generic import List

from pyrevit import DB
from Autodesk.Revit.DB.ExtensibleStorage import (
    AccessLevel, Entity, Schema, SchemaBuilder)
from Autodesk.Revit.DB.Structure import StructuralType

from sgtools import bundles, jsontext, tendons

MM = 304.8  # millimetres in one foot: Revit works in feet inside

# The extensible storage "schema": a named slot on an element. Never
# change this number, or bundles made before would no longer be found.
SCHEMA_GUID = Guid("5d6b2f7e-4c1a-4f0e-9a51-8b3e2c7d9a10")

# Drawing units the tool knows: millimetres per drawing unit.
KNOWN_UNITS = [(25.4, "inches"), (304.8, "feet"), (1.0, "millimetres"),
               (10.0, "centimetres"), (1000.0, "metres")]


# ---------------------------------------------------------------- units

IMPERIAL_UNITS = ["FeetFractionalInches", "FractionalInches", "Feet", "Inches"]


def show(doc, mm):
    """A length in mm, written in the project's units (e.g. 0' - 3 1/4").
    If the project's rounding would change it (0.6" strand shows as
    19/32"), it is written in decimals instead: 0.6" or 15.24 mm."""
    units_ = doc.GetUnits()
    text = DB.UnitFormatUtils.Format(units_, DB.SpecTypeId.Length, mm / MM, False)
    back = read(doc, text)
    if back is not None and abs(back - mm) < 0.005:
        return text
    project = units_.GetFormatOptions(DB.SpecTypeId.Length).GetUnitTypeId()
    imperial = any(project == getattr(DB.UnitTypeId, name) for name in IMPERIAL_UNITS)
    options = DB.FormatOptions(DB.UnitTypeId.Inches if imperial else project)
    options.Accuracy = 0.001 if imperial else 0.01
    if imperial:
        options.SetSymbolTypeId(DB.SymbolTypeId.InchDoubleQuote)
    elif project == DB.UnitTypeId.Millimeters:
        options.SetSymbolTypeId(DB.SymbolTypeId.Mm)
    value_options = DB.FormatValueOptions()
    value_options.SetFormatOptions(options)
    text = DB.UnitFormatUtils.Format(units_, DB.SpecTypeId.Length, mm / MM, False, value_options)
    # 0.600" -> 0.6", 76.20 mm -> 76.2 mm
    return re.sub(r"(\.\d*?)0+(?=\D|$)", r"\1", text).replace('."', '"').replace(". ", " ")


def read(doc, text):
    """A length typed in the project's units, in mm (None if unreadable).
    Revit reads it, so 3", 5'-0" and 3 1/4" all work."""
    ok, feet = DB.UnitFormatUtils.TryParse(
        doc.GetUnits(), DB.SpecTypeId.Length, text)
    return feet * MM if ok else None


def element_id(number):
    """An ElementId from a saved number (Int64, see AGENTS.md lessons)."""
    return DB.ElementId(Int64(number))


# ---------------------------------------------------------------- the link

def cad_links(doc):
    return [i for i in DB.FilteredElementCollector(doc).OfClass(DB.ImportInstance)
            if i.IsLinked]


def link_file(doc, link):
    """The file a CAD link points to, or None."""
    try:
        ref = DB.ExternalFileUtils.GetExternalFileReference(doc, link.GetTypeId())
        return DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(ref.GetAbsolutePath())
    except Exception:
        return None


def dxf_beside(path):
    """The DXF to read for a linked file: the file itself if it is a DXF,
    or a DXF with the same name in the same folder. None if there is none."""
    if not path:
        return None
    if path.lower().endswith(".dxf") and os.path.exists(path):
        return path
    same_name = os.path.splitext(path)[0] + ".dxf"
    return same_name if os.path.exists(same_name) else None


def link_points(link, layers):
    """Every corner point (in mm, in the link's own coordinates) of the
    link's lines on these layers."""
    points = []
    for item in link.get_Geometry(DB.Options()):
        if not isinstance(item, DB.GeometryInstance):
            continue
        for obj in item.GetSymbolGeometry():
            style = obj.GraphicsStyleId
            gs = link.Document.GetElement(style) if style else None
            if gs is None or gs.GraphicsStyleCategory is None:
                continue
            if gs.GraphicsStyleCategory.Name not in layers:
                continue
            if isinstance(obj, DB.PolyLine):
                pts = obj.GetCoordinates()
            elif isinstance(obj, DB.Curve) and obj.IsBound:
                # Points along it, not only its ends: the middle of an arc
                # can stick out further than its ends, as in the DXF.
                pts = obj.Tessellate()
            else:
                continue
            points += [(p.X * MM, p.Y * MM) for p in pts]
    return points


def drawing_to_model(link, drawing, layers):
    """Work out how the drawing's coordinates sit in the model, by
    comparing the link's lines with the same lines in the DXF.
    Returns (convert, units name): convert((x, y)) gives the model
    point in mm. Returns (None, reason) if they cannot be matched."""
    in_link = link_points(link, layers)
    in_dxf = [q for p in drawing.paths if p.layer in layers for q in p.points]
    if not in_link or not in_dxf:
        return None, "the chosen tendon layers have no lines in the link"

    def size(points):
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

    lx, ly, lw, lh = size(in_link)
    dx, dy, dw, dh = size(in_dxf)
    span_dxf = max(dw, dh)
    if span_dxf == 0:
        return None, "the tendon lines have no size"
    scale = max(lw, lh) / span_dxf
    name = "drawing units of {:.4g} mm".format(scale)
    for known, known_name in KNOWN_UNITS:
        if abs(scale / known - 1) < 0.005:
            scale, name = known, known_name
            break
    # Where the drawing's origin sits in the link (usually at 0, 0).
    ox, oy = lx - dx * scale, ly - dy * scale
    transform = link.GetTotalTransform()

    def convert(point):
        p = transform.OfPoint(DB.XYZ((point[0] * scale + ox) / MM,
                                     (point[1] * scale + oy) / MM, 0))
        return (p.X * MM, p.Y * MM)
    return convert, name


# ---------------------------------------------------------------- highlight

TEAL = DB.Color(15, 118, 110)  # the SG Tools teal: picked lines
ORANGE = DB.Color(234, 88, 12)  # the point shown, and the texts it comes from
PLAN_VIEWS = [DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan,
              DB.ViewType.EngineeringPlan, DB.ViewType.AreaPlan]
SHOW_WIDTH = 8000.0  # mm: a point is shown with this much of the plan around it
SHOW_MARGIN = 1500.0  # mm: space kept around the point and its texts
FREE_PART = 150  # pixels: a part of the view narrower than this is not used


def pen(color, weight):
    """How the highlight lines are drawn: a colour and a pen weight (1 is
    the thinnest, 16 the heaviest)."""
    settings = DB.OverrideGraphicSettings()
    settings.SetProjectionLineColor(color)
    settings.SetProjectionLineWeight(weight)
    return settings


class Highlight(object):
    """Draws over the linked drawing in the active plan view: the picked
    tendon lines in heavy teal, and the point chosen in the heights table
    (with the texts its height comes from) in orange. Revit cannot
    highlight one line of a linked CAD file (only the whole link), so the
    tool draws its own detail lines.

    They are made inside a transaction group, and close() rolls the group
    back: nothing stays in the model and nothing goes in the undo list.
    close() also puts the view's zoom back. In other views it does nothing."""

    def __init__(self, doc, uidoc):
        self.doc = doc
        self.uidoc = uidoc
        self.view = doc.ActiveView
        self.shown = {}  # line key -> the ids of its detail lines
        self.marks = []  # the ids of the orange detail lines
        self.zoom = None  # the view's zoom before the tool moved it
        level = getattr(self.view, "GenLevel", None)
        self.group = None
        if self.view.ViewType in PLAN_VIEWS and level is not None:
            self.z = level.ProjectElevation  # detail lines lie in the view's plane
            self.group = DB.TransactionGroup(doc, "PT Tendons: highlight")
            self.group.Start()

    def show(self, lines):
        """Show exactly these lines in teal: {key: [(x, y), ...] in mm}. A
        line already shown stays; a shown line not given is taken away."""
        if self.group is None:
            return
        gone = [key for key in self.shown if key not in lines]
        new = [(key, points) for key, points in lines.items() if key not in self.shown]
        if not gone and not new:
            return

        def work():
            for key in gone:
                self.delete(self.shown.pop(key))
            settings = pen(TEAL, 10)
            for key, points in new:
                self.shown[key] = [self.draw(DB.Line.CreateBound(a, b), settings)
                                   for a, b in self.pieces(points)]
        self.change(work)

    def mark(self, points, texts, covered=None):
        """Show points (x, y) in mm with an orange ring and cross, and ring
        each text: (middle x, middle y, radius) in mm. The view first pans
        and zooms so all of them show in the part of the view the window
        does not cover. covered: the window's (left, top, right, bottom)
        on the screen, in pixels. With no points and no texts, it only
        takes the old marks away."""
        if self.group is None or not (points or texts or self.marks):
            return
        places = list(points) + [(x, y) for x, y, _ in texts]
        width = self.look_at(places, covered) if places else None
        size = (width or SHOW_WIDTH) * 0.015  # the ring: about 1.5% of what shows

        def work():
            self.delete(self.marks)
            self.marks = []
            heavy, light = pen(ORANGE, 9), pen(ORANGE, 5)
            for x, y in points:
                self.marks += self.ring(x, y, size, heavy)
                for dx, dy in ((1, 1), (1, -1)):  # a cross in the ring
                    a = DB.XYZ((x - dx * size) / MM, (y - dy * size) / MM, self.z)
                    b = DB.XYZ((x + dx * size) / MM, (y + dy * size) / MM, self.z)
                    self.marks.append(self.draw(DB.Line.CreateBound(a, b), heavy))
            for x, y, radius in texts:
                self.marks += self.ring(x, y, max(radius, size * 0.5), light)
        self.change(work)

    def work_plane(self):
        """Give the view a work plane at its level if it has none: Revit
        needs one to let the user click a point in the view. Taken away
        again by close(), with everything else. If Revit refuses, the
        highlight stays as it is (clicking a point will not work)."""
        if self.group is None or self.view.SketchPlane is not None:
            return
        transaction = DB.Transaction(self.doc, "PT Tendons: work plane")
        transaction.Start()
        try:
            plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, self.z))
            self.view.SketchPlane = DB.SketchPlane.Create(self.doc, plane)
            transaction.Commit()
        except Exception:
            if transaction.GetStatus() == DB.TransactionStatus.Started:
                transaction.RollBack()

    # ------------------------------------------------ drawing

    def change(self, work):
        """Run work() in its own transaction, inside the group. The
        highlight is only a help: if Revit refuses it, take it all away
        and go on without it."""
        transaction = DB.Transaction(self.doc, "PT Tendons: highlight")
        transaction.Start()
        try:
            work()
            transaction.Commit()
        except Exception:
            if transaction.GetStatus() == DB.TransactionStatus.Started:
                transaction.RollBack()
            self.close()
            return
        self.uidoc.RefreshActiveView()  # draw them now, not when Revit is idle

    def draw(self, curve, settings):
        line = self.doc.Create.NewDetailCurve(self.view, curve)
        self.view.SetElementOverrides(line.Id, settings)
        return line.Id

    def delete(self, ids):
        if ids:
            self.doc.Delete(List[DB.ElementId](ids))

    def ring(self, x, y, radius, settings):
        """A circle (as two half circles) around (x, y), in mm."""
        middle = DB.XYZ(x / MM, y / MM, self.z)
        return [self.draw(DB.Arc.Create(middle, radius / MM, start, start + math.pi,
                                        DB.XYZ.BasisX, DB.XYZ.BasisY), settings)
                for start in (0.0, math.pi)]

    def pieces(self, points):
        """The straight pieces between the points, in feet, leaving out
        points less than 1 mm apart (too short for a Revit line)."""
        kept = []
        for x, y in points:
            p = DB.XYZ(x / MM, y / MM, self.z)
            if not kept or p.DistanceTo(kept[-1]) > 1.0 / MM:
                kept.append(p)
        return list(zip(kept, kept[1:]))

    # ------------------------------------------------ the view

    def ui_view(self):
        for ui_view in self.uidoc.GetOpenUIViews():
            if ui_view.ViewId == self.view.Id:
                return ui_view
        return None

    def look_at(self, places, covered):
        """Pan and zoom the view so these (x, y) points in mm show in the
        biggest part of the view the window does not cover, with at least
        SHOW_WIDTH of the plan across it. Returns the width shown there,
        in mm (None if the view could not be moved)."""
        ui_view = self.ui_view()
        if ui_view is None:
            return None
        if self.zoom is None:
            self.zoom = list(ui_view.GetZoomCorners())  # to put back in close()
        box = ui_view.GetWindowRectangle()  # the view on the screen, in pixels
        left, top, right, bottom = [float(v) for v in (box.Left, box.Top, box.Right, box.Bottom)]

        # The part of the view to use: beside, above or below the window.
        free = (left, top, right, bottom)
        if covered:
            cl, ct, cr, cb = covered
            parts = [(left, top, min(cl, right), bottom), (max(cr, left), top, right, bottom),
                     (left, top, right, min(ct, bottom)), (left, max(cb, top), right, bottom)]
            parts = [p for p in parts if p[2] - p[0] >= FREE_PART and p[3] - p[1] >= FREE_PART]
            if parts:
                free = max(parts, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]))

        # The points in the view's own directions (across and up), in feet.
        across, up = self.view.RightDirection, self.view.UpDirection
        xyz = [DB.XYZ(x / MM, y / MM, 0) for x, y in places]
        us = [p.DotProduct(across) for p in xyz]
        vs = [p.DotProduct(up) for p in xyz]
        margin = SHOW_MARGIN / MM
        need_u = max(max(us) - min(us) + 2 * margin, SHOW_WIDTH / MM)
        need_v = max(vs) - min(vs) + 2 * margin
        pixels = min((free[2] - free[0]) / need_u, (free[3] - free[1]) / need_v)  # per foot

        # Put the middle of the points at the middle of the free part.
        mid_u, mid_v = (max(us) + min(us)) / 2.0, (max(vs) + min(vs)) / 2.0
        view_u = mid_u - ((free[0] + free[2]) / 2.0 - (left + right) / 2.0) / pixels
        view_v = mid_v + ((free[1] + free[3]) / 2.0 - (top + bottom) / 2.0) / pixels
        half_u, half_v = (right - left) / 2.0 / pixels, (bottom - top) / 2.0 / pixels

        def corner(u, v):
            return across * u + up * v + DB.XYZ(0, 0, self.z)
        ui_view.ZoomAndCenterRectangle(corner(view_u - half_u, view_v - half_v),
                                       corner(view_u + half_u, view_v + half_v))
        return (free[2] - free[0]) / pixels * MM

    def close(self):
        """Take every highlight away again, and put the zoom back."""
        if self.group is not None and self.group.HasStarted():
            self.group.RollBack()
        self.group = None
        self.shown = {}
        self.marks = []
        if self.zoom is not None:
            ui_view = self.ui_view()
            if ui_view is not None:
                ui_view.ZoomAndCenterRectangle(self.zoom[0], self.zoom[1])
            self.zoom = None


# ---------------------------------------------------------------- solids

# How many flat sides each round tendon gets, and when the tube needs
# another ring of points along the tendon.
SIDES = 12
TURN = math.radians(1.0)  # where the curve has turned this much
STEP = 50.0               # mm: the curve is looked at this often
MAX_GAP = 500.0           # mm: never more than this between two rings
MIN_GAP = 1.0             # mm: points closer than this make faces too small


def tube_path(points):
    """Points (in feet) along a smooth curve through the given points
    (in mm), for the rings of the tube: every given point (where the tool
    knows the tendon's height), a point wherever the curve has turned
    TURN since the last one, and at least one every MAX_GAP.

    Why MAX_GAP: with only the TURN rule, a long tendon with a gentle
    drape turned less than 1 degree anywhere, so it came out flat
    (a drawing linked in feet instead of inches, found 2026-12-06)."""
    xyz = List[DB.XYZ]()
    for x, y, z in points:
        xyz.Add(DB.XYZ(x / MM, y / MM, z / MM))
    spline = DB.HermiteSpline.Create(xyz, False)

    # Look at the curve every STEP, piece by piece between the given
    # points. Revit's Parameters say where each given point lies on the
    # curve. Each look is (point, True if it is a given point).
    params = list(spline.Parameters)
    looks = [(spline.Evaluate(params[0], False), True)]
    for a, b in zip(params, params[1:]):
        steps = max(1, int(math.ceil((b - a) * MM / STEP)))
        for i in range(1, steps + 1):
            looks.append((spline.Evaluate(a + (b - a) * i / steps, False), i == steps))

    # Keep the looks that need a ring.
    kept = [looks[0][0]]
    for i in range(1, len(looks) - 1):
        point, given = looks[i]
        following = looks[i + 1][0]
        if point.DistanceTo(kept[-1]) * MM < MIN_GAP:
            continue
        before = point - kept[-1]
        after = following - point
        turned = after.GetLength() > 1e-9 and before.AngleTo(after) > TURN
        too_far = following.DistanceTo(kept[-1]) * MM > MAX_GAP
        if given or turned or too_far:
            kept.append(point)
    # The far end, in place of a kept point too close to it.
    if len(kept) > 1 and looks[-1][0].DistanceTo(kept[-1]) * MM < MIN_GAP:
        kept.pop()
    kept.append(looks[-1][0])
    return kept


def make_solid(points, radius):
    """A round tendon along a smooth curve through the points, as a tube
    of flat faces. points: [(x, y, z), ...] in mm, in the model's
    coordinates. Returns a list of geometry for a DirectShape.

    Why flat faces: Revit's Hidden Line style could not draw a smooth
    swept tube where the tendon bends in plan, and left it invisible
    (found 2026-12-04). A tube of flat faces draws in every style."""
    path = tube_path(points)
    r = radius / MM

    # A ring of SIDES points around each path point, square to the path.
    rings = []
    for i, p in enumerate(path):
        along = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).Normalize()
        side = along.CrossProduct(DB.XYZ.BasisZ)
        if side.GetLength() < 1e-9:  # a vertical piece
            side = along.CrossProduct(DB.XYZ.BasisX)
        side = side.Normalize()
        up = side.CrossProduct(along).Normalize()
        rings.append([p + (side * math.cos(2 * math.pi * k / SIDES)
                           + up * math.sin(2 * math.pi * k / SIDES)) * r
                      for k in range(SIDES)])

    # Join the rings with triangles, and close both ends.
    builder = DB.TessellatedShapeBuilder()
    builder.OpenConnectedFaceSet(True)

    def face(corners):
        builder.AddFace(DB.TessellatedFace(List[DB.XYZ](corners),
                                           DB.ElementId.InvalidElementId))
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        for k in range(SIDES):
            k2 = (k + 1) % SIDES
            face([a[k], b[k], b[k2]])
            face([a[k], b[k2], a[k2]])
    face(list(reversed(rings[0])))
    face(rings[-1])
    builder.CloseConnectedFaceSet()
    # A solid if possible; if Revit cannot close it, a mesh that still shows.
    builder.Target = DB.TessellatedShapeBuilderTarget.AnyGeometry
    builder.Fallback = DB.TessellatedShapeBuilderFallback.Mesh
    builder.Build()
    return list(builder.GetBuildResult().GetGeometricalObjects())


# ---------------------------------------------------------------- anchors

def anchor_types(doc):
    """Family types that can be placed as anchors (placed by a point on a
    level, like a Generic Model), as {"Family : Type": type}."""
    found = {}
    for symbol in DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol):
        family = symbol.Family
        if family.FamilyPlacementType != DB.FamilyPlacementType.OneLevelBased:
            continue
        label = "{} : {}".format(family.Name, DB.Element.Name.GetValue(symbol))
        found[label] = symbol
    return found


def place_anchor(doc, symbol, level, point, direction):
    """Place an anchor with its origin on a tendon end (x, y, z in mm) and
    its +X turned to point along `direction` (in plan, out of the slab)."""
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
    location = DB.XYZ(point[0] / MM, point[1] / MM, point[2] / MM)
    anchor = doc.Create.NewFamilyInstance(
        location, symbol, level, StructuralType.NonStructural)
    angle = math.atan2(direction[1], direction[0])
    if abs(angle) > 1e-9:
        axis = DB.Line.CreateBound(location, location + DB.XYZ.BasisZ)
        DB.ElementTransformUtils.RotateElement(doc, anchor.Id, axis, angle)
    return anchor


# ---------------------------------------------------------------- saved settings

def schema():
    found = Schema.Lookup(SCHEMA_GUID)
    if found:
        return found
    builder = SchemaBuilder(SCHEMA_GUID)
    builder.SetSchemaName("SGToolsPTBundle")
    builder.SetReadAccessLevel(AccessLevel.Public)
    builder.SetWriteAccessLevel(AccessLevel.Public)
    builder.AddSimpleField("Data", clr.GetClrType(System.String))
    return builder.Finish()


def saved_data(element):
    """A bundle's saved settings as a dict, or None if it is not a bundle."""
    if not isinstance(element, DB.DirectShape):
        return None
    entity = element.GetEntity(schema())
    if not entity.IsValid():
        return None
    return json.loads(entity.Get[System.String]("Data"))


def save_data(element, data):
    entity = Entity(schema())
    entity.Set[System.String]("Data", jsontext.dumps(data))
    element.SetEntity(entity)


def all_bundles(doc):
    """Every bundle in the model, as [(DirectShape, settings)]."""
    found = []
    for shape in DB.FilteredElementCollector(doc).OfClass(DB.DirectShape):
        data = saved_data(shape)
        if data:
            found.append((shape, data))
    return found


def line_key(line):
    """The same line gives the same key, whichever end it starts at."""
    ends = sorted([(round(line[0][0]), round(line[0][1])),
                   (round(line[-1][0]), round(line[-1][1]))])
    return "{},{};{},{}".format(ends[0][0], ends[0][1], ends[1][0], ends[1][1])


def same_line(a, b):
    """True when two lines have the same points, to the nearest mm."""
    return len(a) == len(b) and all(abs(p[0] - q[0]) < 1 and abs(p[1] - q[1]) < 1
                                    for p, q in zip(a, b))


# ---------------------------------------------------------------- bundles

def delete_bundle(doc, shape, data):
    """Delete a bundle and its anchors."""
    for number in data.get("anchors", []):
        anchor = doc.GetElement(element_id(number))
        if anchor is not None:
            doc.Delete(anchor.Id)
    doc.Delete(shape.Id)


# ---------------------------------------------------------------- soffits

RAY_START = 100.0   # mm above the level where the ray down starts
RAY_REACH = 2000.0  # mm below the level: a floor further down is not this slab
END_INSET = 25.0    # mm: at a line's ends the ray moves this far inward,
                    # so it does not slip past the slab edge


class SoffitFinder(object):
    """Finds the soffit (underside) of the floor straight below a point,
    in this model or in a linked Revit model. Revit's ray tool
    (ReferenceIntersector) works in a 3D view, so the finder makes a plain
    one, where nothing is hidden. Must run inside a transaction; call
    close() before it ends, to delete the view again."""

    def __init__(self, doc):
        self.doc = doc
        kind = [t for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
                if t.ViewFamily == DB.ViewFamily.ThreeDimensional][0]
        self.view = DB.View3D.CreateIsometric(doc, kind.Id)
        doc.Regenerate()  # the new view must be ready before the ray uses it
        self.ray = DB.ReferenceIntersector(
            DB.ElementCategoryFilter(DB.BuiltInCategory.OST_Floors),
            DB.FindReferenceTarget.Face, self.view)
        self.ray.FindReferencesInRevitLinks = True

    def soffit(self, x, y, level_mm):
        """The height (mm, measured like level_mm) of the underside of the
        first floor below (x, y), or None if no floor is within reach."""
        start = DB.XYZ(x / MM, y / MM, (level_mm + RAY_START) / MM)
        hits = sorted(self.ray.Find(start, DB.XYZ(0, 0, -1)), key=lambda h: h.Proximity)
        first = lowest = None
        for hit in hits:
            depth = hit.Proximity * MM  # how far below the start
            if depth > RAY_START + RAY_REACH:
                break
            ref = hit.GetReference()
            # Which floor: (element, -1) here, or (link, floor) in a link.
            floor = (ref.ElementId.Value, ref.LinkedElementId.Value)
            if first is None:
                first = floor
            elif floor != first:
                break  # the next floor down is not this slab
            lowest = depth  # the ray meets the top face, then the underside
        return None if lowest is None else level_mm + RAY_START - lowest

    def close(self):
        self.doc.Delete(self.view.Id)


def floor_bases(finder, data, level_mm):
    """The floor soffit under each height point, as a height above the
    level (lowered by the beam depth for beam tendons). A point with no
    floor below keeps the fixed soffit from the setup.
    Returns (one base per height point, problems)."""
    bases, problems = [], []
    length = bundles.line_length(data["line"])
    for number, row in enumerate(data["rows"], 1):
        along = min(max(row[0], END_INSET), length - END_INSET)
        (x, y), _ = bundles.place_on_line(data["line"], along)
        found = finder.soffit(x, y, level_mm)
        if found is None:
            bases.append(data["base"])
            problems.append("{}, point {}: no floor below it, so the fixed "
                            "soffit from the setup was used.".format(data["name"], number))
        else:
            bases.append(found - level_mm - data.get("drop", 0.0))
    return bases, problems


# ---------------------------------------------------------------- building

def build_bundle(doc, data, finder=None):
    """Make a bundle (its tendons in one DirectShape, and its anchors) from
    its settings. Must run inside a transaction. 'finder' (a SoffitFinder)
    is needed when the bundle takes its soffit from the floors.
    Returns (shape, problems)."""
    problems = []
    level = doc.GetElement(element_id(data["level"]))
    if level is None:
        return None, ["{}: its level no longer exists.".format(data["name"])]
    level_mm = level.ProjectElevation * MM

    # The soffit: one fixed depth from the setup, or found under each
    # height point in the floors.
    base = data["base"]
    if data.get("soffit_from") == "floors" and finder is not None:
        base, found = floor_bases(finder, data, level_mm)
        problems += found
    stations = tendons.heights_above_level(data["rows"], base, data["cgs_add"])
    lines = bundles.bundle_tendons(data["line"], stations, data["count"],
                                   data["diameter"], data["spread"], data["transition"])
    solids = List[DB.GeometryObject]()
    for points in lines:
        for piece in make_solid([(x, y, level_mm + z) for x, y, z in points],
                                data["diameter"] / 2.0):
            solids.Add(piece)
    shape = DB.DirectShape.CreateElement(
        doc, DB.ElementId(DB.BuiltInCategory.OST_GenericModel))
    shape.SetShape(solids)
    shape.SetName(data["name"])
    shape.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(data["name"])

    # Anchors at both ends of every tendon, by each end's type.
    types = anchor_types(doc)
    data["anchors"] = []
    placed = []
    for end, at_start in (("start", True), ("end", False)):
        kind = data[end + "_type"]  # "Stress" or "Fixed"
        label = data["stress_anchor" if kind == "Stress" else "fixed_anchor"]
        if not label:
            continue  # no anchor family chosen: tendons only
        symbol = types.get(label)
        if symbol is None:
            problems.append("{}: anchor type '{}' is not loaded.".format(data["name"], label))
            continue
        # Every anchor faces along the drawn line, out of the slab.
        direction = bundles.end_direction(data["line"], at_start)
        for points in lines:
            tip = points[0] if at_start else points[-1]
            height = level_mm + tip[2]
            anchor = place_anchor(doc, symbol, level, (tip[0], tip[1], height), direction)
            placed.append((anchor, height))
            # int(): Revit gives a .NET Int64, which json cannot save.
            data["anchors"].append(int(anchor.Id.Value))

    # Revit may read the Z of a new instance as a height above its level
    # rather than a true height, so move each anchor to where it must be.
    if placed:
        doc.Regenerate()
        for anchor, height in placed:
            off = height / MM - anchor.Location.Point.Z
            if abs(off) > 1e-9:
                DB.ElementTransformUtils.MoveElement(doc, anchor.Id, DB.XYZ(0, 0, off))

    save_data(shape, data)
    return shape, problems
