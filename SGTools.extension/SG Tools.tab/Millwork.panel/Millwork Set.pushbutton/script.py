# -*- coding: utf-8 -*-
__doc__ = """Design a whole set of base cabinets and place it in two clicks.
____________________________________________________________________
What it does:
Makes a straight kitchen, an L, a U or an island: all the
base cabinets, a countertop over each side, and the sink.
You put it together in one window, with a plan you can click
and a 3D picture. No wall is needed.
____________________________________________________________________
How to use:
1. Open a floor plan and click this button.
2. Choose a shape. Click a cabinet in the plan to change,
   move or remove it. Click + to add one. The sizes, sink
   and materials below are for the whole set.
3. Click Create. In the floor plan, click the back corner of
   the set, and then a second point: side A runs that way.
   Seen from the room, side A runs from left to right.
____________________________________________________________________
Good to know:
- One Undo takes the whole set away. The loaded families
  stay in the project.
- At a corner, side A's countertop goes through and the
  other one stops against it. The corner under it stays
  empty: there is no corner cabinet or filler panel yet.
  The cabinets start 50 mm (2") past the doors of the
  other side, so that everything can open.
- Each side can have one sink base. A real sink from your
  project is measured, and the hole is cut to its bowl.
- Every cabinet and countertop is a normal one: Cut List
  and Cabinet Sheet work with them. Change them with Base
  Cabinet or in Properties. This window can't open a
  finished set again.
- A second click that is nearly straight counts as straight.
- It uses the Base Cabinet and Countertop families and their
  save folder. Shift+click makes both family files again.
____________________________________________________________________
Version 0.1 (December 2026). Tested in Revit 2027."""
__title__ = "Millwork\nSet"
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
from System.Windows import FontWeights, Visibility
from System.Windows.Input import Cursors
from System.Windows.Media import DoubleCollection
from System.Windows.Shapes import Rectangle
from System.Windows.Threading import DispatcherTimer
from System.Windows.Controls import (Canvas, ComboBoxItem, RadioButton, Separator,
                                     TextBlock, TextBox, TextChangedEventHandler)
from System.Windows.Controls.Primitives import TextBoxBase

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools import (STYLES, cabinet, countertop, countertoprevit, millworkrevit,
                     millworkset, millworksetrevit)
from sgtools.banner import PickBanner
from sgtools.preview import Preview, brush

doc = revit.doc
uidoc = revit.uidoc
app = doc.Application

SHIFT_CLICK = EXEC_PARAMS.config_mode  # True when the button was Shift+clicked

# The settings of the two buttons whose families this one uses. The save
# folder and the template are the Base Cabinet's.
CABINET_SETTINGS = "Base Cabinet_config"
TOP_SETTINGS = "Countertop_config"
FOLDER_SETTING = "family_folder"
TEMPLATE_SETTING = "casework_template"
DATE_SETTING = "family_date_" + app.VersionNumber

# How long typing must pause before the pictures are drawn again, and
# before the red notice says what is wrong. A whole kitchen takes longer to
# draw than one cabinet, so it is not drawn at every key.
DRAW_SECONDS = 0.25
PAUSE_SECONDS = 1.0

# The plan: free space around it, and its colours.
PLAN_MARGIN = 14
TOP_FILL = brush("#EDF0F3")
TOP_LINE = brush("#AEB6BF")
CABINET_FILL = brush("#FFFFFF")


def remembered(name, default, section=None):
    """A setting, or 'default'. reload=True reads the file again first,
    so one open Revit does not undo what another one saved."""
    return script.get_config(section, reload=True).get_option(name, default)


def remember(name, value, section=None):
    script.get_config(section, reload=True).set_option(name, value)
    script.save_config()


def mm_text(mm, is_imperial):
    """A size to put in a box: 1800 or 70 7/8"."""
    if is_imperial:
        return cabinet.inch_text(float(mm))
    return cabinet.number_text(float(mm), 1)


# ---------------------------------------------------------------- the window

