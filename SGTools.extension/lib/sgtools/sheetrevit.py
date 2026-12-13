# -*- coding: utf-8 -*-
"""Makes the sheets for one placed cabinet: the cabinet goes in a Revit
Assembly, and the assembly gets six views, their dimensions and labels,
and one or two sheets.

An Assembly is a named group of elements that can have its own views and
sheets. Those views show only the elements in it, so no walls and no
other cabinets.

What is drawn, measured and written comes from cabinet.py. This file
decides where it goes on the paper, and asks Revit to draw it. The sizes
here say whether they are mm of the cabinet or mm on paper.
"""

import re

from pyrevit import DB, revit
from System.Collections.Generic import List

from sgtools import cabinet, millworkrevit
from sgtools.millworkrevit import MM_PER_FOOT, feet

# The scales to try, the largest first: 10 is 1:10. The imperial ones are
# 3", 1 1/2", 1", 3/4", 1/2" and 1/4" to the foot.
METRIC_SCALES = [5, 10, 20, 25, 50]
IMPERIAL_SCALES = [4, 8, 12, 16, 24, 48]

# The title under each view on the sheet.
TITLES = {
    cabinet.FRONT_VIEW: "FRONT",
    cabinet.PLAN_VIEW: "PLAN (FROM ABOVE)",
    cabinet.VIEW_3D: "3D VIEW",
    cabinet.SECTION_A: "SECTION A (FRONT)",
    cabinet.SECTION_B: "SECTION B (SIDE)",
    cabinet.SECTION_C: "SECTION C (PLAN)",
}

# A title that only sheets from before version 0.6 have.
OLD_TITLE = "SIDE SECTION"

# How Revit has to look at the cabinet for each flat view.
LOOKING = {
    cabinet.FRONT_VIEW: DB.AssemblyDetailViewOrientation.ElevationFront,
    cabinet.PLAN_VIEW: DB.AssemblyDetailViewOrientation.ElevationTop,
    cabinet.SECTION_A: DB.AssemblyDetailViewOrientation.DetailSectionA,
    cabinet.SECTION_B: DB.AssemblyDetailViewOrientation.DetailSectionB,
    cabinet.SECTION_C: DB.AssemblyDetailViewOrientation.HorizontalDetail,
}

# Short names for the lists below, so that they look like the sheet.
F, P, V = cabinet.FRONT_VIEW, cabinet.PLAN_VIEW, cabinet.VIEW_3D
A, B, C = cabinet.SECTION_A, cabinet.SECTION_B, cabinet.SECTION_C

# The ways to arrange the views on a sheet. Each one is a list of rows, the
# top row first. The first that fits is used.
VIEWS_SHEET = [[[F, V], [P, None]], [[F], [P], [V]], [[F, P, V]]]
SECTIONS_SHEET = [[[A, B], [C, None]], [[A, B, C]], [[A], [C], [B]]]
ONE_SHEET = [[[F, A, B], [P, C, V]], [[F, A], [P, C], [V, B]]]

# The ways to share the views over sheets: all on one sheet, or on two.
# With each sheet comes what is added to its name.
SHARINGS = [
    [(ONE_SHEET, "")],
    [(VIEWS_SHEET, " - VIEWS"), (SECTIONS_SHEET, " - SECTIONS")],
]

# The order the views go on a sheet. Revit numbers them 1, 2, 3 in it.
ORDER = [F, P, V, A, B, C]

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
ARROW = 9.0    # from the cabinet to the text of a label, for the arrow
LEG = 3.0      # the level part of an arrow that is not straight
INSIDE = 4.0   # how far the arrow goes into its panel
MARK = 2.5     # how far the line of a section sticks out of the cabinet
MARK_TEXT = 4.5  # from the cabinet to the middle of the letter A, B or C
MARK_ROOM = 6.0  # for that line and letter together

# In mm on paper, for any letters:
TITLE = 16.0   # for the title under a view
BUBBLE = 13.0  # for the round number, which sticks out to the left
GAP = 8.0      # between two views, at least

# How high one line of text is, with its space: this times the letters.
LINE = 1.62

# How a cut panel looks: a light grey (0 is black, 255 is white), and lines
# of this weight (Revit has 1 to 16).
CUT_GREY = 200
CUT_WEIGHT = 4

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


def own_views(sheet):
    """The views on a sheet that belong to the same assembly as the sheet.
    Other views were added by the user."""
    doc = sheet.Document
    views = [doc.GetElement(view_id) for view_id in sheet.GetAllPlacedViews()]
    return [view for view in views if view.AssociatedAssemblyInstanceId
            == sheet.AssociatedAssemblyInstanceId]


