# -*- coding: utf-8 -*-
"""The Revit side of the Millwork tools: finding the family template,
building the cabinet family, loading it into the project, and giving it
a type for each size.

What the cabinet is made of comes from cabinet.py (its PLANES and PANELS
lists). This file only turns those lists into Revit elements. It keeps
working in mm, and at() and feet() change to feet, the unit Revit works
in inside, at the last moment.
"""

import os

import clr

from pyrevit import DB, revit
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools import cabinet

# The metric Casework family template that ships with Revit.
TEMPLATE_NAME = "Metric Casework.rft"

# The plane in that template that runs through the middle of the cabinet.
CENTRE_PLANE = "Center (Left/Right)"

# The parameters the template does not have, so they are added to it.
NEW_PARAMETERS = [cabinet.PANEL, cabinet.BACK, cabinet.RAIL,
                  cabinet.TOE_HEIGHT, cabinet.TOE_SETBACK]

MM_PER_FOOT = 304.8


def feet(mm):
    """A length in mm, in feet."""
    return mm / MM_PER_FOOT


def at(origin, x, y, z):
    """The Revit point that is x, y, z (in mm) away from 'origin'."""
    return DB.XYZ(origin.X + feet(x), origin.Y + feet(y), origin.Z + feet(z))


# ---------------------------------------------------------------- template

def find_file(folder, name):
    """The full path of the file called 'name' in this folder or any
    folder inside it (capitals ignored), or None."""
    if not folder or not os.path.isdir(folder):
        return None
    for root, _folders, files in os.walk(folder):
        for found in files:
            if found.lower() == name.lower():
                return os.path.join(root, found)
    return None


def find_casework_template(app):
    """The full path of the Metric Casework template, or None.

    Looks in Revit's family template folder (app.FamilyTemplatePath)
    and the folders inside it. If Revit is set up for imperial, that
    folder is usually ...\\Family Templates\\English_I, and the metric
    templates are in the English folder next to it, so that is tried
    too."""
    folder = app.FamilyTemplatePath
    if not folder:
        return None
    found = find_file(folder, TEMPLATE_NAME)
    if found:
        return found
    beside = os.path.join(os.path.dirname(folder.rstrip("\\/")), "English")
    return find_file(beside, TEMPLATE_NAME)


# ---------------------------------------------------------------- reading the template

def find_plane(family_doc, name):
    """The reference plane with this name. Stops with an error if it is
    missing, because the cabinet can't be built without it."""
    planes = DB.FilteredElementCollector(family_doc).OfClass(DB.ReferencePlane)
    for plane in planes:
        if plane.Name == name:
            return plane
    raise Exception("The template has no reference plane called " + name)


def find_floor(family_doc):
    """The level the cabinet stands on. A family has only one."""
    return DB.FilteredElementCollector(family_doc).OfClass(DB.Level).FirstElement()


def find_view(family_doc, view_type, looking_from):
    """The family's view of this type, seen from this side."""
    for view in DB.FilteredElementCollector(family_doc).OfClass(DB.View):
        if (not view.IsTemplate and view.ViewType == view_type
                and view.ViewDirection.IsAlmostEqualTo(looking_from)):
            return view
    raise Exception("The template has no {0} view.".format(view_type))


def placing_point(family_doc):
    """The point the family is placed by: where the centre plane crosses
    the back plane, at floor level. It is not at zero in the Metric
    Casework template: the centre plane is at x = 44.7 mm."""
    x = find_plane(family_doc, CENTRE_PLANE).BubbleEnd.X
    y = find_plane(family_doc, cabinet.REAR).BubbleEnd.Y
    return DB.XYZ(x, y, 0.0)


# ---------------------------------------------------------------- building the family

