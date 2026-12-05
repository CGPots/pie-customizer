"""Active native buttons read live RNA, preserve actions, and never run commands.

blender --background --factory-startup --python this_file -- ROOT
"""
import sys
from pathlib import Path
from types import SimpleNamespace
import addon_utils
import bpy

sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1]).resolve()))
sys.path.insert(0, str(Path(__file__).parent))
assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
from pie_customizer import runtime  # noqa: E402
from blender_editor_integration_smoke import Layout  # noqa: E402

prefs = runtime.get_preferences()
prefs.pie_menus.clear()
menu = prefs.pie_menus.add()
runtime.initialize_empty_menu(menu)
slot = menu.slots[0]
area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')


def check(command, expected, kind='OPERATOR', required=''):
    runtime.assign_slot_action(slot, label='Custom label', icon='HEART',
        slot_type=kind, command=command)
    slot.context_space_type = required
    before = runtime.serialize_menus(prefs)
    assert runtime.slot_is_active(slot, bpy.context) is expected, (command, expected)
    layout = Layout()
    runtime._draw_slot(layout, slot, bpy.context)
    assert len(layout.operators) == 1, command
    _, options, _ = layout.operators[0]
    assert options.get('depress', False) is expected, (command, options)
    assert options['text'] == 'Custom label' and options['icon'] == 'HEART'
    assert runtime.serialize_menus(prefs) == before


with bpy.context.temp_override(area=area, region=region):
    obj = bpy.context.active_object
    check("object.mode_set(mode='OBJECT')", True)
    check("object.mode_set(mode='EDIT')", False)
    bpy.ops.object.mode_set(mode='EDIT')
    check("object.mode_set(mode='EDIT')", True)
    check('object.editmode_toggle()', True)
    check("object.mode_set(mode='OBJECT')", False)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.mode_set(mode='SCULPT')
    check("object.mode_set(mode='SCULPT')", True)
    check('sculpt.sculptmode_toggle()', True)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = None
    check("object.mode_set(mode='OBJECT')", False)
    bpy.context.view_layer.objects.active = obj

    view = bpy.context.space_data
    for mode in ('SOLID', 'WIREFRAME', 'MATERIAL', 'RENDERED'):
        view.shading.type = mode
        for value in ('SOLID', 'WIREFRAME', 'MATERIAL', 'RENDERED'):
            check(f"wm.context_set_enum(data_path='space_data.shading.type', value='{value}')", mode == value)
            check(f"context.space_data.shading.type = '{value}'", mode == value, 'PROPERTY')
        assert view.shading.type == mode
    view.shading.type = 'SOLID'
    for value in (True, False):
        view.overlay.show_overlays = value
        bpy.context.scene.tool_settings.use_snap = value
        check('context.space_data.overlay.show_overlays', value, 'PROPERTY', 'VIEW_3D')
        check('context.space_data.overlay.show_overlays', False, 'PROPERTY', 'NODE_EDITOR')
        check("wm.context_toggle(data_path='space_data.overlay.show_overlays')", value)
        check('context.scene.tool_settings.use_snap', value, 'PROPERTY')
        check('context.scene.tool_settings.use_snap = False', not value, 'PROPERTY')
        check("wm.context_set_boolean(data_path='scene.tool_settings.use_snap', value=True)", value)
        assert view.overlay.show_overlays == value
        assert bpy.context.scene.tool_settings.use_snap == value
    view.shading.show_xray = True
    view.shading.show_xray_wireframe = False
    check('view3d.toggle_xray()', True)
    view.shading.type = 'WIREFRAME'
    check('view3d.toggle_xray()', False)
    view.shading.show_xray_wireframe = True
    check('view3d.toggle_xray()', True)

    check('mesh.primitive_cube_add()', False)
    check('context.scene.frame_current = 1', False, 'PROPERTY')
    check('context.scene.missing_property', False, 'PROPERTY')
    check('context.__class__.__name__', False, 'PROPERTY')
    check('wm.context_toggle(data_path=123)', False)
    check('object.mode_set(mode=unknown())', False)
    slot.enabled = False
    assert not runtime.slot_is_active(slot, bpy.context)
    slot.enabled = True
    objects = len(bpy.data.objects)
    check('mesh.primitive_cube_add()', False)
    assert len(bpy.data.objects) == objects

    # The same command reads the invoking viewport, never another area's state.
    view.overlay.show_overlays = True
    other_area = next(a for a in bpy.context.screen.areas if a != area)
    old_type = other_area.type
    other_area.type = 'VIEW_3D'
    other_area.spaces.active.overlay.show_overlays = False
    with bpy.context.temp_override(area=other_area):
        check('context.space_data.overlay.show_overlays', False, 'PROPERTY')
    check('context.space_data.overlay.show_overlays', True, 'PROPERTY')
    other_area.type = old_type

    # Missing editor/object state fails closed, not the entire menu.
    assert not runtime.slot_is_active(slot, SimpleNamespace(space_data=None))

print('ACTIVE_BUTTONS_SMOKE_OK', bpy.app.version_string)
