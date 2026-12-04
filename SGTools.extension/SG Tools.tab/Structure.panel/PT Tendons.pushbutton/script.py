# -*- coding: utf-8 -*-
__doc__ = """Make 3D PT tendons from a DXF tendon plan.
(First working version. The full tooltip comes at the Polish step.)"""
__title__ = "PT\nTendons"
__author__ = "Sonu George"

import math

from System.Collections.Generic import List

from pyrevit import revit, DB, forms, script
from sgtools import dxf, tendons

doc = revit.doc

MM = 304.8      # millimetres in one foot: Revit works in feet inside
RADIUS = 7.5    # tendon radius in mm (a 15 mm sheathed strand)
NONE = "(none: skip this family)"
FAMILIES = ["Banded", "Uniform", "Beam"]


def pick_layer(layers, question, allow_none=False):
    """Ask for one layer from the list. Cancel stops the tool quietly."""
    choices = ([NONE] if allow_none else []) + layers
    picked = forms.SelectFromList.show(choices, title=question,
                                       button_name="Select")
    if picked is None:
        script.exit()
    return None if picked == NONE else picked


def ask_number(question, default):
    """Ask for a number in mm. Cancel stops the tool quietly."""
    answer = forms.ask_for_string(default=default, prompt=question,
                                  title="PT Tendons")
    if answer is None:
        script.exit()
    try:
        return float(answer)
    except ValueError:
        forms.alert("'{}' is not a number.".format(answer), exitscript=True)


def make_solid(points):
    """A round tendon swept along a smooth curve through the points.
    points: [(x, y, z), ...] in mm, in Revit's own coordinates."""
    xyz = List[DB.XYZ]()
    for x, y, z in points:
        xyz.Add(DB.XYZ(x / MM, y / MM, z / MM))
    curve = DB.HermiteSpline.Create(xyz, False)

    # The circle sits square to the curve, at its start.
    start = curve.GetEndParameter(0)
    direction = curve.ComputeDerivatives(start, False).BasisX.Normalize()
    plane = DB.Plane.CreateByNormalAndOrigin(direction, curve.GetEndPoint(0))
    circle = DB.CurveLoop()
    circle.Append(DB.Arc.Create(plane, RADIUS / MM, 0, math.pi))
    circle.Append(DB.Arc.Create(plane, RADIUS / MM, math.pi, 2 * math.pi))

    path = DB.CurveLoop()
    path.Append(curve)
    profiles = List[DB.CurveLoop]()
    profiles.Add(circle)
    return DB.GeometryCreationUtilities.CreateSweptGeometry(
        path, 0, start, profiles)


# 1. Ask for the DXF file. Cancel stops quietly.
file_path = forms.pick_file(file_ext="dxf", title="Pick the PT tendon DXF")
if not file_path:
    script.exit()

# 2. Read the DXF. Stop if the file says it is not in millimetres.
drawing = dxf.read(file_path)
if drawing.units not in (None, 0, dxf.MILLIMETRES):
    forms.alert(
        "This DXF is in {}.".format(
            dxf.UNIT_NAMES.get(drawing.units, "unknown units")),
        sub_msg="This tool reads millimetre drawings only.",
        exitscript=True)
layers = drawing.layers()

# 3. Ask which layers to use for each family, or none to skip it,
#    then the CGS text layer for the anchor heights.
chosen = []  # (family, tendon layer, support layer, height text layer)
for family in FAMILIES:
    tendon_layer = pick_layer(
        layers, "{} tendons: the tendon layer".format(family),
        allow_none=True)
    if tendon_layer is None:
        continue
    support_layer = pick_layer(
        layers, "{} tendons: the support line layer".format(family))
    height_layer = pick_layer(
        layers, "{} tendons: the height text layer".format(family))
    chosen.append((family, tendon_layer, support_layer, height_layer))
if not chosen:
    script.exit()
cgs_layer = pick_layer(layers, "The CGS text layer (anchor heights)")

# 4. Ask the level and the numbers.
levels = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level),
                key=lambda level: level.ProjectElevation)
level_names = [level.Name for level in levels]
picked = forms.SelectFromList.show(
    level_names, title="The level of the slab", button_name="Select")
if picked is None:
    script.exit()
level = levels[level_names.index(picked)]

soffit_depth = ask_number(
    "How far is the slab soffit below the level? (mm)", "250")
beam_depth = 0.0
if "Beam" in [c[0] for c in chosen]:
    beam_depth = ask_number(
        "How far is the beam soffit below the slab soffit? (mm)", "350")
cgs_add = ask_number(
    "What do you add to a chair height to get the CGS? (mm)", "6")

# 5. Work out each family's points (in sgtools/tendons.py).
#    Heights there are from the level, so add the level's own height.
level_height = level.ProjectElevation * MM
shared_cgs = tendons.share_cgs_texts(
    drawing, cgs_layer, [c[1] for c in chosen])
results = []  # (family, its tendons)
problems = []
for family, tendon_layer, support_layer, height_layer in chosen:
    base = -soffit_depth - (beam_depth if family == "Beam" else 0)
    found, family_problems = tendons.family_tendons(
        drawing, family, tendon_layer, support_layer, height_layer,
        shared_cgs[tendon_layer], base, cgs_add)
    results.append((family, found))
    problems += family_problems

# 6. Make the tendons in one transaction (one Undo removes them all):
#    a smooth round solid for each, in a Generic Model DirectShape
#    named after its family and number.
made = []  # (family, how many were made)
category = DB.ElementId(DB.BuiltInCategory.OST_GenericModel)
with revit.Transaction("PT Tendons", log_errors=False):
    for family, found in results:
        count = 0
        for tendon in found:
            points = [(x, y, level_height + z) for x, y, z in tendon.points]
            try:
                solid = make_solid(points)
            except Exception as error:
                problems.append("{} could not be made: {}".format(
                    tendon.name, error))
                continue
            shape = DB.DirectShape.CreateElement(doc, category)
            shape.SetShape(List[DB.GeometryObject]([solid]))
            shape.SetName(tendon.name)
            count += 1
        made.append((family, count))

# 7. Say how many tendons were made in each family, and list the problems.
summary = "Made " + ", ".join(
    "{} {} tendons".format(count, family.lower())
    for family, count in made) + "."
if drawing.units in (None, 0):
    summary += "\nThe DXF does not say its units, so it was read as mm."
if problems:
    forms.alert(summary,
                sub_msg="{} problems. Click 'Show details' to see them."
                .format(len(problems)),
                expanded="\n\n".join(problems))
else:
    forms.alert(summary)
