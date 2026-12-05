"""Check that draft previews cannot execute operators, properties, or submenus."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import addon_utils
import bpy


class RecordingPie:
    def __init__(self):
        self.directions = []

    def separator(self):
        self.directions.append(None)

    def row(self, **_kwargs):
        row = RecordingRow()
        self.directions.append(row)
        return row


class RecordingRow:
    def __init__(self):
        self.enabled = True
        self.operator_id = ""
        self.arguments = {}
        self.properties = SimpleNamespace()

    def operator(self, operator_id, **kwargs):
        self.operator_id = operator_id
        self.arguments = kwargs
        return self.properties


def main():
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))
    assert addon_utils.enable("pie_customizer", default_set=True, persistent=False)

    from pie_customizer import editor_preview, runtime

    # Allows this independently-owned module to be tested before root integration.
    additionally_registered = []
    for cls in editor_preview.CLASSES:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)
            additionally_registered.append(cls)

    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.name = "Unapplied Sculpt and Nodes"
    menu.enabled = False
    menu.mode_filter_enabled = True
    menu.allowed_modes = {"SCULPT"}
    menu.keymap_context = "NODE_EDITOR"
    definitions = (
        ("OPERATOR", "object.delete()", "Custom Delete", True, "TRASH", ""),
        ("PROPERTY", "context.scene.frame_current = 999", "Frame", True, "TIME", ""),
        ("MENU", "VIEW3D_MT_add", "My Submenu", True, "ADD", ""),
        ("OPERATOR", "mesh.primitive_cube_add()", "Disabled Cube", False, "MESH_CUBE", ""),
        ("SEPARATOR", "", "", False, "NONE", ""),
        ("OPERATOR", "node.add_node(type='ShaderNodeMath')", "Custom Node", True, "NODE", ""),
        ("OPERATOR", "sculpt.symmetrize()", "Sculpt", True, "SCULPTMODE_HLT", ""),
        ("OPERATOR", "not valid python (", "Native Tool", True, "TOOL_SETTINGS", "ops.mesh.inset"),
    )
    for slot, values in zip(menu.slots, definitions):
        slot.slot_type, slot.command, slot.label, slot.enabled, slot.icon, slot.tool_icon = values

    before = runtime.serialize_menus(prefs)
    before_scene = (bpy.context.scene.frame_current, tuple(bpy.data.objects.keys()))
    snapshot = editor_preview.snapshot_preview_slots(menu)
    assert len(snapshot) == 8
    assert snapshot[0].label == "Custom Delete"
    assert not snapshot[3].enabled and snapshot[3].assigned
    assert not snapshot[4].assigned
    assert snapshot[7].tool_icon == "ops.mesh.inset"
    assert all(not hasattr(slot, "command") for slot in snapshot)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Preview attempted to execute a configured action")

    with (
        patch.object(runtime, "run_operator_command", forbidden),
        patch.object(runtime, "run_property_command", forbidden),
        patch.object(runtime, "_draw_slot", forbidden),
        patch.object(runtime, "draw_menu_as_list", forbidden),
        patch.object(runtime, "rebuild_dynamic_menus", forbidden),
    ):
        pie = RecordingPie()
        editor_preview.draw_preview_slots(pie, snapshot, prefs)
        assert len(pie.directions) == 8
        assert pie.directions[4] is None
        assert pie.directions[3].enabled is False
        for row in filter(None, pie.directions):
            assert row.operator_id == "pie_customizer.preview_item"
            assert vars(row.properties).keys() == {"tooltip"}
            assert bpy.ops.pie_customizer.preview_item(
                "EXEC_DEFAULT", tooltip=row.properties.tooltip,
            ) == {"FINISHED"}
        assert pie.directions[0].arguments["text"] == "Custom Delete"
        assert pie.directions[7].arguments.get("icon_value", 0) > 0
        assert bpy.ops.pie_customizer.preview_menu(
            "EXEC_DEFAULT", menu_uid=menu.uid,
        ) == {"CANCELLED"}

    assert before == runtime.serialize_menus(prefs)
    assert before_scene == (bpy.context.scene.frame_current, tuple(bpy.data.objects.keys()))

    # A snapshot survives edits/removal of its source; it never holds RNA slots.
    menu.slots[0].label = "Later edit"
    assert snapshot[0].label == "Custom Delete"
    menu_uid = menu.uid
    prefs.pie_menus.clear()
    reports = []
    proxy = SimpleNamespace(
        menu_uid=menu_uid,
        report=lambda level, message: reports.append((level, message)),
    )
    assert editor_preview.PC_OT_PreviewMenu.invoke(
        proxy, bpy.context, None,
    ) == {"CANCELLED"}
    assert reports
    missing_slots = editor_preview.snapshot_preview_slots(SimpleNamespace(slots=[]))
    assert len(missing_slots) == 8
    assert not any(slot.assigned for slot in missing_slots)

    for cls in reversed(additionally_registered):
        bpy.utils.unregister_class(cls)
    addon_utils.disable("pie_customizer", default_set=True)
    print("PIE_CUSTOMIZER_EDITOR_PREVIEW_SMOKE_OK")


if __name__ == "__main__":
    main()
