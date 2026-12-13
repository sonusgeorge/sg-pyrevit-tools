# -*- coding: utf-8 -*-
"""The Revit side of the Millwork tools: finding the family template,
building the cabinet family, checking a saved family file, loading it
into the project, giving it a type for each size, and reading the placed
cabinets for the cut list.

What the cabinet is made of comes from cabinet.py (its PLANES, PANELS,
SHELVES, DOORS and FORMULAS lists). This file only turns those lists into Revit
elements. It keeps working in mm, and at() and feet() change to feet,
the unit Revit works in inside, at the last moment.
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

# The sizes the template does not have, so they are added to it.
NEW_PARAMETERS = [cabinet.PANEL, cabinet.BACK, cabinet.RAIL,
                  cabinet.TOE_HEIGHT, cabinet.TOE_SETBACK,
                  cabinet.SHELF_SETBACK, cabinet.SHELF_GAP,
                  cabinet.DOOR_GAP]

# The parameters that hold a count, a whole number instead of a size.
COUNTS = [cabinet.SHELF_COUNT, cabinet.DOOR_COUNT]

# Every size a family made by version 0.2, before there were shelves, has.
VERSION_02_PARAMETERS = [cabinet.WIDTH, cabinet.HEIGHT, cabinet.DEPTH,
                         cabinet.PANEL, cabinet.BACK, cabinet.RAIL,
                         cabinet.TOE_HEIGHT, cabinet.TOE_SETBACK]

# Everything a family needs to work with this version of the tool.
NEEDED_PARAMETERS = (VERSION_02_PARAMETERS
                     + [cabinet.SHELF_SETBACK, cabinet.SHELF_GAP,
                        cabinet.DOOR_GAP]
                     + COUNTS
                     + [name for name, _kind, _formula in cabinet.FORMULAS])

# What Revit calls the kinds of parameter in cabinet.FORMULAS.
KINDS = {
    "count": DB.SpecTypeId.Int.Integer,
    "length": DB.SpecTypeId.Length,
    "yes/no": DB.SpecTypeId.Boolean.YesNo,
}

MM_PER_FOOT = 304.8


def counts_of(base_cabinet):
    """How many shelves and doors a cabinet has: {family parameter:
    count}, like its sizes."""
    return {cabinet.SHELF_COUNT: base_cabinet.shelf_count,
            cabinet.DOOR_COUNT: base_cabinet.door_count}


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
        self.positions = cabinet.plane_positions(base_cabinet.sizes,
                                                 base_cabinet.shelf_count,
                                                 base_cabinet.door_count)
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
        # The parameters must all be there before the first plane is
        # drawn: Revit drops the label of a dimension, without an error,
        # if its parameter was added later.
        self.add_parameters()
        self.set_sizes()
        self.set_formulas()
        self.find_template_planes()
        self.add_planes()
        self.add_panels()

    def add_parameters(self):
        """Add the parameters the template does not have. False: a type
        parameter, like Width. The sizes and the counts go under
        Dimensions in Edit Type. The ones Revit works out itself go
        under Constraints, out of the way."""
        for name in NEW_PARAMETERS:
            self.manager.AddParameter(name, DB.GroupTypeId.Geometry,
                                      DB.SpecTypeId.Length, False)
        for name in COUNTS:
            self.manager.AddParameter(name, DB.GroupTypeId.Geometry,
                                      DB.SpecTypeId.Int.Integer, False)
        for name, kind, _formula in cabinet.FORMULAS:
            self.manager.AddParameter(name, DB.GroupTypeId.Constraints,
                                      KINDS[kind], False)

    def set_sizes(self):
        """Give the family its sizes and its number of shelves and doors,
        and its one type its name."""
        self.manager.RenameCurrentType(self.base_cabinet.type_name())
        for name, mm in self.base_cabinet.sizes.items():
            parameter = self.manager.get_Parameter(name)
            if parameter is None:
                raise Exception("The template has no parameter called " + name)
            self.manager.Set(parameter, feet(mm))
        for name, count in counts_of(self.base_cabinet).items():
            self.manager.Set(self.manager.get_Parameter(name), count)

    def set_formulas(self):
        """Give the parameters in cabinet.FORMULAS their formulas."""
        for name, _kind, formula in cabinet.FORMULAS:
            self.manager.SetFormula(self.manager.get_Parameter(name), formula)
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
        # Without its label the plane would never move, and nothing would
        # say so. So check that Revit kept it.
        if dimension.FamilyLabel is None:
            raise Exception("Revit did not label the dimension of " + name)

    def add_panels(self):
        """Draw the panels, the shelves and the doors, and lock them to
        the planes. All the shelves and both doors are drawn. Each one
        gets a yes/no parameter that decides whether it shows."""
        floor = DB.SketchPlane.Create(self.doc,
                                      self.references[cabinet.FLOOR])
        # What to draw, with the yes/no parameter that shows or hides it.
        # A panel has none, because it always shows.
        parts = [(panel, None) for panel in cabinet.PANELS]
        for number, shelf in enumerate(cabinet.SHELVES, 1):
            parts.append((shelf, cabinet.show_name(number)))
        for number, door in enumerate(cabinet.DOORS, 1):
            parts.append((door, cabinet.show_door_name(number)))

        drawn = []
        for (_name, across, front_to_back, up), shown_by in parts:
            solid = self.draw_panel(floor, across, front_to_back, up)
            drawn.append((solid, across, front_to_back, up))
            if shown_by:
                self.show_when(solid, shown_by)
        # The solids have no faces to lock until Revit has worked them out.
        self.doc.Regenerate()
        for solid, across, front_to_back, up in drawn:
            self.lock_panel(solid, across, front_to_back, up)

    def show_when(self, solid, name):
        """Let a yes/no parameter show or hide this solid. By hand, this
        is the small button beside Visible in Properties."""
        visible = solid.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM)
        self.manager.AssociateElementParameterToFamilyParameter(
            visible, self.manager.get_Parameter(name))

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
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    family_doc = app.NewFamilyDocument(template_path)
    if family_doc is None:
        raise Exception("Revit could not make a new family from " + template_path)
    try:
        with revit.Transaction("Build " + cabinet.FAMILY_NAME, doc=family_doc,
                               log_errors=False):
            FamilyBuilder(family_doc, base_cabinet).build()
        # If Revit refused the changes it has undone them without an
        # error, so check that the solids are there before saving.
        solids = DB.FilteredElementCollector(family_doc).OfClass(DB.Extrusion)
        wanted = len(cabinet.PANELS + cabinet.SHELVES + cabinet.DOORS)
        if solids.GetElementCount() != wanted:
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


# ---------------------------------------------------------------- the saved file

def file_path(app, folder):
    """Where this Revit version keeps the family file: in a folder of its
    own, such as "Revit 2024", inside the save folder. An older Revit
    can't open a file from a newer one, so they must not share it."""
    return os.path.join(folder, "Revit " + app.VersionNumber,
                        cabinet.FAMILY_NAME + ".rfa")


