"""Reproduce the five November 2026 reports in an isolated Blender session.

blender --factory-startup [--background] --python this_file -- ROOT OUTPUT.json [gui]
This diagnostic never saves preferences or changes production source files.
"""
import cProfile
import io
import json
from pathlib import Path
import pstats
import statistics
import sys
import time
from types import SimpleNamespace
import traceback

import addon_utils
import bpy

bpy.context.preferences.view.show_splash = False
bpy.context.preferences.use_preferences_save = False

ARGS = sys.argv[sys.argv.index('--') + 1:]
ROOT, OUTPUT = Path(ARGS[0]).resolve(), Path(ARGS[1]).resolve()
sys.path.insert(0, str(ROOT))
RESULT = {'blender': bpy.app.version_string, 'source': str(ROOT)}
STATE = {}


class LayoutRecorder:
    def __init__(self):
        self.entries = []

    def operator(self, name, **kwargs):
        props = SimpleNamespace()
        self.entries.append(('operator', name, kwargs, props))
        return props

    def menu(self, name, **kwargs):
        self.entries.append(('menu', name, kwargs, None))

    def __getattr__(self, name):
        return lambda *args, **kwargs: self


def save():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(RESULT, ensure_ascii=False, indent=2))


def core():
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    bpy.context.preferences.view.language = 'en_US'
    module = addon_utils.enable('pie_customizer', default_set=True, persistent=False)
    assert module
    from pie_customizer import preferences, runtime, operators
    RESULT['addon'] = list(module.ADDON_VERSION)
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    parent = prefs.pie_menus.add()
    runtime.initialize_empty_menu(parent)
    parent.name, parent.key = 'Tools', 'F6'
    child = prefs.pie_menus.add()
    runtime.initialize_empty_menu(child)
    child.name = 'Add Object Original'
    runtime.assign_slot_action(child.slots[0], label='Cube', icon='MESH_CUBE',
                               slot_type='OPERATOR', command='mesh.primitive_cube_add()')
    runtime.assign_slot_action(parent.slots[1], label=child.name, icon='MENU_PANEL',
                               slot_type='MENU', command=runtime.menu_id_for(child))
    prefs.active_menu_index = 0
    assert not runtime.rebuild_dynamic_menus(bpy.context)
    child_id = runtime.menu_id_for(child)
    before = getattr(bpy.types, child_id).bl_label
    child.name = 'Add Object Renamed'
    before_apply = getattr(bpy.types, child_id).bl_label
    assert not runtime.rebuild_dynamic_menus(bpy.context)
    RESULT['rename'] = {'initial_title': before, 'configuration_name': child.name,
                        'title_before_apply': before_apply,
                        'title_after_apply': getattr(bpy.types, child_id).bl_label,
                        'parent_button_after_apply': parent.slots[1].label}
    layout = LayoutRecorder()
    runtime._draw_slot(layout, parent.slots[1], bpy.context)
    RESULT['nested'] = [{'ui_call': a, 'id': b, 'arguments': c} for a, b, c, _ in layout.entries]
    actions = preferences._searchable_browser_actions(prefs)
    RESULT['catalog'] = {'operator_rna_name': bpy.ops.mesh.select_axis.get_rna_type().name}
    for query in ('Side of Active', 'Select Axis', 'mesh.select_axis'):
        found = preferences._ranked_catalog_matches(prefs, bpy.context, actions, query)
        RESULT['catalog'][query] = [{'label': a.label, 'command': a.command} for a in found[:6]]
        RESULT['catalog'][query + '_contains_target'] = any(a.command.startswith('mesh.select_axis(') for a in found)
    view_area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    view_region = next(r for r in view_area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(area=view_area, region=view_region):
        import bmesh
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
        bm.verts.ensure_lookup_table()
        bm.verts[0].select_set(True)
        bm.select_history.add(bm.verts[0])
        bmesh.update_edit_mesh(bpy.context.edit_object.data)
        before_selected = sum(v.select for v in bm.verts)
        result = runtime.run_operator_command('mesh.select_axis()', 'EXEC_DEFAULT')
        RESULT['catalog']['execution'] = {'result': sorted(result), 'selected_before': before_selected,
                                         'selected_after': sum(v.select for v in bm.verts)}
        bpy.ops.object.mode_set(mode='OBJECT')
    layout = LayoutRecorder()
    proxy = SimpleNamespace(layout=layout, menu_uid=parent.uid, event_value='PRESS',
                            keymap_context='VIEW_3D', custom_keymap_name='3D View',
                            custom_space_type='VIEW_3D', custom_region_type='WINDOW')
    operators.PC_OT_ConfigureShortcut.draw(proxy, bpy.context)
    RESULT['shortcut'] = {'dialog_operators': [b for a, b, _, _ in layout.entries if a == 'operator'],
                          'registered_before_clear': len(runtime._dynamic_keymaps)}
    proxy = SimpleNamespace(menu_uid=parent.uid, report=lambda *_: None)
    RESULT['shortcut']['esc_result'] = sorted(operators.PC_OT_CaptureShortcut.modal(
        proxy, bpy.context, SimpleNamespace(type='ESC', value='PRESS')))
    RESULT['shortcut']['key_after_escape'] = parent.key
    parent.key = ''
    runtime.rebuild_dynamic_menus(bpy.context)
    RESULT['shortcut']['registered_after_programmatic_clear'] = len(runtime._dynamic_keymaps)
    RESULT['shortcut']['menu_still_registered'] = hasattr(bpy.types, runtime.menu_id_for(parent))
    parent.key = 'F6'
    runtime.rebuild_dynamic_menus(bpy.context)
    STATE.update(prefs=prefs, parent=parent, child=child, module=module,
                 main_window=bpy.context.window, main_area=view_area, main_region=view_region)
    save()


def override_main():
    return bpy.context.temp_override(window=STATE['main_window'], area=STATE['main_area'], region=STATE['main_region'])


def screenshot(name, window=None):
    with bpy.context.temp_override(window=window or STATE['main_window']):
        bpy.ops.screen.screenshot(filepath=str(OUTPUT.with_name(OUTPUT.stem + '-' + name + '.png')))


def mark_phase(name):
    STATE['phase'] = name
    STATE['phase_start'] = time.perf_counter()
    STATE['cpu_start'] = time.process_time()
    STATE['draw_times'] = []
    STATE['ticks'] = []
    STATE['last_tick'] = time.perf_counter()


def end_phase():
    elapsed = time.perf_counter() - STATE['phase_start']
    times = STATE['draw_times']
    ticks = STATE['ticks']
    RESULT.setdefault('performance', {})[STATE['phase']] = {
        'wall_seconds': elapsed, 'cpu_seconds': time.process_time() - STATE['cpu_start'],
        'preferences_draw_calls': len(times), 'preferences_draw_total_ms': sum(times) * 1000,
        'preferences_draw_median_ms': statistics.median(times) * 1000 if times else 0,
        'timer_median_ms': statistics.median(ticks) * 1000 if ticks else 0,
        'timer_max_ms': max(ticks) * 1000 if ticks else 0,
    }
    save()


def tick():
    if STATE.get('done'):
        return None
    if 'last_tick' in STATE:
        now = time.perf_counter()
        STATE['ticks'].append(now - STATE['last_tick'])
        STATE['last_tick'] = now
    return .016


def gui_setup():
    core()
    from pie_customizer import preferences, runtime
    original_draw = preferences.PC_AddonPreferences.draw
    def timed_draw(self, context):
        start = time.perf_counter()
        try:
            return original_draw(self, context)
        finally:
            if 'draw_times' in STATE:
                STATE['draw_times'].append(time.perf_counter() - start)
    preferences.PC_AddonPreferences.draw = timed_draw
    STATE['original_draw'] = original_draw
    # Register the isolated source module in Blender's add-on browser cache.
    addon_utils.addons_fake_modules['pie_customizer'] = STATE['module']
    addon_utils.module_bl_info(STATE['module'])['show_expanded'] = True
    with override_main():
        window = STATE['main_window']
        window.cursor_warp(STATE['main_region'].width // 2, STATE['main_region'].height // 2)
        bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=runtime.menu_id_for(STATE['parent']))
    bpy.app.timers.register(tick, first_interval=.016)


def close_popups():
    STATE['main_window'].event_simulate(type='ESC', value='PRESS')
    STATE['main_window'].event_simulate(type='ESC', value='RELEASE')


def show_child():
    from pie_customizer import runtime
    with override_main():
        bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=runtime.list_menu_id_for(STATE['child']))


