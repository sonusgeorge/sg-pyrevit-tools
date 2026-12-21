# -*- coding: utf-8 -*-
__doc__ = """Make a base cabinet from separate panels and place it.
____________________________________________________________________
What it does:
Makes a Casework family called "Base Cabinet" from ten panels: the
sides, bottom, top rails, back and toe kick, with 0 to 5 shelves,
0 to 2 doors and 0 to 4 drawers, or as a sink base. Each size you
ask for becomes a type of that family, such as
"W600 H870 D560 S1 DR2 DW1" (1 shelf, 2 doors, 1 drawer), with
inches in an imperial project. You can choose a material for the
cabinet, one for the doors and drawer fronts, and one for the
drawer boxes. All of it can be changed later in Edit Type.
____________________________________________________________________
How to use:
1. Open a floor plan and click this button.
2. Type the sizes and how many shelves, doors and drawers. The
   picture shows the cabinet while you type.
3. Choose the materials below the picture, or leave them at None.
   Click Create.
4. The first time, pick the folder to save the family in. The
   Change button in the window picks another one.
5. Click to place the cabinet. Press Esc when done.
____________________________________________________________________
Good to know:
- A plain number is in the project's unit: mm in a metric project,
  inches in an imperial one. 600 mm, 24" and 3/4 work in both.
- Drag the picture to turn it and roll the wheel to zoom. Press the
  wheel and drag to move it. Double-click goes back to the start.
- The size you are typing is teal in the picture.
- A pale picture means that something typed is not complete or
  can't work. When you stop typing for a second, a red message says
  why.
- The cabinet is placed by the middle of its back edge.
- The shelves are evenly spaced.
- The doors stand in front of the box. Depth is the size without
  them.
- Drawers: with doors, one drawer goes at the top, over the doors,
  with a rail between them. Without doors, the drawers fill the
  front: the top one is Top drawer height and the others share the
  rest, or with Equal drawers all are equally high. 2 or more
  drawers set the doors and shelves to 0.
- Sink base: no back, no top rails and no shelves, for the sink
  and its pipes, and a false front at the top instead of a drawer.
  Ticking it sets the shelves to 0 and the drawers to 1. The sink
  itself comes with the Countertop button.
- Behind each drawer front is a drawer box, made to fit side-mount
  slides, and as deep as a whole slide length (50 mm or 2" steps).
  Its sizes, such as Slide Clearance and Drawer Box Thickness, are
  in Edit Type. The slides themselves are not drawn.
- You can type a material that is not in the list. The window then
  says "new", and Create adds it to the project in plain grey.
- Same size, other material: the tool asks whether to change that
  type or to make another one, with (2) at the end of its name.
- Changing a type changes every cabinet of that type.
- The family file is made once for each Revit version, then used
  again in other projects. If you changed it by hand, the tool asks
  before it uses or replaces it.
- Shift+click to make the family file again.
____________________________________________________________________
Version 0.11 (December 2026), sink base. Not yet tested by hand.
Version 0.10 (drawers with boxes) was tested in Revit 2027, 0.8
also in 2024."""
__title__ = "Base\nCabinet"
__author__ = "Sonu George"

import os

import clr

# These are parts of WPF, which makes the window. IronPython can only
# import from a .NET library after AddReference has loaded it.
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
clr.AddReference("WindowsBase")  # holds DispatcherTimer
from System import TimeSpan
from System.Windows import Visibility
from System.Windows.Threading import DispatcherTimer
from System.Windows.Controls import TextBox, TextChangedEventHandler
from System.Windows.Controls.Primitives import TextBoxBase

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.Exceptions import InvalidOperationException

from sgtools import STYLES, cabinet, millworkrevit
from sgtools.banner import PickBanner
from sgtools.preview import Preview

doc = revit.doc
uidoc = revit.uidoc
app = doc.Application

SHIFT_CLICK = EXEC_PARAMS.config_mode  # True when the button was Shift+clicked


# The settings that pyRevit remembers for this button. The date is kept
# for each Revit version, because each has its own family file.
FOLDER_SETTING = "family_folder"
DATE_SETTING = "family_date_" + app.VersionNumber
TEMPLATE_SETTING = "casework_template"

