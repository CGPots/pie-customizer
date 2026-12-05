"""Isolated GUI rendering and modal/action checks; never save user preferences.

blender --factory-startup --python this_file -- ROOT OUTPUT.png
"""
import json
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

bpy.context.preferences.view.show_splash = False

ARGS = sys.argv[sys.argv.index('--') + 1:]
ROOT, OUTPUT = Path(ARGS[0]).resolve(), Path(ARGS[1]).resolve()
sys.path.insert(0, str(ROOT))
STATE = {}


def context_for_view():
    area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(area=area, region=region)


def setup():
    assert addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    bpy.context.preferences.view.language = 'en_US'
    with context_for_view():
        bpy.ops.screen.screen_full_area(use_hide_panels=True)


def open_ring():
    from pie_customizer import radial_menu
    with context_for_view():
        region = bpy.context.region
        bpy.context.window.cursor_warp(region.x + region.width // 2, region.y + region.height // 2)
        result = bpy.ops.pie_customizer.radial_demo('INVOKE_DEFAULT')
        assert result == {'FINISHED'}, result
        assert len(radial_menu._ACTIVE) == 1
        assert len(radial_menu._ACTIVE[0]._items) == 12
        assert all(radial_menu._ACTIVE[0]._icons), 'Every demo button must have its icon'
        from pie_customizer import runtime
        menu = runtime.get_preferences().pie_menus[-1]
        if len(ARGS) > 2 and ARGS[2] == 'icons':
            # Real toolbar geometry, explicit no-icon, missing-tool fallback and
            # disabled icons must all survive the actual GPU draw callback.
            menu.slots[3].tool_icon = 'ops.mesh.bevel'
            menu.slots[8].icon = 'NONE'
            menu.slots[5].tool_icon = 'missing.test.icon'
            menu.slots[1].enabled = False
            menu.slots[2].label = 'Очень длинное название инструмента'
            bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=menu.uid)
            icons = radial_menu._ACTIVE[0]._icons
            assert icons[0] and icons[0][2] is None, 'Use toolbar triangle geometry'
            assert icons[1] is None, 'Respect NONE'
            assert icons[2] and icons[2][2] is not None, 'Fall back to the assigned built-in'
        if len(ARGS) > 2 and ARGS[2] == 'long':
            for slot in menu.slots:
                slot.label = 'Очень длинное название инструмента'
            bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=menu.uid)
    return None


def hover():
    from pie_customizer import radial_menu
    with context_for_view():
        op = radial_menu._ACTIVE[0]
        left, bottom, right, top = op._rects[10]
        x, y = (left + right) / 2, (bottom + top) / 2
        bpy.context.window.cursor_warp(int(x + bpy.context.region.x), int(y + bpy.context.region.y))
        op.modal(bpy.context, SimpleNamespace(type='MOUSEMOVE', value='NOTHING',
            mouse_x=x + bpy.context.region.x, mouse_y=y + bpy.context.region.y))
    return None


def capture():
    from pie_customizer import radial_menu
    assert len(radial_menu._ACTIVE) == 1, 'Draw handler failed'
    bpy.ops.screen.screenshot(filepath=str(OUTPUT))
    return None


