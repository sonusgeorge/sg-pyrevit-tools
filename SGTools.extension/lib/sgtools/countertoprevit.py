# -*- coding: utf-8 -*-
"""The Revit side of the Countertop tool: building the countertop family,
loading it, giving it a type for each size and material, measuring a real
sink, placing both over the selected base cabinets, and reading placed
countertops for the cut list.

What the countertop is made of comes from countertop.py. The family is
built like the base cabinet (millworkrevit.FamilyBuilder): planes moved by
labelled dimensions, solids locked to the planes. Only the solids differ:
some have a hole, so their faces are told apart by where they are, not
only by the way they face. And a round outline has no flat faces to lock:
a labelled radius gives it its size.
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
# What version 0.1 of this tool had already: enough for a cut list.
OLD_PARAMETERS = SIZES + [countertop.HAS_SINK] + MATERIALS
NEEDED_PARAMETERS = (OLD_PARAMETERS + countertop.SWITCHES[1:]
                     + [countertop.SINK_NAME]
                     + [name for name, _kind, _f in countertop.FORMULAS])
# Each placed countertop has its own value for these.
INSTANCE_PARAMETERS = (countertop.OFFSETS
                       + [name for name, _kind, _f
                          in countertop.INSTANCE_FORMULAS])


# ---------------------------------------------------------------- building the family

class CountertopBuilder(millworkrevit.FamilyBuilder):
    """Builds the countertop. It borrows from the cabinet's builder the
    parts that are the same: finding the template's planes, adding a plane
    with its labelled dimension, and linking a parameter to a solid."""

    def __init__(self, family_doc, top):
        self.doc = family_doc
        self.manager = family_doc.FamilyManager
        self.top = top
        self.positions = countertop.plane_positions(top.sizes)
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
        """Add the sizes, the yes/no switches, the sink's name and place,
        and the parameters Revit works out."""
        add = self.manager.AddParameter
        geometry = DB.GroupTypeId.Geometry
        for name in NEW_SIZES:
            add(name, geometry, DB.SpecTypeId.Length, False)
        for name in countertop.SWITCHES:
            add(name, geometry, DB.SpecTypeId.Boolean.YesNo, False)
        add(countertop.SINK_NAME, DB.GroupTypeId.IdentityData,
            DB.SpecTypeId.String.Text, False)
        # True: an instance parameter, different for each countertop.
        for name in countertop.OFFSETS:
            add(name, geometry, DB.SpecTypeId.Length, True)
        for formulas, is_instance in [(countertop.FORMULAS, False),
                                      (countertop.INSTANCE_FORMULAS, True)]:
            for name, kind, _formula in formulas:
                add(name, DB.GroupTypeId.Constraints, KINDS[kind], is_instance)

    def set_sizes(self):
        """The type's name, sizes and formulas. The offsets stay 0: the
        file must start with the hole where every size has room for it."""
        self.manager.RenameCurrentType(self.top.type_name())
        for name in SIZES:
            self.manager.Set(self.manager.get_Parameter(name),
                             feet(self.top.sizes[name]))
        for name in countertop.SWITCHES:
            self.manager.Set(self.manager.get_Parameter(name),
                             int(self.top.sizes[name]))
        for name in countertop.OFFSETS:
            self.manager.Set(self.manager.get_Parameter(name), 0.0)
        for name, _kind, formula in (countertop.FORMULAS
                                     + countertop.INSTANCE_FORMULAS):
            self.manager.SetFormula(self.manager.get_Parameter(name), formula)
        self.doc.Regenerate()

    def add_countertop_planes(self):
        for number, (name, direction, measured_from, _sign,
                     parameter) in enumerate(countertop.PLANES):
            self.add_plane(name, direction, measured_from, parameter,
                           150 + 60 * number)

    def add_solids(self):
        """Draw the solids, let the yes/no formulas show or hide them, give
        the circles their radius, and lock every flat face to its plane."""
        floor = DB.SketchPlane.Create(self.doc,
                                      self.references[countertop.FLOOR])
        drawn = []
        for name, outline, hole, up, shown_by in countertop.SOLIDS:
            solid = self.draw_solid(floor, outline, hole, up)
            self.solids[name] = solid
            self.link(solid, DB.BuiltInParameter.IS_VISIBLE_PARAM, shown_by)
            drawn.append((solid, outline, hole, up))
        # The circles first: once a solid's faces are locked, Revit refuses
        # a new dimension in its sketch.
        for solid, outline, hole, _up in drawn:
            for loop in (outline, hole):
                if loop is not None and countertop.is_circle(loop):
                    self.label_circle(solid, loop)
        self.doc.Regenerate()
        for solid, outline, hole, up in drawn:
            self.lock_solid(solid, outline, hole, up)

    def loop(self, outline):
        if countertop.is_circle(outline):
            return self.circle(outline)
        return self.rectangle(outline)

    def circle(self, outline):
        """A circle on the floor, as two half circles: Revit wants a closed
        outline to have at least two pieces."""
        left, right, middle, _radius = outline
        x = (self.positions[left] + self.positions[right]) / 2.0
        centre = at(self.origin, x, self.positions[middle], 0)
        loop = DB.CurveArray()
        for start in (0, math.pi):
            loop.Append(DB.Arc.Create(centre, self.radius(outline), start,
                                      start + math.pi, DB.XYZ.BasisX,
                                      DB.XYZ.BasisY))
        return loop

    def radius(self, outline):
        """The radius of a circle as it is drawn, in feet."""
        return feet((self.positions[outline[1]] - self.positions[outline[0]]) / 2.0)

    def label_circle(self, solid, outline):
        """Label the radius of a circle with its parameter. Only one half
        gets a dimension: the other half follows, and Revit refuses a
        second one."""
        parameter = outline[3]
        # Without this, the second circle of a solid raises an "internal
        # error" after the first one got its dimension.
        self.doc.Regenerate()
        radius = self.radius(outline)
        for loop in solid.Sketch.Profile:
            for curve in loop:
                if (isinstance(curve, DB.Arc)
                        and abs(curve.Radius - radius) < 1e-6):
                    dimension = self.doc.FamilyCreate.NewRadialDimension(
                        self.plan, curve.Reference, curve.Evaluate(0.5, True))
                    self.label(dimension, parameter, parameter)
                    return
        raise Exception("A round solid of the countertop has no circle.")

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
        if there is one: a second outline inside the first is a hole."""
        profile = DB.CurveArrArray()
        profile.Append(self.loop(outline))
        if hole is not None:
            profile.Append(self.loop(hole))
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
        """Lock each flat face to its plane. A hole's faces look inwards,
        into the hole: its left face looks right."""
        locks = [(up[0], -DB.XYZ.BasisZ, self.front),
                 (up[1], DB.XYZ.BasisZ, self.front)]
        for loop, outwards in [(outline, 1), (hole, -1)]:
            if loop is None or countertop.is_circle(loop):
                continue
            (left, right), (front, rear) = loop
            locks += [(left, DB.XYZ(-outwards, 0, 0), self.plan),
                      (right, DB.XYZ(outwards, 0, 0), self.plan),
                      (front, DB.XYZ(0, -outwards, 0), self.plan),
                      (rear, DB.XYZ(0, outwards, 0), self.plan)]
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
            if not isinstance(face, DB.PlanarFace):
                continue  # the side of a round hole has no one direction
            if (face.FaceNormal.IsAlmostEqualTo(facing)
                    and abs(face.Origin.DotProduct(axis) - where) < 1e-6):
                return face
    raise Exception("A solid of the countertop has no face to lock.")


