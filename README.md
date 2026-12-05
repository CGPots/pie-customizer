# Pie Customizer

**1.1.6** — native eight-position menus.
See the [release notes](next_release/RELEASE_NOTES.md) and
[validation report](next_release/VALIDATION_1.1.6.md). The twelve-button experiment
is retained in the source tree but disabled and excluded from the stable package.

Build custom pie menus with any Blender buttons you need.

Author: `cgPots`. License: `GPL-3.0-or-later`.

## Pie Customizer 1.1.6

Active-state highlighting, chained pie menus, compatible Blender panels, shortcut
clearing, reliable menu renaming and a compact eight-button editor. Preferences
no longer trigger redundant redraws. Side of Active is searchable by its menu name.

## Features

- Create and manage multiple custom pie menus.
- Assign a Blender shortcut to each menu through `wm.call_menu_pie`.
- Quickly add supported operators and properties from the
  `Add to Pie Customizer` entry in Blender's button context menu.
- Capture workspace tools from the left toolbar with their concrete Blender
  name and native icon across the 3D View, Image, Node, and Sequencer editors.
- Use a neutral node icon as the initial Quick Add suggestion for uncatalogued
  Node Editor operators, then replace it with any built-in icon if desired.
- Name Quick Add node actions after their concrete Blender node type instead of
  the generic `Add Node` operator label.
- Name sculpt and paint brush actions after the selected brush, suggest the
  matching Blender mode icon, and show a brush-specific tooltip in pie menus.
- Choose `Press`, `Release`, `Click`, `Double Click`, or `Drag` as the shortcut
  trigger and reassign the key combination from a compact dialog.
- Choose whether each shortcut works in the `3D View`, the `Node Editor`, or
  both with the same key combination.
- Open Pie Customizer settings from the bottom of the Node Editor's right-click
  context menu.
- Open Pie Customizer settings or add the current brush directly from Sculpt's
  right-click panel. Brush profiles preserve the effective size, strength,
  pressure toggles, Auto Smooth, and other settings visible for that brush.
- Add individual Sculpt Brush Settings controls such as Size, Strength,
  Hardness, Auto Smooth, Normal Weight, Size Unit, and supported checkboxes
  through each control's standard right-click menu.
- Add Sculpt Symmetry and Sculpt Options controls through the same right-click
  menu, including the main header's X/Y/Z toggles, popover Mirror controls,
  Lock/Tiling/Feather, full XYZ Radial and Tile Offset snapshots, Symmetrize
  settings, and viewport update options.
- Save per-button Voxel Remesh settings such as Voxel Size, Adaptivity, Fix
  Poles, Preserve Volume, and Preserve Attributes through `Parameters`.
  Dynamic Topology and Symmetrize buttons expose their useful detail,
  direction, and merge settings in the same way.
- Open a compact Voxel Remesh parameter window before the operation runs.
  Saved per-button values are prefilled, while unset values come from the
  active Mesh's current Remesh settings.
- Configure all eight standard pie directions.
- View nested custom menus as a clean, indented hierarchy. A shared submenu can
  appear under multiple parents while remaining one synchronized menu.
- Browse and search Blender's built-in icons with the same compact, paged picker
  in settings and Quick Add, with automatic icon suggestions before selection.
- Use the automatic English interface or Russian translation based on Blender's
  interface language.
- Add operator, property, menu, panel, custom pie, or separator slots.
- Highlight supported active modes, viewport shading and on/off controls.
- Clear a shortcut without deleting its menu.
- Import and export menu presets as JSON.
- Validate imported Property actions against supported Blender RNA roots and
  reject Preferences or arbitrary Python-attribute traversal.
- Discover registered operators from Blender and enabled add-ons automatically.
- Use 125 ready-made 3D View controls for overlays, gizmos, panels, shading,
  object visibility, transforms, and snapping.
- Search by name, description, or technical operator ID, with sections and
  paged results.
- Browse dedicated Popular, Recent, Favorites, Sculpting, Painting, and Nodes
  sections.
- Configure common operator parameters such as numbers, strings, toggles, and
  enum values.
- Use ready-made actions for transform orientation, pivot point, proportional
  editing falloff, object and selection modes, axis views, shading, Origin,
  Convert, Merge, Delete, and Empty types.
- Use the combined `Mirror X from Cursor + Clean Seam` action to create an
  `mrr` Plain Axes Empty at the 3D Cursor, use it as the Mirror Object, clean
  the center seam, and add an X Mirror modifier with Merge and Clipping.
- Search the brushes available in the current Blender version. Blender 4.2 uses
  its available built-in brush tools, while Blender 4.3 and newer use the
  bundled Essentials assets. Sculpt brushes use Blender's `SCULPTMODE_HLT`
  icon. Generic brush names and earlier automatic icons are repaired without
  replacing custom labels or icons.
- Keep Shader Editor, Geometry Nodes, and Compositor actions in a dedicated
  Nodes section instead of mixing them with general view commands.
- Search the built-in node types exposed by Blender's `Shift+A` menus and add
  them directly to pie slots. The catalog is generated for the current Blender
  version across Geometry, Shader, Compositor, and Texture node trees.

User-created node groups and asset-library node groups remain file- or
library-specific and are not included in this portable built-in-node catalog.

