# -*- coding: utf-8 -*-
"""The Revit side of the Countertop tool: building the countertop family,
loading it, giving it a type for each size and material, placing it over
the selected base cabinets, and reading placed countertops for the cut
list.

What the countertop is made of comes from countertop.py. The family is
built like the base cabinet (millworkrevit.FamilyBuilder): planes moved by
labelled dimensions, solids locked to the planes. Only the solids differ:
two of them have a hole, so their faces are told apart by where they are,
not only by the way they face.
"""

import math
import os

from pyrevit import DB, revit

from sgtools import cabinet, countertop, millworkrevit
from sgtools.millworkrevit import at, feet, KINDS, MM_PER_FOOT

# Every parameter the family needs, to tell whether a loaded family is up
# to date.
SIZES = [countertop.LENGTH, countertop.DEPTH, countertop.THICKNESS,
         countertop.SINK_WIDTH, countertop.SINK_DEPTH, countertop.BOWL_DEPTH,
         countertop.BOWL_WALL]
NEW_SIZES = SIZES[3:]  # the template has the first three
MATERIALS = [parameter for _box, parameter in countertop.MATERIAL_FIELDS]
NEEDED_PARAMETERS = (SIZES + [countertop.HAS_SINK] + MATERIALS
                     + [name for name, _kind, _f in countertop.FORMULAS])


# ---------------------------------------------------------------- building the family