def make_family_file(app, template_path, path):
    """Make the family, build a countertop in it and save it as 'path',
    like millworkrevit.make_family_file. It is always the same countertop:
    the sizes that are asked for become a type in the project."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    family_doc = app.NewFamilyDocument(template_path)
    if family_doc is None:
        raise Exception("Revit could not make a new family from " + template_path)
    try:
        with revit.Transaction("Build " + countertop.FAMILY_NAME,
                               doc=family_doc, log_errors=False):
            CountertopBuilder(family_doc,
                              countertop.starting_countertop()).build()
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
    missing = [name for name in NEEDED_PARAMETERS + INSTANCE_PARAMETERS
               if name not in names]
    if missing:
        return ("An older version of this tool made it, or it was changed by "
                "hand. These parameters are missing: "
                + ", ".join(missing) + ".")
    return None


# ---------------------------------------------------------------- the project

def find_family(doc):
    return millworkrevit.find_family(doc, countertop.FAMILY_NAME)


def is_ours(doc, family):
    """True if this tool made the family, and it has everything this
    version needs."""
    return millworkrevit.has_parameters(doc, family, NEEDED_PARAMETERS)


def is_older(doc, family):
    """True if version 0.1 of this tool made the family."""
    return (not is_ours(doc, family)
            and millworkrevit.has_parameters(doc, family, OLD_PARAMETERS))


def placed_of(doc, family):
    """Every placed element of this family."""
    return [element for element
            in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance)
            if element.Symbol.Family.Id == family.Id]


def load_family(doc, path):
    """Load the family file. Countertops of version 0.1 that are already
    in the project keep their sizes and the place of their sink."""
    old_types, old_offsets = read_older(doc)
    with revit.Transaction("Load " + countertop.FAMILY_NAME, doc=doc,
                           log_errors=False):
        doc.LoadFamily(path, millworkrevit.KeepTypeSizes())
        update_older(doc, old_types, old_offsets)
    family = find_family(doc)
    if family is None:
        raise Exception("Revit did not load " + path)
    return family


def read_older(doc):
    """What to remember of the countertops of version 0.1 before their
    family is replaced: the ids of the types, and (id, offset in feet) for
    each placed one. That version measured the sink from the left end, this
    one from the middle. Two empty lists if there are none."""
    family = find_family(doc)
    if family is None or not is_older(doc, family):
        return [], []
    types = [symbol.Id for symbol in millworkrevit.family_types(doc, family)]
    offsets = []
    for placed in placed_of(doc, family):
        position = placed.LookupParameter(countertop.SINK_POSITION)
        length = placed.Symbol.LookupParameter(countertop.LENGTH)
        if position is not None:
            offsets.append((placed.Id, position.AsDouble()
                            - length.AsDouble() / 2.0))
    return types, offsets


def update_older(doc, types, offsets):
    """Give the countertops from read_older what the new family needs. The
    old types always showed a rectangular bowl. Needs a Transaction."""
    for id_ in types:
        symbol = doc.GetElement(id_)
        if symbol is not None:
            symbol.LookupParameter(countertop.ROUND_SINK).Set(0)
            symbol.LookupParameter(countertop.SIMPLE_BOWL).Set(1)
    for id_, offset in offsets:
        doc.GetElement(id_).LookupParameter(countertop.SINK_OFFSET).Set(offset)


def read_sizes(symbol):
    """The sizes of a countertop type: {family parameter: mm}, with the
    switches as 1 or 0. A switch that an older family does not have is
    left out."""
    sizes = {}
    for name in SIZES:
        sizes[name] = symbol.LookupParameter(name).AsDouble() * MM_PER_FOOT
    for name in countertop.SWITCHES:
        parameter = symbol.LookupParameter(name)
        if parameter is not None:
            sizes[name] = parameter.AsInteger()
    return sizes


def read_sink_name(symbol):
    """The name of the real sink this type was made for, or ""."""
    parameter = symbol.LookupParameter(countertop.SINK_NAME)
    return (parameter.AsString() if parameter else None) or ""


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
    has_sink = countertop.has_sink(top.sizes)
    names = SIZES if has_sink else SIZES[:3]
    switches = countertop.SWITCHES if has_sink else [countertop.HAS_SINK]
    if any(sizes[name] != top.sizes[name] for name in switches):
        return False
    if has_sink and read_sink_name(symbol) != top.sink_name():
        return False
    if any(abs(sizes[name] - top.sizes[name]) > 0.01 for name in names):
        return False
    materials = read_materials(symbol)
    for name, wanted in top.materials.items():
        # The sink's material only counts when our own bowl shows.
        if (name == countertop.SINK_MATERIAL
                and not countertop.shows_bowl(top.sizes)):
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
        for switch in countertop.SWITCHES:
            symbol.LookupParameter(switch).Set(int(top.sizes[switch]))
        symbol.LookupParameter(countertop.SINK_NAME).Set(top.sink_name())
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


# ---------------------------------------------------------------- real sinks

# Plumbing Fixtures are also toilets and baths. The families with one of
# these words in their name come first in the list.
SINK_WORDS = ("sink", "basin", "lavator", "vanity")

# What hangs this far below the rim, or lower, is the bowl. The rim itself
# lies on the countertop and is thinner than this.
BELOW_RIM_MM = 20.0

# A bowl smaller than this is not a bowl, and something that hangs lower
# than this stands on the floor, such as a toilet.
LEAST_BOWL_MM = 100.0
MOST_DROP_MM = 500.0


def sink_name(symbol):
    """The sink's name in the list: "Family: Type"."""
    return "{0}: {1}".format(symbol.Family.Name, revit.query.get_name(symbol))