class MillworkSetWindow(forms.WPFWindow):
    """Asks for the whole set. After it closes, 'result' is the checked
    millworkset.MillworkSet, or None, and 'sink' the type of the real sink,
    or None.

    'items' holds the cabinets of every side, {side: [millworkset.Item]},
    also of the sides that the shape does not have now. So nothing is lost
    when you try another shape. 'side' and 'number' say which cabinet is
    chosen."""

    def __init__(self, imperial, material_names):
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "MillworkSetWindow.xaml")
        self.result = None
        self.sink = None
        self.imperial = imperial
        self.material_names = material_names
        self.measured = {}   # {name of a real sink: (its RealSink, problem)}
        self.filling = True  # while True, a change in a box does nothing
        self.shape = millworkset.L_SHAPE
        self.items = millworkset.start_items(imperial)
        self.side, self.number = "A", 0
        self.plan = None     # the last plan that could be drawn
        self.groups = {}     # the boxes of the 3D picture, by cabinet

        if imperial:
            self.units_tb.Text = "Imperial project: 24 is inches. 600 mm works too."
        else:
            self.units_tb.Text = "Metric project: 600 is mm. 24\" works too."
        if SHIFT_CLICK:
            self.shift_tb.Visibility = Visibility.Visible

        self.make_choices()
        self.fill_boxes()
        self.fill_sinks(countertop.SQUARE_BOWL)
        self.fill_sink_sizes(countertop.SQUARE_BOWL)
        self.update_sink_boxes()

        self.draw_timer = self.make_timer(DRAW_SECONDS, self.typing_paused)
        self.pause_timer = self.make_timer(PAUSE_SECONDS, self.pause_over)
        self.Closed += self.window_closed

        self.preview = Preview(self.preview_canvas, ("side_a", "side_b", "side_c"))
        self.filling = False
        self.choose_shape(self.shape)

    def make_timer(self, seconds, when_done):
        timer = DispatcherTimer()
        timer.Interval = TimeSpan.FromSeconds(seconds)
        timer.Tick += when_done
        return timer

    def make_choices(self):
        """Make the buttons for the shapes and for the kinds of cabinet.
        Each one carries in its Tag what it stands for."""
        self.shape_buttons, self.kind_buttons = {}, {}
        for tag, text in millworkset.SHAPES:
            self.shape_buttons[tag] = self.add_choice(
                self.shapes_panel, "shape", tag, text, self.shape_clicked)
        for tag, text, _count_name, _most in millworkset.KINDS:
            self.kind_buttons[tag] = self.add_choice(
                self.kinds_panel, "kind", tag, text, self.kind_clicked)

    def add_choice(self, panel, group, tag, text, when_clicked):
        button = RadioButton()
        button.Style = self.FindResource("Choice")
        button.GroupName = group  # choosing one lets go of the others
        button.Content = text
        button.Tag = tag
        button.Click += when_clicked
        panel.Children.Add(button)
        return button

    def fill_boxes(self):
        """Put the start sizes and the materials of the last time in the
        boxes, and listen to every box."""
        self.boxes = {}
        for key, _name, metric_start, imperial_start in millworkset.FIELDS:
            self.boxes[key] = getattr(self, key + "_tb")
            self.boxes[key].Text = imperial_start if self.imperial else metric_start
        for key, _parameter in countertop.SINK_FIELDS:
            self.boxes[key] = getattr(self, key + "_tb")
        for box in list(self.boxes.values()):
            box.TextChanged += self.field_changed
        for key, _parameter in millworkset.MATERIAL_FIELDS:
            box = getattr(self, key + "_cb")
            for name in [cabinet.NO_MATERIAL] + self.material_names:
                box.Items.Add(name)
            last = cabinet.find_name(remembered(key, ""), self.material_names)
            box.Text = last or cabinet.NO_MATERIAL
            box.AddHandler(TextBoxBase.TextChangedEvent,
                           TextChangedEventHandler(self.material_changed))
            self.boxes[key] = box
        self.boxes["width"] = self.width_tb
        self.boxes["count"] = self.count_tb
        self.width_tb.TextChanged += self.cabinet_typed
        self.count_tb.TextChanged += self.cabinet_typed

    # ------------------------------------------------ the shape and the cabinets

    def item(self):
        """The cabinet that is chosen."""
        return self.items[self.side][self.number]

    def shape_clicked(self, sender, args):
        self.choose_shape(sender.Tag)

    def choose_shape(self, shape):
        self.shape = shape
        self.shape_buttons[shape].IsChecked = True
        island = shape == millworkset.ISLAND
        self.back_overhang_tb.IsEnabled = island
        self.back_overhang_tb.Opacity = 1.0 if island else 0.5
        if self.side not in millworkset.SIDES[shape]:
            self.side, self.number = "A", 0
        self.show_item()
        self.redraw()

    def choose(self, side, number):
        """Choose a cabinet: show it in the boxes, and in teal in both
        pictures."""
        if number >= len(self.items[side]):
            return  # the plan is from before a cabinet was removed
        self.side, self.number = side, number
        self.show_item()
        self.draw_plan()
        self.mark_chosen()

    def show_item(self):
        """Fill the boxes on the right with the chosen cabinet."""
        item = self.item()
        _kind, text, count_name, _most = [
            kind for kind in millworkset.KINDS if kind[0] == item.kind][0]
        self.filling = True
        self.chosen_tb.Text = "{0}{1}, {2}".format(self.side, self.number + 1,
                                                   text.lower())
        self.kind_buttons[item.kind].IsChecked = True
        self.count_name_tb.Text = count_name
        self.width_tb.Text = item.width
        self.count_tb.Text = item.count
        last = len(self.items[self.side]) - 1
        self.earlier_b.IsEnabled = self.number > 0
        self.later_b.IsEnabled = self.number < last
        self.remove_b.IsEnabled = last > 0  # a side keeps at least one
        self.filling = False

    def kind_clicked(self, sender, args):
        """Give the chosen cabinet another kind. If it still has the usual
        width of the old kind, it gets the usual one of the new kind."""
        item, kind = self.item(), sender.Tag
        if kind == item.kind:
            return
        usual = millworkset.new_item(item.kind, self.imperial)
        if item.width == usual.width:
            item.width = millworkset.new_item(kind, self.imperial).width
        item.kind = kind
        item.count = millworkset.usual_count(kind, item.width, self.imperial)
        self.show_item()
        self.redraw()

    def cabinet_typed(self, sender, args):
        """Runs while you type a width or a number for the chosen cabinet."""
        if self.filling:
            return
        self.item().width = self.width_tb.Text
        self.item().count = self.count_tb.Text
        self.draw_soon()

    def add_cabinet(self, side):
        """Add a cabinet at the open end of a side and choose it. It is a
        copy of the last one, but never a second sink base."""
        last = self.items[side][-1]
        new = last.copy()
        if last.kind == millworkset.SINK:
            new = millworkset.new_item(millworkset.DOORS, self.imperial)
        self.items[side].append(new)
        self.side, self.number = side, len(self.items[side]) - 1
        self.show_item()
        self.redraw()

    def move(self, places):
        """Move the chosen cabinet along its side, by 1 or -1 places."""
        cabinets = self.items[self.side]
        moved = cabinets.pop(self.number)
        self.number += places
        cabinets.insert(self.number, moved)
        self.show_item()
        self.redraw()

    def earlier_clicked(self, sender, args):
        self.move(-1)

    def later_clicked(self, sender, args):
        self.move(1)

    def remove_clicked(self, sender, args):
        self.items[self.side].pop(self.number)
        self.number = min(self.number, len(self.items[self.side]) - 1)
        self.show_item()
        self.redraw()

    # ------------------------------------------------ the list of sinks

    def fill_sinks(self, chosen):
        """Fill the Sink list and choose one: a kind of simple bowl, or the
        name of a real sink. The same list as in the Countertop window."""
        filling, self.filling = self.filling, True
        self.sink_cb.Items.Clear()
        items = [("No sink", countertop.NO_SINK),
                 ("Simple bowl, rectangular", countertop.SQUARE_BOWL),
                 ("Simple bowl, round", countertop.ROUND_BOWL)]
        real = countertoprevit.project_sinks(doc)
        for text, tag in items + real:
            item = ComboBoxItem()
            item.Content = item.ToolTip = text
            item.Tag = tag
            if real and text == real[0][0]:
                self.sink_cb.Items.Add(Separator())
            self.sink_cb.Items.Add(item)
            if chosen in (text, tag):
                self.sink_cb.SelectedItem = item
        self.last_sink = self.sink_cb.SelectedItem
        self.filling = filling

    def chosen_sink(self):
        """The type of the real sink that is chosen, or None."""
        tag = self.sink_cb.SelectedItem.Tag
        return tag if isinstance(tag, DB.FamilySymbol) else None

    def sink_kind(self):
        if self.chosen_sink() is not None:
            return countertop.REAL_SINK
        return self.sink_cb.SelectedItem.Tag

    def real_sink(self):
        """The measurements of the real sink that is chosen, or None. Each
        sink is measured once."""
        symbol = self.chosen_sink()
        if symbol is None:
            return None
        name = countertoprevit.sink_name(symbol)
        if name not in self.measured:
            try:
                self.measured[name] = countertoprevit.measure_sink(doc, symbol)
            except Exception as error:
                self.measured[name] = (None, "Revit could not measure this "
                                       "sink. " + str(error))
        return self.measured[name][0]

    def sink_changed(self, sender, args):
        """Fill the sink's sizes. A sink that can't be used is not chosen:
        the list goes back to the one before."""
        if self.filling:
            return
        kind = self.sink_kind()
        if kind == countertop.REAL_SINK and self.real_sink() is None:
            name = countertoprevit.sink_name(self.chosen_sink())
            self.sink_cb.SelectedItem = self.last_sink  # calls this again
            self.show_problem(self.measured[name][1])
            return
        self.last_sink = self.sink_cb.SelectedItem
        if kind == countertop.REAL_SINK:
            self.fill_measured_sizes()
        elif kind != countertop.NO_SINK:
            self.fill_sink_sizes(kind)
        self.update_sink_boxes()
        self.redraw()

    def load_sink_clicked(self, sender, args):
        """Load a sink family into the project and choose it."""
        path = forms.pick_file(file_ext="rfa", title="Pick a sink family (.rfa)")
        if not path:
            return
        family, problem = countertoprevit.load_sink(doc, path)
        if problem is not None:
            self.show_problem(problem)
            return
        # A family that was loaded again can have another shape now.
        self.measured = {}
        first = doc.GetElement(list(family.GetFamilySymbolIds())[0])
        self.fill_sinks(self.sink_cb.SelectedItem.Content)
        self.fill_sinks(countertoprevit.sink_name(first))
        self.sink_changed(None, None)

    def fill_sink_texts(self, texts):
        """Write in the three sink boxes without drawing each time."""
        filling, self.filling = self.filling, True
        for (key, _parameter), text in zip(countertop.SINK_FIELDS, texts):
            self.boxes[key].Text = text
        self.filling = filling

    def fill_sink_sizes(self, kind):
        """Put the usual sizes of this kind of simple bowl in the boxes."""
        self.fill_sink_texts(countertop.sink_starts(kind, self.imperial))

    def fill_measured_sizes(self):
        """Put the size of a real sink's hole and its bowl in the boxes."""
        sink = self.real_sink()
        sizes = list(sink.hole(self.imperial)) + [sink.bowl_depth]
        self.fill_sink_texts([mm_text(mm, self.imperial) for mm in sizes])

    def update_sink_boxes(self):
        """Grey the boxes that can't be typed in: a real sink is measured,
        and a round bowl is as deep as it is wide."""
        kind = self.sink_kind()
        simple = kind in (countertop.SQUARE_BOWL, countertop.ROUND_BOWL)
        for key, _parameter in countertop.SINK_FIELDS:
            self.boxes[key].IsEnabled = simple
        self.sink_depth_tb.IsEnabled = kind == countertop.SQUARE_BOWL
        self.sink_material_cb.IsEnabled = simple
        self.sink_material_cb.Opacity = 1.0 if simple else 0.5
        self.sink_cb.ToolTip = self.sink_cb.SelectedItem.Content

    # ------------------------------------------------ checking and drawing

    def check(self):
        texts = dict((key, box.Text) for key, box in self.boxes.items())
        texts["sink"] = self.sink_kind()
        return millworkset.check(self.shape, self.items, texts, self.imperial,
                                 self.real_sink())

    def redraw(self):
        """Draw both pictures with what is chosen and typed now. While that
        can't work, the last pictures stay, pale, and after a pause
        pause_over says why."""
        self.draw_timer.Stop()
        self.pause_timer.Stop()
        self.notice.Visibility = Visibility.Hidden
        result, problem = self.check()
        if problem is not None:
            self.preview.fade()
            self.plan_canvas.Opacity = 0.4
            self.pause_timer.Start()
            return
        self.plan_canvas.Opacity = 1.0
        self.plan = millworkset.Plan(result)
        self.draw_plan()
        self.groups = millworkset.group_boxes(result)
        self.preview.show_groups(self.groups, millworkset.see_through(result),
                                 millworkset.dimensions(result))
        self.mark_chosen()

        self.lengths_tb.Text = ",   ".join(
            "Side {0}: {1}".format(side, cabinet.size_text(result.lengths[side],
                                                           self.imperial))
            for side in sorted(result.lengths))
        self.note_tb.Text = "\n".join(result.warnings)
        self.note_tb.Visibility = (Visibility.Visible if result.warnings
                                   else Visibility.Collapsed)

    def mark_chosen(self):
        """Paint the chosen cabinet teal in the 3D picture."""
        name = "{0}{1}".format(self.side, self.number + 1)
        self.preview.choose(self.groups.get(name, {}))

    def draw_plan(self):
        """Draw the plan: the countertops, the cabinets on top of them so
        that you can click them, the sinks, and a + at the end of each
        side."""
        self.plan_canvas.Children.Clear()
        if self.plan is None:
            return
        (left, right), (front, back) = self.plan.room()
        wide = self.plan_canvas.Width - 2 * PLAN_MARGIN
        high = self.plan_canvas.Height - 2 * PLAN_MARGIN
        scale = min(wide / (right - left), high / (back - front))
        # In the middle of the Canvas. The back is at the top.
        from_left = (self.plan_canvas.Width - (right - left) * scale) / 2.0
        from_top = (self.plan_canvas.Height - (back - front) * scale) / 2.0

        def draw(x, y, fill, line, text="", ink=None):
            """One rectangle, with a text in its middle."""
            shape = Rectangle()
            shape.Width = (x[1] - x[0]) * scale
            shape.Height = (y[1] - y[0]) * scale
            shape.Fill, shape.Stroke = fill, line
            self.put(shape, from_left + (x[0] - left) * scale,
                     from_top + (back - y[1]) * scale)
            if text:
                words = TextBlock()
                words.Text = text
                words.FontSize = 12
                words.Foreground = ink
                words.FontWeight = FontWeights.SemiBold
                words.IsHitTestVisible = False  # a click goes through it
                words.Measure(self.plan_canvas.RenderSize)
                self.put(words,
                         from_left + ((x[0] + x[1]) / 2.0 - left) * scale
                         - words.DesiredSize.Width / 2.0,
                         from_top + (back - (y[0] + y[1]) / 2.0) * scale
                         - words.DesiredSize.Height / 2.0)
            return shape

        ink, muted = self.FindResource("SG.Ink"), self.FindResource("SG.Muted")
        teal, white = self.FindResource("SG.Accent"), self.FindResource("SG.OnAccent")
        for _placed, x, y in self.plan.tops:
            draw(x, y, TOP_FILL, TOP_LINE)
        for placed, x, y in self.plan.cabinets:
            chosen = (placed.side, placed.number) == (self.side, self.number)
            shape = draw(x, y, teal if chosen else CABINET_FILL, muted,
                         placed.name(), white if chosen else ink)
            shape.Tag = (placed.side, placed.number)
            shape.ToolTip = placed.what.type_name()
            self.make_clickable(shape, self.plan_cabinet_clicked)
        for x, y in self.plan.bowls:
            # Only a line, so that the name of the cabinet stays readable.
            draw(x, y, None, TOP_LINE).IsHitTestVisible = False
        for side, x, y in self.plan.adds:
            shape = draw(x, y, CABINET_FILL, teal, "+", teal)
            shape.StrokeDashArray = DoubleCollection([3.0, 3.0])
            shape.Tag = side
            shape.ToolTip = "Add a cabinet to side " + side
            self.make_clickable(shape, self.plan_add_clicked)

    def put(self, shape, from_left, from_top):
        Canvas.SetLeft(shape, from_left)
        Canvas.SetTop(shape, from_top)
        self.plan_canvas.Children.Add(shape)

    def make_clickable(self, shape, when_clicked):
        shape.Cursor = Cursors.Hand
        shape.MouseLeftButtonDown += when_clicked

    def plan_cabinet_clicked(self, sender, args):
        args.Handled = True
        side, number = sender.Tag
        self.choose(side, number)
        # So that you can type the new width at once.
        self.width_tb.Focus()
        self.width_tb.SelectAll()

    def plan_add_clicked(self, sender, args):
        args.Handled = True
        self.add_cabinet(sender.Tag)

    # ------------------------------------------------ the boxes and buttons

    def window_loaded(self, sender, args):
        self.width_tb.Focus()
        self.width_tb.SelectAll()

    def draw_soon(self):
        """Draw again when the typing pauses for a moment."""
        self.notice.Visibility = Visibility.Hidden
        self.pause_timer.Stop()
        self.draw_timer.Stop()
        self.draw_timer.Start()

    def typing_paused(self, sender, args):
        self.redraw()

    def field_changed(self, sender, args):
        if self.filling:
            return
        # A round bowl is as deep as it is wide.
        if (sender.Name == "sink_width_tb"
                and self.sink_kind() == countertop.ROUND_BOWL):
            self.sink_depth_tb.Text = sender.Text
        self.draw_soon()

    def material_changed(self, sender, args):
        """Show "new" beside a material that the project does not have. The
        name can have a letter that Revit does not allow, so check again."""
        name = cabinet.read_material(sender.Text)
        is_new = name and cabinet.find_name(name, self.material_names) is None
        mark = getattr(self, sender.Name.replace("_cb", "_new"))
        mark.Visibility = Visibility.Visible if is_new else Visibility.Collapsed
        if not self.filling:
            self.draw_soon()

    def show_problem(self, message):
        self.notice_tb.Text = message
        self.notice.Visibility = Visibility.Visible

    def pause_over(self, sender, args):
        """The typing has paused: say what is wrong. The cursor stays."""
        self.pause_timer.Stop()
        _result, problem = self.check()
        if problem is not None:
            self.show_problem(problem.message)

    def window_closed(self, sender, args):
        # A timer still running would draw in a closed window.
        self.draw_timer.Stop()
        self.pause_timer.Stop()

    def create_clicked(self, sender, args):
        result, problem = self.check()
        if problem is not None:
            self.redraw()
            self.pause_timer.Stop()
            self.show_problem(problem.message)
            # Go to the cabinet and the box that have the problem.
            if problem.side is not None and problem.number is not None:
                self.choose(problem.side, problem.number)
            box = self.boxes.get(problem.key)
            if box is not None:
                box.Focus()
                if isinstance(box, TextBox):
                    box.SelectAll()
            return
        self.result = result
        self.sink = self.chosen_sink()
        self.Close()

    def cancel_clicked(self, sender, args):
        self.Close()

    def drag_window(self, sender, args):
        self.DragMove()


