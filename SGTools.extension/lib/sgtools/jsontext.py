# -*- coding: utf-8 -*-
"""JSON text that IronPython can always write.

IronPython's json.dumps fails on text with letters such as ¼, °, Ø, ±
or a non-breaking space: in IronPython every string is a str, so json
tries to decode it as UTF-8, and a single one of those letters is not
UTF-8. dumps() writes them as \\u escapes instead, exactly as json.dumps
does in CPython, so json.loads reads them back unchanged.

Plain Python with no Revit, so it can be checked outside Revit.
"""

import json
import re

NOT_ASCII = re.compile(r"[^\x00-\x7f]")


def escape(match):
    """One letter that is not ASCII as a JSON \\u escape."""
    code = ord(match.group())
    if code > 0xFFFF:
        # Only in a Python that keeps such a letter as one character
        # (IronPython already gives its two halves): JSON wants two.
        code -= 0x10000
        return u"\\u{:04x}\\u{:04x}".format(0xD800 + (code >> 10), 0xDC00 + (code & 0x3FF))
    return u"\\u{:04x}".format(code)


def dumps(value):
    """json.dumps(value), safe for any text."""
    # ensure_ascii=False skips the decode that fails in IronPython.
    return NOT_ASCII.sub(escape, json.dumps(value, ensure_ascii=False))
