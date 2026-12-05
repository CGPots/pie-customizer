"""Exercise editor targets, registration state and icon routing in real Blender."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


class Layout:
    def __init__(self):
        self.operators = []
        self.labels = []

    def operator(self, operator_id, **kwargs):
        properties = SimpleNamespace()
        self.operators.append((operator_id, kwargs, properties))
        return properties

    def label(self, **kwargs):
        self.labels.append(kwargs.get("text", ""))

    def __getattr__(self, name):
        return lambda *args, **kwargs: self


def main():
    sys.path.insert(0, str(Path(sys.argv[sys.argv.index("--") + 1]).resolve()))
    assert addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    from pie_customizer import preferences, runtime, slot_transfer
    from pie_customizer.localization import t

    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    for uid in ("first", "second"):
        menu = prefs.pie_menus.add()
        menu.uid, menu.name = uid, uid
        runtime.initialize_empty_menu(menu)
        runtime.assign_slot_action(
            menu.slots[0], label="Custom bevel", icon="HEART",
            slot_type="OPERATOR", command="mesh.bevel(offset=0.2, segments=4)",
        )
    first, second = prefs.pie_menus
    first.slots[0].enabled = False
    first.slots[0].tool_icon = "ops.mesh.bevel"
    first.active_slot_position = "0"
    prefs.active_menu_index = 1
    before = runtime.serialize_menus(prefs)

    # Every button carries the drawn menu UID, not whichever menu is now active.
    for language in ("en_US", "ru_RU"):
        bpy.context.preferences.view.language = language
        bpy.context.preferences.view.use_translate_interface = True
        layout = Layout()
        preferences._draw_slot_workspace(layout, prefs, first, bpy.context)
        selects = [entry for entry in layout.operators if entry[0] == "pie_customizer.select_slot"]
        assert len(selects) == 8
        assert {entry[2].position for entry in selects} == {str(i) for i in range(8)}
        assert all(entry[2].menu_uid == first.uid for entry in selects)
        selected = next(entry for entry in selects if entry[2].position == "0")
        assert selected[1]["depress"] and selected[1]["icon"] == "HIDE_ON"
        transfers = [entry[2] for entry in layout.operators if entry[0] == "pie_customizer.transfer_slot"]
        assert {entry.operation for entry in transfers} == {"COPY", "MOVE", "SWAP"}
        assert all(entry.source_menu_uid == first.uid and entry.source_position == "0" for entry in transfers)
        icon = next(entry[2] for entry in layout.operators if entry[0] == "pie_customizer.choose_slot_icon")
        assert icon.menu_uid == first.uid and icon.slot_position == "0"
        assert icon.quick_add_session == ""
        assert t(prefs, "editor_direction_0") not in layout.labels
    assert runtime.serialize_menus(prefs) == before

    assert bpy.ops.pie_customizer.select_slot(menu_uid=first.uid, position="3") == {"FINISHED"}
    assert first.active_slot_position == "3" and second.active_slot_position == "0"
    assert bpy.ops.pie_customizer.rebuild() == {"FINISHED"}
    assert not runtime.has_pending_changes(prefs)
    bpy.ops.pie_customizer.select_slot(menu_uid=first.uid, position="0")
    assert not runtime.has_pending_changes(prefs)
    bpy.ops.pie_customizer.choose_slot_icon(menu_uid=first.uid, slot_position="0", icon="MESH_CUBE")
    assert first.slots[0].icon == "MESH_CUBE" and not first.slots[0].tool_icon
    assert runtime.has_pending_changes(prefs)
    assert slot_transfer.slot_state(second.slots[0])["icon"] == "HEART"
    bpy.ops.pie_customizer.clear_slot(menu_uid=first.uid, slot_position="0")
    assert first.slots[0].slot_type == "SEPARATOR"
    assert second.slots[0].command == "mesh.bevel(offset=0.2, segments=4)"
    assert bpy.ops.pie_customizer.select_slot(menu_uid="deleted", position="0") == {"CANCELLED"}
    print("PIE_CUSTOMIZER_EDITOR_INTEGRATION_SMOKE_OK")


if __name__ == "__main__":
    main()
