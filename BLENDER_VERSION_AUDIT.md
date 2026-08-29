# Pie Customizer: Blender Version Audit

Audit date: 2026-08-09

## Scope

The catalog, imported presets, operator parameters, property paths, enum values,
dynamic discovery, and legacy menu compatibility were checked separately for:

- Blender 4.2.21 LTS
- Blender 4.5.11 LTS
- Blender 5.2.0 LTS

Each version was reviewed by an independent agent against its bundled Blender UI
scripts and versioned official API documentation. The repository test suite,
full RNA audit, release workflow, and safe curated actions were then run in the
actual installed Blender binaries.

## Version Matrix

| Version | Curated catalog | Discovered operators | Poll errors | Parameter errors | Safe executions |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4.2.21 LTS | 121/121 | 2328 | 0 | 0 | 77, 0 errors |
| 4.5.11 LTS | 122/122 | 2315 | 0 | 0 | 78, 0 errors |
| 5.2.0 LTS | 122/122 | 2421 | 0 | 0 | 78, 0 errors |

No curated operator available only in Blender 5.x is shown by the 4.2 catalog.
The catalog builds version-dependent `object.convert` variants from the active
Blender RNA:

- Blender 4.2 uses `GPENCIL` and does not expose Point Cloud conversion.
- Newer versions can use `GREASEPENCIL` and expose only the targets reported by
  their own RNA.

References:

- Blender 4.2 Object operators:
  https://docs.blender.org/api/4.2/bpy.ops.object.html#bpy.ops.object.convert
- Blender 4.5 Python API:
  https://docs.blender.org/api/4.5/
- Blender Mesh mirror properties:
  https://docs.blender.org/api/5.0/bpy.types.Mesh.html#bpy.types.Mesh.use_mirror_x

## Issues Found And Fixed

### Cross-version presets

Imported operator commands were previously accepted as strings. A 5.x preset
could therefore carry `object.convert(target='GREASEPENCIL')` or
`object.convert(target='POINTCLOUD')` into Blender 4.2.

The importer and runtime now:

- validate operator ids and arguments against the active Blender RNA;
- validate scalar argument types and enum flags;
- migrate `GPENCIL` and `GREASEPENCIL` when the current version uses the other
  identifier;
- reject unsupported enum values before changing the user's existing menus;
- include the active Blender version in the error.

### Enum defaults

The Parameters editor previously selected the first enum item instead of the
operator's RNA default. For example, Blender 4.2 defaults
`object.convert.target` to `MESH`, while its first enum item is `CURVE`.

The editor now preserves `prop.default` and uses the first enum item only as a
fallback when Blender exposes no usable default.

### Sculpt Mirror X

Blender's Sculpt Mirror X control uses:

```text
context.object.data.use_mirror_x
```

The catalog now uses this Mesh property. The previous saved command
`context.scene.tool_settings.sculpt.use_symmetry_x` remains supported through a
runtime compatibility mapping.

### Dynamic operator cache

Dynamic discovery is now keyed by the enabled add-on set. Enabling or disabling
an add-on refreshes its available operators without requiring a Blender restart.

### Technical Parameters button

Curated `wm.context_set_enum` actions no longer show a Parameters button. Their
`data_path` and `value` fields are implementation details rather than useful
user-facing settings.

### Version-aware brush catalog

Blender 4.2 predates the Essentials brush asset layout used by newer versions.
Pie Customizer therefore reads the legacy brush enums from that version's own
RNA and generates native `wm.tool_set_by_id` commands. It finds 79 available
brush tools in Blender 4.2.21, including Sculpt Paint, Cloth, Curve Sculpt,
Texture Paint, Vertex Paint, Weight Paint, and Grease Pencil tools.

Starting with Blender 4.3, the built-in Essentials brush asset libraries are
indexed by their real asset names without loading brush datablocks into the
scene. The tested catalogs contain 129 assets in Blender 4.5.11 and 133 assets
in Blender 5.2.0. Both systems use the same human-facing groups:

- Sculpt: General, Paint, Simulation, Curve Sculpt, and Grease Pencil Sculpt.
- Paint: Texture, Vertex, Weight, Grease Pencil Draw, Grease Pencil Vertex,
  and Grease Pencil Weight.

The generated `brush.asset_activate` commands were executed in Blender 4.5 and
5.2 for General, Paint, and Simulation sculpt brushes. The generated Blender
4.2 command was executed in a real 3D View and verified to activate
`builtin_brush.Clay Strips`.

## Automated Evidence