class FamilyBuilder(object):
    """Builds one cabinet in an empty family made from the template.
    Its steps are in build(), and must run inside a Transaction."""

    def __init__(self, family_doc, base_cabinet):
        self.doc = family_doc
        self.manager = family_doc.FamilyManager
        self.base_cabinet = base_cabinet
        self.positions = cabinet.plane_positions(base_cabinet.sizes)
        # Dimensions and locks belong to a view. The plan sees the left,
        # right, front and back faces as lines. The front view sees the
        # tops and bottoms as lines.
        self.plan = find_view(family_doc, DB.ViewType.FloorPlan, DB.XYZ.BasisZ)
        self.front = find_view(family_doc, DB.ViewType.Elevation, -DB.XYZ.BasisY)
        # {plane name: its Reference}. Filled by find_template_planes()
        # and add_planes().
        self.references = {}
        self.origin = None

    def build(self):
        self.add_parameters()
        self.set_sizes()
        self.find_template_planes()
        self.add_planes()
        self.add_panels()

    def add_parameters(self):
        """Add the parameters the template does not have, as lengths
        under Dimensions. False: a type parameter, like Width."""
        for name in NEW_PARAMETERS:
            self.manager.AddParameter(name, DB.GroupTypeId.Geometry,
                                      DB.SpecTypeId.Length, False)

    def set_sizes(self):
        """Give the family its sizes, and its one type its name."""
        self.manager.RenameCurrentType(self.base_cabinet.type_name())
        for name, mm in self.base_cabinet.sizes.items():
            parameter = self.manager.get_Parameter(name)
            if parameter is None:
                raise Exception("The template has no parameter called " + name)
            self.manager.Set(parameter, feet(mm))
        # Make Revit move the template's planes now, before they are used.
        self.doc.Regenerate()

    def find_template_planes(self):
        """Collect what the template has already: the point the family
        is placed by, the floor, and five of its planes."""
        self.origin = placing_point(self.doc)
        self.references[cabinet.FLOOR] = find_floor(self.doc).GetPlaneReference()
        for name in (cabinet.LEFT, cabinet.RIGHT, cabinet.FRONT,
                     cabinet.REAR, cabinet.TOP):
            self.references[name] = find_plane(self.doc, name).GetReference()

    def add_planes(self):
        """Draw the planes in cabinet.PLANES, each with a dimension from
        the plane it is measured from. The dimension is labelled with a
        parameter, so the parameter moves the plane."""
        for number, plane in enumerate(cabinet.PLANES):
            name, direction, measured_from, _sign, parameter = plane
            # Each dimension is drawn 60 mm further out than the one
            # before, so they don't cover each other.
            self.add_plane(name, direction, measured_from, parameter,
                           150 + 60 * number)

    def add_plane(self, name, direction, measured_from, parameter, out):
        here = self.positions[name]
        there = self.positions[measured_from]
        # Planes are drawn 300 mm past the cabinet on every side.
        left = self.positions[cabinet.LEFT] - 300
        right = self.positions[cabinet.RIGHT] + 300
        front = self.positions[cabinet.FRONT] - 300
        rear = self.positions[cabinet.REAR] + 300
        # Where the dimension goes: beside the cabinet, or behind it.
        beside = self.positions[cabinet.RIGHT] + out
        behind = self.positions[cabinet.REAR] + out

        # For each direction: the view to draw in, the plane's two ends,
        # the way it stands, and the two ends of the dimension.
        if direction == "x":
            view, upright = self.plan, DB.XYZ.BasisZ
            ends = (here, rear, 0), (here, front, 0)
            measure = (there, behind, 0), (here, behind, 0)
        elif direction == "y":
            view, upright = self.plan, DB.XYZ.BasisZ
            ends = (left, here, 0), (right, here, 0)
            measure = (beside, there, 0), (beside, here, 0)
        else:
            view, upright = self.front, DB.XYZ.BasisY
            ends = (left, 0, here), (right, 0, here)
            measure = (beside, 0, there), (beside, 0, here)

        plane = self.doc.FamilyCreate.NewReferencePlane(
            at(self.origin, *ends[0]), at(self.origin, *ends[1]), upright, view)
        plane.Name = name
        # A new plane can't be dimensioned until Revit has updated it.
        self.doc.Regenerate()
        self.references[name] = plane.GetReference()

        between = DB.ReferenceArray()
        between.Append(self.references[measured_from])
        between.Append(self.references[name])
        line = DB.Line.CreateBound(at(self.origin, *measure[0]),
                                   at(self.origin, *measure[1]))
        dimension = self.doc.FamilyCreate.NewDimension(view, line, between)
        dimension.FamilyLabel = self.manager.get_Parameter(parameter)

    def add_panels(self):
        """Draw the panels in cabinet.PANELS and lock them to the planes."""
        floor = DB.SketchPlane.Create(self.doc,
                                      self.references[cabinet.FLOOR])
        drawn = []
        for name, across, front_to_back, up in cabinet.PANELS:
            solid = self.draw_panel(floor, across, front_to_back, up)
            drawn.append((solid, across, front_to_back, up))
        # The solids have no faces to lock until Revit has worked them out.
        self.doc.Regenerate()
        for solid, across, front_to_back, up in drawn:
            self.lock_panel(solid, across, front_to_back, up)

    def draw_panel(self, floor, across, front_to_back, up):
        """Draw one panel as a solid extrusion between its six planes.

        Its outline is drawn on the floor and extruded up to its top.
        Then its start is lifted from the floor to its bottom."""
        left, right = [self.positions[plane] for plane in across]
        front, rear = [self.positions[plane] for plane in front_to_back]
        bottom, top = [self.positions[plane] for plane in up]

        corners = [at(self.origin, left, front, 0),
                   at(self.origin, right, front, 0),
                   at(self.origin, right, rear, 0),
                   at(self.origin, left, rear, 0)]
        outline = DB.CurveArray()
        for i in range(4):
            # The last line goes back to the first corner.
            outline.Append(DB.Line.CreateBound(corners[i], corners[(i + 1) % 4]))
        profile = DB.CurveArrArray()
        profile.Append(outline)
        solid = self.doc.FamilyCreate.NewExtrusion(True, profile, floor, feet(top))
        solid.StartOffset = feet(bottom)
        return solid

    def lock_panel(self, solid, across, front_to_back, up):
        """Align the panel's six faces to its six planes and lock them,
        so the planes move the panel."""
        locks = [
            (across[0], -DB.XYZ.BasisX, self.plan),         # left
            (across[1], DB.XYZ.BasisX, self.plan),          # right
            (front_to_back[0], -DB.XYZ.BasisY, self.plan),  # front
            (front_to_back[1], DB.XYZ.BasisY, self.plan),   # back
            (up[0], -DB.XYZ.BasisZ, self.front),            # bottom
            (up[1], DB.XYZ.BasisZ, self.front),             # top
        ]
        for plane_name, facing, view in locks:
            face = find_face(solid, facing)
            self.doc.FamilyCreate.NewAlignment(
                view, self.references[plane_name], face.Reference)


