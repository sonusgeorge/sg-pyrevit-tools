# -*- coding: utf-8 -*-
__doc__ = """Make 3D post-tensioning tendons from the linked PT drawing.
____________________________________________________________________
What it does:
Reads the tendon lines, support lines and height texts of the linked
PT drawing, and turns each tendon line you pick into a bundle of 3D
tendons: side by side along the span, spread apart near the anchors,
at the chair and CGS heights written on the drawing. Anchor families
can be placed at each end. Each bundle keeps its settings, so it can
be edited and rebuilt later.
____________________________________________________________________
How to use:
1. Link the PT drawing (Insert > Link CAD). Save a DXF of it next to
   the linked file, or link the DXF itself.
2. Click this button and choose Click tendon lines or Drag a box.
3. The first time, choose the layers, the level and the heights.
4. Click tendon lines one at a time: each turns teal (click it again
   to unpick it). Press Esc when done. Or drag a box across them.
5. Check the window: number of tendons, spread, transition, end
   types, anchor families and heights. Click OK.
6. Pick more lines, or press Esc to stop.
7. To change bundles later, choose Edit bundles.
____________________________________________________________________
Good to know:
- Revit cannot read the text in a linked DWG, so the heights are
  read from the DXF.
- Tendon lines may be straight or curved (arcs, and polylines with
  arcs).
- A height or CGS text with a leader counts where its arrow points.
- Each family has its own CGS layer; families may share one.
- Heights in feet and fractional inches (4 3/8") are understood.
- A drawing linked in feet shows its size before anything is
  made. Feet-and-inch drawings are usually drawn in inches: if
  the size is too big, link the drawing again in inches.
- A missing height is never guessed: it shows as a pink cell in
  the heights table for you to fill in. An amber cell is a point
  where the drawing's heights disagree: pick one of them below
  the table.
- Click a point in the heights table to see it in the plan,
  ringed in orange, with the texts its height comes from.
- Look around (under the table) lets you zoom and pan the plan
  while the table waits. Click a text to use its number for the
  chosen point; Esc goes back to the table.
- Picked lines turn teal in plan views.
- Shift+click to choose the layers, level and heights again.
- Each OK is one undo step (Ctrl+Z).
____________________________________________________________________
Version 1.2.1 (December 2026). Tested in Revit 2027.
Press F1 for the full guide."""
__title__ = "PT\nTendons"
__author__ = "Sonu George"
__helpurl__ = "https://github.com/sonusgeorge/sg-pyrevit-tools#pt-tendons"

import json
import os

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import (
    ISelectionFilter, ObjectSnapTypes, ObjectType, PickBoxStyle)
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools import STYLES, bundles, dxf, jsontext, ptrevit, tendons, units
from sgtools.banner import PickBanner

import clr
clr.AddReference("System.Data")
clr.AddReference("System.Drawing")
clr.AddReference("System.Windows.Forms")
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
from System import DBNull
from System.Data import DataTable
from System.Drawing import Rectangle as ScreenRectangle
from System.Windows import SystemParameters, Thickness, Visibility
from System.Windows.Controls import Button, DataGridEditingUnit
from System.Windows.Forms import Screen
from System.Windows.Media import VisualTreeHelper

doc = revit.doc
uidoc = revit.uidoc
config = script.get_config()

FAMILIES = ["Banded", "Uniform", "Beam"]
NONE = "(none)"
NO_ANCHOR = "(none)"
VARIES = "(varies)"
CLICK_REACH = 100.0  # mm: how near a click must be to a tendon line
CLICK, BOX, EDIT = "Click tendon lines", "Drag a box", "Edit bundles"
# Where the slab soffit comes from (setup window), and the saved word for each.
SOFFIT_CHOICES = [("floors", "The floors in the model (each slab's own thickness)"),
                  ("fixed", "A fixed depth below the level")]

# What a new bundle starts with (in mm), until the user changes it.
# The last values used are remembered and used next time instead.
FIRST_DEFAULTS = {
    "count": 1, "diameter": 15.24, "spread": 76.2, "transition": 1524.0,
    "start_type": "Stress", "end_type": "Stress",
    "stress_anchor": "", "fixed_anchor": "",
}
VALUE_KEYS = list(FIRST_DEFAULTS)
LENGTH_KEYS = ["diameter", "spread", "transition"]

SHIFT_CLICK = EXEC_PARAMS.config_mode  # True when the button was Shift+clicked


# ---------------------------------------------------------------- remembering

def remembered(name, default):
    return json.loads(config.get_option(name, jsontext.dumps(default)))


def remember(name, value):
    config.set_option(name, jsontext.dumps(value))
    script.save_config()


# ---------------------------------------------------------------- picking

class LinkFilter(ISelectionFilter):
    """Lets the user pick only CAD links (or only the given link)."""

    def __init__(self, link_id=None):
        self.link_id = link_id

    def AllowElement(self, element):
        if self.link_id is not None:
            return element.Id == self.link_id
        return isinstance(element, DB.ImportInstance) and element.IsLinked

    def AllowReference(self, reference, point):
        return True


class BundleFilter(ISelectionFilter):
    """Lets the user pick only PT tendon bundles."""

    def AllowElement(self, element):
        return ptrevit.saved_data(element) is not None

    def AllowReference(self, reference, point):
        return False


class NothingFilter(ISelectionFilter):
    """Nothing can be picked: the user only looks around, then presses Esc."""

    def AllowElement(self, element):
        return False

    def AllowReference(self, reference, point):
        return False


def with_banner(message, pick):
    """Show the teal banner while the user picks. Esc stops quietly."""
    banner = PickBanner(message, __revit__, hint="Esc to stop")
    banner.show()
    try:
        return pick()
    except OperationCanceledException:
        return None
    finally:
        banner.Close()


