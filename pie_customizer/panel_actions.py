"""Discover editor panels and defer popups until their originating menu closes."""

import logging

import bpy

from .discovery import BrowserAction


_PENDING_POPUPS = set()
LOGGER = logging.getLogger(__name__)

# Sidebar, header and ordinary Properties panels can provide standalone content.
# Operator tool-properties and instanced list panels need transient UI pointers.
EDITOR_LABELS = {
    "VIEW_3D": ("3D View", "3D View"),
    "NODE_EDITOR": ("Node Editor", "Редактор нод"),
    "IMAGE_EDITOR": ("Image / UV Editor", "Редактор изображений / UV"),
    "PROPERTIES": ("Properties", "Свойства"),
    "SEQUENCE_EDITOR": ("Video Sequencer", "Видеоредактор"),
    "GRAPH_EDITOR": ("Graph Editor", "Редактор графиков"),
    "DOPESHEET_EDITOR": ("Dope Sheet / Timeline", "Dope Sheet / Шкала времени"),
    "NLA_EDITOR": ("NLA Editor", "Редактор NLA"),
    "CLIP_EDITOR": ("Movie Clip Editor", "Редактор клипов"),
    "TEXT_EDITOR": ("Text Editor", "Текстовый редактор"),
    "OUTLINER": ("Outliner", "Структура сцены"),
    "FILE_BROWSER": ("File / Asset Browser", "Браузер файлов / ассетов"),
    "PREFERENCES": ("Preferences", "Настройки"),
}
EDITOR_ITEMS = {
    language: (("ALL", "Все редакторы" if language == "RU" else "All Editors", ""),)
    + tuple((space, labels[language == "RU"], "") for space, labels in EDITOR_LABELS.items())
    for language in ("EN", "RU")
}


def schedule_panel_popup(identifier, context):
    def open_panel(current_context):
        if not panel_error(identifier, current_context):
            bpy.ops.wm.call_panel("INVOKE_DEFAULT", name=identifier, keep_open=True)
    schedule_popup(context, open_panel)


def schedule_popup(context, callback):
    """Let the originating pie finish before attaching a new popup handler."""
    window, area, region = context.window, context.area, context.region

    def show():
        _PENDING_POPUPS.discard(show)
        try:
            if (window not in bpy.context.window_manager.windows[:]
                    or area not in window.screen.areas[:]
                    or region not in area.regions[:]):
                return None
            with bpy.context.temp_override(window=window, area=area, region=region):
                callback(bpy.context)
        except (ReferenceError, RuntimeError, TypeError):
            LOGGER.warning("Could not open deferred popup", exc_info=True)
        return None

    _PENDING_POPUPS.add(show)
    bpy.app.timers.register(show, first_interval=0.05)


@bpy.app.handlers.persistent
def cancel_pending_popups(_unused=None):
    for callback in tuple(_PENDING_POPUPS):
        if bpy.app.timers.is_registered(callback):
            bpy.app.timers.unregister(callback)
    _PENDING_POPUPS.clear()


def register_handlers():
    if cancel_pending_popups not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(cancel_pending_popups)


def unregister_handlers():
    cancel_pending_popups()
    if cancel_pending_popups in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(cancel_pending_popups)


def registered_panels():
    pending = list(bpy.types.Panel.__subclasses__())
    seen = set()
    panels = {}
    while pending:
        cls = pending.pop()
        if cls in seen:
            continue
        seen.add(cls)
        pending.extend(cls.__subclasses__())
        identifier = getattr(cls, "bl_idname", "") or cls.__name__
        if (getattr(cls, "bl_space_type", "") in EDITOR_LABELS
                and getattr(cls, "bl_region_type", "") in {"UI", "HEADER", "TOOL_HEADER", "WINDOW", "TOOLS"}
                and "INSTANCED" not in getattr(cls, "bl_options", ())
                and bpy.types.Panel.bl_rna_get_subclass_py(identifier) is cls):
            panels[identifier] = cls
    return panels


def registered_view_panels():
    """Compatibility helper for the first panel preview's callers."""
    return {key: cls for key, cls in registered_panels().items() if cls.bl_space_type == "VIEW_3D"}


def discover_panel_actions(editor="ALL"):
    return tuple(
        BrowserAction(token=f"PANEL:{identifier}", kind="PANEL", item_id=identifier,
                      group=cls.bl_space_type.lower(), label=cls.bl_label or identifier,
                      description=f"{EDITOR_LABELS[cls.bl_space_type][0]} · {identifier}",
                      command=identifier, icon="MENU_PANEL", slot_type="PANEL",
                      search_terms=f"panel {identifier} {' '.join(EDITOR_LABELS[cls.bl_space_type])}")
        for identifier, cls in sorted(registered_panels().items(),
                                      key=lambda item: (item[1].bl_label, item[0]))
        if editor == "ALL" or cls.bl_space_type == editor
    )


def panel_error(identifier, context):
    """Return a localization key, leaving user data and editor context untouched."""
    panels = registered_panels()
    panel = panels.get(identifier)
    if panel is None:
        return "panel_missing"
    if context.area is None or context.area.type != panel.bl_space_type:
        return "panel_wrong_editor"
    try:
        seen = set()
        while panel is not None:
            if panel in seen:
                return "panel_unavailable"
            seen.add(panel)
            poll = getattr(panel, "poll", None)
            if poll is not None and not poll(context):
                return "panel_unavailable"
            parent_id = getattr(panel, "bl_parent_id", "")
            if not parent_id:
                break
            panel = panels.get(parent_id)
            if panel is None:
                return "panel_unavailable"
    except Exception:
        return "panel_unavailable"
    return ""
