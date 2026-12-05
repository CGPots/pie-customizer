## Pie Customizer 1.1.6-alpha.21 — native editor layout

- Keep the eight-button grid on the left and the selected button settings on the right (45/55 split).
- Remove the eight/twelve layout selector and its old options popup from Preferences. New menus use the existing native eight-button default. Retain experimental actions in saved data.

## Pie Customizer 1.1.6-alpha.20 — simpler context menus

- Remove Edit Pie Menu from the viewport and node editor context menus. Keep the settings shortcut.

# 1.1.6-alpha.19 — active buttons in native menus

- Highlight active object modes, viewport shading, and Boolean toggles using Blender's theme selection color in native pies and list submenus.
- Read the current context on every draw, including changes made outside Pie Customizer. Recognize property actions, mode setters/toggles, context Boolean/enum setters, context toggles, and X-Ray's wireframe/solid/pose state.
- Preserve labels, icons, actions and presets. Unsupported commands remain neutral; no state-detection operator runs while drawing. Brush selection is outside this change.

Validated in Blender 5.3.0 RC: state checks, separate viewport contexts, malformed or unavailable properties, native UI screenshots, and execution of a toggle through the pie. Latest changes still need compatibility checks in 4.2/4.5 before a stable release.

# 1.1.6-alpha.18

- Redistribute experimental buttons around the ring whenever a cell is added or removed, in Preferences and the circular editor.
- Use the same count-based angles in the working menu. Keep stored actions, slot IDs, and clockwise order intact.
- Drag to an existing empty cell to move, or an occupied cell to swap. Use + to add an empty cell.

## Pie Customizer 1.1.6-alpha.17 — oval Preferences layout

- Give the experimental Preferences circle a smoother oval outline: one button
  at the top and bottom, with gradually inset diagonal pairs. Keep equal button
  widths, existing positions, icons and central add/edit controls.

## Pie Customizer 1.1.6-alpha.16 — circular editor in Preferences

- Open a dedicated circular editor inside the Preferences window using the
  pencil in the center of the experimental ring. No 3D View is needed.
- Click to select, drag to move/swap, + to add, Edit to configure, Remove to
  delete a position, Undo to reverse a transfer, Done/Esc to return to settings.
  Editing a button returns to the circle after both OK and Cancel.
- Remove drag editing and the + control from the working 3D View menu.
  Its normal clicks keep running actions; the Preferences editor never does.

## Pie Customizer 1.1.6-alpha.15 — drag buttons in the twelve-button ring

- Drag an assigned button directly in the experimental viewport ring: an empty
  destination moves it; an occupied destination swaps both complete actions.
  Disabled actions and custom icons move with their settings.
- Show the dragged button beneath the pointer and highlight the destination.
  Clicking still runs an action; dragging never runs it, even when dropped back
  on the source. Outside drops and Esc/right-click cancel the drag.
- Keep the ring open after a transfer. Ctrl/Cmd+Z undoes its last transfer;
  the existing Undo beside Apply in Preferences also works. Changes remain
  pending for Apply; Blender preference saving controls persistence to disk.
- Protect source and destination against concurrent changes during a drag.
- Start empty experimental menus with a central +. Add zero to twelve visible
  positions one at a time; assigned actions from older menus remain visible.
  Empty positions added with + survive presets, duplication and preference saves.
  Clear removes a position; hidden empty positions appear as targets while dragging.
- Arrange the experimental Preferences buttons around an open center, with no
  angle labels. Put the layout selector directly in the section header in place
  of the gear menu. Preserve the native eight-button arrangement.

## Pie Customizer 1.1.6-alpha.14 — restore section spacing

- Restore the larger gap before the command catalog from 1.1.5, keeping the
  tighter spacing inside action groups and the distinct main-section spacing.
- Restore the short gap before Apply and the small gap before its help text.
  The compact toolbar and grid remain in place.

## Pie Customizer 1.1.6-alpha.13 — button toolbar and clear transfer hints

- Keep button details on one line: unlabeled Enabled checkbox, a small gap,
  icon and label, then Copy, Move, Swap and Clear. Parameters remain below.
- Give Copy, Move and Swap distinct English/Russian tooltips explaining what
  happens to the source and destination. Move describes the explicit replacement
  confirmation; Swap explains the empty-position case.

## Pie Customizer 1.1.6-alpha.12 — simpler button details

