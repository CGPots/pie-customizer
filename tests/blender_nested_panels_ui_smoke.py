"""Actual event-dispatch checks for nested pies and editor panel popups.

Run in disposable Blender with --factory-startup --enable-event-simulate.
Arguments after --: addon parent directory, output directory.
"""
import json
from pathlib import Path
import sys
import traceback

import addon_utils
import bpy

bpy.context.preferences.view.show_splash = False
bpy.context.preferences.use_preferences_save = False
ROOT, OUTPUT = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, ROOT)
OUTPUT = Path(OUTPUT)
OUTPUT.mkdir(parents=True, exist_ok=True)
STATE = {'errors': [], 'draws': {}, 'captures': []}
STEPS = []


def context():
    area = STATE['area']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=STATE['window'], area=area, region=region)


def event(kind, value='PRESS', x=None, y=None):
    px, py = STATE['cursor']
    STATE['window'].event_simulate(type=kind, value=value,
                                   x=px if x is None else x, y=py if y is None else y)


def hover():
    x, y = STATE['cursor']
    event('MOUSEMOVE', 'NOTHING', x + 1, y)


def choose():
    event('FOUR')
    event('FOUR', 'RELEASE')


def close():
    event('ESC')
    event('ESC', 'RELEASE')


def setup():
    assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    from pie_customizer import runtime
    STATE['window'] = bpy.context.window
    STATE['area'] = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    for name in ('Tools', 'Add Object', 'Primitives'):
        m = prefs.pie_menus.add()
        runtime.initialize_empty_menu(m)
        m.name, m.key = name, ''
    for i in range(2):
        target = prefs.pie_menus[i + 1]
        runtime.assign_slot_action(prefs.pie_menus[i].slots[0], label=target.name,
            icon='MENU_PANEL', slot_type='PIE', command=runtime.menu_id_for(target))
    runtime.assign_slot_action(prefs.pie_menus[2].slots[0], label='Add UV Sphere',
        icon='MESH_UVSPHERE', slot_type='OPERATOR', command='mesh.primitive_uv_sphere_add()')
    runtime.assign_slot_action(prefs.pie_menus[1].slots[1], label='Back to Tools',
        icon='BACK', slot_type='PIE', command=runtime.menu_id_for(prefs.pie_menus[0]))
    assert not runtime.rebuild_dynamic_menus()
    STATE['initial_objects'] = len(bpy.data.objects)
    with context():
        r = bpy.context.region
        STATE['cursor'] = (r.x + r.width // 2, r.y + r.height // 2)
        STATE['window'].cursor_warp(*STATE['cursor'])


def open_parent():
    from pie_customizer import runtime
    with context():
        assert bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT',
            name=runtime.menu_id_for(runtime.get_preferences().pie_menus[0])) == {'INTERFACE'}


def capture(name):
    from pie_customizer import panel_actions
    assert not STATE['errors'], STATE['errors']
    assert not panel_actions._PENDING_POPUPS
    with context():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=2)
        bpy.ops.screen.screenshot(filepath=str(OUTPUT / (name + '.png')))
    STATE['captures'].append(name)


def verify_action():
    assert len(bpy.data.objects) == STATE['initial_objects'] + 1
    assert bpy.context.object.name.startswith('Sphere')


def set_radial_target():
    from pie_customizer import runtime
    prefs = runtime.get_preferences()
    prefs.pie_menus[1].display_mode = 'RADIAL_12'
    # First ring rectangle is slot 3, pointing back to the native parent.
    runtime.assign_slot_action(prefs.pie_menus[1].slots[3], label='Back to Tools',
        icon='BACK', slot_type='PIE', command=runtime.menu_id_for(prefs.pie_menus[0]))
    assert not runtime.rebuild_dynamic_menus()


def choose_ring():
    from pie_customizer import radial_menu
    assert len(radial_menu._ACTIVE) == 1
    op = radial_menu._ACTIVE[0]
    left, bottom, right, top = op._rects[0]
    with context():
        x = int((left + right) / 2 + bpy.context.region.x)
        y = int((bottom + top) / 2 + bpy.context.region.y)
    STATE['cursor'] = (x, y)
    event('MOUSEMOVE', 'NOTHING')
    event('LEFTMOUSE')
    event('LEFTMOUSE', 'RELEASE')


def check_ring_closed():
    from pie_customizer import radial_menu
    assert not radial_menu._ACTIVE


