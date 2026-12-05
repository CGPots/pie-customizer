"""Regression checks for pie chaining, menu-name search aliases and editor panels."""
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
import bmesh

sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1]).resolve()))
bpy.context.preferences.use_preferences_save = False
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
from pie_customizer import runtime, panel_actions, discovery, menu_hierarchy, preset, slot_transfer  # noqa: E402

prefs = runtime.get_preferences()
prefs.pie_menus.clear()
parent = prefs.pie_menus.add()
runtime.initialize_empty_menu(parent)
parent.name = 'Tools'
child = prefs.pie_menus.add()
runtime.initialize_empty_menu(child)
child.name = 'Add Object'
for index, kind in enumerate(('PIE', 'MENU')):
    runtime.assign_slot_action(parent.slots[index], label=child.name, icon='MENU_PANEL',
                               slot_type=kind, command=runtime.menu_id_for(child))
# A deliberate return link must not recurse while drawing the hierarchy.
runtime.assign_slot_action(child.slots[0], label=parent.name, icon='BACK',
                           slot_type='PIE', command=runtime.menu_id_for(parent))
assert not runtime.rebuild_dynamic_menus()
assert prefs.nested_menu_style == 'PIE'
rows = menu_hierarchy.build_menu_hierarchy(prefs.pie_menus, [runtime.menu_id_for(m) for m in prefs.pie_menus])
assert len(rows) == 2
child.name = 'Renamed Child'
assert parent.slots[0].label == parent.slots[1].label == 'Renamed Child'
assert not runtime.rebuild_dynamic_menus()

class Layout:
    def operator(self, name, **kwargs):
        self.call, self.name, self.props = 'operator', name, SimpleNamespace()
        return self.props
    def menu(self, name, **kwargs):
        self.call, self.name = 'menu', name
layout = Layout()
runtime._draw_slot(layout, parent.slots[0], bpy.context)
assert layout.name == 'pie_customizer.open_pie' and layout.props.menu_id == runtime.menu_id_for(child)
runtime._draw_slot(layout, parent.slots[1], bpy.context)
assert layout.call == 'menu' and layout.name == runtime.list_menu_id_for(child)
area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
with bpy.context.temp_override(area=area, region=region):
    assert not runtime.pie_menu_error(runtime.menu_id_for(child), bpy.context)
    assert bpy.ops.pie_customizer.open_pie(menu_id=runtime.menu_id_for(child)) == {'FINISHED'}
    assert len(panel_actions._PENDING_POPUPS) == 1
    panel_actions.cancel_pending_popups()
    child.enabled = False
    assert bpy.ops.pie_customizer.open_pie(menu_id=runtime.menu_id_for(child)) == {'CANCELLED'}
    child.enabled = True
    child.mode_filter_enabled, child.allowed_modes = True, {'EDIT_MESH'}
    assert runtime.pie_menu_error(runtime.menu_id_for(child), bpy.context) == 'pie_unavailable'
    child.mode_filter_enabled = False
    assert bpy.ops.pie_customizer.open_pie(menu_id='MISSING_MT_pie') == {'CANCELLED'}

payload = runtime.serialize_menus(prefs)
assert preset.normalize_preset_items(payload)[0]['slots'][0]['slot_type'] == 'PIE'
runtime.load_menus(prefs, payload, replace=True)
assert runtime.serialize_menus(prefs) == payload
assert slot_transfer.slot_state(prefs.pie_menus[0].slots[0])['slot_type'] == 'PIE'

# Operator uses the menu name while preserving the real bpy.ops identifier.
actions = discovery.discover_operator_actions()
for query in ('Side of Active', 'Select Axis', 'mesh.select_axis'):
    matches = discovery.filter_actions(actions, query, rank_matches=True)
    assert any(a.command == 'mesh.select_axis()' for a in matches[:5]), query
assert next(a for a in actions if a.item_id == 'mesh.select_axis').label == 'Side of Active'
# Execute on a mesh with one active vertex, as required by Blender's operator.
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='DESELECT')
bm = bmesh.from_edit_mesh(bpy.context.object.data)
bm.verts.ensure_lookup_table()
bm.verts[0].select_set(True)
bm.select_history.add(bm.verts[0])
bmesh.update_edit_mesh(bpy.context.object.data)
assert bpy.ops.mesh.select_axis(axis='X', sign='POS') == {'FINISHED'}
assert sum(v.select for v in bm.verts) > 1
bpy.ops.object.mode_set(mode='OBJECT')

panels = panel_actions.registered_panels()
for identifier, space in (
    ('VIEW3D_PT_view3d_cursor', 'VIEW_3D'), ('NODE_PT_overlay', 'NODE_EDITOR'),
    ('IMAGE_PT_uv_cursor', 'IMAGE_EDITOR'), ('GRAPH_PT_snapping', 'GRAPH_EDITOR'),
    ('TEXT_PT_properties', 'TEXT_EDITOR'), ('RENDER_PT_format', 'PROPERTIES'),
    ('OUTLINER_PT_filter', 'OUTLINER'), ('SEQUENCER_PT_snapping', 'SEQUENCE_EDITOR'),
):
    assert identifier in panels, identifier
    assert panels[identifier].bl_space_type == space
    filtered = panel_actions.discover_panel_actions(space)
    assert any(a.command == identifier for a in filtered)
    assert all(panels[a.command].bl_space_type == space for a in filtered)
    wrong = SimpleNamespace(area=SimpleNamespace(type='CONSOLE'))
    assert panel_actions.panel_error(identifier, wrong) == 'panel_wrong_editor'
assert all('INSTANCED' not in getattr(c, 'bl_options', ()) for c in panels.values())
class PC_TEST_PT_parent(bpy.types.Panel):
    bl_label = 'Parent'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    @classmethod
    def poll(cls, context):
        return False
    def draw(self, context):
        pass
class PC_TEST_PT_child(bpy.types.Panel):
    bl_label = 'Child'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = 'PC_TEST_PT_parent'
    def draw(self, context):
        pass
bpy.utils.register_class(PC_TEST_PT_parent)
bpy.utils.register_class(PC_TEST_PT_child)
with bpy.context.temp_override(area=area, region=region):
    assert panel_actions.panel_error('PC_TEST_PT_child', bpy.context) == 'panel_unavailable'
bpy.utils.unregister_class(PC_TEST_PT_child)
bpy.utils.unregister_class(PC_TEST_PT_parent)
# Validate real editor contexts without saving a workspace or preferences.
for identifier, space in (('NODE_PT_overlay', 'NODE_EDITOR'), ('IMAGE_PT_uv_cursor', 'IMAGE_EDITOR'),
                          ('TEXT_PT_properties', 'TEXT_EDITOR'), ('RENDER_PT_format', 'PROPERTIES')):
    area.type = space
    if space == 'IMAGE_EDITOR':
        area.ui_type = 'UV'
        bpy.ops.object.mode_set(mode='EDIT')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(area=area, region=region):
        assert not panel_actions.panel_error(identifier, bpy.context), identifier
        assert bpy.ops.pie_customizer.open_panel(panel_id=identifier) == {'FINISHED'}
        panel_actions.cancel_pending_popups()
    if space == 'IMAGE_EDITOR':
        bpy.ops.object.mode_set(mode='OBJECT')
area.type = 'VIEW_3D'
addon_utils.disable('pie_customizer', default_set=True)
assert not panel_actions._PENDING_POPUPS
print('NESTED_PANELS_SMOKE_OK', bpy.app.version_string, len(panels), 'panels')