## Installation

Pie Customizer supports Blender 4.2 and newer. Version 1.1.6 was tested on
macOS ARM64 with Blender 4.2.21 LTS, 4.5.11 LTS, and 5.3.0 Release Candidate.
See the [1.1.6 validation report](next_release/VALIDATION_1.1.6.md) for coverage
and limitations.

Download a published extension ZIP from [GitHub Releases](https://github.com/CGPots/pie-customizer/releases).
The latest stable release is [1.1.6](https://github.com/CGPots/pie-customizer/releases/tag/v1.1.6).
Download `pie_customizer-1.1.6.zip` from its assets. Developers can also build
the extension from this source tree with `python3 tools/build_release.py`.

In Blender, open `Edit > Preferences > Add-ons`, choose `Install from Disk...`,
and select the ZIP without unpacking it.

The add-on follows Blender's interface language. Russian Blender uses the
Russian translation; all other languages use English.

After changing menus, click `Apply` in the add-on preferences to rebuild the
menu classes and shortcuts.

## Getting Started

1. In the `Pie Menus` section, click `New Menu`.
2. Each row is a separate pie menu. Click `New Menu` again to create another.
3. Click the shortcut shown to the right of the menu name, choose where it
   works, choose a trigger, and reassign the key combination if needed.
4. In `Buttons in Selected Menu`, select a direction and choose an action from
   the catalog.
5. Click `Apply`.

To add a supported Blender button faster, right-click it and choose
`Add to Pie Customizer`. Select the menu, value, icon, and direction, then
confirm. An occupied direction is replaced only after explicit confirmation.

The menu list is empty on first launch. Every new menu starts with eight empty
directions, so you can build your own layout without removing demo actions.

Use `Custom Command` to enter an operator, property, or menu manually. JSON
preset import and export are available in the `Advanced` section.

## Action Catalog

The catalog includes these modes:

- `Popular` — a short curated set of useful actions with ready-made settings.
- `Search` — operators from `bpy.ops`, enabled add-ons, and built-in Blender UI
  controls.
- `Recent` — operators recently used in the current Blender window.
- `Favorites` — actions marked with the heart button.
- `Nested Menu` — assign another custom pie menu to the selected direction.
- `Custom Command` — enter an operator, property, or menu manually.

When an operator has editable arguments, a `Parameters` button appears. Regular
parameters are enabled with a checkbox. Boolean arguments use one clear choice:
`Default`, `Enabled`, or `Disabled`. `Default` omits the argument and preserves
Blender's standard behavior. Ready-made property toggles run immediately and do
not need a parameters dialog.

The ready-made `Voxel Remesh`, `Dynamic Topology`, and `Symmetrize` actions also
have a `Parameters` button. Only enabled values are saved in the action; values
left at `Default` continue to use the current Sculpt settings in Blender.
Choosing `Voxel Remesh` from a pie opens those values in a compact confirmation
window before the mesh is changed.

Inside `Search`, switch to `Sections` to browse human-readable categories
without knowing the exact command name. Sculpt operators stay in `Sculpting`,
Paint and Grease Pencil actions stay in `Painting`, and node editor operations
stay in `Nodes`. Results show twelve actions per page. The complete technical
`bpy.ops` module filter is available behind the filter icon.

Search covers operator names, Popular actions, English and Russian labels,
available enum values, and built-in brushes for the current Blender version.
It remains global: a Sculpting action can be found without opening the
Sculpting section first. Exact and visible-name matches appear first, followed
by results ranked by the current mode, favorites, and recent actions. Fuzzy
matching is used only when regular matches do not fill a page. Queries that
contain a dot prioritize exact technical operator IDs and their prefixes.
Description and fuzzy matches are marked in the result list.

Some operators require a specific editor, mode, or selection. The catalog lists
registered actions, while Blender validates whether each action can run in the
current context.

Catalog assignment takes two clicks: select a pie direction, then select an
action. Blender's Preferences UI does not provide reliable drag-and-drop between
arbitrary controls, so click-based assignment is more predictable.

Blender's native pie layout has eight directions. To add more actions, create a
second menu and assign it as a custom pie button to open another circular menu
with a Back action. Child menus do not need their own shortcuts. Regular nested
menus can still open as compact lists. Nested levels can continue further.

Test shortcuts in the editor selected in `Shortcut Area`. While the Preferences
window is focused, the target editor keymap may not receive the event. Press
modifiers and the main key together, for example `Alt+1`; Pie Customizer stores
the complete combination.

## Implementation Notes

Pie Customizer uses Blender's native API. Dynamic `bpy.types.Menu` classes draw
their content through `layout.menu_pie()`, and shortcuts open them through
`wm.call_menu_pie`.

`Better Pie Menus v0.5.3` uses a similar foundation for its menu builder: menu
data is stored in add-on preferences, menu classes are generated dynamically,
and shortcuts are registered in `keyconfigs.addon`. Pie Customizer keeps this
architecture compact so the action editor can grow without unnecessary
complexity.

## Support

Report bugs or suggest improvements through
[GitHub Issues](https://github.com/CGPots/pie-customizer/issues). Include your
Blender version, operating system, reproduction steps, and a screenshot or
complete error message when available.