# The sizes that always show in the picture. The others only show while
# you are in their box.
ALWAYS_SHOWN = ("width", "height", "depth")

# How long typing must pause before the red message says what is wrong.
PAUSE_SECONDS = 1.0


# Every open Revit keeps its own copy of pyRevit's settings file, and
# saving writes that whole copy. "reload=True" reads the file again first,
# so one Revit does not undo what another one saved.

def remembered(name, default):
    """The setting called 'name', or 'default' if it was never saved."""
    return script.get_config(reload=True).get_option(name, default)


def remember(name, value):
    """Save a setting for the next time."""
    script.get_config(reload=True).set_option(name, value)
    script.save_config()


# ---------------------------------------------------------------- the save folder

def saved_folder():
    """The folder that was picked before, or "" if there is none or it
    has gone."""
    folder = remembered(FOLDER_SETTING, "")
    if os.path.isdir(folder):
        return folder
    return ""


def pick_folder(owner=None):
    """Let the user pick the save folder, and remember it. Returns it, or
    None if they cancelled. 'owner' is the window to stay in front of."""
    folder = forms.pick_folder(title="Pick the folder to save millwork families in",
                               owner=owner)
    if folder:
        remember(FOLDER_SETTING, folder)
    return folder


# ---------------------------------------------------------------- the window

