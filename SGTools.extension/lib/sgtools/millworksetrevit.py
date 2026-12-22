# -*- coding: utf-8 -*-
"""The Revit side of the Millwork Set tool: making the types of a set and
placing all of it in one go.

Where everything goes comes from millworkset.py, in mm from the corner of
the set. This file turns that into places in the project. The types are
made by millworkrevit.py (cabinets) and countertoprevit.py (countertops),
which also places each element.
"""

from pyrevit import DB, revit

from sgtools import countertoprevit, millworkrevit
from sgtools.millworkrevit import MM_PER_FOOT


class Spot(object):
    """A place in the project for one cabinet or countertop.

    countertoprevit.place_at and place_on want the same things of it as of
    a row of cabinets: 'front', the way it faces, 'along', the way that is
    to its right, the level, and the point."""

    def __init__(self, placed, corner, way, level):
        # The set's x runs along side A, which is 'way' in the project. Its
        # y runs to the back: a quarter turn to the left of that.
        to_back = DB.XYZ(-way.Y, way.X, 0)

        def turned(x, y):
            return way.Multiply(x) + to_back.Multiply(y)

        x, y = placed.point
        self.point = (DB.XYZ(corner.X, corner.Y, level.Elevation)
                      + turned(x / MM_PER_FOOT, y / MM_PER_FOOT)
                      + DB.XYZ.BasisZ.Multiply(placed.height / MM_PER_FOOT))
        self.front = turned(*placed.front)
        self.along = DB.XYZ(-self.front.Y, self.front.X, 0)
        self.level_id = level.Id

    def place_point(self, _middle):
        """place_on asks a row of cabinets for the point. Here it is known
        already."""
        return self.point


def type_ids(doc, family):
    """The ids of the family's types, or none without a family."""
    if family is None:
        return []
    return [symbol.Id for symbol in millworkrevit.family_types(doc, family)]


def cabinet_type(doc, family, base_cabinet, old_ids):
    """The type for this cabinet: one that is exactly the same, or a new
    one. A type that the project had already is never changed, because
    placed cabinets use it: the new one then gets a number, "... (2)"."""
    symbol = millworkrevit.find_match(doc, family, base_cabinet)
    if symbol is not None:
        return symbol
    name = base_cabinet.type_name()
    same_name = millworkrevit.find_type(doc, family, name)
    if same_name is not None and same_name.Id in old_ids:
        name = millworkrevit.next_type_name(doc, family, name)
    return millworkrevit.ready_type(doc, family, base_cabinet, name)


def delete_unused(doc, family, old_ids, used_ids):
    """Delete the types that came along with a family file: the ones that
    the project did not have before, and that this set does not use."""
    extra = [id_ for id_ in type_ids(doc, family)
             if id_ not in old_ids and id_ not in used_ids]
    if extra:
        with revit.Transaction("Remove the extra types", doc=doc,
                               log_errors=False):
            for id_ in extra:
                doc.Delete(id_)


def create(doc, millwork_set, cabinet_family, top_family, old_ids, corner, way,
           level, sink=None):
    """Make every type and place every cabinet, countertop and sink.
    Returns the placed elements.

    'corner' is the point of the first click, and 'way' the direction of
    side A, 1 long. 'sink' is the type of the real sink, or None. 'old_ids'
    are the ids of the types that the project had before the families were
    loaded.

    Revit needs a Transaction for each change. A TransactionGroup holds
    them together: Assimilate makes them one step, so one Undo takes the
    whole set away, and RollBack undoes all of them if something fails."""
    group = DB.TransactionGroup(doc, "Millwork Set")
    group.Start()
    try:
        elements = []

        symbols = [cabinet_type(doc, cabinet_family, placed.what, old_ids)
                   for placed in millwork_set.cabinets]
        with revit.Transaction("Place the cabinets", doc=doc, log_errors=False):
            for placed, symbol in zip(millwork_set.cabinets, symbols):
                spot = Spot(placed, corner, way, level)
                elements.append(countertoprevit.place_at(doc, symbol, spot,
                                                         spot.point))

        for placed in millwork_set.tops:
            top = placed.what
            symbol = countertoprevit.ready_type(doc, top_family, top)
            symbols.append(symbol)
            elements += countertoprevit.place_on(
                doc, symbol, Spot(placed, corner, way, level), 0, top,
                sink if top.real_sink is not None else None)

        used_ids = [symbol.Id for symbol in symbols]
        for family in (cabinet_family, top_family):
            delete_unused(doc, family, old_ids, used_ids)

        # Revit can undo a change without an error. Then an element that
        # was placed is not there any more.
        if not all(element.IsValidObject for element in elements):
            raise Exception("Revit left out a part of the set.")
        group.Assimilate()
        return elements
    finally:
        # Still open: something went wrong before Assimilate.
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()
