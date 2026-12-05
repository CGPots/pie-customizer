"""Validate transactional editing, preservation and rollback without executing actions."""
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1]).resolve()))
bpy.context.preferences.use_preferences_save = False
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
from pie_customizer import runtime, direct_edit, slot_transfer  # noqa: E402
from pie_customizer.preferences import _searchable_browser_actions  # noqa: E402

prefs = runtime.get_preferences()
prefs.pie_menus.clear()
for name in ('Parent', 'Child'):
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.name, menu.key = name, ''
parent, child = prefs.pie_menus
runtime.assign_slot_action(parent.slots[0], label='Original', icon='MESH_CUBE',
                           slot_type='OPERATOR', command='mesh.primitive_cube_add()')
assert not runtime.rebuild_dynamic_menus()
slot = parent.slots[0]
objects_before = len(bpy.data.objects)
before = slot_transfer.slot_state(slot)
base = dict(menu_uid=parent.uid, slot_position=0, slot_type='OPERATOR', label='Edited',
            icon='MESH_CUBE', enabled=True, operator_context='EXEC_DEFAULT')
edit = bpy.ops.pie_customizer.edit_pie_button
assert edit(**base, command='missing_operator.no_such_action()') == {'CANCELLED'}
assert slot_transfer.slot_state(slot) == before
assert edit(**base, command='mesh.primitive_cube_add(size=4)') == {'FINISHED'}
assert slot.label == 'Edited' and slot.operator_context == 'EXEC_DEFAULT'
assert len(bpy.data.objects) == objects_before
assert edit(menu_uid=parent.uid, slot_position=0, slot_type='PIE', label='Go to Child',
            target_menu=child.uid, enabled=True) == {'FINISHED'}
assert slot.command == runtime.menu_id_for(child)
assert edit(menu_uid=parent.uid, slot_position=0, slot_type='MENU', label='External',
            custom_target=True, command='VIEW3D_MT_add', enabled=True) == {'FINISHED'}
assert slot.command == 'VIEW3D_MT_add'
area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
with bpy.context.temp_override(area=area):
    assert edit(menu_uid=parent.uid, slot_position=0, slot_type='PROPERTY', label='Overlay',
        command='bpy.context.space_data.overlay.show_overlays', enabled=True) == {'FINISHED'}
assert slot.context_space_type == 'VIEW_3D'
# Search shares Preferences' catalog and aliases, but only changes the draft.
catalog = _searchable_browser_actions(prefs)
draft = SimpleNamespace(as_pointer=lambda: 42,
    command_search='', command='old command', label='old label')
direct_edit._COMMAND_DRAFTS[42] = SimpleNamespace(actions=catalog, mode='EDIT_MESH',
    choices={direct_edit.command_choice(a): a for a in catalog}, catalog_command=None)
search_before = runtime.serialize_menus(prefs)
for query in ('Side of Active', 'Select Axis', 'mesh.select_axis'):
    choices = direct_edit.command_candidates(draft, bpy.context, query)
    selected = next(text for text, info in choices if 'mesh.select_axis()' in text)
    draft.command_search = selected
    direct_edit.select_command(draft, bpy.context)
    assert draft.command == 'mesh.select_axis()'
    assert draft.slot_type == 'OPERATOR' and draft.enabled
assert runtime.serialize_menus(prefs) == search_before
assert len(bpy.data.objects) == objects_before
for query in ('', 'Cube', 'context.space_data.overlay.show_overlays'):
    assert direct_edit.command_candidates(draft, bpy.context, query)
assert not direct_edit.command_candidates(draft, bpy.context, 'zzzz_nonexistent_command_zzzz')
draft.command_search = 'unmatched partial input'
direct_edit.select_command(draft, bpy.context)
assert draft.command == 'mesh.select_axis()'
# Duplicate captions retain distinct candidate identifiers.
assert len({direct_edit.command_choice(a) for a in catalog}) == len(catalog)
for action in catalog:
    if action.kind == 'BRUSH_TOOL':
        draft.command_search = direct_edit.command_choice(action)
        direct_edit.select_command(draft, bpy.context)
        assert draft.command == action.command
        assert draft.icon == runtime.safe_icon(action.icon)
direct_edit.reset_command_drafts()
# Stale editor cannot overwrite a concurrent change.
before = slot_transfer.slot_state(slot)
fake = SimpleNamespace(**base, command='mesh.primitive_cube_add()', _before=before,
                       report=lambda *args: None)
slot.label = 'Concurrent edit'
assert direct_edit.PC_OT_EditPieButton.apply_changes(fake, bpy.context) == {'CANCELLED'}
assert slot.label == 'Concurrent edit'
# A failed rebuild restores all persistent metadata.
fake._before = slot_transfer.slot_state(slot)
fake._initial_icon = 'MESH_CUBE'
original_rebuild = runtime.rebuild_dynamic_menus
calls = []
def reject_once(context=None):
    calls.append(True)
    return ['Test registration failure'] if len(calls) == 1 else original_rebuild(context)
runtime.rebuild_dynamic_menus = reject_once
try:
    assert direct_edit.PC_OT_EditPieButton.apply_changes(fake, bpy.context) == {'CANCELLED'}
    assert slot_transfer.slot_state(slot) == fake._before
finally:
    runtime.rebuild_dynamic_menus = original_rebuild
assert edit(menu_uid=parent.uid, slot_position=0, slot_type='SEPARATOR') == {'FINISHED'}
assert slot.slot_type == 'SEPARATOR' and not slot.command
assert len(bpy.data.objects) == objects_before
addon_utils.disable('pie_customizer', default_set=True)
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
addon_utils.disable('pie_customizer', default_set=True)
print('DIRECT_EDIT_SMOKE_OK')