- Python unit tests: 77 PASS.
- Full operator RNA audit: PASS in Blender 4.2, 4.5, and 5.2.
- Release workflow smoke: PASS in Blender 4.2, 4.5, and 5.2.
- Safe curated execution smoke: PASS in Blender 4.2, 4.5, and 5.2.
- Sculpt catalog smoke: PASS.
- Brush discovery smoke: PASS in Blender 4.2, 4.5, and 5.2.
- Blender 4.2 legacy brush activation in a real 3D View: PASS.
- Essentials brush asset activation: PASS in Blender 4.5 and 5.2.
- Extension installation smoke: PASS in Blender 4.2, 4.5, and 5.2.
- Boolean property actions checked against their active RNA paths: 131/131.
- Dynamic operators inspected across the three versions: 7064.
- Dynamic operator poll exceptions: 0.
- Parameter editor serialization errors: 0.

Some modal or editor-context actions cannot be fully executed in Blender
without a matching area and user event. Their API schema is checked
automatically, while final interactive behavior remains in the release
checklist:

- transform orientation selection;
- Loop Cut and Slide;
- modal move, rotate, scale, and mirror;
- editor-specific and add-on operators.

The current installed Blender 4.2.21, 4.5.11, and 5.2.0 builds all complete the
background catalog smoke. Blender 4.2 additionally completes the foreground UI
test required by its context-dependent workspace tool operator.

## Version 1.1.1 Addendum

The exact packaged 1.1.1 archive was additionally checked in Blender 4.2.21
LTS, 4.5.11 LTS, and 5.2.0 LTS. The checks cover Quick Add assignment and
replacement, shortcut event registration and cleanup, legacy and current JSON
preset round trips, automatic icon suggestions, and the built-in icon browser.

After filtering Blender logos, blank placeholders, and four duplicate black
swatches, the tested icon browsers expose 956 identifiers in Blender 4.2, 986
in Blender 4.5, and 1026 in Blender 5.2. Colored swatches remain available.

Interactive UI layout was reviewed on macOS in Blender 5.2. Windows and Linux,
as well as complete manual pointer interaction in Blender 4.2 and 4.5, remain
release-feedback targets rather than claimed test coverage.

## Version 1.1.3 Addendum

The menu list now derives a visual hierarchy from enabled nested-menu slots.
Transient UI rows point to the stored menus and do not mutate menu storage or
the JSON preset format. A submenu referenced by multiple parents is displayed
under each parent; every displayed occurrence still edits the same underlying
menu. Deep nesting, disabled links, shared references, and cycles have
automated regression coverage. Compact branch markers avoid long continuation
guides at deeper levels. The hierarchy UI and aligned selection layout were
visually reviewed in Blender 5.2 on macOS. Hierarchy registration and shared
reference behavior were also checked in Blender 4.2, 4.5, and 5.2. Nested
rows use indentation only, without connector glyphs or continuation lines.

## Version 1.1.4 Addendum

The compact shortcut dialog now exposes the editor keymap used by each pie
menu. A menu can register its shortcut in the 3D View, the Node Editor, or both
at once. The combined option creates two add-on-owned keymap items that point to
the same dynamic menu class; unregistering or rebuilding removes both without
touching foreign keymap entries. Blender's shared Node Editor keymap covers the
Shader Editor, Geometry Nodes, Compositor, and other node-based editors.
The shared Node Editor right-click menu also receives a final `Pie Customizer
Settings` entry, matching the existing 3D View context-menu shortcut.
Uncatalogued operators captured from the Node Editor now receive Blender's
`NODETREE` icon instead of the generic `PLAY` fallback; the icon remains
editable in the Quick Add dialog.
Quick Add also resolves the concrete `node.add_node(type=...)` RNA type and
uses its translated Blender name instead of the generic `Add Node` operator
name. Existing slots still carrying the generic name are migrated when the
add-on loads or a preset is imported; manually customized labels are preserved.

