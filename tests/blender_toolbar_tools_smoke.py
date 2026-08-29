"""Audit toolbar-tool Quick Add metadata and native icons inside Blender."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


class FakeProperties:
    def __init__(self, identifier, name, descriptors, values, explicitly_set):
        self.bl_rna = SimpleNamespace(
            identifier=identifier,
            name=name,
            properties=descriptors,
        )
        self._explicitly_set = set(explicitly_set)
        for key, value in values.items():
            setattr(self, key, value)

    def is_property_set(self, identifier):
        return identifier in self._explicitly_set


class RecordingLayout:
    def __init__(self):
        self.entries = []

    def operator(self, operator_id, text, **kwargs):
        properties = SimpleNamespace()
        self.entries.append((operator_id, properties, text, kwargs))
        return properties


def descriptor(identifier, property_type):
    return SimpleNamespace(identifier=identifier, type=property_type, is_array=False)


def main():
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))

    module = addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    assert module is not None

    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    from pie_customizer import quick_add, runtime

    spaces = ("VIEW_3D", "IMAGE_EDITOR", "NODE_EDITOR", "SEQUENCE_EDITOR")
    audited = {}
    icons = set()
    metadata_mismatches = []
    for space_type in spaces:
        tool_class = runtime._toolbar_tool_class(space_type)
        assert tool_class is not None, space_type
        entries = set()
        for mode, tools in tool_class.tools_all():
            for item in ToolSelectPanelHelper._tools_flatten_with_dynamic(
                tools,
                context=None,
            ):
                if item is None:
                    continue
                tool_id = getattr(item, "idname", "")
                if not tool_id or tool_id.startswith("builtin_brush."):
                    continue
                entries.add((str(mode or ""), tool_id))
                icon = runtime.normalize_tool_icon_name(getattr(item, "icon", ""))
                if icon:
                    icons.add(icon)
                metadata = runtime.toolbar_tool_metadata(
                    "wm.tool_set_by_id",
                    {"name": tool_id, "space_type": space_type},
                    space_type,
                    context_mode=str(mode or ""),
                )
                assert metadata is not None, (space_type, mode, tool_id)
                assert metadata["label"] not in {"", "Set Tool by Name"}, metadata
                assert metadata["space_type"] == space_type
                expected_label = bpy.app.translations.pgettext_iface(
                    str(getattr(item, "label", "") or tool_id)
                )
                expected_icon = runtime.normalize_tool_icon_name(
                    getattr(item, "icon", "")
                )
                if (
                    metadata["label"] != expected_label
                    or metadata["icon"] != expected_icon
                ):
                    metadata_mismatches.append(
                        (
                            space_type,
                            str(mode or ""),
                            tool_id,
                            expected_label,
                            expected_icon,
                            metadata,
                        )
                    )
        assert entries, space_type
        audited[space_type] = len(entries)

    minimum_total = {
        (4, 2): 245,
        (4, 5): 260,
        (5, 2): 270,
    }.get(tuple(bpy.app.version[:2]), 220)
    assert sum(audited.values()) >= minimum_total, audited
    assert not metadata_mismatches, metadata_mismatches[:10]
    minimum_icons = {
        (4, 2): 100,
        (4, 5): 98,
        (5, 2): 103,
    }.get(tuple(bpy.app.version[:2]), 90)
    assert len(icons) >= minimum_icons, len(icons)
    missing_icons = sorted(icon for icon in icons if runtime.tool_icon_value(icon) <= 0)
    assert not missing_icons, missing_icons

    inset = runtime.toolbar_tool_metadata(
        "wm.tool_set_by_id",
        {"name": "builtin.inset_faces"},
        "VIEW_3D",
        context_mode="EDIT_MESH",
    )
    assert inset is not None
    assert inset["label"] == "Inset Faces", inset
    assert inset["icon"] == "ops.mesh.inset", inset
    assert runtime.icon_draw_kwargs("PLAY", inset["icon"]).get("icon_value", 0) > 0
    assert runtime.normalize_tool_icon_name("../../unsafe") == ""

    captured = quick_add.capture_button_operator(
        SimpleNamespace(
            button_operator=FakeProperties(
                "WM_OT_tool_set_by_id",
                "Set Tool by Name",
                (
                    descriptor("rna_type", "POINTER"),
                    descriptor("name", "STRING"),
                ),
                {"name": "builtin.inset_faces"},
                {"name"},
            ),
            space_data=None,
            mode="EDIT_MESH",
        )
    )
    assert captured == {
        "operator_id": "wm.tool_set_by_id",
        "label": "Inset Faces",
        "command": "wm.tool_set_by_id(name='builtin.inset_faces')",
        "space_type": "",
        "tool_icon": "ops.mesh.inset",
    }, captured
    assert quick_add._operator_suggested_icon(
        captured["command"],
        "VIEW_3D",
        "EDIT_MESH",
    ) == runtime.safe_icon("TOOL_SETTINGS")

    old_slot = SimpleNamespace(
        enabled=True,
        slot_type="OPERATOR",
        label="Set Tool by Name",
        icon="PLAY",
        tool_icon="",
        command=captured["command"],
        context_space_type="",
        operator_context="INVOKE_DEFAULT",
    )
    custom_slot = SimpleNamespace(
        enabled=True,
        slot_type="OPERATOR",
        label="My Inset",
        icon="COLOR",
        tool_icon="",
        command=captured["command"],
        context_space_type="VIEW_3D",
        operator_context="INVOKE_DEFAULT",
    )
    menu = SimpleNamespace(slots=(old_slot, custom_slot))
    assert runtime.migrate_generic_toolbar_actions(menu) == 1
    assert old_slot.label == "Inset Faces"
    assert old_slot.icon == runtime.safe_icon("TOOL_SETTINGS")
    assert old_slot.tool_icon == "ops.mesh.inset"
    assert old_slot.context_space_type == "VIEW_3D"
    assert custom_slot.label == "My Inset"
    assert custom_slot.icon == "COLOR"
    assert custom_slot.tool_icon == ""

    layout = RecordingLayout()
    runtime._draw_slot(layout, old_slot, bpy.context)
    entry = layout.entries[-1]
    assert entry[0] == "wm.tool_set_by_id", entry
    assert entry[1].name == "builtin.inset_faces"
    assert entry[3].get("icon_value", 0) > 0, entry
    assert "icon" not in entry[3], entry

    addon_utils.disable("pie_customizer", default_set=True)
    print(
        "PIE_CUSTOMIZER_TOOLBAR_TOOLS_SMOKE_OK",
        bpy.app.version_string,
        audited,
        len(icons),
    )


if __name__ == "__main__":
    main()