def set_editor(space, identifier):
    from pie_customizer import runtime, panel_actions
    area = STATE['area']
    area.type = space
    if space == 'IMAGE_EDITOR':
        area.ui_type = 'UV'
        bpy.ops.object.mode_set(mode='EDIT')
    elif bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    menu = runtime.get_preferences().pie_menus[0]
    menu.name = 'Panel Test'
    runtime.assign_slot_action(menu.slots[0], label=identifier, icon='MENU_PANEL',
        slot_type='PANEL', command=identifier)
    assert not runtime.rebuild_dynamic_menus()
    cls = panel_actions.registered_panels()[identifier]
    original = cls.draw
    def draw(self, current_context):
        if self.is_popover:
            STATE['draws'][identifier] = STATE['draws'].get(identifier, 0) + 1
        try:
            original(self, current_context)
        except Exception:
            STATE['errors'].append(traceback.format_exc())
            raise
    cls.draw = draw
    STATE['panel_id'] = identifier
    with context():
        r = bpy.context.region
        STATE['cursor'] = (r.x + r.width // 2, r.y + r.height // 2)
        STATE['window'].cursor_warp(*STATE['cursor'])


def capture_panel():
    identifier = STATE['panel_id']
    assert STATE['draws'].get(identifier, 0) > 0, identifier
    capture(identifier)


def preferences_catalog(mode):
    from pie_customizer import runtime
    prefs = runtime.get_preferences()
    prefs.active_menu_index = 0
    prefs.catalog_mode = mode
    prefs.command_search = 'Overlay' if mode == 'PANELS' else ''
    prefs.panel_editor = 'NODE_EDITOR'
    if 'prefs_window' not in STATE:
        with context():
            bpy.ops.preferences.addon_show(module='pie_customizer')
        STATE['prefs_window'] = next(w for w in bpy.context.window_manager.windows
                                    if w != STATE['window'])


def scroll_preferences():
    win = STATE['prefs_window']
    area = next(a for a in win.screen.areas if a.type == 'PREFERENCES')
    for _ in range(18):
        win.event_simulate(type='WHEELDOWNMOUSE', value='PRESS',
                           x=area.width * 3 // 4, y=area.height // 2)


def capture_preferences(name):
    with bpy.context.temp_override(window=STATE['prefs_window']):
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=2)
        bpy.ops.screen.screenshot(filepath=str(OUTPUT / (name + '.png')))


def finish():
    (OUTPUT / 'result.json').write_text(json.dumps({**STATE_SUMMARY(), 'passed': True}, indent=2))
    print('NESTED_PANELS_UI_OK', bpy.app.version_string, flush=True)
    bpy.ops.wm.quit_blender()


def STATE_SUMMARY():
    return {key: STATE[key] for key in ('errors', 'draws', 'captures')}


STEPS.extend((setup, open_parent, choose, hover, lambda: capture('01-add-object-pie'),
              choose, hover, lambda: capture('02-primitives-pie'), choose, verify_action,
              set_radial_target, open_parent, choose, hover, lambda: capture('03-child-ring'),
              choose_ring, hover, check_ring_closed, lambda: capture('04-return-native'), close))
for space, identifier in (
    ('NODE_EDITOR', 'NODE_PT_overlay'), ('IMAGE_EDITOR', 'IMAGE_PT_uv_cursor'),
    ('PROPERTIES', 'RENDER_PT_format'), ('TEXT_EDITOR', 'TEXT_PT_properties'),
    ('GRAPH_EDITOR', 'GRAPH_PT_snapping'), ('SEQUENCE_EDITOR', 'SEQUENCER_PT_snapping'),
):
    STEPS.extend((lambda s=space, i=identifier: set_editor(s, i), open_parent,
                  choose, hover, capture_panel, close))
STEPS.extend((lambda: preferences_catalog('NESTED'), scroll_preferences,
              lambda: capture_preferences('nested-catalog'),
              lambda: preferences_catalog('PANELS'), scroll_preferences,
              lambda: capture_preferences('panel-catalog'),
              lambda: preferences_catalog('NESTED'), scroll_preferences,
              lambda: capture_preferences('nested-catalog'), finish))
ITERATOR = iter(STEPS)


def run_next():
    action = next(ITERATOR, None)
    if action is None:
        return None
    try:
        action()
    except Exception:
        message = traceback.format_exc()
        print(message, flush=True)
        (OUTPUT / 'result.json').write_text(json.dumps({**STATE_SUMMARY(), 'passed': False, 'error': message}, indent=2))
        bpy.ops.wm.quit_blender()
        return None
    return 0.8


bpy.app.timers.register(run_next, first_interval=2)
