# Change Scale: research

**Step:** research (plan, **research**, outline, code, explain, polish, stress-test, ship).
**Date:** December 2026. No code yet. Everything marked *to test* still has to be checked in Revit.

## The problem

You change a view's scale so it fits on the sheet, and several things go wrong at once:

- the view jumps to another place on the sheet,
- the notes, tags and dimensions inside the view shift around,
- the horizontal part of each leader line (the shoulder) goes slightly slanted.

Then each one has to be fixed by hand, view by view.

## One rule explains most of it

Revit draws two kinds of things in a view:

| Kind | Examples | When the scale changes |
|---|---|---|
| **Model things** | walls, detail lines, detail components, filled regions, the crop region | Their size **on paper** changes. At 1:100 a wall is half as long on paper as at 1:50. |
| **Annotation things** | text, tags, dimension text, symbols, grid bubbles, section heads, arrowheads | Their size **on paper** stays the same. 2.5 mm text is 2.5 mm at any scale. |

But Revit stores **where** every annotation sits as a **model point**: a text note's insertion point, a tag head, a leader elbow, the position of a dimension line. When the scale changes, those points move on paper with the model, while the text around them keeps its paper size. Most of the problems come from that mismatch.

In this note, **k** = new scale number ÷ old scale number. From 1:50 to 1:100, k = 2: model things become half as big on paper, so the same paper distance needs twice the model distance. In imperial it works the same way: 1/4" = 1'-0" is 48 and 1/8" = 1'-0" is 96, so k = 2 again.

## The issues one by one

### 1. The view moves on the sheet

**Why.** A view's box on the sheet (`Viewport.GetBoxOutline()`) is the outline of everything shown in it. When the scale changes, Revit keeps the box's **centre** where it was (*to test*: see test 1) and redraws the view around it.

- With the **crop region on**, the box is the crop region, plus the annotation crop margins if annotation crop is on. The crop grows or shrinks about its middle. The drawing's middle stays put, but its edges move, so a view lined up by its top-left corner with the next view is no longer lined up.
- With the **crop region off**, the box is the extents of *everything*, including annotations. Grid bubbles, section heads, notes and tags around the edges keep their paper size while the model shrinks or grows, so the extents change unevenly. The centre of the box stays put, but the drawing inside it slides sideways. That is the "jump".

**Can a tool fix it?** Yes, fully. Before the change, the tool notes where one model point lands on the sheet. After the change it asks Revit where that point is now and moves the view back by the difference. The model point is the **anchor**: the crop region's centre or one of its corners, or a point you click (a grid intersection, for example). Views that were aligned with each other stay aligned, at any scale.

**API.** `View.GetModelToProjectionTransforms()` and `Viewport.GetProjectionToSheetTransform()`, the same pair Move to View already uses, give the sheet position of any model point. `doc.Regenerate()` between the scale change and the second reading, then `ElementTransformUtils.MoveElement` on the viewport. For drafting views the transform is built by hand, as Move to View does, so that code should move into `sgtools/viewports.py` for both tools to share. Available in Revit 2024 to 2027.

**What Revit 2026 added.** Revit 2026 has **Saved Positions** with a **View Anchor** (View Origin, Center, Top Left, Top Right, Bottom Right, Bottom Left). For a view assigned to a saved position and anchored to a crop corner, "the sheet placement is automatically revised based on the view anchor if the crop boundary changes". It does not cover views without a saved position, or Revit 2024 and 2025, and it does nothing about the annotations inside the view. Whether it also re-anchors on a scale change is *to test* (test 7). A view with a saved position may need to be left for Revit to place.

### 2. Leader shoulders go slanted

**Why.** A leader has three points: the **end** (the arrow, on the model), the **elbow** (the bend) and the **anchor** (where it joins the text or tag). End and elbow are stored as model points. The anchor is worked out from the text box, which keeps its paper size. The anchor sits a fixed **paper** distance from the text's insertion point (for example half a line down from its top-left corner), which is a different **model** distance at each scale. After a scale change the elbow stays at its old model point, the anchor moves with the text, and the shoulder between them is no longer level: it tilts up or down by a fraction of a line height. That is the "slightly slanted" leader.