class BaseCabinetWindow(forms.WPFWindow):
    """Asks for the cabinet's sizes, shelves, doors, drawers and materials.
    After it closes, 'result' is a cabinet.BaseCabinet, or None if it was
    cancelled.
    'imperial' is True if a plain number means inches, False for mm.
    'material_names' are the materials the project has."""

    def __init__(self, imperial, material_names):
        # Load the shared SG Tools look first, then this window's layout.
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "BaseCabinetWindow.xaml")
        self.result = None
        self.imperial = imperial
        self.material_names = material_names
        self.preview = None  # no picture yet, see redraw

        # The line at the top says what a plain number means.
        if imperial:
            self.units_tb.Text = "Imperial project: 24 is inches. 600 mm works too."
        else:
            self.units_tb.Text = "Metric project: 600 is mm. 24\" works too."

        # On Shift+click, say so: the question only comes after Create.
        if SHIFT_CLICK:
            self.shift_tb.Visibility = Visibility.Visible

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
        # The top drawer's height is a size, but not in FIELDS.
        key, _parameter, metric_start, imperial_start = cabinet.TOP_DRAWER_FIELD
        self.boxes[key] = self.top_drawer_height_tb
        self.boxes[key].Text = imperial_start if imperial else metric_start
        # The numbers of shelves, doors and drawers are not sizes, so they
        # are not in FIELDS. Beside their boxes it says what they can be.
        for key, start, most in [
                ("shelf_count", cabinet.START_SHELVES, cabinet.MAX_SHELVES),
                ("door_count", cabinet.START_DOORS, cabinet.MAX_DOORS),
                ("drawer_count", cabinet.START_DRAWERS, cabinet.MAX_DRAWERS)]:
            self.boxes[key] = getattr(self, key + "_tb")
            self.boxes[key].Text = start
            getattr(self, key + "_hint").Text = "0 to {0}".format(most)
        # The drawer count before the last change: going from 0 or 1 to
        # more drawers sets the doors and shelves to 0 (see count_changed).
        self.last_drawer_count = self.read_drawer_count()
        self.grey_drawer_boxes()
        self.fill_materials()
        self.show_folder()

        # The timer for the red message. Each change starts it again, so
        # it only runs out after a pause in the typing (see redraw).
        self.pause_timer = DispatcherTimer()
        self.pause_timer.Interval = TimeSpan.FromSeconds(PAUSE_SECONDS)
        self.pause_timer.Tick += self.pause_over
        self.Closed += self.window_closed

        # Every box is filled now, so the cabinet can be drawn.
        self.preview = Preview(self.preview_canvas, ALWAYS_SHOWN)
        self.redraw()
        for box in self.boxes.values():
            box.GotKeyboardFocus += self.box_entered

    def fill_materials(self):
        """Fill the three lists: "None" first, then the materials of the
        project. Each starts with the material chosen last time, if this
        project has it."""
        for key, _parameter in cabinet.MATERIAL_FIELDS:
            box = getattr(self, key + "_cb")
            for name in [cabinet.NO_MATERIAL] + self.material_names:
                box.Items.Add(name)
            last = cabinet.find_name(remembered(key, ""), self.material_names)
            box.Text = last or cabinet.NO_MATERIAL
            # A list has no TextChanged of its own. The text box inside it
            # does, and this listens to that one.
            box.AddHandler(TextBoxBase.TextChangedEvent,
                           TextChangedEventHandler(self.material_changed))
            self.boxes[key] = box

    def typed(self):
        """The text in every box: {box name: text}. The Equal drawers tick
        box has no text, so it is "1" when ticked and "0" when not."""
        texts = dict((key, box.Text) for key, box in self.boxes.items())
        texts[cabinet.EQUAL_FIELD] = "1" if self.equal_drawers_cb.IsChecked else "0"
        texts[cabinet.SINK_FIELD] = "1" if self.sink_base_cb.IsChecked else "0"
        return texts

    def read_drawer_count(self):
        """The number of drawers typed, or 0 while it can't be read."""
        count = cabinet.read_count(self.drawer_count_tb.Text, cabinet.MAX_DRAWERS)
        return count or 0

    def grey_drawer_boxes(self):
        """Grey out what does not count now: Equal drawers with fewer than
        2 drawers, Top drawer height without drawers or with equal ones,
        and the drawer box material without drawers. A sink base sets its
        shelves and drawers itself, and its false front has no box."""
        sink = bool(self.sink_base_cb.IsChecked)
        drawers = self.read_drawer_count()
        stack = drawers > 1 and not sink
        self.equal_drawers_cb.IsEnabled = stack
        equal = stack and bool(self.equal_drawers_cb.IsChecked)
        self.top_drawer_height_tb.IsEnabled = drawers != 0 and not equal
        self.drawer_box_material_cb.IsEnabled = drawers != 0 and not sink
        self.shelf_count_tb.IsEnabled = not sink
        self.drawer_count_tb.IsEnabled = not sink

    def redraw(self):
        """Draw the cabinet with what is typed now. If that can't work,
        or is only half typed, the last picture stays, but pale, and the
        timer starts again: after a pause, pause_over() says why."""
        if self.preview is None:
            return  # the boxes are still being filled for the first time
        self.pause_timer.Stop()
        result, problem = cabinet.check(self.typed(), self.imperial)
        if problem is not None:
            self.preview.fade()
            self.pause_timer.Start()
            return
        self.preview.show(
            cabinet.panel_boxes(result.sizes, result.shelf_count,
                                result.door_count, result.drawer_count),
            # The doors and drawer fronts, to see through
            [front[0] for front in cabinet.DOORS + cabinet.DRAWERS]
            + [cabinet.FALSE_FRONT],
            cabinet.dimensions(result))

    def box_entered(self, sender, args):
        """Runs when the cursor goes into a box. Its size becomes teal in
        the picture: width_tb -> width. The shelf and door counts and the
        materials have no dimension, so for them nothing is teal."""
        self.preview.mark(sender.Name.replace("_tb", ""))

    def show_folder(self):
        """Write the save folder in the window: its last two names, with
        the whole path in the tooltip."""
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
        # Hide the problem notice while typing. redraw() brings it back
        # after a pause, if it still applies.
        self.notice.Visibility = Visibility.Collapsed
        self.redraw()

    def count_changed(self, sender, args):
        """Runs when the number of shelves, doors or drawers changes.

        Going from 0 or 1 drawer to 2 or more makes a stack, which has no
        doors or shelves: those go to 0, Equal drawers is ticked, and a
        teal note says so. Going back does not bring the doors back."""
        self.notice.Visibility = Visibility.Collapsed
        self.auto_note.Visibility = Visibility.Collapsed
        if self.preview is None:
            return  # the boxes are still being filled for the first time
        if sender.Name == "drawer_count_tb":
            drawers = self.read_drawer_count()
            if drawers > 1 and self.last_drawer_count <= 1:
                self.last_drawer_count = drawers
                # Each of these runs count_changed again, for that box.
                changed = []
                for box, name in [(self.door_count_tb, "the doors"),
                                  (self.shelf_count_tb, "the shelves")]:
                    if box.Text.strip() != "0":
                        box.Text = "0"
                        changed.append(name)
                self.equal_drawers_cb.IsChecked = True
                if changed:
                    self.auto_note.Text = (
                        "A stack of drawers has no doors or shelves, so "
                        "{0} were set to 0.".format(" and ".join(changed)))
                    self.auto_note.Visibility = Visibility.Visible
            self.last_drawer_count = drawers
        self.grey_drawer_boxes()
        self.redraw()

    def sink_changed(self, sender, args):
        """Runs when Sink base is ticked or unticked. Ticking it sets the
        shelves to 0, the drawers to 1 (the false front) and, without
        doors, the doors to 2, and a teal note says what changed."""
        if self.preview is None:
            return  # the boxes are still being filled for the first time
        self.notice.Visibility = Visibility.Collapsed
        self.auto_note.Visibility = Visibility.Collapsed
        if self.sink_base_cb.IsChecked:
            changed = []
            for box, wanted, name in [
                    (self.shelf_count_tb, ["0"], "shelves 0"),
                    (self.drawer_count_tb, ["1"], "drawers 1 (the false front)"),
                    (self.door_count_tb, ["1", "2"], "doors 2")]:
                if box.Text.strip() not in wanted:
                    changed.append(name)
            # Each of these runs count_changed. The drawers go to 1 last
            # but one, so the stack rule there never sees 2 or more.
            self.equal_drawers_cb.IsChecked = False
            if self.door_count_tb.Text.strip() not in ("1", "2"):
                self.door_count_tb.Text = "2"
            self.shelf_count_tb.Text = "0"
            self.drawer_count_tb.Text = "1"
            if changed:
                self.auto_note.Text = "Set for a sink base: {0}.".format(
                    ", ".join(changed))
                self.auto_note.Visibility = Visibility.Visible
        self.grey_drawer_boxes()
        self.redraw()

    def equal_changed(self, sender, args):
        """Runs when Equal drawers is ticked or unticked."""
        if self.preview is None:
            return  # the boxes are still being filled for the first time
        self.notice.Visibility = Visibility.Collapsed
        self.grey_drawer_boxes()
        self.redraw()

    def material_changed(self, sender, args):
        """Runs when the text of a material changes, by typing or by
        choosing. Shows "new" beside a name the project does not have:
        cabinet_material_cb -> cabinet_material_new."""
        name = cabinet.read_material(sender.Text)
        is_new = name and cabinet.find_name(name, self.material_names) is None
        mark = getattr(self, sender.Name.replace("_cb", "_new"))
        mark.Visibility = Visibility.Visible if is_new else Visibility.Collapsed
        self.notice.Visibility = Visibility.Collapsed
        self.redraw()

    def show_problem(self, problem):
        """Say in red what is wrong. 'problem' is (box name, message)."""
        _key, message = problem
        self.notice_tb.Text = message
        self.notice.Visibility = Visibility.Visible

    def pause_over(self, sender, args):
        """Runs when the typing has paused for PAUSE_SECONDS. If what is
        typed still can't work, say why. The cursor stays where it is."""
        self.pause_timer.Stop()
        _result, problem = cabinet.check(self.typed(), self.imperial)
        if problem is not None:
            self.show_problem(problem)

    def window_closed(self, sender, args):
        # A timer still running would call pause_over on a closed window.
        self.pause_timer.Stop()

    def create_clicked(self, sender, args):
        result, problem = cabinet.check(self.typed(), self.imperial)
        if problem is not None:
            # Say what is wrong in red, and put the cursor in that box.
            # The window stays open.
            self.pause_timer.Stop()
            self.show_problem(problem)
            key = problem[0]
            self.boxes[key].Focus()
            if isinstance(self.boxes[key], TextBox):  # not a list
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


