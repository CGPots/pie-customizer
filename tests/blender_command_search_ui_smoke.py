"""Real keyboard input into the button editor's search field; no action execution.

Disposable Blender: --factory-startup --enable-event-simulate --python ... -- ROOT OUTPUT
"""
import json
import sys
from pathlib import Path
import traceback

import bpy
sys.path.insert(0, str(Path(__file__).parent))
import blender_navigation_edit_ui_smoke as ui  # noqa: E402

bpy.app.timers.unregister(ui.run_next)
STATE = ui.STATE


def setup():
    ui.setup()
    STATE['origin'] = STATE['cursor']


def restore_cursor():
    STATE['cursor'] = STATE['origin']
    STATE['window'].cursor_warp(*STATE['cursor'])
    ui.hover()


def move_to_search():
    # Native dialog offsets at factory UI scale; region coordinates are framebuffer
    # pixels, whereas Window.width is logical points on Retina displays.
    x, y = STATE['origin']
    scale = bpy.context.preferences.system.ui_scale
    STATE['cursor'] = (round(x - 185 * scale), round(y + 180 * scale))
    ui.hover()


def type_query(query):
    for char in query:
        STATE['window'].event_simulate(type='A', value='PRESS', unicode=char,
            x=STATE['cursor'][0], y=STATE['cursor'][1])
        ui.event('A', 'RELEASE')


def move_to_footer(cancel):
    x, y = STATE['origin']
    scale = bpy.context.preferences.system.ui_scale
    STATE['cursor'] = (round(x - (235 if cancel else 50) * scale), y)
    ui.hover()


def verify_draft(command):
    from pie_customizer import direct_edit, runtime, slot_transfer
    editor = STATE['editor']
    assert editor.command == command, (editor.command_search, editor.command)
    assert editor.enabled and editor.slot_type == 'OPERATOR'
    assert len(direct_edit._COMMAND_DRAFTS) == 1
    assert slot_transfer.slot_state(runtime.get_preferences().pie_menus[1].slots[0]) == STATE['slot_state']
    assert len(bpy.data.objects) == STATE['objects']
    assert not STATE['errors'], STATE['errors']


def verify_cancel():
    from pie_customizer import direct_edit
    ui.verify_cancel()
    assert not direct_edit._COMMAND_DRAFTS


def verify_commit():
    from pie_customizer import direct_edit, runtime
    slot = runtime.get_preferences().pie_menus[1].slots[0]
    assert slot.command == 'mesh.primitive_uv_sphere_add()', slot.command
    assert slot.label == STATE['selected_label']
    assert slot.icon == STATE['selected_icon']
    assert slot.slot_type == 'OPERATOR' and slot.enabled
    assert len(bpy.data.objects) == STATE['objects']
    assert not direct_edit._COMMAND_DRAFTS
    assert not STATE['errors'], STATE['errors']


def remember_selection():
    STATE['selected_label'] = STATE['editor'].label
    STATE['selected_icon'] = STATE['editor'].icon


def finish():
    (ui.OUTPUT / 'result.json').write_text(json.dumps({'passed': True,
        'checks': ['typed alias search', 'selection changes draft only', 'cancel preserves original',
                   'typed UV Sphere search', 'OK applies without execution', 'draft cleanup'],
        'captures': STATE['captures'], 'errors': STATE['errors']}, indent=2))
    print('COMMAND_SEARCH_UI_SMOKE_OK', flush=True)
    bpy.ops.wm.quit_blender()


STEPS = [setup]
for query, command, cancel in (('Side of Active', 'mesh.select_axis()', True),
                              ('UV Sphere', 'mesh.primitive_uv_sphere_add()', False)):
    STEPS.extend([restore_cursor, ui.open_edit, lambda: ui.key('FOUR'), ui.hover,
        move_to_search, lambda: ui.key('LEFTMOUSE'), lambda: ui.key('LEFTMOUSE'),
        lambda q=query: type_query(q), lambda q=query: ui.capture(q.replace(' ', '-') + '-results'),
        lambda: ui.key('DOWN_ARROW'), lambda: ui.key('RET'), lambda c=command: verify_draft(c),
        lambda q=query: ui.capture(q.replace(' ', '-') + '-selected')])
    if cancel:
        STEPS.extend([lambda: move_to_footer(True), lambda: ui.key('LEFTMOUSE'), verify_cancel])
    else:
        STEPS.extend([remember_selection, lambda: move_to_footer(False), lambda: ui.key('LEFTMOUSE'), verify_commit])
STEPS.append(finish)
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
        (ui.OUTPUT / 'result.json').write_text(json.dumps({'passed': False, 'error': error}, indent=2))
        bpy.ops.wm.quit_blender()
        return None
    return 0.8


bpy.app.timers.register(run_next, first_interval=2)
