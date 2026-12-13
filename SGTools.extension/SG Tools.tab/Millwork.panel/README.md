# Millwork panel

**Ribbon:** SG Tools tab, Millwork panel

The start of a set of tools for custom millwork families. It has three buttons:

- **Base Cabinet** makes a base cabinet from separate panels, with 0 to 5 shelves and 0 to 2 doors. The window shows a 3D preview of the cabinet with its dimensions while you type, and you can turn it and zoom in. You can choose a material for the cabinet and one for the doors. The sizes, the materials and the numbers of shelves and doors can be changed later in Revit, and the panels follow.
- **Cut List** lists the panels to cut, with their material, for the cabinets in a project.
- **Cabinet Sheet** makes a sheet of a cabinet with four views, dimensions and labels.

**Status:** The newest versions add materials: Base Cabinet 0.9, Cut List 0.2 and Cabinet Sheet 0.5. They were used by hand in Revit 2027. In Revit 2024 they were only tested by a script, with stand-ins for the clicks; earlier versions (Base Cabinet 0.8, Cut List 0.1 and Cabinet Sheet 0.3) were used by hand there. All three buttons are written to be compatible with 2024 to 2027.

## What the Base Cabinet button does

1. A window asks for six sizes, the number of shelves, 0 to 5, and the number of doors, 0 to 2. It starts with these:

   | | Metric project | Imperial project |
   | --- | --- | --- |
   | Width | 600 mm | 24" |
   | Height | 870 mm | 34 1/2" |
   | Depth | 560 mm | 24" |
   | Toe kick height | 100 mm | 4" |
   | Toe kick setback | 50 mm | 3" |
   | Panel thickness | 20 mm | 3/4" |
   | Shelf count | 1 | 1 |
   | Door count | 1 | 1 |

   A plain number is in the project's unit: mm in a metric project, inches in an imperial one. The line at the top of the window says which. `600 mm`, `24"`, `2'` and `3/4` mean the same in every project. The size it understood is shown beside each box.

   A 3D picture on the right shows the cabinet and is drawn again while you type. The doors are see-through, so the shelves show behind them. The picture always fits its space, so a bigger cabinet is not drawn bigger: only its proportions change. While something typed is wrong or not complete, the last picture stays, but pale.

   | Mouse | What it does in the picture |
   | --- | --- |
   | Drag | Turns the cabinet, all the way round, and from above and below |
   | Wheel | Zooms in and out, at the mouse |
   | Press the wheel and drag | Moves the picture |
   | Double-click | Goes back to the start view |

   Width, height and depth always show as dimensions. Toe kick height, toe kick setback and panel thickness show while the cursor is in their box. The size of the box you are in is teal. A dimension that you look at end-on is left out. Depth is the size without the doors.

   Below the picture are two lists, **Cabinet material** and **Door material**. See "Materials" below.
2. When you click **Create**, the sizes are checked. If one is wrong, or the panels, shelves or doors would not fit, a red message says which and why, and the window stays open. No size can be larger than 3000 mm (118"), which catches 600 typed in an imperial project.
3. If the project has no **Base Cabinet** family yet, it is loaded from the saved family file. If there is no such file yet, it is made from Revit's **Metric Casework** template first. See "The saved family file" below.
4. Your size becomes a type of that family, such as `W600 H870 D560 S1 DR1`. S is the number of shelves and DR the number of doors. Without doors there is no DR. In an imperial project it is `W24" H34 1/2" D24" S1 DR1`. If the project has a type with exactly these sizes and materials already, that one is used.
5. You click in the plan to place cabinets, as many as you like, and press Esc to finish.

It asks before it replaces the saved family file, replaces a "Base Cabinet" family that it did not make, or changes a type that has other sizes or materials.

If the project has a family made by an earlier version (0.2 to 0.8), it offers to update it. Cabinets that are already placed keep their sizes, and their sheets stay. They get no doors or materials that they did not have. You can add those afterwards in Edit Type. Anything changed by hand inside the family is lost.

**Shift+click** makes the family file again, for example after the file was edited badly. The window says so in teal, and after Create the tool asks before it replaces the file.

## Materials

| List | What gets it |
| --- | --- |
| Cabinet material | Every part except the doors |
| Door material | The doors |