# ---------------------------------------------------------------- the two families

class CabinetFamily(object):
    """What this button needs to know of the Base Cabinet's family."""

    name = cabinet.FAMILY_NAME
    settings = CABINET_SETTINGS

    def __init__(self, first_cabinet):
        self.first_cabinet = first_cabinet  # a new family is built with it

    def is_ours(self, family):
        return millworkrevit.is_our_cabinet(doc, family)

    def is_ready(self, family):
        return self.is_ours(family) and millworkrevit.is_up_to_date(doc, family)

    def path(self, folder):
        return millworkrevit.file_path(app, folder)

    def problem(self, path):
        return millworkrevit.file_problem(app, path)

    def make(self, template, path):
        millworkrevit.make_family_file(app, template, self.first_cabinet, path)

    def load(self, path):
        return millworkrevit.load_family(doc, path, self.name)


class TopFamily(object):
    """The same for the Countertop's family."""

    name = countertop.FAMILY_NAME
    settings = TOP_SETTINGS

    def is_ours(self, family):
        return (countertoprevit.is_ours(doc, family)
                or countertoprevit.is_older(doc, family))

    def is_ready(self, family):
        return countertoprevit.is_ours(doc, family)

    def path(self, folder):
        return countertoprevit.file_path(app, folder)

    def problem(self, path):
        return countertoprevit.file_problem(app, path)

    def make(self, template, path):
        countertoprevit.make_family_file(app, template, path)

    def load(self, path):
        return countertoprevit.load_family(doc, path)


