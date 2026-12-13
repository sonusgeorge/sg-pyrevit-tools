# -*- coding: utf-8 -*-
"""Makes a sheet for one placed cabinet: the cabinet goes in a Revit
Assembly, and the assembly gets four views, their dimensions and labels,
and a sheet.

An Assembly is a named group of elements that can have its own views and
sheet. Those views show only the elements in it, so no walls and no
other cabinets.

Which dimensions and labels there are, and what they should show, come from
cabinet.py. The sizes here say whether they are mm of the cabinet or mm
on paper.
"""

import math
import re

from pyrevit import DB, revit
from System.Collections.Generic import List

from sgtools import cabinet, millworkrevit
from sgtools.millworkrevit import MM_PER_FOOT, feet

# The scales to try, the largest first: 10 is 1:10. The imperial ones are
# 3", 1 1/2", 1", 3/4", 1/2" and 1/4" to the foot.
METRIC_SCALES = [5, 10, 20, 25, 50]
IMPERIAL_SCALES = [4, 8, 12, 16, 24, 48]

# The fourth view. It has no dimensions, so cabinet.py does not know it.
VIEW_3D = "3d"

# The title under each view on the sheet.
TITLES = {
    cabinet.FRONT_VIEW: "FRONT",
    cabinet.SIDE_VIEW: "SIDE SECTION",
    cabinet.PLAN_VIEW: "PLAN",
    VIEW_3D: "3D VIEW",
}

# The order the views go on the sheet. Revit numbers them 1 to 4 in it.
ORDER = [cabinet.FRONT_VIEW, cabinet.SIDE_VIEW, cabinet.PLAN_VIEW, VIEW_3D]

# How far the frame of a view lies outside the cabinet, in mm.
FRAME = 15.0

# How high the letters are, in mm. A larger sheet gets larger letters, so
# that a whole sheet is as easy to read on a screen as a small one. The
# limits are for the shorter side of the paper: up to 350 mm (A4 and A3)
# the first size, up to 500 (A2) the second, up to 700 (A1) the third, and
# above that (A0) the last. In inches: 3/32, 1/8, 3/16 and 1/4.
PAPER_LIMITS = [350, 500, 700]
METRIC_LETTERS = [2.5, 3.5, 5.0, 7.0]
IMPERIAL_LETTERS = [25.4 * inches
                    for inches in (3.0 / 32, 1.0 / 8, 3.0 / 16, 1.0 / 4)]

# In mm on paper, for letters of 2.5 mm. With larger letters these grow
# along: for letters of 5 mm they are twice as much.
LETTER = 2.5
ROW = 8.0      # from the cabinet to the first dimension line, and so on
TEXT = 5.0     # for the text of the line furthest out
NOTE = 6.0     # for the line of notes at the bottom of the sheet
ARROW = 10.0   # from the cabinet to the text of a label, for the arrow
LEG = 3.0      # the level part of that arrow, next to the text
BEYOND = 2.5   # how far the labels go on above and below the cabinet

# In mm on paper, for any letters:
TITLE = 16.0   # for the title under a view
BUBBLE = 13.0  # for the round number, which sticks out to the left
GAP = 8.0      # between two views, at least

# How high one line of text is, with its space: this times the letters.
LINE = 1.6

# How far the eye is from the cabinet in the 3D view, in feet. That view
# has no perspective, so it makes no difference to the size.
EYE = 50.0

# The largest difference allowed between a dimension and the size of the
# cabinet, in mm.
ALMOST = 0.01


class SheetProblem(Exception):
    """Something that stops the sheet, with a message for the user."""


# ---------------------------------------------------------------- one step

class StopOnError(DB.IFailuresPreprocessor):
    """Revit hands over the problems of a step here, before it shows its
    own error window. An error undoes the step. A warning may pass."""

    def __init__(self):
        self.messages = []

    def PreprocessFailures(self, failures):
        for failure in failures.GetFailureMessages():
            if failure.GetSeverity() != DB.FailureSeverity.Warning:
                self.messages.append(failure.GetDescriptionText())
        if self.messages:
            return DB.FailureProcessingResult.ProceedWithRollBack
        return DB.FailureProcessingResult.Continue


class Step(object):
    """A Transaction for use with 'with'. When Revit refuses the changes,
    it undoes them and raises SheetProblem with Revit's reason."""

    def __init__(self, doc, name):
        self.transaction = DB.Transaction(doc, name)
        self.errors = StopOnError()

    def __enter__(self):
        self.transaction.Start()
        options = self.transaction.GetFailureHandlingOptions()
        options.SetFailuresPreprocessor(self.errors)
        options.SetClearAfterRollback(True)
        self.transaction.SetFailureHandlingOptions(options)

    def __exit__(self, exception, _value, _traceback):
        if exception:
            self.transaction.RollBack()
        elif self.transaction.Commit() != DB.TransactionStatus.Committed:
            raise SheetProblem(" ".join(self.errors.messages)
                               or "Revit refused a change.")


