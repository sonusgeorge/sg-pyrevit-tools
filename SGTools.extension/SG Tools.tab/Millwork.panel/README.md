# Millwork panel

**Ribbon:** SG Tools tab, Millwork panel

The start of a set of tools for custom millwork families. It has one button, **Base Cabinet**, which makes a base cabinet from separate panels. The sizes can be changed later in Revit, and the panels follow.

**Status:** version 0.2, tested in Revit 2024 and 2027. Written to be compatible with 2025 and 2026.

**Planned next:** shelves, then doors, then a cut list.

## What the Base Cabinet button does

1. A window asks for six sizes: Width (600), Height (870), Depth (560), Toe kick height (100), Toe kick setback (50) and Panel thickness (3/4"). The values in brackets are the starting ones. A plain number is mm. A `"` or `'` mark or a fraction means inches. The size it understood is shown beside each box, in mm.
2. When you click **Create**, the sizes are checked. If one is wrong, or the panels would not fit, a red message says which and why, and the window stays open.
3. If the project has no **Base Cabinet** family yet, it is made from Revit's **Metric Casework** template, saved as `Base Cabinet.rfa` in your millwork folder, and loaded. You pick that folder the first time. After that it is remembered.
4. Your size becomes a type of that family, such as `W600 H870 D560`.
5. You click in the plan to place cabinets, as many as you like, and press Esc to finish.

It asks before it replaces a family file that is already in the folder, replaces a "Base Cabinet" family that it did not make, or changes a type that has other sizes.

**Shift+click** makes the family file again, in a folder you pick.

## How the cabinet is built

With the starting sizes, in mm:

| Panel | Pieces | Size | Where |
| --- | --- | --- | --- |
| Side | 2 | 770 x 553.65 x 19.05 | on the toe kick, left and right |
| Bottom | 1 | 561.9 x 553.65 x 19.05 | between the sides |
| Top rail | 2 | 561.9 x 101.6 x 19.05 | flat, between the sides, at the front and the back |
| Back | 1 | 770 x 600 x 6.35 | behind the sides, covering them |
| Toe kick front and back | 2 | 600 x 100 x 19.05 | full width. The front one is set back |
| Toe kick end | 2 | 471.9 x 100 x 19.05 | between the toe kick front and back |

Seen from the side:

```
   back                                     front
   +-+--------+----------------------+--------+
   | |  rail  |                      |  rail  |
   | +--------+                      +--------+
   | |                                        |
   | |                 side                   |
   | |                                        |
   | +----------------------------------------+
   | |                bottom                  |
   +-+----------------------------------------+
   |  |                             |  |
   |  |        toe kick end         |  |<----->|  setback
   o--+-----------------------------+--+
```

`o` is the point you place it by: the middle of the back edge, at floor level.

- Depth includes the back panel. Doors, when they come, will stand in front of it.
- The panels meet in plain butt joints. There are no grooves, edge banding or hardware.
- The back (1/4") and the width of the top rails (4") are not in the window. Change them in Edit Type.

## Changing a size later

Select a cabinet and click **Edit Type**. Width, Height, Depth, Panel Thickness, Back Thickness, Rail Width, Toe Kick Height and Toe Kick Setback are all type parameters, so a change applies to every cabinet of that type. To change only one cabinet, duplicate the type first.

The type keeps its name when you change its sizes there, so rename it to match. Revit does not run this tool's checks in Edit Type: a size that can't work gives Revit's own error.

## How the code works

| File | What it does |
| --- | --- |
| `lib/sgtools/cabinet.py` | The maths, in plain Python without Revit. It reads and checks the sizes. Two lists describe the cabinet: `PLANES`, where each reference plane is measured from another plane, and `PANELS`, where each panel lies between six planes. |
| `lib/sgtools/millworkrevit.py` | The Revit side. It turns the two lists into parameters, reference planes, labelled dimensions and solids, and locks every face to its plane. It also saves and loads the family, and makes a type for each size. |
| `Base Cabinet.pushbutton/BaseCabinetWindow.xaml` | The layout of the window. |
| `Base Cabinet.pushbutton/script.py` | The button. It shows the window, asks the questions, and calls the other files in order. |

A parameter moves a plane through its labelled dimension, and the plane moves the panels locked to it. This is the same as building the family by hand with reference planes, dimensions and the Align tool.

pyRevit remembers two settings for the button: `family_folder`, and `casework_template` if you had to pick the template by hand.

## Test checklist

Use a test project. After getting a new version, click **pyRevit > Reload** first.

1. Run the button in a floor plan, click Create with the starting sizes, pick a folder, and place two cabinets. The click point should be the middle of the back edge.
2. In a 3D view, count ten panels. The box is open at the front and the top, and stands on the toe kick.
3. In Edit Type, change Width to 900 and Panel Thickness to 30. Every panel should follow.
4. Run the button again with the starting sizes and click Create. It should ask before changing the type. Yes puts the sizes back. No stops the tool.
5. Run it with Width `36"`. The family should get a second type, with no question about the folder.
6. Type `24` in Width and click Create. A red message should say that the width must be at least 39.1 mm. Typing should hide it.
7. Type `abc` in a box. The size beside it should turn into `?`.
8. Open the window and leave it with Cancel, with Esc and with the x. Nothing should change.
9. Shift+click the button and click Create. It should ask for a folder, and before replacing a file that is there. Cabinets that are already placed should keep their sizes.
10. Run it on a sheet. It should say that the cabinet can't be placed in this view.
11. Run it with a family open in the family editor. It should say "Open a project first, then run this tool."
12. Click Edit Family on a cabinet. The planes should have names and labelled dimensions. Close it without saving.

Steps 1 to 6 and 12 were done in Revit 2027, and steps 1, 2, 3 and 5 in Revit 2024. The others were not reported separately.

## If it fails

- **The button is missing, or a module is not found:** reload pyRevit.
- **"The Metric Casework template was not found":** check File > Options > File Locations > Default path for family template files.
- **"The family could not be made":** click Show details. The usual causes are a folder that can't be written to, or `Base Cabinet.rfa` being open in Revit.
- **The family file can't be loaded in an older Revit:** a file saved in Revit 2027 does not open in 2024. Run the button in the older version and let it make the file again. Revit then says that the old file was saved in a later version. Close that message, and the tool carries on.