- The lists show the materials of the project, with **None** at the top. They start with what you chose last time, if this project has it, and otherwise with None.
- You can also type a name. If the project does not have that material, **new** shows beside it, and Create adds it as a plain light grey material. Give it a better look later with Manage > Materials.
- While you type, the list completes the name with one that it has. Press Delete to take away the part it added.
- Capitals make no difference: `oak` finds `Oak`.
- A name can't have any of these: ``\ : { } [ ] | ; < > ? ` ~``. Revit does not allow them.

The materials belong to the type, as **Cabinet Material** and **Door Material** in Edit Type. Two cabinets of the same size in different materials therefore need two types. If the project has your size in another material, the tool asks:

| Choice | What happens |
| --- | --- |
| Change this type | All cabinets of that type get the new material |
| Make another type | A second type, with (2) at the end of its name. The placed cabinets stay as they are |
| Cancel | Nothing |

The next time, the tool finds the right one of the two by itself.

Not included: another material for a single part, edge banding, grain direction, and the colour of the material in the picture in the window.

## The saved family file

You pick a save folder the first time. After that it is remembered, and the window shows it. The **Change** button picks another one. Files that are already saved stay where they are.

Each Revit version has its own folder inside it, because an older Revit can't open a file from a newer one:

```
save folder
  Revit 2024
    Base Cabinet.rfa
  Revit 2027
    Base Cabinet.rfa
```

The file is made once and then used in every project. Only the size you asked for is added to the project, not the other types that are saved in the file.

You can change the file by hand, for example to add handles. The tool remembers when it last saved the file. If the file was saved again since then, it asks whether to use it, make a new one, or stop. Before it uses a file, it checks that the file has every type parameter the tool needs. It does not check the panels or the formulas. A file made by an earlier version has no materials, or no doors either, so the tool offers to make a new one. Changes made by hand to the old file are not copied to the new one. When a file is replaced, Revit keeps the old one beside it, with a number in its name, such as `Base Cabinet.0001.rfa`.

A project that has the family already keeps using its own copy, not the file.

## How the cabinet is built

With the starting sizes of a metric project, in mm:

| Panel | Pieces | Size | Where |
| --- | --- | --- | --- |
| Side | 2 | 770 x 553.65 x 20 | on the toe kick, left and right |
| Bottom | 1 | 560 x 553.65 x 20 | between the sides |
| Top rail | 2 | 560 x 101.6 x 20 | flat, between the sides, at the front and the back |
| Back | 1 | 770 x 600 x 6.35 | behind the sides, covering them |
| Toe kick front and back | 2 | 600 x 100 x 20 | full width. The front one is set back |
| Door, when there is one | 1 | 767 x 597 x 20 | in front of the box |
| Door, when there are two | 2 | 767 x 297 x 20 | in front of the box, 3 mm apart |
| Shelf | 0 to 5 | 556.825 x 528.25 x 20 | between the sides, against the back |
| Toe kick end | 2 | 470 x 100 x 20 | between the toe kick front and back |

Seen from the side, without the doors:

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

- Depth includes the back panel, but not the doors. They stand in front of it and are as thick as the other panels, so a cabinet of 560 deep with 20 mm doors is 580 deep in all.
- The doors cover the front from the top of the toe kick to the top of the cabinet. Door Gap is the gap between two doors. Half of it is left free at each outer edge, so two cabinets side by side also have one whole gap between their doors.
- The panels meet in plain butt joints. There are no grooves, edge banding or hardware.
- The shelves are evenly spaced between the bottom and the top rails. They stop 1" behind the front edge of the sides, and are 1/16" short of each side so that they can slide in.
- The back (1/4"), the width of the top rails (4"), the shelf setback (1") and the shelf side gap (1/16") are not in the window. They are the same in every project. The door gap is not in the window either: it is 3 mm in a metric project and 1/8" in an imperial one. Change them in Edit Type.

## Changing a size later

Select a cabinet and click **Edit Type**. Width, Height, Depth, Panel Thickness, Back Thickness, Rail Width, Toe Kick Height, Toe Kick Setback, Shelf Count, Shelf Setback, Shelf Side Gap, Door Count, Door Gap, Cabinet Material and Door Material are all type parameters, so a change applies to every cabinet of that type. To change only one cabinet, duplicate the type first.

All five shelves and both doors are always in the family. Shelf Count and Door Count decide how many show, and formulas work out where they go. Those worked-out values are greyed out under Constraints.

