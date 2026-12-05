"""Validate Sculpt RMB integration and saved brush-setting profiles."""

from __future__ import annotations

import sys
import json
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


class RecordingLayout:
    def __init__(self):
        self.entries = []

    def separator(self):
        self.entries.append(("SEPARATOR", None))

    def operator(self, operator_id, text, icon, **kwargs):
        properties = SimpleNamespace()
        self.entries.append((operator_id, properties, text, icon))
        return properties


def main() -> None:
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))

    module = addon_utils.enable("pie_customizer", default_set=False, persistent=False)
    assert module is not None

    from pie_customizer import operators, quick_add, runtime
    from pie_customizer.action_parser import parse_operator_command
    from pie_customizer.discovery import discover_brush_asset_actions

    assert bpy.types.VIEW3D_PT_sculpt_context_menu in quick_add._sculpt_context_panel_types
    assert hasattr(bpy.ops.pie_customizer, "quick_add_active_sculpt_brush")
    assert hasattr(bpy.ops.pie_customizer, "activate_sculpt_brush_profile")

    layout = RecordingLayout()
    quick_add.draw_sculpt_context_menu(SimpleNamespace(layout=layout), bpy.context)
    assert [entry[0] for entry in layout.entries] == [
        "SEPARATOR",
        "pie_customizer.quick_add_active_sculpt_brush",
        "pie_customizer.open_preferences",
    ]
    assert layout.entries[1][3] == "SCULPTMODE_HLT"

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
    bpy.ops.object.mode_set(mode="SCULPT")
    actions = discover_brush_asset_actions()
    preferred_name = "Draw Sharp" if bpy.app.version >= (4, 3, 0) else "Clay Strips"
    action = next(
        action
        for action in actions
        if action.label == preferred_name and action.group.startswith("sculpt_brushes")
    )
    paint = bpy.context.tool_settings.sculpt
    if bpy.app.version >= (4, 3, 0):
        assert runtime.run_operator_command(action.command, "EXEC_DEFAULT") == {"FINISHED"}
    else:
        # wm.tool_set_by_id needs a real VIEW_3D area in 4.2; assign the same
        # legacy brush directly for this background-only settings test.
        paint.brush = bpy.data.brushes[preferred_name]
    brush = paint.brush
    ups = runtime._sculpt_unified_paint_settings(bpy.context)
    ups.use_unified_size = True
    ups.size = 257
    ups.use_unified_strength = False
    brush.strength = 0.37
    if brush.sculpt_capabilities.has_auto_smooth:
        brush.auto_smooth_factor = 0.23
    brush.use_pressure_size = False
    brush.use_pressure_strength = True

    def button_context(owner, property_id):
        return SimpleNamespace(
            button_operator=None,
            button_pointer=owner,
            button_prop=owner.bl_rna.properties[property_id],
            scene=bpy.context.scene,
            tool_settings=bpy.context.tool_settings,
            object=bpy.context.object,
            window_manager=bpy.context.window_manager,
            space_data=None,
            preferences=bpy.context.preferences,
            mode="SCULPT",
        )

    captured_strength = quick_add.capture_button_property(
        button_context(brush, "strength")
    )
    assert captured_strength["path"] == (
        "context.scene.tool_settings.sculpt.brush.strength"
    )
    assert captured_strength["property_type"] == "FLOAT"
    assert abs(json.loads(captured_strength["value_json"]) - 0.37) < 1e-6

    captured_size = quick_add.capture_button_property(button_context(ups, "size"))
    expected_unified_path = (
        "context.scene.tool_settings.sculpt.unified_paint_settings.size"
        if hasattr(paint, "unified_paint_settings")
        else "context.scene.tool_settings.unified_paint_settings.size"
    )
    assert captured_size["path"] == expected_unified_path
    assert json.loads(captured_size["value_json"]) == 257

    captured_size_unit = quick_add.capture_button_property(
        button_context(ups, "use_locked_size")
    )
    assert captured_size_unit["property_type"] == "ENUM"
    assert "VIEW" in captured_size_unit["enum_items_json"]
    captured_pressure = quick_add.capture_button_property(
        button_context(brush, "use_pressure_size")
    )
    assert captured_pressure["property_type"] == "BOOLEAN"

    captured_fast_navigate = quick_add.capture_button_property(
        button_context(paint, "show_low_resolution")
    )
    assert captured_fast_navigate["path"] == (
        "context.tool_settings.sculpt.show_low_resolution"
    )
    assert captured_fast_navigate["property_type"] == "BOOLEAN"
    for property_id in ("use_sculpt_delay_updates", "use_deform_only"):
        captured_option = quick_add.capture_button_property(
            button_context(paint, property_id)
        )
        assert captured_option["path"] == (
            f"context.tool_settings.sculpt.{property_id}"
        )

    mesh = bpy.context.object.data
    captured_mirror_y = quick_add.capture_button_property(
        button_context(mesh, "use_mirror_y")
    )
    assert captured_mirror_y["path"] == "context.object.data.use_mirror_y"
    assert captured_mirror_y["property_type"] == "BOOLEAN"

    sculpt_object = bpy.context.object
    captured_header_mirror_y = quick_add.capture_button_property(
        button_context(sculpt_object, "use_mesh_mirror_y")
    )
    assert captured_header_mirror_y["path"] == (
        "context.object.use_mesh_mirror_y"
    )
    assert captured_header_mirror_y["property_type"] == "BOOLEAN"
    assert runtime.sculpt_mirror_property_icon(captured_mirror_y["path"]) == (
        "MOD_MIRROR"
    )
    assert runtime.sculpt_mirror_property_icon(
        captured_header_mirror_y["path"]
    ) == "MOD_MIRROR"
    mirror_icon_probe = SimpleNamespace(
        source_action_type="PROPERTY",
        source_property_path=captured_header_mirror_y["path"],
    )
    assert quick_add.PC_OT_QuickAddOperator._suggested_icon(
        mirror_icon_probe
    ) == "MOD_MIRROR"
    unsupported_object_property = quick_add.capture_button_property(
        button_context(sculpt_object, "show_name")
    )
    assert unsupported_object_property is None

    radial_owner = mesh if hasattr(mesh, "radial_symmetry") else paint
    radial_owner_path = (
        "context.object.data"
        if radial_owner is mesh
        else "context.tool_settings.sculpt"
    )
    captured_radial = quick_add.capture_button_property(
        button_context(radial_owner, "radial_symmetry")
    )
    assert captured_radial["path"] == f"{radial_owner_path}.radial_symmetry"
    assert captured_radial["property_type"] == "INT_ARRAY"
    assert json.loads(captured_radial["value_json"]) == list(
        radial_owner.radial_symmetry
    )

    captured_tile_offset = quick_add.capture_button_property(
        button_context(paint, "tile_offset")
    )
    assert captured_tile_offset["path"] == (
        "context.tool_settings.sculpt.tile_offset"
    )
    assert captured_tile_offset["property_type"] == "FLOAT_ARRAY"
    assert json.loads(captured_tile_offset["value_json"]) == list(paint.tile_offset)

    symmetrize_rna = bpy.ops.sculpt.symmetrize.get_rna_type()
    symmetrize_settings = SimpleNamespace(
        bl_rna=symmetrize_rna,
        merge_tolerance=0.0005,
        is_property_readonly=lambda _property_id: False,
    )
    captured_merge_distance = quick_add.capture_button_property(
        button_context(symmetrize_settings, "merge_tolerance")
    )
    assert captured_merge_distance["path"] == (
        "context.window_manager.pie_customizer_sculpt_symmetrize.merge_tolerance"
    )
    assert captured_merge_distance["property_type"] == "FLOAT"

    original_fast_navigate = paint.show_low_resolution
    assert runtime.run_property_command(
        "context.tool_settings.sculpt.show_low_resolution",
        bpy.context,
    ) == {"FINISHED"}
    assert paint.show_low_resolution is not original_fast_navigate
    paint.show_low_resolution = original_fast_navigate

    original_mirror_y = mesh.use_mirror_y
    assert runtime.run_property_command(
        "context.object.data.use_mirror_y",
        bpy.context,
    ) == {"FINISHED"}
    assert mesh.use_mirror_y is not original_mirror_y
    mesh.use_mirror_y = original_mirror_y

    original_header_mirror_y = sculpt_object.use_mesh_mirror_y
    assert runtime.run_property_command(
        "context.object.use_mesh_mirror_y",
        bpy.context,
    ) == {"FINISHED"}
    assert sculpt_object.use_mesh_mirror_y is not original_header_mirror_y
    sculpt_object.use_mesh_mirror_y = original_header_mirror_y

    original_radial = tuple(radial_owner.radial_symmetry)
    replacement_radial = [2, 3, 4]
    assert runtime.run_property_command(
        f"{radial_owner_path}.radial_symmetry = {replacement_radial!r}",
        bpy.context,
    ) == {"FINISHED"}
    assert tuple(radial_owner.radial_symmetry) == tuple(replacement_radial)
    radial_owner.radial_symmetry = original_radial

    property_layout = RecordingLayout()
    quick_add.draw_button_context_menu(
        SimpleNamespace(layout=property_layout),
        button_context(brush, "normal_radius_factor"),
    )
    property_entry = property_layout.entries[-1]
    assert property_entry[0] == "pie_customizer.quick_add_operator"
    assert property_entry[1].source_action_type == "PROPERTY"
    assert property_entry[1].source_property_path.endswith(
        ".sculpt.brush.normal_radius_factor"
    )

    sculpt_property_layout = RecordingLayout()
    quick_add.draw_button_context_menu(
        SimpleNamespace(layout=sculpt_property_layout),
        button_context(paint, "use_sculpt_delay_updates"),
    )
    sculpt_property_entry = sculpt_property_layout.entries[-1]
    assert sculpt_property_entry[0] == "pie_customizer.quick_add_operator"
    assert sculpt_property_entry[1].source_property_path == (
        "context.tool_settings.sculpt.use_sculpt_delay_updates"
    )

    header_property_layout = RecordingLayout()
    quick_add.draw_button_context_menu(
        SimpleNamespace(layout=header_property_layout),
        button_context(sculpt_object, "use_mesh_mirror_y"),
    )
    header_property_entry = header_property_layout.entries[-1]
    assert header_property_entry[0] == "pie_customizer.quick_add_operator"
    assert header_property_entry[1].source_property_path == (
        "context.object.use_mesh_mirror_y"
    )

    assert quick_add.PC_OT_QuickAddActiveSculptBrush.poll(bpy.context)
    profile = quick_add.active_sculpt_brush_profile(bpy.context)
    assert profile is not None
    assert profile["label"] == preferred_name
    assert profile["settings"]["size"] == 257
    assert abs(profile["settings"]["strength"] - 0.37) < 1e-6
    assert "257" in profile["details"]
    assert "0.37" in profile["details"]

    parsed = parse_operator_command(profile["command"])
    assert parsed.operator_id == "pie_customizer.activate_sculpt_brush_profile"
    assert parsed.kwargs["brush_name"] == preferred_name
    assert parsed.kwargs["activation_command"] == action.command
    assert (
        quick_add._operator_suggested_icon(profile["command"], "VIEW_3D", "SCULPT")
        == "SCULPTMODE_HLT"
    )

    ups.size = 64
    brush.strength = 0.11
    if brush.sculpt_capabilities.has_auto_smooth:
        brush.auto_smooth_factor = 0.0

    if bpy.app.version >= (4, 3, 0):
        assert bpy.ops.pie_customizer.activate_sculpt_brush_profile(
            "EXEC_DEFAULT",
            **parsed.kwargs,
        ) == {"FINISHED"}
    else:
        runtime.apply_sculpt_brush_settings(bpy.context, profile["settings"])
    brush = paint.brush
    assert brush.name.strip() == preferred_name
    assert ups.size == 257
    assert abs(brush.strength - 0.37) < 1e-6
    if brush.sculpt_capabilities.has_auto_smooth:
        assert abs(brush.auto_smooth_factor - 0.23) < 1e-6
    assert brush.use_pressure_size is False
    assert brush.use_pressure_strength is True

    profile_layout = RecordingLayout()
    runtime._draw_slot(
        profile_layout,
        SimpleNamespace(
            enabled=True,
            slot_type="OPERATOR",
            icon="SCULPTMODE_HLT",
            label=preferred_name,
            command=profile["command"],
            operator_context="INVOKE_DEFAULT",
        ),
        bpy.context,
    )
    profile_entry = profile_layout.entries[-1]
    assert profile_entry[0] == "pie_customizer.activate_sculpt_brush_profile"
    assert preferred_name in operators.PC_OT_ActivateSculptBrushProfile.description(
        bpy.context,
        profile_entry[1],
    )

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.delete()
    addon_utils.disable("pie_customizer", default_set=False)
    assert not quick_add._sculpt_context_panel_types
    sys.path.remove(str(source_root))
    print(f"PIE_CUSTOMIZER_SCULPT_QUICK_ADD_SMOKE_OK {bpy.app.version_string}")


if __name__ == "__main__":
    main()