def ask(question, details):
    """Ask a yes/no question. No stops the tool."""
    if not forms.alert(question, sub_msg=details, ok=False, yes=True, no=True):
        script.exit()


def get_folder():
    """The folder that the millwork families are saved in. The first time,
    you are asked for it."""
    folder = remembered(FOLDER_SETTING, "", CABINET_SETTINGS)
    if os.path.isdir(folder):
        return folder
    folder = forms.pick_folder(title="Pick the folder to save millwork families in")
    if not folder:
        script.exit()
    remember(FOLDER_SETTING, folder, CABINET_SETTINGS)
    return folder


def get_template():
    """The Metric Casework template, as the Base Cabinet finds it."""
    template = millworkrevit.find_casework_template(app)
    if template is None:
        picked_before = remembered(TEMPLATE_SETTING, "", CABINET_SETTINGS)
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
        remember(TEMPLATE_SETTING, template, CABINET_SETTINGS)
    return template


def can_use_file(kind, path):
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
    problem = kind.problem(path)
    if problem is not None:
        ask("The saved family file can't be used. Make a new one?",
            problem + "\n" + path + "\n\nYes replaces it.\nNo stops the tool.")
        return False
    if millworkrevit.file_date(path) == remembered(DATE_SETTING, 0, kind.settings):
        return True  # nobody saved it since our tools did
    use, make, cancel = "Use it", "Make a new one", "Cancel"
    answer = forms.alert("Use this family file?",
                         sub_msg="It is not as these tools last saved it. It was "
                                 "changed by hand, or somebody else made it:\n"
                                 + path, options=[use, make, cancel])
    if answer == use:
        remember(DATE_SETTING, millworkrevit.file_date(path), kind.settings)
        return True
    if answer == make:
        return False
    script.exit()


