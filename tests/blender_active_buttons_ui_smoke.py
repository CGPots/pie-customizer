"""Render native selection colors and execute a highlighted toggle in isolated UI."""
import json
from pathlib import Path
import sys
import traceback
import addon_utils
import bpy

ROOT, OUTPUT = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, ROOT)
OUTPUT = Path(OUTPUT)
OUTPUT.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.use_preferences_save = False
STATE = {}


def ctx():
    area = STATE['area']
    return bpy.context.temp_override(window=STATE['window'], area=area,
        region=next(r for r in area.regions if r.type == 'WINDOW'))


def key(kind):
    for value in ('PRESS', 'RELEASE'):
        STATE['window'].event_simulate(type=kind, value=value)


def setup():
    assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    from pie_customizer import runtime
    STATE['window'] = bpy.context.window
    STATE['area'] = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.name = 'Active Buttons'
    actions = (
        ('Object Mode', 'OBJECT_DATAMODE', 'OPERATOR', "object.mode_set(mode='OBJECT')"),
        ('Edit Mode', 'EDITMODE_HLT', 'OPERATOR', "object.mode_set(mode='EDIT')"),
        ('Solid', 'SHADING_SOLID', 'OPERATOR', "wm.context_set_enum(data_path='space_data.shading.type', value='SOLID')"),
        ('Wireframe', 'SHADING_WIRE', 'OPERATOR', "wm.context_set_enum(data_path='space_data.shading.type', value='WIREFRAME')"),
        ('Overlays', 'OVERLAY', 'PROPERTY', 'context.space_data.overlay.show_overlays'),
        ('Snap', 'SNAP_ON', 'PROPERTY', 'context.scene.tool_settings.use_snap'),
        ('X-Ray', 'XRAY', 'OPERATOR', 'view3d.toggle_xray()'),
        ('Add Cube', 'MESH_CUBE', 'OPERATOR', 'mesh.primitive_cube_add()'),
    )
    for slot, (label, icon, kind, command) in zip(menu.slots, actions):
        runtime.assign_slot_action(slot, label=label, icon=icon, slot_type=kind, command=command)
    runtime.rebuild_dynamic_menus()
    STATE['menu'] = menu
    STATE['before'] = runtime.serialize_menus(prefs)
    with ctx():
        bpy.context.space_data.shading.type = 'SOLID'
        bpy.context.space_data.shading.show_xray = False
        bpy.context.space_data.overlay.show_overlays = True
        bpy.context.scene.tool_settings.use_snap = False


def open_menu():
    from pie_customizer import runtime
    with ctx():
        r = bpy.context.region
        x, y = r.x + r.width // 2, r.y + r.height // 2
        STATE['window'].cursor_warp(x, y)
        STATE['window'].event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=runtime.menu_id_for(STATE['menu']))


def capture(name, expected):
    from pie_customizer import runtime
    with ctx():
        active = [i for i, slot in enumerate(STATE['menu'].slots[:8]) if runtime.slot_is_active(slot, bpy.context)]
        assert active == expected, active
        bpy.ops.screen.screenshot(filepath=str(OUTPUT / (name + '.png')))
    assert runtime.serialize_menus(runtime.get_preferences()) == STATE['before']


def change_outside():
    with ctx():
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.space_data.shading.type = 'WIREFRAME'
        bpy.context.space_data.shading.show_xray_wireframe = True
        bpy.context.space_data.overlay.show_overlays = False
        bpy.context.scene.tool_settings.use_snap = True


def finish():
    with ctx():
        assert bpy.context.space_data.overlay.show_overlays, 'Native pie action must still execute'
    (OUTPUT / 'result.json').write_text(json.dumps({'passed': True}))
    print('ACTIVE_BUTTONS_UI_OK', flush=True)
    bpy.ops.wm.quit_blender()


STEPS = iter((setup, open_menu, lambda: capture('01-object-solid', [0, 2, 4]),
    lambda: key('ESC'), change_outside, open_menu,
    lambda: capture('02-edit-wireframe', [1, 3, 5, 6]), lambda: key('SEVEN'), finish))


def step():
    try:
        action = next(STEPS, None)
        if action is None:
            return None
        action()
        return 0.8
    except Exception:
        (OUTPUT / 'result.json').write_text(json.dumps({'error': traceback.format_exc()}))
        traceback.print_exc()
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(step, first_interval=2)
