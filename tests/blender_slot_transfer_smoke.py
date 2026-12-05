"""Run against factory-startup Blender; no scene operations or saved user preferences."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


class RecordingLayout:
    def __init__(self):
        self.labels = []
        self.properties = []

    def box(self):
        return self

    def column(self, **kwargs):
        return self

    def label(self, **kwargs):
        self.labels.append(kwargs["text"])

    def prop(self, owner, name, **kwargs):
        self.properties.append(name)


def main():
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))
    assert addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    from pie_customizer import runtime, slot_transfer

    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    source = prefs.pie_menus.add()
    source.uid = "transfer-source"
    source.name = "Source"
    runtime.initialize_empty_menu(source)
    destination = prefs.pie_menus.add()
    destination.uid = "transfer-destination"
    destination.name = "Destination"
    runtime.initialize_empty_menu(destination)
    first = source.slots[0]
    first.enabled = False
    first.label = "My inset"
    first.icon = "HEART"
    first.tool_icon = "ops.mesh.inset"
    first.command = "mesh.inset(thickness=0.15)"
    first.slot_type = "OPERATOR"
    first.operator_context = "EXEC_DEFAULT"
    first.context_space_type = "VIEW_3D"
    original = slot_transfer.slot_state(first)

    fields = {prop.identifier for prop in first.bl_rna.properties if prop.identifier != "rna_type"}
    assert fields == set(slot_transfer.SLOT_DEFAULTS), fields
    kwargs = dict(source_menu_uid=source.uid, source_position="0",
                  destination_menu_uid=destination.uid, destination_position="2")
    assert bpy.ops.pie_customizer.transfer_slot("EXEC_DEFAULT", operation="COPY", **kwargs) == {"FINISHED"}
    assert slot_transfer.slot_state(destination.slots[2]) == original
    assert slot_transfer.slot_state(first) == original
    assert slot_transfer.can_undo_transfer(prefs)
    assert bpy.ops.pie_customizer.undo_slot_transfer() == {"FINISHED"}
    assert slot_transfer.slot_state(destination.slots[2]) == slot_transfer.SLOT_DEFAULTS

    destination.slots[2].enabled = True
    destination.slots[2].slot_type = "MENU"
    destination.slots[2].label = "Nested custom menu"
    destination.slots[2].command = "PC_MT_nested_reference"
    target_before = slot_transfer.slot_state(destination.slots[2])
    assert bpy.ops.pie_customizer.transfer_slot("EXEC_DEFAULT", operation="SWAP", **kwargs) == {"FINISHED"}
    assert slot_transfer.slot_state(first) == target_before
    assert slot_transfer.slot_state(destination.slots[2]) == original
    prefs.pie_menus.move(0, 1)
    source, first = slot_transfer.resolve_slot(prefs.pie_menus, kwargs["source_menu_uid"], "0")
    destination, _ = slot_transfer.resolve_slot(prefs.pie_menus, kwargs["destination_menu_uid"], "2")
    assert bpy.ops.pie_customizer.undo_slot_transfer() == {"FINISHED"}
    assert slot_transfer.slot_state(first) == original
    assert slot_transfer.slot_state(destination.slots[2]) == target_before

    try:
        bpy.ops.pie_customizer.transfer_slot("EXEC_DEFAULT", operation="MOVE", **kwargs)
    except RuntimeError as exc:
        assert "Confirm replacement" in str(exc), str(exc)
    else:
        raise AssertionError("Occupied move was not rejected")
    assert slot_transfer.slot_state(first) == original
    assert bpy.ops.pie_customizer.transfer_slot(
        "EXEC_DEFAULT", operation="MOVE", replace_existing=True, **kwargs,
    ) == {"FINISHED"}
    assert slot_transfer.slot_state(first) == slot_transfer.SLOT_DEFAULTS
    assert slot_transfer.slot_state(destination.slots[2]) == original
    destination.slots[2].label = "Later edit"
    assert not slot_transfer.can_undo_transfer(prefs)
    assert not bpy.ops.pie_customizer.undo_slot_transfer.poll()
    destination.slots[2].label = original["label"]
    assert bpy.ops.pie_customizer.undo_slot_transfer() == {"FINISHED"}

    # Native submenu references cannot become direct self-references after transfer.
    first.slot_type = "MENU"
    for menu_id in (runtime.menu_id_for(destination), runtime.list_menu_id_for(destination)):
        first.command = menu_id
        try:
            bpy.ops.pie_customizer.transfer_slot(
                "EXEC_DEFAULT", operation="SWAP", **kwargs,
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError("Self-referencing submenu transfer was not rejected")
        assert slot_transfer.slot_state(destination.slots[2]) == target_before
        assert first.command == menu_id
    first.slot_type = original["slot_type"]
    first.command = original["command"]

    # The dialog chooses an empty target and clears stale replacement permission.
    calls = []
    context = SimpleNamespace(
        preferences=bpy.context.preferences,
        window_manager=SimpleNamespace(invoke_props_dialog=lambda *args, **values: calls.append(values)),
    )
    dialog = SimpleNamespace(
        **kwargs, operation="COPY", replace_existing=True,
        report=lambda *args: None, layout=RecordingLayout(),
    )
    slot_transfer.PC_OT_TransferSlot.invoke(dialog, context, None)
    assert dialog.destination_menu_uid == source.uid
    assert dialog.destination_position != "0"
    assert not dialog.replace_existing
    assert calls[0]["title"] == "Copy to…", calls
    slot_transfer.PC_OT_TransferSlot.draw(dialog, context)
    assert "After confirmation" in dialog.layout.labels
    assert "My inset" in dialog.layout.labels
    assert "Disabled (kept)" in dialog.layout.labels
    assert "replace_existing" not in dialog.layout.properties
    dialog.destination_menu_uid = destination.uid
    dialog.destination_position = "2"
    dialog.layout = RecordingLayout()
    slot_transfer.PC_OT_TransferSlot.draw(dialog, context)
    assert "replace_existing" in dialog.layout.properties

    slot_transfer.reset_transfer_history()
    assert not slot_transfer.can_undo_transfer(prefs)
    print("PIE_CUSTOMIZER_SLOT_TRANSFER_SMOKE_OK")


if __name__ == "__main__":
    main()
