# -*- coding: utf-8 -*-
"""Draws a picture made of flat shapes in a window, such as the 3D
picture of a cabinet.

It knows nothing about cabinets: another file works out the shapes (for
the base cabinet, picture() in cabinet.py), so other tools can use it
too.
"""

import clr

# Polygon, Brush and Point are part of WPF. IronPython can only import
# from a .NET library after AddReference has loaded it.
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")
from System.Windows import Point
from System.Windows.Media import BrushConverter, PenLineJoin, PointCollection
from System.Windows.Shapes import Polygon

MARGIN = 4      # free space around the picture, so that no line is cut off
LINE = 1        # how thick the lines are
FADED = 0.3     # how strong a faded picture is: 1 is normal, 0 is invisible


def brush(colour):
    """What WPF paints with, from a colour such as "#FAFBFC". With eight
    letters the first two say how see-through it is: 00 is invisible, FF
    is solid."""
    return BrushConverter().ConvertFromString(colour)


# The colour of each side of each kind of shape. The top is the lightest
# and the left the darkest, as if light falls on it from above. A door is
# see-through (8C is just over half).
FILLS = {
    ("panel", "top"): brush("#FAFBFC"),
    ("panel", "front"): brush("#E9ECEF"),
    ("panel", "left"): brush("#CDD3DA"),
    ("door", "top"): brush("#8CD9F1ED"),
    ("door", "front"): brush("#8CBFE5DE"),
    ("door", "left"): brush("#8CA7D8CF"),
}


class Preview(object):
    """The picture on a Canvas: an empty area in a window to draw on. The
    Canvas needs a Width and a Height in its XAML."""

    def __init__(self, canvas):
        self.canvas = canvas
        # The lines around a door are the teal of styles.xaml.
        self.lines = {"panel": brush("#4B535D"),
                      "door": canvas.FindResource("SG.Accent")}

    def show(self, shapes):
        """Draw these shapes instead of the ones that are there now. They
        come in the order to draw them: a list of (kind, side, corners),
        with each corner as (how far to the right, how far down)."""
        self.canvas.Children.Clear()
        self.canvas.Opacity = 1
        if not shapes:
            return

        # How big the picture is: from its first to its last corner.
        rights = [right for _, _, corners in shapes for right, _ in corners]
        downs = [down for _, _, corners in shapes for _, down in corners]
        first_right, first_down = min(rights), min(downs)
        width = max(rights) - first_right
        height = max(downs) - first_down

        # Make it as big as fits both ways, and put it in the middle.
        scale = min((self.canvas.Width - 2 * MARGIN) / width,
                    (self.canvas.Height - 2 * MARGIN) / height)
        from_left = (self.canvas.Width - width * scale) / 2
        from_top = (self.canvas.Height - height * scale) / 2

        for kind, side, corners in shapes:
            points = PointCollection()
            for right, down in corners:
                points.Add(Point(from_left + (right - first_right) * scale,
                                 from_top + (down - first_down) * scale))
            shape = Polygon()
            shape.Points = points
            shape.Fill = FILLS[kind, side]
            shape.Stroke = self.lines[kind]
            shape.StrokeThickness = LINE
            shape.StrokeLineJoin = PenLineJoin.Round
            self.canvas.Children.Add(shape)

    def fade(self):
        """Make the picture that is there pale, to say that it does not
        show what is typed now. show() makes it normal again."""
        self.canvas.Opacity = FADED