def material_text(materials):
    """The three materials in words: cabinet Plywood, doors None,
    drawer boxes Birch. A type from before there were drawer boxes has
    no material for them: that reads None too."""
    return "cabinet {0}, doors {1}, drawer boxes {2}".format(
        materials[cabinet.CABINET_MATERIAL] or cabinet.NO_MATERIAL,
        materials[cabinet.DOOR_MATERIAL] or cabinet.NO_MATERIAL,
        materials.get(cabinet.DRAWER_BOX_MATERIAL) or cabinet.NO_MATERIAL)


def ask_type_name(family, symbol, base_cabinet):
    """The project has a type of this size, 'symbol', but with something
    else that differs. Ask whether to change that type or to make another
    one, and return the name of the type to use. Cancel stops the tool."""
    name = base_cabinet.type_name()
    other_name = millworkrevit.next_type_name(doc, family, name)
    about = []
    if not millworkrevit.has_sizes(symbol, base_cabinet):
        about.append("It has other sizes than you typed, for example another "
                     "panel thickness or toe kick.")
    if not millworkrevit.has_materials(symbol, base_cabinet):
        about.append("Its materials: {0}.\nYou chose: {1}.".format(
            material_text(millworkrevit.read_materials(symbol)),
            material_text(base_cabinet.materials)))
    change, another, cancel = "Change this type", "Make another type", "Cancel"
    answer = forms.alert(
        "The project already has a type \"{0}\".".format(name),
        sub_msg="{0}\n\nChange this type: every cabinet of that type changes.\n"
                "Make another type: it is called \"{1}\", and the cabinets "
                "that are placed stay as they are.".format(
                    "\n".join(about), other_name),
        options=[change, another, cancel])
    if answer == change:
        return name
    if answer == another:
        return other_name
    script.exit()