def ready_family(kind):
    """The family, loaded in this project and up to date. Asks before it
    replaces one that is there."""
    family = millworkrevit.find_family(doc, kind.name)
    if family is not None and kind.is_ready(family) and not SHIFT_CLICK:
        return family
    if family is not None and not kind.is_ours(family):
        ask("Replace the family \"{}\" in this project?".format(kind.name),
            "This project has a family of that name that these tools did not "
            "make. Yes replaces it, and what was placed with it changes.\n"
            "No stops the tool, so you can rename that family first.")
    elif family is not None and not kind.is_ready(family):
        ask("Update the family \"{}\" in this project?".format(kind.name),
            "An older version of these tools made it. Yes updates it. What is "
            "already placed keeps its sizes, but anything changed by hand in "
            "the family is lost.\nNo stops the tool.")
    path = kind.path(get_folder())
    if not can_use_file(kind, path):
        try:
            kind.make(get_template(), path)
        except Exception as error:
            forms.alert("The family \"{}\" could not be made, so nothing was "
                        "placed.".format(kind.name),
                        sub_msg="Check that you can save files here:\n" + path
                                + "\n\nClick 'Show details' for Revit's message.",
                        expanded=str(error), exitscript=True)
        remember(DATE_SETTING, millworkrevit.file_date(path), kind.settings)
    try:
        return kind.load(path)
    except Exception as error:
        forms.alert("Revit could not load the family \"{}\" into the "
                    "project.".format(kind.name), sub_msg="Its file is:\n" + path,
                    expanded=str(error), exitscript=True)


