# Millwork panel

**Ribbon:** SG Tools tab, Millwork panel

The start of a tool that makes custom millwork families. This first phase has one button, **Base Cabinet**, which makes a base cabinet of a fixed size: no parameters yet, no doors or shelves, just the solid shape.

**Status:** tested in Revit 2027: the button makes, loads and places the cabinet, its sizes are right, and it fits the template's reference planes. Not yet run in Revit 2024. Written to be compatible with 2024 to 2026.

## What the Base Cabinet button does

1. A window asks for five sizes, all in mm: Width (600), Height (870), Depth (560), Toe kick height (100) and Toe kick setback (50). The numbers in brackets are the starting values.
2. When you click **Create**, the sizes are checked. If one is wrong, a red message says which and why, and the window stays open.
3. A new family is made from Revit's **Metric Casework** template.
4. Two solid extrusions are drawn in it: the **carcass** (the box), sitting on top of the **toe kick**, a lower block set back from the front.
5. The family is saved as `Base Cabinet W600 H870 D560.rfa` (with your sizes) in your millwork folder. You pick that folder the first time; after that it is remembered.
6. The family is loaded into the open project. If a family with that name is already loaded, it is replaced.
7. You click in the plan to place cabinets, as many as you like, and press Esc to finish.

### The shape, and where its origin is

Seen from the side:

```
  back                                      front
   +----------------------------------------+
   |                                        |
   |                carcass                 |
   |                                        |
   +--------------------------------+-------+
   |            toe kick            |
   o--------------------------------+
                                    |<----->|  toe kick setback (50)
   |<-------------- depth (560) ----------->|

   o = the origin, at floor level
```

The height (870) runs from the floor to the top of the carcass. The toe kick height (100) runs from the floor to the underside of the carcass.

Seen from above, in the family's Ref. Level plan:

```
                     width (600)
   |<-------------------------------------->|
   +-------------------o--------------------+   back
   |                                        |
   |                                        |   depth (560)
   |                                        |
   +----------------------------------------+   front
```

The origin, the point the cabinet hangs on while you place it, is **the middle of the back edge, at floor level**. So you can click on the face of a wall and the cabinet's back sits on that point. The front faces down the screen in plan, which is the side the family's Front view looks at.

## What each file does

| File | What it does |
| --- | --- |
| `Base Cabinet.pushbutton/script.py` | The button itself. It holds the window's behaviour (fill in the starting sizes, check them on Create, show the red message) and runs the steps in order: ask for the sizes, find the save folder and the template, make the family, load it, place it. It does no maths, and it leaves every change to a model to `millworkrevit.py`. |
| `Base Cabinet.pushbutton/BaseCabinetWindow.xaml` | The layout of the window: the five boxes with their names and "mm", the red message area, and the Cancel and Create buttons. Layout only, no logic. It uses the shared SG Tools look from `lib/sgtools/styles.xaml`. |
| `Base Cabinet.pushbutton/icon.png`, `icon.dark.png` | The button picture, for Revit's light and dark themes. |
| `lib/sgtools/cabinet.py` | **The cabinet maths**, kept apart so it can be moved to C# later. It holds the five sizes and their starting values, reads and checks what was typed, works out the family name, works out where the two blocks go, and turns mm into feet (Revit's own unit inside). It is plain Python: its only Revit call is the unit conversion (`UnitUtils.ConvertToInternalUnits` with `UnitTypeId.Millimeters`). Outside Revit it divides by 304.8 instead, so it can be tested on its own. |
| `lib/sgtools/millworkrevit.py` | **The Revit side.** It finds the Metric Casework template, makes the new family, sets its Width, Depth and Height, finds the point the family is placed by, draws each block as a solid extrusion from there, saves and closes the family, loads it into the project (replacing one of the same name), and starts the placing. Each change to a model is wrapped in its own Transaction. |

The button also reuses two shared files that were already there and are unchanged: `lib/sgtools/styles.xaml` (the SG Tools look) and `lib/sgtools/banner.py` (the teal banner at the top of the drawing area).

### Where things are remembered

pyRevit keeps two settings for this button in its own settings file:

- `family_folder`: the folder the families are saved in. **Shift+click** the button to pick a different one (the picker opens after you click Create).
- `casework_template`: only used if the template was not found in Revit's template folder and you picked it by hand.

### Which Revit API calls are used