- Remove the redundant direction heading and edit-mode icon above button details.
  The selected position remains highlighted in the grid. Enabled now sits beside
  the button name and icon, removing the extra header row.

## Pie Customizer 1.1.6-alpha.11 — compact Preferences

- Return the full-width Apply button directly below the menu list, with its
  original short explanation. Remove the large status block below the editor.
- Restore a compact native eight-button grid: no separate direction labels,
  no plus icons on empty positions, and a direction arrow in the center.
- Remove Preview from Preferences and the repeated selected-menu heading.
  Move the eight/twelve-button layout choice into the gear menu beside
  Buttons in Selected Menu. Existing twelve-button menus retain every action.
- Remove the box and redundant heading around an empty slot. Keep only the
  catalog hint. Assigned slots retain label/icon editing, Enabled, parameters,
  and a compact toolbar for copy, move, swap and clear.
- Reduce the empty space before the command catalog. Undo of a slot transfer
  remains available beside Apply when there is a transfer to undo.

Validation: 188 unit tests and Ruff; Blender editor integration checks for
explicit menu targets, transfer operations and icon routing. Visual checks in
Blender 5.3.0 RC cover empty/assigned menus, the layout menu and twelve slots.
This is an experimental local build; menu contents and shortcuts are unchanged.

## Pie Customizer 1.1.6-alpha.10 — aligned icon selector

- Align the icon selector with the other fields in Edit Pie Button while keeping
  Enabled beside it. The label now uses the full dialog's label column instead
  of a fraction of the shortened icon row. No action or icon data changes.

## Pie Customizer 1.1.6-alpha.9 — command search in the button editor

- Add **Find Command** to the small **Edit Pie Button** dialog. It searches the
  shared Preferences command catalog by name or operator ID, including curated
  variants, properties, nodes and brush actions. Side of Active / Select Axis
  aliases and the catalog's Russian/English search terms remain available.
- Selecting a result fills the draft's label, icon, action type, command and run
  mode, and enables the button. You can adjust those fields before pressing OK.
  Commands distinguish actions with identical captions in the result list.
- Selection never executes an action or changes the saved button. OK applies;
  Cancel discards the draft. The native search popup stays inside the editor.
  Temporary search data is cleared on completion, cancellation or add-on removal.
- Retain the target-menu picker for Pie/List links and manual command editing.
  Panel discovery and the full category browser remain in Preferences.

Try it: **F3 → Edit Pie Menu → choose a menu → choose a button → Find Command**.
Type **Side of Active** or **UV Sphere**, choose a result, then press **OK**.
For a twelve-button ring, right-click its button to open the same editor.
Saving to disk still follows Blender's Auto-Save Preferences / Save Preferences.

Validation: 188 unit tests and Ruff, Blender background checks for draft isolation,
search aliases, missing commands, rollback and duplicate labels. A real GUI test
enters Side of Active and UV Sphere, selects results with the keyboard, cancels
one edit and applies another, verifies no action ran and confirms draft cleanup.
The built ZIP passes extension validation and extension-namespace loading.

This is a local experimental build tested in Blender 5.3.0 RC. The new search UI
has not yet been retested in 4.2/4.5 LTS.

## Pie Customizer 1.1.6-alpha.8 — navigation and quick button editing

- Show the route (for example **Tools › Add Object**) when opening another custom
  pie. Returning to an ancestor trims the route, including explicit return links;
  opening a pie directly starts a fresh route. History belongs to each invocation.
- Add **Back** automatically to nested native pies. It uses an empty position,
  preferring the bottom. If all eight positions are assigned, it appears below
  the bottom-right action. Assigned actions and saved menu configurations stay intact.
  An existing enabled Pie link to the parent suppresses the automatic native Back.
- Nested twelve-button rings have a central Back button and show the route below
  the ring. Right-clicking a ring button opens its editor; right-clicking outside
  the buttons still cancels. Empty and disabled buttons can also be edited.
- Add **F3 → Edit Pie Menu** and an entry in the viewport/node context menus.
  Choose a menu, then a button in an inert editing view. This works with native
  pies, where ordinary right-click closes the pie. The twelve-position selector
  uses a compact grid when opened through this command.
- The dialog edits label, icon, enabled state, action type, command and run mode;
  Pie/List actions include a target-menu picker. OK applies the change immediately.
  Cancel keeps the original button. The editor never executes the button's action.
  Concurrent changes reject an outdated dialog; failed application rolls back.
  Toolbar icon metadata is preserved unless the built-in icon is changed.

