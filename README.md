# SG Tools (pyRevit)

A pyRevit extension of Revit tools for architectural and structural modelling. I'm building it to learn the Revit API, one small tool at a time.

Each tool is also being rebuilt in C#, one at a time, in [sg-csharp-tools](https://github.com/sonusgeorge/sg-csharp-tools).

## Tools

### View Number + Title

**Ribbon:** SG Tools tab, Sheets panel

**The problem.** Revit won't let two views on a sheet share a Detail Number. To put the views on a sheet in order you have to park one view on a throwaway number, renumber the next, and come back to the first. On a sheet with six or eight views that turns into a long chain of temporary numbers.

**What the tool does.** Pick a view on the sheet and type its new number. If another view already has that number, the two swap, and the tool handles the temporary number itself. The same box also changes the view's Title on Sheet.

![Picking two views on a sheet, swapping their numbers and changing their titles](docs/view-number-title/demo.gif)

<img src="docs/view-number-title/box.png" alt="The View Number + Title box, showing a notice that number 3 is used by East and the two views will swap" width="400">

**How to use it**

1. Open a sheet and click **View Number + Title**.
2. Click a view on the sheet.
3. Type the new number, the new title, or both. A notice tells you before you apply if the number belongs to another view and the two will swap.
4. Press Enter to apply. The tool goes straight back to waiting for the next view.
5. Press Esc when you're done.

Each change is one undo step, so Ctrl+Z takes back one view at a time.

**Good to know**

- Legends have no Detail Number, so for a legend the number field is greyed out and only the title can be changed.
- Leaving Title on Sheet empty shows the view's own name on the sheet.
- Revit treats `1` and `01`, and `a1` and `A1`, as different numbers, so the tool does too.

**Tested in:** Revit 2027, in full. Also run in Revit 2024, where it works, though without the full round of tests. Written to be compatible with Revit 2025 and 2026, but not yet run in them.

**What building it taught**

- The thing you click on a sheet is a `Viewport`, a separate element that places a view on a sheet. It is not the view itself.
- Revit has two parameters both shown as "Detail Number". Only `VIEWPORT_DETAIL_NUMBER` can be changed; its twin `VIEWER_DETAIL_NUMBER` is read-only. Code has to use the internal name, because the visible name doesn't say which one you get.
- Code can only change a Revit model inside a transaction, and each transaction is one entry in the Undo list. Keeping related changes in one transaction also means a failed change undoes the others.
- When Revit rejects a value it doesn't raise an error. It returns `False` and may show its own pop-up, so the code has to check the value first.
- A selection filter decides what the user is allowed to click, which also protects the rest of the code from elements it can't handle.
- A window is described in XAML, a layout file with no logic, and the Python class behind it supplies the behaviour. The shared colours and styles live in one file so every tool looks the same.
- The Python class behind the window inherits from pyRevit's `WPFWindow`, which already knows how to load and show a XAML file. Names given with `x:Name` become attributes in Python, and events such as `Click` and `TextChanged` call Python methods by name, so a typo on either side stops the window from opening.
- Setting a colour isn't enough to change how a button looks. Windows' own button template paints its own light blue on hover and ignores the colour you set, so the shared styles replace the template with a rounded border that takes its colours from the button.
- Order matters when a window opens. The shared styles have to be loaded before the layout that uses them, and filling the number field already fires its `TextChanged` event, so everything that event needs has to be stored first.
- Rebuilding the tool on a separate git branch kept the working version on `main` while the new one grew, one tested commit at a time.

### Auto Number Views

**Ribbon:** SG Tools tab, Sheets panel

**The problem.** Once views have been placed and moved around a sheet, their Detail Numbers rarely follow the layout. Putting them back in reading order by hand means renumbering every view, one at a time, with temporary numbers in between.

**What the tool does.** One click numbers every view on the open sheet 1, 2, 3… by where it sits. You choose the reading order: columns first or rows first.

<img src="docs/auto-number-views/box.png" alt="The Auto Number Views box, with a Columns first and a Rows first button, each showing the order as a small grid of numbers" width="400">

**How to use it**

1. Open a sheet and click **Auto Number Views**.
2. Click **Columns first** (each column top to bottom, columns left to right) or **Rows first** (each row left to right, rows top to bottom).
3. A teal banner at the top of the drawing area says how many views were numbered, then closes by itself.

All the changes are one undo step.

**Good to know**

