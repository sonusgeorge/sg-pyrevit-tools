# -*- coding: utf-8 -*-
"""The Revit side of the Millwork tools: finding the family template,
drawing the solids, saving the family, and loading it into the project.

The sizes and positions all come from cabinet.py. This file only turns
them into Revit elements, and every change to a model is made inside a
Transaction.
"""

import os

import clr

from pyrevit import DB
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools.cabinet import mm_to_feet

# The metric Casework family template that ships with Revit.
TEMPLATE_NAME = "Metric Casework.rft"

# The two reference planes in that template that cross at the point the
# family is placed by.
CENTRE_PLANE = "Center (Left/Right)"
BACK_PLANE = "Back"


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


# ---------------------------------------------------------------- the family

def set_sizes(family_doc, cabinet):
    """Give the template's own Width, Depth and Height the cabinet's
    sizes, so schedules show the real ones. The template's reference
    planes move to fit. Must be called inside a Transaction."""
    manager = family_doc.FamilyManager
    for name, mm in [("Width", cabinet.width),
                     ("Depth", cabinet.depth),
                     ("Height", cabinet.height)]:
        parameter = manager.get_Parameter(name)
        if parameter is None:
            raise Exception("The template has no parameter called " + name)
        manager.Set(parameter, mm_to_feet(mm))
    # Make Revit move the planes now, before they are read.
    family_doc.Regenerate()


def find_plane(family_doc, name):
    """The reference plane with this name. Stops with an error if it is
    missing, because the cabinet would then land in the wrong place."""
    planes = DB.FilteredElementCollector(family_doc).OfClass(DB.ReferencePlane)
    for plane in planes:
        if plane.Name == name:
            return plane
    raise Exception("The template has no reference plane called " + name)


def placing_point(family_doc):
    """The point the family is placed by, at floor level, in feet: where
    the centre plane crosses the back plane. It is not at zero in the
    Metric Casework template: the centre plane is at x = 44.7 mm."""
    x = find_plane(family_doc, CENTRE_PLANE).BubbleEnd.X
    y = find_plane(family_doc, BACK_PLANE).BubbleEnd.Y
    return DB.XYZ(x, y, 0.0)


def extrude_box(family_doc, box, origin):
    """Draw one block of the cabinet as a solid extrusion. 'box' is a
    cabinet.Box in feet, and 'origin' is the point it is measured from
    (see placing_point).

    The outline is drawn on a flat plane at floor level (z = 0) and
    extruded up to the top of the box. Then its start is lifted to the
    bottom of the box, so a block that starts above the floor (the
    carcass, on top of the toe kick) sits at the right height."""
    floor = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero)
    sketch_plane = DB.SketchPlane.Create(family_doc, floor)

    corners = [DB.XYZ(origin.X + x, origin.Y + y, 0.0)
               for x, y in box.plan_corners()]
    outline = DB.CurveArray()
    for i in range(len(corners)):
        start = corners[i]
        end = corners[(i + 1) % len(corners)]  # the last side closes the loop
        outline.Append(DB.Line.CreateBound(start, end))
    profile = DB.CurveArrArray()
    profile.Append(outline)

    extrusion = family_doc.FamilyCreate.NewExtrusion(
        True, profile, sketch_plane, box.z_max)
    # The extrusion now runs from 0 up to z_max. Lifting its start never
    # passes its end, because z_min is always below z_max.
    extrusion.StartOffset = box.z_min
    return extrusion


def draw_cabinet(family_doc, cabinet):
    """Set the family's sizes and draw the cabinet's solids in it, as one
    Transaction."""
    transaction = DB.Transaction(family_doc, "Draw " + cabinet.name())
    transaction.Start()
    try:
        set_sizes(family_doc, cabinet)
        origin = placing_point(family_doc)
        for box in cabinet.solids():
            extrude_box(family_doc, box.to_feet(), origin)
        transaction.Commit()
    except Exception:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
        raise


def make_family_file(app, template_path, cabinet, path):
    """Make a new family from the template, draw the cabinet in it, and
    save it as 'path', replacing a file of that name if there is one.
    The family is closed afterwards, even if something failed."""
    family_doc = app.NewFamilyDocument(template_path)
    if family_doc is None:
        raise Exception("Revit could not make a new family from " + template_path)
    try:
        draw_cabinet(family_doc, cabinet)
        options = DB.SaveAsOptions()
        options.OverwriteExistingFile = True
        family_doc.SaveAs(path, options)
    finally:
        # False: close without saving again (it was saved just above).
        # If closing fails, carry on: the error from above, if any, is
        # the one worth showing, and the file is already saved.
        try:
            family_doc.Close(False)
        except Exception:
            pass


# ---------------------------------------------------------------- the project

class OverwriteFamily(DB.IFamilyLoadOptions):
    """Answers Revit's question "this family is already loaded: replace
    it?" with yes, and replaces the type values too.

    Revit only asks when a family with the same name is already loaded
    and the new file is different. The answers are "out" values: in
    IronPython each one arrives as a box, and setting .Value fills it."""

    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = True
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source,
                            overwriteParameterValues):
        source.Value = DB.FamilySource.Family
        overwriteParameterValues.Value = True
        return True


def find_family(doc, name):
    """The loaded family with this name, or None."""
    for family in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        if family.Name == name:
            return family
    return None


def load_family(doc, path, family_name):
    """Load the family file into the project, replacing a loaded family
    of the same name, as one Transaction. Returns its type (FamilySymbol),
    switched on so it can be placed."""
    transaction = DB.Transaction(doc, "Load " + family_name)
    transaction.Start()
    try:
        # LoadFamily hands the family back through an "out" value, which
        # IronPython fills in a clr.Reference.
        loaded = clr.Reference[DB.Family]()
        doc.LoadFamily(path, OverwriteFamily(), loaded)
        family = loaded.Value
        if family is None:
            # Revit returns no family when the same family is already
            # loaded and unchanged. Then the loaded one is used.
            family = find_family(doc, family_name)
        if family is None:
            raise Exception("Revit did not load " + path)

        symbol_ids = list(family.GetFamilySymbolIds())
        if not symbol_ids:
            raise Exception(family_name + " was loaded but has no type to place.")
        symbol = doc.GetElement(symbol_ids[0])
        # A type that has never been placed must be switched on first.
        if not symbol.IsActive:
            symbol.Activate()
        transaction.Commit()
    except Exception:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
        raise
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
