# -*- coding: utf-8 -*-
"""Reading heights written in feet and fractional inches on a drawing,
for example 3 1/4", 3-1/4", H=3 1/4, 1'-2 1/2" or 3¼.

Plain Python with no Revit, so it can be checked outside Revit.
(Values the user types in a window are read by Revit itself, with the
project's units: see ptrevit.py.)
"""

import re

MM_PER_INCH = 25.4

# Single-character fractions some fonts use, written out in full.
FRACTIONS = {
    u"¼": u" 1/4", u"½": u" 1/2", u"¾": u" 3/4",
    u"⅛": u" 1/8", u"⅜": u" 3/8", u"⅝": u" 5/8",
    u"⅞": u" 7/8",
}


def inches(text):
    """The length in a text, in inches, or None if there is no number.
    3 1/4" -> 3.25, 3-1/4" -> 3.25, 1'-2 1/2" -> 14.5, 6 -> 6.0"""
    for symbol, written in FRACTIONS.items():
        text = text.replace(symbol, written)
    total = 0.0
    found = False

    # Feet: a number followed by ' (and maybe a dash after it).
    feet = re.search(r"(\d+(?:\.\d+)?)\s*'", text)
    if feet:
        total += float(feet.group(1)) * 12
        text = text[:feet.start()] + " " + text[feet.end():]
        found = True

    # A fraction such as 1/4. Taken out first, so its digits are not
    # mistaken for the whole inches.
    fraction = re.search(r"(\d+)\s*/\s*(\d+)", text)
    if fraction and float(fraction.group(2)) != 0:
        total += float(fraction.group(1)) / float(fraction.group(2))
        text = text[:fraction.start()] + " " + text[fraction.end():]
        found = True

    # The whole inches: the first number that is left.
    whole = re.search(r"\d+(?:\.\d+)?", text)
    if whole:
        total += float(whole.group())
        found = True
    return total if found else None


def inch_text_to_mm(text):
    """A height written in inches, in millimetres (None if no number)."""
    value = inches(text)
    return None if value is None else value * MM_PER_INCH
