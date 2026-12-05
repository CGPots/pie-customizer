"""Regression checks for preference redraw, shortcut clearing, names and panel actions.

blender --background --factory-startup --python-exit-code 1 --python this_file -- ROOT
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
sys.path.insert(0, str(ROOT))
bpy.context.preferences.use_preferences_save = False
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
from pie_customizer import runtime, preferences, panel_actions, preset, slot_transfer, editor_preview  # noqa: E402

prefs = runtime.get_preferences()
prefs.pie_menus.clear()
parent = prefs.pie_menus.add()
runtime.initialize_empty_menu(parent)
parent.name = 'Tools'
parent.key, parent.ctrl, parent.shift = 'F6', True, True
parent.keymap_context = 'VIEW_3D_NODE_EDITOR'
child = prefs.pie_menus.add()
runtime.initialize_empty_menu(child)
# Simulate saved pre-upgrade property storage.
child['name'] = 'Original'
assert child.name == 'Original'
child.key = 'F7'
for index, label in enumerate(('Original', 'My custom button')):
    runtime.assign_slot_action(parent.slots[index], label=label, icon='MENU_PANEL',
                               slot_type='MENU', command=runtime.menu_id_for(child))
assert not runtime.rebuild_dynamic_menus()
for name in ('Rename', 'Renamed twice', 'Add Object'):
    child.name = name
    assert parent.slots[0].label == name
    assert parent.slots[1].label == 'My custom button'
assert not runtime.rebuild_dynamic_menus()
assert getattr(bpy.types, runtime.menu_id_for(child)).bl_label == 'Add Object'
assert getattr(bpy.types, runtime.list_menu_id_for(child)).bl_label == 'Add Object'

# Stable UI state must not be written from draw(). Changing selection still works.
prefs.active_menu_index = 0
preferences._sync_menu_hierarchy_entries(prefs)
class WriteGuard:
    def __getattr__(self, name):
        return getattr(prefs, name)
    def __setattr__(self, name, value):
        raise AssertionError(f'Redundant RNA write during stable draw: {name}')
preferences._sync_menu_hierarchy_entries(WriteGuard())
prefs.active_menu_index = 1
preferences._sync_menu_hierarchy_entries(prefs)
assert prefs.menu_hierarchy_entries[prefs.active_hierarchy_index].menu_uid == child.uid
preferences._sync_menu_hierarchy_entries(WriteGuard())

# Clearing removes both editor bindings, but preserves foreign and sibling bindings.
km = bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='Window', space_type='EMPTY')
foreign = km.keymap_items.new('wm.call_menu', type='F10', value='PRESS')
foreign.properties.name = 'VIEW3D_MT_view'
foreign_id = foreign.id
assert len(runtime._dynamic_keymaps) == 3
assert bpy.ops.pie_customizer.clear_shortcut(menu_uid=parent.uid) == {'FINISHED'}
assert len(runtime._dynamic_keymaps) == 1
assert runtime.has_applied_configuration(prefs)
assert any(item.id == foreign_id for item in km.keymap_items)
assert not parent.key and not any((parent.ctrl, parent.shift, parent.alt, parent.oskey))
assert parent.enabled and hasattr(bpy.types, runtime.menu_id_for(parent))
assert child.key == 'F7'
assert bpy.ops.pie_customizer.clear_shortcut(menu_uid=parent.uid) == {'FINISHED'}
assert not runtime.rebuild_dynamic_menus()
assert len(runtime._dynamic_keymaps) == 1

# Catalog contains native panels, and tracks third-party registration dynamically.
actions = panel_actions.discover_panel_actions()
assert any(a.command == 'VIEW3D_PT_view3d_cursor' and a.slot_type == 'PANEL' for a in actions)
class PC_TEST_PT_panel(bpy.types.Panel):
    bl_idname = 'PC_TEST_PT_panel'
    bl_label = 'Temporary Add-on Panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    @classmethod
    def poll(cls, context):
        return False
    def draw(self, context):
        self.layout.label(text='Never opened')
bpy.utils.register_class(PC_TEST_PT_panel)
assert 'PC_TEST_PT_panel' in panel_actions.registered_view_panels()
area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
with bpy.context.temp_override(area=area, region=region):
    assert panel_actions.panel_error('VIEW3D_PT_view3d_cursor', bpy.context) == ''
    assert panel_actions.panel_error('PC_TEST_PT_panel', bpy.context) == 'panel_unavailable'
    assert bpy.ops.pie_customizer.open_panel(panel_id='PC_TEST_PT_panel') == {'CANCELLED'}
    assert bpy.ops.pie_customizer.open_panel(panel_id='MISSING_PT_panel') == {'CANCELLED'}
    assert bpy.ops.pie_customizer.open_panel(panel_id='VIEW3D_PT_view3d_cursor') == {'FINISHED'}
    assert len(panel_actions._PENDING_POPUPS) == 1
    callback = next(iter(panel_actions._PENDING_POPUPS))
    assert bpy.app.timers.is_registered(callback)
    panel_actions.cancel_pending_popups()
    assert not panel_actions._PENDING_POPUPS and not bpy.app.timers.is_registered(callback)
bpy.utils.unregister_class(PC_TEST_PT_panel)
assert 'PC_TEST_PT_panel' not in panel_actions.registered_view_panels()
assert panel_actions.panel_error('VIEW3D_PT_view3d_cursor', SimpleNamespace(area=None)) == 'panel_wrong_editor'

prefs.active_menu_index = 1
child.active_slot_position = '0'
assert bpy.ops.pie_customizer.assign_browser_action(
    label='3D Cursor', icon='MENU_PANEL', slot_type='PANEL',
    command='VIEW3D_PT_view3d_cursor') == {'FINISHED'}
class Layout:
    def operator(self, name, **kwargs):
        self.name, self.properties = name, SimpleNamespace()
        return self.properties
layout = Layout()
runtime._draw_slot(layout, child.slots[0], bpy.context)
assert layout.name == 'pie_customizer.open_panel'
assert layout.properties.panel_id == 'VIEW3D_PT_view3d_cursor'
assert slot_transfer.slot_state(child.slots[0])['slot_type'] == 'PANEL'
assert editor_preview.snapshot_preview_slots(child)[0].assigned
payload = runtime.serialize_menus(prefs)
assert preset.normalize_preset_items(payload)[1]['slots'][0]['slot_type'] == 'PANEL'
runtime.load_menus(prefs, payload, replace=True)
assert runtime.serialize_menus(prefs) == payload
assert not runtime.rebuild_dynamic_menus()
assert len(runtime._dynamic_keymaps) == 1
# Clearing a shortcut must not hide unrelated edits that still need Apply.
prefs.pie_menus[0].name = 'Pending edit'
assert runtime.has_pending_changes(prefs)
assert bpy.ops.pie_customizer.clear_shortcut(menu_uid=prefs.pie_menus[1].uid) == {'FINISHED'}
assert runtime.has_pending_changes(prefs)
assert not runtime._dynamic_keymaps
print('FEEDBACK_FIXES_SMOKE_OK', bpy.app.version_string, len(actions), 'panels')