def project_sinks(doc):
    """The types of the Plumbing Fixtures in the project: [(name, type)],
    the ones that are called a sink or a basin first."""
    symbols = (DB.FilteredElementCollector(doc)
               .OfCategory(DB.BuiltInCategory.OST_PlumbingFixtures)
               .OfClass(DB.FamilySymbol))
    named = [(sink_name(symbol), symbol) for symbol in symbols]

    def order(pair):
        name = pair[0].lower()
        return not any(word in name for word in SINK_WORDS), name
    return sorted(named, key=order)


def load_sink(doc, path):
    """Load a sink family file. Returns (family, None), or (None, what is
    wrong), and then nothing was loaded."""
    name = os.path.splitext(os.path.basename(path))[0]
    transaction = DB.Transaction(doc, "Load " + name)
    transaction.Start()
    try:
        doc.LoadFamily(path, millworkrevit.KeepTypeSizes())
        family = millworkrevit.find_family(doc, name)
        problem = None
        if family is None:
            problem = "Revit could not load this family."
        elif (family.FamilyCategoryId
              != DB.ElementId(DB.BuiltInCategory.OST_PlumbingFixtures)):
            problem = ("This is not a sink: its category is {0}, not Plumbing "
                       "Fixtures.".format(family.FamilyCategory.Name))
        if problem is None:
            transaction.Commit()
            return family, None
    except Exception as error:
        problem = "Revit could not load this family. " + str(error)
    if transaction.HasStarted() and not transaction.HasEnded():
        transaction.RollBack()
    return None, problem


