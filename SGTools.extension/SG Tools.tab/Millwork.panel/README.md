# Millwork panel

**Ribbon:** SG Tools tab, Millwork panel

The start of a set of tools for custom millwork families. It has five buttons:

- **Millwork Set** makes a whole kitchen at once: a straight one, an L, a U or an island, with all its base cabinets, countertops and sinks. You put it together in one window, with a plan you can click and a 3D preview, and place it with two clicks.
- **Base Cabinet** makes a base cabinet from separate panels, with 0 to 5 shelves, 0 to 2 doors and 0 to 4 drawers, each a front with a box behind it, or a sink base. The window shows a 3D preview of the cabinet with its dimensions while you type, and you can turn it and zoom in. You can choose a material for the cabinet, one for the doors and drawer fronts, and one for the drawer boxes. The sizes, the materials and the numbers of shelves, doors and drawers can be changed later in Revit, and the panels follow.
- **Countertop** makes a countertop and lays it on the selected cabinets. It can have a simple rectangular or round bowl, or a real sink family from the project or a file, set in a hole of the right size.
- **Cut List** lists the panels to cut, with their material, for the cabinets and countertops in a project. It can put the list on the cabinet sheets and save it for Excel.
- **Cabinet Sheet** makes one or two sheets of a cabinet with six drawings, dimensions and labels.

**Status:** Millwork Set 0.1 is new. A script placed straight, L, U and island sets with it in Revit 2027, metric and imperial, on a raised level, at several angles and with Revit's own sinks: every part was where the window shows it. The button was then clicked through with the mouse in Revit 2027, in a metric project: all four shapes, a real sink, a wall corner, one Undo for the whole set, and Esc. It was not run in Revit 2024, and not clicked in an imperial project. Countertop 0.2 and Cut List 0.6, on the `countertop-real-sinks` branch, add real sinks and round bowls, and repair the slab that was missing on short countertops with a sink. They were checked by scripts in Revit 2027, not yet used by hand, and not tried in Revit 2024. Before that, Base Cabinet 0.11, Cut List 0.5 and Cabinet Sheet 0.9 added the sink base, and Countertop 0.1 the countertop (see "Sink base" and "What the Countertop button does" below). Base Cabinet 0.10, Cut List 0.4 and Cabinet Sheet 0.8 added drawers (see "Drawers" below): the fronts in round 14a, used by hand in Revit 2027, and the boxes behind them in round 14b, also used by hand in Revit 2027. Neither is tried in Revit 2024 yet. Before that, versions added materials: Base Cabinet 0.9, Cut List 0.2 and Cabinet Sheet 0.5. They were used by hand in Revit 2027. In Revit 2024 they were only tested by a script, with stand-ins for the clicks; earlier versions (Base Cabinet 0.8, Cut List 0.1 and Cabinet Sheet 0.3) were used by hand there. Cabinet Sheet 0.6, with the sections and the second sheet, was used by hand in Revit 2027, and not tried in Revit 2024 at all. The newest versions, Cut List 0.3 (a window, and the list on the sheet) and Cabinet Sheet 0.7 (which keeps that list up to date), were used by hand in Revit 2027, and not tried in Revit 2024 at all. All three buttons are written to be compatible with 2024 to 2027.

## What the Base Cabinet button does

1. A window asks for six sizes, the number of shelves, 0 to 5, the number of doors, 0 to 2, the number of drawers, 0 to 4, and the height of the top drawer. It starts with these:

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
   | Drawer count | 1 | 1 |
   | Top drawer height | 150 mm | 6" |
   | Equal drawers | not ticked | not ticked |

   A plain number is in the project's unit: mm in a metric project, inches in an imperial one. The line at the top of the window says which. `600 mm`, `24"`, `2'` and `3/4` mean the same in every project. The size it understood is shown beside each box.

   A 3D picture on the right shows the cabinet and is drawn again while you type. The doors are see-through, so the shelves show behind them. The picture always fits its space, so a bigger cabinet is not drawn bigger: only its proportions change. While something typed is wrong or not complete, the last picture stays, but pale. When you stop typing for a second, a red message below the boxes says why.

   | Mouse | What it does in the picture |
   | --- | --- |
   | Drag | Turns the cabinet, all the way round, and from above and below |
   | Wheel | Zooms in and out, at the mouse |
   | Press the wheel and drag | Moves the picture |
   | Double-click | Goes back to the start view |

   Width, height and depth always show as dimensions. Toe kick height, toe kick setback and panel thickness show while the cursor is in their box. The size of the box you are in is teal. A dimension that you look at end-on is left out. Depth is the size without the doors.

   Below the picture are three lists, **Cabinet material**, **Door material** and **Drawer box material**. See "Materials" below.
2. When you click **Create**, the sizes are checked. If one is wrong, or the panels, shelves or doors would not fit, a red message says which and why, and the window stays open. No size can be larger than 3000 mm (118"), which catches 600 typed in an imperial project.
3. If the project has no **Base Cabinet** family yet, it is loaded from the saved family file. If there is no such file yet, it is made from Revit's **Metric Casework** template first. See "The saved family file" below.
4. Your size becomes a type of that family, such as `W600 H870 D560 S1 DR1 DW1`. S is the number of shelves, DR the number of doors and DW the number of drawers, with an E for equal drawers (`DW3E`). Without doors there is no DR, and without drawers no DW. In an imperial project it is `W24" H34 1/2" D24" S1 DR1 DW1`. If the project has a type with exactly these sizes and materials already, that one is used.
5. You click in the plan to place cabinets, as many as you like, and press Esc to finish.

