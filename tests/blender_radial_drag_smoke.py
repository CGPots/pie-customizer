"""Preferences editor: drag/drop, cancellation, undo, +, and real mouse events.

blender --factory-startup --enable-event-simulate --python this_file -- ROOT OUTPUT
"""
import json
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

bpy.context.preferences.view.show_splash = False

ROOT, OUTPUT = map(Path, sys.argv[sys.argv.index('--') + 1:])
sys.path.insert(0, str(ROOT.resolve()))
OUTPUT.mkdir(parents=True, exist_ok=True)
STATE = {}


def ctx():
    area = next(a for a in bpy.context.screen.areas if a.type == 'PREFERENCES')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(area=area, region=region)


def setup():
    assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    from pie_customizer import radial_menu, runtime, direct_edit
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    bpy.context.preferences.view.language = 'en_US'
    area = max(bpy.context.screen.areas, key=lambda a: a.width*a.height)
    area.type = 'PREFERENCES'
    bpy.context.preferences.active_section = 'ADDONS'
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    item = prefs.pie_menus.add()
    runtime.initialize_empty_menu(item)
    item.name = 'Circular editor'
    item.display_mode = 'RADIAL_12'
    for i, slot in enumerate(item.slots):
        runtime.assign_slot_action(slot, label='Button '+str(i), icon='MESH_CUBE',
            slot_type='OPERATOR', command='mesh.primitive_cube_add()')
    runtime.rebuild_dynamic_menus()
    original = direct_edit.PC_OT_EditPieButton.invoke
    def track(self, context, event):
        STATE['dialog'] = self
        return original(self, context, event)
    direct_edit.PC_OT_EditPieButton.invoke = track
    STATE['uid'] = item.uid
    STATE['objects'] = len(bpy.data.objects)
    STATE['dispatches'] = []
    radial_menu.dispatch_action = lambda context, action: STATE['dispatches'].append(action)
    STATE['prefs'] = prefs


def open_editor():
    with ctx():
        result = bpy.ops.pie_customizer.radial_editor('INVOKE_DEFAULT', menu_uid=STATE['uid'])
        assert result == {'RUNNING_MODAL'}, result


def op():
    from pie_customizer import radial_editor
    return radial_editor._ACTIVE[0]


def menu():
    return next(m for m in STATE['prefs'].pie_menus if m.uid == STATE['uid'])


def point(index):
    rectangle = op()._rects[index] if isinstance(index, int) else op()._add_rect
    left, bottom, right, top = rectangle
    return ((left + right) / 2 + op()._region.x, (bottom + top) / 2 + op()._region.y)


def event(index, kind='LEFTMOUSE', value='PRESS', **kwargs):
    x, y = point(index) if not isinstance(index, tuple) else index
    return SimpleNamespace(type=kind, value=value, mouse_x=x, mouse_y=y, **kwargs)


def send(index, kind='LEFTMOUSE', value='PRESS', **kwargs):
    with ctx():
        return op().modal(bpy.context, event(index, kind, value, **kwargs))


def snapshots():
    from pie_customizer.slot_transfer import slot_state
    return [slot_state(s) for s in menu().slots]


def drag(source, target):
    send(source)
    send(target, 'MOUSEMOVE', 'NOTHING')
    assert op()._dragging
    send(target, value='RELEASE')
    assert not op()._dragging


def exercise():
    from pie_customizer import runtime, slot_transfer
    from pie_customizer.radial_layout import RADIAL_ORDER
    first, second, third = RADIAL_ORDER[:3]
    menu().slots[first].enabled = False
    menu().slots[first].tool_icon = 'ops.mesh.bevel'
    op()._refresh_items(menu())
    before = snapshots()
    drag(0, 1)
    assert snapshots()[second] == before[first]
    assert snapshots()[first] == before[second]
    assert not STATE['dispatches']
    assert runtime.has_pending_changes(STATE['prefs'])
    send(0, 'Z', ctrl=True)
    assert snapshots() == before

    # Explicit empty positions accept moves; hidden positions have no hit area.
    runtime.clear_slot(menu().slots[third])
    menu().slots[third].radial_visible = True
    op()._refresh_items(menu())
    before = snapshots()
    assert op().visible(2)
    drag(0, 2)
    assert snapshots()[third] == before[first]
    assert snapshots()[first] == slot_transfer.SLOT_DEFAULTS
    send(0, 'Z', oskey=True)
    assert snapshots() == before

    # Releasing outside, returning to source, Esc and RMB never run an action.
    for target in ((2, 2), 0):
        send(0)
        send(1, 'MOUSEMOVE', 'NOTHING')
        send(target, 'MOUSEMOVE', 'NOTHING')
        send(target, value='RELEASE')
        assert snapshots() == before and not STATE['dispatches']
    for key in ('ESC', 'RIGHTMOUSE'):
        send(0)
        send(1, 'MOUSEMOVE', 'NOTHING')
        assert send(1, key) == {'RUNNING_MODAL'}
        send(1, value='RELEASE')
        assert snapshots() == before and not STATE['dispatches']

    # Reject an intervening target edit instead of overwriting it.
    send(0)
    send(1, 'MOUSEMOVE', 'NOTHING')
    menu().slots[second].label = 'Changed while dragging'
    changed = snapshots()
    send(1, value='RELEASE')
    assert snapshots() == changed

    # A drag back onto its source must not degrade into a command click.
    drag(1, 0)
    moved = snapshots()
    menu().slots[first].label = 'Newer edit'
    send(0, 'Z', ctrl=True)
    assert menu().slots[first].label == 'Newer edit'
    menu().slots[first].label = moved[first]['label']
    send(0, 'Z', ctrl=True)
    assert snapshots() == changed

    # Removing a position redistributes the remaining cells without editing them.
    full_rects = op()._rects
    runtime.clear_slot(menu().slots[third])
    op()._refresh_items(menu())
    assert op()._rects[1] != full_rects[1]
    assert op()._rects[2] == (0, 0, 0, 0)
    # Plus adds exactly one empty button and restores the twelve-cell spacing.
    assert not op().visible(2)
    send('ADD')
    send('ADD', value='RELEASE')
    assert op()._rects == full_rects
    assert op().visible(2) and menu().slots[third].radial_visible
    assert menu().slots[third].slot_type == 'SEPARATOR'
    assert len(bpy.data.objects) == STATE['objects'] and not STATE['dispatches']

    # Set up a genuine event_simulate drag across two occupied buttons.
    STATE['before_real'] = snapshots()
    STATE['first'], STATE['second'] = first, second


