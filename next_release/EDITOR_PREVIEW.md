> Archived alpha experiment. Preview and this layout are not included in 1.1.6.

# Pie Customizer 1.1.6-alpha.1 — editor preview

This is a local test build, not a published release. Version 1.1.5 and its
published ZIP remain unchanged. The Figma editor concept is adapted to native
Blender controls rather than a custom-drawn UI.

## Added

- Eight labeled directions and a separate inspector for the selected button.
  In narrow Preferences windows, the inspector stacks below the grid.
- Copy, move and swap buttons within a menu or between menus. Complete actions
  retain custom names, icons, toolbar icons, parameters and enabled state.
- Explicit confirmation before copy/move replaces an occupied position. The
  dialog shows the resulting positions before confirmation.
- Undo for the last transfer, available only while both involved positions
  still match the result. It never undoes scene edits or overwrites later edits.
- Safe native pie preview from Preferences. Clicking a preview item does not
  execute operators, change properties or open the configured nested menu.
- Pending/applied registration status and an Apply button below the editor.
- English and Russian labels; existing catalog navigation is retained.

## Important behavior

Apply refreshes registered menus and shortcuts. Existing menus read button
settings live, so this is not a draft buffer. Applied does not mean preferences
have been saved to disk; Blender's Save Preferences/Auto-Save remains separate.

Preview displays disabled assigned buttons in grey and hides empty positions.
It checks layout, not command availability in a Blender mode. Real menus hide
disabled buttons. Copying a nested-menu action keeps a link to the same menu;
it does not duplicate the referenced menu. Direct self-links are rejected.

## Try it safely

1. Export your current Pie Customizer preset before installing the alpha.
2. Install `dist/pie_customizer-1.1.6-alpha.1.zip` using Install from Disk.
3. Open Pie Customizer preferences and select a menu and direction.
4. Try Copy to…, Move to… or Swap with…, then Undo before any subsequent edit.
5. Use Preview and check the eight positions; no scene command will run.
6. Click Apply to refresh menus and shortcuts.

The stable 1.1.5 package can be reinstalled if you want to return to the released
editor. No new preset schema is required by this alpha.