def open_preferences():
    end_phase()
    prefs = STATE['prefs']
    prefs.catalog_mode = 'ALL'
    prefs.command_search = 'bevel'
    with override_main():
        bpy.ops.preferences.addon_show(module='pie_customizer')
    STATE['prefs_window'] = next(w for w in bpy.context.window_manager.windows
                                 if w != STATE['main_window'])
    mark_phase('preferences_open_search')


def edit_preferences():
    end_phase()
    for i in range(20):
        STATE['parent'].slots[0].label = f'Edited {i}'
        STATE['parent'].name = f'Tools {i}'
    mark_phase('preferences_open_after_20_edits')


def profile_start():
    end_phase()
    STATE['profiler'] = cProfile.Profile()
    STATE['profiler'].enable()
    mark_phase('profile_preferences_open')


def freeze_hierarchy():
    end_phase()
    STATE['profiler'].disable()
    stream = io.StringIO()
    pstats.Stats(STATE['profiler'], stream=stream).sort_stats('cumtime').print_stats(35)
    RESULT['profile'] = stream.getvalue()
    from pie_customizer import preferences
    STATE['sync'] = preferences._sync_menu_hierarchy_entries
    # Diagnostic only: run the same sync, suppressing just redundant selection writes.
    class GuardSameIndex:
        def __init__(self, prefs):
            object.__setattr__(self, '_prefs', prefs)

        def __getattr__(self, name):
            return getattr(self._prefs, name)

        def __setattr__(self, name, value):
            if name == 'active_hierarchy_index' and getattr(self._prefs, name) == value:
                return
            setattr(self._prefs, name, value)

    preferences._sync_menu_hierarchy_entries = lambda prefs: STATE['sync'](GuardSameIndex(prefs))
    mark_phase('preferences_open_redundant_index_write_guarded')