class CountertopBuilder(millworkrevit.FamilyBuilder):
    """Builds the countertop. It borrows from the cabinet's builder the
    parts that are the same: finding the template's planes, adding a plane
    with its labelled dimension, and linking a parameter to a solid."""

    def __init__(self, family_doc, top):
        self.doc = family_doc
        self.manager = family_doc.FamilyManager
        self.top = top
        self.positions = countertop.plane_positions(top.sizes,
                                                    top.sink_position())
        self.plan = millworkrevit.find_view(family_doc, DB.ViewType.FloorPlan,
                                            DB.XYZ.BasisZ)
        self.front = millworkrevit.find_view(family_doc, DB.ViewType.Elevation,
                                             -DB.XYZ.BasisY)
        self.references = {}
        self.solids = {}
        self.dimensions = {}
        self.origin = None

    def build(self):
        self.add_parameters()
        self.set_sizes()
        self.find_template_planes()
        self.add_countertop_planes()
        self.add_solids()
        self.add_materials()

    def add_parameters(self):
        """Add the sizes, the yes/no, the sink's place (an instance
        parameter) and the parameters Revit works out."""
        for name in NEW_SIZES:
            self.manager.AddParameter(name, DB.GroupTypeId.Geometry,
                                      DB.SpecTypeId.Length, False)
        self.manager.AddParameter(countertop.HAS_SINK, DB.GroupTypeId.Geometry,
                                  DB.SpecTypeId.Boolean.YesNo, False)
        # True: an instance parameter, different for each countertop.
        self.manager.AddParameter(countertop.SINK_POSITION,
                                  DB.GroupTypeId.Geometry,
                                  DB.SpecTypeId.Length, True)
        for name, kind, _formula in countertop.FORMULAS:
            self.manager.AddParameter(name, DB.GroupTypeId.Constraints,
                                      KINDS[kind], False)

    def set_sizes(self):
        """The type's name, sizes and formulas, and the sink's place."""
        self.manager.RenameCurrentType(self.top.type_name())
        for name in SIZES:
            self.manager.Set(self.manager.get_Parameter(name),
                             feet(self.top.sizes[name]))
        self.manager.Set(self.manager.get_Parameter(countertop.HAS_SINK),
                         int(self.top.sizes[countertop.HAS_SINK]))
        self.manager.Set(self.manager.get_Parameter(countertop.SINK_POSITION),
                         feet(self.top.sink_position()))
        for name, _kind, formula in countertop.FORMULAS:
            self.manager.SetFormula(self.manager.get_Parameter(name), formula)
        self.doc.Regenerate()

    def add_countertop_planes(self):
        for number, (name, direction, measured_from, _sign,
                     parameter) in enumerate(countertop.PLANES):
            self.add_plane(name, direction, measured_from, parameter,
                           150 + 60 * number)

    def add_solids(self):
        """Draw the four solids, let Has Sink show or hide them, and lock
        every face to its plane."""
        floor = DB.SketchPlane.Create(self.doc,
                                      self.references[countertop.FLOOR])
        drawn = []
        for name, outline, hole, up, shown_by in countertop.SOLIDS:
            solid = self.draw_solid(floor, outline, hole, up)
            self.solids[name] = solid
            self.link(solid, DB.BuiltInParameter.IS_VISIBLE_PARAM, shown_by)
            drawn.append((solid, outline, hole, up))
        self.doc.Regenerate()
        for solid, outline, hole, up in drawn:
            self.lock_solid(solid, outline, hole, up)

    def rectangle(self, outline):
        """A closed rectangle on the floor, between four planes."""
        (left, right), (front, rear) = [[self.positions[plane] for plane in pair]
                                        for pair in outline]
        corners = [at(self.origin, left, front, 0),
                   at(self.origin, right, front, 0),
                   at(self.origin, right, rear, 0),
                   at(self.origin, left, rear, 0)]
        loop = DB.CurveArray()
        for i in range(4):
            loop.Append(DB.Line.CreateBound(corners[i], corners[(i + 1) % 4]))
        return loop

    def draw_solid(self, floor, outline, hole, up):
        """A solid extrusion of the outline, with the hole cut through it
        if there is one: a second rectangle inside the first is a hole."""
        profile = DB.CurveArrArray()
        profile.Append(self.rectangle(outline))
        if hole is not None:
            profile.Append(self.rectangle(hole))
        bottom, top = [self.positions[plane] for plane in up]
        # Revit refuses an extrusion that ends on its sketch plane, as the
        # bowl's sides do (they end at the underside, z = 0). So it is
        # made as long as it should be, then moved by its two ends.
        solid = self.doc.FamilyCreate.NewExtrusion(True, profile, floor,
                                                   feet(top - bottom))
        solid.StartOffset = feet(bottom)
        solid.EndOffset = feet(top)
        return solid

    def lock_solid(self, solid, outline, hole, up):
        """Lock each face to its plane. A hole's faces look inwards, into
        the hole: its left face looks right."""
        (left, right), (front, rear) = outline
        locks = [(left, -DB.XYZ.BasisX, self.plan),
                 (right, DB.XYZ.BasisX, self.plan),
                 (front, -DB.XYZ.BasisY, self.plan),
                 (rear, DB.XYZ.BasisY, self.plan),
                 (up[0], -DB.XYZ.BasisZ, self.front),
                 (up[1], DB.XYZ.BasisZ, self.front)]
        if hole is not None:
            (h_left, h_right), (h_front, h_rear) = hole
            locks += [(h_left, DB.XYZ.BasisX, self.plan),
                      (h_right, -DB.XYZ.BasisX, self.plan),
                      (h_front, DB.XYZ.BasisY, self.plan),
                      (h_rear, -DB.XYZ.BasisY, self.plan)]
        for plane_name, facing, view in locks:
            face = find_face_at(solid, facing, self.where(plane_name, facing))
            self.doc.FamilyCreate.NewAlignment(
                view, self.references[plane_name], face.Reference)

    def where(self, plane_name, facing):
        """Where the plane is, in feet, along the direction 'facing' points
        (its sign left out)."""
        mm = self.positions[plane_name]
        point = at(self.origin, mm, mm, mm)
        return abs(facing.X) * point.X + abs(facing.Y) * point.Y + abs(facing.Z) * point.Z

    def add_materials(self):
        for name in MATERIALS:
            self.manager.AddParameter(name, DB.GroupTypeId.Materials,
                                      DB.SpecTypeId.Reference.Material, False)
        for name, solid in self.solids.items():
            self.link(solid, DB.BuiltInParameter.MATERIAL_ID_PARAM,
                      countertop.material_parameter(name))


