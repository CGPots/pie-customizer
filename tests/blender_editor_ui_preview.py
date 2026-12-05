"""Isolated native Preferences editor visual QA; never saves user preferences.

Run a separate Blender with --factory-startup --python this_file -- ROOT PNG LANG
[editor|preview|transfer]. The temporary panel renders the production editor.
"""

from __future__ import annotations

import sys
from pathlib import Path

import addon_utils
import bpy


ARGS = sys.argv[sys.argv.index("--") + 1:]
ROOT = Path(ARGS[0]).resolve()
OUTPUT = Path(ARGS[1]).resolve()
LANGUAGE = ARGS[2] if len(ARGS) > 2 else "en_US"
MODE = ARGS[3] if len(ARGS) > 3 else "editor"
sys.path.insert(0, str(ROOT))


def setup():
    module = addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    assert module is not None
    from pie_customizer import preferences, runtime
    from pie_customizer.localization import t

    view = bpy.context.preferences.view
    view.show_splash = False
    view.language = LANGUAGE
    view.use_translate_interface = True
    bpy.context.preferences.use_preferences_save = False
    prefs = runtime.get_preferences()
    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.uid = "editor-qa-modeling"
    menu.name = "Моделирование" if LANGUAGE == "ru_RU" else "Modeling"
    menu.key = "F6"
    actions = (
        ("Extrude", "Extrude", "EXTRUDE_REGION", "mesh.extrude_region()"),
        ("Bevel", "Фаска", "MOD_BEVEL", "mesh.bevel(offset=0.12, segments=3)"),
        ("Subdivide", "Подразделить", "MOD_SUBSURF", "mesh.subdivide(number_cuts=2)"),
        ("Mirror", "Отразить", "MOD_MIRROR", "transform.mirror()"),
        ("Inset Faces", "Вставить грани", "MOD_SOLIDIFY", "mesh.inset(thickness=0.1)"),
    )
    for index, (english, russian, icon, command) in enumerate(actions):
        runtime.assign_slot_action(
            menu.slots[index], label=russian if LANGUAGE == "ru_RU" else english,
            command=command, icon=icon, slot_type="OPERATOR",
        )
    menu.slots[3].enabled = False
    menu.active_slot_position = "1"
    prefs.active_menu_index = 0
    prefs.catalog_mode = "POPULAR"
    prefs.catalog_section = "MESH"
    runtime.rebuild_dynamic_menus()
    menu.slots[1].label += " 3"

    class PC_PT_EditorQAPanel(bpy.types.Panel):
        bl_label = "Pie Customizer — 1.1.6 alpha"
        bl_space_type = "PREFERENCES"
        bl_region_type = "WINDOW"

        def draw(self, context):
            layout = self.layout
            preferences._draw_menus_content(layout, prefs)
            layout.separator()
            layout.label(text=t(prefs, "slots"), icon="MOUSE_LMB")
            preferences._draw_slots_content(layout, prefs, context, menu)

    bpy.utils.register_class(PC_PT_EditorQAPanel)
    area = max(bpy.context.screen.areas, key=lambda item: item.width * item.height)
    with bpy.context.temp_override(area=area):
        bpy.ops.screen.screen_full_area(use_hide_panels=True)
    area = max(bpy.context.screen.areas, key=lambda item: item.width * item.height)
    area.type = "PREFERENCES"
    bpy.context.preferences.active_section = "ADDONS"
    bpy.context.window_manager.addon_search = "__EDITOR_QA_HIDE_STANDARD_LIST__"
    bpy.context.window.cursor_warp(area.width // 2, area.height // 2)
    area.tag_redraw()
    print("EDITOR_QA_READY", LANGUAGE, area.width, area.height, flush=True)
    return None


def open_popup():
    if MODE == "editor":
        return None
    area = next(area for area in bpy.context.screen.areas if area.type == "PREFERENCES")
    region = next(region for region in area.regions if region.type == "WINDOW")
    with bpy.context.temp_override(area=area, region=region):
        if MODE == "preview":
            bpy.ops.pie_customizer.preview_menu("INVOKE_DEFAULT", menu_uid="editor-qa-modeling")
        else:
            bpy.ops.pie_customizer.transfer_slot(
                "INVOKE_DEFAULT", operation="SWAP", source_menu_uid="editor-qa-modeling",
                source_position="1",
            )
    return None


def capture():
    bpy.ops.screen.screenshot(filepath=str(OUTPUT))
    print("EDITOR_QA_SCREENSHOT", OUTPUT, flush=True)
    return None


def finish():
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(setup, first_interval=1.0)
bpy.app.timers.register(open_popup, first_interval=2.0)
bpy.app.timers.register(capture, first_interval=3.5)
bpy.app.timers.register(finish, first_interval=4.5)