Autodesk's own support article says the same about tags: "When view scale is changed, annotation object is scaled accordingly. This may cause it to appear inside or outside the element."

**Can a tool fix it?** Yes. Keep the shoulder's **paper** shape: the elbow's distance from the text's insertion point is multiplied by k:

```
new elbow = head + (old elbow − head) × k
```

Here *head* is the text note's `Coord` or the tag's `TagHeadPosition`. The text keeps its paper size, so its anchor also sits k times further from the head in model units. The elbow then lands exactly level with the anchor again, and the shoulder comes out flat and the same length on paper as before. The arrow end is not touched, so it still points at the same thing. Straight leaders (no elbow) are skipped.

**API.**
- Text notes: `TextNote.GetLeaders()` gives `Leader` objects with `End`, `Elbow` (settable), `Anchor` (read-only) and `LeaderShape` (Straight, Kinked, Arc).
- Tags and keynotes (`IndependentTag`): `GetTaggedReferences()`, `HasLeaderElbow(ref)`, `GetLeaderElbow(ref)`, `SetLeaderElbow(ref, point)`, `MergeElbows` (when elbows are merged, setting one moves them all, so set it once). Per-reference methods since Revit 2022.
- Room, space and area tags (`SpatialElementTag`): `HasLeader`, `LeaderElbow`, `TagHeadPosition`. One forum post says setting these did nothing, with no error. *To test* (test 4).
- Spot elevations and spot coordinates (`SpotDimension`): `LeaderHasShoulder`, `LeaderShoulderPosition`. Setting it also moves the leader end and the text, so it needs care. *To test* (test 5).

### 3. Notes and tags crowd the drawing, or drift away from it

**Why.** Same rule. A note whose insertion point is 20 mm (paper) to the left of a wall is 10 mm from it at 1:100 and 40 mm at 1:25, while the text stays the same size. Going to a smaller scale, notes slide onto the drawing and onto each other. Going to a larger scale, they spread out.

**Can a tool fix it?** Partly. There is no layout that is right at every scale, so this is a choice, not a fix. Three behaviours make sense:

| Behaviour | What stays the same | Good for |
|---|---|---|
| **A. Stay with the model** (what Revit does) | Each note's model position. Columns of notes stay in a column. | Notes placed on the drawing itself |
| **B. Keep leader lengths** | Each note's paper distance from its arrow: `new head = end + (old head − end) × k` | Notes placed close to what they point at |
| **C. Keep the margin** | For notes **outside the crop region**, their paper distance from the nearest crop edge | Notes lined up in the margin beside the drawing |

C keeps a column of notes beside the drawing in a column, at the same distance from the drawing as before. A is the safe default. C is the most useful extra for "make it fit" work.

### 4. Annotations disappear at the edge

**Why.** The annotation crop margins are set **in paper units** (Size Crop dialog), so they keep their paper width. Notes in the margin move with the model (issue 3). And "an annotation crop region fully crops annotation elements when it touches any portion of the annotation element" (Autodesk help). Going to a larger scale, notes in the margin are pushed out past the annotation crop and vanish **without any warning**. Going to a smaller scale, they are pulled in over the drawing.

**Can a tool fix it?** Yes, with behaviour C above. In any case the tool can **count** the annotations that will touch the annotation crop after the change and warn before applying.

**API.** `View.CropBoxActive`, `View.CropBox`, `View.GetCropRegionShapeManager()` (crop shape and the four annotation crop offsets), and each annotation's `get_BoundingBox(view)` after `doc.Regenerate()`.

### 5. Tags without a leader move off their element

