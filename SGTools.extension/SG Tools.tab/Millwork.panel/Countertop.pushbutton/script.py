# -*- coding: utf-8 -*-
__doc__ = """Make a countertop, with a sink cut-out if you like, and place it.
____________________________________________________________________
What it does:
Makes a Casework family called "Countertop": a slab with a
rectangular cut-out and a bowl under it for a kitchen sink or a
washbasin, or without one. Each size becomes a type, such as
"L1800 D600 T30 SINK 760x450x200". Select base cabinets first and
it lies on them: as long as the row, deep enough to reach past the
doors, with the sink over the sink base.
____________________________________________________________________
How to use:
1. Select the base cabinets of one straight row, or nothing.
2. Click this button. Choose the sink and type the sizes; the
   preview shows the countertop. Choose the materials.
3. Click Create. Over selected cabinets it is placed at once.
   With nothing selected, click where the middle of its back edge
   goes; it is placed at base cabinet height, its front facing down
   the screen.
____________________________________________________________________
Good to know:
- The family file is saved in the same folder as the Base Cabinet.
  Shift+click makes it again.
- The cut-out is in the middle of the depth. Its place along the
  countertop is Sink Position in Properties: from the left end to
  the middle of the cut-out. Keep the cut-out inside the countertop
  when you change sizes in Edit Type.
- Taps and pipes are not drawn. Cut List lists the countertop and
  its cut-out. Cabinet Sheet does not draw it yet.
____________________________________________________________________
Version 0.1 (December 2026). Not yet tested by hand."""
__title__ = "Counter-\ntop"
__author__ = "Sonu George"
__helpurl__ = "https://github.com/sonusgeorge/sg-pyrevit-tools#millwork"

import os

import clr

# Parts of WPF, which makes the window. IronPython can only import from a
# .NET library after AddReference has loaded it.
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
clr.AddReference("WindowsBase")  # holds DispatcherTimer
from System import TimeSpan
from System.Collections.Generic import List
from System.Windows import Visibility
from System.Windows.Threading import DispatcherTimer
from System.Windows.Controls import TextBox, TextChangedEventHandler
from System.Windows.Controls.Primitives import TextBoxBase

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools import STYLES, cabinet, countertop, countertoprevit, millworkrevit
from sgtools.banner import PickBanner
from sgtools.preview import Preview

doc = revit.doc
uidoc = revit.uidoc
app = doc.Application

SHIFT_CLICK = EXEC_PARAMS.config_mode  # True when the button was Shift+clicked

# The save folder and the template are the Base Cabinet's settings, so the
# millwork families share one folder. The date of this family's file is
# this button's own.
SHARED = "Base Cabinet_config"
FOLDER_SETTING = "family_folder"
TEMPLATE_SETTING = "casework_template"
DATE_SETTING = "family_date_" + app.VersionNumber

# All the sizes show in the picture all the time: there are few.
ALWAYS_SHOWN = ("length", "depth", "thickness", "sink_width", "bowl_depth")

PAUSE_SECONDS = 1.0

# The height of a countertop placed without cabinets: on a base cabinet of
# the usual height (cabinet.FIELDS starts the height at 870 mm or 34 1/2").
FREE_HEIGHT = {False: 870.0, True: 876.3}


def remembered(name, default, section=None):
    """A setting, or 'default'. reload=True reads the file again first,
    so one open Revit does not undo what another one saved."""
    return script.get_config(section, reload=True).get_option(name, default)


def remember(name, value, section=None):
    script.get_config(section, reload=True).set_option(name, value)
    script.save_config()


def saved_folder():
    folder = remembered(FOLDER_SETTING, "", SHARED)
    if os.path.isdir(folder):
        return folder
    return ""


def pick_folder(owner=None):
    folder = forms.pick_folder(title="Pick the folder to save millwork families in",
                               owner=owner)
    if folder:
        remember(FOLDER_SETTING, folder, SHARED)
    return folder


def mm_text(mm, imperial):
    """A size to put in a box: 1800 or 70 7/8"."""
    if imperial:
        return cabinet.inch_text(float(mm))
    return cabinet.number_text(float(mm), 1)


# ---------------------------------------------------------------- the window