# ---------------------------------------------------------------- the two clicks

def pick_point(message, hint):
    """Let the user click a point. Esc stops the tool."""
    banner = PickBanner(message, __revit__, hint=hint)
    banner.show()
    try:
        return uidoc.Selection.PickPoint()
    except OperationCanceledException:
        script.exit()
    finally:
        banner.Close()


# ---------------------------------------------------------------- the steps

# 1. The set is placed in a floor plan of a project. Say so before the
#    window opens, so that nobody designs a set for nothing.
if doc.IsFamilyDocument:
    forms.alert("Open a project first, then run this tool.",
                sub_msg="The set is placed in the open project.",
                exitscript=True)
if doc.ActiveView.ViewType != DB.ViewType.FloorPlan:
    forms.alert("Open a floor plan first, then run this tool.",
                sub_msg="You click there where the set goes.",
                exitscript=True)
level = doc.ActiveView.GenLevel
imperial = doc.DisplayUnitSystem == DB.DisplayUnit.IMPERIAL

# 2. Put the set together in the window. It checks everything before it
#    closes. Remember the materials for the next time.
material_names = sorted(millworkrevit.project_materials(doc),
                        key=lambda name: name.lower())
window = MillworkSetWindow(imperial, material_names)
window.show_dialog()
result = window.result
if result is None:
    script.exit()
