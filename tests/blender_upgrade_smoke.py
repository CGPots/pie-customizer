"""Enable 1.1.5, retain its real RNA preferences, then upgrade to this source."""

import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile
import addon_utils
import bpy

ROOT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
bpy.context.preferences.use_preferences_save = False
with tempfile.TemporaryDirectory(prefix="pc-upgrade-") as directory:
    old = Path(directory) / "pie_customizer"
    old.mkdir()
    with ZipFile(ROOT / "dist/pie_customizer-1.1.5.zip") as bundle:
        bundle.extractall(old)
    sys.path.insert(0, directory)
    assert addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    oldmod = sys.modules["pie_customizer"]
    assert oldmod.bl_info["version"] == (1, 1, 5)
    runtime = oldmod.runtime
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    for name in ("Основное", "Tools"):
        m = prefs.pie_menus.add()
        runtime.initialize_empty_menu(m)
        m.name = name
    parent, child = prefs.pie_menus
    parent.key = "F6"
    parent.ctrl = True
    parent.keymap_context = "VIEW_3D_NODE_EDITOR"
    runtime.assign_slot_action(
        parent.slots[0],
        label="Моя сфера",
        icon="MESH_UVSPHERE",
        slot_type="OPERATOR",
        command="mesh.primitive_uv_sphere_add(segments=24)",
    )
    runtime.assign_slot_action(
        parent.slots[1],
        label="Overlays",
        icon="OVERLAY",
        slot_type="PROPERTY",
        command="context.space_data.overlay.show_overlays",
    )
    parent.slots[1].enabled = False
    runtime.assign_slot_action(
        parent.slots[2],
        label="My tools",
        icon="MENU_PANEL",
        slot_type="MENU",
        command=runtime.menu_id_for(child),
    )
    assert not runtime.rebuild_dynamic_menus()
    saved = copy.deepcopy(runtime.serialize_menus(prefs))
    json.loads(json.dumps(saved))
    addon_utils.disable("pie_customizer", default_set=False)
    for name in tuple(sys.modules):
        if name == "pie_customizer" or name.startswith("pie_customizer."):
            del sys.modules[name]
    sys.path.remove(directory)
    sys.path.insert(0, str(ROOT))
    importlib.invalidate_caches()
    assert addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    from pie_customizer import runtime, radial_layout

    prefs = runtime.get_preferences()

    def compare():
        upgraded = runtime.serialize_menus(prefs)
        assert len(upgraded) == len(saved)
        for before, after in zip(saved, upgraded):
            for key, value in before.items():
                if key == "slots":
                    assert len(after[key]) == len(value) == 8
                    for a, b in zip(value, after[key]):
                        for field, expected in a.items():
                            assert b[field] == expected, (field, b[field], expected)
                else:
                    assert after[key] == value, (key, after[key], value)

    compare()
    assert not runtime.rebuild_dynamic_menus()
    assert all(kmi.idname == "wm.call_menu_pie" for _, kmi in runtime._dynamic_keymaps)
    runtime.load_menus(prefs, saved, replace=True)
    compare()
    # An alpha preset keeps extra actions as data but runs a native eight-slot pie.
    alpha = copy.deepcopy(runtime.serialize_menus(prefs)[0])
    alpha["display_mode"] = "RADIAL_12"
    alpha["slots"] += [dict(alpha["slots"][0], label="Reserved " + str(i)) for i in range(4)]
    runtime.load_menus(prefs, [alpha], replace=True)
    menu = prefs.pie_menus[0]
    menu["active_slot_position"] = 11
    runtime.ensure_menu_shape(menu)
    assert menu.active_slot_position == "0"
    assert len(menu.slots) == 12 and menu.slots[11].label == "Reserved 3"
    assert not radial_layout.is_radial(menu) and radial_layout.slot_count(menu) == 8
    assert not runtime.rebuild_dynamic_menus()
    assert all(kmi.idname == "wm.call_menu_pie" for _, kmi in runtime._dynamic_keymaps)
    assert runtime.serialize_menus(prefs)[0]["slots"][11]["label"] == "Reserved 3"
    addon_utils.disable("pie_customizer", default_set=True)
print("UPGRADE_115_TO_116_OK", bpy.app.version_string)