- Legends and schedules are skipped. They have no Detail Number.
- Numbering always starts at 1.
- The box remembers your last choice and highlights it, so Enter repeats it.
- If the views are already in order, nothing is changed and nothing is added to the Undo list.
- A view joins a column when its centre falls within the width of the first view in that column (for rows, within its height). On an uneven layout the grouping can differ from what you'd expect, so check the result.

**Tested in:** Revit 2024 and Revit 2027, in full. Written to be compatible with Revit 2025 and 2026, but not yet run in them.

**What building it taught**

- A viewport reports its box on the sheet through `GetBoxCenter()` and `GetBoxOutline()`. The values are sheet coordinates in feet, with y pointing up, so "top to bottom" means sorting from the highest y to the lowest. The box doesn't include the view's title.
- `GetAllViewports()` doesn't return schedules, because a schedule on a sheet is a different element. Legends do come back, but with an empty Detail Number, so keeping only views that have a number skips both.
- Renumbering every view at once takes two passes: first every view gets a temporary number, then each gets its new one. In one pass, two views would share a number for a moment and Revit would refuse.
- Code that two tools need goes in the extension's `lib` folder. Reading a Detail Number and setting it safely moved out of View Number + Title into `sgtools/viewports.py`, and both tools now import it.
- pyRevit can remember a setting between runs with `script.get_config()`, `set_option()` and `script.save_config()`.
- Checking before changing anything means a run that has nothing to do doesn't leave an empty step in the Undo list.
- In `try` / `except` / `else`, the `else` part runs only if nothing went wrong, which makes it the place for the success message.
- Updating to pyRevit 7 changed how buttons are read. Its new loader ignores a plain docstring, so the tooltip is now written as `__doc__ = """..."""`. With that change, View Number + Title shows its tooltip text and video together.

### Move to View

**Ribbon:** SG Tools tab, Sheets panel

**The problem.** While annotating a sheet, it's easy to draw a text note or a detail line on the sheet itself instead of inside the view. It looks right until the view is moved: then the annotation stays behind. Fixing it by hand means cutting it, activating the view, pasting it aligned and checking the position, and a line drawn at paper size has to be redrawn at the view's scale.

**What the tool does.** It moves text notes and detail lines from the sheet into the view you click, in the same place on the paper and at the same printed size. From then on they move with the view.

**How to use it**

1. Open the sheet and select the annotations. Or click **Move to View** first, select them, and click **Finish**.
2. Click the view to move them into.
3. A teal banner at the top of the drawing area says how many were moved, then closes by itself.

All the changes are one undo step.

**Good to know**

- Only text notes and detail lines (including arcs, circles and splines) drawn on the sheet itself can be picked. Dimensions, tags and revision clouds aren't moved.
- It works with plan, section, elevation, detail and drafting views, also when the viewport is rotated on the sheet. Legends, 3D views and views with a split crop region are refused with a message.
- You always click the target view yourself. Viewports can overlap, so the tool doesn't guess.
- If an annotation lies outside the view's box on the sheet, the tool asks before moving it, because inside the view the crop region may hide it.
- Text notes keep their type, formatting and leaders, and lines keep their line style. A 10 mm line on the sheet becomes a 1000 mm line in a 1:100 view, so it still prints 10 mm long.

**Tested in:** Revit 2024 and Revit 2027, in full. Written to be compatible with Revit 2025 and 2026, but not yet run in them.

**What building it taught**

- Every annotation knows which view it belongs to through `OwnerViewId`. An annotation drawn on the sheet by mistake has the sheet as its owner, and that one check decides what the tool may pick.
- Revit converts between a view and the sheet in two steps: `GetModelToProjectionTransforms()` goes from the model to "paper inside the view" and holds the scale, and the viewport's `GetProjectionToSheetTransform()` places that paper on the sheet, including any rotation. Joining them with `Multiply` and turning the result round with `Inverse` gives one sheet-to-model conversion.
- Drafting views and legends have neither conversion, so for drafting views the tool builds it by hand: the scale, plus the fact that the middle of the viewport's box on the sheet shows the middle of the view's drawing (`view.Outline`).
- Copying can move and turn things but not scale them. Text notes can still be copied, because text keeps its printed size, but their leaders then come out 100 times too short and are set again point by point. Detail lines are drawn again at the new size.
- `CopyElements` accepts a sheet as the view to copy from, even though the documentation doesn't list it. Trying it was the only way to find out.
- A plan of an upper level converts sheet points to height 0. Revit lifts a new detail line onto the level by itself, but a moved note has to be put on the view's plane by the code.
- In a viewport that is rotated on the sheet, a copied note comes in turned as well, so the tool turns it back with `AngleOnPlaneTo` and `RotateElement`.
- During research, real changes can be tried inside a transaction that is rolled back afterwards, so the model is left exactly as it was.
- The shared teal banner gained `show_for(seconds)`, which closes it with a WPF `DispatcherTimer`. Auto Number Views now uses it too, in place of Revit's notification balloon, so the pyRevit and C# tools end the same way.

