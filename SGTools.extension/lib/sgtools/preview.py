# -*- coding: utf-8 -*-
"""A 3D picture of boxes with dimensions in a window, which you can turn,
zoom and move with the mouse.

It knows nothing about cabinets: another file says which boxes and
dimensions there are (for the base cabinet, cabinet.py), and boxview.py
does the maths. So other tools can use it too.
"""

import math

import clr

# Polygon, Brush and Point are part of WPF. IronPython can only import
# from a .NET library after AddReference has loaded it.
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")
from System.Windows import Point, Size, Visibility
from System.Windows.Controls import Canvas, TextBlock
from System.Windows.Input import MouseButton
from System.Windows.Media import BrushConverter, PenLineJoin, PointCollection
from System.Windows.Shapes import Line, Polygon

from sgtools import boxview

# The view you start with, in degrees (see boxview.View): a bit to the
# left of the front, and a bit from above.
START_TURN = 30
START_TILT = 20

# Sizes on the screen. They stay the same when you zoom.
MARGIN = 46        # free space around the picture, for the dimensions
LINE = 1           # how thick the lines are
DIMENSION_AT = 22  # how far a dimension line is from the boxes
LINE_GAP = 4       # between the boxes and the short lines, and past them
TEXT_SIZE = 12

DEGREES = 0.5              # how far one step of the mouse turns
ZOOM_STEP = 1.2            # how much one step of the wheel zooms
ZOOM_LEAST, ZOOM_MOST = 0.5, 20.0
FADED = 0.3                # how strong a faded picture is: 1 is normal


def brush(colour):
    """What WPF paints with, from a colour such as "#FAFBFC". With eight
    letters the first two say how see-through it is: 00 is invisible, FF
    is solid."""
    return BrushConverter().ConvertFromString(colour)


# The colour of each side of a box. The top is the lightest and the side
# the darkest, as if light falls on it from above. The second group is
# for see-through boxes, such as doors (8C is just over half).
FILLS = {
    (False, "top"): brush("#FAFBFC"),
    (False, "front"): brush("#E9ECEF"),
    (False, "side"): brush("#CDD3DA"),
    (True, "top"): brush("#8CD9F1ED"),
    (True, "front"): brush("#8CBFE5DE"),
    (True, "side"): brush("#8CA7D8CF"),
}
# The same for the boxes that are chosen, see Preview.choose.
CHOSEN_FILLS = {
    (False, "top"): brush("#E3F4F1"),
    (False, "front"): brush("#B9E2DB"),
    (False, "side"): brush("#93CFC4"),
    (True, "top"): brush("#A68FD3C8"),
    (True, "front"): brush("#A66FC3B6"),
    (True, "side"): brush("#A65AB0A3"),
}
BOX_LINES = brush("#4B535D")
BEHIND_TEXT = brush("#FBFCFC")  # as behind the picture in the window


class DimensionDrawing(object):
    """The three lines and the text of one dimension on the Canvas."""

    def __init__(self, name, place, edges, text):
        self.name = name
        self.place = place
        self.edges = edges
        self.lines = [Line(), Line(), Line()]
        for line in self.lines:
            line.StrokeThickness = LINE
        self.text = TextBlock()
        self.text.Text = text
        self.text.FontSize = TEXT_SIZE
        self.text.Background = BEHIND_TEXT
        # Ask WPF how big the text is, with all the room it wants.
        self.text.Measure(Size(float("inf"), float("inf")))
        self.width = self.text.DesiredSize.Width
        self.height = self.text.DesiredSize.Height
        self.parts = self.lines + [self.text]

    def set_colour(self, colour):
        for line in self.lines:
            line.Stroke = colour
        self.text.Foreground = colour

    def set_visible(self, visible):
        for part in self.parts:
            part.Visibility = (Visibility.Visible if visible
                               else Visibility.Collapsed)

    def move(self, start, end, outwards):
        """Put the dimension beside the edge from 'start' to 'end', on the
        side that the arrow 'outwards' points to. All in Canvas units."""
        out_right, out_down = outwards

        def beside(point, distance):
            return (point[0] + out_right * distance,
                    point[1] + out_down * distance)

        # The dimension line, and a short line at each end of it.
        ends = [(beside(start, DIMENSION_AT), beside(end, DIMENSION_AT))]
        for point in (start, end):
            ends.append((beside(point, LINE_GAP),
                         beside(point, DIMENSION_AT + LINE_GAP)))
        for line, (first, last) in zip(self.lines, ends):
            line.X1, line.Y1 = first
            line.X2, line.Y2 = last

        # The text goes on the middle of the line. If the line is too
        # short for that, the text goes past it.
        middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        along_line = (abs(out_down) * self.width + abs(out_right) * self.height)
        across_line = (abs(out_right) * self.width + abs(out_down) * self.height)
        distance = DIMENSION_AT
        if length < along_line + 4 * LINE_GAP:
            distance += LINE_GAP + across_line / 2
        right, down = beside(middle, distance)
        Canvas.SetLeft(self.text, right - self.width / 2)
        Canvas.SetTop(self.text, down - self.height / 2)