def choose_link():
    """The linked PT drawing: the only CAD link, or the one the user clicks."""
    links = ptrevit.cad_links(doc)
    if not links:
        forms.alert("Link the PT drawing first (Insert > Link CAD).",
                    sub_msg="Link it in the units of the drawing.",
                    exitscript=True)
    if len(links) == 1:
        return links[0]
    reference = with_banner("Click the linked PT drawing", lambda: uidoc.Selection.PickObject(
        ObjectType.Element, LinkFilter(), "Click the linked PT drawing"))
    if reference is None:
        script.exit()
    return doc.GetElement(reference)


def lines_shown(picked):
    """The picked lines in the form Highlight.show takes."""
    return dict((ptrevit.line_key(line.points), line.points) for _, line in picked)


def pick_lines(mode, link, families, highlight):
    """The tendon lines the user clicks, or that cross the box they drag,
    shown in colour by 'highlight'. Returns [(family, line)], or None
    when they press Esc without picking a line (they are done)."""
    every = [(f, line) for f in families for line in f.lines]
    if not every:
        forms.alert("The chosen tendon layers have no lines.",
                    sub_msg="Shift+click the button to choose the layers again.")
        return None
    if mode == CLICK:
        return click_lines(link, every, highlight)
    box = with_banner("Drag a box across the tendon lines", lambda: uidoc.Selection.PickBox(
        PickBoxStyle.Crossing, "Drag a box across the tendon lines"))
    if box is None:
        return None
    x0, x1 = sorted([box.Min.X * ptrevit.MM, box.Max.X * ptrevit.MM])
    y0, y1 = sorted([box.Min.Y * ptrevit.MM, box.Max.Y * ptrevit.MM])
    picked = [fl for fl in every if crosses_box(fl[1].points, x0, y0, x1, y1)]
    highlight.show(lines_shown(picked))
    return picked


def click_lines(link, every, highlight):
    """The user clicks tendon lines one at a time. Each picked line turns
    teal; clicking it again unpicks it. Esc ends the picking. Returns the
    picked lines, or None if none were picked (the user is done)."""
    picked = []
    banner = PickBanner("Click tendon lines", __revit__,
                        hint="Click a line again to unpick it. Esc when done")
    banner.show()
    try:
        while True:
            try:
                ref = uidoc.Selection.PickObject(
                    ObjectType.PointOnElement, LinkFilter(link.Id),
                    "Click tendon lines, then press Esc")
            except OperationCanceledException:
                return picked or None
            click = (ref.GlobalPoint.X * ptrevit.MM, ref.GlobalPoint.Y * ptrevit.MM)
            near = min(every, key=lambda fl: tendons.distance_to_path(click, fl[1]))
            if tendons.distance_to_path(click, near[1]) > CLICK_REACH:
                continue  # not on a tendon line
            if near in picked:
                picked.remove(near)
            else:
                picked.append(near)
            highlight.show(lines_shown(picked))
            banner.set_message("Click tendon lines: {} picked".format(len(picked)))
    finally:
        banner.Close()


def crosses_box(points, x0, y0, x1, y1):
    """True if a line has a corner inside the box or crosses one of its sides."""
    for x, y in points:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    sides = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
             ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    for i in range(len(points) - 1):
        for a, b in sides:
            if tendons.crossing(points[i], points[i + 1], a, b) is not None:
                return True
    return False


# ---------------------------------------------------------------- settings

# The word in a layer name that tells which family it belongs to.
FAMILY_WORDS = {"Banded": "BAND", "Uniform": "UNIFORM", "Beam": "BEAM"}
# The layers chosen for each family, in this order. A family's settings
# are saved as [family, tendon, support, height, CGS].
KINDS = ["tendon", "support", "height", "cgs"]


def guess_layer(layers, family, kind):
    """Guess a family's layer from the layer names: its word (BAND,
    UNIFORM, BEAM) plus TENDON, SUPPORT, CHAIR/HEIGHT for the height
    texts, or CGS. None unless exactly one layer fits. For the CGS, a
    drawing with a single CGS layer gives it to every family."""
    found = []
    for layer in layers:
        name = layer.upper()
        if FAMILY_WORDS[family] not in name:
            continue
        is_cgs = "CGS" in name
        is_height = ("CHAIR" in name or "HEIGHT" in name) and not is_cgs
        if (kind == "tendon" and "TENDON" in name
                or kind == "support" and "SUPPORT" in name and not is_height
                or kind == "height" and is_height
                or kind == "cgs" and is_cgs):
            found.append(layer)
    if kind == "cgs" and not found:
        found = [layer for layer in layers if "CGS" in layer.upper()]
    return found[0] if len(found) == 1 else None


def upgrade_settings(settings):
    """Settings saved before each family had its own CGS layer had one
    CGS layer for all: give it to every family."""
    if settings is None or "cgs_layer" not in settings:
        return settings
    settings = dict(settings)
    cgs = settings.pop("cgs_layer")
    settings["families"] = [list(f[:4]) + [cgs] for f in settings["families"]]
    return settings


