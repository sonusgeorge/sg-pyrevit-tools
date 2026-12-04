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
4. Pick tendon lines, then check the window: number of tendons,
   spread, transition, end types, anchor families and heights.
5. Click OK. Pick more lines, or press Esc to stop.
6. To change bundles later, choose Edit bundles.
____________________________________________________________________
Good to know:
- Revit cannot read the text in a linked DWG, so the heights are
  read from the DXF.
- Heights in feet and fractional inches (4 3/8") are understood.
- A missing height is never guessed: it shows as ? in the window
  for you to fill in.
- Shift+click to choose the layers, level and heights again.
- Each OK is one undo step (Ctrl+Z).
____________________________________________________________________
Version 1.0 (December 2026). Tested in Revit 2027.
Press F1 for the full guide."""
__title__ = "PT\nTendons"
__author__ = "Sonu George"
__helpurl__ = "https://github.com/sonusgeorge/sg-pyrevit-tools#pt-tendons"

import json
import os

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType, PickBoxStyle
from Autodesk.Revit.Exceptions import OperationCanceledException

from sgtools import STYLES, bundles, dxf, ptrevit, tendons, units
from sgtools.banner import PickBanner

doc = revit.doc
uidoc = revit.uidoc
config = script.get_config()

FAMILIES = ["Banded", "Uniform", "Beam"]
NONE = "(none)"
NO_ANCHOR = "(none)"
VARIES = "(varies)"
CLICK_REACH = 100.0  # mm: how near a click must be to a tendon line
CLICK, BOX, EDIT = "Click tendon lines", "Drag a box", "Edit bundles"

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
    return json.loads(config.get_option(name, json.dumps(default)))


def remember(name, value):
    config.set_option(name, json.dumps(value))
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


def pick_lines(mode, link, families):
    """The tendon lines the user clicks, or that cross the box they drag.
    Returns [(family, line)], or None when they press Esc."""
    every = [(f, line) for f in families for line in f.lines]
    if mode == CLICK:
        refs = with_banner("Click tendon lines, then Finish", lambda: uidoc.Selection.PickObjects(
            ObjectType.PointOnElement, LinkFilter(link.Id), "Click tendon lines, then Finish"))
        if not refs:
            return None
        picked = []
        for ref in refs:
            click = (ref.GlobalPoint.X * ptrevit.MM, ref.GlobalPoint.Y * ptrevit.MM)
            near = min(every, key=lambda fl: tendons.distance_to_path(click, fl[1]))
            if tendons.distance_to_path(click, near[1]) <= CLICK_REACH and near not in picked:
                picked.append(near)
        return picked
    box = with_banner("Drag a box across the tendon lines", lambda: uidoc.Selection.PickBox(
        PickBoxStyle.Crossing, "Drag a box across the tendon lines"))
    if box is None:
        return None
    x0, x1 = sorted([box.Min.X * ptrevit.MM, box.Max.X * ptrevit.MM])
    y0, y1 = sorted([box.Min.Y * ptrevit.MM, box.Max.Y * ptrevit.MM])
    return [fl for fl in every if crosses_box(fl[1].points, x0, y0, x1, y1)]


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
KINDS = ["tendon", "support", "height"]


def guess_layer(layers, family, kind):
    """Guess a family's layer from the layer names: its word (BAND,
    UNIFORM, BEAM) plus TENDON, SUPPORT, or CHAIR/HEIGHT for the height
    texts. None unless exactly one layer fits."""
    found = []
    for layer in layers:
        name = layer.upper()
        if FAMILY_WORDS[family] not in name:
            continue
        is_height = "CHAIR" in name or "HEIGHT" in name
        if (kind == "tendon" and "TENDON" in name
                or kind == "support" and "SUPPORT" in name and not is_height
                or kind == "height" and is_height):
            found.append(layer)
    return found[0] if len(found) == 1 else None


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
            values = chosen.get(family, [None, None, None])
            for kind, value in zip(KINDS, values):
                items = ([NONE] if kind == "tendon" else [""]) + layers
                combo = self.combo(family, kind)
                combo.ItemsSource = items
                combo.SelectedItem = value if value in layers else items[0]
        self.cgs_combo.ItemsSource = [""] + layers
        self.cgs_combo.SelectedItem = start["cgs_layer"] if start["cgs_layer"] in layers else ""

        # The levels, lowest first, and the heights in the project's units.
        self.level_combo.ItemsSource = [level.Name for level in levels]
        ids = [int(level.Id.Value) for level in levels]
        self.level_combo.SelectedIndex = ids.index(start["level"]) if start["level"] in ids else 0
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
            tendon, support, height = [self.combo(family, kind).SelectedItem for kind in KINDS]
            if tendon == NONE:
                continue  # this family is skipped
            if not support or not height:
                problems.append("{}: choose its support line and height text layers, "
                                "or (none) as its tendon layer.".format(family))
            settings["families"].append([family, tendon, support, height])
        if not settings["families"]:
            problems.append("Choose the tendon layer of at least one family.")
        settings["cgs_layer"] = self.cgs_combo.SelectedItem
        if not settings["cgs_layer"]:
            problems.append("Choose the layer of the CGS texts.")
        # int(): Revit gives a .NET Int64, which json cannot save.
        settings["level"] = int(self.levels[self.level_combo.SelectedIndex].Id.Value)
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
    start = previous
    if start is None:
        view_level = getattr(doc.ActiveView, "GenLevel", None)
        inch = units.MM_PER_INCH
        cgs = [layer for layer in layers if "CGS" in layer.upper()]
        start = {
            "families": [[f] + [guess_layer(layers, f, kind) for kind in KINDS]
                         for f in FAMILIES],
            "cgs_layer": cgs[0] if len(cgs) == 1 else None,
            "level": int(view_level.Id.Value) if view_level else None,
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

class BundleWindow(forms.WPFWindow):
    """Shows the values of one or more bundles for checking and changing.
    After it closes, 'result' is "ok", "layer" (the user wants every line
    on the layer) or None (closed), and 'values' / 'rows' hold the answers."""

    def __init__(self, summary, values_list, rows, length, problems,
                 anchor_labels, allow_layer):
        self.merge_resource_dict(STYLES)
        forms.WPFWindow.__init__(self, "BundleWindow.xaml")
        self.result = None
        self.values = None
        self.rows = None
        self.length = length
        self.summary_text.Text = summary
        self.layer_btn.Visibility = self.visible(allow_layer)

        # A value shared by every bundle is shown; one that differs shows (varies).
        self.shown = {}
        for key in VALUE_KEYS:
            found = set(json.dumps(v[key]) for v in values_list)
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

        # The heights, one line per point (only for a single line or bundle).
        self.original = {}
        self.heights_panel.Visibility = self.visible(rows is not None)
        if rows is not None:
            lines = []
            for row in rows:
                text = self.row_text(row)
                self.original[text] = row
                lines.append(text)
            self.heights_box.Text = "\n".join(lines)
        self.show_problems(problems)

    @staticmethod
    def visible(flag):
        from System.Windows import Visibility
        return Visibility.Visible if flag else Visibility.Collapsed

    @staticmethod
    def fill_combo(combo, items, selected):
        items = list(items)
        if selected not in items:
            items.append(selected)  # e.g. (varies), or an anchor no longer loaded
        combo.ItemsSource = items
        combo.SelectedItem = selected

    @staticmethod
    def row_text(row):
        along, value, kind = row[0], row[1], row[2]
        height = "?" if value is None else ptrevit.show(doc, value)
        return "{} | {} | {}".format(ptrevit.show(doc, along), height, kind)

    def show_problems(self, problems):
        self.problem_text.Text = "\n".join(problems)
        self.problem_box.Visibility = self.visible(bool(problems))

    def read_answers(self):
        """Read every box. Returns a list of problems (empty if all is well)."""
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

        if self.heights_panel.Visibility == self.visible(True):
            rows = []
            for number, text in enumerate(self.heights_box.Text.splitlines(), 1):
                if not text.strip():
                    continue
                if text in self.original:
                    row = self.original[text]
                    if row[1] is None:
                        problems.append("Height point {} is missing its height.".format(number))
                    rows.append(row)
                    continue
                parts = [p.strip() for p in text.split("|")]
                along = ptrevit.read(doc, parts[0]) if parts else None
                value = ptrevit.read(doc, parts[1]) if len(parts) > 1 else None
                kind = parts[2].upper() if len(parts) > 2 else "CHAIR"
                if along is None or value is None or kind not in ("CGS", "CHAIR"):
                    problems.append("Height point {} ('{}') must be: distance | height | CGS or chair."
                                    .format(number, text.strip()))
                    continue
                if along < -1 or along > self.length + 1:
                    problems.append("Height point {} is beyond the end of the line.".format(number))
                    continue
                rows.append([along, value, "CGS" if kind == "CGS" else "chair", None])
            if len(rows) < 2:
                problems.append("A line needs at least 2 height points.")
            self.rows = sorted(rows, key=lambda r: r[0])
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


def open_window(summary, datas, problems, allow_layer):
    """Open the window for these bundles' settings. Returns the window."""
    single = datas[0] if len(datas) == 1 else None
    window = BundleWindow(
        summary, datas, single["rows"] if single else None,
        tendons_length(single) if single else 0, problems,
        sorted(ptrevit.anchor_types(doc)), allow_layer)
    window.ShowDialog()
    return window