# ---------------------------------------------------------------- finding

def only_member(doc, assembly):
    """The element in this assembly, if there is just one. Else None."""
    ids = list(assembly.GetMemberIds())
    return doc.GetElement(ids[0]) if len(ids) == 1 else None


def is_of_type(element, symbol):
    """True if this is a placed cabinet of this type."""
    return (isinstance(element, DB.FamilyInstance)
            and element.Symbol.Id == symbol.Id)


def find_sheet(doc, symbol):
    """The sheet this cabinet type already has, or None."""
    for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        assembly = doc.GetElement(sheet.AssociatedAssemblyInstanceId)
        if assembly and is_of_type(only_member(doc, assembly), symbol):
            return sheet
    return None


def cabinet_to_draw(doc, cabinets):
    """The cabinet to make the sheet from, out of these cabinets of one
    type. None if none of them can be used: a cabinet can't go in an
    assembly when it is in a group, or in an assembly with others.

    Equal assemblies share one type in Revit, and only one of them can
    have views. So if a cabinet of this type is alone in an assembly
    already, and that one can have views, it is used."""
    symbol = cabinets[0].Symbol
    for assembly in DB.FilteredElementCollector(doc).OfClass(DB.AssemblyInstance):
        member = only_member(doc, assembly)
        if is_of_type(member, symbol) and assembly.AllowsAssemblyViewCreation():
            return member
    nothing = DB.ElementId.InvalidElementId
    for placed in cabinets:
        if placed.GroupId == nothing and placed.AssemblyInstanceId == nothing:
            return placed
    return None


def directions(placed):
    """Where the cabinet stands and which way it is turned: x to its
    right, y to its back, z up.

    In this family Revit's FacingOrientation points to the back. It is
    used instead of GetTransform(), which leaves out that a cabinet is
    mirrored. x is worked out from the other two: in a mirrored cabinet
    it points the other way, and an assembly refuses that. A cabinet is
    the same on both sides, so it makes no difference."""
    axes = DB.Transform.Identity
    axes.Origin = placed.Location.Point
    axes.BasisY = placed.FacingOrientation
    axes.BasisZ = DB.XYZ.BasisZ
    axes.BasisX = axes.BasisY.CrossProduct(axes.BasisZ)
    return axes