def find_face(solid_element, facing):
    """The flat face of a panel that looks in this direction."""
    options = DB.Options()
    options.ComputeReferences = True  # without this, faces can't be locked
    for solid in solid_element.get_Geometry(options):
        for face in solid.Faces:
            if face.FaceNormal.IsAlmostEqualTo(facing):
                return face
    raise Exception("A panel has no face to lock.")


def make_family_file(app, template_path, base_cabinet, path):
    """Make a new family from the template, build the cabinet in it, and
    save it as 'path', replacing a file of that name if there is one.
    The family is closed afterwards, even if something failed."""
    family_doc = app.NewFamilyDocument(template_path)
    if family_doc is None:
        raise Exception("Revit could not make a new family from " + template_path)
    try:
        with revit.Transaction("Build " + cabinet.FAMILY_NAME, doc=family_doc,
                               log_errors=False):
            FamilyBuilder(family_doc, base_cabinet).build()
        # If Revit refused the changes it has undone them without an
        # error, so check that the panels are there before saving.
        panels = DB.FilteredElementCollector(family_doc).OfClass(DB.Extrusion)
        if panels.GetElementCount() != len(cabinet.PANELS):
            raise Exception("Revit refused to build the cabinet.")
        options = DB.SaveAsOptions()
        options.OverwriteExistingFile = True
        family_doc.SaveAs(path, options)
    finally:
        # False: close without saving again (it was saved just above).
        # If closing fails, carry on: the error from above, if any, is
        # the one worth showing.
        try:
            family_doc.Close(False)
        except Exception:
            pass


