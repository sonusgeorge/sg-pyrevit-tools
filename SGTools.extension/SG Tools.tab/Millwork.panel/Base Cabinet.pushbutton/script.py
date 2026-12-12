# -*- coding: utf-8 -*-
__doc__ = """Make a base cabinet from separate panels and place it.
____________________________________________________________________
What it does:
Makes a Casework family called "Base Cabinet" from ten panels: the
sides, bottom, top rails, back and toe kick, with 0 to 5 shelves.
Each size you ask for becomes a type of that family, such as
"W600 H870 D560 S1" (S is the number of shelves), with inches in
an imperial project. You can change the sizes and Shelf Count
later in Edit Type.
____________________________________________________________________
How to use:
1. Open a floor plan and click this button.
2. Type the sizes and the shelf count, and click Create.
3. The first time, pick the folder to save the family in.
4. Click to place the cabinet. Press Esc when done.
____________________________________________________________________
Good to know:
- A plain number is in the project's unit: mm in a metric project,
  inches in an imperial one. 600 mm, 24" and 3/4 work in both.
- The cabinet is placed by the middle of its back edge.
- The shelves are evenly spaced.
- Changing a type changes every cabinet of that type.
- Shift+click to make the family file again, in a folder you pick.
____________________________________________________________________
Version 0.4 (December 2026). Tested in Revit 2027."""
__title__ = "Base\nCabinet"
__author__ = "Sonu George"

import os

import clr

# Visibility (shown or collapsed) is part of WPF. IronPython can only
# import from a .NET library after AddReference has loaded it.
clr.AddReference("PresentationCore")
from System.Windows import Visibility

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.Exceptions import InvalidOperationException

from sgtools import STYLES, cabinet, millworkrevit
from sgtools.banner import PickBanner

doc = revit.doc
uidoc = revit.uidoc
app = doc.Application
config = script.get_config()

SHIFT_CLICK = EXEC_PARAMS.config_mode  # True when the button was Shift+clicked


# ---------------------------------------------------------------- the window

class BaseCabinetWindow(forms.WPFWindow):
    """Asks for the cabinet's sizes and shelves. After it closes, 'result' is a
    cabinet.BaseCabinet, or None if it was cancelled.
    'imperial' is True if a plain number means inches, False for mm."""

    def __init__(self, imperial):
        # Load the shared SG Tools look first, then this window's layout.
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "BaseCabinetWindow.xaml")
        self.result = None
        self.imperial = imperial

        # The line at the top says what a plain number means.
        if imperial:
            self.units_tb.Text = "Imperial project: 24 is inches. 600 mm works too."
        else:
            self.units_tb.Text = "Metric project: 600 is mm. 24\" works too."

        # The text box of each size, by its name in cabinet.FIELDS (the
        # box for "width" is width_tb). Filling a box runs
        # field_changed, which writes the size beside it.
        self.boxes = {}
        for key, _parameter, metric_start, imperial_start in cabinet.FIELDS:
            self.boxes[key] = getattr(self, key + "_tb")
            if imperial:
                self.boxes[key].Text = imperial_start
            else:
                self.boxes[key].Text = metric_start
        # The number of shelves is not a size, so it is not in FIELDS.
        self.boxes["shelf_count"] = self.shelf_count_tb
        self.shelf_count_tb.Text = cabinet.START_SHELVES
        self.shelf_count_hint.Text = "0 to {0}".format(cabinet.MAX_SHELVES)

    def window_loaded(self, sender, args):
        # Start in the width, selected, so typing replaces it.
        self.width_tb.Focus()
        self.width_tb.SelectAll()

    def field_changed(self, sender, args):
        """Runs when the text in a size box changes. 'sender' is that
        box."""
        # Write the size beside the box, in the text with the same name
        # but ending in _size: width_tb -> width_size.
        mm = cabinet.read_size(sender.Text, self.imperial)
        beside = getattr(self, sender.Name.replace("_tb", "_size"))
        if mm is None:
            beside.Text = "?"
        else:
            beside.Text = "= " + cabinet.size_text(mm, self.imperial)
        # Hide the problem notice until Create is pressed again.
        self.notice.Visibility = Visibility.Collapsed

    def count_changed(self, sender, args):
        """Runs when the number of shelves changes."""
        self.notice.Visibility = Visibility.Collapsed

    def create_clicked(self, sender, args):
        texts = {}
        for key, box in self.boxes.items():
            texts[key] = box.Text
        result, problem = cabinet.check(texts, self.imperial)
        if problem is not None:
            # Say what is wrong in red, and put the cursor in that box.
            # The window stays open.
            key, message = problem
            self.notice_tb.Text = message
            self.notice.Visibility = Visibility.Visible
            self.boxes[key].Focus()
            self.boxes[key].SelectAll()
            return
        self.result = result
        self.Close()

    def cancel_clicked(self, sender, args):
        self.Close()

    def drag_window(self, sender, args):
        # Lets you move the window by dragging its title bar.
        self.DragMove()


# ---------------------------------------------------------------- making the family

def ask(question, details):
    """Ask a yes/no question. No stops the tool."""
    if not forms.alert(question, sub_msg=details, ok=False, yes=True, no=True):
        script.exit()


def get_folder():
    """The folder to save the family in: picked the first time, then
    remembered. Picked again on Shift+click, or if it has gone."""
    folder = config.get_option("family_folder", "")
    if SHIFT_CLICK or not os.path.isdir(folder):
        folder = forms.pick_folder(title="Pick the folder to save millwork families in")
        if not folder:
            script.exit()
        config.set_option("family_folder", folder)
        script.save_config()
    return folder