def title_blocks(doc):
    """The title blocks loaded in the project: {name: type}."""
    found = {}
    types = DB.FilteredElementCollector(doc).OfCategory(
        DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType()
    for symbol in types:
        name = DB.Element.Name.GetValue(symbol)
        if name != symbol.FamilyName:
            name = "{0}: {1}".format(symbol.FamilyName, name)
        found[name] = symbol
    return found


def free_number(number, used):
    """This sheet number, or the next one that is not used yet: A101,
    A102, and so on. A number that does not end in digits gets -1, -2."""
    start, digits = re.match(r"(.*?)(\d*)$", number).groups()
    if not digits:
        start, digits = number + "-", "0"
    while number in used:
        # zfill puts back the zeros at the front: 009 becomes 010.
        digits = str(int(digits) + 1).zfill(len(digits))
        number = start + digits
    return number


# ---------------------------------------------------------------- on paper

def widest_gap(places, start, end):
    """The largest empty stretch between these places, from start to end.
    If it is less than half of the whole, the places are not a border but
    something like a grid, and the whole stretch counts as empty."""
    places = sorted([start, end] + [p for p in places if start < p < end])
    first, last = max(zip(places, places[1:]),
                      key=lambda gap: gap[1] - gap[0])
    if last - first < (end - start) / 2:
        return start, end
    return first, last


def lines_of(family_doc):
    """The ends of every straight line drawn in a family, in feet."""
    found = []
    for line in DB.FilteredElementCollector(family_doc).OfClass(DB.CurveElement):
        curve = line.GeometryCurve
        if isinstance(curve, DB.Line):
            found.append((curve.GetEndPoint(0), curve.GetEndPoint(1)))
    return found


def title_block_on(sheet):
    """The title block that was placed on this sheet."""
    return DB.FilteredElementCollector(sheet.Document, sheet.Id).OfCategory(
        DB.BuiltInCategory.OST_TitleBlocks).FirstElement()


def free_area(sheet):
    """The empty part of a sheet's title block, in mm on paper:
    (left, bottom, right, top).

    Long lines divide a title block into a border, a strip with text and
    the empty part, which is the widest. 'Long' is more than half the
    sheet. Without such lines the whole sheet counts as empty.

    A placed title block doesn't give its lines, so this opens its family
    out of sight, reads them and closes it again without saving. Revit
    allows that only between two Steps, not during one."""
    doc = sheet.Document
    block = title_block_on(sheet)
    box = block.get_BoundingBox(sheet)
    left, right = box.Min.X, box.Max.X
    bottom, top = box.Min.Y, box.Max.Y

    lines = []
    if block.Symbol.Family.IsEditable:
        family_doc = doc.EditFamily(block.Symbol.Family)
        try:
            lines = lines_of(family_doc)
        finally:
            family_doc.Close(False)
    upright, level = [], []  # the x of vertical lines, the y of horizontal ones
    for start, end in lines:
        wide, high = abs(end.X - start.X), abs(end.Y - start.Y)
        if high > (top - bottom) / 2 and wide < high / 1000:
            upright.append(start.X)
        elif wide > (right - left) / 2 and high < wide / 1000:
            level.append(start.Y)
    left, right = widest_gap(upright, left, right)
    bottom, top = widest_gap(level, bottom, top)
    return [side * MM_PER_FOOT for side in (left, bottom, right, top)]


def layout(outside, room, scale):
    """Where the four views go at this scale, in mm on paper. The front
    stands above the plan, and the side section above the 3D view.

    'outside' is the space the cabinet takes, from cabinet.py. 'room' is
    the paper needed next to it for the dimensions and the labels:
    {(view, side): mm}. Returns (total width, total height, {view: (x, y)
    of the middle of the cabinet}), measured from the bottom left corner
    of the four views together."""
    width, depth, height = [(last - first) / scale for first, last in outside]

    def most(side, *views):
        """The most paper one of these views needs on this side."""
        return max(room.get((view, side), 0) for view in views)

    front, side, plan = (cabinet.FRONT_VIEW, cabinet.SIDE_VIEW,
                         cabinet.PLAN_VIEW)
    # The 3D view looks down from a corner, at half the scale.
    corner = (width + depth) * math.sqrt(0.5) / 2
    tall = height * math.sqrt(2.0 / 3) / 2 + corner * math.sqrt(1.0 / 3)

    first_left = BUBBLE + most("left", front, plan)
    first = first_left + width + most("right", front, plan)
    second_left = BUBBLE + most("left", side)
    second = max(second_left + depth + most("right", side), BUBBLE + corner)
    upper_below = most("below", front, side) + TITLE
    upper = upper_below + height + most("above", front, side)
    lower_below = most("below", plan) + TITLE
    lower = max(lower_below + depth + most("above", plan), TITLE + tall)

    first_middle = first_left + width / 2
    upper_middle = lower + GAP + upper_below + height / 2
    return first + GAP + second, lower + GAP + upper, {
        front: (first_middle, upper_middle),
        plan: (first_middle, lower_below + depth / 2),
        side: (first + GAP + second_left + depth / 2, upper_middle),
        VIEW_3D: (first + GAP + (BUBBLE + second) / 2, TITLE + tall / 2),
    }


def choose_scale(outside, room_needed, area, scales):
    """The first scale at which the four views fit in this area, with
    their layout: (scale, layout, True). If none fits, the last one, with
    False. 'room_needed' is a function that gives the room for the
    dimensions and the labels at a scale."""
    left, bottom, right, top = area
    for scale in scales:
        placing = layout(outside, room_needed(scale), scale)
        if placing[0] <= right - left and placing[1] <= top - bottom:
            return scale, placing, True
    return scale, placing, False


# ---------------------------------------------------------------- text

def size_of_text(text_type):
    """How high the letters of a text or dimension style are, in mm."""
    return text_type.get_Parameter(
        DB.BuiltInParameter.TEXT_SIZE).AsDouble() * MM_PER_FOOT


def text_width(text, size):
    """About how wide a text is on paper, in mm. A capital is about as
    wide as it is high, a digit 0.8 of that, and a space or a mark 0.5."""
    return size * sum(1.0 if sign.isalpha() else
                      0.8 if sign.isdigit() else 0.5 for sign in text)


def letter_size(sheet, imperial):
    """How high the letters on this sheet should be, in mm. That depends
    on the shorter side of the paper."""
    block = title_block_on(sheet)
    shorter = min(block.get_Parameter(size).AsDouble() * MM_PER_FOOT
                  for size in (DB.BuiltInParameter.SHEET_WIDTH,
                               DB.BuiltInParameter.SHEET_HEIGHT))
    passed = len([limit for limit in PAPER_LIMITS if shorter > limit])
    return (IMPERIAL_LETTERS if imperial else METRIC_LETTERS)[passed]


def style_for(doc, kind, letter, imperial):
    """The tool's own text or dimension style for letters of this size,
    such as Cabinet Sheet 5 mm. If the project doesn't have it yet, it is
    made: a copy of the style Revit uses now, with another letter size.
    The styles of the project itself stay as they are.

    'kind' says which: a member of DB.ElementTypeGroup."""
    name = "Cabinet Sheet {0}{1}".format(
        cabinet.cut_text(letter, imperial), "" if imperial else " mm")
    current = doc.GetElement(doc.GetDefaultElementTypeId(kind))
    if current is None:
        raise SheetProblem("The project has no text or dimension style to "
                           "start from.")
    for style in DB.FilteredElementCollector(doc).OfClass(current.GetType()):
        if DB.Element.Name.GetValue(style) == name:
            return style
    style = current.Duplicate(name)
    style.get_Parameter(DB.BuiltInParameter.TEXT_SIZE).Set(feet(letter))
    return style


def note_text(doc, dimension_type):
    """The line of notes: the unit of the dimensions. A dimension style
    can have its own unit, or follow the project."""
    unit = dimension_type.GetUnitsFormatOptions()
    if unit.UseDefault:  # the style follows the project
        unit = doc.GetUnits().GetFormatOptions(DB.SpecTypeId.Length)
    return note_for(unit.GetUnitTypeId())


def note_for(unit):
    """The line of notes for this unit of length."""
    if unit == DB.UnitTypeId.Millimeters:
        return "ALL DIMENSIONS IN MM"
    return "ALL DIMENSIONS IN {0}".format(
        DB.LabelUtils.GetLabelForUnit(unit).upper())


# ---------------------------------------------------------------- the sheet

class SheetBuilder(object):
    """Makes the sheet of one placed cabinet. build() makes a new sheet, and
    rebuild() replaces what is on an old one. Both end with fill_sheet()."""

    def __init__(self, doc, placed, imperial):
        self.doc = doc
        self.placed = placed
        self.imperial = imperial
        self.scales = IMPERIAL_SCALES if imperial else METRIC_SCALES
        self.counts = millworkrevit.read_type(placed.Symbol)
        self.materials = millworkrevit.read_materials(placed.Symbol)
        self.outside = cabinet.outside(*self.counts)
        self.lines = cabinet.sheet_dimensions(*self.counts)
        self.labels = []  # filled in by choose_layout()
        # These three depend on the sheet, so choose_styles() fills them in.
        self.label_type = None
        self.dimension_type = None
        self.grow = 1.0  # how many times LETTER the letters are
        self.name = "{0} {1}".format(
            placed.Symbol.FamilyName, DB.Element.Name.GetValue(placed.Symbol))

        self.axes = directions(placed)
        self.assembly = None
        self.sheet = None
        self.views = {}  # {view name: view}

    def build(self, title_block):
        """Make everything. Returns (sheet, True if the views fit)."""
        self.make_assembly()
        sheets = DB.FilteredElementCollector(self.doc).OfClass(DB.ViewSheet)
        used = [sheet.SheetNumber for sheet in sheets]
        with Step(self.doc, "Cabinet sheet"):
            self.sheet = DB.AssemblyViewUtils.CreateSheet(
                self.doc, self.assembly.Id, title_block.Id)
            self.sheet.Name = self.name
            # Revit numbers the sheets of each assembly on their own, so
            # it would call every one of them A101.
            self.sheet.SheetNumber = free_number(self.sheet.SheetNumber, used)
        return self.fill_sheet()

    def rebuild(self, sheet):
        """Take the cabinet's views off its old sheet and make them again.
        The sheet itself stays, with its number, its title block and all
        that the user put on it. Returns the same as build()."""
        self.sheet = sheet
        if title_block_on(sheet) is None:
            raise SheetProblem("Sheet {0} has no title block.".format(
                sheet.SheetNumber))
        with Step(self.doc, "Take off the old views"):
            self.clear_sheet()
        self.make_assembly()
        with Step(self.doc, "Name the sheet again"):
            self.name_again()
        return self.fill_sheet()

    def clear_sheet(self):
        """Delete the cabinet's views on the sheet, with all that is drawn
        in them, and the old line of notes."""
        own = self.placed.AssemblyInstanceId
        for view_id in list(self.sheet.GetAllPlacedViews()):
            # Views of the project, which the user added, stay.
            view = self.doc.GetElement(view_id)
            if view.AssociatedAssemblyInstanceId == own:
                self.doc.Delete(view_id)
        units = DB.UnitUtils.GetValidUnits(DB.SpecTypeId.Length)
        old_notes = [note_for(unit) for unit in units]
        texts = DB.FilteredElementCollector(self.doc, self.sheet.Id).OfClass(
            DB.TextNote)
        for note in list(texts):
            if note.Text.strip() in old_notes:
                self.doc.Delete(note.Id)

    def name_again(self):
        """Call the sheet and the assembly after the type the cabinet has
        now. A name that the user made up stays."""
        family = self.placed.Symbol.FamilyName
        if self.sheet.Name.startswith(family):
            self.sheet.Name = self.name
        if (self.assembly.AssemblyTypeName.startswith(family)
                and self.name not in self.assembly_names()):
            self.assembly.AssemblyTypeName = self.name

    def assembly_names(self):
        """The names that the assemblies in the project have."""
        return [DB.Element.Name.GetValue(assembly_type) for assembly_type in
                DB.FilteredElementCollector(self.doc).OfClass(DB.AssemblyType)]

    def fill_sheet(self):
        """Make the views, with their dimensions and labels, and put them
        on the sheet. Returns (sheet, True if the views fit)."""
        left, bottom, right, top = free_area(self.sheet)
        with Step(self.doc, "Cabinet text styles"):
            self.choose_styles()
        note = NOTE * self.grow
        area = (left, bottom + note, right, top)  # the notes go below it
        scale, placing, fits = self.choose_layout(area)
        with Step(self.doc, "Cabinet views"):
            self.make_views(scale)
        with Step(self.doc, "Cabinet dimensions"):
            for line in self.lines:
                self.draw_dimension(*line)
        with Step(self.doc, "Cabinet labels"):
            self.draw_labels()
        with Step(self.doc, "Place the cabinet views"):
            self.place_views(area, placing)
            self.write(self.sheet, (left + GAP, bottom + note / 2),
                       note_text(self.doc, self.dimension_type))
        return self.sheet, fits

    def choose_styles(self):
        """The text and the dimension style that suit this sheet."""
        letter = letter_size(self.sheet, self.imperial)
        kinds = DB.ElementTypeGroup
        self.label_type = style_for(self.doc, kinds.TextNoteType, letter,
                                    self.imperial)
        self.dimension_type = style_for(self.doc, kinds.LinearDimensionType,
                                        letter, self.imperial)
        # The user may have changed the size in a style since the last
        # time, so look at what it is now.
        self.grow = max(size_of_text(self.label_type),
                        size_of_text(self.dimension_type)) / LETTER

    def choose_layout(self, area):
        """Choose the scale, and how the labels are written. Returns the
        same as choose_scale().

        It tries the labels with the material behind the thickness, and
        then with the material on a line of its own. The first are wider,
        the second are higher. The way that gives the larger drawings
        wins, and if that is the same, the first."""
        tries = []
        for own_line in (False, True):
            self.labels = cabinet.sheet_labels(
                *(self.counts + (self.imperial, self.materials, own_line)))
            found = choose_scale(self.outside, self.room_needed, area,
                                 self.scales)
            scale, _placing, fits = found
            # Fitting counts most. Then the scale: 5 is larger than 10, so
            # -scale turns that around.
            tries.append(((fits, -scale), self.labels, found))
        # Of equal ones, max() takes the first.
        _score, self.labels, found = max(tries, key=lambda one: one[0])
        return found

    def label_height(self):
        """How high a label is on paper, with its space, in mm. They all
        count as high as the one with the most lines."""
        lines = max(text.count("\n") + 1
                    for _view, _side, text, _point in self.labels)
        return lines * LINE * size_of_text(self.label_type)

    def make_assembly(self):
        """Put the cabinet in an assembly, unless it is in one already,
        and turn the assembly the way the cabinet stands."""
        self.assembly = self.doc.GetElement(self.placed.AssemblyInstanceId)
        if self.assembly is None:
            with Step(self.doc, "Cabinet assembly"):
                self.assembly = DB.AssemblyInstance.Create(
                    self.doc, List[DB.ElementId]([self.placed.Id]),
                    self.placed.Category.Id)
            # Revit can only name an assembly in a step after the one
            # that made it. A name that is taken stays with its owner.
            if self.name not in self.assembly_names():
                with Step(self.doc, "Name the assembly"):
                    self.assembly.AssemblyTypeName = self.name
        with Step(self.doc, "Turn the assembly"):
            self.assembly.SetTransform(self.axes)

    def make_views(self, scale):
        """The four views, each with a frame around the cabinet."""
        utils = DB.AssemblyViewUtils
        looking = DB.AssemblyDetailViewOrientation
        for name, orientation in [
                (cabinet.FRONT_VIEW, looking.ElevationFront),
                (cabinet.SIDE_VIEW, looking.DetailSectionB),
                (cabinet.PLAN_VIEW, looking.HorizontalDetail)]:
            self.views[name] = utils.CreateDetailSection(
                self.doc, self.assembly.Id, orientation)
        self.views[VIEW_3D] = utils.Create3DOrthographic(self.doc,
                                                         self.assembly.Id)
        marks = DB.ElementId(DB.BuiltInCategory.OST_Sections)
        for name, view in self.views.items():
            # A view template could lock the scale.
            view.ViewTemplateId = DB.ElementId.InvalidElementId
            view.DetailLevel = DB.ViewDetailLevel.Fine
            view.Scale = scale * 2 if name == VIEW_3D else scale
            view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION).Set(
                TITLES[name])
            if name == VIEW_3D:
                self.turn_3d(view)
                self.doc.Regenerate()  # so that the frame turns along
            else:
                # Each view shows marks where the other views look.
                view.SetCategoryHidden(marks, True)
            self.frame(view)

    def turn_3d(self, view):
        """Look at the cabinet from above its front right corner. Revit
        always looks from the same side of the project, so it would show
        the back of a cabinet that faces the other way."""
        axes = self.axes
        ahead = (axes.BasisY - axes.BasisX - axes.BasisZ).Normalize()
        right = ahead.CrossProduct(axes.BasisZ).Normalize()
        # A View3D needs a place for the eye, what is up, and what is ahead.
        view.SetOrientation(DB.ViewOrientation3D(
            axes.Origin - ahead * EYE, right.CrossProduct(ahead), ahead))

    def frame(self, view):
        """Crop the view just outside the cabinet."""
        box = view.CropBox
        to_view = box.Transform.Inverse
        xs, ys, zs = self.outside
        corners = [to_view.OfPoint(self.axes.OfPoint(
                       DB.XYZ(feet(x), feet(y), feet(z))))
                   for x in xs for y in ys for z in zs]
        across = [corner.X for corner in corners]
        up = [corner.Y for corner in corners]
        margin = feet(FRAME)
        # Z is how deep the view looks. That stays as it is.
        box.Min = DB.XYZ(min(across) - margin, min(up) - margin, box.Min.Z)
        box.Max = DB.XYZ(max(across) + margin, max(up) + margin, box.Max.Z)
        view.CropBox = box
        view.CropBoxActive = True
        view.CropBoxVisible = False

    def reference(self, plane, view):
        """What a dimension needs to hold on to a plane of the cabinet."""
        if plane == cabinet.FLOOR:
            found = self.lowest_face(view)
        else:
            found = self.placed.GetReferenceByName(plane)
        if found is None:
            raise SheetProblem(
                "The cabinet has no plane named {0}.".format(plane))
        return found

    def lowest_face(self, view):
        """The underside of the toe kick. The family has no plane with a
        name at the floor, so this takes its place."""
        options = DB.Options()
        options.ComputeReferences = True
        options.View = view
        lowest, found = None, None
        for part in self.placed.get_Geometry(options):
            if not isinstance(part, DB.GeometryInstance):
                continue
            # A cabinet stands upright, so down is down in the family too.
            for solid in part.GetSymbolGeometry():
                if not isinstance(solid, DB.Solid):
                    continue
                for face in solid.Faces:
                    if (isinstance(face, DB.PlanarFace)
                            and face.FaceNormal.Z < -0.99
                            and (lowest is None or face.Origin.Z < lowest)):
                        lowest, found = face.Origin.Z, face.Reference
        return found

    def draw_dimension(self, view_name, side, row, planes, values):
        """Draw one dimension line, and check what it shows."""
        view = self.views[view_name]
        references = DB.ReferenceArray()
        for plane in planes:
            references.Append(self.reference(plane, view))

        # The line starts outside the frame: below it, or left of it, and
        # so on. The frame is FRAME away from the cabinet.
        box = view.CropBox
        away = feet(row * ROW * self.grow * view.Scale - FRAME)
        x, y = box.Min.X, box.Min.Y
        direction = box.Transform.BasisX
        if side == "below":
            y = box.Min.Y - away
        elif side == "above":
            y = box.Max.Y + away
        else:
            direction = box.Transform.BasisY
            x = box.Min.X - away if side == "left" else box.Max.X + away
        start = box.Transform.OfPoint(DB.XYZ(x, y, 0))
        dimension = self.doc.Create.NewDimension(
            view, DB.Line.CreateBound(start, start + direction), references,
            self.dimension_type)

        # Revit can draw a wrong size without an error, so compare.
        self.doc.Regenerate()
        if dimension.NumberOfSegments:
            shown = [segment.Value for segment in dimension.Segments]
        else:
            shown = [dimension.Value]
        shown = [value * MM_PER_FOOT for value in shown]
        if len(shown) != len(values) or any(
                abs(a - b) > ALMOST for a, b in zip(shown, values)):
            raise SheetProblem("A dimension in the {0} view shows a wrong "
                               "size.".format(TITLES[view_name].lower()))
        self.move_narrow_text(dimension, direction, view.Scale,
                              upright=side in ("left", "right"))

    def move_narrow_text(self, dimension, direction, scale, upright):
        """Move a size that is wider than its own dimension to just
        outside it. In a row of sizes only the first and the last can
        move; one in the middle would land on its neighbour. The last of
        an upright row stays too: the layout keeps no room above it."""
        if dimension.NumberOfSegments:
            segments = list(dimension.Segments)
            ends = [(segments[0], -1), (segments[-1], 1)]
        else:
            ends = [(dimension, 1)]
        if upright:
            ends = [end for end in ends if end[1] == -1]
        for part, way in ends:
            space = part.Value * MM_PER_FOOT / scale
            width = text_width(part.ValueString,
                               size_of_text(self.dimension_type))
            if width > space:
                dimension.HasLeader = False  # no line back to the size
                part.TextPosition += direction * (
                    way * feet((space + width) / 2 * scale))

    def room_needed(self, scale):
        """The paper needed next to the cabinet for the dimensions and
        the labels at this scale, in mm: {(view, side): mm}."""
        needed = [(view, side, (row * ROW + TEXT) * self.grow)
                  for view, side, row, _planes, _values in self.lines]
        size = size_of_text(self.label_type)
        half = self.label_height() / 2
        for view, side, text, _point in self.labels:
            widest = max(text_width(line, size) for line in text.split("\n"))
            heights = self.label_heights(view, scale)
            needed += [
                (view, side, ARROW * self.grow + widest),
                (view, "above",
                 heights[0] + half - self.height_of(view, scale)),
                (view, "below", half - heights[-1])]
        room = {}
        for view, side, mm in needed:
            room[(view, side)] = max(room.get((view, side), 0), mm)
        return room

    def height_of(self, view, scale):
        """How high the cabinet is in this view, in mm on paper. In the
        plan that is its depth."""
        _width, depth, height = self.outside
        first, last = depth if view == cabinet.PLAN_VIEW else height
        return (last - first) / scale

    def label_heights(self, view, scale):
        """How high each label of this view stands, the highest first. In
        mm on paper, from the bottom of the cabinet.

        The labels are spread evenly, from a little above the cabinet to a
        little below it. So the first and the last arrow come in at a
        slope and don't hide in the lines of a panel. Where dimensions
        stand below the cabinet, the last label stays above them."""
        count = len([label for label in self.labels if label[0] == view])
        high = self.label_height()
        lowest = -BEYOND * self.grow
        if any(line[:2] == (view, "below") for line in self.lines):
            lowest = high / 2
        highest = self.height_of(view, scale) + BEYOND * self.grow
        # In a low cabinet they would touch. Then they go on further up.
        step = max((highest - lowest) / max(count - 1, 1), high)
        return [lowest + step * number for number in reversed(range(count))]

    def draw_labels(self):
        """Write the labels in one column for each view, with an arrow
        from each to its panel."""
        for name, view in self.views.items():
            box = view.CropBox
            to_view = box.Transform.Inverse
            column = []
            for label_view, side, text, (x, y, z) in self.labels:
                if label_view == name:
                    point = self.axes.OfPoint(
                        DB.XYZ(feet(x), feet(y), feet(z)))
                    column.append((to_view.OfPoint(point), side, text))
            if not column:
                continue
            # The highest on the paper first, so that no arrows cross.
            column.sort(key=lambda label: -label[0].Y)

            paper = MM_PER_FOOT / view.Scale  # from feet to mm on paper
            bottom = (box.Min.Y + feet(FRAME)) * paper  # of the cabinet
            heights = self.label_heights(name, view.Scale)
            # From the frame, which is FRAME away from the cabinet.
            away = feet(ARROW * self.grow * view.Scale - FRAME)
            for (end, side, text), height in zip(column, heights):
                left = side == "left"
                x = box.Min.X - away if left else box.Max.X + away
                # A text on the left ends at x, one on the right starts there.
                note = self.write(
                    view, (x * paper, bottom + height), text,
                    DB.HorizontalTextAlignment.Right if left
                    else DB.HorizontalTextAlignment.Left)
                self.draw_arrow(view, note, end, left)

    def draw_arrow(self, view, note, end, left):
        """Draw the arrow of a label: level next to the text, then at a
        slope to 'end', a point on the crop of the view. 'left' is True
        for a text on the left of the cabinet."""
        # The arrow starts half way up the text. (The spelling is Revit's.)
        note.LeaderLeftAttachment = DB.LeaderAtachement.Midpoint
        note.LeaderRightAttachment = DB.LeaderAtachement.Midpoint
        arrow = note.AddLeader(
            DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R if left
            else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L)
        self.doc.Regenerate()  # so that Revit knows where it starts
        to_model = view.CropBox.Transform
        start = to_model.Inverse.OfPoint(arrow.Anchor)
        leg = feet(LEG * self.grow * view.Scale) * (1 if left else -1)
        arrow.Elbow = to_model.OfPoint(DB.XYZ(start.X + leg, start.Y, 0))
        arrow.End = to_model.OfPoint(DB.XYZ(end.X, end.Y, 0))

    def write(self, view, place, text,
              alignment=DB.HorizontalTextAlignment.Left):
        """Put a text in a view or on the sheet. 'place' is (x, y) in mm
        on paper. Returns the text note."""
        options = DB.TextNoteOptions(self.label_type.Id)
        options.HorizontalAlignment = alignment
        options.VerticalAlignment = DB.VerticalTextAlignment.Middle
        x, y = [feet(mm) * view.Scale for mm in place]
        point = DB.XYZ(x, y, 0)
        if view.Id != self.sheet.Id:
            point = view.CropBox.Transform.OfPoint(point)
        return DB.TextNote.Create(self.doc, view.Id, point, text, options)

    def place_views(self, area, placing):
        """Put the views on the sheet, spread over the free area."""
        left, bottom, right, top = area
        total_width, total_height, middles = placing
        # The paper that is left over goes in three equal parts: before,
        # between and after the two views next to each other. The same
        # for the two above each other.
        across = (right - left - total_width) / 3
        up = (top - bottom - total_height) / 3
        if across < 0:  # too wide: let it stick out the same on both sides
            left, across = left + across * 1.5, 0
        if up < 0:
            bottom, up = bottom + up * 1.5, 0
        self.doc.Regenerate()
        for name in ORDER:
            view = self.views[name]
            x, y = middles[name]
            x += across * (2 if name in (cabinet.SIDE_VIEW, VIEW_3D) else 1)
            y += up * (2 if name in (cabinet.FRONT_VIEW, cabinet.SIDE_VIEW)
                       else 1)
            middle = DB.XYZ(feet(left + x), feet(bottom + y), 0)
            if name != VIEW_3D:
                # Revit places a view by the middle of all it shows, the
                # dimensions too. This moves it so that the cabinet is in
                # the middle, and the front and the plan line up.
                box, shown = view.CropBox, view.Outline
                middle -= DB.XYZ(
                    (box.Min.X + box.Max.X) / 2 / view.Scale
                    - (shown.Min.U + shown.Max.U) / 2,
                    (box.Min.Y + box.Max.Y) / 2 / view.Scale
                    - (shown.Min.V + shown.Max.V) / 2, 0)
            DB.Viewport.Create(self.doc, self.sheet.Id, view.Id, middle)


