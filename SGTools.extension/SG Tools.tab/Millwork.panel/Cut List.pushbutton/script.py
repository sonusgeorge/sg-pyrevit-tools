# -*- coding: utf-8 -*-
__doc__ = """List the panels to cut for your base cabinets.
____________________________________________________________________
What it does:
Makes a table for each Base Cabinet type: every part, its
material, how many pieces to cut, and its length, width and
thickness. You can save the list as a CSV file, which opens in
Excel. It changes nothing in the model.
____________________________________________________________________
How to use:
1. Select the base cabinets you want in the list. Select nothing
   to list every one in the project.
2. Click this button. The tables open in a window.
3. Click Yes to save a CSV file too, or No if the window is enough.
____________________________________________________________________
Good to know:
- Sizes are in mm in a metric project, and in inches in an
  imperial one.
- Pieces is for all the listed cabinets of that type together.
- Length is always the longer side. It says nothing about the
  direction of the wood grain.
- A dash means that no material was chosen. Choose it in the Base
  Cabinet window, or later in Edit Type.
- Changes you made in Edit Type are included. Shelves and doors
  that are not shown are left out.
- The list does not update by itself. Run it again after a change.
- Cabinets inside a selected group are not seen as selected.
____________________________________________________________________
Version 0.2 (December 2026). Tested in Revit 2027. Version 0.1 was
also tested in Revit 2024."""
__title__ = "Cut\nList"
__author__ = "Sonu George"

import csv
import io
import os

from pyrevit import revit, DB, forms, script

from sgtools import cabinet, millworkrevit
from sgtools.banner import PickBanner

doc = revit.doc
uidoc = revit.uidoc


def count_text(count, word):
    """A number with its word: 1 cabinet, 2 cabinets."""
    if count == 1:
        return "1 " + word
    return "{0} {1}s".format(count, word)


def row_texts(row, imperial):
    """A row of the cut list as it is shown: the part, its material or a
    dash, the pieces, and the three sizes as texts in the project's unit."""
    part, material, pieces, length, width, thickness = row
    return [part, material or "-", pieces] + [
        cabinet.cut_text(mm, imperial) for mm in (length, width, thickness)]


def show(lists, about, headings, imperial):
    """Show the cut lists in pyRevit's output window, one table for each
    cabinet type. 'about' is the line under the title."""
    output = script.get_output()
    output.set_title("Cut List")
    output.print_md("# Cut List")
    output.print_md(about)
    # The words on the left, the numbers on the right, so that they line up.
    sides = ["left", "left", "right", "right", "right", "right"]
    for type_name, how_many, rows in lists:
        output.print_html_table(
            [row_texts(row, imperial) for row in rows],
            columns=headings,
            title="{0}: {1}".format(type_name, count_text(how_many, "cabinet")),
            column_head_align_styles=sides,
            column_data_align_styles=sides)


def plain_text(name):
    """A name for the CSV file. Excel runs a text that starts with one of
    these signs as a formula, and a name can come from somebody else's
    model. With a ' in front it stays a text. A dash alone is safe."""
    if name != "-" and name[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + name
    return name


def save_csv(path, lists, headings, imperial):
    """Save the cut lists as one table in a CSV file: a text file with a
    line for each row and commas between the columns. The first two
    columns say which cabinet type the part is for."""
    with io.open(path, "w", encoding="utf-8", newline="") as csv_file:
        # This hidden mark at the start tells Excel how the letters are
        # stored. (The encoding "utf-8-sig" should write it, but in
        # IronPython it puts the mark on every line.)
        csv_file.write(u"\ufeff")
        # The csv module puts quotes around a text where they are needed,
        # such as 23 7/8".
        writer = csv.writer(csv_file)
        writer.writerow(["Cabinet type", "Cabinets"] + headings)
        for type_name, how_many, rows in lists:
            for row in rows:
                texts = row_texts(row, imperial)
                texts[1] = plain_text(texts[1])  # the material
                writer.writerow([plain_text(type_name), how_many] + texts)


# ---------------------------------------------------------------- the steps

# 1. The cabinets are in a project, so a project must be open, not a
#    family.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="It lists the base cabinets that are placed in a project.",
                exitscript=True)

# 2. Find the cabinets: the selected ones, or every one in the project if
#    no base cabinet is selected.
cabinets = millworkrevit.find_cabinets(doc, uidoc.Selection.GetElementIds())
where = "selected"
if not cabinets:
    cabinets = millworkrevit.find_cabinets(doc)
    where = "in the project"
if not cabinets:
    forms.alert("There are no base cabinets in this project.",
                sub_msg="Place one with the Base Cabinet button first.",
                exitscript=True)

# 3. Make the cut list of each type, and show them in the project's unit.
lists = millworkrevit.cut_lists(cabinets)
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL
unit = "in" if imperial else "mm"
headings = ["Part", "Material", "Pieces"] + [
    "{0} ({1})".format(side, unit) for side in ("Length", "Width", "Thickness")]
about = "{0} {1}, {2}.".format(count_text(len(cabinets), "base cabinet"), where,
                               count_text(len(lists), "type"))
show(lists, about, headings, imperial)

# 4. Ask whether to save the list too. No, or Cancel in the next window,
#    stops here. The tables stay open.
if not forms.alert("Save the cut list as a CSV file?",
                   sub_msg="A CSV file opens in Excel.\nNo only shows the list.",
                   ok=False, yes=True, no=True):
    script.exit()
path = forms.save_file(files_filter="CSV file (*.csv)|*.csv",
                       default_name=doc.Title + " - Cut List.csv",
                       title="Save the cut list")
if not path:
    script.exit()

# 5. Save it, and say so in a teal banner that closes by itself. Windows
#    refuses when the old file is still open in Excel.
try:
    save_csv(path, lists, headings, imperial)
except EnvironmentError as error:
    forms.alert("The file could not be saved.",
                sub_msg="If it is open in Excel, close it there and run the tool "
                        "again:\n" + path
                        + "\n\nClick 'Show details' for the exact message.",
                expanded=str(error),
                exitscript=True)
PickBanner("Cut list saved", __revit__, hint="In " + os.path.dirname(path)).show_for(4)