for key, parameter in cabinet.MATERIAL_FIELDS:
    remember(key, result.cabinets[0].what.materials[parameter])
for key, parameter in countertop.MATERIAL_FIELDS:
    remember(key, result.tops[0].what.materials[parameter])

# 3. The two families: used as they are if the project has these versions,
#    and otherwise loaded from their files. 'old_ids' are the types that
#    are in the project before that. They are never changed.
old_ids = []
for name in (cabinet.FAMILY_NAME, countertop.FAMILY_NAME):
    old_ids += millworksetrevit.type_ids(doc, millworkrevit.find_family(doc, name))
cabinet_family = ready_family(CabinetFamily(result.cabinets[0].what))
top_family = ready_family(TopFamily())

# 4. Two clicks: the back corner, and the way side A runs. A plan can be
#    turned, so "straight" is measured from the plan's own right.
corner = pick_point("Click the back corner of the set",
                    "The left end of side A, at the wall. Esc cancels.")
second = pick_point("Click a point that side A runs towards",
                    "Seen from the room, side A runs from left to right. Esc cancels.")
if (abs(second.X - corner.X) + abs(second.Y - corner.Y)) * millworkrevit.MM_PER_FOOT < 1.0:
    forms.alert("Both clicks were at the same point, so nothing was placed.",
                sub_msg="The second one says which way side A runs. Run the "
                        "tool again.", exitscript=True)