class SetupWindow(forms.WPFWindow):
    """Asks a drawing's layers, the level and the heights in one window.
    After it closes, 'settings' holds the answers (None if closed)."""

    def __init__(self, drawing_name, layers, levels, start):
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "SetupWindow.xaml")
        self.settings = None
        self.levels = levels
        self.start = start
        self.drawing_text.Text = "Drawing: " + drawing_name

        # The layer lists. "" means not chosen yet.
        chosen = dict((f[0], f[1:]) for f in start["families"])
        for family in FAMILIES:
            values = chosen.get(family, [None] * len(KINDS))
            for kind, value in zip(KINDS, values):
                items = ([NONE] if kind == "tendon" else [""]) + layers
                combo = self.combo(family, kind)
                combo.ItemsSource = items
                combo.SelectedItem = value if value in layers else items[0]

        # The levels, lowest first, and the heights in the project's units.
        self.level_combo.ItemsSource = [level.Name for level in levels]
        ids = [int(level.Id.Value) for level in levels]
        self.level_combo.SelectedIndex = ids.index(start["level"]) if start["level"] in ids else 0
        self.soffit_combo.ItemsSource = [label for _, label in SOFFIT_CHOICES]
        words = [word for word, _ in SOFFIT_CHOICES]
        # Drawings set up before this choice existed used the fixed depth.
        self.soffit_combo.SelectedIndex = words.index(start.get("soffit_from", "fixed"))
        self.soffit_box.Text = ptrevit.show(doc, start["soffit"])
        self.beam_box.Text = ptrevit.show(doc, start["beam"])
        self.cgs_add_box.Text = ptrevit.show(doc, start["cgs_add"])

    def combo(self, family, kind):
        return getattr(self, "{}_{}".format(family.lower(), kind))

    def read_length(self, key, box, label, problems):
        text = box.Text.strip()
        if text == ptrevit.show(doc, self.start[key]):
            return self.start[key]  # unchanged: keep the exact value
        value = ptrevit.read(doc, text)
        if value is None or value < 0:
            problems.append("{}: '{}' is not a length.".format(label, text))
        return value

    def ok_clicked(self, sender, args):
        problems = []
        settings = {"families": []}
        for family in FAMILIES:
            tendon, support, height, cgs = [self.combo(family, kind).SelectedItem for kind in KINDS]
            if tendon == NONE:
                continue  # this family is skipped
            if not support or not height or not cgs:
                problems.append("{}: choose its support line, height text and CGS text "
                                "layers, or (none) as its tendon layer.".format(family))
            settings["families"].append([family, tendon, support, height, cgs])
        if not settings["families"]:
            problems.append("Choose the tendon layer of at least one family.")
        # int(): Revit gives a .NET Int64, which json cannot save.
        settings["level"] = int(self.levels[self.level_combo.SelectedIndex].Id.Value)
        settings["soffit_from"] = SOFFIT_CHOICES[self.soffit_combo.SelectedIndex][0]
        settings["soffit"] = self.read_length("soffit", self.soffit_box, "Slab soffit", problems)
        settings["beam"] = self.read_length("beam", self.beam_box, "Beam soffit", problems)
        settings["cgs_add"] = self.read_length("cgs_add", self.cgs_add_box, "CGS addition", problems)

        if problems:  # stay open so they can be fixed
            from System.Windows import Visibility
            self.problem_text.Text = "\n".join(problems)
            self.problem_box.Visibility = Visibility.Visible
            return
        self.settings = settings
        self.Close()

    def cancel_clicked(self, sender, args):
        self.Close()

    def drag_window(self, sender, args):
        self.DragMove()


def ask_settings(drawing_name, drawing, imperial, previous):
    """Ask a drawing's layers, level and heights in the setup window,
    starting from the last answers, or from guesses the first time."""
    layers = drawing.layers()
    levels = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level),
                    key=lambda level: level.ProjectElevation)
    start = upgrade_settings(previous)
    if start is None:
        view_level = getattr(doc.ActiveView, "GenLevel", None)
        inch = units.MM_PER_INCH
        floors = DB.FilteredElementCollector(doc).OfCategory(
            DB.BuiltInCategory.OST_Floors).WhereElementIsNotElementType().GetElementCount()
        start = {
            "families": [[f] + [guess_layer(layers, f, kind) for kind in KINDS]
                         for f in FAMILIES],
            "level": int(view_level.Id.Value) if view_level else None,
            "soffit_from": "floors" if floors else "fixed",
            "soffit": 8 * inch if imperial else 250.0,
            "beam": 12 * inch if imperial else 350.0,
            "cgs_add": 0.25 * inch if imperial else 6.0,
        }
    window = SetupWindow(drawing_name, layers, levels, start)
    window.ShowDialog()
    if window.settings is None:
        script.exit()
    return window.settings


# ---------------------------------------------------------------- the window

ALL_LINES = "All picked lines"
WARN = u"⚠ "  # the warning sign before a line with missing heights


# The texts of one height point, in this order. "Sources" (not shown in
# the table) are the texts on the drawing its height comes from, as JSON.
POINT_COLUMNS = ("Distance", "Height", "Type", "Note", "Sources")


def source_texts(pairs):
    """The (number, text) pairs a height comes from, as JSON for the
    table: each text's height in mm, what it says, roughly where its
    letters are (middle and size, in mm) and whether it has a leader."""
    if not pairs:
        return ""
    return jsontext.dumps([{"mm": value, "text": text.value.strip(),
                        "at": [text.middle[0], text.middle[1]], "size": text.size,
                        "leader": text.arrow is not None} for value, text in pairs])


def sources_of(texts):
    """The source texts of a point back from its JSON (a list of dicts)."""
    return json.loads(texts) if texts else []


def choices(sources):
    """The different heights written for a point, as [mm, by a leader],
    in the order they were found."""
    found = []
    for source in sources:
        same = [c for c in found if abs(c[0] - source["mm"]) < 0.001]
        if same:
            same[0][1] = same[0][1] or source["leader"]
        else:
            found.append([source["mm"], source["leader"]])
    return found


def point_texts(row, pairs=None):
    """One height point as the texts of a table row: distance, height
    (empty when missing), type, note and its source texts."""
    along, value, kind, note = row
    return [ptrevit.show(doc, along),
            "" if value is None else ptrevit.show(doc, value),
            "CGS" if kind == "CGS" else "Chair",
            note or "",
            source_texts(pairs)]


