# Pie Customizer 1.1.6

## Tagline

Build custom pie menus with any buttons you choose

## Description

Pie Customizer lets you create multiple pie menus, fill their eight directions
with Blender commands, and assign a shortcut to each menu without writing code.

Choose actions from a searchable catalog of registered Blender operators,
configure common operator parameters, save favorites, and connect one custom
menu to another when eight directions are not enough. Advanced users can also
enter operators, properties, or Blender menus manually.

Supported Blender operator and property buttons can be assigned directly from
their right-click menu with **Add to Pie Customizer**. Quick Add lets users
choose the target menu, value, direction, and icon without leaving the current
editor.

Workspace tools captured from Blender's left toolbar keep their concrete tool
name and native toolbar icon instead of the generic Set Tool by Name label and
play triangle. Older generic toolbar slots are repaired automatically.

Shortcuts can trigger on Press, Release, Click, Double Click, or Drag. A visual
browser provides searchable built-in Blender icons, while Quick Add suggests a
suitable icon that can be overridden before assignment.

Each shortcut can work in the 3D View, the Node Editor, or both. Node Editor
shortcuts cover Shader Editor, Geometry Nodes, Compositor, and other node-based
editors that share Blender's Node Editor keymap.

The interface follows Blender's language automatically and includes English
and Russian translations. Presets can be imported and exported as JSON.

## Platform Testing

Pie Customizer is designed to work on Windows, macOS, and Linux through
Blender's cross-platform Python API. This release has currently been tested on
macOS. If you use Windows or Linux, testing feedback and reports of any
platform-specific issues are very welcome.

## Highlights

- Highlight supported active modes, viewport shading and on/off controls.
- Open another custom pie from a button, with a Back action for menu chains.
- Add compatible Blender and add-on panels from their matching editors.
- Clear shortcuts, preserve custom labels after menu renaming, and find Side of Active by name.
- Copy, move and swap complete buttons in the compact eight-position editor.

- Create and manage multiple custom pie menus.
- Capture single-key and modifier shortcuts directly from the keyboard.
- Configure Press, Release, Click, Double Click, and Drag shortcut triggers.
- Open a menu from the 3D View, the Node Editor, or both with one shortcut.
- Add supported Blender operations and properties from their right-click menu.
- Browse and search Blender's built-in icons or use an automatic Quick Add suggestion.
- Search Blender operators by name, description, category, or operator ID.
- Browse dedicated Sculpting, Painting, Nodes, and Animation sections.
- Find the built-in brushes provided by the active Blender version. Blender 4.2
  uses its native brush tools; Blender 4.3 and newer use Essentials brush
  assets. Results are organized into dedicated Sculpt, Sculpt Paint, Sculpt
  Simulation, Texture Paint, Vertex Paint, Weight Paint, Curve Sculpt, and
  Grease Pencil groups.
- Find 125 ready-to-use 3D View toggles for overlays, gizmos, regions, shading, object visibility, transforms, and snapping.
- Browse curated popular actions, recent operators, and favorites.
- Configure supported operator parameters from the interface.
- Save Voxel Remesh, Dynamic Topology, and Symmetrize settings per pie button;
  unchecked values continue to follow the current Blender Sculpt settings.
- Review and adjust Voxel Remesh settings in a compact window before the
  operation changes the mesh.
- Open nested custom menus as compact lists while keeping the original pie open.
- Import and export menu presets.
- Automatic English and Russian interface localization.

## Compatibility

Blender 4.2 LTS and newer. Version 1.1.5 was tested with Blender 4.2.21 LTS,
4.5.11 LTS, and 5.2.0 LTS on macOS.

## Release Notes

### 1.1.5

- Added live action search without requiring Enter.
- Changed the section and subgroup browsers to a compact two-column layout
  with icons and result counts.
- Kept search text when narrowing results to a subgroup.
- Added fallbacks for matches in other subgroups or outside the current
  section.