def get_template():
    """The Metric Casework template: looked for in Revit's family
    template folder. If it is not there, the file picked last time is
    used, or you are asked to pick it (and that choice is remembered)."""
    template = millworkrevit.find_casework_template(app)
    if template is None:
        picked_before = config.get_option("casework_template", "")
        if os.path.isfile(picked_before):
            template = picked_before
    if template is None:
        forms.alert("The Metric Casework template was not found.",
                    sub_msg="It was looked for in Revit's family template folder:\n{}\n\n"
                            "Pick the file {} next.".format(
                                app.FamilyTemplatePath or "(not set)",
                                millworkrevit.TEMPLATE_NAME))
        template = forms.pick_file(file_ext="rft",
                                   init_dir=app.FamilyTemplatePath or "",
                                   title="Pick the Metric Casework family template (.rft)")
        if not template:
            script.exit()
        config.set_option("casework_template", template)
        script.save_config()
    return template


def make_family(base_cabinet):
    """Make the family file and load it into the project. Returns the
    loaded family and the folder the file is in."""
    folder = get_folder()
    path = os.path.join(folder, cabinet.FAMILY_NAME + ".rfa")
    if os.path.isfile(path):
        ask("Replace the family file that is already there?",
            path + "\n\nYes makes the file again. Anything changed in it by "
                   "hand is lost.\nNo stops the tool. To use that file as it "
                   "is, load it into the project yourself and run the tool "
                   "again.")
    template = get_template()
    try:
        millworkrevit.make_family_file(app, template, base_cabinet, path)
    except Exception as error:
        forms.alert("The family could not be made, so nothing was loaded.",
                    sub_msg="If this file is open in Revit, close it and try "
                            "again:\n" + path + "\n\nClick 'Show details' for "
                            "Revit's message.",
                    expanded=str(error),
                    exitscript=True)
    try:
        family = millworkrevit.load_family(doc, path, cabinet.FAMILY_NAME)
    except Exception as error:
        forms.alert("The family was saved, but Revit could not load it into "
                    "the project.",
                    sub_msg="It is saved as:\n" + path
                            + "\n\nClick 'Show details' for Revit's message.",
                    expanded=str(error),
                    exitscript=True)
    return family, folder


# ---------------------------------------------------------------- the steps

# 1. The cabinet is placed in the open project, so a project must be
#    open, not a family.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="The cabinet is loaded into the open project and "
                        "placed there.",
                exitscript=True)

# 2. Ask for the sizes and shelves, in the project's unit: inches in an
#    imperial project, mm in a metric one. The window checks them before
#    it closes. Cancel, Esc or the x stops the tool.
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL
window = BaseCabinetWindow(imperial)
window.show_dialog()
base_cabinet = window.result
if base_cabinet is None:
    script.exit()
type_name = base_cabinet.type_name()

# 3. The family. If the project has it already, with everything this
#    version needs, it is used as it is. Otherwise, or on Shift+click, it
#    is made and loaded. Ask before replacing one that is in the project.
family = millworkrevit.find_family(doc, cabinet.FAMILY_NAME)
is_ours = family is not None and millworkrevit.is_our_cabinet(doc, family)
is_ready = is_ours and millworkrevit.is_up_to_date(doc, family)
if is_ours and not is_ready:
    ask("Update the family \"{}\" in this project?".format(cabinet.FAMILY_NAME),
        "An earlier version of this tool made it, without shelves.\nYes makes "
        "the family again and loads it. Cabinets that are already placed keep "
        "their sizes and get no shelves, but anything changed by hand in the "
        "family is lost.\nNo stops the tool.")
elif family is not None and not is_ours:
    ask("Replace the family \"{}\" in this project?".format(cabinet.FAMILY_NAME),
        "This project has a family of that name that this tool did not make. "
        "Yes replaces it, and cabinets placed with it change.\nNo stops the "
        "tool, so you can rename that family first.")
folder = None  # stays None when no file was made
if not is_ready or SHIFT_CLICK:
    family, folder = make_family(base_cabinet)

# 4. The type for this size and number of shelves. If there is one of
#    that name with other sizes, ask first, because placed cabinets of
#    that type change too.
symbol = millworkrevit.find_type(doc, family, type_name)
if symbol is not None and not millworkrevit.has_sizes(symbol, base_cabinet):
    ask("Change the type \"{}\"?".format(type_name),
        "This project has that type with other sizes, for example another "
        "panel thickness, toe kick or number of shelves.\nYes gives it the "
        "sizes you typed, and every cabinet of that type changes.\nNo stops "
        "the tool.")
try:
    symbol = millworkrevit.ready_type(doc, family, base_cabinet)
except Exception as error:
    forms.alert("Revit could not make the type \"{}\".".format(type_name),
                sub_msg="Click 'Show details' for Revit's message.",
                expanded=str(error),
                exitscript=True)

# 5. Let the user place it, as many times as they like, until Esc. A
#    banner at the top of Revit says what to do. "finally" closes it
#    however placing ends (a window can only be closed once).
#    Revit refuses to place it in some views, such as a sheet.
full_name = cabinet.FAMILY_NAME + " " + type_name
refused = False
banner = PickBanner("Click to place " + full_name, __revit__)
banner.show()
try:
    millworkrevit.place(uidoc, symbol)
except InvalidOperationException:
    refused = True
finally:
    banner.Close()
if refused:
    forms.alert("The cabinet is ready, but it can't be placed in this view.",
                sub_msg="Open a floor plan, then run the tool again there, or "
                        "place it from the Project Browser (Families > "
                        "Casework > {}).".format(cabinet.FAMILY_NAME),
                exitscript=True)

# 6. If the family file was made, say where it is, in a teal banner that
#    closes by itself.
if folder is not None:
    PickBanner(cabinet.FAMILY_NAME + " family saved", __revit__,
               hint="In " + folder).show_for(4)