**Why.** A tag's head point sits at the centre of the tagged element, and the tag family's graphics are drawn around it at paper size. If the label is not centred in the family, the visible tag moves relative to the element when the scale changes. Autodesk documents this for multi-category tags on walls.

**Can a tool fix it?** Possibly. Compare the tag's bounding box before and after the change, and move the head so the tag's **visual centre** stays on the same model point. Phase 2, and *to test* (test 4).

### 6. Dimensions

**Why.** Dimension text keeps its paper size, but the dimension line's distance from the elements it measures is a model distance. Going to a smaller scale, stacked strings close up and texts collide. Text that was dragged by hand sits at a model point, so it drifts away from its dimension line or onto it.

**Can a tool fix it?**
- **Dragged text: yes.** Work out the text's offset from where Revit would put it, keep that offset on paper. `Dimension.TextPosition`, `Dimension.ResetTextPosition()`, and for strings `DimensionSegment.TextPosition`, `ResetTextPosition()` and `IsTextPositionAdjustable()`. Not every dimension supports `TextPosition` (spot dimensions, equality strings, ordinate style), so it has to be checked per dimension. Phase 3.
- **Distance of the line from the element: not reliably.** The tool would have to find the measured faces from each reference, which works for straight walls and grids but not in general. Leave it, and report it.

### 7. The view title

**Why.** `Viewport.LabelOffset` is measured from the **bottom-left corner of the view's box**, and `LabelLineLength` is a paper length. When the box changes size, the title follows the corner (*to test*: test 2), and the line under it stays the old length, so it ends up longer or shorter than the new view.

The viewport type parameter **Preserve Title Position** only keeps title overrides when the viewport is changed to another view, not on a scale change.

**Can a tool fix it?** Yes. Keep the title at the same paper offset from the view, and if the line used to match the view's width, make it match the new width. Both are settable (`LabelOffset`, `LabelLineLength`, Revit 2022 and later).

### 8. The view no longer fits, or covers its neighbour

**Why.** That is the point of changing the scale, but Revit only shows the result afterwards.

**Can a tool help?** Yes. Before applying, show the new size on paper (crop size ÷ new scale, plus margins), and whether it overlaps other views on the sheet (`GetBoxOutline()` of each) or runs past the title block. Later, the tool could suggest the largest standard scale that fits.

### 9. Other views change too

**Why.** A dependent view always has the same scale as its primary view and its other dependents: "Changes made in primary view would change in duplicate view and vice versa ... Cannot define a different scale than the primary view" (Autodesk support). Those views may be on **other sheets**, and each one jumps there too. A legend can be placed on many sheets, so a legend's scale change moves it on all of them.

**Can a tool fix it?** Yes, and this is a strong reason for the tool. It finds every affected view (`View.GetPrimaryViewId()`, `View.GetDependentViewIds()`, and for legends every viewport showing the view), lists them in the window ("This also changes Level 1 - Part B on A-102"), and keeps **each** of them in place on its own sheet.

### 10. A view template locks the scale

**Why.** If the view's template controls View Scale, the scale can't be changed in the view.

**Tool.** Check first and say which template locks it, the same way the other tools refuse with a clear message. The template itself is not changed: that would change every view that uses it.

### 11. Changes that are meant to happen

Line weights (set per scale in Line Weights), line patterns, drafting fill patterns and the size of symbols all follow the scale by design. The tool leaves them alone. Grid bubbles getting closer together at a smaller scale is the same: the bubbles keep their size and the grid spacing shrinks. No tool can fix that without moving the grids, so the tool doesn't try.

## Can a tool do it?

Yes. Everything above is reachable through the API in Revit 2024 to 2027, and it fits the way the other SG Tools work: read everything first, then make all the changes in **one transaction**, so the whole scale change is one undo step, and any refusal by Revit undoes all of it.