def find_sheets(doc, symbol):
    """The sheets this cabinet type already has, in the order of their
    numbers. Empty if it has none.

    The user can give the assembly more sheets, such as one with only a
    schedule. Those don't count, unless no sheet has a view."""
    found = []
    for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        assembly = doc.GetElement(sheet.AssociatedAssemblyInstanceId)
        if assembly and is_of_type(only_member(doc, assembly), symbol):
            found.append(sheet)
    found.sort(key=lambda sheet: sheet.SheetNumber)
    return [sheet for sheet in found if own_views(sheet)] or found[:1]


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


class Cell(object):
    """The paper that one view needs, in mm: the width and the height of
    the cabinet, and the room on its four sides for dimensions, marks and
    labels."""

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.room = {"left": 0.0, "right": 0.0, "above": 0.0, "below": 0.0}

    def need(self, side, mm):
        """Keep at least this much room on this side."""
        self.room[side] = max(self.room[side], mm)

    def high(self):
        """The whole height, with the title."""
        return (TITLE + self.room["below"] + self.height
                + self.room["above"])


def layout(rows, cells, area):
    """Put the views of one sheet in rows and columns, like a table.

    'rows' is one of the ways in VIEWS_SHEET and so on, 'cells' is {view:
    Cell}, and 'area' is (left, bottom, right, top) on the sheet. Returns
    (True if it fits, {view: (x, y) of the middle of the cabinet}).

    In a column the cabinets start at the same left edge, and in a row they
    stand on the same line. So the front stands right above the plan. The
    3D view does not have to line up: if it is alone in its column, it goes
    half way up the sheet."""
    left, bottom, right, top = area
    columns = [[view for view in column if view] for column in zip(*rows)]
    alone = [column[0] for column in columns
             if column == [cabinet.VIEW_3D] and len(rows) > 1]
    rows = [[view for view in row if view and view not in alone]
            for row in rows]
    rows = [row for row in rows if row]

    def most(side, views):
        """The most room one of these views needs on this side."""
        return max(cells[view].room[side] for view in views)

    wides = [BUBBLE + most("left", column)
             + max(cells[view].width + cells[view].room["right"]
                   for view in column) for column in columns]
    highs = [TITLE + most("below", row)
             + max(cells[view].height + cells[view].room["above"]
                   for view in row) for row in rows]

    # The paper that is left over is shared out equally: before, between and
    # after the views. If there is too little, the views stick out the same
    # on both sides.
    spare_across = (right - left) - sum(wides) - GAP * (len(wides) - 1)
    spare_up = (top - bottom) - sum(highs) - GAP * (len(highs) - 1)
    fits = (spare_across >= 0 and spare_up >= 0
            and all(cells[view].high() <= top - bottom for view in alone))
    across = max(spare_across, 0) / (len(wides) + 1)
    up = max(spare_up, 0) / (len(highs) + 1)

    middle_x, middle_y = {}, {}
    x = left + across + min(spare_across, 0) / 2
    for column, wide in zip(columns, wides):
        for view in column:
            middle_x[view] = (x + BUBBLE + most("left", column)
                              + cells[view].width / 2)
        x += wide + GAP + across
    y = bottom + up + min(spare_up, 0) / 2
    for row, high in reversed(list(zip(rows, highs))):  # the lowest first
        for view in row:
            middle_y[view] = (y + TITLE + most("below", row)
                              + cells[view].height / 2)
        y += high + GAP + up
    for view in alone:
        cell = cells[view]
        middle_y[view] = ((bottom + top - cell.high()) / 2 + TITLE
                          + cell.room["below"] + cell.height / 2)
    return fits, dict((view, (middle_x[view], middle_y[view]))
                      for view in middle_x)


# ---------------------------------------------------------------- labels

class Label(object):
    """One label in one view, in mm on paper. Heights are measured from the
    bottom of the cabinet, and 'across' from its left edge.

    'low' and 'high' are the heights between which the arrow may end: the
    panel, as seen on paper. 'top' is the top of the text. The arrow starts
    at the first line of the text, or at the last if 'at_last' is True."""

    def __init__(self, text, box, inside, line):
        (left, right), (self.low, self.high) = box
        self.text = text
        self.across = max((left + right) / 2, right - inside)
        self.line = line  # how high one line of text is
        self.tall = line * (text.count("\n") + 1)
        self.top = 0.0
        self.at_last = False

    def arrow_height(self):
        """The height of the line of text that the arrow starts from."""
        if self.at_last:
            return self.top - self.tall + self.line / 2
        return self.top - self.line / 2

    def stand_at(self, height):
        """Put the text so that its arrow starts at this height."""
        self.top += height - self.arrow_height()

    def end(self):
        """The height where the arrow ends. Level with the text if the panel
        is there, or else half way up the panel."""
        height = self.arrow_height()
        if self.low <= height <= self.high:
            return height
        return (self.low + self.high) / 2

    def choices(self):
        """The heights the arrow could have, the highest first. On a thin
        panel only its middle, on a large one a choice for every mm."""
        low, high = self.low + self.line / 2, self.high - self.line / 2
        if high - low < self.line:
            return [(self.low + self.high) / 2]
        return [high - step for step in range(int(high - low) + 1)]