Each was checked against Autodesk's official Revit API documentation (the API reference and the developer guide):

- `Application.FamilyTemplatePath` and `Application.NewFamilyDocument(template)` to start the family.
- `Plane.CreateByNormalAndOrigin`, `SketchPlane.Create(doc, plane)`, `Line.CreateBound`, `CurveArray`, `CurveArrArray` and `FamilyItemFactory.NewExtrusion(True, profile, sketchPlane, end)` to draw each block. `Extrusion.StartOffset` lifts the carcass onto the toe kick.
- `FamilyManager.Parameter(name)` and `FamilyManager.Set` to give the template's own Width, Depth and Height the cabinet's sizes, so schedules are right and the reference planes move to fit. `ReferencePlane.BubbleEnd` tells where the `Center (Left/Right)` and `Back` planes are. They cross at the point the family is placed by, which is 44.7 mm from the family's zero point in this template.
- `Document.SaveAs(path, SaveAsOptions)` with `OverwriteExistingFile = True`, then `Document.Close(False)`.
- `Document.LoadFamily(path, IFamilyLoadOptions, out Family)` inside a Transaction, with `IFamilyLoadOptions` answering "replace it" when the family is already loaded. Then `Family.GetFamilySymbolIds()` and `FamilySymbol.Activate()`.
- `UIDocument.PromptForFamilyInstancePlacement(symbol)`, called outside any Transaction, because Revit opens its own.
- `UnitUtils.ConvertToInternalUnits(value, UnitTypeId.Millimeters)` for mm to feet.

## Test checklist

Before you start: get the `millwork-phase-1` branch, then in Revit click **pyRevit tab > Reload** (a new panel and new `lib` files need a reload). Use a test project, not a live one. Make an empty test folder, for example `C:\Temp\Millwork`.

### A. The button

1. **Look at the SG Tools tab.**
   You should see a new **Millwork** panel with one button, **Base Cabinet**, showing a cabinet with two doors on a teal toe kick. The panel should be on the left, before Sheets, because pyRevit puts panels in name order.
2. **Hover over the button.**
   You should see the tooltip: what it does, how to use it, and "Version 0.1".

### B. The window

3. **Open a floor plan (for example Level 1) and click Base Cabinet.**
   You should see the white SG Tools window titled "Base cabinet" with five boxes: 600, 870, 560, 100 and 50, each followed by "mm". The cursor is in Width with 600 selected.
4. **Click Cancel. Then open it again and press Esc. Then open it again and click the × at the top.**
   Each time the window should close and nothing else should happen: no folder picker, and nothing new in the Undo list.
5. **Open it again and try these wrong values one at a time, clicking Create after each.** Put the value back to the starting one before the next try.
   Each time the window should stay open, a red message should show under the boxes, and the cursor should jump to the wrong box with its text selected:
   - Width `abc`: "Width must be a number in mm, for example 600."
   - Height `0`: "Height must be a positive number, more than 0 mm."
   - Depth `-10`: "Depth must be a positive number, more than 0 mm."
   - Width `0.5`: "Width must be at least 1 mm. Revit cannot draw anything thinner."
   - Toe kick height `900`: "Toe kick height must be at least 1 mm less than the height (870 mm)."
   - Toe kick setback `600`: "Toe kick setback must be at least 1 mm less than the depth (560 mm)."
6. **While a red message shows, type in any box.**
   You should see the red message disappear.

### C. The first cabinet