| Issue | Fix in the tool | Phase |
|---|---|---|
| 1. View moves on the sheet | Anchor point kept in place | 1 |
| 2. Slanted shoulders (text notes, tags, keynotes) | Elbow moved to keep the paper shape | 1 |
| 9. Dependent views and legends | Found, listed, each kept in place | 1 |
| 10. Template locks the scale | Checked, clear message | 1 |
| 8. Does it fit / overlap | New size and overlaps shown before applying | 1 |
| 4. Notes vanish at the annotation crop | Warning count; behaviour C | 2 |
| 3. Notes crowd or drift | Behaviours B and C as options | 2 |
| 7. View title and its line | Offset and line length kept | 2 |
| 2. Room tags, spot elevations | After tests 4 and 5 | 2 |
| 5. Leaderless tags off their element | Visual centre kept, after test 4 | 2 |
| 6. Dragged dimension text | Paper offset kept | 3 |
| 6. Dimension line distance | Report only | — |

## Proposed tool: Change Scale

**Ribbon:** SG Tools tab, Sheets panel, next to Move to View.

**How it would be used**

1. Open a sheet, click **Change Scale**, and click a view (or select several views first).
2. A window shows the view, its current scale, and a list of scales. Pick the new scale.
3. Choose what stays put: **Centre**, **Top left**, … of the crop region, or **A point I click**. The window remembers your last choice, like Auto Number Views.
4. Before you apply, the window shows the new size on paper, whether it overlaps another view or the title block, and which other views and sheets change too.
5. Press Enter. A teal banner says what changed. Ctrl+Z undoes all of it.

**Inside, in order**

1. Check: a sheet is open, the view's scale isn't locked by a template, the view type is supported.
2. Collect the views that will change: the picked view, plus its primary and dependents, or every placement of a legend.
3. For each one, note the sheet position of its anchor point.
4. Note every leader in those views: text notes, tags and keynotes, with head, elbow and shape.
5. One transaction: set `View.Scale`, `doc.Regenerate()`, move each elbow to keep its paper shape, move each view so its anchor is back where it was.
6. Banner, or a clear message if Revit refused, with nothing changed.

**Shared code.** The sheet-to-model conversion now in Move to View, `get_sheet_to_model`, moves into `sgtools/viewports.py`, because Change Scale needs the same conversion the other way round.

## Tests to run in Revit before writing the tool

I can't run Revit from here, so these questions are open. A short probe script can answer all of them **inside a transaction that is rolled back**, like the research for Move to View, so the model is left as it was. It would print before and after values for each case. Run it in Revit 2024 and 2027.

1. **What stays fixed on the sheet?** `GetBoxCenter()` and the sheet position of the crop centre and corners, before and after a scale change, for: crop on with annotation crop on, crop on with annotation crop off, crop off, a drafting view.
2. **The view title.** `LabelOffset`, `LabelLineLength` and `GetLabelOutline()` before and after.
3. **Text note leaders.** `Coord`, and for each leader `Anchor`, `Elbow` and `End`, before and after. Expected: elbow and end unchanged, anchor moved. Then set the corrected elbow and check that `Anchor.Y == Elbow.Y` in view coordinates.
4. **Tags.** The same for an `IndependentTag` (single and multi-leader, merged elbows) and for a room tag. Does setting `LeaderElbow` on a room tag work? Also a leaderless tag's bounding box centre before and after.
5. **Spot elevation.** What `LeaderShoulderPosition` moves when it is set.
6. **Dependent views and templates.** Does setting `View.Scale` on a dependent view change the primary through the API? What error comes when a template controls the scale?
7. **Revit 2027 only: Saved Positions.** With a view assigned to a saved position and anchored Top Left: does Revit itself keep the corner in place on a scale change? Can the tool move such a view, or does that break the assignment?

## Decisions for you

