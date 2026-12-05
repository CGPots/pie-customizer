"""Exercise navigation, cancel/apply and radial RMB through real UI events.

Disposable Blender: --factory-startup --enable-event-simulate --python ... -- ROOT OUTPUT
"""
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
STATE = {'routes': [], 'captures': [], 'errors': []}


def ctx():
    area = STATE['area']
    return bpy.context.temp_override(window=STATE['window'], area=area,
        region=next(r for r in area.regions if r.type == 'WINDOW'))


def event(kind, value='PRESS'):
    STATE['window'].event_simulate(type=kind, value=value, x=STATE['cursor'][0], y=STATE['cursor'][1])


def key(kind):
    event(kind)
    event(kind, 'RELEASE')


def hover():
    event('MOUSEMOVE', 'NOTHING')


def capture(name):
    with ctx():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=2)
        bpy.ops.screen.screenshot(filepath=str(OUTPUT / (name + '.png')))
    STATE['captures'].append(name)


def setup():
    assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    from pie_customizer import runtime, direct_edit, slot_transfer
    STATE['window'] = bpy.context.window
    STATE['area'] = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    for name in ('Tools', 'Objects'):
        menu = prefs.pie_menus.add()
        runtime.initialize_empty_menu(menu)
        menu.name, menu.key = name, ''
    parent, child = prefs.pie_menus
    runtime.assign_slot_action(parent.slots[0], label='Objects', icon='MENU_PANEL',
        slot_type='PIE', command=runtime.menu_id_for(child))
    runtime.assign_slot_action(child.slots[0], label='Cube', icon='MESH_CUBE',
        slot_type='OPERATOR', command='mesh.primitive_cube_add()')
    assert not runtime.rebuild_dynamic_menus()
    STATE['before'] = runtime.serialize_menus(prefs)
    STATE['objects'] = len(bpy.data.objects)
    original_draw = runtime.draw_navigated_pie
    def track_draw(layout, menu, context, route):
        STATE['routes'].append(list(route))
        return original_draw(layout, menu, context, route)
    runtime.draw_navigated_pie = track_draw
    original_invoke = direct_edit.PC_OT_EditPieButton.invoke
    def track_invoke(self, context, ev):
        STATE['editor'] = self
        return original_invoke(self, context, ev)
    direct_edit.PC_OT_EditPieButton.invoke = track_invoke
    original_edit_draw = direct_edit.PC_OT_EditPieButton.draw
    def edit_draw(self, context):
        try:
            return original_edit_draw(self, context)
        except Exception:
            STATE['errors'].append(traceback.format_exc())
            raise
    direct_edit.PC_OT_EditPieButton.draw = edit_draw
    STATE['slot_state'] = slot_transfer.slot_state(child.slots[0])
    with ctx():
        region = bpy.context.region
        STATE['cursor'] = (region.x + region.width // 2, region.y + region.height // 2)
        STATE['window'].cursor_warp(*STATE['cursor'])


def open_root():
    from pie_customizer import runtime
    with ctx():
        bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=runtime.menu_id_for(runtime.get_preferences().pie_menus[0]))


def verify_child():
    from pie_customizer import runtime
    prefs = runtime.get_preferences()
    assert STATE['routes'][-1] == [m.uid for m in prefs.pie_menus]
    assert runtime.serialize_menus(prefs) == STATE['before']
    capture('01-breadcrumb-back')


def verify_return():
    from pie_customizer import runtime
    assert STATE['routes'][-1] == [runtime.get_preferences().pie_menus[0].uid]
    capture('02-return-root')


def open_edit():
    from pie_customizer import runtime
    with ctx():
        bpy.ops.pie_customizer.edit_pie_menu('EXEC_DEFAULT', menu_uid=runtime.get_preferences().pie_menus[1].uid)


def change_draft():
    STATE['editor'].label = 'Draft cancelled'
    capture('04-editor-dialog')