def make_table(points):
    """A table (System.Data.DataTable) the grid can show and edit, one
    row per height point, numbered from 1. "State" is "choose" when the
    drawing has heights that disagree for the point (an amber cell)."""
    table = DataTable()
    for name in ("Number",) + POINT_COLUMNS + ("State",):
        table.Columns.Add(name)
    for number, texts in enumerate(points, 1):
        row = table.NewRow()
        row["Number"] = str(number)
        for name, text in zip(POINT_COLUMNS, texts):
            row[name] = text
        row["State"] = "choose" if len(choices(sources_of(texts[4]))) > 1 else ""
        table.Rows.Add(row)
    return table


def cell(row, name):
    """The text in one cell of a table row ("" if empty)."""
    value = row[name]
    return "" if value is None or value is DBNull.Value else str(value).strip()


def table_points(table):
    """The table's rows back as lists of texts (see POINT_COLUMNS)."""
    return [[cell(row, name) for name in POINT_COLUMNS] for row in table.Rows]


def same_points(a, b):
    """True when two lines have the same points (the note does not count)."""
    return [p[:3] for p in a] == [p[:3] for p in b]


class BundleWindow(forms.WPFWindow):
    """Shows the values of one or more bundles for checking and changing.
    After it closes, 'result' is "ok", "layer" (the user wants every line
    on the layer) or None (closed). 'values' holds the answers, and
    'rows_by_line' the height points of each line, in the order of datas."""

    def __init__(self, summary, datas, problems, anchor_labels, allow_layer,
                 highlight=None, sources=None):
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "BundleWindow.xaml")
        # Never taller than the screen (above the taskbar): the middle
        # part scrolls instead, and the buttons stay in view.
        self.MaxHeight = SystemParameters.WorkArea.Height
        # Start off-screen: window_loaded puts it at the right of the
        # drawing area once its size is known.
        self.Left = -10000
        self.Top = -10000
        self.area = __revit__.DrawingAreaExtents  # Revit's drawing area, in pixels
        self.highlight = highlight  # shows a chosen point in the view
        self.placed = False  # window_loaded has put the window in place
        self.result = None
        self.values = None
        self.rows_by_line = None
        self.summary_text.Text = summary
        self.layer_btn.Visibility = self.visible(allow_layer)

        # A value shared by every bundle is shown; one that differs shows (varies).
        self.shown = {}
        for key in VALUE_KEYS:
            found = set(jsontext.dumps(d[key]) for d in datas)
            self.shown[key] = json.loads(found.pop()) if len(found) == 1 else VARIES
        self.count_box.Text = str(self.shown["count"])
        for key in LENGTH_KEYS:
            value = self.shown[key]
            getattr(self, key + "_box").Text = value if value == VARIES else ptrevit.show(doc, value)
        self.fill_combo(self.start_combo, ["Stress", "Fixed"], self.shown["start_type"])
        self.fill_combo(self.end_combo, ["Stress", "Fixed"], self.shown["end_type"])
        self.fill_combo(self.stress_combo, [NO_ANCHOR] + anchor_labels,
                        self.shown["stress_anchor"] or NO_ANCHOR)
        self.fill_combo(self.fixed_combo, [NO_ANCHOR] + anchor_labels,
                        self.shown["fixed_anchor"] or NO_ANCHOR)

        # The height points of every line, kept as texts while the window
        # is open. The table shows one line at a time ('current' is its
        # number, or ALL_LINES for the shared table).
        self.names = [d["name"] for d in datas]
        self.lines = [d["line"] for d in datas]
        self.lengths = [bundles.line_length(line) for line in self.lines]
        if sources is None:
            sources = [[[] for _ in d["rows"]] for d in datas]
        self.points = [[point_texts(r, pairs) for r, pairs in zip(d["rows"], line_sources)]
                       for d, line_sources in zip(datas, sources)]
        self.offer_all = len(datas) > 1 and self.lines_same()
        labels = [(WARN if any(p[1] == "" for p in points) else "") + name
                  for name, points in zip(self.names, self.points)]
        if self.offer_all:
            labels.insert(0, ALL_LINES)
        self.line_row.Visibility = self.visible(len(datas) > 1)
        self.loading = True  # stops line_changed while the list is filled
        self.line_combo.ItemsSource = labels
        self.line_combo.SelectedIndex = 0
        self.loading = False
        self.current = ALL_LINES if self.offer_all else 0
        self.show_current()
        self.show_problems(problems)

    def window_loaded(self, sender, args):
        """Put the window at the right of Revit's drawing area (not over
        its middle), so the plan beside it can show a chosen point. Only
        the first time: after Look around it stays where it was."""
        if self.placed:
            return
        self.placed = True
        scale = VisualTreeHelper.GetDpi(self)
        area = self.area
        screen = Screen.FromRectangle(ScreenRectangle(
            area.Left, area.Top, area.Right - area.Left, area.Bottom - area.Top)).WorkingArea
        self.Left = max(screen.Left / scale.DpiScaleX, area.Right / scale.DpiScaleX - self.ActualWidth)
        self.Top = max(screen.Top / scale.DpiScaleY,
                       min(area.Top / scale.DpiScaleY, screen.Bottom / scale.DpiScaleY - self.ActualHeight))

    def covered(self):
        """Where the window is on the screen, in pixels: (left, top,
        right, bottom)."""
        scale = VisualTreeHelper.GetDpi(self)
        return (self.Left * scale.DpiScaleX, self.Top * scale.DpiScaleY,
                (self.Left + self.ActualWidth) * scale.DpiScaleX,
                (self.Top + self.ActualHeight) * scale.DpiScaleY)

    @staticmethod
    def visible(flag):
        return Visibility.Visible if flag else Visibility.Collapsed

    @staticmethod
    def fill_combo(combo, items, selected):
        items = list(items)
        if selected not in items:
            items.append(selected)  # e.g. (varies), or an anchor no longer loaded
        combo.ItemsSource = items
        combo.SelectedItem = selected

    def show_problems(self, problems):
        self.problem_text.Text = "\n".join(problems)
        self.problem_box.Visibility = self.visible(bool(problems))

    # ------------------------------------------------ the heights table

    def lines_same(self):
        return all(same_points(p, self.points[0]) for p in self.points[1:])

    def show_current(self):
        """Put the current line's points (or the shared ones) in the table."""
        points = self.points[0] if self.current == ALL_LINES else self.points[self.current]
        self.shown_points = [list(p) for p in points]  # to see later what changed
        self.table = make_table(points)
        self.heights_grid.ItemsSource = self.table.DefaultView

    def keep_current(self):
        """Read the table back. A change made in the shared table goes to
        every line; otherwise only to the line shown."""
        self.heights_grid.CommitEdit(DataGridEditingUnit.Row, True)
        points = table_points(self.table)
        if self.current != ALL_LINES:
            self.points[self.current] = points
        elif not same_points(points, self.shown_points):
            self.points = [self.shared_into(points, own) for own in self.points]

    @staticmethod
    def shared_into(points, own):
        """The shared table's points for one line. Where the line still
        has a point at the same distance, it keeps its own note and source
        texts (each line crosses its own support lines)."""
        result = []
        for number, point in enumerate(points):
            point = list(point)
            if number < len(own) and own[number][0] == point[0]:
                point[3], point[4] = own[number][3], own[number][4]
            result.append(point)
        return result

    def point_selected(self, sender, args):
        """Show the chosen point in the view (on every line, in the shared
        table) with the texts its height comes from, and offer those
        heights when they disagree."""
        at = self.heights_grid.SelectedIndex
        if at < 0 or at >= self.table.Rows.Count:
            self.show_choices([])
            if self.highlight is not None:
                self.highlight.mark([], [])
            return
        row = self.table.Rows[at]
        distance_text = cell(row, "Distance")
        distance = ptrevit.read(doc, distance_text)
        sources = sources_of(cell(row, "Sources"))
        self.show_choices(sources)
        if self.highlight is None:
            return
        numbers = range(len(self.lines)) if self.current == ALL_LINES else [self.current]
        points, texts = [], []
        for number in numbers:
            if distance is not None:
                along = min(max(distance, 0.0), self.lengths[number])
                points.append(bundles.place_on_line(self.lines[number], along)[0])
            own = sources
            if self.current == ALL_LINES:  # each line has its own texts
                line_points = self.points[number]
                same = at < len(line_points) and line_points[at][0] == distance_text
                own = sources_of(line_points[at][4]) if same else []
            texts += [(t["at"][0], t["at"][1], t["size"]) for t in own]
        self.highlight.mark(points, texts, self.covered())

    def show_choices(self, sources):
        """For a point whose texts on the drawing disagree, a button for
        each height written there: clicking one puts it in the Height cell."""
        self.choice_panel.Children.Clear()
        found = choices(sources)
        self.choice_box.Visibility = self.visible(len(found) > 1)
        if len(found) < 2:
            return
        for mm, leader in found:
            height = ptrevit.show(doc, mm)
            button = Button()
            button.Content = height + (" (by a leader)" if leader else "")
            button.Style = self.FindResource("SG.Button")
            button.Margin = Thickness(0, 2, 6, 2)
            button.Click += self.chooser(height)
            self.choice_panel.Children.Add(button)

    def chooser(self, height):
        """What a choice button does: put its height in the selected row."""
        def choose(sender, args):
            self.use_height(self.heights_grid.SelectedIndex, height)
        return choose

    def use_height(self, at, height):
        """Put a height (as text, in the project's units) in row 'at'."""
        if 0 <= at < self.table.Rows.Count:
            self.heights_grid.CommitEdit(DataGridEditingUnit.Row, True)
            self.table.Rows[at]["Height"] = height

    def look_clicked(self, sender, args):
        """Look around in the view. Hiding a window shown with ShowDialog
        ends ShowDialog without closing the window: open_window then lets
        the user zoom and pan, and shows this same window again, with
        everything in it as it was."""
        self.heights_grid.CommitEdit(DataGridEditingUnit.Row, True)
        self.result = "look"
        self.Hide()

    def line_changed(self, sender, args):
        if self.loading:
            return
        self.keep_current()
        index = self.line_combo.SelectedIndex
        if self.offer_all:
            index -= 1  # the first item is ALL_LINES
        if index < 0 and not self.lines_same():
            # Changed one by one, the lines no longer match: no shared table.
            self.show_problems(["The picked lines no longer have the same points, "
                                "so they cannot be changed together. Choose one line."])
            self.loading = True
            self.line_combo.SelectedIndex = self.current + 1
            self.loading = False
            return
        self.current = ALL_LINES if index < 0 else index
        self.show_current()

    def add_point(self, sender, args):
        """Add a point after the selected one (or before the last), half
        way between its neighbours, with its height still to fill in."""
        self.keep_current()
        points = table_points(self.table)
        at = self.heights_grid.SelectedIndex + 1
        if at <= 0 or at >= len(points):
            at = max(len(points) - 1, 0)
        before = ptrevit.read(doc, points[at - 1][0]) if at > 0 else None
        after = ptrevit.read(doc, points[at][0]) if at < len(points) else None
        middle = (before + after) / 2 if before is not None and after is not None else None
        distance = ptrevit.show(doc, middle) if middle is not None else ""
        points.insert(at, [distance, "", "Chair", "", ""])
        self.table = make_table(points)
        self.heights_grid.ItemsSource = self.table.DefaultView
        self.heights_grid.SelectedIndex = at
        self.heights_grid.ScrollIntoView(self.heights_grid.SelectedItem)

    def remove_point(self, sender, args):
        at = self.heights_grid.SelectedIndex
        if at < 0:
            self.show_problems(["Click a point in the table first, then Remove point."])
            return
        self.keep_current()
        points = table_points(self.table)
        del points[at]
        self.table = make_table(points)
        self.heights_grid.ItemsSource = self.table.DefaultView

    def read_points(self, points, length, where):
        """Check one line's points and turn them into rows (in mm), sorted
        along the line. Returns (rows, problems)."""
        rows, problems = [], []
        for number, point in enumerate(points, 1):
            distance, height, kind = point[:3]
            point = "{}point {}".format(where, number)
            along = ptrevit.read(doc, distance)
            value = ptrevit.read(doc, height) if height else None
            if along is None:
                problems.append("{}: '{}' is not a distance.".format(point, distance))
            elif along < -1 or along > length + 1:
                problems.append("{} is beyond the end of the line.".format(point))
            elif not height:
                problems.append("{} has no height (a pink or amber cell).".format(point))
            elif value is None:
                problems.append("{}: '{}' is not a height.".format(point, height))
            else:
                rows.append([along, value, "CGS" if kind == "CGS" else "chair", None])
        if len(points) < 2:
            problems.append("{} needs at least 2 height points."
                            .format(where.rstrip(", ") or "A line"))
        return sorted(rows, key=lambda r: r[0]), problems

    # ------------------------------------------------ the answers

    def read_answers(self):
        """Read every box and every line's points. Returns a list of
        problems (empty if all is well)."""
        problems = []
        values = {}
        count = self.count_box.Text.strip()
        if count == VARIES:
            values["count"] = VARIES
        elif count.isdigit() and int(count) >= 1:
            values["count"] = int(count)
        else:
            problems.append("Number of tendons must be a whole number, 1 or more.")
        for key, label in (("diameter", "Tendon diameter"), ("spread", "Spread"),
                           ("transition", "Transition length")):
            text = getattr(self, key + "_box").Text.strip()
            if text == VARIES:
                values[key] = VARIES
                continue
            # Unchanged text keeps the exact value (the shown text is rounded).
            if self.shown[key] != VARIES and text == ptrevit.show(doc, self.shown[key]):
                values[key] = self.shown[key]
                continue
            value = ptrevit.read(doc, text)
            if value is None or value < 0 or (key == "diameter" and value == 0):
                problems.append("{}: '{}' is not a length.".format(label, text))
            values[key] = value
        values["start_type"] = self.start_combo.SelectedItem
        values["end_type"] = self.end_combo.SelectedItem
        for key, combo in (("stress_anchor", self.stress_combo), ("fixed_anchor", self.fixed_combo)):
            values[key] = "" if combo.SelectedItem == NO_ANCHOR else combo.SelectedItem

        self.keep_current()
        self.rows_by_line = []
        several = len(self.points) > 1
        for name, points, length in zip(self.names, self.points, self.lengths):
            rows, found = self.read_points(points, length, name + ", " if several else "")
            self.rows_by_line.append(rows)
            problems += found
        self.values = values
        return problems

    def ok_clicked(self, sender, args):
        problems = self.read_answers()
        if problems:
            self.show_problems(problems)  # stay open so they can be fixed
            return
        self.result = "ok"
        self.Close()

    def layer_clicked(self, sender, args):
        self.result = "layer"
        self.Close()

    def cancel_clicked(self, sender, args):
        self.Close()

    def drag_window(self, sender, args):
        self.DragMove()


