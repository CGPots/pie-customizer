"""Validate curated sculpt actions against Blender and the command browser.

Run with Blender in background mode:
  blender --background --factory-startup \
    --python tests/blender_sculpt_catalog_smoke.py -- /path/to/project

Blender's sculpt undo stack is unavailable in background mode, so commands
that push sculpt undo are schema-checked there instead of being executed.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


def _prepare_sculpt_object() -> None:
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
    obj = bpy.context.active_object
    assert obj is not None
    obj.data.remesh_voxel_size = 0.25
    bpy.ops.object.mode_set(mode="SCULPT")
    assert bpy.context.mode == "SCULPT"


def _operator(operator_id: str):
    namespace, name = operator_id.split(".", 1)
    return getattr(getattr(bpy.ops, namespace), name)


def _assert_operator_schema(operator_id: str, expected_arguments=()) -> None:
    operator = _operator(operator_id)
    properties = operator.get_rna_type().properties
    for argument in expected_arguments:
        assert properties.get(argument) is not None, f"{operator_id}.{argument}"


def _assert_sculpt_schemas() -> None:
    _assert_operator_schema("object.voxel_remesh")
    _assert_operator_schema("object.voxel_size_edit")
    _assert_operator_schema("sculpt.dynamic_topology_toggle")
    _assert_operator_schema("sculpt.symmetrize")
    _assert_operator_schema(
        "pie_customizer.voxel_remesh",
        (
            "remesh_voxel_size",
            "remesh_voxel_adaptivity",
            "use_remesh_fix_poles",
            "use_remesh_preserve_volume",
            "use_remesh_preserve_attributes",
        ),
    )
    _assert_operator_schema(
        "pie_customizer.dynamic_topology_toggle",
        (
            "detail_type_method",
            "detail_refine_method",
            "detail_size",
            "constant_detail_resolution",
            "detail_percent",
        ),
    )
    _assert_operator_schema(
        "pie_customizer.symmetrize",
        ("symmetrize_direction", "merge_tolerance"),
    )
    _assert_operator_schema("paint.mask_flood_fill", ("mode", "value"))

    mode_property = bpy.ops.paint.mask_flood_fill.get_rna_type().properties["mode"]
    mask_modes = {item.identifier for item in mode_property.enum_items_static}
    assert {"VALUE", "INVERT"}.issubset(mask_modes)

    assert bpy.types.Mesh.bl_rna.properties.get("use_mirror_x") is not None

    for operator_id in (
        "pie_customizer.voxel_remesh",
        "pie_customizer.dynamic_topology_toggle",
        "pie_customizer.symmetrize",
    ):
        properties = _operator(operator_id).get_rna_type().properties
        for prop in properties:
            if prop.identifier != "rna_type":
                assert prop.is_skip_save, f"{operator_id}.{prop.identifier}"


class ExplicitProperties(SimpleNamespace):
    def __init__(self, explicit=(), **values):
        super().__init__(**values)
        self.properties = self
        self._explicit = frozenset(explicit)

    def is_property_set(self, property_id, ghost=True):
        assert ghost is False
        return property_id in self._explicit


class ParameterCollection(list):
    def add(self):
        item = SimpleNamespace()
        self.append(item)
        return item


def _exercise_configurable_sculpt_settings() -> None:
    from pie_customizer import operators, runtime
    from pie_customizer.operator_parameters import (
        operator_has_editable_parameters,
        populate_parameters,
    )

    expected_parameters = {
        "pie_customizer.voxel_remesh": set(operators.VOXEL_REMESH_PROPERTY_IDS),
        "pie_customizer.dynamic_topology_toggle": set(
            operators.DYNTOPO_PROPERTY_IDS
        ),
        "pie_customizer.symmetrize": {
            "symmetrize_direction",
            "merge_tolerance",
        },
    }
    for operator_id, expected_ids in expected_parameters.items():
        assert operator_has_editable_parameters(operator_id), operator_id
        parameters = ParameterCollection()
        assert populate_parameters(parameters, operator_id) == len(expected_ids)
        assert {parameter.identifier for parameter in parameters} == expected_ids
        assert all(parameter.label for parameter in parameters)

    mesh = SimpleNamespace(
        remesh_voxel_size=0.25,
        remesh_voxel_adaptivity=0.1,
        use_remesh_fix_poles=True,
        use_remesh_preserve_volume=True,
        use_remesh_preserve_attributes=False,
    )
    values = dict(vars(mesh))
    no_settings = ExplicitProperties(explicit=(), **values)
    assert operators.apply_voxel_remesh_settings(no_settings, mesh) == 0
    assert vars(mesh) == values

    configured = ExplicitProperties(
        explicit=("remesh_voxel_size", "use_remesh_preserve_attributes"),
        remesh_voxel_size=0.05,
        remesh_voxel_adaptivity=0.8,
        use_remesh_fix_poles=False,
        use_remesh_preserve_volume=False,
        use_remesh_preserve_attributes=True,
    )
    assert operators.apply_voxel_remesh_settings(configured, mesh) == 2
    assert mesh.remesh_voxel_size == 0.05
    assert mesh.use_remesh_preserve_attributes is True
    assert mesh.remesh_voxel_adaptivity == 0.1
    assert mesh.use_remesh_fix_poles is True
    assert mesh.use_remesh_preserve_volume is True

    dialog_values = ExplicitProperties(
        explicit=("remesh_voxel_size",),
        remesh_voxel_size=0.02,
        remesh_voxel_adaptivity=0.0,
        use_remesh_fix_poles=False,
        use_remesh_preserve_volume=False,
        use_remesh_preserve_attributes=False,
    )
    assert operators.seed_voxel_remesh_settings(dialog_values, mesh) == 4
    assert dialog_values.remesh_voxel_size == 0.02
    assert dialog_values.remesh_voxel_adaptivity == mesh.remesh_voxel_adaptivity
    dialog_target = SimpleNamespace(**values)
    assert operators.apply_voxel_remesh_settings(
        dialog_values,
        dialog_target,
        apply_all=True,
    ) == 5
    assert dialog_target.remesh_voxel_size == 0.02
    assert dialog_target.remesh_voxel_adaptivity == mesh.remesh_voxel_adaptivity

    class DialogWindowManager:
        def invoke_props_dialog(self, operator, width):
            assert width == 380
            assert operator is dialog_operator
            return {"RUNNING_MODAL"}

    dialog_operator = ExplicitProperties(
        explicit=(),
        remesh_voxel_size=0.1,
        remesh_voxel_adaptivity=0.0,
        use_remesh_fix_poles=False,
        use_remesh_preserve_volume=False,
        use_remesh_preserve_attributes=False,
        use_dialog_values=False,
    )
    dialog_context = SimpleNamespace(
        object=SimpleNamespace(data=mesh),
        window_manager=DialogWindowManager(),
    )
    assert operators.PC_OT_VoxelRemesh.invoke(
        dialog_operator,
        dialog_context,
        None,
    ) == {"RUNNING_MODAL"}
    assert dialog_operator.use_dialog_values is True
    assert dialog_operator.remesh_voxel_size == mesh.remesh_voxel_size
    assert dialog_operator.remesh_voxel_adaptivity == mesh.remesh_voxel_adaptivity

    sculpt = SimpleNamespace(
        detail_type_method="RELATIVE",
        detail_refine_method="SUBDIVIDE_COLLAPSE",
        detail_size=12.0,
        constant_detail_resolution=3.0,
        detail_percent=25.0,
        symmetrize_direction="NEGATIVE_X",
    )
    dyntopo = ExplicitProperties(
        explicit=("detail_type_method", "detail_percent"),
        detail_type_method="BRUSH",
        detail_refine_method="COLLAPSE",
        detail_size=6.0,
        constant_detail_resolution=8.0,
        detail_percent=40.0,
    )
    assert operators.apply_dynamic_topology_settings(dyntopo, sculpt) == 2
    assert sculpt.detail_type_method == "BRUSH"
    assert sculpt.detail_percent == 40.0
    assert sculpt.detail_refine_method == "SUBDIVIDE_COLLAPSE"
    symmetry = ExplicitProperties(
        explicit=("symmetrize_direction",),
        symmetrize_direction="POSITIVE_Y",
    )
    assert operators.apply_symmetrize_direction(symmetry, sculpt) == 1
    assert sculpt.symmetrize_direction == "POSITIVE_Y"

    class SymmetrizeDialogWindowManager:
        def operator_properties_last(self, operator_id):
            assert operator_id == "sculpt.symmetrize"
            return SimpleNamespace(merge_tolerance=0.012)

        def invoke_props_dialog(self, operator, width):
            assert width == 360
            assert operator is symmetrize_dialog_operator
            return {"RUNNING_MODAL"}

    symmetrize_dialog_operator = ExplicitProperties(
        explicit=("symmetrize_direction",),
        symmetrize_direction="POSITIVE_Z",
        merge_tolerance=0.0005,
        use_dialog_values=False,
    )
    symmetrize_dialog_context = SimpleNamespace(
        tool_settings=SimpleNamespace(sculpt=sculpt),
        window_manager=SymmetrizeDialogWindowManager(),
    )
    assert operators.PC_OT_Symmetrize.invoke(
        symmetrize_dialog_operator,
        symmetrize_dialog_context,
        None,
    ) == {"RUNNING_MODAL"}
    assert symmetrize_dialog_operator.use_dialog_values is True
    assert symmetrize_dialog_operator.symmetrize_direction == "POSITIVE_Z"
    assert symmetrize_dialog_operator.merge_tolerance == 0.012

    legacy_slot = SimpleNamespace(
        enabled=False,
        slot_type="OPERATOR",
        command="object.voxel_remesh()",
        operator_context="EXEC_DEFAULT",
    )
    legacy_symmetry = SimpleNamespace(
        enabled=True,
        slot_type="OPERATOR",
        command="sculpt.symmetrize(merge_tolerance=0.02)",
        operator_context="EXEC_REGION_WIN",
    )
    menu = SimpleNamespace(slots=(legacy_slot, legacy_symmetry))
    assert runtime.migrate_configurable_sculpt_actions(menu) == 2
    assert legacy_slot.command == "pie_customizer.voxel_remesh()"
    assert legacy_slot.operator_context == "INVOKE_DEFAULT"
    assert legacy_symmetry.command == (
        "pie_customizer.symmetrize(merge_tolerance=0.02)"
    )
    assert legacy_symmetry.operator_context == "INVOKE_DEFAULT"

    old_mirror_icon = SimpleNamespace(
        slot_type="PROPERTY",
        command="context.object.use_mesh_mirror_y",
        icon="RNA",
    )
    custom_mirror_icon = SimpleNamespace(
        slot_type="PROPERTY",
        command="context.object.use_mesh_mirror_z",
        icon="COLOR",
    )
    mirror_menu = SimpleNamespace(slots=(old_mirror_icon, custom_mirror_icon))
    assert runtime.migrate_sculpt_mirror_icons(mirror_menu) == 1
    assert old_mirror_icon.icon == "MOD_MIRROR"
    assert custom_mirror_icon.icon == "COLOR"

    favorite = SimpleNamespace(
        token="DISCOVERED:object.voxel_remesh",
        kind="OPERATOR",
        item_id="object.voxel_remesh",
        group="object",
        label="Voxel Remesh",
        description="",
        command="object.voxel_remesh()",
        icon="NONE",
        slot_type="OPERATOR",
        operator_context="EXEC_DEFAULT",
    )
    configured_favorite = SimpleNamespace(
        token="CURATED:sculpt_voxel_remesh",
        kind="CURATED",
        item_id="sculpt_voxel_remesh",
        group="sculpt_remesh",
        label="Voxel Remesh",
        description="",
        command="pie_customizer.voxel_remesh(remesh_voxel_size=0.03)",
        icon="MOD_REMESH",
        slot_type="OPERATOR",
        operator_context="EXEC_DEFAULT",
    )
    assert runtime.migrate_configurable_sculpt_favorites(
        SimpleNamespace(favorite_actions=(favorite, configured_favorite))
    ) == 2
    assert favorite.token == "CURATED:sculpt_voxel_remesh"
    assert favorite.item_id == "sculpt_voxel_remesh"
    assert favorite.command == "pie_customizer.voxel_remesh()"
    assert favorite.operator_context == "INVOKE_DEFAULT"
    assert configured_favorite.command == (
        "pie_customizer.voxel_remesh(remesh_voxel_size=0.03)"
    )
    assert configured_favorite.operator_context == "INVOKE_DEFAULT"

    quick_add_slot = SimpleNamespace()
    runtime.assign_slot_action(
        quick_add_slot,
        label="Voxel Remesh",
        icon="MOD_REMESH",
        slot_type="OPERATOR",
        command="object.voxel_remesh()",
        operator_context="EXEC_DEFAULT",
    )
    assert quick_add_slot.command == "pie_customizer.voxel_remesh()"
    assert quick_add_slot.operator_context == "INVOKE_DEFAULT"


def _exercise_mirror_x_property() -> None:
    from pie_customizer import runtime

    _prepare_sculpt_object()
    mesh = bpy.context.active_object.data
    original_mirror_x = mesh.use_mirror_x

    assert runtime.run_property_command(
        "context.object.data.use_mirror_x",
        bpy.context,
    ) == {"FINISHED"}
    assert mesh.use_mirror_x is not original_mirror_x

    # Menus saved by earlier Pie Customizer builds keep working after update.
    assert runtime.run_property_command(
        "context.scene.tool_settings.sculpt.use_symmetry_x",
        bpy.context,
    ) == {"FINISHED"}
    assert mesh.use_mirror_x is original_mirror_x

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.delete()


def _exercise_sculpt_actions() -> None:
    _prepare_sculpt_object()

    assert bpy.ops.paint.mask_flood_fill.poll()
    assert bpy.ops.paint.mask_flood_fill(mode="VALUE", value=1.0) == {"FINISHED"}
    assert bpy.ops.paint.mask_flood_fill(mode="INVERT") == {"FINISHED"}
    assert bpy.ops.paint.mask_flood_fill(mode="VALUE", value=0.0) == {"FINISHED"}

    assert bpy.ops.object.voxel_remesh.poll()
    assert bpy.ops.object.voxel_remesh() == {"FINISHED"}

    assert bpy.ops.sculpt.symmetrize.poll()
    assert bpy.ops.sculpt.symmetrize() == {"FINISHED"}

    mesh = bpy.context.active_object.data
    original_mirror_x = mesh.use_mirror_x
    mesh.use_mirror_x = not original_mirror_x
    assert mesh.use_mirror_x is not original_mirror_x
    mesh.use_mirror_x = original_mirror_x

    assert bpy.ops.sculpt.dynamic_topology_toggle.poll()
    assert bpy.ops.sculpt.dynamic_topology_toggle() == {"FINISHED"}
    assert bpy.context.active_object.use_dynamic_topology_sculpting
    assert bpy.ops.sculpt.dynamic_topology_toggle() == {"FINISHED"}
    assert not bpy.context.active_object.use_dynamic_topology_sculpting


def main() -> None:
    source_path = None
    if "--" in sys.argv:
        source_path = str(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
        sys.path.insert(0, source_path)

    module = addon_utils.enable("pie_customizer", default_set=False, persistent=False)
    assert module is not None

    from pie_customizer.command_catalog import action_by_id
    from pie_customizer.discovery import (
        BrowserAction,
        broad_category_for_action,
        discover_operator_actions,
    )

    _assert_sculpt_schemas()
    _exercise_configurable_sculpt_settings()
    mirror_x = action_by_id("sculpt_mirror_x")
    assert mirror_x is not None
    assert mirror_x.command == "context.object.data.use_mirror_x"

    discovered = {action.item_id: action for action in discover_operator_actions()}
    expected_sculpt_ids = {
        "object.voxel_remesh",
        "object.voxel_size_edit",
        "paint.hide_show",
        "paint.mask_flood_fill",
        "paint.visibility_invert",
        "sculpt.brush_stroke",
        "sculpt_curves.brush_stroke",
    }
    for operator_id in expected_sculpt_ids:
        action = discovered.get(operator_id)
        assert action is not None, operator_id
        assert broad_category_for_action(action) == "SCULPT", operator_id

    for operator_id in ("brush.asset_select", "paint.brush_colors_flip"):
        action = discovered.get(operator_id)
        if action is None:
            action = BrowserAction(
                operator_id,
                "OPERATOR",
                operator_id,
                operator_id.split(".", 1)[0],
                operator_id,
                "",
                f"{operator_id}()",
                "NONE",
                "OPERATOR",
            )
        assert broad_category_for_action(action) != "SCULPT", operator_id

    _exercise_mirror_x_property()

    if bpy.app.background:
        print("SCULPT_EXECUTION_SKIPPED_BACKGROUND_UNDO")
    else:
        _exercise_sculpt_actions()

    addon_utils.disable("pie_customizer", default_set=False)
    if source_path is not None:
        sys.path.remove(source_path)
    print("PIE_CUSTOMIZER_SCULPT_CATALOG_SMOKE_OK")


if __name__ == "__main__":
    main()