class CountertopWindow(forms.WPFWindow):
    """Asks for the sizes, the sink and the materials. After it closes,
    'result' is the checked countertop.Countertop, or None.

    'over' is what the countertop lies on: None, or (length, depth,
    middle, sink middle) from countertop.over_cabinets, and 'about' the
    sentence that says so."""

    def __init__(self, imperial, material_names, over, about):
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "CountertopWindow.xaml")
        self.result = None
        self.imperial = imperial
        self.material_names = material_names
        self.over = over
        self.preview = None

        if imperial:
            self.units_tb.Text = "Imperial project: 24 is inches. 600 mm works too."
        else:
            self.units_tb.Text = "Metric project: 600 is mm. 24\" works too."
        self.cabinets_tb.Text = about
        if SHIFT_CLICK:
            self.shift_tb.Visibility = Visibility.Visible

        # The boxes, by their names in countertop.FIELDS and SINK_FIELDS.
        self.boxes = {}
        for key, _parameter, metric_start, imperial_start in countertop.FIELDS:
            self.boxes[key] = getattr(self, key + "_tb")
            self.boxes[key].Text = imperial_start if imperial else metric_start
        for key, _parameter in countertop.SINK_FIELDS:
            self.boxes[key] = getattr(self, key + "_tb")
        # Over cabinets, the length and depth come from them.
        kind = countertop.NO_SINK
        if over is not None:
            length, depth, _middle, sink_middle = over
            self.length_tb.Text = mm_text(length, imperial)
            self.depth_tb.Text = mm_text(depth, imperial)
            if sink_middle is not None:
                kind = countertop.KITCHEN_SINK
        self.fill_sink_sizes(countertop.KITCHEN_SINK)
        self.sink_cb.SelectedIndex = [countertop.NO_SINK, countertop.KITCHEN_SINK,
                                      countertop.WASHBASIN].index(kind)
        self.grey_sink_boxes()
        self.fill_materials()
        self.show_folder()

        self.pause_timer = DispatcherTimer()
        self.pause_timer.Interval = TimeSpan.FromSeconds(PAUSE_SECONDS)
        self.pause_timer.Tick += self.pause_over
        self.Closed += self.window_closed

        self.preview = Preview(self.preview_canvas, ALWAYS_SHOWN)
        self.redraw()
        for box in self.boxes.values():
            box.GotKeyboardFocus += self.box_entered

    def fill_materials(self):
        """Fill the two lists with "None" and the project's materials. Each
        starts with the one chosen last time, if the project has it."""
        for key, _parameter in countertop.MATERIAL_FIELDS:
            box = getattr(self, key + "_cb")
            for name in [cabinet.NO_MATERIAL] + self.material_names:
                box.Items.Add(name)
            last = cabinet.find_name(remembered(key, ""), self.material_names)
            box.Text = last or cabinet.NO_MATERIAL
            box.AddHandler(TextBoxBase.TextChangedEvent,
                           TextChangedEventHandler(self.material_changed))
            self.boxes[key] = box

    def sink_kind(self):
        item = self.sink_cb.SelectedItem
        return item.Tag if item is not None else countertop.NO_SINK

    def fill_sink_sizes(self, kind):
        """Put the usual sizes of this kind of sink in its boxes."""
        texts = countertop.sink_starts(kind, self.imperial)
        for (key, _parameter), text in zip(countertop.SINK_FIELDS, texts):
            self.boxes[key].Text = text

    def grey_sink_boxes(self):
        has_sink = self.sink_kind() != countertop.NO_SINK
        for key, _parameter in countertop.SINK_FIELDS:
            self.boxes[key].IsEnabled = has_sink
        self.sink_material_cb.IsEnabled = has_sink

    def typed(self):
        texts = dict((key, box.Text) for key, box in self.boxes.items())
        texts["sink"] = self.sink_kind()
        return texts

    def position(self, texts):
        """Where the sink goes, from the left end in mm: over the sink
        base, or None for the middle. The countertop is centred on the
        row, so a length typed by hand moves its left end."""
        if self.over is None or self.over[3] is None:
            return None
        length = cabinet.read_size(texts.get("length", ""), self.imperial)
        if length is None:
            return None
        _row_length, _depth, middle, sink_middle = self.over
        return sink_middle - (middle - length / 2.0)

    def check(self):
        texts = self.typed()
        return countertop.check(texts, self.imperial, self.position(texts))

    def redraw(self):
        """Draw the countertop as typed now. While it can't work, the last
        picture stays, pale, and after a pause pause_over says why."""
        if self.preview is None:
            return
        self.pause_timer.Stop()
        result, problem = self.check()
        if problem is not None:
            self.preview.fade()
            self.pause_timer.Start()
            return
        self.preview.show(countertop.preview_boxes(result.sizes,
                                                   result.sink_position()),
                          [], countertop.dimensions(result))

    def box_entered(self, sender, args):
        self.preview.mark(sender.Name.replace("_tb", ""))

    def show_folder(self):
        folder = saved_folder()
        names = folder.split("\\")
        if not folder:
            self.folder_tb.Text = "Not picked yet"
        elif len(names) > 2:
            self.folder_tb.Text = "...\\" + "\\".join(names[-2:])
        else:
            self.folder_tb.Text = folder
        self.folder_tb.ToolTip = folder or None

    def change_folder_clicked(self, sender, args):
        pick_folder(owner=self)
        self.show_folder()

    def window_loaded(self, sender, args):
        self.length_tb.Focus()
        self.length_tb.SelectAll()

    def field_changed(self, sender, args):
        """Write the size beside the box, and draw again."""
        mm = cabinet.read_size(sender.Text, self.imperial)
        beside = getattr(self, sender.Name.replace("_tb", "_size"))
        beside.Text = "?" if mm is None else "= " + cabinet.size_text(mm, self.imperial)
        self.notice.Visibility = Visibility.Collapsed
        self.redraw()

    def sink_changed(self, sender, args):
        """Choosing a kind of sink fills its usual sizes."""
        kind = self.sink_kind()
        if kind != countertop.NO_SINK and self.preview is not None:
            self.fill_sink_sizes(kind)
        self.grey_sink_boxes()
        self.notice.Visibility = Visibility.Collapsed
        self.redraw()

    def material_changed(self, sender, args):
        name = cabinet.read_material(sender.Text)
        is_new = name and cabinet.find_name(name, self.material_names) is None
        mark = getattr(self, sender.Name.replace("_cb", "_new"))
        mark.Visibility = Visibility.Visible if is_new else Visibility.Collapsed

    def show_problem(self, problem):
        self.notice_tb.Text = problem[1]
        self.notice.Visibility = Visibility.Visible

    def pause_over(self, sender, args):
        self.pause_timer.Stop()
        _result, problem = self.check()
        if problem is not None:
            self.show_problem(problem)

    def window_closed(self, sender, args):
        self.pause_timer.Stop()

    def create_clicked(self, sender, args):
        result, problem = self.check()
        if problem is not None:
            self.pause_timer.Stop()
            self.show_problem(problem)
            box = self.boxes[problem[0]]
            box.Focus()
            if isinstance(box, TextBox):
                box.SelectAll()
            return
        self.result = result
        self.Close()

    def cancel_clicked(self, sender, args):
        self.Close()

    def drag_window(self, sender, args):
        self.DragMove()