It asks before it replaces the saved family file, replaces a "Base Cabinet" family that it did not make, or changes a type that has other sizes or materials.

If the project has a family made by an earlier version (0.2 to 0.8), it offers to update it. Cabinets that are already placed keep their sizes, and their sheets stay. They get no doors, materials or drawers that they did not have. You can add those afterwards in Edit Type. Anything changed by hand inside the family is lost.

**Shift+click** makes the family file again, for example after the file was edited badly. The window says so in teal, and after Create the tool asks before it replaces the file.

## Materials

| List | What gets it |
| --- | --- |
| Cabinet material | Every part except the doors, the drawer fronts and the drawer boxes, so the drawer rail too |
| Door material | The doors and the drawer fronts |
| Drawer box material | The sides, fronts, backs and bottoms of the drawer boxes. Greyed out without drawers. |

- The lists show the materials of the project, with **None** at the top. They start with what you chose last time, if this project has it, and otherwise with None.
- You can also type a name. If the project does not have that material, **new** shows beside it, and Create adds it as a plain light grey material. Give it a better look later with Manage > Materials.
- While you type, the list completes the name with one that it has. Press Delete to take away the part it added.
- Capitals make no difference: `oak` finds `Oak`.
- A name can't have any of these: ``\ : { } [ ] | ; < > ? ` ~``. Revit does not allow them.

The materials belong to the type, as **Cabinet Material**, **Door Material** and **Drawer Box Material** in Edit Type. Two cabinets of the same size in different materials therefore need two types. If the project has your size in another material, the tool asks:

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

## Drawers

Each drawer is a **front** (round 14a) with a **box** behind it (round 14b, see "Drawer boxes" below).