def arrange(labels, height, marks):
    """Give every label of one view its place, so that the arrows are
    straight where they can be and the texts don't touch.

    'height' is how high the cabinet is on paper, and 'marks' are heights
    that an arrow should not be near: the section letters, and thin panels,
    because an arrow level with a shelf seems to point at the shelf."""
    if not labels:
        return

    def free_space(label, placed):
        """The space between this label and the nearest thing it could
        touch. Below zero they touch."""
        bottom = label.top - label.tall
        spaces = [height - label.top, bottom]
        for other in placed:
            spaces.append(max(other.top - other.tall - label.top,
                              bottom - other.top))
        for mark in marks:
            spaces.append(abs(label.arrow_height() - mark) - label.line / 2)
        return min(spaces)

    # The labels of thin panels go first: they have no choice. A large
    # panel, such as a door, then takes the widest place that is left.
    placed = []
    for label in sorted(labels, key=lambda one: one.high - one.low):
        best = None
        for at_last in (False, True):
            label.at_last = at_last
            for choice in label.choices():
                label.stand_at(choice)
                space = free_space(label, placed)
                if best is None or space > best[0]:
                    best = (space, choice, at_last)
            if best[0] >= 0:
                break  # no need to try the last line of the text
        _space, choice, label.at_last = best
        label.stand_at(choice)
        placed.append(label)
    # A text at a thin panel may stick out of the cabinet by one letter.
    push_apart(placed, height, labels[0].line / LINE)


