"""Smoke-test the built extension under Blender's extension module namespace."""

from __future__ import annotations

import importlib
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


MODULE_NAME = "bl_ext.user_default.pie_customizer"


class RecordingLayout:
    def __init__(self):
        self.entries = []

    def operator(self, operator_id, text, icon="NONE", **kwargs):
        properties = SimpleNamespace()
        self.entries.append((operator_id, properties, text, icon, kwargs))
        return properties


def main() -> None:
    separator = sys.argv.index("--")
    archive = Path(sys.argv[separator + 1]).resolve()
    assert archive.is_file()

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        package_dir = root / "bl_ext" / "user_default" / "pie_customizer"
        package_dir.mkdir(parents=True)
        (root / "bl_ext" / "__init__.py").write_text("", encoding="utf-8")
        (root / "bl_ext" / "user_default" / "__init__.py").write_text("", encoding="utf-8")
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(package_dir)

        saved_extension_modules = {
            name: module
            for name, module in tuple(sys.modules.items())
            if name == "bl_ext" or name.startswith("bl_ext.")
        }
        for name in saved_extension_modules:
            sys.modules.pop(name, None)

        sys.path.insert(0, str(root))
        try:
            importlib.invalidate_caches()
            module = addon_utils.enable(MODULE_NAME, default_set=True, persistent=False)
            assert module is not None
            assert module.ADDON_VERSION == (1, 1, 6)

            prefs = bpy.context.preferences.addons[MODULE_NAME].preferences
            assert len(prefs.pie_menus) == 0
            assert bpy.ops.pie_customizer.add_menu() == {"FINISHED"}
            menu = prefs.pie_menus[0]
            menu.name = "Extension Smoke"
            menu.key = "F8"
            menu.ctrl = True
            menu.keymap_context = "VIEW_3D_NODE_EDITOR"
            assert bpy.ops.pie_customizer.rebuild() == {"FINISHED"}

            runtime = importlib.import_module(f"{MODULE_NAME}.runtime")
            assert runtime.has_applied_configuration(prefs)
            assert hasattr(bpy.ops.pie_customizer, "clear_shortcut")
            assert hasattr(bpy.ops.pie_customizer, "open_panel")
            assert hasattr(bpy.ops.pie_customizer, "open_pie")
            assert hasattr(bpy.ops.pie_customizer, "show_navigated_pie")
            assert hasattr(bpy.ops.pie_customizer, "edit_pie_menu")
            assert hasattr(bpy.ops.pie_customizer, "edit_pie_button")
            assert 'command_search' in bpy.ops.pie_customizer.edit_pie_button.get_rna_type().properties
            panel_actions = importlib.import_module(f"{MODULE_NAME}.panel_actions")
            assert any(action.command == "VIEW3D_PT_view3d_cursor"
                       for action in panel_actions.discover_panel_actions())
            assert panel_actions.cancel_pending_popups in bpy.app.handlers.load_pre
            assert any(action.command == "NODE_PT_overlay"
                       for action in panel_actions.discover_panel_actions("NODE_EDITOR"))
            for operator in ('preview_menu', 'radial_menu', 'radial_editor', 'radial_demo'):
                try:
                    getattr(bpy.ops.pie_customizer, operator).get_rna_type()
                except (AttributeError, RuntimeError, KeyError):
                    pass
                else:
                    raise AssertionError(f'Experimental operator registered: {operator}')
            assert hasattr(bpy.ops.pie_customizer, "transfer_slot")
            assert hasattr(bpy.ops.pie_customizer, "undo_slot_transfer")
            quick_add = importlib.import_module(f"{MODULE_NAME}.quick_add")
            discovery = importlib.import_module(f"{MODULE_NAME}.discovery")
            command_catalog = importlib.import_module(
                f"{MODULE_NAME}.command_catalog"
            )
            operator_parameters = importlib.import_module(
                f"{MODULE_NAME}.operator_parameters"
            )
            assert hasattr(bpy.types, runtime.menu_id_for(menu))
            assert bpy.types.NODE_MT_context_menu in quick_add._node_context_menu_types
            assert (
                bpy.types.VIEW3D_PT_sculpt_context_menu
                in quick_add._sculpt_context_panel_types
            )
            assert hasattr(bpy.ops.pie_customizer, "quick_add_active_sculpt_brush")
            assert hasattr(bpy.ops.pie_customizer, "activate_sculpt_brush_profile")
            assert hasattr(bpy.ops.pie_customizer, "voxel_remesh")
            assert hasattr(bpy.ops.pie_customizer, "dynamic_topology_toggle")
            assert hasattr(bpy.ops.pie_customizer, "symmetrize")
            for operator_id in (
                "pie_customizer.voxel_remesh",
                "pie_customizer.dynamic_topology_toggle",
                "pie_customizer.symmetrize",
            ):
                assert operator_parameters.operator_has_editable_parameters(
                    operator_id
                ), operator_id
            voxel_remesh_action = command_catalog.action_by_id(
                "sculpt_voxel_remesh"
            )
            assert voxel_remesh_action.command == "pie_customizer.voxel_remesh()"
            assert voxel_remesh_action.operator_context == "INVOKE_DEFAULT"
            assert command_catalog.action_by_id("sculpt_dyntopo_toggle").command == (
                "pie_customizer.dynamic_topology_toggle()"
            )
            assert command_catalog.action_by_id("sculpt_symmetrize").command == (
                "pie_customizer.symmetrize()"
            )
            assert quick_add._default_suggested_icon("OPERATOR", "NODE_EDITOR") == "NODETREE"

            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
            bpy.ops.object.mode_set(mode="SCULPT")
            sculpt = bpy.context.tool_settings.sculpt
            mesh = bpy.context.object.data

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

            sculpt_option = quick_add.capture_button_property(
                button_context(sculpt, "show_low_resolution")
            )
            assert sculpt_option["path"] == (
                "context.tool_settings.sculpt.show_low_resolution"
            )
            mesh_mirror = quick_add.capture_button_property(
                button_context(mesh, "use_mirror_y")
            )
            assert mesh_mirror["path"] == "context.object.data.use_mirror_y"
            header_mirror = quick_add.capture_button_property(
                button_context(bpy.context.object, "use_mesh_mirror_y")
            )
            assert header_mirror["path"] == (
                "context.object.use_mesh_mirror_y"
            )
            header_mirror_before = bpy.context.object.use_mesh_mirror_y
            assert runtime.run_property_command(
                header_mirror["path"],
                bpy.context,
            ) == {"FINISHED"}
            assert (
                bpy.context.object.use_mesh_mirror_y is not header_mirror_before
            )
            radial_owner = mesh if hasattr(mesh, "radial_symmetry") else sculpt
            radial_owner_path = (
                "context.object.data"
                if radial_owner is mesh
                else "context.tool_settings.sculpt"
            )
            radial = quick_add.capture_button_property(
                button_context(radial_owner, "radial_symmetry")
            )
            assert radial["property_type"] == "INT_ARRAY"
            assert runtime.run_property_command(
                f"{radial_owner_path}.radial_symmetry = [2, 3, 4]",
                bpy.context,
            ) == {"FINISHED"}
            assert tuple(radial_owner.radial_symmetry) == (2, 3, 4)
            bpy.ops.object.mode_set(mode="OBJECT")
            bpy.ops.object.delete()

            legacy_remesh_slot = menu.slots[6]
            legacy_remesh_slot.enabled = False
            legacy_remesh_slot.slot_type = "OPERATOR"
            legacy_remesh_slot.command = "object.voxel_remesh()"
            legacy_remesh_slot.operator_context = "EXEC_DEFAULT"
            assert runtime.migrate_configurable_sculpt_actions(menu) == 1
            assert legacy_remesh_slot.command == "pie_customizer.voxel_remesh()"
            assert legacy_remesh_slot.operator_context == "INVOKE_DEFAULT"

            node_actions = discovery.discover_node_actions()
            minimum_node_actions = {
                (4, 2): 430,
                (4, 5): 465,
                (5, 2): 540,
            }.get(tuple(bpy.app.version[:2]), 400)
            assert len(node_actions) >= minimum_node_actions
            node_actions_by_id = {action.item_id: action for action in node_actions}
            assert "GeometryNodeMeshCircle" in node_actions_by_id
            mesh_circle = node_actions_by_id["GeometryNodeMeshCircle"]
            assert mesh_circle.command == (
                "node.add_node(type='GeometryNodeMeshCircle', use_transform=True)"
            )
            expected_node_label = runtime.node_type_label(
                "node.add_node",
                {"type": "GeometryNodeMeshCircle"},
            )
            assert expected_node_label and expected_node_label != "Add Node"
            legacy_node_slot = menu.slots[0]
            legacy_node_slot.enabled = True
            legacy_node_slot.slot_type = "OPERATOR"
            legacy_node_slot.label = "Add Node"
            legacy_node_slot.command = mesh_circle.command
            assert runtime.migrate_generic_node_labels(menu) == 1
            assert legacy_node_slot.label == expected_node_label
            brush_actions = discovery.discover_brush_asset_actions()
            assert brush_actions
            brush_action = next(
                action for action in brush_actions if action.label == "Clay Strips"
            )
            legacy_brush_slot = menu.slots[1]
            legacy_brush_slot.enabled = True
            legacy_brush_slot.slot_type = "OPERATOR"
            legacy_brush_slot.label = (
                "Activate Brush Asset"
                if bpy.app.version >= (4, 3, 0)
                else "Set Tool by Name"
            )
            legacy_brush_slot.icon = "PLAY"
            legacy_brush_slot.command = brush_action.command
            assert runtime.migrate_generic_brush_actions(menu) == 1
            assert legacy_brush_slot.label == "Clay Strips"
            expected_migrated_icon = (
                "SCULPTMODE_HLT"
                if bpy.app.version >= (4, 3, 0)
                else "BRUSH_DATA"
            )
            assert legacy_brush_slot.icon == expected_migrated_icon
            assert brush_action.icon == "SCULPTMODE_HLT"
            assert "Clay Strips" in runtime.brush_action_description(
                brush_action.command
            )
            brush_layout = RecordingLayout()
            runtime._draw_slot(brush_layout, legacy_brush_slot, bpy.context)
            brush_entry = brush_layout.entries[-1]
            assert brush_entry[0] == "pie_customizer.run_action"
            assert brush_entry[1].command == brush_action.command
            assert "Clay Strips" in brush_entry[1].tooltip

            toolbar_slot = menu.slots[2]
            toolbar_slot.enabled = True
            toolbar_slot.slot_type = "OPERATOR"
            toolbar_slot.label = "Set Tool by Name"
            toolbar_slot.icon = "PLAY"
            toolbar_slot.tool_icon = ""
            toolbar_slot.command = (
                "wm.tool_set_by_id(name='builtin.inset_faces')"
            )
            toolbar_slot.context_space_type = ""
            assert runtime.migrate_generic_toolbar_actions(menu) == 1
            assert toolbar_slot.label == "Inset Faces"
            assert toolbar_slot.icon == runtime.safe_icon("TOOL_SETTINGS")
            assert toolbar_slot.tool_icon == "ops.mesh.inset"
            assert toolbar_slot.context_space_type == "VIEW_3D"
            toolbar_layout = RecordingLayout()
            runtime._draw_slot(toolbar_layout, toolbar_slot, bpy.context)
            toolbar_entry = toolbar_layout.entries[-1]
            assert toolbar_entry[0] == "wm.tool_set_by_id", toolbar_entry
            assert toolbar_entry[1].name == "builtin.inset_faces"
            assert toolbar_entry[4].get("icon_value", 0) > 0, toolbar_entry
            registered_areas = {
                (keymap.name, keymap.space_type, keymap.region_type)
                for keymap, item in runtime._dynamic_keymaps
                if item.properties.name == runtime.menu_id_for(menu)
            }
            assert registered_areas == {
                ("3D View", "VIEW_3D", "WINDOW"),
                ("Node Editor", "NODE_EDITOR", "WINDOW"),
            }, registered_areas

            view = bpy.context.preferences.view
            original_language = view.language
            original_translate_interface = view.use_translate_interface
            original_translate_tooltips = view.use_translate_tooltips
            try:
                view.use_translate_interface = True
                view.use_translate_tooltips = True

                view.language = "en_US"
                assert bpy.app.translations.pgettext_iface("Catalog") == "Catalog"
                assert (
                    bpy.app.translations.pgettext_tip(
                        "Position of the slot inside the pie menu"
                    )
                    == "Position of the slot inside the pie menu"
                )

                view.language = "ru_RU"
                assert bpy.app.translations.pgettext_iface("Catalog") == "Каталог"
                assert (
                    bpy.app.translations.pgettext_tip(
                        "Position of the slot inside the pie menu"
                    )
                    == "Позиция слота внутри pie menu"
                )
            finally:
                view.language = original_language
                view.use_translate_interface = original_translate_interface
                view.use_translate_tooltips = original_translate_tooltips
        finally:
            addon_utils.disable(MODULE_NAME, default_set=True)
            if "panel_actions" in locals():
                assert not panel_actions._PENDING_POPUPS
                assert panel_actions.cancel_pending_popups not in bpy.app.handlers.load_pre
            if "quick_add" in locals():
                assert not quick_add._node_context_menu_types
                assert not quick_add._sculpt_context_panel_types
            sys.path.remove(str(root))
            for name in tuple(sys.modules):
                if name == "bl_ext" or name.startswith("bl_ext."):
                    sys.modules.pop(name, None)
            sys.modules.update(saved_extension_modules)

    print("PIE_CUSTOMIZER_EXTENSION_SMOKE_OK")


if __name__ == "__main__":
    main()