### PT Tendons

**Ribbon:** SG Tools tab, Structure panel

**The problem.** A post-tensioning drawing shows each tendon as a line in plan, with its chair and CGS heights written as text along it. Modelling those tendons in Revit by hand means drawing every tendon in 3D, one height at a time, and doing it again whenever the drawing changes.

**What the tool does.** It reads the tendon lines, support lines and height texts of the linked PT drawing and turns each tendon line you pick into a bundle of 3D tendons: side by side along the span, spread apart near the anchors, at the heights written on the drawing. Anchor families can be placed at each end. Each bundle keeps its settings, so it can be edited and rebuilt later.

**How to use it**

1. Link the PT drawing (Insert > Link CAD). Save a DXF of it next to the linked file, or link the DXF itself.
2. Click **PT Tendons** and choose **Click tendon lines** or **Drag a box**.
3. The first time, choose the layers, the level and the heights.
4. Click tendon lines one at a time: each turns teal (click it again to unpick it). Press Esc when done. Or drag a box across them.
5. Check the window: number of tendons, spread, transition, end types, anchor families and heights. Click **OK**.
6. Pick more lines, or press Esc to stop.
7. To change bundles later, choose **Edit bundles**.

Each OK is one undo step.

**Good to know**

- Revit can't read the text in a linked DWG, so the heights are read from the DXF.
- Tendon lines may be straight or curved (arcs, and polylines with arcs).
- A height or CGS text with a leader counts where its arrow points.
- Each family has its own CGS layer; families may share one.
- Heights in feet and fractional inches (4 3/8") are understood.
- A drawing linked in feet shows its size before anything is made. Feet-and-inch drawings are usually drawn in inches, and a DXF that doesn't say its units can be linked as feet by mistake, 12 times too big. If the size is too big, link the drawing again with Import units: Inches.
- A missing height is never guessed: it shows as a pink cell in the heights table for you to fill in. An amber cell is a point where the drawing's heights disagree: pick one of them below the table.
- Click a point in the heights table to see it in the plan, ringed in orange, with the texts its height comes from. **Look around**, under the table, lets you zoom and pan the plan while the table waits.
- Shift+click the button to choose the layers, level and heights again.

**Tested in:** Revit 2027. Not yet run in Revit 2024, 2025 or 2026.

**How it is built**

- Revit can't read text inside a linked DWG, so `sgtools/dxf.py` reads the DXF file itself: lines, polylines, arcs, texts and leaders, with their layers. It is plain Python, so it runs in pyRevit and can be tested outside Revit.
- `sgtools/tendons.py` works out each tendon's 3D points from the drawing, also in plain Python with no Revit.
- Each bundle is one Generic Model `DirectShape` holding all its tendons. Its settings are saved on it as JSON in Revit's extensible storage, so the tool can open a bundle again and rebuild it without the drawing.
- Each tendon is a tube of flat faces (Revit's Hidden Line style failed to draw smooth swept tendons). The tube gets a ring of points at every known height, wherever the curve bends, and at least every 500 mm. Without that last rule, a long tendon with a gentle drape came out flat.

## Install

1. Install [pyRevit](https://github.com/pyrevitlabs/pyRevit).
2. Download or clone this repository.
3. In Revit, open the pyRevit tab, then Settings, and add the downloaded folder under Custom Extension Directories.
4. Save the settings and reload pyRevit. The **SG Tools** tab appears on the ribbon.

## How these tools are made

I plan each tool and decide how it should behave, and an AI assistant (Claude) helps with the code: it explains each piece, and I type it in myself, one small piece at a time, testing in Revit as I go. I don't move on until I can explain what every part does. The first version of View Number + Title was written by the assistant; I then rebuilt it from scratch this way, because I learned far more by building it myself. Auto Number Views was built this way from the start. From Move to View on, the assistant writes the code files itself, one file at a time, and explains each piece in plain language before the next; I ask about anything unclear and run every test in Revit. Each tool goes through the same steps: plan, research, outline, code, explain, polish, stress-test, ship. The steps are adapted from Erik Frits's PROCESS framework for pyRevit tools.
