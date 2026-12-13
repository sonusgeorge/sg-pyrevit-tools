# -*- coding: utf-8 -*-
"""Puts the cut list of a cabinet on its sheets, as a table.

The table is a Revit schedule that belongs to the cabinet's assembly, like
the drawings. Revit can't count the panels inside one family, so a normal
schedule can't list them. This one has a filter that finds nothing, and
all its rows are texts that this file writes in the title part. So the
table does not update by itself: it has to be written again.

sheetrevit.py makes the drawings. This file only adds the table to them.
All sizes are mm on paper, unless a name says otherwise.
"""

from pyrevit import DB, revit

from sgtools import cabinet, millworkrevit, sheetrevit
from sgtools.millworkrevit import MM_PER_FOOT, feet
from sgtools.sheetrevit import GAP, SheetProblem, Step, text_width

NAME = "Cut List"            # its name in the Project Browser
SHEET_NAME = " - CUT LIST"   # added to the name of a sheet of its own

# The filter of the schedule: only cabinets with this comment. There are
# none, so Revit adds no rows. It is also how the tool knows its own
# table again, whatever its name is.
OWN_ROWS = "(the rows are written by SG Tools, Cut List)"

WORDS = 2          # the first two columns are words, the others numbers
ROW_HIGH = 2.0     # a row is this many times as high as its letters
TITLE_HIGH = 2.6   # and the row of the title this many times
SPARE = 1.8        # space beside a text in its cell: this times the letters

# Revit adds a little space around a table on a sheet, in mm. Measured in
# Revit 2027: it is the same for every table.
LEFT = 2.2
BELOW = 8.3


# ---------------------------------------------------------------- the texts

def table_texts(placed, imperial):
    """What the table says, for this one cabinet: a list of rows, and each
    row is a list of texts. The first row is the title, the second one the
    headings. All in capitals, like the labels on the sheet."""
    name, _count, rows, _symbol = millworkrevit.cut_lists([placed])[0]
    title = "{0} for 1 cabinet, {1}, sizes in {2}".format(
        NAME, name, "inches" if imperial else "mm")
    texts = [[title], cabinet.CUT_HEADINGS]
    texts += [cabinet.cut_texts(row, imperial) for row in rows]
    return [[text.upper() for text in row] for row in texts]


def column_widths(texts, letter):
    """How wide each column has to be for these texts, with letters of this
    size. Material gets what the title needs more."""
    title, rows = texts[0][0], texts[1:]
    widths = [max(text_width(text, letter) for text in column)
              + SPARE * letter for column in zip(*rows)]
    missing = text_width(title, letter) + SPARE * letter - sum(widths)
    widths[1] += max(0, missing)
    return widths


def table_size(texts, letter):
    """(width, height) of the whole table on the sheet."""
    return (sum(column_widths(texts, letter)) + LEFT,
            (TITLE_HIGH + ROW_HIGH * (len(texts) - 1)) * letter + BELOW)


# ---------------------------------------------------------------- the schedule

def find_table(doc, assembly):
    """The cut list table of this assembly, or None."""
    for table in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        if table.AssociatedAssemblyInstanceId == assembly.Id:
            for rule in table.Definition.GetFilters():
                if rule.IsStringValue and rule.GetStringValue() == OWN_ROWS:
                    return table
    return None


def places_of(doc, table):
    """Where a table is on a sheet. Each place is an element of its own in
    Revit. There is more than one if the user put it on more sheets."""
    return [place for place in DB.FilteredElementCollector(doc).OfClass(
        DB.ScheduleSheetInstance) if place.ScheduleId == table.Id]


def title_part(table):
    """The part of the schedule that can hold our own texts."""
    return table.GetTableData().GetSectionData(DB.SectionType.Header)


def read_texts(table):
    """The texts that are in the table now, as table_texts() gives them."""
    part = title_part(table)
    columns = range(part.NumberOfColumns)
    return [[part.GetCellText(0, 0)]] + [
        [part.GetCellText(row, column) for column in columns]
        for row in range(1, part.NumberOfRows)]