The type keeps its name when you change its sizes there, so rename it to match. Revit does not run this tool's checks in Edit Type: a size that can't work gives Revit's own error.

## What the Cut List button does

1. It lists the Base Cabinets you selected. If no Base Cabinet is selected, it lists every one in the project. It changes nothing in the model.
2. pyRevit's output window opens with one table for each cabinet type. For two cabinets with the starting sizes of a metric project, with Birch plywood as the cabinet material and Oak for the doors:

   | Part | Material | Pieces | Length (mm) | Width (mm) | Thickness (mm) |
   | --- | --- | ---: | ---: | ---: | ---: |
   | Side | Birch plywood | 4 | 770 | 553.65 | 20 |
   | Bottom | Birch plywood | 2 | 560 | 553.65 | 20 |
   | Top rail | Birch plywood | 4 | 560 | 101.6 | 20 |
   | Back | Birch plywood | 2 | 770 | 600 | 6.35 |
   | Shelf | Birch plywood | 2 | 556.83 | 528.25 | 20 |
   | Door | Oak | 2 | 767 | 597 | 20 |
   | Toe kick front/back | Birch plywood | 4 | 600 | 100 | 20 |
   | Toe kick end | Birch plywood | 4 | 470 | 100 | 20 |

3. It asks whether to save the list as a CSV file, which opens in Excel. The file has all the types in one table, with the cabinet type and the number of cabinets in the first two columns.

Good to know:

- Sizes are in mm in a metric project. In an imperial one they are in inches with fractions, such as `23 3/4"`. A size that is not a whole number of 1/32" is written in decimals, such as `23.622"`.
- A dash under Material means that none was chosen.
- Pieces is for all the listed cabinets of that type together.
- Length is always the longer side. It says nothing about the direction of the wood grain.
- The sizes are read from each cabinet's type, so changes made in Edit Type are included. Shelves and doors that are not shown are left out.
- Cabinets made by an earlier version are listed too.
- The list is not a Revit schedule and does not update by itself. Run it again after a change.
- If you select a Revit group, the cabinets inside it are not seen as selected. With nothing selected, cabinets in groups are listed, and so are those in every design option.
- Cabinets in an assembly are listed too, such as the ones that have a sheet.
- It does not cover edge banding, saw cuts or fitting the parts onto sheets.

## What the Cabinet Sheet button does

1. It takes the Base Cabinets you selected. If no Base Cabinet is selected, it asks you to pick them. Cabinets of the same type give one sheet together.
2. If the project has more than one title block, you choose one.
3. For each type it makes a sheet, and opens the first one. The sheet is named after the type. Its number is the next free one, such as A101.

| View | Dimensions | Labels |
| --- | --- | --- |
| Front | Width, the doors, height, and the toe kick apart from the rest | |
| Side section | Depth, door thickness, toe kick setback, shelf heights and shelf depth | Top rail, shelf, bottom, toe kick |
| Plan | Width and depth | Back, side, door |
| 3D view, at half the scale | | |

A label gives the name of the part, its thickness and its material, such as `SHELF (20 MM THICK, PLYWOOD)`. Without a material it is `SHELF (20 MM THICK)`. On a small sheet the material goes on a line of its own when that allows a larger scale. A long material name can make the drawings smaller.

The scale is the largest at which the four views fit: 1:5, 1:10, 1:20, 1:25 or 1:50. In an imperial project it is 3", 1 1/2", 1", 3/4", 1/2" or 1/4" to the foot. The letters suit the sheet:

| Shorter side of the sheet | Such as | Metric | Imperial |
| --- | --- | --- | --- |
| Up to 350 mm | A4, A3, 11 x 17 | 2.5 mm | 3/32" |
| Up to 500 mm | A2, 17 x 22 | 3.5 mm | 1/8" |
| Up to 700 mm | A1, 22 x 34 | 5 mm | 3/16" |
| More | A0, 30 x 42 | 7 mm | 1/4" |

### Why it uses an assembly

A Revit **assembly** holds one or more elements that are built as one item, and can have its own views and sheets. Those views show only what is in the assembly, so no walls and no other cabinets. The tool puts one cabinet of each type in an assembly. A click on that cabinet then selects the assembly. Press Tab before you click to get the cabinet itself, and change it as usual.

### When the cabinet changes

| Change | What happens to the sheet |
| --- | --- |
| A size in Edit Type | The dimensions follow. The labels and the frames of the views stay where they were. |
| A material in Edit Type | The views show it. The labels still say the old one. |
| Another type for that cabinet | Some dimensions are lost, and the sheet keeps its old name. |
| The cabinet is moved or turned | The views stay at the old place. |

Run the button again on that cabinet. It says that the sheet is out of date, with two choices: **Make it again** or **Leave it as it is**.

Making it again replaces the four views of the cabinet. **Anything you added inside those views is lost.** The sheet keeps its number, its title block, and the texts and views of the project you put on it. Other views of the same assembly on that sheet are removed and not made again. One Undo takes it back.

Good to know:

- A type that has a sheet does not get a second one. That sheet opens instead.
- The tool adds its own text and dimension style to the project, such as `Cabinet Sheet 5 mm`. If you change the size in those styles, the next sheets use it. Your own styles stay the same.
- A change from 1 door to 2 is not noticed as out of date. After that, click the cabinet, click **Disassemble**, and run the button again. Disassemble deletes the sheet and its views, with all you added to them. The cabinet stays.
- Deleting only the sheet leaves its four views in the project.
- A cabinet in a group, or in an assembly with other elements, can't be used.
- If the views do not fit at the smallest scale, the sheet is made anyway, and the tool tells you to use a larger title block.

## How the code works

| File | What it does |
| --- | --- |
| `lib/sgtools/cabinet.py` | The maths, in plain Python without Revit. It reads and checks the sizes. Five lists describe the cabinet: `PLANES`, where each reference plane is measured from another plane, `PANELS`, `SHELVES` and `DOORS`, where each one lies between six planes, and `FORMULAS`, which space the shelves and size the doors. `cut_list` works out the parts to cut from the same lists, and `CUT_PARTS` gives them their names. `panel_material` says which panel gets which material. `dimensions` says which dimensions the 3D preview has, and along which edges of the cabinet they can be drawn. `sheet_dimensions` and `sheet_labels` say which dimensions and labels go in which view of the sheet, and what they should show. |
| `lib/sgtools/boxview.py` | The maths of looking at boxes from any side, in plain Python: where a point lands on the picture, which panel to draw first, so that the nearer ones cover the others, and where a dimension is never in front of the cabinet. |
| `lib/sgtools/preview.py` | Draws the boxes and dimensions in the window, and turns, zooms and moves them with the mouse. It knows nothing about cabinets, so other tools can use it. |
| `lib/sgtools/millworkrevit.py` | The Revit side. It turns the lists into parameters, formulas, reference planes, labelled dimensions and solids, and locks every face to its plane. It also saves, checks and loads the family file, and makes a type for each size and material. It finds the materials of the project and adds new ones. For the cut list and the sheet, it finds the placed cabinets and reads their types. |
| `lib/sgtools/sheetrevit.py` | Makes the sheet: the assembly, the views, the dimensions, the labels, and their places on the paper. It tries the labels in two ways and takes the one with the larger drawings. It compares each dimension with the size it should show, and undoes the sheet if one is wrong. It also finds out whether a sheet is out of date, and makes it again. |
| `Base Cabinet.pushbutton/BaseCabinetWindow.xaml` | The layout of the window. |
| `Base Cabinet.pushbutton/script.py` | The button. It shows the window, draws the preview again after each change, asks the questions, and calls the other files in order. |
| `Cut List.pushbutton/script.py` | The button. It finds the cabinets, shows the tables and saves the CSV file. |
| `Cabinet Sheet.pushbutton/script.py` | The button. It finds the cabinets, asks the questions, makes the sheets and says what was made. |

A parameter moves a plane through its labelled dimension, and the plane moves the panels locked to it. This is the same as building the family by hand with reference planes, dimensions and the Align tool.

pyRevit remembers these settings for the Base Cabinet button: `family_folder`, `family_date_2027` (one for each Revit version: when the tool last saved or used the family file), and `casework_template` if you had to pick the template by hand. `cabinet_material` and `door_material` are the names you chose last.

## Test checklist

Use a metric test project, and an imperial one for steps 15 to 17. After getting a new version, click **pyRevit > Reload** first.

1. Run the button in a floor plan, click Create with the starting sizes, pick a folder, and place two cabinets. The click point should be the middle of the back edge.
2. In a 3D view, the front should be covered by one door, down to the toe kick. Behind it are ten panels and one shelf. The box is open at the top, between the rails.
3. In Edit Type, change Shelf Count to 3, Door Count to 2, Width to 900 and Panel Thickness to 30. The panels should follow, the three shelves should have equal gaps, and there should be two equal doors with a small gap between them.
4. Run the button again with the starting sizes and click Create. It should ask what to do with the type. Change this type puts the sizes, the one shelf and the one door back. Cancel stops the tool.
5. Run it with Shelf count `0` and Door count `0`, and again with Width `36"`, Shelf count `5` and Door count `2`. Each should add a type, with no question about the folder.
6. Type `24` in Width and click Create. A red message should say that the width must be at least 44.18 mm. Typing should hide it.
7. Type `6` in Shelf count and click Create. A red message should say it must be a whole number from 0 to 5. The same with `3` in Door count: from 0 to 2.
8. In a project that has a family from an earlier version, run the button. It should offer to update it. After Yes, the cabinets already placed should look the same, without doors.
9. Type `abc` in a size box. The size beside it should turn into `?`.
10. Open the window and leave it with Cancel, with Esc and with the x. Nothing should change.
11. Shift+click the button. The window should show a teal line about Shift+click. Click Create. It should ask before making the file again. Cabinets that are already placed should keep their sizes.
12. Run it on a sheet. It should say that the cabinet can't be placed in this view.
13. Run it with a family open in the family editor. It should say "Open a project first, then run this tool."
14. Click Edit Family on a cabinet. The planes should have names and labelled dimensions. Close it without saving.
15. In an imperial project, run the button. The line at the top should say "Imperial project", and the boxes should start at 24 x 34 1/2 x 24. Click Create. The type should be called `W24" H34 1/2" D24" S1 DR1`.
16. There, type `600` in Width and click Create. A red message should say that the width can be at most 118".
17. There, type `600 mm` in Width. The text beside it should say 23.622".