def open_window(summary, datas, problems, allow_layer, highlight=None, sources=None,
                numbered=None):
    """Open the window for these bundles' settings. 'highlight' shows a
    chosen point in the view; 'sources' are, for each line, the texts on
    the drawing each height point comes from; 'numbered' are the
    drawing's texts with a number, which Look around lets the user click.
    Returns the window."""
    window = BundleWindow(summary, datas, problems, sorted(ptrevit.anchor_types(doc)),
                          allow_layer, highlight, sources)
    while True:
        window.result = None
        window.ShowDialog()
        if window.result != "look":
            break
        look_around(window, highlight, numbered)
    if highlight is not None:
        highlight.mark([], [])  # take the point marks away
    return window


def look_around(window, highlight, numbered):
    """While the user zooms and pans the view the usual Revit way, the
    table stays in sight, faded and closed to clicks. A click on a text
    with a number puts that number in the chosen point's Height; Esc goes
    back to the table."""
    at = window.heights_grid.SelectedIndex
    can_take = bool(numbered) and 0 <= at < window.table.Rows.Count
    if can_take:
        hint = "Click a text to use its number for point {}. Esc: back to the table".format(at + 1)
    else:
        hint = "Esc: back to the table"
    if highlight is not None:
        highlight.work_plane()  # Revit needs one to let the user click a point
    window.IsEnabled = False
    window.Opacity = 0.6
    window.ShowActivated = False  # the keyboard stays with Revit, for Esc
    window.Show()
    banner = PickBanner("Look around: zoom and pan as usual", __revit__, hint=hint)
    banner.show()
    prompt = "Zoom and pan as usual. Esc: back to the table"
    try:
        while True:
            try:
                click = uidoc.Selection.PickPoint(getattr(ObjectSnapTypes, "None"), prompt)
            except OperationCanceledException:
                return
            except Exception:
                # Revit could not let the user click a point here (no work
                # plane): looking only, until Esc.
                try:
                    uidoc.Selection.PickObject(ObjectType.Element, NothingFilter(), prompt)
                except OperationCanceledException:
                    pass
                return
            if not can_take:
                continue  # nothing to fill in: clicks do nothing
            found = tendons.text_at((click.X * ptrevit.MM, click.Y * ptrevit.MM), numbered)
            if found is None:
                banner.set_message("No text with a number there: click on the text itself")
                continue
            window.use_height(at, ptrevit.show(doc, found[1]))
            return
    finally:
        banner.Close()
        window.Hide()
        window.Opacity = 1.0
        window.ShowActivated = True
        window.IsEnabled = True