The complete action catalog remains in Preferences. Auto-Save Preferences / Save
Preferences controls persistence to disk. These features are an experimental local
build and have not been published.

Validation: 188 unit tests and Ruff; Blender 5.3.0 RC regression checks for editing,
missing commands, stale dialogs, rollback, shortcut clearing, renaming, panels,
preview isolation and radial registration. An isolated UI scenario exercises native
Back, a full eight-action child, cancelled/applied edits, radial right-click editing
and radial Back. Compatibility of these new changes with 4.2/4.5 is not yet retested.

## Pie Customizer 1.1.6-alpha.7 — pie chains and panels across editors

- Add a **Pie Menu** action type and **Nested Menu → Open as: Pie / List**.
  Pie buttons close their current menu, then open the target at the cursor.
  Chains can include native eight-button pies, experimental twelve-button rings
  in 3D View, and explicit return buttons. Child menus need no shortcut.
- Keep existing native Menu actions as lists. The ring now also honors List;
  change an old ring submenu button to Pie when a circular submenu is wanted.
- Preserve Pie links through renaming, hierarchy display, presets and transfers.
  Shared hierarchy branches expand once to keep return links from multiplying rows.
  Disabled or unavailable targets are rejected, and pending popups are cancelled
  on file loading or add-on removal.
- Index **Side of Active**, **Select Axis** and **mesh.select_axis** as names of
  the same operator. The catalog displays Blender's menu caption, Side of Active;
  existing favorites with the old caption remain searchable.
- Expand **Blender Panels** to 13 editor filters, with registered add-on panels
  discovered automatically. Search accepts panel titles, IDs and editor names.
  Sidebar, header, toolbar and ordinary Properties panels are included;
  instanced list panels and operator-specific Tool Properties are excluded.
- Validate the panel's editor and its own/parent polls before opening it.
  Panels use the current editor; this feature does not switch editors or move
  Properties panels into the 3D View. Some third-party panels may require
  additional context and are not guaranteed to support standalone popups.

To create Tools → Add Object: select a Tools slot, choose **Nested Menu**, select
**Pie**, click **Add Object**, then **Apply**. To convert an existing list button,
select its slot and assign the same target with **Pie** selected.

Panel examples: NODE_PT_overlay (Node Editor), IMAGE_PT_uv_cursor (UV editing),
RENDER_PT_format (Properties), TEXT_PT_properties (Text Editor), GRAPH_PT_snapping
(Graph Editor), and SEQUENCER_PT_snapping (Video Sequencer). The remaining filters
cover 3D View, Dope Sheet/Timeline, NLA, Movie Clip, Outliner, File/Asset Browser
and Preferences. Availability depends on Blender version, engine, mode, active
object and installed add-ons.

This is a local experimental build. Earlier versions do not understand Pie actions.

Validation: 182 unit tests; regression and GUI scenarios in Blender 4.2.21 LTS,
4.5.11 LTS and 5.3.0 RC. The UI scenario follows three native pies through a final
mesh action, enters a twelve-button child and returns to its native parent, then
opens six representative editor panels. Catalog controls were also rendered.
The extension ZIP passed Blender validation and extension-namespace loading.
These checks used disposable settings and did not save user preferences.

Reference: Blender's [Panel API](https://docs.blender.org/api/5.2/bpy.types.Panel.html)
describes the editor/region metadata used for panel discovery.

## Pie Customizer 1.1.6-alpha.6 — Preferences fixes and panel actions

- Stop redundant hierarchy-selection writes during Preferences drawing. In an
  isolated Blender 4.5 test, idle draw callbacks fell from 597 to 1 over five seconds.
- Add an X beside assigned shortcuts and a Clear Shortcut button in Shortcut Settings.
  Clearing immediately removes that menu's bindings in all assigned editors, retaining
  the menu, other menus' bindings and unrelated shortcuts.
- Renaming a menu now updates referring buttons whose labels matched the old name.
  Custom button labels are preserved. Apply refreshes native cached menu titles.
- Add a 3D View Panels source with search by panel name or identifier, including
  registered third-party panels, and a Panel action type for custom commands.
  Buttons open Blender's native panel popup near the cursor after the pie closes.
- Panel actions round-trip through presets, copy/move/swap and inert previews.
  Missing panels, unsupported editors and failed panel polls produce a warning.