def restore_sync():
    end_phase()
    from pie_customizer import preferences
    preferences._sync_menu_hierarchy_entries = STATE['sync']
    for area in STATE['prefs_window'].screen.areas:
        area.tag_redraw()
    mark_phase('preferences_open_original_sync_restored')


def close_preferences():
    end_phase()
    window = STATE['prefs_window']
    with bpy.context.temp_override(window=window):
        bpy.ops.wm.window_close()
    mark_phase('preferences_closed_again')


def finish():
    end_phase()
    STATE['done'] = True
    RESULT['completed'] = True
    save()
    print('FEEDBACK_REPRO_COMPLETED', OUTPUT, flush=True)
    bpy.ops.wm.quit_blender()


def guarded(callback):
    def run():
        try:
            callback()
        except Exception:
            RESULT.setdefault('errors', []).append(traceback.format_exc())
            save()
            traceback.print_exc()
            STATE['done'] = True
            bpy.ops.wm.quit_blender()
        return None
    return run


if len(ARGS) > 2 and ARGS[2] == 'gui':
    schedule = [(1, gui_setup), (3, lambda: screenshot('parent-renamed')),
                (3.5, close_popups), (4, show_child), (5, lambda: screenshot('child-list')),
                (5.5, close_popups), (6, lambda: mark_phase('preferences_closed')),
                (9, open_preferences), (13, lambda: screenshot('preferences', STATE['prefs_window'])),
                (14, edit_preferences), (18, profile_start), (22, freeze_hierarchy),
                (26, restore_sync), (30, close_preferences), (34, finish)]
    for delay, callback in schedule:
        bpy.app.timers.register(guarded(callback), first_interval=delay)
else:
    core()
    RESULT['completed'] = True
    save()
    print('FEEDBACK_REPRO_COMPLETED', OUTPUT)
