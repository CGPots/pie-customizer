"""Real RNA, preset, editor and shortcut checks for native + twelve-button menus."""
import sys
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1]).resolve()))
sys.path.insert(0, str(Path(__file__).resolve().parent))
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
from pie_customizer import runtime, preferences, quick_add, slot_transfer  # noqa: E402
from pie_customizer.radial_layout import RADIAL_ORDER  # noqa: E402
from blender_editor_integration_smoke import Layout  # noqa: E402

prefs = runtime.get_preferences()
prefs.pie_menus.clear()
menu = prefs.pie_menus.add()
menu.uid = 'ring-test'
menu.name = 'Ring Test'
menu.display_mode = 'RADIAL_12'
menu.key = 'F6'
assert len(menu.slots) == 12
for i in range(12):
    runtime.assign_slot_action(menu.slots[i], label=f'Action {i}', icon='MESH_CUBE',
                              slot_type='OPERATOR', command='view3d.view_all()')
menu.active_slot_position = '11'
assert bpy.ops.pie_customizer.select_slot(menu_uid=menu.uid, position='11') == {'FINISHED'}
assert not runtime.rebuild_dynamic_menus()
assert any(kmi.idname == 'pie_customizer.radial_menu' and kmi.properties.menu_uid == menu.uid
           for _, kmi in runtime._dynamic_keymaps)
assert not runtime.has_pending_changes(prefs)
layout = Layout()
preferences._draw_slot_workspace(layout, prefs, menu, bpy.context)
buttons = [entry for entry in layout.operators if entry[0] == 'pie_customizer.select_slot']
assert sorted(int(e[2].position) for e in buttons) == sorted(RADIAL_ORDER)
assert quick_add._slot_for(menu, '11').label == 'Action 11'
assert slot_transfer.resolve_slot(prefs.pie_menus, menu.uid, '11')[1].label == 'Action 11'
serialized = runtime.serialize_menus(prefs)
runtime.load_menus(prefs, serialized, replace=True)
menu = prefs.pie_menus[0]
assert menu.display_mode == 'RADIAL_12' and menu.slots[11].label == 'Action 11'
assert len(menu.slots) == 12
# Switching mode must not erase any of the four extra actions.
menu.active_slot_position = '11'
menu.display_mode = 'NATIVE'
assert menu.active_slot_position == '0'
assert len(menu.slots) == 12 and menu.slots[11].label == 'Action 11'
assert quick_add._slot_for(menu, '11') is None
assert not runtime.rebuild_dynamic_menus()
assert any(kmi.idname == 'wm.call_menu_pie' for _, kmi in runtime._dynamic_keymaps)
serialized = runtime.serialize_menus(prefs)
runtime.load_menus(prefs, serialized, replace=True)
menu = prefs.pie_menus[0]
menu.display_mode = 'RADIAL_12'
assert menu.slots[11].label == 'Action 11'
assert bpy.ops.pie_customizer.quick_add_operator(
    source_operator_id="view3d.view_all", source_label="Quick Added 12",
    source_command="view3d.view_all(center=True)", menu_uid=menu.uid,
    slot_position="11", replace_existing=True) == {"FINISHED"}
assert menu.slots[11].label == "Quick Added 12"
assert bpy.ops.pie_customizer.transfer_slot(operation="SWAP", source_menu_uid=menu.uid,
    source_position="11", destination_menu_uid=menu.uid, destination_position="8") == {"FINISHED"}
assert menu.slots[8].label == "Quick Added 12"
assert bpy.ops.pie_customizer.undo_slot_transfer() == {"FINISHED"}
assert menu.slots[11].label == "Quick Added 12"
assert bpy.ops.pie_customizer.duplicate_menu() == {'FINISHED'}
assert len(prefs.pie_menus[1].slots) == 12
assert prefs.pie_menus[1].display_mode == 'RADIAL_12'
assert not runtime.rebuild_dynamic_menus()
# Native menu still starts with eight slots.
native = prefs.pie_menus.add()
runtime.initialize_empty_menu(native)
assert len(native.slots) == 8
assert bpy.ops.pie_customizer.select_slot(menu_uid=native.uid, position='11') == {'CANCELLED'}
# A new experimental ring starts with only +, and grows one visible position at
# a time. Explicit empty positions survive presets and duplication.
from pie_customizer.radial_layout import radial_slot_visible  # noqa: E402
native.display_mode = 'RADIAL_12'
layout = Layout()
preferences._draw_position_grid(layout, prefs, native)
assert not [e for e in layout.operators if e[0] == 'pie_customizer.select_slot']
assert len([e for e in layout.operators if e[0] == 'pie_customizer.add_radial_slot']) == 1
for count in range(1, 13):
    assert bpy.ops.pie_customizer.add_radial_slot(menu_uid=native.uid) == {'FINISHED'}
    assert sum(radial_slot_visible(slot) for slot in native.slots) == count
assert bpy.ops.pie_customizer.add_radial_slot(menu_uid=native.uid) == {'CANCELLED'}
native_uid = native.uid
serialized = runtime.serialize_menus(prefs)
runtime.load_menus(prefs, serialized, replace=True)
native = next(m for m in prefs.pie_menus if m.uid == native_uid)
assert all(s.radial_visible for s in native.slots)
assert bpy.ops.pie_customizer.clear_slot(menu_uid=native.uid, slot_position='3') == {'FINISHED'}
assert sum(radial_slot_visible(s) for s in native.slots) == 11
assert bpy.ops.pie_customizer.add_radial_slot(menu_uid=native.uid) == {'FINISHED'}
assert native.active_slot_position == '3'
addon_utils.disable('pie_customizer', default_set=True)
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
addon_utils.disable('pie_customizer', default_set=True)
print('PIE_CUSTOMIZER_RADIAL_SMOKE_OK')