def get_template():
    """The Metric Casework template: looked for in Revit's family
    template folder. If it is not there, the file picked last time is
    used, or you are asked to pick it (and that choice is remembered)."""
    template = millworkrevit.find_casework_template(app)
    if template is None:
        picked_before = remembered(TEMPLATE_SETTING, "")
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
        remember(TEMPLATE_SETTING, template)
    return template


def can_use_file(path):
    """Decide about the family file at 'path': True to use it, False to
    make it (again). Asks the user when that is their choice, and stops
    the tool if they cancel."""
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
    problem = millworkrevit.file_problem(app, path)
    if problem is not None:
        ask("The saved family file can't be used. Make a new one?",
            problem + "\n" + path + "\n\nYes replaces it. Revit keeps the old "
            "one beside it, with a number in its name.\nNo stops the tool.")
        return False
    if millworkrevit.file_date(path) == remembered(DATE_SETTING, 0):
        return True  # nobody saved it since this tool did

    use, make, cancel = "Use it", "Make a new one", "Cancel"
    answer = forms.alert("Use this family file?",
                         sub_msg="It is not as this tool last saved it. It was "
                                 "changed by hand, or somebody else made it:\n"
                                 + path + "\n\nIf you make a new one, Revit keeps the "
                                 "old one beside it, with a number in its name.",
                         options=[use, make, cancel])
    if answer == use:
        remember_date(path)  # so it is not asked again for this change
        return True
    if answer == make:
        return False
    script.exit()


def remember_date(path):
    """Remember when the family file was last saved, to notice later that
    somebody changed it."""
    remember(DATE_SETTING, millworkrevit.file_date(path))


def get_family(base_cabinet):
    """Load the family into the project, from the saved file if it can be
    used, and otherwise from a new one. Returns the loaded family and a
    short text saying which it was."""
    folder = saved_folder() or pick_folder()
    if not folder:
        script.exit()
    path = millworkrevit.file_path(app, folder)
    if can_use_file(path):
        news = "Used the saved {} family".format(cabinet.FAMILY_NAME)
    else:
        news = "{} family saved".format(cabinet.FAMILY_NAME)
        template = get_template()
        try:
            millworkrevit.make_family_file(app, template, base_cabinet, path)
        except Exception as error:
            forms.alert("The family could not be made, so nothing was loaded.",
                        sub_msg="Check that you can save files here:\n" + path
                                + "\n\nClick 'Show details' for Revit's message.",
                        expanded=str(error),
                        exitscript=True)
        remember_date(path)
    try:
        family = millworkrevit.load_family(doc, path, cabinet.FAMILY_NAME)
    except Exception as error:
        forms.alert("Revit could not load the family into the project.",
                    sub_msg="Its file is:\n" + path
                            + "\n\nClick 'Show details' for Revit's message.",
                    expanded=str(error),
                    exitscript=True)
    return family, news