def solids_of(element):
    """Every solid of a placed element, where it is in the project."""
    options = DB.Options()
    options.DetailLevel = DB.ViewDetailLevel.Fine
    found = []

    def collect(geometry):
        for item in geometry or []:
            if isinstance(item, DB.GeometryInstance):
                collect(item.GetInstanceGeometry())
            elif isinstance(item, DB.Solid) and item.Volume > 0:
                found.append(item)
    collect(element.get_Geometry(options))
    return found


def points_of(solid):
    """Points along all the edges of a solid."""
    return [point for edge in solid.Edges for point in edge.Tessellate()]


def points_below(solid, height):
    """Points of the part of a solid that is below this height."""
    lowest = min(point.Z for point in points_of(solid))
    if lowest >= height - 1e-6:
        return []
    try:
        # A plane that looks down keeps what is below it.
        plane = DB.Plane.CreateByNormalAndOrigin(-DB.XYZ.BasisZ,
                                                 DB.XYZ(0, 0, height))
        part = DB.BooleanOperationsUtils.CutWithHalfSpace(solid, plane)
        if part is not None and part.Volume > 0:
            return points_of(part)
    except Exception:
        pass  # Revit can't cut every shape: use the points it has
    return [point for point in points_of(solid) if point.Z < height]


def measure_sink(doc, symbol):
    """Measure a sink type: (countertop.RealSink, None), or (None, what is
    wrong). It is placed for a moment, because a type that was never placed
    has no shape to measure. Undoing that leaves the project as it was."""
    name = sink_name(symbol)
    if symbol.Family.FamilyPlacementType != DB.FamilyPlacementType.OneLevelBased:
        return None, ("This sink has to be placed on a wall or another face, "
                      "and this tool can't do that. Choose another sink.")
    transaction = DB.Transaction(doc, "Measure a sink")
    transaction.Start()
    try:
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()
        level = DB.FilteredElementCollector(doc).OfClass(DB.Level).FirstElement()
        placed = doc.Create.NewFamilyInstance(
            DB.XYZ.Zero, symbol, level, DB.Structure.StructuralType.NonStructural)
        doc.Regenerate()
        return read_sink(name, placed)
    finally:
        transaction.RollBack()