def exercise():
    from pie_customizer import radial_menu, runtime

    with context_for_view():
        context = bpy.context
        op = radial_menu._ACTIVE[0]
        area, region = context.area, context.region
        def event_for(operator, index, event_type='LEFTMOUSE', value='PRESS'):
            left, bottom, right, top = operator._rects[index]
            x, y = (left + right) / 2, (bottom + top) / 2
            return SimpleNamespace(type=event_type, value=value,
                mouse_x=x + region.x, mouse_y=y + region.y)

        # The visible center is empty, not an invisible selection sector.
        before_menus = runtime.serialize_menus(runtime.get_preferences())
        op.modal(context, event_for(op, 0))
        op.modal(context, event_for(op, 1, 'MOUSEMOVE', 'NOTHING'))
        assert op.modal(context, event_for(op, 1, value='RELEASE')) == {'RUNNING_MODAL'}
        assert runtime.serialize_menus(runtime.get_preferences()) == before_menus
        assert not hasattr(op, '_add_rect'), 'Working menus do not contain editing controls'
        center_event = SimpleNamespace(type='MOUSEMOVE', value='NOTHING',
            mouse_x=op._center[0] + region.x, mouse_y=op._center[1] + region.y)
        assert op.modal(context, center_event) == {'RUNNING_MODAL'}
        assert op._hover is None

        # Releasing a hotkey and moving over an item must not execute it.
        before = area.spaces.active.overlay.show_overlays
        assert op.modal(context, event_for(op, 10, 'F6', 'RELEASE')) == {'RUNNING_MODAL'}
        assert area.spaces.active.overlay.show_overlays == before
        assert op.modal(context, event_for(op, 10, 'MOUSEMOVE', 'NOTHING')) == {'RUNNING_MODAL'}
        assert area.spaces.active.overlay.show_overlays == before
        assert op.modal(context, event_for(op, 10)) == {'RUNNING_MODAL'}
        assert op.modal(context, event_for(op, 10, value='RELEASE')) == {'FINISHED'}
        assert area.spaces.active.overlay.show_overlays != before
        assert not radial_menu._ACTIVE and op._handle is None and op._timer is None
        assert not op._icons and not op._icon_renderer._textures, 'Release icon GPU resources'

        uid = 'experimental-twelve-demo'
        # Preview has the same ring geometry but never runs the action.
        bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=uid, preview=True)
        op = radial_menu._ACTIVE[0]
        before = area.spaces.active.overlay.show_overlays
        op.modal(context, event_for(op, 10))
        assert op.modal(context, event_for(op, 10, value='RELEASE')) == {'FINISHED'}
        assert area.spaces.active.overlay.show_overlays == before

        # All twelve demo actions run in a real viewport context.
        menu = next(m for m in runtime.get_preferences().pie_menus if m.uid == uid)
        for index, slot in enumerate(menu.slots):
            result = radial_menu.dispatch_action(context, dict(slot_type=slot.slot_type,
                command=slot.command, operator_context='EXEC_DEFAULT', context_space_type='VIEW_3D'))
            assert 'FINISHED' in result, (index, result)

        # Disabled buttons don't execute; a cancelled ring never leaves GPU callbacks.
        menu.slots[3].enabled = False
        bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=uid)
        op = radial_menu._ACTIVE[0]
        op.modal(context, event_for(op, 0))
        assert op.modal(context, event_for(op, 0, value='RELEASE')) == {'RUNNING_MODAL'}
        assert op.modal(context, event_for(op, 0, 'ESC')) == {'CANCELLED'}
        assert not radial_menu._ACTIVE
        menu.slots[3].enabled = True

        # Sparse rings render and hit-test every count without changing slot IDs.
        from pie_customizer.radial_layout import RADIAL_ORDER, hit_button
        sparse = runtime.get_preferences().pie_menus.add()
        runtime.initialize_empty_menu(sparse)
        sparse.display_mode = 'RADIAL_12'
        for count in range(13):
            if count:
                sparse.slots[RADIAL_ORDER[count - 1]].radial_visible = True
            assert bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=sparse.uid) == {'RUNNING_MODAL'}
            sparse_op = radial_menu._ACTIVE[0]
            sparse_op.draw_ring()
            assert sum(sparse_op._visible) == count
            for index, rect in enumerate(sparse_op._rects):
                if index >= count:
                    assert rect == (0, 0, 0, 0)
                else:
                    assert hit_button(sparse_op._rects,
                        ((rect[0]+rect[2])/2, (rect[1]+rect[3])/2)) == index
            sparse_op.cleanup()

        # Test an interactive transform invocation after the ring closes.
        bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=uid)
        op = radial_menu._ACTIVE[0]
        op._items[0].update(slot_type='OPERATOR', command='transform.translate()',
                            operator_context='INVOKE_DEFAULT')
        op.modal(context, event_for(op, 0))
        assert op.modal(context, event_for(op, 0, value='RELEASE')) == {'FINISHED'}
        assert not radial_menu._ACTIVE

    STATE['passed'] = True
    OUTPUT.with_suffix('.json').write_text(json.dumps(STATE))
    print('PIE_CUSTOMIZER_RADIAL_UI_SMOKE_OK', flush=True)
    bpy.ops.wm.quit_blender()
    return None


def guarded(callback):
    def run():
        try:
            return callback()
        except Exception:
            STATE['error'] = traceback.format_exc()
            OUTPUT.with_suffix('.json').write_text(json.dumps(STATE))
            traceback.print_exc()
            bpy.ops.wm.quit_blender()
    return run


STEPS = iter((setup, open_ring, hover, capture, exercise))


def next_step():
    action = next(STEPS, None)
    if action is None:
        return None
    guarded(action)()
    return None if STATE.get('error') or STATE.get('passed') else 0.8


bpy.app.timers.register(next_step, first_interval=2)