def apply_answers(window, datas):
    """Put the window's answers into each bundle's settings. A (varies)
    answer keeps each bundle's own value."""
    for data, rows in zip(datas, window.rows_by_line):
        for key, value in window.values.items():
            if value != VARIES:
                data[key] = value
        data["rows"] = rows
        data["name"] = data["name"].split(" (")[0]
        if data["count"] > 1:
            data["name"] += " ({} tendons)".format(data["count"])
    defaults = remembered("defaults", FIRST_DEFAULTS)
    for key, value in window.values.items():
        if value != VARIES:
            defaults[key] = value
    remember("defaults", defaults)


def build_all(datas, old_shapes, title):
    """Delete the old bundles and build the new ones in one transaction
    (one Undo). Returns (bundles made, tendons made, problems)."""
    problems = []
    made = tendon_count = 0
    with revit.Transaction(title, log_errors=False):
        for shape, data in old_shapes:
            ptrevit.delete_bundle(doc, shape, data)
        # A temporary 3D view for finding floor soffits, only if needed.
        finder = None
        if any(d.get("soffit_from") == "floors" for d in datas):
            finder = ptrevit.SoffitFinder(doc)
        for data in datas:
            try:
                shape, found = ptrevit.build_bundle(doc, data, finder)
            except Exception as error:
                problems.append("{} could not be made: {}".format(data["name"], error))
                continue
            problems += found
            if shape is not None:
                made += 1
                tendon_count += data["count"]
        if finder is not None:
            finder.close()  # delete the temporary 3D view
    return made, tendon_count, problems