- Completed the English labels for every catalog subgroup.
- Polished Popular action groups with localized title-case headings,
  consistent button height, and clearer spacing.
- Reduced the icon browser page height, added live icon filtering, and reused
  it in Quick Add so both icon-selection paths now have the same controls.

### 1.1.4

- Changed Quick Add toolbar actions to use the concrete Blender workspace-tool
  name instead of the generic Set Tool by Name operator label.
- Preserved Blender's native toolbar icon for captured tools instead of using
  the generic play triangle.
- Added automatic migration for existing generic toolbar slots while
  preserving custom labels and manually selected built-in icons.
- Audited toolbar metadata and native icon files across the 3D View, Image,
  Node, and Sequencer editors in Blender 4.2, 4.5, and 5.2.

- Added a Shortcut Area selector to the compact shortcut dialog.
- Added Node Editor shortcuts for Shader Editor, Geometry Nodes, Compositor,
  and other node-based editors.
- Added a combined 3D View + Node Editor option using the same menu and key.
- Added a Pie Customizer Settings shortcut to the bottom of the Node Editor
  right-click menu.
- Changed uncatalogued Node Editor actions to suggest a node icon instead of
  the generic play triangle in Quick Add.
- Changed Quick Add node actions to use their real Blender node names instead
  of the generic Add Node label.
- Changed Quick Add brush actions to use the selected brush name, Blender's
  Sculpt mode icon for sculpt brushes, and a brush-specific tooltip instead of
  generic operator text.
- Added current-brush capture and a settings shortcut to Sculpt's right-click
  panel; saved brush buttons restore the effective Sculpt settings they were
  created with.
- Added standard right-click Quick Add support for individual Sculpt Brush
  Settings fields, enum choices, and toggles.
- Added configurable Voxel Remesh profiles for Voxel Size, Adaptivity, Fix
  Poles, Preserve Volume, and Preserve Attributes.
- Added configurable Dynamic Topology detail settings and Symmetrize direction
  and merge settings, with automatic migration of existing buttons.
- Applied the configurable variants immediately when these actions are added
  through Blender's right-click Quick Add menu.
- Added a pre-execution Voxel Remesh window populated from the action's saved
  values and the active Mesh's current Remesh settings.
- Added all portable built-in node types from Blender's version-specific
  `Shift+A` menus to action search, including supported zone actions.
- Preserved legacy 3D View presets and added JSON round-trip support for the
  combined editor choice.
- Hardened imported Property actions so presets cannot access Blender
  Preferences or traverse arbitrary Python attributes.
- Verified keymap registration and cleanup in Blender 4.2, 4.5, and 5.2.

### 1.1.1

- Added **Add to Pie Customizer** for supported Blender operator and property buttons.
- Added Press, Release, Click, Double Click, and Drag shortcut triggers with reassignment from a compact dialog.
- Added a searchable, paged browser for Blender's built-in icons.
- Added automatic RNA/catalog icon suggestions and a compact override in Quick Add.
- Preserved icons and shortcut event values through preset import/export while keeping legacy presets compatible.
- Improved Quick Add alignment, direction labels, spacing, and icon-page navigation.
- Verified the packaged release in Blender 4.2 LTS, 4.5 LTS, and 5.2 LTS.

### 1.0.1

- Updated module loading to follow Blender's documented reload pattern.
- Added a public issue tracker for support and bug reports.
- Removed dynamic Python execution and development-only diagnostics.
- Limited shortcut handling to registering and unregistering the add-on's own keymap items.
- Rebuilt the package with Blender's official extension command-line tool.

### 1.0.0

- Initial public release.
- Custom menu editor with eight native pie directions.
- Searchable catalog of Blender and enabled add-on operators.
- Shortcut capture, favorites, recent commands, and nested menus.
- Operator parameter editor and manual command entry.
- JSON preset import and export.
- English and Russian localization.

## Support

Report bugs and request features in the public
[GitHub issue tracker](https://github.com/CGPots/pie-customizer/issues).

## Suggested Tags

User Interface, Development