# ---------------------------------------------------------------- the project

class KeepTypeSizes(DB.IFamilyLoadOptions):
    """Answers Revit's question "this family is already loaded: replace
    it?" with yes, but keeps the sizes of the types in the project, so
    cabinets that are already placed don't change size.

    Revit only asks when a family with the same name is already loaded
    and the new file is different. The answers are "out" values: in
    IronPython each one arrives as a box, and setting .Value fills it."""

    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = False
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source,
                            overwriteParameterValues):
        source.Value = DB.FamilySource.Family
        overwriteParameterValues.Value = False
        return True


def find_family(doc, name):
    """The loaded family with this name, or None."""
    for family in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        if family.Name == name:
            return family
    return None


def load_family(doc, path, family_name):
    """Load the family file into the project, replacing a loaded family
    of the same name, and return the loaded family."""
    with revit.Transaction("Load " + family_name, doc=doc, log_errors=False):
        # LoadFamily hands the family back through an "out" value, which
        # IronPython fills in a clr.Reference. It is empty when the same
        # family is already loaded and unchanged.
        loaded = clr.Reference[DB.Family]()
        doc.LoadFamily(path, KeepTypeSizes(), loaded)
    family = loaded.Value or find_family(doc, family_name)
    if family is None:
        raise Exception("Revit did not load " + path)
    return family


def family_types(doc, family):
    """The family's types in this project (Revit calls them symbols)."""
    return [doc.GetElement(id_) for id_ in family.GetFamilySymbolIds()]


def is_our_cabinet(doc, family):
    """True if the family has every parameter this tool sets. False for
    somebody else's family that happens to have the same name."""
    names = [parameter for _key, parameter, _start in cabinet.FIELDS]
    names += cabinet.FIXED.keys()
    symbols = family_types(doc, family)
    return bool(symbols) and all(symbols[0].LookupParameter(name)
                                 for name in names)


def find_type(doc, family, type_name):
    """The family's type with this name, or None."""
    for symbol in family_types(doc, family):
        if revit.query.get_name(symbol) == type_name:
            return symbol
    return None


def has_sizes(symbol, sizes):
    """True if the type has exactly these sizes (to 0.01 mm)."""
    for name, mm in sizes.items():
        if abs(symbol.LookupParameter(name).AsDouble() - feet(mm)) > feet(0.01):
            return False
    return True


def ready_type(doc, family, base_cabinet):
    """The family's type for this cabinet, ready to be placed. If there
    is none, another type is copied. A type of this name that has other
    sizes gets this cabinet's sizes, so ask the user first (find_type
    and has_sizes tell)."""
    type_name = base_cabinet.type_name()
    with revit.Transaction("{0} {1}".format(cabinet.FAMILY_NAME, type_name),
                           doc=doc, log_errors=False):
        symbol = find_type(doc, family, type_name)
        if symbol is None:
            symbol = family_types(doc, family)[0].Duplicate(type_name)
        for name, mm in base_cabinet.sizes.items():
            # Set() can refuse without an error: it returns False.
            if not symbol.LookupParameter(name).Set(feet(mm)):
                raise Exception("Revit refused the size for " + name)
        # A type that has never been placed must be switched on first.
        if not symbol.IsActive:
            symbol.Activate()
    if not has_sizes(symbol, base_cabinet.sizes):
        raise Exception("Revit refused these sizes.")
    return symbol


def place(uidoc, symbol):
    """Let the user click to place the type, as many times as they like,
    until they press Esc.

    Revit makes its own Transaction for each cabinet placed, so this
    must not be called while a Transaction is open. Revit raises
    InvalidOperationException if the open view can't take the family
    (a sheet, for example); that is left for the caller to report."""
    try:
        uidoc.PromptForFamilyInstancePlacement(symbol)
    except OperationCanceledException:
        # Esc ends placing. That is the normal way to finish, not an error.
        pass