def file_date(path):
    """When the file was last saved, as a whole number (the seconds since
    1970). A different number means that somebody saved it again."""
    return int(os.path.getmtime(path))


def is_open(app, path):
    """True if this file is open in this Revit."""
    for open_doc in app.Documents:
        if open_doc.PathName.lower() == path.lower():
            return True
    return False


def file_problem(app, path):
    """Why the tool can't use this family file, as a sentence for the
    user, or None if it can.

    The file is opened without showing it and closed without saving, so
    it does not change. Check is_open first: closing a file that the user
    has open would close it for them too."""
    try:
        # This reads only the start of the file, without opening it.
        info = DB.BasicFileInfo.Extract(path)
        if info.IsSavedInLaterVersion:
            return "It was saved in a newer Revit."
        family_doc = app.OpenDocumentFile(path)
    except Exception:
        return "Revit can't open it."
    try:
        if not family_doc.IsFamilyDocument:
            return "It is not a family."
        # Only type parameters count. One that was changed to an instance
        # parameter is different for each cabinet, not for each type.
        names = [parameter.Definition.Name
                 for parameter in family_doc.FamilyManager.Parameters
                 if not parameter.IsInstance]
    finally:
        family_doc.Close(False)
    missing = [name for name in NEEDED_PARAMETERS if name not in names]
    if (cabinet.DOOR_COUNT in missing
            and all(name in names for name in VERSION_02_PARAMETERS)):
        return "An earlier version of this tool made it, without doors."
    if missing:
        return "These type parameters are missing: " + ", ".join(missing) + "."
    return None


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
    of the same name, and return the loaded family. Types made before
    there were shelves or doors get none, so placed cabinets stay as they
    are."""
    # {count parameter: the types that don't have it yet}
    old_types = {}
    for name in COUNTS:
        old_types[name] = types_without(doc, family_name, name)
    with revit.Transaction("Load " + family_name, doc=doc, log_errors=False):
        # LoadFamily hands the family back through an "out" value, which
        # IronPython fills in a clr.Reference. It is empty when the same
        # family is already loaded and unchanged.
        loaded = clr.Reference[DB.Family]()
        doc.LoadFamily(path, KeepTypeSizes(), loaded)
        for name, type_ids in old_types.items():
            set_to_zero(doc, type_ids, name)
    family = loaded.Value or find_family(doc, family_name)
    if family is None:
        raise Exception("Revit did not load " + path)
    return family


def family_types(doc, family):
    """The family's types in this project (Revit calls them symbols)."""
    return [doc.GetElement(id_) for id_ in family.GetFamilySymbolIds()]


