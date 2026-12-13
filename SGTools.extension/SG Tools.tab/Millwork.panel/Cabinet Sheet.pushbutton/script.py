# -*- coding: utf-8 -*-
__doc__ = """Make a sheet with views, dimensions and labels of a cabinet.
____________________________________________________________________
What it does:
Makes one sheet for each Base Cabinet type you select, with a
front view, a side section, a plan and a 3D view. The first three
get dimensions. The side section and the plan also get labels with
the name, the thickness and the material of each part. The sheet is
named after the type and opens when it is ready.
____________________________________________________________________
How to use:
1. Select the base cabinets, or select nothing and pick them after
   clicking. Two cabinets of the same type give one sheet.
2. Click this button. If the project has more than one title
   block, choose one.
3. The sheet opens. If there are more, they are in the Project
   Browser, under Assemblies.
____________________________________________________________________
Good to know:
- The tool puts one cabinet of each type in a Revit assembly, which
  holds the views and the sheet. A click on that cabinet then
  selects the assembly. Press Tab to get the cabinet.
- The scale is the largest at which the four views fit, from 1:5
  to 1:50, or 3" to 1/4" = 1'-0" in an imperial project. The 3D
  view is half that size.
- The letters suit the sheet: 2.5 mm on A4 and A3, 3.5 on A2, 5 on
  A1 and 7 on A0, or 3/32" to 1/4" in an imperial project. For that
  the tool adds its own text and dimension style to the project,
  such as Cabinet Sheet 5 mm. Change those to change all its sheets.
- A part without a material shows only its thickness. Choose the
  materials in the Base Cabinet window, or later in Edit Type.
- If you change the sizes of the type, the dimensions follow, but
  the labels, the view frames and the sheet's name do not. A new
  material does not change the labels either.
- If you move or turn the cabinet that has the sheet, its views
  stay behind. Make the sheet when the cabinet is in its place.
- A type that has a sheet does not get a second one. That sheet
  opens instead. If it is out of date, the tool offers to make it
  again: it replaces the views of the cabinet on the sheet, with all
  you added in them. The sheet keeps its number, its title block and
  what you put on the sheet itself.
- To get rid of a sheet, click the cabinet that has it and then
  Disassemble. Revit asks first, then deletes the views and the
  sheet, with all you added to them. The cabinet stays.
- Deleting only the sheet leaves its four views behind.
- A cabinet in a group can't be used.
- One Undo takes back one sheet.
____________________________________________________________________
Version 0.5 (December 2026). Tested in Revit 2027. Version 0.3 was
also run in Revit 2024."""
__title__ = "Cabinet\nSheet"
__author__ = "Sonu George"

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools import millworkrevit, sheetrevit
from sgtools.banner import PickBanner

doc = revit.doc
uidoc = revit.uidoc


class CabinetFilter(ISelectionFilter):
    """Lets the user click only base cabinets, and assemblies with a base
    cabinet in them."""

    def AllowElement(self, element):
        return bool(millworkrevit.find_cabinets(doc, [element.Id]))

    def AllowReference(self, reference, point):
        return False


def type_name(placed):
    """The name of a placed cabinet's type."""
    return revit.query.get_name(placed.Symbol)


def pick_cabinets():
    """Ask the user to click cabinets and then Finish. Esc stops the
    tool."""
    banner = PickBanner("Select the base cabinets, then click Finish",
                        __revit__, hint="Esc to cancel")
    banner.show()
    try:
        references = uidoc.Selection.PickObjects(
            ObjectType.Element, CabinetFilter(),
            "Select base cabinets. Click Finish when done.")
    except OperationCanceledException:
        script.exit()
    finally:
        banner.Close()
    return millworkrevit.find_cabinets(
        doc, [reference.ElementId for reference in references])


def choose_title_block():
    """The title block for the sheets. Asks only if there is a choice.
    Cancel stops the tool."""
    blocks = sheetrevit.title_blocks(doc)
    if not blocks:
        forms.alert("This project has no title block.",
                    sub_msg="Load one first: Insert tab > Load Family > "
                            "Titleblocks. Then run this tool again.",
                    exitscript=True)
    if len(blocks) == 1:
        return list(blocks.values())[0]
    name = forms.SelectFromList.show(sorted(blocks), multiselect=False,
                                     title="Choose a title block",
                                     button_name="Make the sheet")
    if not name:
        script.exit()
    return blocks[name]