def verify_cancel():
    from pie_customizer import runtime, slot_transfer
    assert slot_transfer.slot_state(runtime.get_preferences().pie_menus[1].slots[0]) == STATE['slot_state']
    assert len(bpy.data.objects) == STATE['objects']


def change_commit():
    STATE['editor'].label = 'Edited Cube'
    STATE['editor'].icon = 'MESH_UVSPHERE'
    STATE['editor'].command = 'mesh.primitive_cube_add(size=3)'


def verify_commit():
    from pie_customizer import runtime
    slot = runtime.get_preferences().pie_menus[1].slots[0]
    assert slot.label == 'Edited Cube', slot.label
    assert slot.icon == 'MESH_UVSPHERE'
    assert slot.command == 'mesh.primitive_cube_add(size=3)'
    assert len(bpy.data.objects) == STATE['objects']


def fill_child():
    from pie_customizer import runtime
    child = runtime.get_preferences().pie_menus[1]
    for i, slot in enumerate(child.slots[:8]):
        runtime.assign_slot_action(slot, label='Action ' + str(i + 1), icon='MESH_CUBE',
            slot_type='OPERATOR', command='mesh.primitive_cube_add()')
    assert not runtime.rebuild_dynamic_menus()


def set_ring():
    from pie_customizer import runtime
    runtime.get_preferences().pie_menus[1].display_mode = 'RADIAL_12'
    assert not runtime.rebuild_dynamic_menus()


def ring_point(back=False):
    from pie_customizer import radial_menu
    assert len(radial_menu._ACTIVE) == 1
    op = radial_menu._ACTIVE[0]
    assert len(op._route) == 2
    left, bottom, right, top = op._back_rect if back else op._rects[0]
    with ctx():
        STATE['cursor'] = (int((left + right) / 2 + bpy.context.region.x),
                           int((bottom + top) / 2 + bpy.context.region.y))
    hover()


def ring_edit():
    ring_point()
    key('RIGHTMOUSE')


def check_ring_editor():
    from pie_customizer import radial_menu
    assert not radial_menu._ACTIVE
    assert STATE['editor'].slot_position == 3
    capture('07-ring-right-click-editor')


def ring_back():
    ring_point(back=True)
    key('LEFTMOUSE')


def finish():
    from pie_customizer import panel_actions
    assert not panel_actions._PENDING_POPUPS
    assert not STATE['errors'], STATE['errors']
    assert len(bpy.data.objects) == STATE['objects']
    summary = {k: STATE[k] for k in ('routes', 'captures', 'errors')}
    (OUTPUT / 'result.json').write_text(json.dumps({'passed': True, **summary}, indent=2))
    print('NAVIGATION_EDIT_UI_SMOKE_OK', flush=True)
    bpy.ops.wm.quit_blender()


STEPS = [setup, open_root, lambda: key('FOUR'), hover, verify_child,
    lambda: key('TWO'), hover, verify_return, lambda: key('ESC'),
    open_edit, hover, lambda: capture('03-inert-edit-pie'), lambda: key('FOUR'),
    hover, change_draft, lambda: key('ESC'), verify_cancel,
    open_edit, lambda: key('FOUR'), change_commit, lambda: key('RET'), verify_commit,
    fill_child, open_root, lambda: key('FOUR'), hover, lambda: capture('05-full-child-back'), lambda: key('ESC'),
    set_ring, open_root, lambda: key('FOUR'), hover, lambda: capture('06-ring-child'), ring_edit,
    check_ring_editor, lambda: key('ESC'), open_root, lambda: key('FOUR'), ring_back, hover,
    verify_return, lambda: key('ESC'), finish]
ITERATOR = iter(STEPS)


def run_next():
    action = next(ITERATOR, None)
    if action is None:
        return None
    try:
        action()
    except Exception:
        error = traceback.format_exc()
        print(error, flush=True)
        (OUTPUT / 'result.json').write_text(json.dumps({'passed': False, 'error': error}, indent=2))
        bpy.ops.wm.quit_blender()
        return None
    return 0.8


bpy.app.timers.register(run_next, first_interval=2)