7. **Put all the starting sizes back, but type Width as `600mm`. Click Create.**
   The "mm" should be accepted (it is read as 600). You should see a folder picker titled "Pick the folder to save millwork families in". Pick your test folder.
   - If instead you see "The Metric Casework template was not found", read the folder it names, click OK, and pick `Metric Casework.rft` in the file picker. It is usually in `C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\`. Note what the message said: it tells us where your Revit looks for templates.
8. **Wait a moment.**
   You should see a teal banner at the top of the drawing area: "Click to place Base Cabinet W600 H870 D560", with "Esc to finish". Moving the mouse over the plan should show a 600 x 560 rectangle, with the cursor at the middle of one of its long sides (the back).
9. **Click two or three times to place cabinets. Press the spacebar once before one click to turn it.**
   You should see a cabinet at each click. The spacebar should turn the next one by 90 degrees.
10. **Press Esc** (twice if one press does not end it).
    You should see the placing end, and a teal banner saying "Base Cabinet W600 H870 D560 is loaded", with "Saved in" and your folder under it. It closes by itself after 4 seconds.

### D. Check the result

11. **Open your test folder in File Explorer.**
    You should see `Base Cabinet W600 H870 D560.rfa`.
12. **In the Project Browser, open Families > Casework.**
    You should see `Base Cabinet W600 H870 D560`, with one type under it. The type has the same name as the family.
13. **Click one placed cabinet.**
    The ribbon should show **Modify | Casework**.
14. **Open a 3D view and look at a cabinet from the front and from the side.**
    You should see a box with a recess along the bottom of the front only: the toe kick. The back and sides go straight down to the floor.
15. **Measure it** (Measure tool, or dimensions in a section through the cabinet).
    You should see: width 600, depth 560, total height 870 from the floor, toe kick 100 high, and the front of the toe kick 50 behind the front of the cabinet.
16. **In plan, check which way the recess faces.**
    For a cabinet placed without turning, the front (the side with the recess) should face down the screen, and the point you clicked should be the middle of the back edge.
17. **Open the Undo list** (the small arrow beside Undo).
    You should see "Load Base Cabinet W600 H870 D560" below the placements.

### E. Inside the family

18. **Select a cabinet and click Edit Family.**
    In the Ref. Level plan you should see the outline of the two blocks. Select each block: both should be Solid extrusions. Open a Left or Right elevation: you should see the toe kick recess at the front. The template's own reference planes should fit the cabinet: Left, Right, Front and Back on its sides, and Center (Left/Right) through the middle. In Family Types, Width, Depth and Height should be the cabinet's sizes.
19. **Close the family editor without saving.**

### F. Running it again

20. **Run the button again with the starting sizes and click Create.**
    You should **not** be asked for the folder again. Revit should **not** ask whether to overwrite the family: it is replaced quietly, and the cabinets already placed stay where they are. In File Explorer the file's "Date modified" should change. Revit may also leave a backup copy such as `Base Cabinet W600 H870 D560.0001.rfa` beside it; that is Revit's normal backup and can be deleted.
21. **Run it with Width 900, Height 720, Depth 580, Toe kick height 150, Toe kick setback 75.**
    You should see a second family, `Base Cabinet W900 H720 D580`, next to the first one, in the folder and in the Project Browser. Measure it: toe kick 150 high, front of the toe kick 75 behind the front.
22. **Run it with Width `600.44`.**
    The family should be called `Base Cabinet W600.4 H870 D560` (sizes are rounded to 0.1 mm).
23. **Shift+click the button, keep the sizes, click Create.**
    You should see the folder picker again. Pick a different folder: the family should be saved there, and next time that folder is used. If you click Cancel in the picker instead, the tool should stop without making anything.

### G. Places it should refuse

24. **Open a sheet, run the button and click Create.**
    The family should be made and loaded, then a message should show: "The family is loaded, but it can't be placed in this view." This step has not been confirmed yet.
25. **Open any family in the family editor and run the button.**
    You should see "Open a project first, then run this tool." and nothing else.

## If it fails, what to check first

- **The button is missing, or pyRevit says "No module named cabinet" (or millworkrevit).** Reload pyRevit. New panels and new `lib` files only appear after a reload.
- **The window does not open, and the error mentions XAML, a name or a resource.** The names in `BaseCabinetWindow.xaml` (such as `width_tb`) and the method names (such as `create_clicked`) must match `script.py` exactly. Copy the whole error text.
- **"The Metric Casework template was not found".** Check Revit's template folder: File tab > Options > File Locations > Default path for family template files. The tool looks in that folder, in the folders inside it, and in the `English` folder beside it.
- **"The family could not be made".** Click "Show details" and copy Revit's message. The usual causes: the folder can't be written to, or a family of that name is open in Revit. If the message mentions an extrusion or a sketch, the problem is in drawing the blocks: note the sizes you typed.
- **"The family was saved, but Revit could not load it".** Open the saved `.rfa` by hand to see whether the family itself is fine, and copy the details.
- **The cabinet looks wrong** (floating, upside down, the recess at the back, the toe kick sticking out). Open it with Edit Family and note which block is wrong and where. The positions all come from `solids()` in `lib/sgtools/cabinet.py`.

For any error, the most useful thing to bring back is the full text of the pyRevit error window or the "Show details" text, plus the step number above.