# ---------------------------------------------------------------- the family

def ask(question, details):
    """Ask a yes/no question. No stops the tool."""
    if not forms.alert(question, sub_msg=details, ok=False, yes=True, no=True):
        script.exit()


def get_template():
    """The Metric Casework template, as the Base Cabinet finds it."""
    template = millworkrevit.find_casework_template(app)
    if template is None:
        picked_before = remembered(TEMPLATE_SETTING, "", SHARED)
        if os.path.isfile(picked_before):
            template = picked_before
    if template is None:
        forms.alert("The Metric Casework template was not found.",
                    sub_msg="Pick the file {} next.".format(
                        millworkrevit.TEMPLATE_NAME))
        template = forms.pick_file(file_ext="rft",
                                   init_dir=app.FamilyTemplatePath or "",
                                   title="Pick the Metric Casework family template (.rft)")
        if not template:
            script.exit()
        remember(TEMPLATE_SETTING, template, SHARED)
    return template


def can_use_file(path):
    """True to use the saved family file, False to make it (again)."""
    if not os.path.isfile(path):
        return False
    if millworkrevit.is_open(app, path):
        forms.alert("The family file is open in Revit.",
                    sub_msg="Save and close it, then run the tool again:\n" + path,
                    exitscript=True)
    if SHIFT_CLICK:
        ask("Make the family file again?",
            path + "\n\nYes replaces it. Revit keeps the old one beside it, "
                   "with a number in its name.\nNo stops the tool.")
        return False
    problem = countertoprevit.file_problem(app, path)
    if problem is not None:
        ask("The saved family file can't be used. Make a new one?",
            problem + "\n" + path + "\n\nYes replaces it.\nNo stops the tool.")
        return False
    if millworkrevit.file_date(path) == remembered(DATE_SETTING, 0):
        return True
    use, make, cancel = "Use it", "Make a new one", "Cancel"
    answer = forms.alert("Use this family file?",
                         sub_msg="It is not as this tool last saved it. It was "
                                 "changed by hand, or somebody else made it:\n"
                                 + path, options=[use, make, cancel])
    if answer == use:
        remember(DATE_SETTING, millworkrevit.file_date(path))
        return True
    if answer == make:
        return False
    script.exit()