def simulate(index, kind, value):
    with ctx():
        x, y = point(index)
        bpy.context.window.event_simulate(type=kind, value=value, x=int(x), y=int(y))


def capture(name):
    assert op()._handle is not None
    with ctx():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=2)
        bpy.ops.screen.screenshot(filepath=str(OUTPUT / (name + '.png')))


def verify_real():
    before = STATE['before_real']
    assert snapshots()[STATE['first']] == before[STATE['second']]
    assert snapshots()[STATE['second']] == before[STATE['first']]
    assert not STATE['dispatches']
    send(0, 'Z', ctrl=True)
    assert snapshots() == before
    # Click selects a button in Preferences and never executes its command.
    operator = op()
    send(1)
    assert send(1, value='RELEASE') == {'RUNNING_MODAL'}
    assert not STATE['dispatches']
    assert menu().active_slot_position == str(STATE['second'])
    assert send(1, 'ESC') == {'CANCELLED'}
    assert operator._closed and operator._handle is None and operator._timer is None
    assert not operator._icon_renderer._textures
    OUTPUT.joinpath('result.json').write_text(json.dumps({'passed': True}))
    print('PIE_CUSTOMIZER_PREFERENCES_DRAG_SMOKE_OK', flush=True)


def dialog_cancel():
    STATE['before_dialog'] = snapshots()
    STATE['dialog'].label = 'Cancelled change'
    with ctx():
        bpy.context.window.event_simulate(type='ESC', value='PRESS')


def verify_cancel():
    assert op()._area.type == 'PREFERENCES'
    assert snapshots() == STATE['before_dialog']
    # The key release must not dismiss the newly reopened circular editor.
    assert send(1, 'ESC', 'RELEASE') == {'RUNNING_MODAL'}


def dialog_commit():
    STATE['dialog'].label = 'Edited in Preferences'
    with ctx():
        bpy.context.window.event_simulate(type='RET', value='PRESS')


def verify_commit():
    from pie_customizer.radial_layout import RADIAL_ORDER
    assert op()._area.type == 'PREFERENCES'
    assert menu().slots[RADIAL_ORDER[1]].label == 'Edited in Preferences'
    assert not STATE['dispatches'] and len(bpy.data.objects) == STATE['objects']
    capture('editor')
    send(1, 'ESC')
    OUTPUT.joinpath('result.json').write_text(json.dumps({'passed': True, 'dialogs_return': True}))
    print('PREFERENCES_EDITOR_DIALOG_RETURN_OK', flush=True)


STEPS = iter((setup, open_editor, exercise,
    lambda: simulate(0, 'MOUSEMOVE', 'NOTHING'),
    lambda: simulate(0, 'LEFTMOUSE', 'PRESS'),
    lambda: simulate(1, 'MOUSEMOVE', 'NOTHING'),
    lambda: capture('dragging'),
    lambda: simulate(1, 'LEFTMOUSE', 'RELEASE'),
    lambda: capture('dropped'), verify_real, open_editor,
    lambda: send(1, 'RIGHTMOUSE'), dialog_cancel, verify_cancel,
    lambda: send(1, 'RIGHTMOUSE'), dialog_commit, verify_commit, lambda: bpy.ops.wm.quit_blender()))


def step():
    try:
        next(STEPS)()
        return 0.6
    except StopIteration:
        return None
    except Exception:
        error = traceback.format_exc()
        OUTPUT.joinpath('result.json').write_text(json.dumps({'error': error}))
        print(error, flush=True)
        bpy.ops.wm.quit_blender()
        return None


bpy.app.timers.register(step, first_interval=2)
