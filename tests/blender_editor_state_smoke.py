"""Exercise registration state and failure handling in an isolated Blender."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import addon_utils
import bpy


def main():
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))
    module = addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    assert module is not None

    from pie_customizer import runtime
    from pie_customizer.editor_state import (
        MENU_CONFIGURATION_FIELDS,
        SLOT_CONFIGURATION_FIELDS,
    )

    prefs = runtime.get_preferences()
    assert runtime.has_applied_configuration(prefs)
    assert not runtime.has_pending_changes(prefs)
    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.name = "Pending state"
    menu.key = "F6"
    slot = menu.slots[0]
    slot.enabled = True
    slot.slot_type = "OPERATOR"
    slot.command = "mesh.bevel(offset=0.125)"
    slot.label = "Custom Bevel"
    slot.icon = "MOD_BEVEL"
    slot.tool_icon = "ops.mesh.bevel"
    assert runtime.has_pending_changes(prefs)
    assert not runtime.rebuild_dynamic_menus(bpy.context)
    assert runtime.has_applied_configuration(prefs)

    # Explicit signature fields must stay in sync with the persisted preset.
    exported = runtime.serialize_menus(prefs)[0]
    assert set(exported) == {name for name, _ in MENU_CONFIGURATION_FIELDS} | {
        "allowed_modes", "slots",
    }
    assert set(exported["slots"][0]) == {name for name, _ in SLOT_CONFIGURATION_FIELDS}
    prefs.command_search = "anything"
    menu.active_slot_position = "7"
    assert not runtime.has_pending_changes(prefs)
    slot.label = "Changed live label"
    assert runtime.has_pending_changes(prefs)
    assert not runtime.rebuild_dynamic_menus(bpy.context)
    assert runtime.has_applied_configuration(prefs)

    menu.key = "THIS_IS_NOT_A_BLENDER_EVENT"
    errors = runtime.rebuild_dynamic_menus(bpy.context)
    assert errors, "Invalid shortcut must fail Apply"
    assert runtime.has_pending_changes(prefs)
    assert not runtime.has_applied_configuration(prefs)
    menu.key = "F6"
    assert not runtime.rebuild_dynamic_menus(bpy.context)

    # Simulate class registration failure and a retry without changing prefs.
    with patch.object(bpy.utils, "register_class", side_effect=RuntimeError("test registration failure")):
        errors = runtime.rebuild_dynamic_menus(bpy.context)
    assert errors, "A menu class failure must not report successful Apply"
    assert not runtime.has_applied_configuration(prefs)
    assert not runtime._dynamic_menu_classes
    assert not runtime.rebuild_dynamic_menus(bpy.context)

    # Missing key configuration cannot silently mark a requested shortcut applied.
    proxy = SimpleNamespace(
        preferences=bpy.context.preferences,
        window_manager=SimpleNamespace(keyconfigs=SimpleNamespace(addon=None)),
    )
    errors = runtime.rebuild_dynamic_menus(proxy)
    assert errors, "Unavailable shortcut registry must fail Apply"
    assert runtime.has_pending_changes(prefs)
    assert not runtime.rebuild_dynamic_menus(bpy.context)

    # Failed cleanup retains handles for retry and invalidates the baseline.
    classes = tuple(runtime._dynamic_menu_classes)
    with patch.object(bpy.utils, "unregister_class", side_effect=RuntimeError("test cleanup failure")):
        errors = runtime.rebuild_dynamic_menus(bpy.context)
    assert errors
    assert tuple(runtime._dynamic_menu_classes) == classes
    assert runtime.has_pending_changes(prefs)
    assert not runtime.rebuild_dynamic_menus(bpy.context)

    # Benchmark a substantially larger library, with real Blender RNA objects.
    seed = runtime.serialize_menus(prefs)[0]
    for index in range(19):
        runtime.load_menus(prefs, [{**seed, "uid": f"bench-{index}"}], replace=False)
    started = time.perf_counter()
    for _ in range(1000):
        runtime.has_pending_changes(prefs)
    elapsed_ms = (time.perf_counter() - started) * 1000 / 1000
    print(f"EDITOR_STATE_FINGERPRINT_20_MENUS_MS={elapsed_ms:.3f}")
    assert not runtime.rebuild_dynamic_menus(bpy.context)
    runtime.unregister_dynamic_menus()
    assert not runtime.has_applied_configuration(prefs)
    assert runtime.has_pending_changes(prefs)
    addon_utils.disable("pie_customizer", default_set=True)
    print("PIE_CUSTOMIZER_EDITOR_STATE_SMOKE_OK")


if __name__ == "__main__":
    main()
