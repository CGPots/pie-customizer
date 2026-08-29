## Pie Customizer 1.1.4

Added editor-aware shortcut registration for custom pie menus.

- Added `Shortcut Area` to the compact shortcut dialog.
- Added `Node Editor` support for Shader Editor, Geometry Nodes, Compositor,
  and other node-based editors.
- Added `3D View + Node Editor` to register one menu and key combination in
  both editor keymaps.
- Added `Pie Customizer Settings` to the bottom of the Node Editor right-click
  menu, matching the existing 3D View shortcut.
- Changed the default Quick Add icon for uncatalogued Node Editor operators
  from the play triangle to a neutral node-tree icon.
- Changed Quick Add node labels from the generic `Add Node` name to the real
  Blender node name and migrated existing generic labels without overwriting
  custom names.
- Changed Quick Add brush actions from the generic `Activate Brush Asset` name
  and play triangle to the selected brush name; Sculpt uses Blender's
  `SCULPTMODE_HLT` icon while paint brushes retain the brush-data icon.
- Added brush-specific pie-menu tooltips and migrated older generic brush slots
  without overwriting custom labels or icons.
- Added `Add Current Brush to Pie Customizer` and `Pie Customizer Settings` to
  the Sculpt right-click panel.
- Added Sculpt brush profiles that activate the saved brush and restore the
  effective size, strength, pressure toggles, Auto Smooth, and other visible
  context-panel settings.
- Added Quick Add support to individual Sculpt Brush Settings properties,
  including numeric fields, enum choices, and boolean toggles owned by the
  active Brush or version-appropriate Unified Paint Settings.
- Added Quick Add support to Sculpt Symmetry and Sculpt Options properties,
  including Mesh Mirror toggles, full XYZ array snapshots, Symmetrize settings,
  and viewport update options.
- Added Quick Add support to Sculpt's separate main-header X/Y/Z symmetry
  toggles without exposing unrelated active Object properties.
- Added configurable `Voxel Remesh` actions with per-button Voxel Size,
  Adaptivity, Fix Poles, Preserve Volume, and Preserve Attributes settings.
- Added per-button Dynamic Topology detail mode/refinement settings and
  Symmetrize direction/merge settings where the same workflow is useful.
- Migrated existing Voxel Remesh, Dynamic Topology, and Symmetrize slots and
  favorites to the configurable actions without changing their run context.
- Normalized the same native commands during right-click Quick Add, so their
  Parameters button is available immediately without restarting Blender.
- Kept unchecked Sculpt action parameters tied to Blender's current settings,
  so a previously configured action cannot leak values into a plain action.
- Added version-aware discovery of Blender's built-in `Shift+A` nodes to the
  action search, covering Geometry, Shader, Compositor, Texture, and supported
  zone actions.
- Verified 438 node actions in Blender 4.2, 473 in Blender 4.5, and 545 in
  Blender 5.2 by creating every regular node type in a compatible node tree.
- Preserved legacy presets as `3D View` shortcuts and stored the new combined
  choice through JSON import/export.
- Kept Quick Add's automatic editor selection for newly captured node actions.
- Added a compact Voxel Remesh parameter window before execution, populated
  from the button's saved values and the active Mesh's current settings.
- Changed Quick Add toolbar actions to use the concrete Blender workspace-tool
  name instead of the generic `Set Tool by Name` operator label.
- Preserved Blender's native toolbar icon for captured tools instead of using
  the generic play triangle; a manual icon selection still overrides it.
- Added automatic migration for existing generic toolbar slots without
  replacing custom labels or manually selected built-in icons.
- Audited every exposed toolbar definition in the 3D View, Image Editor, Node
  Editor, and Sequencer, including validation of all native icon files.
- Hardened imported Property actions: only supported Blender scene, editor,
  object, and tool-setting RNA paths are accepted, and Preferences or Python
  attribute traversal is rejected both during import and before execution.
- Verified in Blender 4.2 LTS, 4.5 LTS, and 5.2 LTS.
