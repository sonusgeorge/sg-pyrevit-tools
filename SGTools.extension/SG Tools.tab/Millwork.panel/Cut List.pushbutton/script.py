# -*- coding: utf-8 -*-
__doc__ = """List the panels to cut for base cabinets and countertops.
____________________________________________________________________
What it does:
Makes a table for each Base Cabinet and Countertop type: every
part, its material, how many pieces to cut, and its length, width
and thickness. You can put the tables on your cabinet sheets, and
save the list as a CSV file, which opens in Excel.
____________________________________________________________________
How to use:
1. Select the base cabinets and countertops you want in the list.
   Select nothing to list every one in the project.
2. Click this button. The tables open in a window.
3. Add to sheet puts each table on the sheets that Cabinet Sheet
   made for its type. Save CSV makes the file. The window stays
   open, so you can do both, or click Close to do neither.
____________________________________________________________________
Good to know:
- Sizes are in mm in a metric project, and in inches in an
  imperial one.
- In the window and in the CSV file, Pieces is for all the listed
  cabinets of that type together. On the sheet it is for one
  cabinet, because the sheet shows one. The title there says so.
- Length is always the longer side. It says nothing about the
  direction of the wood grain.
- A dash means that no material was chosen. Choose it in the Base
  Cabinet window, or later in Edit Type.
- Changes you made in Edit Type are included. Shelves, doors and
  drawers that are not shown are left out. A drawer over doors
  adds a drawer rail. Each drawer box adds two drawer sides, a
  drawer box front, a drawer back and a drawer bottom. A sink
  base has a false front, and no back, top rails or shelves.
- A countertop has a row for itself, and one for its sink cut-out,
  with the bowl depth as its thickness. For a real sink, Material
  has the sink's name. Countertops have no sheets yet, so Add to
  sheet leaves them out.
- A type without sheets is skipped. Run Cabinet Sheet first.
- The table goes in an empty place on the sheet, with letters as
  large as fit there. If there is no room, it gets a sheet of its
  own. You can move it.
- The table does not update by itself. Click Add to sheet again
  after a change: it gets the new numbers and stays where it is.
  Cabinet Sheet does that too when it makes sheets again.
- Do not type in the table. The next update replaces its texts.
- One Undo takes back the table of one cabinet type.
- Cabinets inside a selected group are not seen as selected.
____________________________________________________________________
Version 0.6 (December 2026), countertops with real sinks. Not yet
tested by hand.
Version 0.4 (drawers) was tested in Revit 2027, 0.1 also in 2024."""
__title__ = "Cut\nList"
__author__ = "Sonu George"

import csv
import io
import os

import clr
clr.AddReference("PresentationFramework")  # WPF, for the window
clr.AddReference("PresentationCore")
from System.Windows import SystemParameters, Visibility

from pyrevit import revit, DB, forms

from sgtools import (STYLES, cabinet, countertop, countertoprevit,
                     millworkrevit, sheetrevit, sheettable)

doc = revit.doc
uidoc = revit.uidoc

# How much of the screen's height the window needs besides the tables.
AROUND_TABLES = 300


# ---------------------------------------------------------------- texts

def count_text(count, word):
    """A number with its word: 1 cabinet, 2 cabinets."""
    if count == 1:
        return "1 " + word
    return "{0} {1}s".format(count, word)


def numbers(sheets):
    """The numbers of some sheets as one text, such as "A101, A102"."""
    return ", ".join(sheet.SheetNumber for sheet in sheets)


# ---------------------------------------------------------------- the CSV file