- **With doors**, there can be one drawer, at the top, over the doors. Its front is Top Drawer Height tall (150 mm or 6" to start). The doors get shorter by that and one Door Gap. Behind the gap between them is a flat **drawer rail**, as wide as the top rails and as thick as the panels, in the cabinet material. The shelves share the space under that rail.
- **Without doors**, the drawers fill the front, 1 to 4 of them. The top one is Top Drawer Height tall, and the others share the rest equally. With **Equal drawers** ticked, all of them are equally high and Top Drawer Height is not used. A single drawer fills the whole front. There are no shelves behind a stack of drawers.
- When you change the drawer count from 0 or 1 to 2 or more, the window sets the doors and shelves to 0 and ticks Equal drawers, and a teal note says so. Going back to 1 drawer does not bring the doors back.
- The fronts have the same gaps as the doors: Door Gap between two fronts, and half of it at the outer edges.
- No front can be lower than 50 mm (2"), and a drawer front must also leave room for its box (see below): about 99 mm with 20 mm panels. The window says how high the top drawer can be.
- In Edit Type, Drawer Count, Top Drawer Height and Equal Drawers are with the other sizes. Revit does not run the window's checks there: with doors, a Drawer Count above 1 shows one drawer, and more than 4 shows 4.

### Drawer boxes

Behind each drawer front is a box: two sides, a box front and a back between them, and a bottom under all four, all butt-jointed. It is made to run on side-mount slides, which are not drawn.

| Size (type parameter) | Metric project | Imperial project | What it does |
| --- | --- | --- | --- |
| Slide Clearance | 12.7 mm | 1/2" | Room for a slide on each side, between the box and the cabinet side |
| Drawer Box Thickness | 15 mm | 1/2" | The sides, box front and back |
| Drawer Bottom Thickness | 6 mm | 1/4" | The bottom |
| Drawer Box Gap | 6 mm | 1/4" | The space above and below the box, where it passes the bottom panel, the top rails or the drawer rail |
| Drawer Box Rear Gap | 10 mm | 3/8" | The least space between the box and the back |
| Slide Length Step | 50 mm | 2" | Slides are sold in these steps. The box is a whole number of them deep. |

- **Width:** the space between the cabinet sides, less Slide Clearance on each side.
- **Depth:** from the front edge of the cabinet to the back, less Drawer Box Rear Gap, rounded down to whole steps. A 560 mm deep cabinet gets a 500 mm box, and a 24" one a 22" box.
- **Height:** the box stays the same distance inside the top and bottom edges of its front: a panel thickness, less half the Door Gap, plus Drawer Box Gap. With 20 mm panels that is 24.5 mm, so a 150 mm front has a box 101 mm high. That distance is what lets the lowest box of a stack pass over the bottom panel.
- Every box must be at least 50 mm (2") high and wide. The window says so when a front or the width is too small.
- The box sizes are not in the window. Change them in Edit Type.

## Sink base

Tick **Sink base** in the Base Cabinet window for the cabinet under a sink. It has no back, no top rails and no shelves, because the bowl and its pipes take that space. At the top is a **false front**: drawer 1's front, with no box behind it. Below it are 1 or 2 doors.

- Ticking it sets the shelves to 0 and the drawers to 1, and the doors to 2 if there were none. A teal note says what was set. Shelf count and Drawer count are greyed out while it is ticked, and so are Equal drawers and the drawer box material.
- Top drawer height is the height of the false front. It can be as low as 50 mm (2"), because there is no box to make room for.
- The type name ends in `SINK`, such as `W900 H870 D560 S0 DR2 DW1 SINK`.
- In Edit Type it is the **Sink Base** tick box. Formulas then show 1 or 2 doors, one front and no shelves, whatever the counts say, and hide the back, the top rails, the drawer rail and drawer 1's box.
- The cut list calls the front "False front", and the sheet labels it FALSE FRONT. There is no back or top rail to list or measure.
- Nothing new is drawn: the sink base only hides parts. So the family is added to at its end, and cabinets and sheets from 0.10 keep working (tested by a script in Revit 2027).

The sink itself is part of the countertop, below.

## Changing a size later

Select a cabinet and click **Edit Type**. Width, Height, Depth, Panel Thickness, Back Thickness, Rail Width, Toe Kick Height, Toe Kick Setback, Shelf Count, Shelf Setback, Shelf Side Gap, Door Count, Door Gap, Drawer Count, Top Drawer Height, Equal Drawers, the six drawer box sizes, Cabinet Material, Door Material and Drawer Box Material are all type parameters, so a change applies to every cabinet of that type. To change only one cabinet, duplicate the type first.

All five shelves, both doors, four drawer fronts with their boxes, and the drawer rail are always in the family. Shelf Count, Door Count and Drawer Count decide how many show, and formulas work out where they go. Those worked-out values are greyed out under Constraints.

The type keeps its name when you change its sizes there, so rename it to match. Revit does not run this tool's checks in Edit Type: a size that can't work gives Revit's own error.

## What the Countertop button does

1. Select the base cabinets of one straight row, or nothing.
2. A window asks for the Length, Depth and Thickness, and the Sink. The Sink list has:
   - **No sink.**
   - **Simple bowl, rectangular** or **round**: part of the countertop. It fills the sizes below, which you can change. A round bowl has no depth of its own.

     | Box | Rectangular | Round | Imperial (rectangular / round) |
     | --- | --- | --- | --- |
     | Sink width (along the countertop) | 760 mm | 400 mm | 30" / 16" |
     | Sink depth (front to back) | 450 mm | as wide | 18" / as wide |
     | Bowl depth (below the countertop) | 200 mm | 150 mm | 8" / 6" |

   - **The Plumbing Fixtures of the project**, those called a sink or a basin first. The tool measures the one you choose, and fills the three boxes. **Load a sink from a file...** loads another family into the project and chooses it. It stays in the project, also if you click Cancel.

   Without cabinets the countertop starts at 1200 x 600 x 30 mm (48" x 25" x 1 1/4"). Over cabinets it is as long as the row, and reaches 20 mm (1/2") past the doors. If one of them is a sink base, the sink goes over it. The window has the 3D preview, which shows every sink as a box, and two materials: **Countertop material** and **Sink material** (for a simple bowl).
3. Create builds the family **Countertop** (in the same folder as Base Cabinet's) the first time, and makes a type such as `L2700 D600 T30 SINK 760x450x200`, or `L2700 D600 T30 HOLE 701x400` for a real sink.
4. Over cabinets it is placed at once: on their tops, turned like them, its back on their backs. Without cabinets, click where the middle of its back edge goes, in a floor plan. It is then 870 mm (34 1/2") above the level, its front facing down the screen.
5. A real sink is placed in the hole, with its rim on the countertop, in the same step: one Undo takes both away. Both are selected, so you can move them together. The sink stays an element of its own. If you move only one of the two, the hole does not follow. It does not follow either if you change the size or the type of the sink later: delete both and run Countertop again.

Checks: no size can be too small or too large, at least 50 mm (2") of countertop must stay around the cut-out, and the whole sink, with its rim, tap and drainer, must stay on the countertop. A teal line warns you if the sink is wider than the inside of the sink base. The cabinets must face the same way, have their backs in one line, and be equally high.

### How the countertop is built

The slab is drawn three times in the same place: whole, with a rectangular hole, and with a round hole. The tick boxes **Has Sink** and **Round Sink** in Edit Type show one of them. **Simple Bowl** shows the bowl under the hole; it is off for a real sink. A bowl is a ring and a bottom, 10 mm thick. Every flat face is locked to a reference plane, as in the cabinet. A round hole has no flat faces, so a labelled radius gives it its size.

The hole is measured from the middle of the countertop, by two instance parameters in Properties: **Sink Offset** (to the right) and **Sink Offset To Front**. Both start at 0, which fits every length. Two formulas, **Sink Position** and **Sink Setback**, turn them into the place of the hole and keep it 50 mm from every edge. In version 0.1 the hole was measured from the left end and started at 600 mm. On a 600 mm countertop it ran off the end, and Revit left out the slab without a warning.

### How a real sink is measured

A sink type has no shape until it is placed, so the tool places it, measures it and undoes that. The top of its largest solid is the rim (a tap is higher, but smaller). Everything 20 mm or more below the rim is the bowl. The hole is 2 mm larger than the bowl on every side, and round if the bowl is. From front to back, the whole sink is centred, with the ledge for its tap. Revit's own sinks are drawn 760 to 900 mm above the point they are placed by, so the tool looks at the rim and not at that point.

It can't use a sink that has to be placed on a wall or a face, one without a 3D shape, or one that stands on the floor.

Taps and pipes are not added, and Cabinet Sheet does not draw countertops yet.

## What the Millwork Set button does

1. Open a floor plan and click the button. Nothing has to be selected, and no wall is needed.
2. Choose a shape: **Straight**, **L**, **U** or **Island**. Each shape starts with some cabinets.
3. The plan on the left shows the cabinets from above. Click one to choose it: it turns teal in the plan and in the 3D preview. On the right you can change its kind (doors, drawers or a sink base), its width, and its number of doors or drawers, move it along its side, or remove it. Click a **+** in the plan to add a cabinet to that side.
4. Below are the things that are the same for the whole set: the height and depth of the cabinets, the countertop's thickness, how far it reaches past the back (only for an island), the sink, and the materials. The Sink list is the one of the Countertop button, with your project's own sinks.
5. Click Create, then click twice in the floor plan: the back corner of the set, and a point that side A runs towards. Seen from the room, side A runs from left to right. A second click that is less than 3 degrees off straight counts as straight.
6. Everything is made in one step, so one Undo takes it all away. Only the loaded families stay in the project. All of it is selected, so you can move it together.

Side A is the back. Side B comes from the left corner towards you, and side C from the right corner. The cabinets are numbered from the corner: A1, A2, B1 and so on.

At a corner, side A's countertop goes through and the other one stops against it, so the cut list shows the real pieces. The first cabinet of each side starts 50 mm (2") past the fronts of the other side, so that doors and drawers can open. The corner under the countertop stays empty.

The cabinets and countertops are the normal ones: Cut List and Cabinet Sheet work with them. If the project has a type of the same name with other materials, that type is not changed. The new one gets a number, such as `W600 H870 D560 S1 DR1 (2)`.

Not in this version: a corner cabinet, filler panels, finished backs, wall cabinets, a drawer above doors, and opening a finished set again to change it. One countertop can be at most 4200 mm long and have one sink.

## What the Cut List button does

1. It lists the Base Cabinets you selected. If no Base Cabinet is selected, it lists every one in the project.
2. A window opens with one table for each cabinet type. For two cabinets with the starting sizes of a metric project, with Birch plywood as the cabinet and drawer box material and Oak for the doors:

   | Part | Material | Pieces | Length | Width | Thickness |
   | --- | --- | ---: | ---: | ---: | ---: |
   | Side | Birch plywood | 4 | 770 | 553.65 | 20 |
   | Bottom | Birch plywood | 2 | 560 | 553.65 | 20 |
   | Top rail | Birch plywood | 4 | 560 | 101.6 | 20 |
   | Drawer rail | Birch plywood | 2 | 560 | 101.6 | 20 |
   | Back | Birch plywood | 2 | 770 | 600 | 6.35 |
   | Shelf | Birch plywood | 2 | 556.83 | 528.25 | 20 |
   | Door | Oak | 2 | 614 | 597 | 20 |
   | Drawer front | Oak | 2 | 597 | 150 | 20 |
   | Drawer side | Birch plywood | 4 | 500 | 95 | 15 |
   | Drawer box front | Birch plywood | 2 | 504.6 | 95 | 15 |
   | Drawer back | Birch plywood | 2 | 504.6 | 95 | 15 |
   | Drawer bottom | Birch plywood | 2 | 534.6 | 500 | 6 |
   | Toe kick front/back | Birch plywood | 4 | 600 | 100 | 20 |
   | Toe kick end | Birch plywood | 4 | 470 | 100 | 20 |

3. Beside the name of each type it says which sheet the list is on, or that there is no sheet yet.
4. **Add to sheet** puts each table on the sheets of its type (see below).
5. **Save CSV** asks where to save a file that opens in Excel. The file has all the types in one table, with the cabinet type and the number of cabinets in the first two columns.
6. The window stays open until you click **Close**. If a sheet got a table, the first of those sheets opens then.

### The cut list on the sheet

- A type needs its sheets first. Make them with Cabinet Sheet. A type without sheets is skipped, and the window says so.
- The table on the sheet is for **one** cabinet, because the sheet shows one. The title says so: `CUT LIST FOR 1 CABINET, W600 H870 D560 S2 DR2, SIZES IN MM`. The window and the CSV file count all the listed cabinets.
- It goes in an empty place on the sheets, at the bottom if it can. The letters are as large as fit there, up to the size of the labels. If there is no room at all, the table gets a sheet of its own with the same title block, such as `Base Cabinet W600 H870 D560 S2 DR2 - CUT LIST`.
- You can move the table. It does not update by itself, so click **Add to sheet** again after a change. It then gets the new numbers, and stays where you put it, with the same letters. The window says `with old numbers` when a table is behind.
- Cabinet Sheet updates the table too when it makes the sheets again. If its old place is not free any more, the table goes to another one.
- Do not type in the table, because the next update replaces its texts.
- One Undo takes back the table of one type. Disassemble deletes the table together with the sheets.

Good to know:

- Sizes are in mm in a metric project. In an imperial one they are in inches with fractions, such as `23 3/4"`. A size that is not a whole number of 1/32" is written in decimals, such as `23.622"`.
- A dash under Material means that none was chosen.
- In the CSV file, a material or type name that starts with `=`, `+`, `-` or `@` gets a `'` in front. Without it, Excel would run the name as a formula.
- Pieces is for all the listed cabinets of that type together.
- Length is always the longer side. It says nothing about the direction of the wood grain.
- The sizes are read from each cabinet's type, so changes made in Edit Type are included. Shelves, doors and drawers that are not shown are left out. A drawer over doors adds the drawer rail. Each drawer box adds two drawer sides, a drawer box front, a drawer back and a drawer bottom, in the drawer box material.
- Cabinets made by an earlier version are listed too.
- Nothing updates by itself. Run it again after a change.
- If you select a Revit group, the cabinets inside it are not seen as selected. With nothing selected, cabinets in groups are listed, and so are those in every design option.
- Cabinets in an assembly are listed too, such as the ones that have a sheet.
- It does not cover edge banding, saw cuts or fitting the parts onto sheets.

## What the Cabinet Sheet button does

1. It takes the Base Cabinets you selected. If no Base Cabinet is selected, it asks you to pick them. Cabinets of the same type are drawn once.
2. If the project has more than one title block, you choose one.
3. For each type it makes one or two sheets, and opens the first one. The sheets are named after the type. Their numbers are the next free ones, such as A101 and A102.

| Drawing | Dimensions | Labels |
| --- | --- | --- |
| Front | Width, the doors, height, and the toe kick apart from the rest | Door, toe kick |
| Plan (from above) | Width, depth, door thickness, and the top rails with the opening between them | Top rail, side, door |
| 3D view | | Top rail, side, toe kick, door: only the names |
| Section A (front) | Panel thickness and inside width, and the shelf heights | Top rail, side, shelf, bottom |
| Section B (side) | Height, depth, door thickness, toe kick setback and shelf depth | Top rail, back, shelf, toe kick |
| Section C (plan) | Width, depth and door thickness | Back, side, shelf, door |

- The panels that are cut are grey, with thicker lines.
- Lines A and B in the plan and line C in the front show where the sections are cut. A goes between the two top rails, B through a door and not through the gap between two, and C just above a shelf.
- With drawers, the front has a chain of sizes on the left: each drawer front and door from top to bottom, with the gaps. The front, the plan, Section C and the 3D view label the drawer fronts, and Section B the drawer rail and the drawer boxes.
- With two doors, the front has dashed lines. Their point is at the hinges. One door has none, because the tool does not know its hinge side.
- The labels stand on the right, between the top and the bottom of the cabinet. The arrows are straight. Only where texts would touch, one moves and its arrow gets a bend. With a long material name on a small sheet, labels can still stick out.
- In a project in millimetres, the dimensions show tenths of a millimetre if needed.
- The 3D view is locked, so that nobody turns it away from its labels. To turn it, use Unlock View in the view control bar. The labels do not follow.

A label gives the name of the part, its thickness and its material, such as `SHELF (20 MM THICK, PLYWOOD)`. Without a material it is `SHELF (20 MM THICK)`. On a small sheet the material goes on a line of its own when that allows a larger scale. A long material name can make the drawings smaller.

The scale is the largest at which the drawings fit: 1:5, 1:10, 1:20, 1:25 or 1:50. In an imperial project it is 3", 1 1/2", 1", 3/4", 1/2" or 1/4" to the foot. If all six fit on one sheet at that scale, there is one sheet. If not, there are two: the first with the front, the plan and the 3D view, and the second with the sections. The 3D view is half as large if there is no room for more. For a cabinet of 600 x 870 x 560 mm:

| Title block | Sheets | Scale |
| --- | --- | --- |
| A0 | 1 | 1:5 |
| A1 | 2 | 1:5 |
| A2 | 1 | 1:10 |
| A3 | 1 | 1:10, and 1:20 for the 3D view |
| A4 | 2 | 1:20 |

The letters suit the sheet:

| Shorter side of the sheet | Such as | Metric | Imperial |
| --- | --- | --- | --- |
| Up to 350 mm | A4, A3, 11 x 17 | 2.5 mm | 3/32" |
| Up to 500 mm | A2, 17 x 22 | 3.5 mm | 1/8" |
| Up to 700 mm | A1, 22 x 34 | 5 mm | 3/16" |
| More | A0, 30 x 42 | 7 mm | 1/4" |

### Why it uses an assembly

A Revit **assembly** holds one or more elements that are built as one item, and can have its own views and sheets. Those views show only what is in the assembly, so no walls and no other cabinets. The tool puts one cabinet of each type in an assembly. A click on that cabinet then selects the assembly. Press Tab before you click to get the cabinet itself, and change it as usual.

### When the cabinet changes

| Change | What happens to the sheets |
| --- | --- |
| A size in Edit Type | The dimensions follow. The labels, the lines and the frames of the views stay where they were. |
| A material in Edit Type | The views show it. The labels still say the old one. |
| Another type for that cabinet | Some dimensions are lost, and the sheets keep their old names. |
| The cabinet is moved or turned | The views stay at the old place. |
| Anything that changes the cut list | A cut list on the sheet keeps its old numbers. |

Run the button again on that cabinet. It says that the sheets are out of date, with two choices: **Make them again** or **Leave them as they are**. A sheet with four views, from before version 0.6, counts as out of date too, and so do sheets with a cut list that has old numbers.

Making them again replaces the views of the cabinet. **Anything you added inside those views is lost.** The sheets keep their numbers, their title blocks, and the texts and views of the project you put on them. Other views of the same assembly on those sheets are removed and not made again. If a second sheet is needed now, it is added. If it is not needed any more, it is deleted, unless you put something on it. One Undo takes it all back.

Good to know:

- A type that has sheets that are up to date does not get more. The first of them opens instead.
- The tool adds its own text and dimension style to the project, such as `Cabinet Sheet 5 mm`. If you change the size in those styles, the next sheets use it. Your own styles stay the same.
- A sheet that you add to the assembly yourself counts as one of its sheets if it has a view of the assembly on it.
- A change from 1 door to 2 is not noticed as out of date. After that, click the cabinet, click **Disassemble**, and run the button again. Disassemble deletes the sheets and the views, with all you added to them. The cabinet stays.
- Deleting only a sheet leaves its views in the project.
- A cabinet in a group, or in an assembly with other elements, can't be used.
- If the drawings do not fit at the smallest scale, the sheets are made anyway, and the tool tells you to use a larger title block.

## How the code works

| File | What it does |
| --- | --- |
| `lib/sgtools/cabinet.py` | The maths, in plain Python without Revit. It reads and checks the sizes. Five lists describe the cabinet: `PLANES`, where each reference plane is measured from another plane, `PANELS`, `SHELVES` and `DOORS`, where each one lies between six planes, and `FORMULAS`, which space the shelves and size the doors. `cut_list` works out the parts to cut from the same lists, and `CUT_PARTS` gives them their names. `panel_material` says which panel gets which material. `dimensions` says which dimensions the 3D preview has, and along which edges of the cabinet they can be drawn. `sheet_dimensions` and `sheet_labels` say which dimensions and labels go in which view of the sheets, and what they should show. `section_cuts`, `cut_marks` and `opening_lines` say where the sections are cut and which lines are drawn, and `on_paper` where a point of the cabinet is in a view. |
| `lib/sgtools/boxview.py` | The maths of looking at boxes from any side, in plain Python: where a point lands on the picture, which panel to draw first, so that the nearer ones cover the others, and where a dimension is never in front of the cabinet. |
| `lib/sgtools/preview.py` | Draws the boxes and dimensions in the window, and turns, zooms and moves them with the mouse. It knows nothing about cabinets, so other tools can use it. |
| `lib/sgtools/millworkrevit.py` | The Revit side. It turns the lists into parameters, formulas, reference planes, labelled dimensions and solids, and locks every face to its plane. It also saves, checks and loads the family file, and makes a type for each size and material. It finds the materials of the project and adds new ones. For the cut list and the sheet, it finds the placed cabinets and reads their types. |
| `lib/sgtools/sheetrevit.py` | Makes the sheets: the assembly, the views, the dimensions, the labels, and their places on the paper. `choose_layout` tries one sheet and two sheets at each scale, the largest scale first. `arrange` gives each label a height at which its arrow can be straight. It compares each dimension with the size it should show, and undoes the sheets if one is wrong. It also finds out whether sheets are out of date, and makes them again. |
| `lib/sgtools/sheettable.py` | Puts the cut list on the sheets. Revit can't count the panels inside one family, so the table is a schedule with a filter that finds nothing, and all its rows are texts in the title part. `free_spot` finds an empty place by trying only places that touch the border or something on the sheet. `write_table` writes the rows, also over old ones. `make_again` takes the table off, lets `sheetrevit.py` make the sheets again, and puts it back. |
| `Base Cabinet.pushbutton/BaseCabinetWindow.xaml` | The layout of the window. |
| `Base Cabinet.pushbutton/script.py` | The button. It shows the window, draws the preview again after each change, asks the questions, and calls the other files in order. |
| `lib/sgtools/countertop.py` | The countertop's maths, in plain Python like `cabinet.py`: its sizes and checks, `PLANES` and `SOLIDS`, the boxes and dimensions of the preview, the cut list, and `over_cabinets`, which works out the length, depth and sink place from a row of cabinets. |
| `lib/sgtools/countertoprevit.py` | The countertop's Revit side. `CountertopBuilder` borrows the plane and link code of the cabinet's builder, and draws the solids with a hole. `measure_sink` measures a real sink, `Row` reads the selected cabinets, and `place_on` places and turns the countertop and the sink on them. `read_older` and `update_older` keep the countertops of version 0.1 as they were. |
| `Countertop.pushbutton/CountertopWindow.xaml` and `script.py` | The window and the button. |
| `lib/sgtools/millworkset.py` | The maths of a whole set, in plain Python. `check` turns what you typed into cabinets and countertops, each with its place measured from the corner, or says what is wrong and where. `group_boxes` makes the boxes of the 3D preview, `Plan` the rectangles of the plan, and `straighten` the direction of side A. |
| `lib/sgtools/millworksetrevit.py` | The Revit side of a set. `Spot` turns a place in the set into a place in the project, and `create` makes the types and places everything as one step for Undo. The families and the placing itself come from `millworkrevit.py` and `countertoprevit.py`. |
| `Millwork Set.pushbutton/MillworkSetWindow.xaml` and `script.py` | The window and the button. |
| `Cut List.pushbutton/CutListWindow.xaml` | The layout of the window. It describes one table and one row, and WPF repeats them for each type and each part. |
| `Cut List.pushbutton/script.py` | The button. It finds the cabinets, shows the window, saves the CSV file, and says what was put on the sheets. |
| `Cabinet Sheet.pushbutton/script.py` | The button. It finds the cabinets, asks the questions, makes the sheets and says what was made. |

A parameter moves a plane through its labelled dimension, and the plane moves the panels locked to it. This is the same as building the family by hand with reference planes, dimensions and the Align tool.

pyRevit remembers these settings for the Base Cabinet button: `family_folder`, `family_date_2027` (one for each Revit version: when the tool last saved or used the family file), and `casework_template` if you had to pick the template by hand. `cabinet_material`, `door_material` and `drawer_box_material` are the names you chose last.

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

23. Select nothing and click Cut List. The window should say how many cabinets the project has, with one table for each type. Compare a few sizes with the cabinet. Click Close.
24. Select two cabinets of one type and click it. Only that type should be listed, with twice the pieces of one cabinet.
25. Click Save CSV and save the file. A green message should say where it is, and the window should stay open. Open it in Excel: each size should be in its own column.
26. Leave that file open in Excel and save over it. A red message should say that the file could not be saved. Close it in Excel and click Save CSV again.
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

39. Select a cabinet and click the button. The first sheet should open. With an A1 title block there should be two, with six drawings together. Compare the dimensions with the sizes of the type.
40. Select nothing and click it. A teal banner should ask for cabinets. Only base cabinets and their assemblies should be clickable. Esc stops the tool.
41. Select two cabinets of one new type and one of another. Each type should get its own sheets, each with its own number.
42. Change Height in Edit Type and run it on that cabinet. It should say that the sheets are out of date. Make them again: they should show the new height, with each arrow in its own part.
43. Move that cabinet and run it again. Choose Leave them as they are: only the first sheet should open. Run it once more and make them again.
44. Write a text on the sheet and another one inside a view, change a size, and make the sheet again. The text on the sheet should stay, the other one should be gone. One Undo should bring it back.
45. Open the second sheet, stay in it, change a size and make the sheets again. The first sheet should open. Do the same from inside a section view.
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

For the sections and the second sheet (Cabinet Sheet 0.6):

59. Look at the sections on the paper. The panels that are cut should be grey with thicker lines, and the arrows straight.
60. In section B the shelf depth should show a decimal, such as 528.3.
61. With two doors, the front should have dashed lines with their points at the outer sides. With one door there should be none.
62. Run it on a cabinet that has a sheet with four views from an earlier version. It should say that the sheet is out of date. Make it again: there should be six drawings, and the old sheet should keep its number.
63. With an A3 title block, all six drawings of a 600 wide cabinet should be on one sheet.
64. Make a cabinet with two sheets much smaller, such as 300 x 500 x 300, and make the sheets again on A1. One sheet should be left.

For the cut list on the sheet (Cut List 0.3, Cabinet Sheet 0.7):

65. Run Cut List on a cabinet without sheets and click Add to sheet. A red message should say to run Cabinet Sheet first.
66. Make its sheets with Cabinet Sheet. Run Cut List again: beside the type it should say `Not yet on A101, A102`. Click Add to sheet, then Close. The sheet with the table should open.
67. Look at the table. The title should say that it is for 1 cabinet, no text should be cut off or on two lines, and the table should touch nothing.
68. Place a second cabinet of that type and run Cut List. The window should count two, and the table on the sheet still one.
69. Move the table on the sheet. Change Width in Edit Type and run Cut List. It should say `with old numbers`. Click Add to sheet: the numbers should be new, and the table should be where you put it.
70. Change Shelf Count and run Cabinet Sheet. It should say that the sheets are out of date. Make them again: the drawings and the table should both be right.
71. Use an A3 title block. The table should get a sheet of its own if it does not fit beside the drawings.
72. Click Undo after Add to sheet. The table should be gone, and nothing else.

For the sink base (Base Cabinet 0.11) and the countertop (Countertop 0.2). Shift+click Base Cabinet once first, so the family file is made again:

73. Tick Sink base. Shelf count and Drawer count should go to 0 and 1 and turn grey, and a teal note should say so. The preview should have no back and no top rails, and a front at the top.
74. Set Door count to 0 with Sink base ticked. A red message should say that a sink base has doors. Untick Sink base: the boxes should be free again.
75. Create a sink base of 900 wide and place it between two other cabinets, all against one wall. In a 3D view: no back, no top rails, no drawer box. The plain cabinets should look as before.
76. Run Cabinet Sheet on the sink base. The front should be labelled FALSE FRONT. Run Cut List: a "False front" row, and no back or top rail.
77. In a project with a countertop from version 0.1, select cabinets and click Countertop, then Create. It should ask to update the family, and then to make the family file again. After Yes twice, the old countertops should have their slab, and their sinks where they were.
78. Select a single cabinet of 600 wide, choose Simple bowl, rectangular, and type 500 for Sink width. The slab must be there, with the hole in it.
79. Select a row with a sink base and click Countertop. Length should be the row's (2100 with 600 + 900 + 600), Depth 600, and Sink a simple rectangular bowl. Click Load a sink from a file... and pick a sink, such as `M_Sink Kitchen-Single` (in Revit's library: Plumbing, Architectural, Fixtures, Sinks). The three sink boxes should be filled and grey. Click Create. Look at it from above and from the side: the real sink should be in the hole, over the sink base, with its rim on the countertop and its tap side at the back.
80. Click Undo once. The countertop and the sink should both be gone. Do step 79 again with a row turned 90 degrees, and with a mirrored row.
81. Click Countertop with nothing selected, choose Simple bowl, round, and click where it goes in a floor plan. Then do the same with a round real sink, such as `M_Sink Vanity-Round`.
82. Choose `M_Sink-Single-2D`, or a toilet. A red message should say why it can't be used, or the sizes should not fit. Select a cabinet and one that faces another way, and click Countertop: it should say that they do not face the same way. Run Cut List with nothing selected: a real sink's "Sink cut-out" row should have the name of the sink under Material.
83. Repeat steps 73 to 82 in an imperial project, and in Revit 2024.
84. Open a floor plan and click Millwork Set. Choose each shape. The plan, the 3D preview and the lengths at the top right should change at once.
85. In the L, click A2 in the plan. It should turn teal in both pictures. Give it a width of 1000, move it, remove it, and click a +. Type `abc` as a width: the pictures turn pale, and after a second a red message says what is wrong.
86. Click Create and click twice, the second time to the right. The set should be there, facing down the screen, with the countertops touching at the corner and no gap or overlap. Everything should be selected. Look at it in 3D.
87. Click Undo once. All of it should be gone.
88. Do step 86 with the second click upwards, and then at an angle. Then place a U and an island.
89. Choose a real sink in the Sink list and place an L. The sink should fill its hole.
90. Run Cut List on the set, and Cabinet Sheet on one of its cabinets.
91. Give the doors another material and place the same set again. The first set should not change.
92. Press Esc at the first click, and then at the second. Nothing should be placed, and the teal banner should go away.
93. Click the button in a section or a 3D view: it should ask for a floor plan. Repeat steps 84 to 89 in an imperial project, and in Revit 2024.

Steps 84 to 93 have not been done in Revit yet.

In Revit 2027, steps 49 to 52 and 55 to 57 were done by hand (in step 55 the saved file was not checked). The question about the old family file (step 58) came in the project of step 49. Steps 53 and 54 were only run by a script, and in Revit 2024 so were all of them except step 58, which was not run there.

Cabinet Sheet 0.6 was used by hand in Revit 2027. Also in Revit 2027, a script with stand-ins for the clicks made sheets on A0 to A4, made them again, and tried an imperial project.

With Cabinet Sheet 0.4, step 42 was done in Revit 2027. With version 0.3, step 39 was done in Revit 2024 and 2027. Making sheets, making them again (also after moving or turning the cabinet) and an imperial project were tested in Revit 2027 by a script, with stand-ins for the clicks.

Cut List 0.3 and Cabinet Sheet 0.7 were used by hand in Revit 2027. Also in Revit 2027, a script with stand-ins for the clicks put tables on A0 to A4 sheets and in an imperial project, updated them, and made the sheets again.

With Cut List 0.1, which had no window of its own, the list was shown in Revit 2024 and 2027 (step 23), and saved in Revit 2027 (step 25). Steps 24, 26, 28 and 29 were only run in an automated test, with stand-ins for the clicks. Step 27 has not been tried yet.

With Base Cabinet 0.7, steps 30 to 34 were done in Revit 2024 and 2027.

With Base Cabinet 0.8, steps 34 to 38 were done in Revit 2024 and 2027.

With Base Cabinet 0.6, these were done in Revit 2024 and 2027: updating a project from an earlier version (step 8), and placing cabinets with 0, 1 and 2 doors. Step 22 was done in Revit 2027, in the project of step 8. With version 0.5, steps 18 to 20 were done in Revit 2024 (in step 19 only Use it). In Revit 2027, making the family file and steps 11 and 21 were done. The other steps were last done with earlier versions.

## If it fails

- **The button is missing, or a module is not found:** reload pyRevit.
- **"The Metric Casework template was not found":** check File > Options > File Locations > Default path for family template files.
- **"The family could not be made":** click Show details. The usual cause is a save folder that can't be written to. Pick another one with Change.
- **"The file could not be saved" (Cut List):** the old file is usually still open in Excel. Close it there and click Save CSV again.
- **A type "does not fit on" its sheet (Cut List):** a long material name can make the table wider than an A4 sheet. Use a larger title block, or a shorter name.
- **A type "is not changed, because something went wrong" (Cut List):** the reason is behind it. Nothing was changed for that type.
- **A cabinet "has no sheet, because something went wrong", or "the old drawings are still there, because something went wrong" (Cabinet Sheet):** click Show details for the reason. Nothing was changed for that cabinet.
- **Revit says "References ... are no longer parallel" while the family is updated:** this was seen when the parts of a family had other internal numbers than the family in the project. It may still happen in a project with cabinet sheets that was made in an older Revit and then upgraded, which was not tested. Click Cancel, and keep that project on its old family.
- **"The family file is open in Revit":** save and close `Base Cabinet.rfa` (or `Countertop.rfa`), then run the button again.
- **Revit says it can't make the countertop after a change in Edit Type or Properties:** the cut-out runs off the countertop. The formulas keep it 50 mm from the edges, but not if it is larger than the countertop. Change Length, Depth, Sink Width or Sink Depth so it fits.
- **The hole is larger or smaller than the sink:** the size of the sink was changed after Create, for example its Width in Edit Type. The hole keeps the size it was made with. Change the sink back, or delete both and run the button again.
- **"Revit could not place the set":** nothing was placed. Click Show details for the reason.
- **"Revit left out the slab of the countertop":** nothing was placed. Please write down the sizes you typed: this should not happen.