def report(made, tendon_count, problems):
    message = "Made {} bundle{} ({} tendon{}).".format(
        made, "" if made == 1 else "s", tendon_count, "" if tendon_count == 1 else "s")
    if problems:
        forms.alert(message, sub_msg="{} problems. Click 'Show details' to see them."
                    .format(len(problems)), expanded="\n\n".join(problems))
    else:
        PickBanner(message, __revit__, hint="").show_for(3)


# ---------------------------------------------------------------- making bundles

FEET_GO_ON = "Continue: the drawing really is in feet"


def check_feet(model, layers):
    """A feet-and-inch drawing is nearly always drawn in inches. A DXF
    without $INSUNITS can be linked as feet by mistake, which makes it
    12 times too big, and nothing complains (found 2026-12-06). So show
    how big the tendon lines are, and let the user stop."""
    xs = [x for p in model.paths if p.layer in layers for x, y in p.points]
    ys = [y for p in model.paths if p.layer in layers for x, y in p.points]
    choice = forms.alert(
        u"The drawing is linked in feet, so its tendons cover {:.0f} m × {:.0f} m."
        .format((max(xs) - min(xs)) / 1000.0, (max(ys) - min(ys)) / 1000.0),
        sub_msg="Feet-and-inch drawings are usually drawn in inches. If that size "
                "is too big, remove the link and link the drawing again "
                "(Insert > Link CAD) with Import units: Inches.",
        options=["Stop, so I can link the drawing again in inches", FEET_GO_ON])
    if choice != FEET_GO_ON:
        script.exit()


def make_from_drawing(mode):
    # 1. The linked PT drawing, and the DXF beside it.
    link = choose_link()
    linked_file = ptrevit.link_file(doc, link)
    dxf_path = ptrevit.dxf_beside(linked_file)
    if dxf_path is None:
        forms.alert("Revit cannot read the text in a linked DWG, so the tool reads a DXF.",
                    sub_msg="Pick the DXF saved from this drawing (AutoCAD: Save As > DXF).")
        dxf_path = forms.pick_file(file_ext="dxf", title="Pick the DXF of the PT drawing",
                                   init_dir=os.path.dirname(linked_file) if linked_file else "")
        if not dxf_path:
            script.exit()
    drawing = dxf.read(dxf_path)

    # 2. The layers, level and heights for this drawing: asked the first
    #    time (or on Shift+click), then remembered.
    all_settings = remembered("settings", {})
    key = dxf_path.lower()
    unit_id = doc.GetUnits().GetFormatOptions(DB.SpecTypeId.Length).GetUnitTypeId().TypeId
    imperial = drawing.units in (1, 2) or "feet" in unit_id or "inches" in unit_id
    if key not in all_settings or SHIFT_CLICK:
        all_settings[key] = ask_settings(os.path.basename(dxf_path), drawing,
                                         imperial, all_settings.get(key))
        remember("settings", all_settings)
    settings = upgrade_settings(all_settings[key])
    level = doc.GetElement(ptrevit.element_id(settings["level"]))
    if level is None:
        forms.alert("The level chosen for this drawing no longer exists.",
                    sub_msg="Shift+click the button to choose again.", exitscript=True)

    # 3. Place the drawing where the link is, in mm, and read its heights
    #    in the drawing's units (inches for feet-and-inch drawings).
    tendon_layers = [f[1] for f in settings["families"]]
    convert, unit_name = ptrevit.drawing_to_model(link, drawing, tendon_layers)
    if convert is None:
        forms.alert("The DXF does not match the linked drawing: {}.".format(unit_name),
                    sub_msg="Check that the DXF was saved from the linked drawing, "
                            "or Shift+click to choose the layers again.", exitscript=True)
    model = drawing.converted(convert)
    if unit_name == "feet":
        check_feet(model, tendon_layers)
    read_value = units.inch_text_to_mm if unit_name in ("inches", "feet") else tendons.first_number
    shared = tendons.share_cgs_texts(model, [(f[1], f[4]) for f in settings["families"]])
    families = [tendons.Family(model, f[0], f[1], f[2], f[3], shared[f[1]], read_value)
                for f in settings["families"]]
    numbered = tendons.numbered_texts(model, read_value)  # for Look around

    # 4. Pick lines, check them in the window, build. Again until Esc.
    #    The picked lines stay in colour until the window closes.
    while True:
        highlight = ptrevit.Highlight(doc, uidoc)
        try:
            picked = pick_lines(mode, link, families, highlight)
            if picked is None:
                return  # Esc: the user is done
            if not picked:
                forms.alert("No tendon line there. Pick again, or press Esc to stop.")
                continue
            window, datas, old = check_lines(picked, families, settings, dxf_path,
                                             highlight, numbered)
        finally:
            highlight.close()  # before building: the highlight is never kept
        if window.result != "ok":
            continue
        apply_answers(window, datas)
        report(*build_all(datas, old, "PT Tendons"))