def types_without(doc, family_name, name):
    """The ids of this family's types that don't have the parameter
    'name', because an earlier version of the tool made the family: 0.2
    had no Shelf Count, and 0.5 no Door Count. Ids, because Revit replaces
    the family when a new one is loaded, but its types keep their ids."""
    family = find_family(doc, family_name)
    if family is None:
        return []
    return [symbol.Id for symbol in family_types(doc, family)
            if symbol.LookupParameter(name) is None]


def set_to_zero(doc, type_ids, name):
    """Set the count 'name' to 0 for these types. Revit gives a type that
    had no such count the one of the new family, which would put shelves
    or doors on cabinets that are already placed."""
    for id_ in type_ids:
        symbol = doc.GetElement(id_)
        count = symbol and symbol.LookupParameter(name)
        if count:
            count.Set(0)


def has_parameters(doc, family, names):
    """True if the family has every one of these type parameters."""
    symbols = family_types(doc, family)
    return bool(symbols) and all(symbols[0].LookupParameter(name)
                                 for name in names)


def is_our_cabinet(doc, family):
    """True if this tool made the family, in this version or an earlier
    one. False for somebody else's family that happens to have the same
    name."""
    return has_parameters(doc, family, VERSION_02_PARAMETERS)


def is_up_to_date(doc, family):
    """True if the family has everything this version of the tool needs.
    False if an earlier version made it, so it has no doors, and maybe no
    shelves."""
    return has_parameters(doc, family, NEEDED_PARAMETERS)


def find_type(doc, family, type_name):
    """The family's type with this name, or None."""
    for symbol in family_types(doc, family):
        if revit.query.get_name(symbol) == type_name:
            return symbol
    return None


def has_sizes(symbol, base_cabinet):
    """True if the type has exactly this cabinet's sizes (to 0.01 mm) and
    number of shelves and doors."""
    for name, mm in base_cabinet.sizes.items():
        if name == cabinet.DOOR_GAP and base_cabinet.door_count == 0:
            continue  # without doors, the gap between them changes nothing
        if abs(symbol.LookupParameter(name).AsDouble() - feet(mm)) > feet(0.01):
            return False
    for name, count in counts_of(base_cabinet).items():
        if symbol.LookupParameter(name).AsInteger() != count:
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
        for name, count in counts_of(base_cabinet).items():
            if not symbol.LookupParameter(name).Set(count):
                raise Exception("Revit refused the number for " + name)
        # A type that has never been placed must be switched on first.
        if not symbol.IsActive:
            symbol.Activate()
    if not has_sizes(symbol, base_cabinet):
        raise Exception("Revit refused these sizes.")
    return symbol