def find_face_at(solid_element, facing, where):
    """The flat face that looks in this direction and lies at 'where' (in
    feet, along that direction)."""
    options = DB.Options()
    options.ComputeReferences = True
    axis = DB.XYZ(abs(facing.X), abs(facing.Y), abs(facing.Z))
    for solid in solid_element.get_Geometry(options):
        for face in solid.Faces:
            if (face.FaceNormal.IsAlmostEqualTo(facing)
                    and abs(face.Origin.DotProduct(axis) - where) < 1e-6):
                return face
    raise Exception("A solid of the countertop has no face to lock.")


def make_family_file(app, template_path, top, path):
    """Make the family, build the countertop in it and save it as 'path',
    like millworkrevit.make_family_file."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    family_doc = app.NewFamilyDocument(template_path)
    if family_doc is None:
        raise Exception("Revit could not make a new family from " + template_path)
    try:
        with revit.Transaction("Build " + countertop.FAMILY_NAME,
                               doc=family_doc, log_errors=False):
            CountertopBuilder(family_doc, top).build()
        solids = DB.FilteredElementCollector(family_doc).OfClass(DB.Extrusion)
        if solids.GetElementCount() != len(countertop.SOLIDS):
            raise Exception("Revit refused to build the countertop.")
        options = DB.SaveAsOptions()
        options.OverwriteExistingFile = True
        family_doc.SaveAs(path, options)
    finally:
        try:
            family_doc.Close(False)
        except Exception:
            pass


def file_path(app, folder):
    """Where the family file is kept: beside the cabinet's, in the folder
    for this Revit version."""
    return os.path.join(folder, "Revit " + app.VersionNumber,
                        countertop.FAMILY_NAME + ".rfa")


def file_problem(app, path):
    """Why the tool can't use this family file, or None. Opened without
    showing it and closed without saving, like millworkrevit.file_problem."""
    try:
        info = DB.BasicFileInfo.Extract(path)
        if info.IsSavedInLaterVersion:
            return "It was saved in a newer Revit."
        family_doc = app.OpenDocumentFile(path)
    except Exception:
        return "Revit can't open it."
    try:
        if not family_doc.IsFamilyDocument:
            return "It is not a family."
        names = [parameter.Definition.Name
                 for parameter in family_doc.FamilyManager.Parameters]
    finally:
        family_doc.Close(False)
    missing = [name for name in NEEDED_PARAMETERS + [countertop.SINK_POSITION]
               if name not in names]
    if missing:
        return "These parameters are missing: " + ", ".join(missing) + "."
    return None


# ---------------------------------------------------------------- the project

def find_family(doc):
    return millworkrevit.find_family(doc, countertop.FAMILY_NAME)


def is_ours(doc, family):
    """True if this tool made the family, and it has everything this
    version needs."""
    return millworkrevit.has_parameters(doc, family, NEEDED_PARAMETERS)


def load_family(doc, path):
    with revit.Transaction("Load " + countertop.FAMILY_NAME, doc=doc,
                           log_errors=False):
        doc.LoadFamily(path, millworkrevit.KeepTypeSizes())
    family = find_family(doc)
    if family is None:
        raise Exception("Revit did not load " + path)
    return family


def read_sizes(symbol):
    """The sizes of a countertop type: {family parameter: mm}, with Has
    Sink as 1 or 0."""
    sizes = {}
    for name in SIZES:
        sizes[name] = symbol.LookupParameter(name).AsDouble() * MM_PER_FOOT
    sizes[countertop.HAS_SINK] = symbol.LookupParameter(
        countertop.HAS_SINK).AsInteger()
    return sizes


def read_materials(symbol):
    names = {}
    for name in MATERIALS:
        material = symbol.Document.GetElement(
            symbol.LookupParameter(name).AsElementId())
        names[name] = material.Name if material else ""
    return names


def is_match(symbol, top):
    """True if the type has exactly this countertop's sizes and
    materials. The sink's sizes don't count without a sink."""
    sizes = read_sizes(symbol)
    names = SIZES if countertop.has_sink(top.sizes) else SIZES[:3]
    if sizes[countertop.HAS_SINK] != top.sizes[countertop.HAS_SINK]:
        return False
    if any(abs(sizes[name] - top.sizes[name]) > 0.01 for name in names):
        return False
    materials = read_materials(symbol)
    for name, wanted in top.materials.items():
        if name == countertop.SINK_MATERIAL and not countertop.has_sink(top.sizes):
            continue
        if cabinet.find_name(wanted, [materials[name]]) is None:
            return False
    return True


def ready_type(doc, family, top):
    """The family's type for this countertop: one that matches, or a new
    one. A name that is taken by other sizes gets a number: "... (2)"."""
    for _number, symbol in millworkrevit.same_name_types(doc, family,
                                                         top.type_name()):
        if is_match(symbol, top):
            if not symbol.IsActive:
                with revit.Transaction("Countertop type", doc=doc,
                                       log_errors=False):
                    symbol.Activate()
            return symbol
    name = top.type_name()
    if millworkrevit.find_type(doc, family, name) is not None:
        name = millworkrevit.next_type_name(doc, family, name)
    with revit.Transaction("{0} {1}".format(countertop.FAMILY_NAME, name),
                           doc=doc, log_errors=False):
        symbol = millworkrevit.family_types(doc, family)[0].Duplicate(name)
        for parameter in SIZES:
            if not symbol.LookupParameter(parameter).Set(feet(top.sizes[parameter])):
                raise Exception("Revit refused the size for " + parameter)
        symbol.LookupParameter(countertop.HAS_SINK).Set(
            int(top.sizes[countertop.HAS_SINK]))
        for parameter, material in top.materials.items():
            if not symbol.LookupParameter(parameter).Set(
                    millworkrevit.material_id(doc, material)):
                raise Exception("Revit refused the material for " + parameter)
        if not symbol.IsActive:
            symbol.Activate()
    if not is_match(symbol, top):
        raise Exception("Revit refused these sizes.")
    return symbol


def delete_extra_types(doc, family, symbol, old_ids):
    """Delete the types that came with the family file, except 'symbol'
    and the ones the project had before."""
    extra = [other.Id for other in millworkrevit.family_types(doc, family)
             if other.Id != symbol.Id and other.Id not in old_ids]
    if extra:
        with revit.Transaction("Remove the extra countertop types", doc=doc,
                               log_errors=False):
            for id_ in extra:
                doc.Delete(id_)


# ---------------------------------------------------------------- over the cabinets

class Row(object):
    """Base cabinets in a row, as a countertop over them sees them.

    'front' is the way the cabinets face, flat on the floor, and 'along'
    runs along the row, from the countertop's left end to its right end
    (the family's x). 'runs' are what countertop.over_cabinets wants."""

    def __init__(self, cabinets):
        first = cabinets[0]
        # FacingOrientation, not GetTransform: the transform of a mirrored
        # cabinet can leave out the mirroring. In the Casework template it
        # points to the back of the cabinet (the family's +y), so the
        # front is the other way.
        facing = first.FacingOrientation
        self.front = DB.XYZ(-facing.X, -facing.Y, 0).Normalize()
        # The family's x, turned the way the cabinet is turned. The front
        # of the family looks at -y; turning (0, -1) to 'front' turns
        # (1, 0) to (-front.Y, front.X).
        self.along = DB.XYZ(-self.front.Y, self.front.X, 0)
        self.problem = None
        self.runs = []
        backs, tops = [], []
        for placed in cabinets:
            if not placed.FacingOrientation.IsAlmostEqualTo(facing):
                self.problem = ("The selected cabinets do not all face the "
                                "same way. Select cabinets in one row.")
                return
            sizes = millworkrevit.read_type(placed.Symbol)[0]
            point = placed.Location.Point  # the middle of its back
            middle = point.DotProduct(self.along) * MM_PER_FOOT
            half = sizes[cabinet.WIDTH] / 2.0
            self.runs.append((middle - half, middle + half,
                              sizes[cabinet.DEPTH], sizes[cabinet.PANEL],
                              cabinet.is_sink(sizes)))
            # The back is where the cabinet's point is: a positive number
            # the further back it is.
            backs.append(-point.DotProduct(self.front) * MM_PER_FOOT)
            tops.append(point.Z * MM_PER_FOOT + sizes[cabinet.HEIGHT])
        if max(backs) - min(backs) > 1.0:
            self.problem = ("The backs of the selected cabinets are not in "
                            "one line. Select cabinets in one straight row.")
        elif max(tops) - min(tops) > 1.0:
            self.problem = ("The selected cabinets are not all equally "
                            "high, so one countertop can't lie on all of them.")
        self.back = backs[0]
        self.top = tops[0]
        self.level_id = first.LevelId

    def place_point(self, middle):
        """The point to place the countertop by: the middle of its back
        edge, on the cabinets. In feet."""
        x = self.along.Multiply(middle / MM_PER_FOOT)
        y = self.front.Multiply(-self.back / MM_PER_FOOT)
        return DB.XYZ(x.X + y.X, x.Y + y.Y, self.top / MM_PER_FOOT)


class FreeRow(Row):
    """No cabinets: a place the user clicked, with the front facing down
    the screen (the family's own way). The clicked point is the middle of
    the back edge, so place it with middle = x of the point in mm."""

    def __init__(self, level, y, top):
        self.front = DB.XYZ(0, -1, 0)
        self.along = DB.XYZ(1, 0, 0)
        self.back = y * MM_PER_FOOT  # -point.front, in mm
        self.top = top
        self.level_id = level.Id
        self.problem = None
        self.runs = []


def place_on(doc, symbol, row, middle, position):
    """Place the countertop over the row of cabinets, turned like them,
    with its sink at 'position' (mm from its left end)."""
    with revit.Transaction("Place " + countertop.FAMILY_NAME, doc=doc,
                           log_errors=False):
        level = doc.GetElement(row.level_id)
        point = row.place_point(middle)
        placed = doc.Create.NewFamilyInstance(
            point, symbol, level, DB.Structure.StructuralType.NonStructural)
        # The sink's place first: the one the family file came with may
        # not fit this type, and Revit would refuse the countertop.
        set_position(placed, position)
        doc.Regenerate()
        # Revit can read the point's height as a height above the level.
        # Move it to where it should be.
        wrong = point.Z - placed.Location.Point.Z
        if abs(wrong) > 1e-6:
            DB.ElementTransformUtils.MoveElement(doc, placed.Id,
                                                 DB.XYZ(0, 0, wrong))
        # Turn it like the cabinets: its front looks at -y until then.
        angle = math.atan2(row.front.X, -row.front.Y)
        if abs(angle) > 1e-9:
            axis = DB.Line.CreateBound(point, point + DB.XYZ.BasisZ)
            DB.ElementTransformUtils.RotateElement(doc, placed.Id, axis, angle)
    return placed


def set_position(placed, position):
    """Set the Sink Position of a placed countertop, in mm."""
    parameter = placed.LookupParameter(countertop.SINK_POSITION)
    if parameter is None or not parameter.Set(feet(position)):
        raise Exception("Revit refused the sink's position.")


def find_countertops(doc, ids=None):
    """The placed countertops of this tool: among these element ids, or
    all of them when no ids are given."""
    family = find_family(doc)
    if family is None or not is_ours(doc, family):
        return []
    if ids is None:
        elements = DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance)
    else:
        elements = [doc.GetElement(id_) for id_ in ids]
    return [element for element in elements
            if isinstance(element, DB.FamilyInstance)
            and element.Symbol.Family.Id == family.Id]


def cut_lists(tops):
    """The cut list of each countertop type, in the shape of
    millworkrevit.cut_lists: [(type name, how many, rows, type)]."""
    how_many, symbols = {}, {}
    for placed in tops:
        symbols[placed.Symbol.Id] = placed.Symbol
        how_many[placed.Symbol.Id] = how_many.get(placed.Symbol.Id, 0) + 1
    lists = []
    for id_, symbol in symbols.items():
        sizes = read_sizes(symbol)
        materials = read_materials(symbol)
        rows = [(row[0], countertop.part_material(row[0], materials)) + row[1:]
                for row in countertop.cut_list(sizes, how_many[id_])]
        name = revit.query.get_name(symbol)
        lists.append(((sizes[countertop.LENGTH], name),
                      (name, how_many[id_], rows, symbol)))
    return [cut for _order, cut in sorted(lists)]