def tendons_length(data):
    return bundles.line_length(data["line"])


def apply_answers(window, datas):
    """Put the window's answers into each bundle's settings. A (varies)
    answer keeps each bundle's own value."""
    for data in datas:
        for key, value in window.values.items():
            if value != VARIES:
                data[key] = value
        if window.rows is not None:
            data["rows"] = window.rows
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
        for data in datas:
            try:
                shape, found = ptrevit.build_bundle(doc, data)
            except Exception as error:
                problems.append("{} could not be made: {}".format(data["name"], error))
                continue
            problems += found
            if shape is not None:
                made += 1
                tendon_count += data["count"]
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
    settings = all_settings[key]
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
    read_value = units.inch_text_to_mm if unit_name in ("inches", "feet") else tendons.first_number
    shared = tendons.share_cgs_texts(model, settings["cgs_layer"], tendon_layers)
    families = [tendons.Family(model, f[0], f[1], f[2], f[3], shared[f[1]], read_value)
                for f in settings["families"]]
    bases = dict((f[0], -settings["soffit"] - (settings["beam"] if f[0] == "Beam" else 0))
                 for f in settings["families"])

    # 4. Pick lines, check them in the window, build. Again until Esc.
    while True:
        picked = pick_lines(mode, link, families)
        if picked is None:
            return  # Esc: the user is done
        if not picked:
            forms.alert("No tendon line there. Pick again, or press Esc to stop.")
            continue
        while True:
            existing = dict((d["key"], (s, d)) for s, d in ptrevit.all_bundles(doc) if "key" in d)
            defaults = remembered("defaults", FIRST_DEFAULTS)
            datas, old, problems = [], [], []
            for family, line in picked:
                line_key = ptrevit.line_key(line.points)
                if line_key in existing:
                    # Already a bundle: start from its own settings, but
                    # keep the heights it was given.
                    shape, data = existing[line_key]
                    old.append((shape, data))
                else:
                    data = dict(defaults)
                    data.update({
                        "version": 1, "name": family.name(line), "family": family.label,
                        "layer": line.layer, "source": dxf_path, "key": line_key,
                        "line": line.points, "rows": family.profile(line),
                        "level": settings["level"], "base": bases[family.label],
                        "cgs_add": settings["cgs_add"],
                    })
                datas.append(data)
            missing = [d for d in datas if any(r[1] is None for r in d["rows"])]
            if len(datas) == 1 and missing:
                problems.append("Some heights are missing (shown as ?). Fill them in:")
                problems += ["    " + r[3] for r in datas[0]["rows"] if r[3]]
            if len(datas) > 1:
                for d in missing:
                    problems.append("{} has missing heights and will be skipped. "
                                    "Select it alone to fill them in.".format(d["name"]))
                    for row in d["rows"]:
                        if row[3]:
                            problems.append("    " + row[3])
            summary = datas[0]["name"] if len(datas) == 1 else \
                "{} lines: {}".format(len(datas), ", ".join(d["name"] for d in datas[:6])
                                      + (" ..." if len(datas) > 6 else ""))
            if old:
                summary += " (already made: OK replaces them)"
            window = open_window(summary, datas, problems, allow_layer=True)
            if window.result == "layer":
                layers = set(line.layer for _, line in picked)
                picked = [(f, line) for f in families for line in f.lines if line.layer in layers]
                continue
            break
        if window.result != "ok":
            continue
        apply_answers(window, datas)
        ready = [d for d in datas if all(r[1] is not None for r in d["rows"])]
        old_ready = [(s, d) for s, d in old if any(d is r for r in ready)]
        report(*build_all(ready, old_ready, "PT Tendons"))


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

    datas = [json.loads(json.dumps(d)) for _, d in chosen]  # copies to change
    summary = datas[0]["name"] if len(datas) == 1 else "{} bundles".format(len(datas))
    window = open_window(summary, datas, [], allow_layer=False)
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