1. **Default anchor:** the crop region's centre (closest to what Revit does now), or its top-left corner (better for lining views up)?
2. **Phase 1 scope:** the view's position, leader shoulders, dependent views, template check and fit preview, with notes in the margin (C) and the view title left for phase 2. Or do you want C in the first version, since notes vanishing at the annotation crop is the most invisible of the problems?
3. **Scale list:** the standard scales in the project's units (as Revit's own list shows them), plus a **Custom** box?
4. **Next step:** write the probe script for the tests above as the first file, then the outline.

## Sources

- Autodesk help, [Modify a View on a Sheet](https://help.autodesk.com/view/RVT/2027/CHT/?guid=GUID-845EF7F7-C374-40F3-A02D-072338F8819B)
- Autodesk support, [Changing the view scale affects both the original view and the sheet view settings](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Changing-the-view-scale-affects-both-the-original-view-and-the-sheet-view-settings-in-Revit.html) (dependent views share one scale)
- Autodesk help, [About Dependent Views](https://help.autodesk.com/cloudhelp/2023/ENU/Revit-DocumentPresent/files/GUID-EF8CCDA0-9946-49FA-B7AB-2B94470525D2.htm)
- Autodesk support, [Multi-Category Tag changes position on the wall when view scale is changed](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Multi-Category-Tag-changes-position-on-the-wall-when-view-scale-is-changed-in-Revit.html)
- Autodesk help, [About the Crop Region](https://help.autodesk.com/view/RVT/2027/JPN/?guid=GUID-87B694BA-048C-4190-BA4B-68C136E163E8) (annotation crop hides any annotation it touches)
- Autodesk help, [Resize Crop Regions Explicitly](https://help.autodesk.com/view/RVT/2023/ENU/?guid=GUID-1B290480-EBE4-441D-8CB4-1746F2B7336A) (crop size and annotation crop offsets in paper units)
- Autodesk help, [View to Sheet Positioning & Automated Placement](https://help.autodesk.com/view/RVT/2027/PLK/?guid=GUID-D8D3BAF0-587E-4D08-885C-FFC3504F056D) (Saved Positions and View Anchor, Revit 2026+)
- Autodesk help, [Viewport Type Properties](https://help.autodesk.com/view/RVT/2027/PLK/?guid=GUID-C14857FF-4907-4AF3-B111-1D926F7B166E) (Preserve Title Position)
- Revit API: [Viewport class](https://help.autodesk.com/view/RVT/2026/ENU/?guid=5991dc40-234a-4835-cc06-07524d2e61a4), [ViewAnchor enumeration](https://help.autodesk.com/view/RVT/2027/ENU/?guid=8620fc3d-ce84-40d0-dc89-c8c042acbb81), [Leader class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/66228564-d8b8-fc81-454c-e175528f7188.htm), [Leader.Anchor](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/2e8ccfe1-6336-5ad2-0a56-01fea76e4572.htm), [IndependentTag.SetLeaderElbow](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/dd5a7d21-cb13-d3d7-6dd6-8e8e427e4873.htm), [IndependentTag.MergeElbows](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/5c5ad800-7512-be12-dc1a-ebcda5513622.htm), [SpatialElementTag.LeaderElbow](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/8c75fb6c-8b26-077b-125e-b4e2bce3d230.htm), [SpotDimension.LeaderShoulderPosition](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/cb42a9d3-8a01-433c-46fb-2e390218f67a.htm), [Dimension.ResetTextPosition](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/2e4a13c9-1fc0-c1a4-6d85-1dcbc65b3e22.htm), [Dimension.TextPosition](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/2a3b8401-48c9-8425-1f98-b142babdf0a2.htm), [DimensionSegment.IsTextPositionAdjustable](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/9f316c9b-ebb4-a3d3-781d-3cf0726b352e.htm)
- Forum reports: [SpatialElementTag leader position not changing](https://forums.autodesk.com/t5/revit-api-forum/spatialelementtag-leader-position/m-p/10271430), [room tag leader arrow skewed](https://forums.autodesk.com/t5/revit-architecture-forum/room-tag-leader-arrow-skewed-in-section-view/td-p/9220491)