right = doc.ActiveView.RightDirection
x, y = millworkset.straighten((second.X - corner.X, second.Y - corner.Y),
                              (right.X, right.Y))

# 5. Make and place everything, as one step for Undo.
try:
    placed = millworksetrevit.create(doc, result, cabinet_family, top_family,
                                     old_ids, corner, DB.XYZ(x, y, 0), level,
                                     window.sink)
except Exception as error:
    forms.alert("Revit could not place the set, so nothing was placed.",
                sub_msg="Click 'Show details' for Revit's message.",
                expanded=str(error), exitscript=True)
# Select all of it, so one Move takes the whole set along.
uidoc.Selection.SetElementIds(
    List[DB.ElementId]([element.Id for element in placed]))

# Draw it now. Otherwise the plan stays empty until Revit is idle, while the
# banner says already that the set is there.
uidoc.RefreshActiveView()

# 6. Say what was made, in a teal banner that closes by itself.
sinks = len(placed) - len(result.cabinets) - len(result.tops)
message = "Placed {0} cabinet{1} and {2} countertop{3}".format(
    len(result.cabinets), "" if len(result.cabinets) == 1 else "s",
    len(result.tops), "" if len(result.tops) == 1 else "s")
if sinks:
    message += ", with {0} real sink{1}".format(sinks, "" if sinks == 1 else "s")
PickBanner(message, __revit__, hint="One Undo takes it all away").show_for(4)