def plain_text(name):
    """A name for the CSV file. Excel runs a text that starts with one of
    these signs as a formula, and a name can come from somebody else's
    model. With a ' in front it stays a text. A dash alone is safe."""
    if name != "-" and name[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + name
    return name


def save_csv(path, lists, imperial):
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
        writer.writerow(["Cabinet type", "Cabinets"] + headings(imperial))
        for type_name, how_many, rows, _symbol in lists:
            for row in rows:
                texts = cabinet.cut_texts(row, imperial)
                texts[1] = plain_text(texts[1])  # the material
                writer.writerow([plain_text(type_name), how_many] + texts)


def headings(imperial):
    """The headings in the CSV file, such as "Length (mm)"."""
    unit = "in" if imperial else "mm"
    return cabinet.CUT_HEADINGS[:3] + [
        "{0} ({1})".format(side, unit) for side in cabinet.CUT_HEADINGS[3:]]


# ---------------------------------------------------------------- the window

class Row(object):
    """A row of a table in the window. The window looks for texts with
    these names, such as {Binding part}."""

    def __init__(self, texts):
        (self.part, self.material, self.pieces,
         self.length, self.width, self.thickness) = texts


class Table(object):
    """A table in the window: the cut list of one cabinet type."""

    def __init__(self, cut, imperial):
        self.type_name, how_many, rows, self.symbol = cut
        self.is_countertop = (self.symbol.Family.Name
                              == countertop.FAMILY_NAME)
        self.cabinets = count_text(
            how_many, "countertop" if self.is_countertop else "cabinet")
        self.rows = [Row(cabinet.cut_texts(row, imperial)) for row in rows]
        self.imperial = imperial
        self.look_for_sheets()

    def look_for_sheets(self):
        """Find the sheets of this type, and write in 'sheets' what the
        window says about them."""
        if self.is_countertop:
            self.found = []
            self.sheets = "No sheets for countertops yet"
            return
        self.found = sheetrevit.find_sheets(doc, self.symbol)
        if not self.found:
            self.sheets = "No sheet yet"
            return
        on_sheets, is_old = sheettable.look_up(doc, self.found, self.imperial)
        if on_sheets:
            self.sheets = "On sheet " + numbers(on_sheets)
            if is_old:
                self.sheets += ", with old numbers"
        else:
            self.sheets = "Not yet on " + numbers(self.found)


class CutListWindow(forms.WPFWindow):
    """Shows the cut lists, saves them, and puts them on the sheets. After
    it closes, 'sheet' is the first sheet that got a table, or None."""

    def __init__(self, lists, about, imperial):
        # Load the shared SG Tools look first, then this window's layout.
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "CutListWindow.xaml")
        self.lists = lists
        self.imperial = imperial
        self.sheet = None
        self.about_tb.Text = about
        self.items = [Table(cut, imperial) for cut in lists]
        self.tables.ItemsSource = self.items
        # As high as the screen allows, but not higher than 700.
        self.tables_scroll.MaxHeight = max(200, min(
            700, SystemParameters.WorkArea.Height - AROUND_TABLES))

    def say(self, done="", problem=""):
        """Show the green message, the red one, or both. An empty text
        hides its message."""
        for text, box, notice in [
                (done, self.done_tb, self.done_notice),
                (problem, self.problem_tb, self.problem_notice)]:
            box.Text = text
            notice.Visibility = (Visibility.Visible if text
                                 else Visibility.Collapsed)

    def save_clicked(self, sender, args):
        """Save CSV: ask where, and save the list there."""
        path = forms.save_file(files_filter="CSV file (*.csv)|*.csv",
                               default_name=doc.Title + " - Cut List.csv",
                               title="Save the cut list")
        if not path:
            return
        # Windows refuses when the old file is still open in Excel.
        try:
            save_csv(path, self.lists, self.imperial)
        except EnvironmentError as error:
            self.say(problem="The file could not be saved. If it is open in "
                             "Excel, close it there and click Save CSV again."
                             "\n" + str(error))
            return
        self.say(done="Saved as {0} in {1}.".format(
            os.path.basename(path), os.path.dirname(path)))

    def add_clicked(self, sender, args):
        """Add to sheet: put each table on the sheets of its type. What goes
        wrong with one type does not stop the others."""
        added = []      # the numbers of the sheets that got a table
        no_sheets = []  # the names of the types without sheets
        problems = []
        for item in self.items:
            if item.is_countertop:
                continue  # countertops have no sheets yet
            # Look again, because the sheets can have changed since.
            item.look_for_sheets()
            if not item.found:
                no_sheets.append(item.type_name)
                continue
            try:
                sheets, fits = sheettable.add_to_sheets(doc, item.found,
                                                        self.imperial)
            except Exception as error:
                problems.append("{0} is not changed, because something went "
                                "wrong: {1}".format(item.type_name, error))
                continue
            added.append(numbers(sheets))
            self.sheet = self.sheet or sheets[0]
            if not fits:
                problems.append("{0} does not fit on {1}. Use a larger title "
                                "block.".format(item.type_name,
                                                numbers(sheets)))
            if sheetrevit.is_out_of_date(item.found, item.symbol,
                                         self.imperial):
                problems.append("The drawings on {0} are out of date. Run "
                                "Cabinet Sheet to make them again.".format(
                                    numbers(item.found)))
            item.look_for_sheets()
        if no_sheets:
            problems.append("No sheet yet for {0}. Run Cabinet Sheet first, "
                            "then add the cut list.".format(
                                ", ".join(no_sheets)))
        self.say(done="The cut list is on {0}.".format(", ".join(added))
                 if added else "", problem="\n".join(problems))
        self.tables.Items.Refresh()  # show the new sheet numbers

    def close_clicked(self, sender, args):
        self.Close()

    def drag_window(self, sender, args):
        # Lets you move the window by dragging its title bar.
        self.DragMove()


# ---------------------------------------------------------------- the steps

# 1. The cabinets are in a project, so a project must be open, not a
#    family.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="It lists the base cabinets that are placed in a project.",
                exitscript=True)

# 2. Find the cabinets and countertops: the selected ones, or every one
#    in the project if none is selected.
selected = uidoc.Selection.GetElementIds()
cabinets = millworkrevit.find_cabinets(doc, selected)
tops = countertoprevit.find_countertops(doc, selected)
where = "selected"
if not cabinets and not tops:
    cabinets = millworkrevit.find_cabinets(doc)
    tops = countertoprevit.find_countertops(doc)
    where = "in the project"
if not cabinets and not tops:
    forms.alert("There are no base cabinets or countertops in this project.",
                sub_msg="Place one with the Base Cabinet or Countertop "
                        "button first.",
                exitscript=True)

# 3. Make the cut list of each type, in the project's unit: the cabinets
#    first, then the countertops.
lists = millworkrevit.cut_lists(cabinets) + countertoprevit.cut_lists(tops)
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL
found = [count_text(len(cabinets), "cabinet")] if cabinets else []
if tops:
    found.append(count_text(len(tops), "countertop"))
about = "{0} {1}, {2}. Sizes in {3}.".format(
    " and ".join(found), where,
    count_text(len(lists), "type"), "inches" if imperial else "mm")

# 4. Show them in a window. Its buttons save the list and put the tables
#    on the sheets. It stays open until it is closed.
window = CutListWindow(lists, about, imperial)
window.show_dialog()

# 5. If a sheet got a table, open that sheet.
if window.sheet:
    uidoc.ActiveView = window.sheet