def get_family(top):
    """Load the family, from the saved file or a new one."""
    folder = saved_folder() or pick_folder()
    if not folder:
        script.exit()
    path = countertoprevit.file_path(app, folder)
    if can_use_file(path):
        news = "Used the saved {} family".format(countertop.FAMILY_NAME)
    else:
        news = "{} family saved".format(countertop.FAMILY_NAME)
        try:
            countertoprevit.make_family_file(app, get_template(), top, path)
        except Exception as error:
            forms.alert("The family could not be made, so nothing was loaded.",
                        sub_msg="Check that you can save files here:\n" + path
                                + "\n\nClick 'Show details' for Revit's message.",
                        expanded=str(error), exitscript=True)
        remember(DATE_SETTING, millworkrevit.file_date(path))
    try:
        family = countertoprevit.load_family(doc, path)
    except Exception as error:
        forms.alert("Revit could not load the family into the project.",
                    sub_msg="Its file is:\n" + path,
                    expanded=str(error), exitscript=True)
    return family, news, path


# ---------------------------------------------------------------- the steps

# 1. A project must be open.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="The countertop is loaded into the open project and "
                        "placed there.",
                exitscript=True)
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL

# 2. The selected base cabinets, if any: they must be in one straight row.
cabinets = millworkrevit.find_cabinets(doc, uidoc.Selection.GetElementIds())
row = over = None
if cabinets:
    row = countertoprevit.Row(cabinets)
    if row.problem:
        forms.alert("The countertop can't lie on these cabinets.",
                    sub_msg=row.problem, exitscript=True)
    over = countertop.over_cabinets(row.runs, imperial)
    about = "Over {0} selected base cabinet{1}.".format(
        len(cabinets), "" if len(cabinets) == 1 else "s")
    if over[3] is not None:
        about += " The sink goes over the sink base."
else:
    about = ("No base cabinets selected: after Create, click where the "
             "middle of its back edge goes.")

# 3. Ask for the sizes, the sink and the materials.
material_names = sorted(millworkrevit.project_materials(doc),
                        key=lambda name: name.lower())
window = CountertopWindow(imperial, material_names, over, about)
window.show_dialog()
top = window.result
if top is None:
    script.exit()
for key, parameter in countertop.MATERIAL_FIELDS:
    remember(key, top.materials[parameter])

# 4. The family: used as it is if the project has this version of it,
#    otherwise (or on Shift+click) loaded from its file.
family = countertoprevit.find_family(doc)
old_ids = []
if family is not None:
    old_ids = [old.Id for old in millworkrevit.family_types(doc, family)]
    if not countertoprevit.is_ours(doc, family):
        ask("Replace the family \"{}\" in this project?".format(countertop.FAMILY_NAME),
            "This project has a family of that name that this tool did not "
            "make. Yes replaces it, and what was placed with it changes.\n"
            "No stops the tool, so you can rename that family first.")
news = path = None
if family is None or not countertoprevit.is_ours(doc, family) or SHIFT_CLICK:
    family, news, path = get_family(top)

# 5. The type: one with exactly these sizes and materials, or a new one.
try:
    symbol = countertoprevit.ready_type(doc, family, top)
    if news is not None:
        countertoprevit.delete_extra_types(doc, family, symbol, old_ids)
except Exception as error:
    forms.alert("Revit could not make the type \"{}\".".format(top.type_name()),
                sub_msg="Click 'Show details' for Revit's message.",
                expanded=str(error), exitscript=True)
full_name = countertop.FAMILY_NAME + " " + revit.query.get_name(symbol)

# 6. Place it: over the cabinets at once, or where the user clicks.
if row is not None:
    placed = countertoprevit.place_on(doc, symbol, row, over[2],
                                      top.sink_position())
else:
    level = doc.ActiveView.GenLevel
    if level is None:
        forms.alert("The countertop is ready, but it is placed in a floor plan.",
                    sub_msg="Open a floor plan and run the tool again, or "
                            "select base cabinets first.", exitscript=True)
    banner = PickBanner("Click where the middle of the back edge of "
                        + full_name + " goes", __revit__,
                        hint="Its front faces down the screen. Esc cancels.")
    banner.show()
    try:
        point = uidoc.Selection.PickPoint()
    except OperationCanceledException:
        script.exit()
    finally:
        banner.Close()
    free = countertoprevit.FreeRow(level, point.Y,
                                   level.Elevation * millworkrevit.MM_PER_FOOT
                                   + FREE_HEIGHT[imperial])
    placed = countertoprevit.place_on(doc, symbol, free,
                                      point.X * millworkrevit.MM_PER_FOOT,
                                      top.sink_position())
# Select it, so its Properties show (Sink Position is there).
uidoc.Selection.SetElementIds(List[DB.ElementId]([placed.Id]))

# 7. Say what was done, in a teal banner that closes by itself.
message = full_name + " placed"
if news is not None:
    message = news + ". " + message
PickBanner(message, __revit__,
           hint="In " + os.path.dirname(path) if path else "").show_for(4)