def ask_again(old):
    """Ask whether to make these out-of-date sheets again. 'old' is a list
    of (type name, sheet). Returns True for yes. Closing the window is no."""
    one = len(old) == 1
    again = "Make it again" if one else "Make them again"
    answer = forms.alert(
        "{0} {1} {2} out of date.".format(
            "Sheet" if one else "Sheets",
            ", ".join(sheet.SheetNumber for _name, sheet in old),
            "is" if one else "are"),
        sub_msg="{0}: the type was changed, or the cabinet was moved, after "
                "the sheet was made.\n\n"
                "Making a sheet again replaces the views of its cabinet. "
                "Anything you added in those views is lost. The sheet keeps "
                "its number, its title block and what you put on the sheet "
                "itself.".format(", ".join(name for name, _sheet in old)),
        options=[again,
                 "Leave it as it is" if one else "Leave them as they are"])
    return answer == again


# ---------------------------------------------------------------- the steps

# 1. The cabinets are in a project, so a project must be open, not a
#    family. And there must be at least one cabinet to pick.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="It makes sheets of the base cabinets in a project.",
                exitscript=True)
if not millworkrevit.find_cabinets(doc):
    forms.alert("There are no base cabinets in this project.",
                sub_msg="Place one with the Base Cabinet button first.",
                exitscript=True)

# 2. Take the selected cabinets, also inside selected assemblies. If no
#    cabinet is selected, ask the user to pick.
cabinets = millworkrevit.find_cabinets(doc, uidoc.Selection.GetElementIds())
if not cabinets:
    cabinets = pick_cabinets()
if not cabinets:
    script.exit()

# 3. Put the cabinets of the same type together: one sheet for each type.
by_type = {}  # {type id: its cabinets}
for placed in cabinets:
    by_type.setdefault(placed.Symbol.Id, []).append(placed)

# 4. See what each type needs. One that has a sheet gets no second one,
#    and one whose cabinets are all in groups can't have one.
to_draw = []   # the cabinets to make a sheet of
existing = []  # the sheets that were there already
old = []       # those of them that are out of date: (type name, sheet)
messages = []  # what to tell the user at the end
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL
for same_type in sorted(by_type.values(), key=lambda same: type_name(same[0])):
    name = type_name(same_type[0])
    sheet = sheetrevit.find_sheet(doc, same_type[0].Symbol)
    if sheet:
        existing.append(sheet)
        if sheetrevit.is_out_of_date(sheet, same_type[0].Symbol, imperial):
            old.append((name, sheet))
        else:
            messages.append("{0} already has a sheet: {1}.".format(
                name, sheet.SheetNumber))
        continue
    placed = sheetrevit.cabinet_to_draw(doc, same_type)
    if placed:
        to_draw.append(placed)
    else:
        messages.append("{0} has no sheet, because the cabinet is in a group, "
                        "or in an assembly with other elements. Select one "
                        "that is not.".format(name))

# 5. Ask about the sheets that are out of date, and choose the title block
#    for the new ones. After this the tool asks nothing more.
if old and not ask_again(old):
    old = []
title_block = choose_title_block() if to_draw else None

# 6. Make the sheets. Each one is one Undo. If one goes wrong, it is
#    undone, and the others go on.
made = []      # the new sheets
remade = []    # the sheets that were made again
details = []   # the exact messages of what went wrong
too_large = "{0} does not fit on sheet {1}, even at the smallest scale. Use a " \
            "larger title block."
for name, sheet in old:
    try:
        # Revit can't delete the view you are in, so go to the sheet first.
        uidoc.ActiveView = sheet
        _sheet, fits = sheetrevit.make_again(doc, sheet, imperial)
    except Exception as error:
        messages.append("Sheet {0} was not made again, because something went "
                        "wrong. It is as it was.".format(sheet.SheetNumber))
        details.append("{0}: {1}".format(name, error))
        continue
    remade.append(sheet)
    if not fits:
        messages.append(too_large.format(name, sheet.SheetNumber))
for placed in to_draw:
    name = type_name(placed)
    try:
        sheet, fits = sheetrevit.make_sheet(doc, placed, title_block, imperial)
    except Exception as error:
        messages.append("{0} has no sheet, because something went wrong. "
                        "Nothing of it is left in the project.".format(name))
        details.append("{0}: {1}".format(name, error))
        continue
    made.append(sheet)
    if not fits:
        messages.append(too_large.format(name, sheet.SheetNumber))

# 7. Open the first new sheet, or else one made again, or else the first
#    one that was there.
if made or existing:
    uidoc.ActiveView = (made + remade + existing)[0]

# 8. Say what was made. If there is nothing else to tell, a teal banner
#    that closes by itself is enough.
done = []
for sheets, start in [(made, "Made"), (remade, "Made again:")]:
    if sheets:
        done.append("{0} sheet{1} {2}.".format(
            start, "s" if len(sheets) > 1 else "",
            ", ".join(sheet.SheetNumber for sheet in sheets)))
summary = " ".join(done) or "No new sheet was made."
if messages:
    forms.alert(summary, sub_msg="\n\n".join(messages),
                expanded="\n".join(details) or None)
else:
    PickBanner(summary, __revit__, hint="").show_for(4)