def delete_extra_types(doc, family, symbol, old_ids):
    """Delete the types that came along with the family file, except
    'symbol', the one that was asked for. 'old_ids' are the ids of the
    types that were in the project before the file was loaded; those
    stay.

    No cabinet of the new types has been placed yet, so nothing is lost,
    and they stay in the file."""
    extra = [other.Id for other in family_types(doc, family)
             if other.Id != symbol.Id and other.Id not in old_ids]
    if not extra:
        return
    with revit.Transaction("Remove the extra {} types".format(cabinet.FAMILY_NAME),
                           doc=doc, log_errors=False):
        for id_ in extra:
            doc.Delete(id_)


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


# ---------------------------------------------------------------- the cut list

def find_cabinets(doc, ids=None):
    """The placed Base Cabinets: the ones among these element ids, or
    every one in the project when no ids are given. Nothing is found if
    somebody else's family has that name.

    Once a cabinet has a sheet, it is in an assembly, and a click on it
    selects the assembly. So this also looks inside assemblies."""
    family = find_family(doc, cabinet.FAMILY_NAME)
    if family is None or not is_our_cabinet(doc, family):
        return []
    if ids is None:
        elements = DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance)
    else:
        # A set holds each id once. An assembly and the cabinet inside it
        # can both be selected, and that is still one cabinet.
        wanted = set()
        for id_ in ids:
            element = doc.GetElement(id_)
            if isinstance(element, DB.AssemblyInstance):
                wanted.update(element.GetMemberIds())
            else:
                wanted.add(id_)
        elements = [doc.GetElement(id_) for id_ in wanted]
    return [element for element in elements
            if isinstance(element, DB.FamilyInstance)
            and element.Symbol.Family.Id == family.Id]


def read_type(symbol):
    """The sizes of a cabinet type in mm, as {family parameter: mm}, its
    number of shelves and its number of doors.

    A family from an earlier version of the tool has no doors, and maybe
    no shelves. The parameters it does not have are read as 0."""
    sizes = {}
    for name in [cabinet.WIDTH, cabinet.HEIGHT, cabinet.DEPTH] + NEW_PARAMETERS:
        parameter = symbol.LookupParameter(name)
        sizes[name] = parameter.AsDouble() * MM_PER_FOOT if parameter else 0.0
    counts = []
    for name in COUNTS:
        parameter = symbol.LookupParameter(name)
        counts.append(parameter.AsInteger() if parameter else 0)
    shelf_count, door_count = counts
    return sizes, shelf_count, door_count


def cut_lists(cabinets):
    """The cut list of each type among these placed cabinets, the
    narrowest type first: [(type name, how many cabinets, rows)]. The
    rows are those of cabinet.cut_list, for all the cabinets of the
    type together."""
    how_many = {}  # {type id: how many cabinets}
    symbols = {}   # {type id: the type}
    for placed in cabinets:
        symbol = placed.Symbol
        symbols[symbol.Id] = symbol
        how_many[symbol.Id] = how_many.get(symbol.Id, 0) + 1

    lists = []
    for id_, symbol in symbols.items():
        sizes, shelf_count, door_count = read_type(symbol)
        rows = cabinet.cut_list(sizes, shelf_count, door_count, how_many[id_])
        name = revit.query.get_name(symbol)
        order = (sizes[cabinet.WIDTH], sizes[cabinet.HEIGHT],
                 sizes[cabinet.DEPTH], name)
        lists.append((order, (name, how_many[id_], rows)))
    return [cut for _order, cut in sorted(lists)]
