# -*- coding: utf-8 -*-
__doc__ = """Make a base cabinet family of a fixed size and place it.
____________________________________________________________________
What it does:
Makes a new Casework family with a carcass box sitting on a toe
kick, saves it as "Base Cabinet W600 H870 D560.rfa" (with your
sizes), loads it into the project and lets you place it.
____________________________________________________________________
How to use:
1. Open a floor plan and click this button.
2. Type the sizes in mm and click Create.
3. The first time, pick the folder to save families in.
4. Click to place the cabinet. Press Esc when done.
____________________________________________________________________
Good to know:
- The cabinet is placed by the middle of its back edge.
- A family of the same name is replaced, in the folder and in
  the project.
- Sizes are rounded to 0.1 mm.
- Shift+click to pick a different save folder.
____________________________________________________________________
Version 0.1 (December 2026). Not yet tested in Revit."""
__title__ = "Base\nCabinet"
__author__ = "Sonu George"

import os

import clr

# Visibility (shown or collapsed) is part of WPF. IronPython can only
# import from a .NET library after AddReference has loaded it.
clr.AddReference("PresentationCore")
from System.Windows import Visibility

from pyrevit import revit, forms, script, EXEC_PARAMS
from Autodesk.Revit.Exceptions import InvalidOperationException

from sgtools import STYLES, cabinet, millworkrevit
from sgtools.banner import PickBanner

doc = revit.doc
uidoc = revit.uidoc
app = doc.Application
config = script.get_config()

SHIFT_CLICK = EXEC_PARAMS.config_mode  # True when the button was Shift+clicked


class BaseCabinetWindow(forms.WPFWindow):
    """Asks for the cabinet's sizes. After it closes, 'result' is a
    cabinet.BaseCabinet, or None if it was cancelled."""

    def __init__(self):
        # Load the shared SG Tools look first, then this window's layout.
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "BaseCabinetWindow.xaml")
        self.result = None

        # The text box of each size, by its key in cabinet.FIELDS (the
        # box for "width" is width_tb), filled with the default size.
        # Filling a box runs field_changed, which only needs the notice,
        # and the notice already exists.
        self.boxes = {}
        for key, label, default in cabinet.FIELDS:
            box = getattr(self, key + "_tb")
            box.Text = cabinet.mm_text(default)
            self.boxes[key] = box

    def window_loaded(self, sender, args):
        # Start in the width, selected, so typing replaces it.
        self.width_tb.Focus()
        self.width_tb.SelectAll()

    def field_changed(self, sender, args):
        # Typing in any box hides the problem notice until Create is
        # pressed again.
        self.notice.Visibility = Visibility.Collapsed

    def create_clicked(self, sender, args):
        texts = {}
        for key, box in self.boxes.items():
            texts[key] = box.Text
        result, problem = cabinet.check(texts)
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


# 1. The cabinet is loaded into the open project and placed there, so a
#    project must be open, not a family.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="The cabinet is loaded into the open project and "
                        "placed there.",
                exitscript=True)

# 2. Ask for the sizes. The window checks them before it closes.
#    Cancel, Esc or the x stops the tool.
window = BaseCabinetWindow()
window.show_dialog()
base_cabinet = window.result
if base_cabinet is None:
    script.exit()

# 3. The folder to save families in: picked the first time, then
#    remembered. Picked again on Shift+click, or if it has gone.
folder = config.get_option("family_folder", "")
if SHIFT_CLICK or not os.path.isdir(folder):
    folder = forms.pick_folder(title="Pick the folder to save millwork families in")
    if not folder:
        script.exit()
    config.set_option("family_folder", folder)
    script.save_config()

# 4. The Metric Casework template: looked for in Revit's family template
#    folder. If it is not there, the file picked last time is used, or
#    you are asked to pick it (and that choice is remembered).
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

# 5. Make the family in its own document, draw the solids (one
#    Transaction), save it in the folder and close it.
path = os.path.join(folder, base_cabinet.file_name())
try:
    millworkrevit.make_family_file(app, template, base_cabinet, path)
except Exception as error:
    forms.alert("The family could not be made, so nothing was loaded.",
                sub_msg="If this file is open in Revit, close it and try again:\n"
                        + path + "\n\nClick 'Show details' for Revit's message.",
                expanded=str(error),
                exitscript=True)

# 6. Load it into the project (one Transaction), replacing a family of
#    the same name if one is loaded.
try:
    symbol = millworkrevit.load_family(doc, path, base_cabinet.name())
except Exception as error:
    forms.alert("The family was saved, but Revit could not load it into "
                "the project.",
                sub_msg="It is saved as:\n" + path
                        + "\n\nClick 'Show details' for Revit's message.",
                expanded=str(error),
                exitscript=True)

# 7. Let the user place it, as many times as they like, until Esc. A
#    banner at the top of Revit says what to do. "finally" closes it
#    however placing ends (a window can only be closed once).
#    Revit refuses to place it in some views, such as a sheet.
refused = False
banner = PickBanner("Click to place " + base_cabinet.name(), __revit__)
banner.show()
try:
    millworkrevit.place(uidoc, symbol)
except InvalidOperationException:
    refused = True
finally:
    banner.Close()
if refused:
    forms.alert("The family is loaded, but it can't be placed in this view.",
                sub_msg="Open a floor plan, then place it from the Project "
                        "Browser (Families > Casework > {}), or run the tool "
                        "again there.".format(base_cabinet.name()),
                exitscript=True)

# 8. Say where the family was saved, in a teal banner that closes by
#    itself.
PickBanner(base_cabinet.name() + " is loaded", __revit__,
           hint="Saved in " + folder).show_for(4)
