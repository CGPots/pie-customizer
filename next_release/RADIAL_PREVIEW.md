> Archived experiment: alpha.21. Not included in stable 1.1.6.

# Pie Customizer 1.1.6-alpha.21 — experimental 12-button ring

This local test build uses compact rounded rectangular buttons around the cursor
in the **3D View**, with open space between them. Nested rings have a Back button in the center. The buttons follow the native
pie-menu theme, widget font size and corner roundness, with left-aligned labels. It also contains
the editor improvements from earlier alphas. It has not been published.

## Try the demo

1. Install `dist/pie_customizer-1.1.6-alpha.21.zip` through Blender's Install from Disk.
2. Put the pointer over a reasonably large 3D View.
3. Press **F3**, search for **Pie Customizer: 12 Button Demo**, and run it.
4. Move the pointer over a button and click. **Esc**, right-click outside the
   buttons, or clicking outside the ring cancels. A root ring has an empty center
   that also cancels. Right-click a button to edit it; a nested ring has a central
   **Back** button. Releasing the opening key does nothing.

The demo creates one editable menu with twelve view commands, including view
axes, perspective, shading and overlays. Running it again reopens that menu. Untouched demo actions from older alphas
receive their default icons once; custom icons and actions are preserved.
It does not assign a shortcut automatically. The demo changes viewport settings
when its actions are clicked; it is not an inert preview.

## Rearrange in Preferences

Click the pencil in the center of the experimental circle in Preferences. This
opens the circular editor inside the same Preferences window. Click to select a
button, drag it to another position to move/swap, or use **+** to add an empty
position (up to twelve). Drop onto an empty cell to move, or onto an occupied cell to swap.

**Edit** or right-click opens button settings and returns to the circle after OK
or Cancel. **Remove** deletes a position. **Undo** or Ctrl/Cmd+Z undoes the latest
transfer. **Done** or Esc returns to the ordinary Preferences layout; Esc during
a drag only cancels that gesture. The editor never runs a configured action.

The working 3D View menu has no drag editing or + control. Click Apply in
Preferences after arranging; preference saving follows Blender's own settings.

## Use your own actions

In the Pie Customizer preferences, select a menu and choose **Experimental · 12**
from the selector directly beside **Buttons in Selected Menu**.
The editor arranges buttons around an open center, without angle labels.
New empty menus start with **+** only. Click it to add a position, up to twelve,
then choose an action from the catalog. Assigned actions from older menus remain
visible. Clearing a position removes it from the ring; manually added empty
positions persist in saved preferences and JSON presets. Adding or removing a cell
redistributes all visible cells evenly around the ring, preserving their clockwise order.
The pencil opens the circular editor with mouse dragging and button settings.
Assign actions from the existing catalog, or use Quick Add on Blender buttons.
Copy, move and swap support all twelve positions.

Assign a 3D View shortcut and click **Apply**, or return to the viewport and run
**F3 → Pie Customizer: Open 12 Button Menu** to open the selected menu.
Blender's Save Preferences/Auto-Save controls persistence to disk separately.

Switching back to **Native · 8** hides the four extra positions without deleting
their actions. Enabling twelve buttons again restores them. With all twelve cells visible, cardinal positions
stay in place and the original diagonals shift by 15 degrees; fewer cells use evenly spaced angles. JSON
export/import and menu duplication preserve all twelve actions and the layout.
Older stable builds only understand eight positions: presets containing twelve
buttons require this alpha to retain all actions.

## Current limits

- Custom rendering is limited to the 3D View. Use native menus in Node and
  Image editors. Use a 3D View shortcut context for the ring.
- The menu shows single-line text buttons using Blender’s pie-menu theme.
  Assigned icons appear to the left of the text; NONE leaves no icon gap.
  Hover and pressed states follow that theme; there is no embossed drop shadow.
  Built-in icon artwork is bundled offline from Blender 4.5; names not present
  in that bundle display a question mark. Toolbar icons use the running Blender's
  geometry files, with the assigned built-in icon as fallback.
- Selection requires a mouse click. Gesture selection on key release and
  keyboard number selection are not implemented.
- Empty and disabled positions remain visible but cannot execute.
- Long labels are shortened on their buttons and shown below the menu on hover.
  The menu route and a right-click editing hint appear below the ring.
  The preview reminder replaces that hint in an inert preview.
  Button widths adapt to text, and the layout reserves room for these captions.
- A small viewport reports that it needs more space; resizing or leaving the
  window closes an open ring. The menu fits within the viewport edges.

## Validation

Unit tests cover button hit detection, gaps, non-overlap, viewport fitting, preset preservation,
and transfer/undo from the twelfth position to a native menu. Blender checks
cover RNA registration, the editor, shortcut routing, round-trip import,
mode switching, duplication, unregister/re-register, and native behavior.
An isolated GUI check renders a screenshot and exercises modal selection,
preview isolation, all twelve demo commands and an interactive transform.