18. Open a new project, run the button and click Create. It should not make the file again: the teal banner at the end says "Used the saved Base Cabinet family".
19. Open the family file from the save folder, change something small, save it and close it. Run the button in a new project. It should ask whether to use the file. Cancel stops the tool. Use it loads the file, with your change.
20. Leave the family file open in Revit and run the button in a new project. It should say that the file is open.
21. Click Change in the window and pick another folder. The window should show it, also the next time.

22. Use a save folder that has a family file from version 0.5, and run the button in a new project. It should say that an earlier version made the file, without doors, and offer to make a new one.

For Cut List:

23. Select nothing and click Cut List. The window should say how many cabinets the project has, with one table for each type. Compare a few sizes with the cabinet. Click No. Only the window should stay.
24. Select two cabinets of one type and click it. Only that type should be listed, with twice the pieces of one cabinet.
25. Click Yes and save the file. A teal banner should say where it is. Open it in Excel: each size should be in its own column.
26. Leave that file open in Excel, run it again and save over it. It should say that the file could not be saved.
27. In Edit Type, change Shelf Count and Width, and run it again. The list should follow.
28. Run it in an imperial project. The sizes should be in inches with fractions, such as `23 3/4"`.
29. Run it in a project without base cabinets, and with a family open in the family editor. Each should give a message.

For the 3D preview in the Base Cabinet window:

30. Open the window. The picture should show the cabinet with one shelf behind a see-through door.
31. Change Width, Height, Depth and the toe kick sizes one by one. The picture should follow each change.
32. Type `5` in Shelf count and `0` in Door count, then `2` in Door count. The shelves and doors should appear and disappear.
33. Clear the Width box, or type `abc`. The picture should turn pale, without a red message. Type a good size: it should be normal again.
34. Click Create and place the cabinet. In a 3D view from the front left, it should look like the picture.
35. Drag the picture to the left and right, and up and down. The cabinet should turn smoothly, and the dimensions should stay beside it.
36. Roll the wheel above a corner. That corner should stay under the mouse. Press the wheel and drag: the picture should move. Double-click: the start view should come back.
37. Click in each size box. Its dimension should be teal. The toe kick and panel thickness ones should disappear again when you go to another box.
38. Turn and zoom, then type another width. The view should stay as it is.

For Cabinet Sheet:

39. Select a cabinet and click the button. A sheet with four views should open. Compare the dimensions with the sizes of the type.
40. Select nothing and click it. A teal banner should ask for cabinets. Only base cabinets and their assemblies should be clickable. Esc stops the tool.
41. Select two cabinets of one new type and one of another. There should be two new sheets, each with its own number.
42. Change Height in Edit Type and run it on that cabinet. It should say that the sheet is out of date. Make it again: the sheet should show the new height, with each arrow in its own part.
43. Move that cabinet and run it again. Choose Leave it as it is: only the sheet should open. Run it once more and make it again.
44. Write a text on the sheet and another one inside a view, change a size, and make the sheet again. The text on the sheet should stay, the other one should be gone. One Undo should bring it back.
45. Open the side section, stay in it, change a size and make the sheet again. The sheet should open.
46. Run it in an imperial project. The labels should look like `SHELF (3/4" THICK)`.
47. Run it in a project without a title block, and with a family open in the family editor. Each should give a message.
48. Select a cabinet that has a sheet and run Cut List. The cabinet should be listed.

For materials (an update of a project with an earlier family comes first):

49. In a project with a family from version 0.8 and a sheet, run Base Cabinet. It should offer to update the family. After Yes, the placed cabinets and the sheet should look the same.
50. Open the window. Below the picture should be two lists that say None. Open one: it should show the materials of the project. Choose one.
51. Type a name that is not in the list. "new" should show beside it. Click Create and place the cabinet. In a 3D view with the Realistic or Shaded style the doors and the box should have their own material. In Manage > Materials the new one should be there, light grey.
52. Run it again with the same size and another material. It should ask. Try Make another type: there should be a type with (2), and the first cabinet should stay the same.
53. Run it again with that second material. It should not ask, and place the type with (2).
54. Type `Oak; red` as a material and click Create. A red message should say which signs can't be used.
55. Run Cut List. Material should be the second column, with a dash for a part without one. Save it and open the file in Excel.
56. Run Cabinet Sheet on a cabinet with materials. The labels should say the material.
57. Change Cabinet Material in Edit Type and run Cabinet Sheet again. It should say that the sheet is out of date. Make it again: the labels should say the new material.
58. Run Base Cabinet with the save folder of an earlier version, in a new project. It should say that the file has no materials, and offer to make a new one.

In Revit 2027, steps 49 to 52 and 55 to 57 were done by hand (in step 55 the saved file was not checked). The question about the old family file (step 58) came in the project of step 49. Steps 53 and 54 were only run by a script, and in Revit 2024 so were all of them except step 58, which was not run there.

With Cabinet Sheet 0.4, step 42 was done in Revit 2027. With version 0.3, step 39 was done in Revit 2024 and 2027. Making sheets, making them again (also after moving or turning the cabinet) and an imperial project were tested in Revit 2027 by a script, with stand-ins for the clicks.

With Cut List 0.1, the list was shown in Revit 2024 and 2027 (step 23), and saved in Revit 2027 (step 25). Steps 24, 26, 28 and 29 were only run in an automated test, with stand-ins for the clicks. Step 27 has not been tried yet.

With Base Cabinet 0.7, steps 30 to 34 were done in Revit 2024 and 2027.

With Base Cabinet 0.8, steps 34 to 38 were done in Revit 2024 and 2027.

With Base Cabinet 0.6, these were done in Revit 2024 and 2027: updating a project from an earlier version (step 8), and placing cabinets with 0, 1 and 2 doors. Step 22 was done in Revit 2027, in the project of step 8. With version 0.5, steps 18 to 20 were done in Revit 2024 (in step 19 only Use it). In Revit 2027, making the family file and steps 11 and 21 were done. The other steps were last done with earlier versions.

## If it fails

- **The button is missing, or a module is not found:** reload pyRevit.
- **"The Metric Casework template was not found":** check File > Options > File Locations > Default path for family template files.
- **"The family could not be made":** click Show details. The usual cause is a save folder that can't be written to. Pick another one with Change.
- **"The file could not be saved" (Cut List):** the old file is usually still open in Excel. Close it there and run the button again.
- **A cabinet "has no sheet, because something went wrong" or a sheet "was not made again" (Cabinet Sheet):** click Show details for the reason. Nothing was changed for that cabinet.
- **Revit says "References ... are no longer parallel" while the family is updated:** this was seen when the parts of a family had other internal numbers than the family in the project. It may still happen in a project with cabinet sheets that was made in an older Revit and then upgraded, which was not tested. Click Cancel, and keep that project on its old family.
- **"The family file is open in Revit":** save and close `Base Cabinet.rfa`, then run the button again.