Brush buttons captured through Quick Add now resolve the concrete brush name
from Blender's asset identifier instead of retaining the generic `Activate
Brush Asset` operator name. New Sculpt brush slots suggest the
`SCULPTMODE_HLT` icon, while paint brushes retain `BRUSH_DATA`, and both use a
localized tooltip containing the brush name. Existing auto-generated brush
slots using the generic label or an earlier automatic icon are migrated on
load and import, while custom labels and icons remain unchanged. The same
behavior was checked against legacy built-in brush tools in Blender 4.2 and
brush assets in Blender 4.5 and 5.2.

The Sculpt right-click panel now appends `Add Current Brush to Pie Customizer`
and `Pie Customizer Settings`. Adding a brush stores a versioned settings
snapshot together with its activation command. The snapshot respects Blender's
Unified Size and Unified Strength owners and restores size mode/value,
strength, pressure toggles, Auto Smooth, and the other capability-dependent
values displayed by Blender's Sculpt context panel. Registration, cleanup,
capture, tooltip drawing, and settings restoration were checked in Blender
4.2.21, 4.5.11, and 5.2.0.

Individual controls in Sculpt's Brush Settings panel are also valid Quick Add
property sources. Brush RNA values use the stable
`context.scene.tool_settings.sculpt.brush` path. Unified Size, Strength, and
Size Unit resolve to `sculpt.unified_paint_settings` in Blender 5.2 and the
legacy `tool_settings.unified_paint_settings` owner in Blender 4.2/4.5.
Numeric values, enums, and boolean toggles were captured and assigned through
the standard button context menu in all three tested versions.

Sculpt's Symmetry and Options popovers are supported as Quick Add sources as
well. The allow-list distinguishes active Mesh properties (`Mirror X/Y/Z`) from
Sculpt properties (`Lock`, `Tiling`, `Feather`, `Tile Offset`, Symmetrize
Direction, Fast Navigate, Delay Viewport Updates, and Use Deform Only).
`Radial` belongs to Sculpt in Blender 4.2/4.5 and moved to Mesh in Blender 5.2;
both paths are supported. Blender exposes the XYZ vector controls as one RNA
array, so a pie action restores the complete captured XYZ value. The
Symmetrize Merge Distance field uses Blender's last-operation settings owner.
Newly captured Sculpt paths use `context.tool_settings.sculpt`, keeping them
separate from the legacy Mirror X compatibility alias described above.
The X/Y/Z buttons displayed directly in Sculpt's main header are a separate
Blender API surface: they use `Object.use_mesh_mirror_x/y/z` instead of the
Mesh properties shown inside the popover. Quick Add accepts those three active
Object properties explicitly while continuing to reject unrelated Object
fields. Capture, menu injection, and toggle execution passed in Blender 4.2,
4.5, and 5.2.

The action browser now derives built-in node actions from Blender's registered
`Shift+A` menu modules instead of exposing only the generic `node.add_node`
operator. Discovery is version-aware and groups Geometry, Shader, Compositor,
Texture, and shared nodes separately. Paired simulation, repeat, for-each, and
closure nodes are represented by the matching zone operator available in that
Blender version. User node groups and asset-library groups are intentionally
excluded because they are tied to a particular file or asset library.

Legacy presets without `keymap_context` still default to `VIEW_3D`. The new
`VIEW_3D_NODE_EDITOR` value survives JSON export/import and is validated before
existing menu data is replaced. Registration, preset round trips, cleanup, and
the existing five trigger types were checked in Blender 4.2.21, 4.5.11, and
5.2.0 LTS.

The exhaustive node-catalog smoke test found and validated 438 assignable
actions in Blender 4.2.21, 473 in Blender 4.5.11, and 545 in Blender 5.2.0.
Every regular node action was instantiated in a compatible node tree; catalog
search, pie-slot assignment, command normalization, and direct menu drawing
were also checked.

Voxel Remesh now uses an add-on wrapper because Blender stores its useful
settings on the active Mesh rather than on `object.voxel_remesh`. The wrapper
can save Voxel Size, Adaptivity, Fix Poles, Preserve Volume, and Preserve
Attributes per pie button. It applies only arguments explicitly enabled in the
Parameters dialog, so an unconfigured button keeps the current Mesh settings.
Dynamic Topology and Symmetrize use the same pattern for their external Sculpt
settings. Their schemas, partial-setting behavior, legacy slot/favorite
migration, catalog deduplication, and Parameters buttons passed in Blender
4.2.21, 4.5.11, and 5.2.0.

Voxel Remesh pie actions now run with `INVOKE_DEFAULT` and open a compact
pre-execution dialog. Explicit per-button values remain intact; omitted values
are filled from the active Mesh before the dialog opens. Existing native and
wrapper-based slots and favorites are migrated to the invoke context.

### Toolbar Tool Audit

Quick Add now recognizes `wm.tool_set_by_id` as a workspace-tool selector
rather than treating every left-toolbar button as the same generic operator.
The resolver reads Blender's version-specific `ToolDef` metadata for the
current editor and mode, uses the translated concrete label, and stores the
native toolbar icon handle separately from the user's editable built-in icon.
Pie buttons draw that native icon through `icon_value`; choosing a replacement
in Pie Customizer clears the native handle and keeps the user's choice.

Existing slots named `Set Tool by Name` are migrated on add-on load and preset
import. Custom labels remain unchanged, while missing or former play-triangle
fallbacks receive a neutral built-in settings icon for UI surfaces that cannot
draw custom icon handles. The native tool icon remains available in the pie
menu and selected-slot controls.

The automated toolbar audit resolved every enumerated ToolDef to the expected
name and icon and loaded every unique native icon file. It covered 420 toolbar
entries and 100 icons in Blender 4.2.21, 396 entries and 98 icons in Blender
4.5.11, and 426 entries and 103 icons in Blender 5.2.0 across the 3D View,
Image Editor, Node Editor, and Sequencer.