def middle_of(group):
    """The middle one of the places in a group of push_apart()."""
    return sorted(place for place, _label, _above in group)[len(group) // 2]


def push_apart(labels, height, spare):
    """Move texts that touch just far enough apart. As many as possible
    stay where they are, and keep a straight arrow."""
    labels.sort(key=lambda label: -label.top)
    # Slide all the texts up in your mind, each by the height of the texts
    # above it. Texts that do not touch are then still in the right order,
    # and texts that touch are not. Those go in a group together, and the
    # whole group takes the place of the one in its middle.
    groups = []  # of (place, label, height of the texts above it)
    above = 0.0
    for label in labels:
        groups.append([(label.top + above, label, above)])
        above += label.tall
        while len(groups) > 1 and middle_of(groups[-1]) > middle_of(groups[-2]):
            last = groups.pop()
            groups[-1] += last
    # They all stay between the top and the bottom of the cabinet. If there
    # is too much text for that, it sticks out the same on both sides.
    highest, lowest = height + spare, above - spare
    if lowest > highest:
        highest = lowest = (highest + lowest) / 2
    for group in groups:
        place = max(lowest, min(middle_of(group), highest))
        for _place, label, before in group:
            label.top = place - before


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


def one_decimal(doc, style):
    """Let a dimension style show tenths of a mm, so 187.5 and not 188. Only
    in a project in mm, and only if nobody chose a unit in the style yet."""
    unit = doc.GetUnits().GetFormatOptions(
        DB.SpecTypeId.Length).GetUnitTypeId()
    if (unit == DB.UnitTypeId.Millimeters
            and style.GetUnitsFormatOptions().UseDefault):
        options = DB.FormatOptions(unit)
        options.Accuracy = 0.1
        options.SuppressTrailingZeros = True  # 600 and not 600.0
        style.SetUnitsFormatOptions(options)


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
    """Makes the sheets of one placed cabinet. build() makes new sheets, and
    rebuild() replaces what is on old ones. Both end with fill_sheets()."""

    def __init__(self, doc, placed, imperial):
        self.doc = doc
        self.placed = placed
        self.imperial = imperial
        self.scales = IMPERIAL_SCALES if imperial else METRIC_SCALES
        self.counts = millworkrevit.read_type(placed.Symbol)
        self.materials = millworkrevit.read_materials(placed.Symbol)
        self.outside = cabinet.outside(*self.counts)
        self.boxes = cabinet.panel_boxes(*self.counts)
        self.lines = cabinet.sheet_dimensions(*self.counts)
        self.marks = cabinet.cut_marks(*self.counts)
        self.name = "{0} {1}".format(
            placed.Symbol.FamilyName, DB.Element.Name.GetValue(placed.Symbol))

        # These depend on the sheet. choose_styles() fills in the first
        # three, and choose_layout() the other two.
        self.label_type = None
        self.dimension_type = None
        self.grow = 1.0  # how many times LETTER the letters are
        self.scale_of = {}  # {view name: its scale}
        self.labels = {}  # {view name: its Labels}

        self.axes = directions(placed)
        self.assembly = None
        self.sheets = []
        self.views = {}  # {view name: view}

    # ------------------------------------------------ the sheets

    def build(self, title_block):
        """Make everything. Returns (sheets, True if the views fit)."""
        self.make_assembly()
        with Step(self.doc, "Cabinet sheet"):
            self.add_sheet(title_block.Id)
        return self.fill_sheets()

    def rebuild(self, sheets):
        """Take the cabinet's views off its old sheets and make them again.
        The sheets themselves stay, with their numbers, their title blocks
        and all that the user put on them. Returns the same as build()."""
        self.sheets = list(sheets)
        for sheet in self.sheets:
            if title_block_on(sheet) is None:
                raise SheetProblem("Sheet {0} has no title block.".format(
                    sheet.SheetNumber))
        with Step(self.doc, "Take off the old views"):
            for sheet in self.sheets:
                self.clear_sheet(sheet)
        self.make_assembly()
        with Step(self.doc, "Name the assembly again"):
            # A name that the user made up stays.
            if (self.assembly.AssemblyTypeName.startswith(
                    self.placed.Symbol.FamilyName)
                    and self.name not in self.assembly_names()):
                self.assembly.AssemblyTypeName = self.name
        return self.fill_sheets()

    def add_sheet(self, title_block_id):
        """Add one more sheet to the assembly, with the next free number."""
        used = [sheet.SheetNumber for sheet in
                DB.FilteredElementCollector(self.doc).OfClass(DB.ViewSheet)]
        sheet = DB.AssemblyViewUtils.CreateSheet(
            self.doc, self.assembly.Id, title_block_id)
        # Revit numbers the sheets of each assembly on their own, so it
        # would call the first of every one of them A101. The second sheet
        # of a cabinet takes the next number after the first.
        first = self.sheets[0] if self.sheets else sheet
        sheet.SheetNumber = free_number(first.SheetNumber, used)
        sheet.Name = self.name
        self.sheets.append(sheet)

    def clear_sheet(self, sheet):
        """Delete the cabinet's views on a sheet, with all that is drawn in
        them, and the old line of notes. Views of the project, which the
        user added, stay."""
        for view in own_views(sheet):
            self.doc.Delete(view.Id)
        units = DB.UnitUtils.GetValidUnits(DB.SpecTypeId.Length)
        old_notes = [note_for(unit) for unit in units]
        texts = DB.FilteredElementCollector(self.doc, sheet.Id).OfClass(
            DB.TextNote)
        for note in list(texts):
            if note.Text.strip() in old_notes:
                self.doc.Delete(note.Id)

    def is_empty(self, sheet):
        """True if there is nothing on this sheet but its title block. The
        list of revisions that many title blocks have is part of it."""
        title_blocks_id = DB.ElementId(DB.BuiltInCategory.OST_TitleBlocks)
        for element in DB.FilteredElementCollector(self.doc, sheet.Id):
            if element.OwnerViewId != sheet.Id or not element.Category:
                continue  # not something you see on the sheet
            if isinstance(element, DB.ScheduleSheetInstance):
                if element.IsTitleblockRevisionSchedule:
                    continue
            if element.Category.Id != title_blocks_id:
                return False
        return True

    def assembly_names(self):
        """The names that the assemblies in the project have."""
        return [DB.Element.Name.GetValue(assembly_type) for assembly_type in
                DB.FilteredElementCollector(self.doc).OfClass(DB.AssemblyType)]

    def fill_sheets(self):
        """Make the views, with their dimensions and labels, and put them on
        the sheets. Returns (sheets, True if the views fit)."""
        with Step(self.doc, "Cabinet text styles"):
            self.choose_styles()
        note = NOTE * self.grow  # the line of notes goes below the views
        areas = []
        for sheet in self.sheets:
            left, bottom, right, top = free_area(sheet)
            areas.append((left, bottom + note, right, top))
        fits, pages = self.choose_layout(areas)

        with Step(self.doc, "The sheets of the cabinet"):
            while len(self.sheets) < len(pages):
                self.add_sheet(title_block_on(self.sheets[0]).GetTypeId())
                areas.append(areas[0])
            # There can be a sheet too many when the sheets are made again.
            # If the user put something on it, it stays.
            for sheet in self.sheets[len(pages):]:
                if self.is_empty(sheet):
                    self.doc.Delete(sheet.Id)
            self.sheets = self.sheets[:len(pages)]
            for sheet, (addition, _middles) in zip(self.sheets, pages):
                # A name that the user made up stays.
                if sheet.Name.startswith(self.placed.Symbol.FamilyName):
                    sheet.Name = self.name + addition
        with Step(self.doc, "Cabinet views"):
            self.make_views()
        with Step(self.doc, "Cabinet dimensions"):
            for line in self.lines:
                self.draw_dimension(*line)
        with Step(self.doc, "Cabinet labels"):
            self.draw_lines()
            for view_name, labels in self.labels.items():
                for label in labels:
                    self.draw_label(self.views[view_name], label)
        with Step(self.doc, "Place the cabinet views"):
            for sheet, area, (_addition, middles) in zip(
                    self.sheets, areas, pages):
                self.place_views(sheet, middles)
                self.write(sheet, (area[0] + GAP, area[1] - note / 2),
                           note_text(self.doc, self.dimension_type))
        return self.sheets, fits

    # ------------------------------------------------ choosing

    def choose_styles(self):
        """The text and the dimension style that suit the first sheet."""
        letter = letter_size(self.sheets[0], self.imperial)
        kinds = DB.ElementTypeGroup
        self.label_type = style_for(self.doc, kinds.TextNoteType, letter,
                                    self.imperial)
        self.dimension_type = style_for(self.doc, kinds.LinearDimensionType,
                                        letter, self.imperial)
        one_decimal(self.doc, self.dimension_type)
        # The user may have changed the size in a style since the last
        # time, so look at what it is now.
        self.grow = max(size_of_text(self.label_type),
                        size_of_text(self.dimension_type)) / LETTER

    def choose_layout(self, areas):
        """Choose the scale, how many sheets there are, and where the views
        go. 'areas' are the free areas of the sheets there are now. Returns
        (True if the views fit, pages), with for each sheet the addition to
        its name and {view: (x, y) of its middle}.

        It tries everything in a fixed order and takes the first that fits:
        - the largest scale first,
        - then one sheet before two,
        - then the 3D view at the scale of the others before half of it,
        - and last the material of a label behind the thickness before on a
          line of its own.
        If the labels are too high for the cabinet, it goes on at the same
        scale, and takes the one where they are the least too high."""
        for scale in self.scales:
            best = None
            for sharing in SHARINGS:
                for smaller in (1, 2):
                    for own_line in (False, True):
                        self.arrange_labels(scale, scale * smaller, own_line)
                        fits, pages = self.try_sharing(sharing, areas)
                        if not fits:
                            continue
                        too_high = self.labels_too_high()
                        if too_high == 0:
                            return True, pages
                        if best is None or too_high < best[0]:
                            best = too_high, scale * smaller, own_line, pages
            if best:
                _too_high, scale_3d, own_line, pages = best
                self.arrange_labels(scale, scale_3d, own_line)
                return True, pages
        # Nothing fits. Go on with the last try, the one with the smallest
        # drawings.
        return False, pages

    def try_sharing(self, sharing, areas):
        """See if the views fit on the sheets in one of the SHARINGS.
        Returns the same as choose_layout()."""
        cells = dict((view, self.cell_of(view)) for view in ORDER)
        all_fit, pages = True, []
        for number, (ways, addition) in enumerate(sharing):
            area = areas[number] if number < len(areas) else areas[0]
            tries = [layout(rows, cells, area) for rows in ways]
            good = [middles for fits, middles in tries if fits]
            all_fit = all_fit and bool(good)
            pages.append((addition, good[0] if good else tries[0][1]))
        return all_fit, pages

    def on_paper(self, view, box):
        """The space a box of the cabinet takes in a view, in mm on paper:
        [(left, right), (bottom, top)], measured from the bottom left corner
        of the cabinet."""
        scale = float(self.scale_of[view])
        whole = cabinet.box_on_paper(view, self.outside)
        return [((first - start) / scale, (last - start) / scale)
                for (first, last), (start, _end) in zip(
                    cabinet.box_on_paper(view, box), whole)]

    def arrange_labels(self, scale, scale_3d, own_line):
        """Make the labels of all views for these scales, and give each its
        place next to the cabinet."""
        line = LINE * size_of_text(self.label_type)
        for view in ORDER:
            self.scale_of[view] = scale_3d if view == V else scale
            self.labels[view] = []
        for view, text, box in cabinet.sheet_labels(
                *(self.counts + (self.imperial, self.materials, own_line))):
            self.labels[view].append(Label(
                text, self.on_paper(view, box), INSIDE * self.grow, line))
        for view, labels in self.labels.items():
            _across, (_bottom, height) = self.on_paper(view, self.outside)
            marks = []
            for name, _letter, start, end in self.marks:
                # Only a line from left to right has a letter on the right.
                if name == view and start[0] != end[0]:
                    _across, (mark, _top) = self.on_paper(
                        view, list(zip(start, end)))
                    marks.append(mark)
            if view != V:
                for box in self.boxes.values():
                    _across, (low, high) = self.on_paper(view, box)
                    if high - low < line:
                        marks.append((low + high) / 2)
            arrange(labels, height, marks)

    def labels_too_high(self):
        """How many mm the labels of a view, on top of each other, are higher
        than its cabinet, in the view where that is the most. 0 if there is
        room. They may stick out by one letter at the top and the bottom."""
        too_high = 0
        for view, labels in self.labels.items():
            _across, (_bottom, height) = self.on_paper(view, self.outside)
            room = height + 2 * size_of_text(self.label_type)
            too_high = max(too_high,
                           sum(label.tall for label in labels) - room)
        return too_high

    def cell_of(self, view):
        """The paper this view needs: a Cell."""
        (_left, width), (_bottom, height) = self.on_paper(view, self.outside)
        cell = Cell(width, height)
        for name, side, row, _planes, values in self.lines:
            if name != view:
                continue
            cell.need(side, (row * ROW + TEXT) * self.grow)
            # move_narrow_text() can move the lowest size of an upright row
            # to below the cabinet.
            if side == "left":
                wide = text_width(self.size_text(values[0]),
                                  size_of_text(self.dimension_type))
                if wide > values[0] / self.scale_of[view]:
                    cell.need("below", wide)
        for name, _letter, start, end in self.marks:
            if name == view:
                across = start[0] != end[0]
                for side in (("left", "right") if across
                             else ("below", "above")):
                    cell.need(side, MARK_ROOM * self.grow)
        for label in self.labels[view]:
            widest = max(text_width(line, size_of_text(self.label_type))
                         for line in label.text.split("\n"))
            cell.need("right", ARROW * self.grow + widest)
            cell.need("above", label.top - height)
            cell.need("below", label.tall - label.top)
        return cell

    def size_text(self, mm):
        """About what Revit writes for this size, to see how wide it is."""
        text = cabinet.cut_text(mm, self.imperial)
        return "0' - " + text if self.imperial else text

    # ------------------------------------------------ the views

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

    def make_views(self):
        """The six views, each with a frame around the cabinet."""
        utils = DB.AssemblyViewUtils
        for name, orientation in LOOKING.items():
            self.views[name] = utils.CreateDetailSection(
                self.doc, self.assembly.Id, orientation)
        self.views[V] = utils.Create3DOrthographic(self.doc, self.assembly.Id)

        revit_marks = DB.ElementId(DB.BuiltInCategory.OST_Sections)
        cuts = cabinet.section_cuts(*self.counts)
        for name, view in self.views.items():
            # A view template could lock the scale.
            view.ViewTemplateId = DB.ElementId.InvalidElementId
            view.DetailLevel = DB.ViewDetailLevel.Fine
            view.Scale = self.scale_of[name]
            view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION).Set(
                TITLES[name])
            if name == V:
                self.turn_3d(view)
            else:
                # Each view shows Revit's own marks where the other views
                # look. They are large, so draw_lines() draws smaller ones.
                view.SetCategoryHidden(revit_marks, True)
            if name in cuts:
                self.move_cut(view, name, cuts[name])
                self.make_cut_grey(view)
            self.doc.Regenerate()  # so that the frame comes along
            self.frame(view)
        # Nobody can turn a locked view away from its labels.
        self.views[V].SaveOrientationAndLock()

    def move_cut(self, view, name, wanted):
        """Cut the cabinet at this place, in mm. Revit itself cuts near the
        middle. What has to move is not the view but its mark, which Revit
        keeps as a separate element that belongs to the view."""
        self.doc.Regenerate()
        marks = list(view.GetDependentElements(
            DB.ElementCategoryFilter(DB.BuiltInCategory.OST_Viewers)))
        if len(marks) != 1:
            raise SheetProblem("{0} could not be put in its place.".format(
                TITLES[name]))
        now = self.axes.Inverse.OfPoint(view.CropBox.Transform.Origin)
        # You look along the one direction that is not on the paper.
        along = [d for d in (0, 1, 2) if d not in cabinet.ON_PAPER[name]][0]
        step = [0.0, 0.0, 0.0]
        step[along] = feet(wanted) - (now.X, now.Y, now.Z)[along]
        DB.ElementTransformUtils.MoveElement(
            self.doc, marks[0], self.axes.OfVector(DB.XYZ(*step)))

    def make_cut_grey(self, view):
        """Fill the panels that are cut with grey, in this view only."""
        look = DB.OverrideGraphicSettings()
        look.SetCutLineWeight(CUT_WEIGHT)
        for pattern in DB.FilteredElementCollector(self.doc).OfClass(
                DB.FillPatternElement):
            if pattern.GetFillPattern().IsSolidFill:
                look.SetCutForegroundPatternId(pattern.Id)
                look.SetCutForegroundPatternColor(
                    DB.Color(CUT_GREY, CUT_GREY, CUT_GREY))
                break
        view.SetCategoryOverrides(self.placed.Category.Id, look)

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
        xs, ys, zs = self.outside
        corners = [self.in_view(view, (x, y, z))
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

    # ------------------------------------------------ places in a view

    def in_view(self, view, point):
        """Where a point of the cabinet, in mm, is in a view: in feet from
        the view's own zero point. X runs across the paper and Y up it."""
        x, y, z = [feet(mm) for mm in point]
        return view.CropBox.Transform.Inverse.OfPoint(
            self.axes.OfPoint(DB.XYZ(x, y, z)))

    def on_view_paper(self, view, point):
        """The same, in mm on paper: (x, y)."""
        found = self.in_view(view, point)
        paper = MM_PER_FOOT / view.Scale
        return found.X * paper, found.Y * paper

    def in_model(self, view, place):
        """The other way round: the point in the model for a place (x, y) in
        a view, in mm on paper."""
        x, y = [feet(mm) * view.Scale for mm in place]
        return view.CropBox.Transform.OfPoint(DB.XYZ(x, y, 0))

    # ------------------------------------------------ the dimensions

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

    # ------------------------------------------------ lines and labels

    def draw_line(self, view, start, end, style):
        """Draw a line between two places (x, y), in mm on paper. 'style' is
        the category of one of Revit's own line styles."""
        line = self.doc.Create.NewDetailCurve(view, DB.Line.CreateBound(
            self.in_model(view, start), self.in_model(view, end)))
        for style_id in line.GetLineStyleIds():
            found = self.doc.GetElement(style_id)
            if found.GraphicsStyleCategory.Id == DB.ElementId(style):
                line.LineStyle = found

    def draw_lines(self):
        """The dashed lines on the doors, and the lines with a letter where
        the sections are cut."""
        front = self.views[F]
        for start, end in cabinet.opening_lines(*self.counts):
            self.draw_line(front, self.on_view_paper(front, start),
                           self.on_view_paper(front, end),
                           DB.BuiltInCategory.OST_HiddenLines)

        out, letter_out = MARK * self.grow, MARK_TEXT * self.grow
        for name, letter, start, end in self.marks:
            view = self.views[name]
            x1, y1 = self.on_view_paper(view, start)
            x2, y2 = self.on_view_paper(view, end)
            # The line runs to the right (1, 0) or up (0, 1).
            right, up = (1, 0) if start[0] != end[0] else (0, 1)
            self.draw_line(view, (x1 - right * out, y1 - up * out),
                           (x2 + right * out, y2 + up * out),
                           DB.BuiltInCategory.OST_CenterLines)
            for x, y, way in ((x1, y1, -letter_out), (x2, y2, letter_out)):
                self.write(view, (x + right * way, y + up * way), letter,
                           DB.HorizontalTextAlignment.Center)

    def draw_label(self, view, label):
        """Write one label and draw its arrow. The arrow is straight if it
        ends level with its line of text. Else it has a bend."""
        # The edges of the cabinet. The frame is FRAME away from them.
        box = view.CropBox
        paper = MM_PER_FOOT / view.Scale  # from feet to mm on paper
        left = (box.Min.X + feet(FRAME)) * paper
        right = (box.Max.X - feet(FRAME)) * paper
        bottom = (box.Min.Y + feet(FRAME)) * paper

        note = self.write(view, (right + ARROW * self.grow,
                                 bottom + label.top), label.text,
                          vertical=DB.VerticalTextAlignment.Top)
        # (The spelling is Revit's.)
        note.LeaderLeftAttachment = (
            DB.LeaderAtachement.BottomLine if label.at_last
            else DB.LeaderAtachement.TopLine)
        arrow = note.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L)
        self.doc.Regenerate()  # so that Revit knows where it starts

        # In some fonts a line is a little higher or lower. Move the text so
        # that its arrow starts exactly at the height that was chosen.
        start = box.Transform.Inverse.OfPoint(arrow.Anchor)
        height = bottom + label.arrow_height()
        note.Coord += box.Transform.BasisY * (height / paper - start.Y)
        arrow.Elbow = self.in_model(
            view, (start.X * paper - LEG * self.grow, height))
        arrow.End = self.in_model(
            view, (left + label.across, bottom + label.end()))

    def write(self, view, place, text,
              alignment=DB.HorizontalTextAlignment.Left,
              vertical=DB.VerticalTextAlignment.Middle):
        """Put a text in a view or on a sheet. 'place' is (x, y) in mm on
        paper. Returns the text note."""
        options = DB.TextNoteOptions(self.label_type.Id)
        options.HorizontalAlignment = alignment
        options.VerticalAlignment = vertical
        if isinstance(view, DB.ViewSheet):
            point = DB.XYZ(feet(place[0]), feet(place[1]), 0)
        else:
            point = self.in_model(view, place)
        return DB.TextNote.Create(self.doc, view.Id, point, text, options)

    def place_views(self, sheet, middles):
        """Put the views on a sheet. 'middles' is {view: (x, y)}, the place
        for the middle of the cabinet, in mm."""
        self.doc.Regenerate()
        for name in ORDER:
            if name not in middles:
                continue  # it is on the other sheet
            view = self.views[name]
            x, y = middles[name]
            # Revit places a view by the middle of all it shows, the
            # dimensions and the labels too. This moves it so that the
            # cabinet is in the middle, and the front and the plan line up.
            box, shown = view.CropBox, view.Outline
            middle = DB.XYZ(
                feet(x) - (box.Min.X + box.Max.X) / 2 / view.Scale
                + (shown.Min.U + shown.Max.U) / 2,
                feet(y) - (box.Min.Y + box.Max.Y) / 2 / view.Scale
                + (shown.Min.V + shown.Max.V) / 2, 0)
            viewport = DB.Viewport.Create(self.doc, sheet.Id, view.Id, middle)
            # The line under the title, if the project shows one. Revit makes
            # it as long as the view, and too long for a 3D view with texts.
            cell = self.cell_of(name)
            viewport.LabelLineLength = feet(
                cell.room["left"] + cell.width + cell.room["right"])