def make_table(doc, assembly):
    """Make the schedule, with one empty cell. write_table() fills it."""
    used = [table.Name for table in
            DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule)
            if table.AssociatedAssemblyInstanceId == assembly.Id]
    table = DB.AssemblyViewUtils.CreateSingleCategorySchedule(
        doc, assembly.Id, DB.ElementId(DB.BuiltInCategory.OST_Casework))
    doc.Regenerate()  # Revit asks for this before the schedule is used
    table.Name = sheetrevit.free_number(NAME, used)

    definition = table.Definition
    definition.ClearFields()
    comments = DB.ElementId(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    for field in definition.GetSchedulableFields():
        if field.ParameterId == comments:
            added = definition.AddField(field)
            break
    definition.AddFilter(DB.ScheduleFilter(
        added.FieldId, DB.ScheduleFilterType.Equal, OWN_ROWS))
    definition.ShowTitle = True
    definition.ShowHeaders = False  # its own headings, not ours
    return table


def write_table(table, texts, letter, font):
    """Write these texts in the table, with letters of this size. What was
    in it before is replaced."""
    part = title_part(table)
    columns = len(texts[1])
    is_new = part.NumberOfColumns == 1

    # As many columns and rows as there are texts.
    while part.NumberOfColumns < columns:
        part.InsertColumn(1)
    while part.NumberOfColumns > columns:
        part.RemoveColumn(part.LastColumnNumber)
    while part.NumberOfRows < len(texts):
        part.InsertRow(part.LastRowNumber + 1)
    while part.NumberOfRows > len(texts):
        part.RemoveRow(part.LastRowNumber)
    if is_new:  # the title goes over all the columns
        part.MergeCells(DB.TableMergedCell(0, 0, 0, columns - 1))

    for column, width in enumerate(column_widths(texts, letter)):
        part.SetColumnWidth(column, feet(width))
    line = thin_line(table.Document)
    for number, row in enumerate(texts):
        part.SetRowHeight(number, feet(
            letter * (ROW_HIGH if number else TITLE_HIGH)))
        for column, text in enumerate(row):
            part.SetCellText(number, column, text)
            style = part.GetTableCellStyle(number, column)
            set_look(style, letter, font, line, bold=number < 2,
                     number=number > 0 and column >= WORDS)
            part.SetCellStyle(number, column, style)


def set_look(style, letter, font, line, bold, number):
    """Set the letters and the lines of one cell. 'number' is True for a
    cell whose text goes on the right."""
    # Revit only uses what is switched on in these options.
    options = DB.TableCellStyleOverrideOptions()
    for name in ("Font", "FontSize", "Bold", "HorizontalAlignment",
                 "VerticalAlignment", "BorderTopLineStyle",
                 "BorderBottomLineStyle", "BorderLeftLineStyle",
                 "BorderRightLineStyle"):
        setattr(options, name, True)
    style.SetCellStyleOverrideOptions(options)
    style.FontName = font
    style.TextSize = letter / 25.4 * 72  # a table counts in points
    style.IsFontBold = bold
    style.FontHorizontalAlignment = (
        DB.HorizontalAlignmentStyle.Right if number
        else DB.HorizontalAlignmentStyle.Left)
    style.FontVerticalAlignment = DB.VerticalAlignmentStyle.Middle
    style.BorderTopLineStyle = line
    style.BorderBottomLineStyle = line
    style.BorderLeftLineStyle = line
    style.BorderRightLineStyle = line


def thin_line(doc):
    """The id of Revit's own line style for thin lines."""
    return doc.Settings.Categories.get_Item(
        DB.BuiltInCategory.OST_CurvesThinLines).GetGraphicsStyle(
            DB.GraphicsStyleType.Projection).Id


def look_of(table):
    """(letter size in mm, font) of a table that was written before."""
    style = title_part(table).GetTableCellStyle(1, 0)
    return style.TextSize * 25.4 / 72, style.FontName


# ---------------------------------------------------------------- free space

def rectangle(box):
    """(left, bottom, right, top) in mm, of a box or an outline in feet."""
    if isinstance(box, DB.Outline):
        low, high = box.MinimumPoint, box.MaximumPoint
    else:
        low, high = box.Min, box.Max
    return [side * MM_PER_FOOT for side in (low.X, low.Y, high.X, high.Y)]


def taken_places(sheet):
    """The rectangles on a sheet that are not free: the views with their
    titles, and what the user added. Not the title block."""
    doc = sheet.Document
    title_blocks = DB.ElementId(DB.BuiltInCategory.OST_TitleBlocks)
    taken = []
    for element in DB.FilteredElementCollector(doc, sheet.Id):
        if element.OwnerViewId != sheet.Id or not element.Category:
            continue  # not something you see on the sheet
        if element.Category.Id == title_blocks:
            continue
        if (isinstance(element, DB.ScheduleSheetInstance)
                and element.IsTitleblockRevisionSchedule):
            continue  # the list of revisions is a part of the title block
        if isinstance(element, DB.Viewport):
            taken.append(rectangle(element.GetBoxOutline()))
            title = element.GetLabelOutline()
            if title and not title.IsEmpty:
                taken.append(rectangle(title))
        else:
            box = element.get_BoundingBox(sheet)
            if box:
                taken.append(rectangle(box))
    return taken


def is_free(left, bottom, width, height, taken, space):
    """True if this rectangle is at least 'space' away from all the others."""
    return not any(left < other[2] + space and left + width > other[0] - space
                   and bottom < other[3] + space
                   and bottom + height > other[1] - space for other in taken)


def free_spot(area, taken, width, height):
    """The (left, top) of a free rectangle of this size, or None. 'area' is
    the empty part of the title block. The lowest place wins, and then the
    one furthest to the right.

    The best place always touches something: the border, or one of the
    rectangles. So only those places are tried."""
    lefts = [area[0] + GAP, area[2] - GAP - width]
    bottoms = [area[1] + GAP, area[3] - GAP - height]
    for left, bottom, right, top in taken:
        lefts += [right + GAP, left - GAP - width]
        bottoms += [top + GAP, bottom - GAP - height]
    hair = 0.01  # places that only touch count as free
    good = []
    for left in lefts:
        for bottom in bottoms:
            if (left >= area[0] + GAP - hair and bottom >= area[1] + GAP - hair
                    and left + width <= area[2] - GAP + hair
                    and bottom + height <= area[3] - GAP + hair
                    and is_free(left, bottom, width, height, taken,
                                GAP - hair)):
                good.append((bottom, -left))
    if not good:
        return None
    bottom, left = min(good)
    return -left, bottom + height


def find_spot(sheets, texts, letters):
    """A place for the table: (sheet, letter size, (left, top)), or None if
    it fits nowhere. Larger letters win, then the last sheet, where the
    sections are."""
    rooms = [(sheet, sheetrevit.free_area(sheet), taken_places(sheet))
             for sheet in reversed(sheets)]
    for letter in letters:
        width, height = table_size(texts, letter)
        for sheet, area, taken in rooms:
            spot = free_spot(area, taken, width, height)
            if spot:
                return sheet, letter, spot
    return None


# ---------------------------------------------------------------- on the sheet

def letters_to_try(doc, sheet, imperial):
    """The letter sizes to try, the largest first, and the font: those of
    the labels on the sheet, and then each smaller size."""
    style = sheetrevit.style_for(
        doc, DB.ElementTypeGroup.TextNoteType,
        sheetrevit.letter_size(sheet, imperial), imperial)
    largest = sheetrevit.size_of_text(style)
    sizes = (sheetrevit.IMPERIAL_LETTERS if imperial
             else sheetrevit.METRIC_LETTERS)
    smaller = [size for size in sizes if size < largest - 0.01]
    font = style.get_Parameter(DB.BuiltInParameter.TEXT_FONT).AsString()
    return [largest] + smaller[::-1], font


def place_table(doc, table, placed, sheets, texts, imperial):
    """Find a free place for a table that is on no sheet yet, write it and
    put it there. If the sheets have no room, it gets a sheet of its own.
    Returns (the sheet, True if it fits)."""
    with Step(doc, "Cut list letters"):
        letters, font = letters_to_try(doc, sheets[0], imperial)
    found = find_spot(sheets, texts, letters)
    fits = True
    if not found:
        builder = sheetrevit.SheetBuilder(doc, placed, imperial)
        builder.assembly = doc.GetElement(placed.AssemblyInstanceId)
        builder.sheets = list(sheets)
        with Step(doc, "Cut list sheet"):
            builder.add_sheet(sheetrevit.title_block_on(sheets[0]).GetTypeId())
            sheet = builder.sheets[-1]
            sheet.Name = builder.name + SHEET_NAME
        found = find_spot([sheet], texts, letters)
        if not found:  # no space around it: start in the top left corner
            area = sheetrevit.free_area(sheet)
            width, height = table_size(texts, letters[-1])
            fits = (GAP + width <= area[2] - area[0]
                    and GAP + height <= area[3] - area[1])
            found = sheet, letters[-1], (area[0] + GAP, area[3] - GAP)
    sheet, letter, spot = found
    with Step(doc, "Cut list table"):
        write_table(table, texts, letter, font)
        put_at(doc, table, sheet, spot)
    return sheet, fits


def put_at(doc, table, sheet, spot):
    """Put the table on a sheet, with its top left corner at 'spot'."""
    DB.ScheduleSheetInstance.Create(doc, sheet.Id, table.Id, DB.XYZ(
        feet(spot[0] + LEFT), feet(spot[1]), 0))


def name_own_sheets(doc, table, placed):
    """Give a sheet with only the table the name of the type it has now. A
    name that the user made up stays."""
    family = placed.Symbol.FamilyName
    for place in places_of(doc, table):
        sheet = doc.GetElement(place.OwnerViewId)
        if sheet.Name.startswith(family) and sheet.Name.endswith(SHEET_NAME):
            sheet.Name = "{0} {1}{2}".format(
                family, revit.query.get_name(placed.Symbol), SHEET_NAME)


def drawn_cabinet(doc, sheets):
    """(the assembly of these sheets, the cabinet in it)."""
    assembly = doc.GetElement(sheets[0].AssociatedAssemblyInstanceId)
    return assembly, sheetrevit.only_member(doc, assembly)


def add_to_sheets(doc, sheets, imperial):
    """Put the cut list on these sheets of a cabinet, as one Undo. If it is
    on a sheet already, it gets the numbers of now and stays where it is.
    Returns (the sheets it is on, True if it fits). If anything goes wrong,
    nothing has changed, and the error goes on to the caller."""
    assembly, placed = drawn_cabinet(doc, sheets)
    for sheet in sheets:
        if sheetrevit.title_block_on(sheet) is None:
            raise SheetProblem("Sheet {0} has no title block.".format(
                sheet.SheetNumber))
    with revit.TransactionGroup("Cut list on sheet", doc=doc,
                                log_errors=False):
        texts = table_texts(placed, imperial)
        table = find_table(doc, assembly)
        if table is None:
            with Step(doc, "Cut list schedule"):
                table = make_table(doc, assembly)
        places = places_of(doc, table)
        if not places:
            sheet, fits = place_table(doc, table, placed, sheets, texts,
                                      imperial)
            return [sheet], fits
        with Step(doc, "Cut list numbers"):
            write_table(table, texts, *look_of(table))
            name_own_sheets(doc, table, placed)
        return sheets_of(doc, table), True


def make_again(doc, sheets, imperial):
    """Make old sheets again, and bring their cut list up to date with them,
    as one Undo. Returns (sheets, True if the views fit), like the function
    with this name in sheetrevit.py. If anything goes wrong, all stays as
    it was."""
    assembly, placed = drawn_cabinet(doc, sheets)
    with revit.TransactionGroup("Cabinet sheet again", doc=doc,
                                log_errors=False):
        # Take the table off first. Then a second sheet with nothing else on
        # it counts as empty, and goes away if it is not needed any more.
        table = find_table(doc, assembly)
        sheet_ids = [sheet.Id for sheet in sheets]
        old_places = []  # (sheet id, point) of where the table was
        if table:
            with Step(doc, "Take off the old cut list"):
                for place in places_of(doc, table):
                    if place.OwnerViewId in sheet_ids:
                        old_places.append((place.OwnerViewId, place.Point))
                        doc.Delete(place.Id)

        sheets, fits = sheetrevit.make_again(doc, sheets, imperial)
        if table is None:
            return sheets, fits

        texts = table_texts(placed, imperial)
        letter, font = look_of(table)
        with Step(doc, "Cut list numbers"):
            write_table(table, texts, letter, font)
            name_own_sheets(doc, table, placed)
        width, height = table_size(texts, letter)
        for sheet_id, point in old_places:
            # Back to where it was, if that is still free.
            sheet = doc.GetElement(sheet_id)
            left = point.X * MM_PER_FOOT - LEFT
            top = point.Y * MM_PER_FOOT
            if sheet and is_free(left, top - height, width, height,
                                 taken_places(sheet), 0):
                with Step(doc, "Cut list back on the sheet"):
                    put_at(doc, table, sheet, (left, top))
        if old_places and not places_of(doc, table):
            sheet, table_fits = place_table(doc, table, placed, sheets, texts,
                                            imperial)
            fits = fits and table_fits
            if sheet.Id not in [one.Id for one in sheets]:
                sheets = sheets + [sheet]
        return sheets, fits


# ---------------------------------------------------------------- looking

def sheets_of(doc, table):
    """The sheets a table is on, in the order of their numbers."""
    return sorted([doc.GetElement(place.OwnerViewId)
                   for place in places_of(doc, table)],
                  key=lambda sheet: sheet.SheetNumber)


def look_up(doc, sheets, imperial):
    """Where the cut list of these sheets is: (the sheets it is on, True if
    it shows old numbers). ([], False) if it is on no sheet."""
    assembly, placed = drawn_cabinet(doc, sheets)
    table = find_table(doc, assembly)
    on_sheets = sheets_of(doc, table) if table else []
    if not on_sheets:
        return [], False
    return on_sheets, read_texts(table) != table_texts(placed, imperial)