# ---------------------------------------------------------------- the steps

# 1. The cabinet is placed in the open project, so a project must be
#    open, not a family.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="The cabinet is loaded into the open project and "
                        "placed there.",
                exitscript=True)

# 2. Ask for the sizes, shelves, doors, drawers and materials. The sizes are in the
#    project's unit: inches in an imperial project, mm in a metric one.
#    The window checks everything before it closes. Cancel, Esc or the x
#    stops the tool. Remember the materials for the next time.
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL
material_names = sorted(millworkrevit.project_materials(doc),
                        key=lambda name: name.lower())
window = BaseCabinetWindow(imperial, material_names)
window.show_dialog()
base_cabinet = window.result
if base_cabinet is None:
    script.exit()
for key, parameter in cabinet.MATERIAL_FIELDS:
    remember(key, base_cabinet.materials[parameter])
type_name = base_cabinet.type_name()

# 3. The family. If the project has it already, with everything this
#    version needs, it is used as it is. Otherwise, or on Shift+click, it
#    is loaded from its file. Ask before replacing one that is in the
#    project.
family = millworkrevit.find_family(doc, cabinet.FAMILY_NAME)
old_ids = []  # the types that are in the project now, before loading
if family is not None:
    old_ids = [old.Id for old in millworkrevit.family_types(doc, family)]
is_ours = family is not None and millworkrevit.is_our_cabinet(doc, family)
is_ready = is_ours and millworkrevit.is_up_to_date(doc, family)
if is_ours and not is_ready:
    missing = "sink bases"
    if not millworkrevit.has_parameters(doc, family, [cabinet.DOOR_COUNT]):
        missing = "doors, materials or drawers"
    elif not millworkrevit.has_parameters(doc, family,
                                          [cabinet.CABINET_MATERIAL]):
        missing = "materials or drawers"
    elif not millworkrevit.has_parameters(doc, family, [cabinet.DRAWER_COUNT]):
        missing = "drawers"
    elif not millworkrevit.has_parameters(doc, family,
                                          [cabinet.DRAWER_BOX_MATERIAL]):
        missing = "drawer boxes or sink bases"
    ask("Update the family \"{}\" in this project?".format(cabinet.FAMILY_NAME),
        "An earlier version of this tool made it, without {0}.\nYes loads "
        "the new one. Cabinets that are already placed stay as they are and "
        "get no {0}, but anything changed by hand in the family is lost.\n"
        "No stops the tool.".format(missing))
elif family is not None and not is_ours:
    ask("Replace the family \"{}\" in this project?".format(cabinet.FAMILY_NAME),
        "This project has a family of that name that this tool did not make. "
        "Yes replaces it, and cabinets placed with it change.\nNo stops the "
        "tool, so you can rename that family first.")
news = None  # stays None when nothing was loaded
if not is_ready or SHIFT_CLICK:
    family, news = get_family(base_cabinet)

# 4. The type for this cabinet. If the project has one that is exactly the
#    same, materials too, it is used. If it has one of the same name with
#    other sizes or materials, ask what to do, because the placed cabinets
#    of that type would change too. A type that has only just come in with
#    the family file has no placed cabinets, so don't ask for that one.
#    The other types that came with the file are removed again.
symbol = millworkrevit.find_match(doc, family, base_cabinet)
if symbol is not None:
    type_name = revit.query.get_name(symbol)
else:
    symbol = millworkrevit.find_type(doc, family, type_name)
    if symbol is not None and symbol.Id in old_ids:
        type_name = ask_type_name(family, symbol, base_cabinet)
try:
    symbol = millworkrevit.ready_type(doc, family, base_cabinet, type_name)
    if news is not None:
        millworkrevit.delete_extra_types(doc, family, symbol, old_ids)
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

# 6. If the family was loaded, say so and where its file is, in a teal
#    banner that closes by itself.
if news is not None:
    PickBanner(news, __revit__,
               hint="In " + os.path.dirname(
                   millworkrevit.file_path(app, saved_folder()))).show_for(4)