def read_sink(name, placed):
    """What measure_sink returns, for a sink that is placed and not
    turned."""
    solids = solids_of(placed)
    if not solids:
        return None, ("This sink has no 3D shape, so there is no bowl to make "
                      "a hole for. Choose another sink.")
    point = placed.Location.Point
    # The rim is the top of the largest solid. A tap is higher, but smaller.
    largest = max(solids, key=lambda solid: solid.Volume)
    rim = max(corner.Z for corner in points_of(largest))
    bowl = [corner for solid in solids
            for corner in points_below(solid, rim - feet(BELOW_RIM_MM))]
    whole = [corner for solid in solids for corner in points_of(solid)]
    if not bowl:
        return None, "This sink has no bowl below its rim. Choose another sink."

    def box(corners):
        """((left, right), (front, back)) from the sink's point, in mm."""
        across = [(corner.X - point.X) * MM_PER_FOOT for corner in corners]
        to_back = [(corner.Y - point.Y) * MM_PER_FOOT for corner in corners]
        return ((min(across), max(across)), (min(to_back), max(to_back)))
    bowl_box = box(bowl)
    drop = (rim - min(corner.Z for corner in bowl)) * MM_PER_FOOT
    if min(last - first for first, last in bowl_box) < LEAST_BOWL_MM:
        return None, "This sink has no bowl below its rim. Choose another sink."
    if drop > MOST_DROP_MM:
        return None, ("This reaches {0:.0f} mm below its rim, so it is not a "
                      "sink for a countertop.".format(drop))
    (left, right), (front, back) = bowl_box
    x, y = (left + right) / 2.0, (front + back) / 2.0
    reach = max(math.hypot((corner.X - point.X) * MM_PER_FOOT - x,
                           (corner.Y - point.Y) * MM_PER_FOOT - y)
                for corner in bowl)
    return countertop.RealSink(name, bowl_box, box(whole),
                               (rim - point.Z) * MM_PER_FOOT, drop, reach), None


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


def place_on(doc, symbol, row, middle, top, sink=None):
    """Place the countertop over the row of cabinets, turned like them, and
    the real sink in its hole if there is one ('sink' is its type). Returns
    what was placed: [countertop], or [countertop, sink]. Both are placed in
    one Transaction, so one Undo takes both away."""
    with revit.Transaction("Place " + countertop.FAMILY_NAME, doc=doc,
                           log_errors=False):
        point = row.place_point(middle)
        placed = place_at(doc, symbol, row, point)
        for name, mm in zip(countertop.OFFSETS, (top.offset, top.to_front)):
            parameter = placed.LookupParameter(name)
            if parameter is None or not parameter.Set(feet(mm)):
                raise Exception("Revit refused the sink's place.")
        doc.Regenerate()
        if not has_slab(placed, top):
            raise Exception("Revit left out the slab of the countertop.")
        if sink is None:
            return [placed]
        # From the countertop's point to the sink's: along the row, to the
        # back (the way the front does not look), and up.
        x, y, z = [feet(mm) for mm in top.sink_point()]
        sink_point = (point + row.along.Multiply(x) - row.front.Multiply(y)
                      + DB.XYZ.BasisZ.Multiply(z))
        return [placed, place_at(doc, sink, row, sink_point)]


def place_at(doc, symbol, row, point):
    """Place a family at exactly this point, turned like the cabinets."""
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
    placed = doc.Create.NewFamilyInstance(
        point, symbol, doc.GetElement(row.level_id),
        DB.Structure.StructuralType.NonStructural)
    doc.Regenerate()
    # Revit can read the point's height as a height above the level. Move
    # it to where it should be.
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


def has_slab(placed, top):
    """True if the slab is really there. Revit leaves out a solid it can't
    make, and says nothing."""
    thickness = feet(top.sizes[countertop.THICKNESS])
    height = placed.Location.Point.Z + thickness
    return any(abs(max(corner.Z for corner in points_of(solid)) - height) < 1e-4
               for solid in solids_of(placed))


def find_countertops(doc, ids=None):
    """The placed countertops of this tool: among these element ids, or
    all of them when no ids are given."""
    family = find_family(doc)
    # An older countertop can be listed too.
    if family is None or not (is_ours(doc, family) or is_older(doc, family)):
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
        if not countertop.shows_bowl(sizes):
            materials[countertop.SINK_NAME] = read_sink_name(symbol)
        rows = [(row[0], countertop.part_material(row[0], materials)) + row[1:]
                for row in countertop.cut_list(sizes, how_many[id_])]
        name = revit.query.get_name(symbol)
        lists.append(((sizes[countertop.LENGTH], name),
                      (name, how_many[id_], rows, symbol)))
    return [cut for _order, cut in sorted(lists)]
