# Pie Customizer 1.1.6

## Improvements

- Active buttons now use Blender's theme highlight for object modes, viewport shading and supported on/off controls, including Overlays, Snap and X-Ray. State follows the current editor, including changes made outside the pie menu.
- Open another custom pie directly from a button. Build menu chains without assigning a shortcut to every child. Nested pies include a Back action.
- Add compatible Blender panels from different editors, including registered add-on panels. Search by title or panel ID. Panels open in their matching editor and respect their availability conditions.
- Find **Side of Active** using its menu name, **Select Axis**, or `mesh.select_axis`.
- Copy, move and swap complete buttons, retaining names, icons and parameters. Undo the last transfer.
- Keep the compact eight-button editor on the left and the selected button's settings on the right. Apply stays directly below the menu list.

## Fixes

- Removed redundant Preferences updates that caused slowdowns while testing menus with Preferences open.
- Added shortcut clearing without deleting the menu or affecting other shortcuts.
- Fixed menu titles and automatic submenu labels after renaming. Custom labels are preserved; Apply refreshes registered titles.
- Distinguished identically named legacy brushes by mode in Blender 4.2 command search.
- Aligned the icon selector and clarified the Copy, Move and Swap tooltips.

## Notes

This release uses native eight-position pies. The experimental twelve-button ring and its editor are not included. Existing menus and JSON presets from 1.1.5 are supported.

Highlighting recognizes supported modes and Boolean/enum property actions; arbitrary operators and brush selection are not automatically highlighted. Third-party panels may require context that is unavailable in a standalone popup. Apply refreshes menus and shortcuts; saving preferences still follows Blender's Save Preferences/Auto-Save setting.
