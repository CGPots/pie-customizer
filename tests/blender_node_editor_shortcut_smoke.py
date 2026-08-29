"""Exercise Node Editor and combined-editor pie menu shortcuts in Blender."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import addon_utils
import bpy


def _registered_keymaps(runtime, menu_id):
    return {
        (keymap.name, keymap.space_type, keymap.region_type)
        for keymap, item in runtime._dynamic_keymaps
        if item.idname == "wm.call_menu_pie" and item.properties.name == menu_id
    }


def _item_signature(item):
    return (
        item.idname,
        item.type,
        item.value,
        bool(item.ctrl),
        bool(item.shift),
        bool(item.alt),
        bool(item.oskey),
        item.properties.name,
    )


def main():
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))

    module = addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    assert module is not None

    from pie_customizer import runtime

    prefs = bpy.context.preferences.addons["pie_customizer"].preferences
    prefs.pie_menus.clear()
    keyconfig = bpy.context.window_manager.keyconfigs.addon
    node_keymap = keyconfig.keymaps.get("Node Editor")
    if node_keymap is None:
        node_keymap = keyconfig.keymaps.new(
            name="Node Editor",
            space_type="NODE_EDITOR",
            region_type="WINDOW",
        )
    foreign_item = node_keymap.keymap_items.new(
        "wm.call_menu",
        type="F12",
        value="PRESS",
        shift=True,
    )
    foreign_item.properties.name = "NODE_MT_add"
    foreign_before = _item_signature(foreign_item)

    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.uid = uuid.uuid4().hex
    menu.name = "Viewport and Nodes"
    menu.key = "F8"
    menu.ctrl = True
    menu.keymap_context = "VIEW_3D"

    result = bpy.ops.pie_customizer.configure_shortcut(
        "EXEC_DEFAULT",
        menu_uid=menu.uid,
        keymap_context="VIEW_3D_NODE_EDITOR",
        event_value="PRESS",
    )
    assert result == {"FINISHED"}, result
    assert menu.keymap_context == "VIEW_3D_NODE_EDITOR"

    menu_id = runtime.menu_id_for(menu)
    expected = {
        ("3D View", "VIEW_3D", "WINDOW"),
        ("Node Editor", "NODE_EDITOR", "WINDOW"),
    }
    assert set(runtime.keymap_tuples(menu)) == expected
    assert _registered_keymaps(runtime, menu_id) == expected
    assert len(runtime._dynamic_keymaps) == 2
    assert _item_signature(foreign_item) == foreign_before

    serialized = runtime.serialize_menus(prefs)
    assert serialized[0]["keymap_context"] == "VIEW_3D_NODE_EDITOR"
    runtime.load_menus(prefs, serialized, replace=True)
    imported = prefs.pie_menus[0]
    assert imported.keymap_context == "VIEW_3D_NODE_EDITOR"
    assert not runtime.rebuild_dynamic_menus(bpy.context)
    assert _registered_keymaps(runtime, runtime.menu_id_for(imported)) == expected
    assert _item_signature(foreign_item) == foreign_before

    runtime.load_menus(
        prefs,
        [{"uid": "legacy-view", "name": "Legacy 3D View", "slots": []}],
        replace=True,
    )
    legacy = prefs.pie_menus[0]
    assert legacy.keymap_context == "VIEW_3D"

    addon_utils.disable("pie_customizer", default_set=True)
    assert not runtime._dynamic_keymaps
    assert not runtime._dynamic_menu_classes
    assert _item_signature(foreign_item) == foreign_before
    node_keymap.keymap_items.remove(foreign_item)
    print("PIE_CUSTOMIZER_NODE_EDITOR_SHORTCUT_OK", bpy.app.version_string)


if __name__ == "__main__":
    main()
