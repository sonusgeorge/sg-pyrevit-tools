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

from sgtools import bundles, tendons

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

HIGHLIGHT_COLOR = DB.Color(15, 118, 110)  # the SG Tools teal
HIGHLIGHT_WEIGHT = 10  # a heavy pen: 1 is the thinnest, 16 the heaviest
PLAN_VIEWS = [DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan,
              DB.ViewType.EngineeringPlan, DB.ViewType.AreaPlan]


class Highlight(object):
    """Shows the picked tendon lines in the active view as heavy teal
    detail lines over the linked drawing. Revit cannot highlight one line
    of a linked CAD file (only the whole link), so the tool draws its own.

    The detail lines are made inside a transaction group, and close()
    rolls the group back: nothing stays in the model and nothing goes in
    the undo list. Works in plan views; in other views it does nothing."""

    def __init__(self, doc, uidoc):
        self.doc = doc
        self.uidoc = uidoc
        self.view = doc.ActiveView
        self.shown = {}  # key -> the ids of its detail lines
        level = getattr(self.view, "GenLevel", None)
        self.group = None
        if self.view.ViewType in PLAN_VIEWS and level is not None:
            self.z = level.ProjectElevation  # detail lines lie in the view's plane
            self.group = DB.TransactionGroup(doc, "PT Tendons: highlight")
            self.group.Start()

    def show(self, lines):
        """Show exactly these lines: {key: [(x, y), ...] in mm}. A line
        already shown stays; a shown line not given is taken away."""
        if self.group is None:
            return
        gone = [key for key in self.shown if key not in lines]
        new = [(key, points) for key, points in lines.items() if key not in self.shown]
        if not gone and not new:
            return
        transaction = DB.Transaction(self.doc, "PT Tendons: highlight")
        transaction.Start()
        try:
            for key in gone:
                self.doc.Delete(List[DB.ElementId](self.shown.pop(key)))
            settings = DB.OverrideGraphicSettings()
            settings.SetProjectionLineColor(HIGHLIGHT_COLOR)
            settings.SetProjectionLineWeight(HIGHLIGHT_WEIGHT)
            for key, points in new:
                ids = []
                for a, b in self.pieces(points):
                    curve = self.doc.Create.NewDetailCurve(self.view, DB.Line.CreateBound(a, b))
                    self.view.SetElementOverrides(curve.Id, settings)
                    ids.append(curve.Id)
                self.shown[key] = ids
            transaction.Commit()
        except Exception:
            # The highlight is only a help: if Revit refuses it, take it
            # all away and go on without it.
            if transaction.GetStatus() == DB.TransactionStatus.Started:
                transaction.RollBack()
            self.close()
            return
        self.uidoc.RefreshActiveView()  # draw them now, not when Revit is idle

    def pieces(self, points):
        """The straight pieces between the points, in feet, leaving out
        points less than 1 mm apart (too short for a Revit line)."""
        kept = []
        for x, y in points:
            p = DB.XYZ(x / MM, y / MM, self.z)
            if not kept or p.DistanceTo(kept[-1]) > 1.0 / MM:
                kept.append(p)
        return list(zip(kept, kept[1:]))

    def close(self):
        """Take every highlight away again."""
        if self.group is not None and self.group.HasStarted():
            self.group.RollBack()
        self.group = None
        self.shown = {}


# ---------------------------------------------------------------- solids

# How many flat sides each round tendon gets, and how much the curve may
# turn before another ring of points is needed.
SIDES = 12
TURN = math.radians(1.0)


def tube_path(points):
    """Points along a smooth curve through the given points (in feet):
    close together where it bends, far apart where it runs straight."""
    xyz = List[DB.XYZ]()
    for x, y, z in points:
        xyz.Add(DB.XYZ(x / MM, y / MM, z / MM))
    dense = list(DB.HermiteSpline.Create(xyz, False).Tessellate())
    kept = [dense[0]]
    for i in range(1, len(dense) - 1):
        before = dense[i] - kept[-1]
        after = dense[i + 1] - dense[i]
        if before.GetLength() > 1e-9 and after.GetLength() > 1e-9                 and before.AngleTo(after) > TURN:
            kept.append(dense[i])
    kept.append(dense[-1])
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
    entity.Set[System.String]("Data", json.dumps(data))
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
