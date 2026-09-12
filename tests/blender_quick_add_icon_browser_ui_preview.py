"""Open Quick Add and its shared compact icon browser for visual QA."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import addon_utils
import bpy


SOURCE_ROOT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
SCREENSHOT_PATH = Path(sys.argv[sys.argv.index("--") + 2]).resolve()
sys.path.insert(0, str(SOURCE_ROOT))
bpy.context.preferences.view.show_splash = False


def open_quick_add():
    module = addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    assert module is not None

    from pie_customizer import runtime

    prefs = bpy.context.preferences.addons["pie_customizer"].preferences
    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.uid = uuid.uuid4().hex
    menu.name = "Modeling"
    prefs.active_menu_index = 0

    result = bpy.ops.pie_customizer.quick_add_operator(
        "INVOKE_DEFAULT",
        source_action_type="OPERATOR",
        source_operator_id="wm.tool_set_by_id",
        source_label="Add Cube",
        source_command="wm.tool_set_by_id(name='builtin.primitive_cube_add')",
        source_space_type="VIEW_3D",
        menu_uid=menu.uid,
        slot_position="3",
    )
    print("PIE_CUSTOMIZER_QUICK_ADD_DIALOG", result)
    return None


def open_icon_browser():
    from pie_customizer import quick_add

    assert len(quick_add._QUICK_ADD_ICON_TARGETS) == 1
    session = next(iter(quick_add._QUICK_ADD_ICON_TARGETS))
    result = bpy.ops.pie_customizer.choose_slot_icon(
        "INVOKE_DEFAULT",
        quick_add_session=session,
    )
    print("PIE_CUSTOMIZER_QUICK_ADD_ICON_BROWSER", result)
    return None


def capture_dialog():
    bpy.ops.screen.screenshot(filepath=str(SCREENSHOT_PATH))
    print("PIE_CUSTOMIZER_QUICK_ADD_ICON_SCREENSHOT", SCREENSHOT_PATH)
    return None


def finish():
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(open_quick_add, first_interval=1.0)
bpy.app.timers.register(open_icon_browser, first_interval=2.0)
bpy.app.timers.register(capture_dialog, first_interval=3.2)
bpy.app.timers.register(finish, first_interval=4.2)