def make_sheet(doc, placed, title_block, imperial):
    """Make the sheet for this cabinet, as one Undo. Returns (sheet, True
    if the views fit on it). If anything goes wrong, nothing is left
    behind, and the error goes on to the caller."""
    with revit.TransactionGroup("Cabinet sheet", doc=doc, log_errors=False):
        return SheetBuilder(doc, placed, imperial).build(title_block)


def make_again(doc, sheet, imperial):
    """Bring an old sheet up to date with its cabinet, as one Undo. Returns
    the same as make_sheet(). If anything goes wrong, the old sheet stays
    as it was, and the error goes on to the caller."""
    assembly = doc.GetElement(sheet.AssociatedAssemblyInstanceId)
    placed = only_member(doc, assembly)
    with revit.TransactionGroup("Cabinet sheet again", doc=doc,
                                log_errors=False):
        return SheetBuilder(doc, placed, imperial).rebuild(sheet)


# ---------------------------------------------------------------- checking

def is_out_of_date(sheet, symbol, imperial):
    """True if a label on this sheet shows another thickness or material
    than the cabinet has now, or if its arrow ends outside its panel. Then
    the type has changed since the sheet was made, or the cabinet was
    moved or turned: Revit leaves the views of an assembly where they were.

    Only texts in the form of a label count, such as SHELF (20 MM THICK)
    or SHELF (20 MM THICK, PLYWOOD). Other texts, and labels the user took
    away, are fine."""
    doc = sheet.Document
    counts = millworkrevit.read_type(symbol)
    materials = millworkrevit.read_materials(symbol)
    # split() and join() put the lines of a label on one line.
    texts = [" ".join(label[2].split()) for label in
             cabinet.sheet_labels(*(counts + (imperial, materials)))]
    boxes = cabinet.panel_boxes(*counts)
    assembly = doc.GetElement(sheet.AssociatedAssemblyInstanceId)
    to_cabinet = assembly.GetTransform().Inverse

    def is_inside(end, view, panels):
        """True if this point is in one of the panels, as seen on paper."""
        point = to_cabinet.OfPoint(end)
        point = [mm * MM_PER_FOOT for mm in (point.X, point.Y, point.Z)]
        # What the paper shows: y and z in the side section, x and y in
        # the plan.
        seen = (1, 2) if view == cabinet.SIDE_VIEW else (0, 1)
        return any(all(boxes[panel][i][0] <= point[i] <= boxes[panel][i][1]
                       for i in seen)
                   for panel in panels if panel in boxes)

    for view_id in sheet.GetAllPlacedViews():
        for note in DB.FilteredElementCollector(doc, view_id).OfClass(DB.TextNote):
            text = " ".join(note.Text.split())
            for view, _side, part, panels in cabinet.LABELS:
                if not cabinet.is_label(text, part):
                    continue
                if text not in texts or not all(
                        is_inside(arrow.End, view, panels)
                        for arrow in note.GetLeaders()):
                    return True
    return False