def make_sheets(doc, placed, title_block, imperial):
    """Make the sheets for this cabinet, as one Undo. Returns (sheets, True
    if the views fit on them). If anything goes wrong, nothing is left
    behind, and the error goes on to the caller."""
    with revit.TransactionGroup("Cabinet sheet", doc=doc, log_errors=False):
        return SheetBuilder(doc, placed, imperial).build(title_block)


def make_again(doc, sheets, imperial):
    """Bring old sheets up to date with their cabinet, as one Undo. Returns
    the same as make_sheets(). If anything goes wrong, the old sheets stay
    as they were, and the error goes on to the caller."""
    assembly = doc.GetElement(sheets[0].AssociatedAssemblyInstanceId)
    placed = only_member(doc, assembly)
    with revit.TransactionGroup("Cabinet sheet again", doc=doc,
                                log_errors=False):
        return SheetBuilder(doc, placed, imperial).rebuild(sheets)


# ---------------------------------------------------------------- checking

def is_out_of_date(sheets, symbol, imperial):
    """True if these sheets of a cabinet type should be made again:
    - they are from before version 0.6, with four drawings, or
    - a label shows another thickness or material than the cabinet has now,
      or its arrow ends outside its panel. Then the type has changed since
      the sheets were made, or the cabinet was moved or turned: Revit leaves
      the views of an assembly where they were.

    Only texts in the form of a label count, such as SHELF (20 MM THICK)
    or SHELF (20 MM THICK, PLYWOOD), and in the 3D view only a name such as
    DOOR. Other texts, and labels the user took away, are fine."""
    doc = symbol.Document
    counts = millworkrevit.read_type(symbol)
    materials = millworkrevit.read_materials(symbol)
    boxes = cabinet.panel_boxes(*counts)
    # split() and join() put the lines of a label on one line.
    right_texts = [(view, " ".join(text.split())) for view, text, _box in
                   cabinet.sheet_labels(*(counts + (imperial, materials)))]
    assembly = doc.GetElement(sheets[0].AssociatedAssemblyInstanceId)
    to_cabinet = assembly.GetTransform().Inverse

    def is_inside(end, name, panels):
        """True if this point is in one of the panels, as seen on paper."""
        point = to_cabinet.OfPoint(end)
        across, up = cabinet.on_paper(
            name, [feet_number * MM_PER_FOOT
                   for feet_number in (point.X, point.Y, point.Z)])
        for panel in panels:
            if panel in boxes:
                (left, right), (low, high) = cabinet.box_on_paper(
                    name, boxes[panel])
                if (left - ALMOST <= across <= right + ALMOST
                        and low - ALMOST <= up <= high + ALMOST):
                    return True
        return False

    def is_wrong(note, name):
        """True if this text is a label that is not right any more."""
        text = " ".join(note.Text.split())
        if name == V:
            found = [panels for part, panels, _spot in cabinet.LABELS_3D
                     if text == part]
        else:
            found = [panels for view, part, panels in cabinet.LABELS
                     if view == name and cabinet.is_label(text, part)]
        if not found:
            return False  # some other text
        return (name, text) not in right_texts or not all(
            is_inside(arrow.End, name, found[0])
            for arrow in note.GetLeaders())

    names = dict((title, name) for name, title in TITLES.items())
    for sheet in sheets:
        for view in own_views(sheet):
            title = view.get_Parameter(
                DB.BuiltInParameter.VIEW_DESCRIPTION).AsString()
            if title == OLD_TITLE:
                return True
            if title in names:
                notes = DB.FilteredElementCollector(doc, view.Id).OfClass(
                    DB.TextNote)
                if any(is_wrong(note, names[title]) for note in notes):
                    return True
    return False