def check_lines(picked, families, settings, dxf_path, highlight, numbered=None):
    """Open the window for the picked lines. If the user asks for every
    line on their layers, pick those and open it again.
    Returns (the closed window, each line's settings, the old bundles
    those lines replace)."""
    bases = dict((f[0], -settings["soffit"] - (settings["beam"] if f[0] == "Beam" else 0))
                 for f in settings["families"])
    while True:
        existing = dict((d["key"], (s, d)) for s, d in ptrevit.all_bundles(doc) if "key" in d)
        defaults = remembered("defaults", FIRST_DEFAULTS)
        datas, old, problems, sources = [], [], [], []
        for family, line in picked:
            line_key = ptrevit.line_key(line.points)
            # The heights on the drawing, and the texts each comes from.
            rows, line_sources = family.profile_details(line)
            if line_key in existing:
                # Already a bundle: start from its own settings, but
                # keep the heights it was given.
                shape, data = existing[line_key]
                old.append((shape, data))
                if not ptrevit.same_line(data["line"], line.points):
                    # Its line has changed shape (an arc made before arcs
                    # were read, or a line moved on the drawing): take the
                    # new line, and its heights, from the drawing.
                    data["line"] = line.points
                    data["rows"] = rows
                    problems.append("{}: its line on the drawing has changed, so its "
                                    "heights were read again from the drawing."
                                    .format(data["name"]))
                else:
                    line_sources = matching_sources(data["rows"], rows, line_sources)
            else:
                data = dict(defaults)
                data.update({
                    "version": 1, "name": family.name(line), "family": family.label,
                    "layer": line.layer, "source": dxf_path, "key": line_key,
                    "line": line.points, "rows": rows,
                    "level": settings["level"], "base": bases[family.label],
                    "soffit_from": settings.get("soffit_from", "fixed"),
                    "drop": settings["beam"] if family.label == "Beam" else 0.0,
                    "cgs_add": settings["cgs_add"],
                })
            datas.append(data)
            sources.append(line_sources)
        missing = [d["name"] for d in datas if any(r[1] is None for r in d["rows"])]
        if missing:
            problems.append("Some heights are missing: fill in the pink and amber cells{}. "
                            "Click a point to see where it is."
                            .format(" of " + ", ".join(missing) if len(datas) > 1 else ""))
        summary = datas[0]["name"] if len(datas) == 1 else \
            "{} lines: {}".format(len(datas), ", ".join(d["name"] for d in datas[:6])
                                  + (" ..." if len(datas) > 6 else ""))
        if old:
            summary += " (already made: OK replaces them)"
        window = open_window(summary, datas, problems, True, highlight, sources, numbered)
        if window.result != "layer":
            return window, datas, old
        layers = set(line.layer for _, line in picked)
        picked = [(f, line) for f in families for line in f.lines if line.layer in layers]
        highlight.show(lines_shown(picked))


def matching_sources(saved_rows, rows, sources):
    """The texts on the drawing for a bundle's saved height points: a
    saved point gets the texts of the drawing's point of the same type at
    the same distance (within 1 mm), and none if there is no such point."""
    found = []
    for along, _, kind, _ in saved_rows:
        same = [pairs for row, pairs in zip(rows, sources)
                if row[2] == kind and abs(row[0] - along) < 1.0]
        found.append(same[0] if same else [])
    return found


# ---------------------------------------------------------------- editing

def edit_bundles():
    # The selected bundles, or the ones the user picks now.
    chosen = []
    for element_id in uidoc.Selection.GetElementIds():
        element = doc.GetElement(element_id)
        data = ptrevit.saved_data(element)
        if data:
            chosen.append((element, data))
    if not chosen:
        refs = with_banner("Select the bundles to edit, then Finish", lambda: uidoc.Selection.PickObjects(
            ObjectType.Element, BundleFilter(), "Select the bundles to edit, then Finish"))
        if not refs:
            return
        for ref in refs:
            element = doc.GetElement(ref)
            chosen.append((element, ptrevit.saved_data(element)))

    datas = [json.loads(jsontext.dumps(d)) for _, d in chosen]  # copies to change
    summary = datas[0]["name"] if len(datas) == 1 else "{} bundles".format(len(datas))
    # The bundles' lines in teal, and the chosen point, while the window is open.
    highlight = ptrevit.Highlight(doc, uidoc)
    try:
        highlight.show(dict((ptrevit.line_key(d["line"]), d["line"]) for d in datas))
        window = open_window(summary, datas, [], False, highlight)
    finally:
        highlight.close()
    if window.result != "ok":
        return
    apply_answers(window, datas)
    report(*build_all(datas, chosen, "PT Tendons: edit"))


# ---------------------------------------------------------------- start

mode = forms.CommandSwitchWindow.show(
    [CLICK, BOX, EDIT], message="PT Tendons: what would you like to do?")
if mode == EDIT:
    edit_bundles()
elif mode:
    make_from_drawing(mode)
