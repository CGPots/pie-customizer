"""Exercise panel actions through a native pie and the experimental ring.

Use --factory-startup --enable-event-simulate --python this_file -- ROOT OUTPUT_PREFIX
Runs only in a disposable Blender; never saves preferences.
"""
import json
from pathlib import Path
import sys
import traceback

import addon_utils
import bpy

bpy.context.preferences.view.show_splash = False
bpy.context.preferences.use_preferences_save = False
args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
OUTPUT = Path(args[1])
STATE = {'panel_draws': 0}


def view_context():
    win = STATE['main_window']
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win, area=area, region=region)


def setup():
    assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    from pie_customizer import runtime
    STATE['main_window'] = bpy.context.window
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.name, menu.key = 'Panel Actions', 'F6'
    runtime.assign_slot_action(menu.slots[0], label='3D Cursor', icon='PIVOT_CURSOR',
                               slot_type='PANEL', command='VIEW3D_PT_view3d_cursor')
    prefs.active_menu_index = 0
    assert not runtime.rebuild_dynamic_menus()
    STATE['uid'] = menu.uid
    panel = bpy.types.Panel.bl_rna_get_subclass_py('VIEW3D_PT_view3d_cursor')
    original = panel.draw
    def counted(self, context):
        STATE['panel_draws'] += 1
        print('PANEL_DRAW', context.region.type, self.is_popover, flush=True)
        original(self, context)
    panel.draw = counted
    with view_context():
        r = bpy.context.region
        STATE['cursor'] = (r.x + r.width // 2, r.y + r.height // 2)
        STATE['main_window'].cursor_warp(*STATE['cursor'])


def native_pie():
    from pie_customizer import runtime
    with view_context():
        menu = runtime.get_preferences().pie_menus[0]
        assert bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=runtime.menu_id_for(menu)) == {'INTERFACE'}


def choose_native():
    STATE['previous_draws'] = STATE['panel_draws']
    # Native pie's left item is shortcut 4. Exercise Blender's event dispatch.
    win = STATE['main_window']
    x, y = STATE['cursor']
    win.event_simulate(type='FOUR', value='PRESS', x=x, y=y)
    win.event_simulate(type='FOUR', value='RELEASE', x=x, y=y)


def capture(name):
    from pie_customizer import panel_actions, radial_menu
    assert STATE['panel_draws'] > STATE.get('previous_draws', 0), 'Panel did not draw'
    assert not panel_actions._PENDING_POPUPS
    assert not radial_menu._ACTIVE
    with view_context():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=2)
        bpy.ops.screen.screenshot(filepath=str(OUTPUT) + '-' + name + '.png')
    STATE['previous_draws'] = STATE['panel_draws']


def hover_popup():
    # Dispatch a real pointer event over the popup before recording its frame.
    x, y = STATE['cursor']
    STATE['main_window'].event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + 1, y=y)


def close_popup():
    win = STATE['main_window']
    x, y = STATE['cursor']
    win.event_simulate(type='ESC', value='PRESS', x=x, y=y)
    win.event_simulate(type='ESC', value='RELEASE', x=x, y=y)


def radial_pie():
    from pie_customizer import runtime
    menu = runtime.get_preferences().pie_menus[0]
    menu.display_mode = 'RADIAL_12'
    runtime.assign_slot_action(menu.slots[3], label='3D Cursor', icon='PIVOT_CURSOR',
                               slot_type='PANEL', command='VIEW3D_PT_view3d_cursor')
    with view_context():
        assert bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=menu.uid) == {'RUNNING_MODAL'}


def choose_radial():
    from pie_customizer import radial_menu
    STATE['previous_draws'] = STATE['panel_draws']
    with view_context():
        op = radial_menu._ACTIVE[0]
        left, bottom, right, top = op._rects[0]
        x = int((left + right) / 2 + bpy.context.region.x)
        y = int((bottom + top) / 2 + bpy.context.region.y)
        STATE['cursor'] = (x, y)
        win = STATE['main_window']
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)


def catalog():
    from pie_customizer import runtime
    prefs = runtime.get_preferences()
    prefs.pie_menus[0].display_mode = 'NATIVE'
    prefs.catalog_mode = 'PANELS'
    prefs.command_search = '3D Cursor'
    with view_context():
        bpy.ops.preferences.addon_show(module='pie_customizer')
    STATE['prefs_window'] = next(w for w in bpy.context.window_manager.windows if w != STATE['main_window'])


def capture_catalog():
    with bpy.context.temp_override(window=STATE['prefs_window']):
        bpy.ops.screen.screenshot(filepath=str(OUTPUT) + '-catalog.png')


def scroll_catalog():
    win = STATE['prefs_window']
    area = next(a for a in win.screen.areas if a.type == 'PREFERENCES')
    for _ in range(15):
        win.event_simulate(type='WHEELDOWNMOUSE', value='PRESS',
                           x=area.width * 3 // 4, y=area.height // 2)


def shortcut():
    window = STATE['prefs_window']
    area = next(a for a in window.screen.areas if a.type == 'PREFERENCES')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.pie_customizer.configure_shortcut('INVOKE_DEFAULT', menu_uid=STATE['uid'])


def capture_shortcut():
    with bpy.context.temp_override(window=STATE['prefs_window']):
        bpy.ops.screen.screenshot(filepath=str(OUTPUT) + '-shortcut.png')


def finish():
    Path(str(OUTPUT) + '.json').write_text(json.dumps({'passed': True, 'panel_draws': STATE['panel_draws']}))
    print('PANEL_UI_SMOKE_OK', bpy.app.version_string, flush=True)
    bpy.ops.wm.quit_blender()


STEPS = iter((setup, native_pie, choose_native, hover_popup, lambda: capture('native'),
              close_popup, radial_pie, choose_radial, hover_popup, lambda: capture('radial'),
              close_popup, catalog, scroll_catalog, capture_catalog, shortcut,
              capture_shortcut, finish))


def run_next():
    # Relative delays leave time to dispatch events even after a slow startup.
    action = next(STEPS, None)
    if action is None:
        return None
    try:
        action()
    except Exception:
        message = traceback.format_exc()
        print(message, flush=True)
        Path(str(OUTPUT) + '.json').write_text(json.dumps({'passed': False, 'error': message}))
        bpy.ops.wm.quit_blender()
        return None
    return 1.0


bpy.app.timers.register(run_next, first_interval=2.0)
