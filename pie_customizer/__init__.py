"""Pie Customizer - custom pie menu builder for Blender."""

ADDON_VERSION = (1, 1, 6)

bl_info = {
    "name": "Pie Customizer",
    "description": "Build custom pie menus with any buttons you choose.",
    "author": "cgPots",
    "version": (1, 1, 6),
    "blender": (4, 2, 0),
    "category": "Interface",
}

_needs_reload = "bpy" in locals()

try:
    import bpy
except ModuleNotFoundError:
    bpy = None

if bpy is not None:
    from . import (
        availability,
        command_catalog,
        discovery,
        direct_edit,
        editor_state,
        localization,
        menu_hierarchy,
        navigation,
        model,
        operator_parameters,
        panel_actions,
        operators,
        preset,
        preferences,
        quick_add,
        quick_add_data,
        runtime,
        radial_layout,
        shortcuts,
        slot_transfer,
        ui_style,
    )

    if _needs_reload:
        import importlib

        panel_actions.unregister_handlers()
        for module in (
            radial_layout,
            availability,
            command_catalog,
            discovery,
            navigation,
            editor_state,
            localization,
            menu_hierarchy,
            shortcuts,
            model,
            operator_parameters,
            panel_actions,
            operators,
            preset,
            preferences,
            quick_add_data,
            quick_add,
            runtime,
            slot_transfer,
            direct_edit,
            ui_style,
        ):
            importlib.reload(module)

    CLASSES = (
        *model.CLASSES,
        *preferences.CLASSES,
        *operators.CLASSES,
        *slot_transfer.CLASSES,
        *direct_edit.CLASSES,
        *quick_add.CLASSES,
    )
else:
    CLASSES = ()


def register():
    if bpy is None:
        raise RuntimeError("Pie Customizer can only be registered inside Blender")

    registered_classes = []
    try:
        bpy.app.translations.register(__name__, localization.BLENDER_TRANSLATIONS)

        for cls in CLASSES:
            bpy.utils.register_class(cls)
            registered_classes.append(cls)

        panel_actions.register_handlers()
        quick_add.register_context_menu()
        runtime.ensure_initial_preferences()
        runtime.rebuild_dynamic_menus()
    except Exception:
        panel_actions.unregister_handlers()
        quick_add.unregister_context_menu()
        for cls in reversed(registered_classes):
            try:
                bpy.utils.unregister_class(cls)
            except RuntimeError:
                pass
        try:
            bpy.app.translations.unregister(__name__)
        except (RuntimeError, ValueError):
            pass
        raise


def unregister():
    if bpy is None:
        return

    panel_actions.unregister_handlers()
    slot_transfer.reset_transfer_history()
    direct_edit.reset_command_drafts()
    quick_add.unregister_context_menu()
    runtime.unregister_dynamic_menus()

    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass

    try:
        bpy.app.translations.unregister(__name__)
    except (RuntimeError, ValueError):
        pass