Panel example: choose a slot, select **3D View Panels**, search **3D Cursor**
(or `VIEW3D_PT_view3d_cursor`), assign it, click Apply, then open the pie in 3D View.
Only registered 3D View sidebar/header panels are included. Availability depends
on the active object, mode and the panel's add-on; not all third-party panels are
suitable for popup use. Old releases do not understand the new Panel action type.

This is a local test build, including the earlier editor and 12-button experiments.
The Side of Active search alias and pie-to-pie submenu option are separate follow-ups.

Validation: 179 unit tests; regression checks in Blender 4.2.21 LTS, 4.5.11 LTS
and 5.3.0 RC; native/radial popup UI checks; editor, shortcut and slot-transfer
smoke tests; extension ZIP validation and loading under the extension namespace.
All Blender checks used disposable settings without saving user preferences.

## Pie Customizer 1.1.6-alpha.5 — icons in the experimental ring

- Draw assigned Blender icons and native toolbar icons to the left of labels.
- Account for icon width when sizing buttons and truncating long labels;
  respect NONE and dim icons on disabled buttons.
- Give the demo view/shading icons, including untouched demo slots from earlier alphas.
- Bundle the Blender 4.5 SVG artwork and offline renderings; no network access
  or scene image datablocks are needed. Unknown artwork uses a question mark.

See [radial preview instructions](RADIAL_PREVIEW.md). Local test build only.

## Pie Customizer 1.1.6-alpha.4 — native Blender pie styling

- Use the current Blender pie-menu theme instead of toolbar-button colors.
- Use Blender's widget font size, left-aligned labels, theme corner roundness,
  native hover/pressed colors and a subtle outline without an embossed shadow.
- Remove permanent menu captions; retain the preview notice and truncated-label
  hint only when relevant. Twelve positions and action behavior are unchanged.
- Compared the rendered result against a real native pie in Blender 5.2.

See [radial preview instructions](RADIAL_PREVIEW.md). Local test build only.

## Pie Customizer 1.1.6-alpha.3 — rectangular radial buttons

- Replaced wedge-shaped sectors with compact rounded rectangular buttons.
- Kept the center and spaces between buttons transparent and non-interactive.
- Matched button colors to the current Blender theme and moved hints below the menu.
- Added text-based button widths, long-label truncation, non-overlapping placement
  and accurate button hit testing. All twelve actions and presets are preserved.

See [radial preview instructions](RADIAL_PREVIEW.md). This is a local test build.

## Pie Customizer 1.1.6-alpha.2 — unreleased 12-button experiment

- Added an optional twelve-button ring in the 3D View, with hover highlighting,
  click selection, cancellation and viewport edge fitting.
- Added F3 commands to create a view-command demo and open the selected ring.
- Extended the editor, Quick Add, copy/move/swap, duplication and JSON presets
  to support twelve positions. Returning to native mode retains extra actions.
- Added cleanup on cancellation, window deactivation, file loading and add-on removal.
- The experimental overlay uses numbered labels; native icons and selection by
  releasing the opening key are not implemented in this first prototype.

See [radial preview instructions](RADIAL_PREVIEW.md). This local alpha also
includes the alpha.1 editor changes below; it has not been published.

## Pie Customizer 1.1.6-alpha.1 — unreleased test build

- Added a responsive eight-direction editor with a separate button inspector.
- Added Copy to, Move to and Swap with, preserving the complete action settings.
- Added explicit occupied-position replacement and guarded Undo for the last transfer.
- Added a safe native menu preview that never executes configured actions.
- Added pending/applied registration status. Apply refreshes menus and shortcuts;
  it is not a draft buffer or a replacement for Blender's Save Preferences.
- Added English and Russian labels for the new editor controls.

See [editor preview notes](EDITOR_PREVIEW.md) for installation and test steps.
This alpha has not been published; the stable release remains 1.1.5.

## Pie Customizer 1.1.5

Improved the action catalog for faster browsing and searching.

- Added live search without requiring Enter.
- Changed broad sections and subgroups to a compact two-column layout with
  Blender icons and result counts.
- Preserved the active query when narrowing results to a subgroup.
- Added useful empty-result actions for searching other subgroups or the full
  catalog.
- Completed English labels for every catalog subgroup.
- Polished Popular action groups with calmer localized headings, consistent
  button height, and clearer spacing between groups.
- Made the built-in icon browser compact enough to keep its search, selection,
  results, and page controls visible, added live icon filtering, and reused the
  same browser when choosing an icon from Quick Add.