class Preview(object):
    """The picture on a Canvas: an empty area in a window to draw on. The
    Canvas needs a Width and a Height in its XAML, and a Background,
    because without one it only notices the mouse above a shape.

    'always' are the names of the dimensions that always show. Another one
    shows only while it is marked."""

    def __init__(self, canvas, always):
        self.canvas = canvas
        self.always = always
        self.marked = None       # the name of the dimension in teal
        self.dimensions = []
        self.boxes = {}
        self.groups = {}
        self.see_through = []
        self.chosen = set()      # the names of the boxes in teal
        self.dragging = None     # "turn" or "move" while a button is down
        self.last_mouse = None
        self.grey = canvas.FindResource("SG.Muted")
        self.teal = canvas.FindResource("SG.Accent")
        self.forget_shapes()
        self.start_view()

        canvas.MouseDown += self.mouse_down
        canvas.MouseMove += self.mouse_move
        canvas.MouseUp += self.mouse_up
        canvas.LostMouseCapture += self.mouse_lost
        canvas.MouseWheel += self.mouse_wheel

    # ------------------------------------------------ what there is to draw

    def show(self, boxes, see_through, dimensions):
        """Draw these boxes instead of the ones that are there now, seen
        from the same side as before. 'boxes' is {name: box},
        'see_through' the names of those to see through, and 'dimensions'
        a list of (name, place, edges, text), see dimensions() in
        cabinet.py."""
        self.show_groups({"all": boxes}, see_through, dimensions)

    def show_groups(self, groups, see_through, dimensions):
        """Like show(), for many boxes in groups: {group: {name: box}}. See
        boxview.groups_back_to_front for what a group may be."""
        self.groups = groups
        boxes = {}
        for some in groups.values():
            boxes.update(some)
        self.boxes = boxes
        self.see_through = see_through
        self.dimensions = [DimensionDrawing(*each) for each in dimensions]
        self.forget_shapes()

        # The room that all the boxes take: from the lowest to the highest
        # x, y and z.
        room = []
        for direction in (0, 1, 2):
            room.append((min(box[direction][0] for box in boxes.values()),
                         max(box[direction][1] for box in boxes.values())))
        self.middle = [(first + last) / 2.0 for first, last in room]

        # How much smaller to draw it. From corner to corner is the widest
        # it gets when you turn it, so it always fits and does not grow
        # and shrink while you turn.
        wide, deep, high = [last - first for first, last in room]
        widest = math.hypot(wide, deep)
        tilt = math.radians(START_TILT)
        highest = high * math.cos(tilt) + widest * math.sin(tilt)
        self.scale = min((self.canvas.Width - 2 * MARGIN) / widest,
                         (self.canvas.Height - 2 * MARGIN) / highest)
        self.canvas.Opacity = 1
        self.draw()

    def choose(self, names):
        """Paint the boxes with these names teal, and the others normal."""
        self.chosen = set(names)
        for polygon, name, side in self.painted:
            polygon.Fill = self.fill(name, side)

    def fill(self, name, side):
        """The colour of one side of this box."""
        fills = CHOSEN_FILLS if name in self.chosen else FILLS
        return fills[name in self.see_through, side]

    def mark(self, name):
        """Show the dimension with this name in teal. None marks none."""
        self.marked = name
        self.draw()

    def fade(self):
        """Make the picture that is there pale, to say that it does not
        show what is typed now. show() makes it normal again."""
        self.canvas.Opacity = FADED

    # ------------------------------------------------ drawing

    def forget_shapes(self):
        self.shapes = {}          # see get_shapes
        self.painted = []         # (polygon, name of its box, its side)
        self.sides_drawn = None   # the sides that are on the Canvas now

    def get_shapes(self, sides):
        """The shapes to draw when you see these sides of the boxes, in
        the order to draw them: a list of (polygon, its corners in 3D).
        They are made once for each of the 8 cases and then remembered,
        because finding the order takes longer than all the rest."""
        if sides not in self.shapes:
            shapes = []
            for name in boxview.groups_back_to_front(self.groups, sides):
                see_through = name in self.see_through
                for side, corners in boxview.seen_sides(self.boxes[name], sides):
                    polygon = Polygon()
                    polygon.Fill = self.fill(name, side)
                    polygon.Stroke = self.teal if see_through else BOX_LINES
                    polygon.StrokeThickness = LINE
                    polygon.StrokeLineJoin = PenLineJoin.Round
                    shapes.append((polygon, corners))
                    self.painted.append((polygon, name, side))
            self.shapes[sides] = shapes
        return self.shapes[sides]

    def draw(self):
        """Put every shape and dimension where it belongs in this view."""
        if not self.boxes:
            return
        view = boxview.View(self.turn, self.tilt)
        shapes = self.get_shapes(view.sides)
        if self.sides_drawn != view.sides:
            # Other sides are in view, so other shapes must be there.
            self.canvas.Children.Clear()
            for polygon, _corners in shapes:
                self.canvas.Children.Add(polygon)
            for dimension in self.dimensions:
                for part in dimension.parts:
                    self.canvas.Children.Add(part)
            self.sides_drawn = view.sides

        # The middle of the boxes is drawn in the middle of the Canvas,
        # plus how far you moved the picture.
        scale = self.scale * self.zoom
        middle_right, middle_down = view.on_picture(self.middle)
        from_left = self.canvas.Width / 2 + self.moved[0] - middle_right * scale
        from_top = self.canvas.Height / 2 + self.moved[1] - middle_down * scale

        def on_canvas(point):
            return from_left + point[0] * scale, from_top + point[1] * scale

        for polygon, corners in shapes:
            points = PointCollection()
            for corner in corners:
                points.Add(Point(*on_canvas(view.on_picture(corner))))
            polygon.Points = points

        for dimension in self.dimensions:
            marked = dimension.name == self.marked
            edge = None
            if marked or dimension.name in self.always:
                edge = boxview.outer_edge(dimension.edges, dimension.place, view)
            dimension.set_visible(edge is not None)
            if edge is not None:
                start, end, outwards = edge
                dimension.set_colour(self.teal if marked else self.grey)
                dimension.move(on_canvas(start), on_canvas(end), outwards)

    # ------------------------------------------------ the mouse

    def start_view(self):
        self.turn, self.tilt = START_TURN, START_TILT
        self.zoom = 1.0
        self.moved = (0, 0)  # to the right and down

    def mouse_down(self, sender, args):
        if args.ChangedButton == MouseButton.Left and args.ClickCount == 2:
            self.start_view()
            self.draw()
            return
        if args.ChangedButton == MouseButton.Left:
            self.dragging = "turn"
        elif args.ChangedButton == MouseButton.Middle:
            self.dragging = "move"
        else:
            return
        self.last_mouse = args.GetPosition(self.canvas)
        # Keep following the mouse when it leaves the Canvas.
        self.canvas.CaptureMouse()

    def mouse_move(self, sender, args):
        if self.dragging is None:
            return
        mouse = args.GetPosition(self.canvas)
        self.drag(mouse.X - self.last_mouse.X, mouse.Y - self.last_mouse.Y)
        self.last_mouse = mouse

    def drag(self, right, down):
        """Turn or move the picture as far as the mouse went."""
        if self.dragging == "turn":
            self.turn += right * DEGREES
            # Not further than straight from above or from below.
            self.tilt = max(-90, min(90, self.tilt + down * DEGREES))
        else:
            self.moved = (self.moved[0] + right, self.moved[1] + down)
        self.draw()

    def mouse_up(self, sender, args):
        self.canvas.ReleaseMouseCapture()  # this runs mouse_lost

    def mouse_lost(self, sender, args):
        self.dragging = None

    def mouse_wheel(self, sender, args):
        mouse = args.GetPosition(self.canvas)
        # One step of the wheel is 120. Towards you it is below 0.
        self.zoom_at(mouse.X, mouse.Y, ZOOM_STEP ** (args.Delta / 120.0))

    def zoom_at(self, x, y, times):
        """Zoom in or out, so that what is at this point of the Canvas
        stays there."""
        zoom = max(ZOOM_LEAST, min(ZOOM_MOST, self.zoom * times))
        times = zoom / self.zoom
        # How far the point is from the middle of the Canvas.
        right, down = x - self.canvas.Width / 2, y - self.canvas.Height / 2
        self.moved = (right - (right - self.moved[0]) * times,
                      down - (down - self.moved[1]) * times)
        self.zoom = zoom
        self.draw()
