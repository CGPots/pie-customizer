"""Operators used by Pie Customizer."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

import bmesh
import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)
from bpy_extras.io_utils import ExportHelper, ImportHelper

from .radial_layout import slot_count
from . import runtime
from .action_parser import parse_operator_command
from .availability import (
    MODE_FILTER_GROUPS,
    MODE_FILTER_ITEMS,
    blender_context_mode_ids,
    mode_label,
    normalized_mode_selection,
    preferred_filter_for_context_mode,
    supported_filter_ids,
)
from .discovery import (
    canonical_operator_group,
    format_operator_command,
    operator_group_items,
)
from .localization import effective_language, t
from .model import KEYMAP_CONTEXT_IDS, KEYMAP_CONTEXT_ITEMS, PC_OperatorParameter
from .operator_parameters import parameters_to_kwargs, populate_parameters
from .shortcuts import (
    EVENT_VALUE_ITEMS,
    MODIFIER_EVENT_TYPES,
    is_unsafe_plain_shortcut,
    key_storage_name,
    normalize_event_value,
    shortcut_display,
    update_modifier_state,
)
from .ui_style import SPACING_MEDIUM, SPACING_SMALL, draw_space


LOGGER = logging.getLogger(__name__)
ICON_BROWSER_COLUMNS = 10
ICON_BROWSER_PAGE_SIZE = 40
_ICON_ENUM_ITEMS = None


def _slot_icon_enum_items(_self, _context):
    global _ICON_ENUM_ITEMS
    if _ICON_ENUM_ITEMS is None:
        _ICON_ENUM_ITEMS = tuple(
            (
                icon_name,
                icon_name.replace("_", " ").title(),
                icon_name,
                icon_name,
                index,
            )
            for index, icon_name in enumerate(runtime.builtin_icon_names())
        )
    return _ICON_ENUM_ITEMS


def _matching_icon_names(query: str) -> tuple[str, ...]:
    names = runtime.builtin_icon_names()
    tokens = tuple(token for token in query.strip().upper().split() if token)
    if not tokens:
        return names
    return tuple(name for name in names if all(token in name for token in tokens))


def _icon_page_items(self, _context):
    total = len(_matching_icon_names(getattr(self, "icon_search", "")))
    page_count = max(1, (total + ICON_BROWSER_PAGE_SIZE - 1) // ICON_BROWSER_PAGE_SIZE)
    return tuple(
        (str(index), f"{index + 1} / {page_count}", "", index)
        for index in range(page_count)
    )


def _reset_icon_page(self, _context):
    self.icon_page = "0"


def _step_icon_page(self, direction: int) -> None:
    total = len(_matching_icon_names(getattr(self, "icon_search", "")))
    page_count = max(1, (total + ICON_BROWSER_PAGE_SIZE - 1) // ICON_BROWSER_PAGE_SIZE)
    try:
        current = int(self.icon_page)
    except (TypeError, ValueError):
        current = 0
    self.icon_page = str(min(max(current + direction, 0), page_count - 1))


def _previous_icon_page(self, _context):
    if not self.previous_page:
        return
    self.previous_page = False
    _step_icon_page(self, -1)


def _next_icon_page(self, _context):
    if not self.next_page:
        return
    self.next_page = False
    _step_icon_page(self, 1)


class PC_OT_AddPieMenu(bpy.types.Operator):
    bl_idname = "pie_customizer.add_menu"
    bl_label = "Add Pie Menu"
    bl_description = "Create a new custom pie menu"

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = prefs.pie_menus.add()
        menu.uid = uuid.uuid4().hex
        menu.name = f"{t(prefs, 'custom_pie')} {len(prefs.pie_menus)}"
        runtime.initialize_empty_menu(menu)
        prefs.active_menu_index = len(prefs.pie_menus) - 1
        return {"FINISHED"}


class PC_OT_RemovePieMenu(bpy.types.Operator):
    bl_idname = "pie_customizer.remove_menu"
    bl_label = "Remove Pie Menu"
    bl_description = "Remove the selected custom pie menu"

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        index = prefs.active_menu_index
        if 0 <= index < len(prefs.pie_menus):
            prefs.pie_menus.remove(index)
            prefs.active_menu_index = min(max(0, index - 1), max(0, len(prefs.pie_menus) - 1))
            runtime.rebuild_dynamic_menus(context)
        return {"FINISHED"}


class PC_OT_DuplicatePieMenu(bpy.types.Operator):
    bl_idname = "pie_customizer.duplicate_menu"
    bl_label = "Duplicate Pie Menu"
    bl_description = "Create a copy of the selected pie menu"

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        index = prefs.active_menu_index
        if not (0 <= index < len(prefs.pie_menus)):
            return {"CANCELLED"}

        source = prefs.pie_menus[index]
        data = runtime.serialize_menus(prefs)[index]
        data["uid"] = uuid.uuid4().hex
        data["name"] = (
            f"{source.name} Copy"
            if effective_language(context) == "EN"
            else f"{source.name} Копия"
        )
        runtime.load_menus(prefs, [data], replace=False)
        prefs.active_menu_index = len(prefs.pie_menus) - 1
        return {"FINISHED"}


class PC_OT_RebuildPieMenus(bpy.types.Operator):
    bl_idname = "pie_customizer.rebuild"
    bl_label = "Apply Pie Menus"
    bl_description = "Register custom pie menus and shortcuts"

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        errors = runtime.rebuild_dynamic_menus(context)
        if errors:
            self.report({"ERROR"}, errors[0])
            return {"CANCELLED"}
        self.report({"INFO"}, t(prefs, "registered"))
        return {"FINISHED"}


class PC_OT_ConfigureMenuAvailability(bpy.types.Operator):
    bl_idname = "pie_customizer.configure_menu_availability"
    bl_label = "Menu Availability"
    bl_description = "Choose the Blender modes where this pie menu is available"

    menu_uid: StringProperty(default="")  # type: ignore
    mode_filter_enabled: BoolProperty(  # type: ignore
        name="Limit by Mode",
        description="Show this pie menu only in the selected Blender modes",
        default=False,
    )
    allowed_modes: EnumProperty(  # type: ignore
        name="Available Modes",
        description="Blender modes where this pie menu is available",
        items=MODE_FILTER_ITEMS,
        options={"ENUM_FLAG"},
        default=set(),
    )

    def invoke(self, context, _event):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs else None
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        self.mode_filter_enabled = menu.mode_filter_enabled
        selected = normalized_mode_selection(menu.allowed_modes)
        if not selected:
            selected.add(preferred_filter_for_context_mode(context.mode))
        self.allowed_modes = selected
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        prefs = runtime.get_preferences(context)
        layout = self.layout
        layout.prop(self, "mode_filter_enabled", text=t(prefs, "availability_use_selected"))

        if not self.mode_filter_enabled:
            draw_space(layout, SPACING_SMALL)
            layout.label(text=t(prefs, "availability_all_help"), icon="INFO")
            return

        supported = supported_filter_ids(blender_context_mode_ids())
        language = effective_language(context)
        draw_space(layout, SPACING_SMALL)
        for group_index, (group_key, identifiers) in enumerate(MODE_FILTER_GROUPS):
            visible = tuple(identifier for identifier in identifiers if identifier in supported)
            if not visible:
                continue
            if group_index:
                draw_space(layout, SPACING_SMALL)
            layout.label(text=t(prefs, group_key))

            if group_key == "availability_edit" and "EDIT_ANY" in visible:
                layout.prop_enum(
                    self,
                    "allowed_modes",
                    "EDIT_ANY",
                    text=mode_label("EDIT_ANY", language),
                )
                visible = tuple(
                    identifier for identifier in visible if identifier != "EDIT_ANY"
                )

            grid = layout.grid_flow(
                row_major=True,
                columns=2,
                even_columns=True,
                even_rows=False,
                align=True,
            )
            if group_key == "availability_edit":
                grid.active = "EDIT_ANY" not in self.allowed_modes
            for identifier in visible:
                grid.prop_enum(
                    self,
                    "allowed_modes",
                    identifier,
                    text=mode_label(identifier, language),
                )

        if not self.allowed_modes:
            draw_space(layout, SPACING_SMALL)
            layout.label(text=t(prefs, "availability_pick_one"), icon="ERROR")

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs else None
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}
        if self.mode_filter_enabled and not self.allowed_modes:
            self.report({"ERROR"}, t(prefs, "availability_pick_one"))
            return {"CANCELLED"}

        menu.mode_filter_enabled = self.mode_filter_enabled
        menu.allowed_modes = normalized_mode_selection(self.allowed_modes)
        runtime.rebuild_dynamic_menus(context)
        self.report({"INFO"}, t(prefs, "availability_updated"))
        return {"FINISHED"}


class PC_OT_ClearShortcut(bpy.types.Operator):
    bl_idname = "pie_customizer.clear_shortcut"
    bl_label = "Clear Shortcut"
    bl_description = "Remove this menu's shortcut without deleting or disabling the menu"

    menu_uid: StringProperty(default="")  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs is not None else None
        if menu is None:
            return {"CANCELLED"}
        errors = runtime.clear_menu_shortcut(menu)
        if errors:
            self.report({"WARNING"}, "; ".join(errors))
            return {"CANCELLED"}
        self.report({"INFO"}, t(prefs, "shortcut_cleared"))
        return {"FINISHED"}


class PC_OT_ConfigureShortcut(bpy.types.Operator):
    bl_idname = "pie_customizer.configure_shortcut"
    bl_label = "Shortcut Settings"
    bl_description = "Choose the shortcut trigger type or assign another key combination"

    menu_uid: StringProperty(default="")  # type: ignore
    keymap_context: EnumProperty(  # type: ignore
        name="Shortcut Area",
        description="Editors where the shortcut opens the pie menu",
        items=KEYMAP_CONTEXT_ITEMS,
        default="VIEW_3D",
    )
    custom_keymap_name: StringProperty(default="3D View", options={"HIDDEN"})  # type: ignore
    custom_space_type: StringProperty(default="VIEW_3D", options={"HIDDEN"})  # type: ignore
    custom_region_type: StringProperty(default="WINDOW", options={"HIDDEN"})  # type: ignore
    event_value: EnumProperty(  # type: ignore
        name="Trigger",
        description="When the shortcut opens the pie menu",
        items=EVENT_VALUE_ITEMS,
        default="PRESS",
    )

    def invoke(self, context, _event):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs is not None else None
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        _select_menu(prefs, menu.uid)
        self.keymap_context = menu.keymap_context
        self.custom_keymap_name = menu.custom_keymap_name
        self.custom_space_type = menu.custom_space_type
        self.custom_region_type = menu.custom_region_type
        self.event_value = normalize_event_value(menu.event_value)
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs is not None else None
        layout = self.layout
        layout.prop(self, "keymap_context", text=t(prefs, "shortcut_area"))
        if self.keymap_context == "CUSTOM":
            custom_box = layout.box()
            custom_box.prop(self, "custom_keymap_name", text="Keymap")
            custom_box.prop(self, "custom_space_type", text="Space Type")
            custom_box.prop(self, "custom_region_type", text="Region Type")
        draw_space(layout, SPACING_SMALL)
        layout.prop(self, "event_value", text=t(prefs, "shortcut_trigger"))
        draw_space(layout, SPACING_SMALL)

        shortcut = (
            shortcut_display(menu.key, menu.ctrl, menu.shift, menu.alt, menu.oskey)
            if menu is not None and menu.key
            else t(prefs, "no_key")
        )
        row = layout.row(align=True)
        row.label(text=t(prefs, "shortcut_combination"))
        capture = row.operator(
            "pie_customizer.capture_shortcut",
            text=shortcut,
            icon="KEY_HLT",
        )
        capture.menu_uid = self.menu_uid
        capture.event_value = self.event_value
        capture.keymap_context = self.keymap_context
        capture.custom_keymap_name = self.custom_keymap_name
        capture.custom_space_type = self.custom_space_type
        capture.custom_region_type = self.custom_region_type
        if menu is not None and menu.key:
            clear = layout.operator("pie_customizer.clear_shortcut", text=t(prefs, "clear_shortcut"), icon="X")
            clear.menu_uid = menu.uid
        layout.label(text=t(prefs, "shortcut_reassign_help"), icon="INFO")

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs is not None else None
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        previous_shortcut = _shortcut_snapshot(menu)
        if self.properties.is_property_set("keymap_context"):
            menu.keymap_context = self.keymap_context
            menu.custom_keymap_name = self.custom_keymap_name
            menu.custom_space_type = self.custom_space_type
            menu.custom_region_type = self.custom_region_type
        menu.event_value = normalize_event_value(self.event_value)
        errors = runtime.rebuild_dynamic_menus(context)
        if errors:
            _restore_shortcut(menu, previous_shortcut)
            runtime.rebuild_dynamic_menus(context)
            self.report({"ERROR"}, errors[0])
            return {"CANCELLED"}

        self.report({"INFO"}, t(prefs, "shortcut_updated"))
        return {"FINISHED"}


class PC_OT_CaptureShortcut(bpy.types.Operator):
    bl_idname = "pie_customizer.capture_shortcut"
    bl_label = "Assign Shortcut"
    bl_description = "Press a key to assign it to the selected pie menu"

    menu_uid: StringProperty(default="")  # type: ignore
    event_value: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    keymap_context: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    custom_keymap_name: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    custom_space_type: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    custom_region_type: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    _modifier_state = None

    def invoke(self, context, event):
        return self._start_capture(context, event)

    def execute(self, context):
        return self._start_capture(context)

    def _start_capture(self, context, initial_event=None):
        prefs = runtime.get_preferences(context)
        if prefs is None or not prefs.pie_menus:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        menu = _menu_by_uid(prefs, self.menu_uid) if self.menu_uid else _active_menu(prefs)
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}
        self.menu_uid = menu.uid
        _select_menu(prefs, menu.uid)

        if bpy.app.background or context.window is None:
            self.report({"WARNING"}, t(prefs, "capture_shortcut_background"))
            return {"FINISHED"}

        self._modifier_state = {
            "ctrl": bool(getattr(initial_event, "ctrl", False)),
            "shift": bool(getattr(initial_event, "shift", False)),
            "alt": bool(getattr(initial_event, "alt", False)),
            "oskey": bool(getattr(initial_event, "oskey", False)),
        }
        self.report({"INFO"}, t(prefs, "capture_shortcut_prompt"))
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if prefs is not None else None
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}
        if event.type == "ESC" and event.value == "PRESS":
            self.report({"INFO"}, t(prefs, "capture_shortcut_cancelled"))
            return {"CANCELLED"}

        if event.type in MODIFIER_EVENT_TYPES:
            self._update_modifier_state(event)
            return {"RUNNING_MODAL"}
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "TIMER", "WINDOW_DEACTIVATE"}:
            return {"RUNNING_MODAL"}

        state = self._modifier_state or {}
        key = key_storage_name(event.type)
        ctrl = bool(event.ctrl or state.get("ctrl"))
        shift = bool(event.shift or state.get("shift"))
        alt = bool(event.alt or state.get("alt"))
        oskey = bool(event.oskey or state.get("oskey"))
        if is_unsafe_plain_shortcut(key, ctrl, shift, alt, oskey):
            self.report({"WARNING"}, t(prefs, "shortcut_requires_modifier"))
            return {"RUNNING_MODAL"}

        previous_shortcut = _shortcut_snapshot(menu)
        menu.key = key
        menu.ctrl = ctrl
        menu.shift = shift
        menu.alt = alt
        menu.oskey = oskey
        if self.event_value:
            menu.event_value = normalize_event_value(self.event_value)
        if self.keymap_context in KEYMAP_CONTEXT_IDS:
            menu.keymap_context = self.keymap_context
            if self.keymap_context == "CUSTOM":
                menu.custom_keymap_name = self.custom_keymap_name or "3D View"
                menu.custom_space_type = self.custom_space_type or "VIEW_3D"
                menu.custom_region_type = self.custom_region_type or "WINDOW"

        errors = runtime.rebuild_dynamic_menus(context)
        if errors:
            _restore_shortcut(menu, previous_shortcut)
            runtime.rebuild_dynamic_menus(context)
            self.report({"ERROR"}, errors[0])
            return {"CANCELLED"}

        readable = shortcut_display(
            menu.key,
            menu.ctrl,
            menu.shift,
            menu.alt,
            menu.oskey,
            menu.event_value,
        )
        self.report({"INFO"}, f"{t(prefs, 'capture_shortcut_set')}: {readable}")
        return {"FINISHED"}

    def _update_modifier_state(self, event):
        if self._modifier_state is None:
            self._modifier_state = {}
        update_modifier_state(self._modifier_state, event.type, event.value)


class PC_OT_AssignBrowserAction(bpy.types.Operator):
    bl_idname = "pie_customizer.assign_browser_action"
    bl_label = "Add Action to Pie Menu"
    bl_description = "Assign an action to the selected pie position"

    item_id: StringProperty(default="")  # type: ignore
    label: StringProperty(default="")  # type: ignore
    tooltip: StringProperty(default="")  # type: ignore
    command: StringProperty(default="")  # type: ignore
    icon: StringProperty(default="NONE")  # type: ignore
    slot_type: StringProperty(default="OPERATOR")  # type: ignore
    operator_context: StringProperty(default="INVOKE_DEFAULT")  # type: ignore

    @classmethod
    def description(cls, context, properties):
        return properties.tooltip or cls.bl_description

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = _active_menu(prefs)
        if menu is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        runtime.ensure_menu_shape(menu)
        slot = menu.slots[int(menu.active_slot_position)]
        runtime.assign_slot_action(
            slot,
            label=self.label or self.item_id,
            icon=self.icon,
            slot_type=self.slot_type,
            command=self.command,
            operator_context=self.operator_context,
        )
        self.report({"INFO"}, f"{t(prefs, 'catalog_action_assigned')}: {slot.label}")
        return {"FINISHED"}


class PC_OT_ToggleFavorite(bpy.types.Operator):
    bl_idname = "pie_customizer.toggle_favorite"
    bl_label = "Add or Remove Favorite"
    bl_description = "Save this action in catalog favorites"

    token: StringProperty(default="")  # type: ignore
    kind: StringProperty(default="OPERATOR")  # type: ignore
    item_id: StringProperty(default="")  # type: ignore
    group: StringProperty(default="")  # type: ignore
    label: StringProperty(default="")  # type: ignore
    tooltip: StringProperty(default="")  # type: ignore
    command: StringProperty(default="")  # type: ignore
    icon: StringProperty(default="NONE")  # type: ignore
    slot_type: StringProperty(default="OPERATOR")  # type: ignore
    operator_context: StringProperty(default="INVOKE_DEFAULT")  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if prefs is None:
            return {"CANCELLED"}
        for index, favorite in enumerate(prefs.favorite_actions):
            if favorite.token == self.token:
                prefs.favorite_actions.remove(index)
                prefs.catalog_page = 0
                self.report({"INFO"}, t(prefs, "favorite_removed"))
                return {"FINISHED"}

        favorite = prefs.favorite_actions.add()
        favorite.token = self.token
        favorite.kind = self.kind
        favorite.item_id = self.item_id
        favorite.group = self.group
        favorite.label = self.label
        favorite.description = self.tooltip
        favorite.command = self.command
        favorite.icon = self.icon
        favorite.slot_type = self.slot_type
        favorite.operator_context = self.operator_context
        prefs.catalog_page = 0
        self.report({"INFO"}, t(prefs, "favorite_added"))
        return {"FINISHED"}


class PC_OT_CatalogPage(bpy.types.Operator):
    bl_idname = "pie_customizer.catalog_page"
    bl_label = "Change Catalog Page"

    direction: IntProperty(default=1)  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        prefs.catalog_page = max(0, prefs.catalog_page + self.direction)
        return {"FINISHED"}


class PC_OT_SelectCatalogSection(bpy.types.Operator):
    bl_idname = "pie_customizer.select_catalog_section"
    bl_label = "Open Command Section"
    bl_description = "Show commands in the selected section"

    section: StringProperty(default="")  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if prefs is None:
            return {"CANCELLED"}
        prefs.catalog_section = self.section
        prefs.catalog_group = ""
        prefs.catalog_page = 0
        prefs.command_search = ""
        return {"FINISHED"}


class PC_OT_SelectCatalogGroup(bpy.types.Operator):
    bl_idname = "pie_customizer.select_catalog_group"
    bl_label = "Open Command Group"
    bl_description = "Show operators in the selected group"

    group: StringProperty(default="")  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if prefs is None:
            return {"CANCELLED"}
        prefs.catalog_group = self.group
        prefs.catalog_page = 0
        return {"FINISHED"}


class PC_OT_SearchEntireCatalog(bpy.types.Operator):
    bl_idname = "pie_customizer.search_entire_catalog"
    bl_label = "Search Entire Catalog"
    bl_description = "Continue the current search across the entire catalog"

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if prefs is None:
            return {"CANCELLED"}
        query = prefs.command_search
        prefs.catalog_browse_mode = "SEARCH"
        prefs.catalog_section = ""
        prefs.catalog_group = ""
        prefs.catalog_page = 0
        prefs.command_search = query
        return {"FINISHED"}


def _operator_group_search_items(self, context):
    return operator_group_items(effective_language(context))


class PC_OT_SelectOperatorGroup(bpy.types.Operator):
    bl_idname = "pie_customizer.select_operator_group"
    bl_label = "Select Command Source"
    bl_description = "Search and select a Blender operator source"
    bl_property = "group"

    group: EnumProperty(items=_operator_group_search_items)  # type: ignore

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if prefs is None:
            return {"CANCELLED"}
        prefs.operator_group = canonical_operator_group(self.group)
        prefs.catalog_page = 0
        return {"FINISHED"}


class PC_OT_ConfigureOperator(bpy.types.Operator):
    bl_idname = "pie_customizer.configure_operator"
    bl_label = "Command Parameters"
    bl_description = "Configure Blender operator parameters"

    menu_uid: StringProperty(default="")  # type: ignore
    slot_position: StringProperty(default="0")  # type: ignore
    operator_id: StringProperty(default="")  # type: ignore
    parameters: CollectionProperty(type=PC_OperatorParameter)  # type: ignore

    def invoke(self, context, event):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid)
        if menu is None:
            return {"CANCELLED"}
        slot = menu.slots[int(self.slot_position)]
        try:
            parsed = parse_operator_command(slot.command)
            self.operator_id = parsed.operator_id
            count = populate_parameters(self.parameters, self.operator_id, parsed.kwargs)
        except Exception as exc:
            LOGGER.exception("Could not open operator parameters")
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if count == 0:
            self.report({"INFO"}, t(prefs, "no_operator_parameters"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=560)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self.operator_id, icon="OPTIONS")
        draw_space(layout, SPACING_SMALL)
        parameter_box = layout.box()
        parameter_column = parameter_box.column(align=False)
        for parameter in self.parameters:
            row = parameter_column.row(align=True)
            split = row.split(factor=0.45, align=True)
            label = parameter.label or parameter.identifier
            if parameter.value_type == "BOOLEAN":
                split.label(text=label)
                split.prop(parameter, "bool_mode", text="")
                continue

            label_row = split.row(align=True)
            label_row.prop(parameter, "enabled", text="")
            label_row.label(text=label)
            value_row = split.row(align=True)
            value_row.enabled = parameter.enabled
            if parameter.value_type == "INT":
                value_row.prop(parameter, "int_value", text="")
            elif parameter.value_type == "FLOAT":
                value_row.prop(parameter, "float_value", text="")
            elif parameter.value_type == "ENUM":
                value_row.prop(parameter, "enum_value", text="")
            else:
                value_row.prop(parameter, "string_value", text="")

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid)
        if menu is None:
            return {"CANCELLED"}
        slot = menu.slots[int(self.slot_position)]
        slot.command = format_operator_command(self.operator_id, parameters_to_kwargs(self.parameters))
        self.report({"INFO"}, t(prefs, "operator_parameters_saved"))
        return {"FINISHED"}


class PC_OT_ChooseSlotIcon(bpy.types.Operator):
    bl_idname = "pie_customizer.choose_slot_icon"
    bl_label = "Choose Icon"
    bl_description = "Choose a built-in Blender icon for the selected pie button"

    menu_uid: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    slot_position: StringProperty(default="0", options={"HIDDEN"})  # type: ignore
    quick_add_session: StringProperty(  # type: ignore
        default="",
        options={"HIDDEN", "SKIP_SAVE"},
    )
    icon_search: StringProperty(  # type: ignore
        name="Icon Search",
        description="Filter icons by their Blender identifier",
        default="",
        options={"TEXTEDIT_UPDATE"},
        update=_reset_icon_page,
    )
    icon_page: EnumProperty(  # type: ignore
        name="Icon Page",
        description="Choose a page of matching icons",
        items=_icon_page_items,
    )
    previous_page: BoolProperty(  # type: ignore
        default=False,
        options={"SKIP_SAVE"},
        update=_previous_icon_page,
    )
    next_page: BoolProperty(  # type: ignore
        default=False,
        options={"SKIP_SAVE"},
        update=_next_icon_page,
    )
    icon: EnumProperty(  # type: ignore
        name="Icon",
        description="Built-in Blender icon used by this pie button",
        items=_slot_icon_enum_items,
    )

    def invoke(self, context, _event):
        prefs = runtime.get_preferences(context)
        if self.quick_add_session:
            from . import quick_add

            target = quick_add.quick_add_icon_target(self.quick_add_session)
            if target is None:
                self.report({"ERROR"}, t(prefs, "no_active_menu"))
                return {"CANCELLED"}
            current_icon = runtime.safe_icon(target.slot_icon)
        else:
            menu = _menu_by_uid(prefs, self.menu_uid)
            slot = _slot_by_position(menu, self.slot_position)
            if slot is None:
                self.report({"ERROR"}, t(prefs, "no_active_menu"))
                return {"CANCELLED"}

            _select_menu(prefs, menu.uid)
            menu.active_slot_position = self.slot_position
            current_icon = runtime.safe_icon(slot.icon)
        self.icon = (
            current_icon
            if current_icon in runtime.builtin_icon_names()
            else "NONE"
        )
        self.icon_search = ""
        self.icon_page = "0"
        return context.window_manager.invoke_props_dialog(self, width=660)

    def draw(self, context):
        prefs = runtime.get_preferences(context)
        layout = self.layout

        selected = runtime.safe_icon(self.icon)
        preview = layout.row(align=True)
        preview.label(
            text=f"{t(prefs, 'icon_selected')}: {selected}",
            icon=selected if selected != "NONE" else "IMAGE_DATA",
        )
        clear = preview.row(align=True)
        clear.enabled = selected != "NONE"
        clear.prop_enum(self, "icon", "NONE", text=t(prefs, "icon_none"), icon="X")

        draw_space(layout, SPACING_SMALL)
        layout.prop(self, "icon_search", text="", icon="VIEWZOOM")

        matches = _matching_icon_names(self.icon_search)
        page_count = max(
            1,
            (len(matches) + ICON_BROWSER_PAGE_SIZE - 1) // ICON_BROWSER_PAGE_SIZE,
        )
        try:
            page = min(max(int(self.icon_page), 0), page_count - 1)
        except (TypeError, ValueError):
            page = 0
        start = page * ICON_BROWSER_PAGE_SIZE
        visible = matches[start : start + ICON_BROWSER_PAGE_SIZE]

        draw_space(layout, SPACING_SMALL)
        if visible:
            grid = layout.grid_flow(
                row_major=True,
                columns=ICON_BROWSER_COLUMNS,
                even_columns=True,
                even_rows=True,
                align=True,
            )
            for icon_name in visible:
                grid.prop_enum(
                    self,
                    "icon",
                    icon_name,
                    text="",
                    icon=icon_name if icon_name != "NONE" else "X",
                )
        else:
            layout.label(text=t(prefs, "icon_no_results"), icon="INFO")

        draw_space(layout, SPACING_MEDIUM)
        footer = layout.row(align=True)
        footer.label(text=t(prefs, "icon_results").format(count=len(matches)))
        pages = footer.row(align=True)
        pages.enabled = page_count > 1
        pages.prop(self, "icon_page", text=t(prefs, "icon_page"))
        previous = pages.row(align=True)
        previous.enabled = page > 0
        previous.prop(self, "previous_page", text="", icon="TRIA_LEFT", toggle=True)
        following = pages.row(align=True)
        following.enabled = page + 1 < page_count
        following.prop(self, "next_page", text="", icon="TRIA_RIGHT", toggle=True)
        layout.label(text=t(prefs, "icon_search_help"), icon="INFO")

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if self.quick_add_session:
            from . import quick_add

            target = quick_add.quick_add_icon_target(self.quick_add_session)
            if target is None:
                self.report({"ERROR"}, t(prefs, "no_active_menu"))
                return {"CANCELLED"}
            target.slot_icon = runtime.safe_icon(self.icon)
            self.report({"INFO"}, t(prefs, "icon_updated"))
            return {"FINISHED"}

        menu = _menu_by_uid(prefs, self.menu_uid)
        slot = _slot_by_position(menu, self.slot_position)
        if slot is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        slot.icon = runtime.safe_icon(self.icon)
        slot.tool_icon = ""
        self.report({"INFO"}, t(prefs, "icon_updated"))
        return {"FINISHED"}


class PC_OT_ClearSlot(bpy.types.Operator):
    bl_idname = "pie_customizer.clear_slot"
    bl_label = "Clear Position"
    bl_description = "Remove the action from the selected pie position"

    menu_uid: StringProperty(default="", options={"SKIP_SAVE"})  # type: ignore
    slot_position: StringProperty(default="", options={"SKIP_SAVE"})  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        if prefs is None or not prefs.pie_menus:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}

        menu = _menu_by_uid(prefs, self.menu_uid) if self.menu_uid else _active_menu(prefs)
        slot = _slot_by_position(menu, self.slot_position or (menu.active_slot_position if menu else ""))
        if slot is None:
            self.report({"ERROR"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}
        runtime.clear_slot(slot)
        self.report({"INFO"}, t(prefs, "slot_cleared"))
        return {"FINISHED"}


class PC_OT_SelectSlot(bpy.types.Operator):
    bl_idname = "pie_customizer.select_slot"
    bl_label = "Select Position"
    bl_description = "Select this position for editing, without running its action"

    position: StringProperty(default="0")  # type: ignore
    menu_uid: StringProperty(default="", options={"SKIP_SAVE"})  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = _menu_by_uid(prefs, self.menu_uid) if self.menu_uid else _active_menu(prefs)
        if menu is None or self.position not in {str(index) for index in range(slot_count(menu))}:
            return {"CANCELLED"}
        menu.active_slot_position = self.position
        return {"FINISHED"}


class PC_OT_AddMirrorXCleanSeam(bpy.types.Operator):
    bl_idname = "pie_customizer.add_mirror_x_clean_seam"
    bl_label = "Add Mirror X from 3D Cursor"
    bl_description = (
        "Create a Plain Axes Empty at the 3D Cursor, use it as the Mirror "
        "Object, and optionally delete the face at the mirror seam"
    )
    bl_options = {"REGISTER", "UNDO"}

    delete_selected_faces: BoolProperty(  # type: ignore
        name="Delete Seam Faces",
        description=(
            "Delete selected faces, or automatically delete the closest cap "
            "facing the mirror plane when no faces are selected"
        ),
        default=True,
    )
    use_clip: BoolProperty(  # type: ignore
        name="Clip at Mirror Plane",
        description="Prevent vertices from crossing the mirror plane",
        default=True,
    )
    merge_threshold: FloatProperty(  # type: ignore
        name="Merge Distance",
        description="Distance used to merge vertices at the mirror plane",
        default=0.001,
        min=0.0,
        max=1.0,
        precision=4,
        subtype="DISTANCE",
    )
    use_bisect: BoolProperty(  # type: ignore
        name="Bisect X",
        description="Cut the mesh at the X mirror plane before mirroring",
        default=False,
    )
    flip_bisect: BoolProperty(  # type: ignore
        name="Flip Bisect Side",
        description="Keep the opposite side of the X bisect",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        active_object = context.active_object
        return (
            active_object is not None
            and active_object.type == "MESH"
            and context.mode in {"OBJECT", "EDIT_MESH"}
        )

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, _context):
        layout = self.layout
        layout.prop(self, "delete_selected_faces")
        layout.separator()
        layout.prop(self, "use_clip")
        layout.prop(self, "merge_threshold")
        bisect_row = layout.row(align=True)
        bisect_row.prop(self, "use_bisect")
        flip_row = bisect_row.row(align=True)
        flip_row.enabled = self.use_bisect
        flip_row.prop(self, "flip_bisect")

    def execute(self, context):
        active_object = context.active_object
        deleted_faces = 0
        mirror_matrix = context.scene.cursor.matrix.copy()

        if self.delete_selected_faces:
            if context.mode == "EDIT_MESH":
                edit_mesh = bmesh.from_edit_mesh(active_object.data)
                edit_mesh.normal_update()
                seam_faces = [
                    face for face in edit_mesh.faces if face.select and not face.hide
                ]
                if not seam_faces:
                    seam_faces = _automatic_mirror_seam_faces(
                        edit_mesh.faces,
                        active_object.matrix_world,
                        mirror_matrix,
                        self.merge_threshold,
                    )
                deleted_faces = len(seam_faces)
                if seam_faces:
                    bmesh.ops.delete(
                        edit_mesh,
                        geom=seam_faces,
                        context="FACES_ONLY",
                    )
                    bmesh.update_edit_mesh(
                        active_object.data,
                        loop_triangles=False,
                        destructive=True,
                    )
            else:
                object_mesh = bmesh.new()
                object_mesh.from_mesh(active_object.data)
                object_mesh.normal_update()
                seam_faces = _automatic_mirror_seam_faces(
                    object_mesh.faces,
                    active_object.matrix_world,
                    mirror_matrix,
                    self.merge_threshold,
                )
                deleted_faces = len(seam_faces)
                if seam_faces:
                    bmesh.ops.delete(
                        object_mesh,
                        geom=seam_faces,
                        context="FACES_ONLY",
                    )
                    object_mesh.to_mesh(active_object.data)
                    active_object.data.update()
                object_mesh.free()

        modifier = active_object.modifiers.new(name="Mirror X", type="MIRROR")
        modifier.use_axis[0] = True
        modifier.use_axis[1] = False
        modifier.use_axis[2] = False
        modifier.use_clip = self.use_clip
        modifier.use_mirror_merge = True
        modifier.merge_threshold = self.merge_threshold
        modifier.use_bisect_axis[0] = self.use_bisect
        modifier.use_bisect_flip_axis[0] = self.flip_bisect

        mirror_object = bpy.data.objects.new(
            name="mrr",
            object_data=None,
        )
        mirror_object.empty_display_type = "PLAIN_AXES"
        mirror_object.empty_display_size = 1.0
        mirror_object.matrix_world = mirror_matrix
        target_collection = (
            active_object.users_collection[0]
            if active_object.users_collection
            else context.collection
        )
        target_collection.objects.link(mirror_object)
        modifier.mirror_object = mirror_object

        prefs = runtime.get_preferences(context)
        if self.delete_selected_faces:
            message = (
                f"{t(prefs, 'mirror_x_added')}; "
                f"{t(prefs, 'mirror_x_faces_deleted')}: {deleted_faces}"
            )
        else:
            message = f"{t(prefs, 'mirror_x_added')}; {t(prefs, 'mirror_x_faces_kept')}"
        self.report({"INFO"}, message)
        return {"FINISHED"}


def _automatic_mirror_seam_faces(
    faces,
    object_matrix,
    mirror_matrix,
    merge_threshold,
):
    """Find the nearest cap facing the local-X plane of the mirror object."""

    object_to_mirror = mirror_matrix.inverted_safe() @ object_matrix
    normal_matrix = object_to_mirror.to_3x3().inverted_safe().transposed()
    tolerance = max(float(merge_threshold), 1e-6)
    candidates = []

    for face in faces:
        if face.hide:
            continue
        center = object_to_mirror @ face.calc_center_median()
        normal = normal_matrix @ face.normal
        if normal.length_squared == 0.0:
            continue
        normal.normalize()

        if abs(center.x) <= tolerance:
            facing_amount = abs(normal.x)
        else:
            direction_to_plane = -1.0 if center.x > 0.0 else 1.0
            facing_amount = normal.x * direction_to_plane
        if facing_amount < 0.5:
            continue
        candidates.append((abs(center.x), face))

    if not candidates:
        return []
    nearest_distance = min(distance for distance, _face in candidates)
    return [
        face
        for distance, face in candidates
        if distance <= nearest_distance + tolerance
    ]


def _active_menu(prefs):
    if prefs is None or not prefs.pie_menus:
        return None
    index = min(max(prefs.active_menu_index, 0), len(prefs.pie_menus) - 1)
    return prefs.pie_menus[index]


def _menu_by_uid(prefs, uid: str):
    if prefs is None:
        return None
    for menu in prefs.pie_menus:
        if menu.uid == uid:
            return menu
    return None


def _slot_by_position(menu, position: str):
    if menu is None or position not in {str(index) for index in range(slot_count(menu))}:
        return None
    runtime.ensure_menu_shape(menu)
    return menu.slots[int(position)]


def _select_menu(prefs, menu_uid: str):
    for index, candidate in enumerate(prefs.pie_menus):
        if candidate.uid == menu_uid:
            prefs.active_menu_index = index
            return


def _shortcut_snapshot(menu):
    return {
        "keymap_context": menu.keymap_context,
        "custom_keymap_name": menu.custom_keymap_name,
        "custom_space_type": menu.custom_space_type,
        "custom_region_type": menu.custom_region_type,
        "key": menu.key,
        "event_value": menu.event_value,
        "ctrl": menu.ctrl,
        "shift": menu.shift,
        "alt": menu.alt,
        "oskey": menu.oskey,
    }


def _restore_shortcut(menu, values):
    for name, value in values.items():
        setattr(menu, name, value)


class PC_OT_ActivateSculptBrushProfile(bpy.types.Operator):
    bl_idname = "pie_customizer.activate_sculpt_brush_profile"
    bl_label = "Activate Sculpt Brush with Settings"
    bl_description = "Activate a Sculpt brush and restore its saved settings"
    bl_options = {"REGISTER", "UNDO"}

    brush_name: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    activation_command: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    settings_json: StringProperty(default="", options={"HIDDEN"})  # type: ignore

    @classmethod
    def description(cls, context, properties):
        name = properties.brush_name or cls.bl_label
        return t(
            runtime.get_preferences(context),
            "sculpt_brush_profile_description",
        ).format(name=name)

    def execute(self, context):
        try:
            settings = json.loads(self.settings_json)
            result = runtime.run_operator_command(
                self.activation_command,
                "EXEC_DEFAULT",
            )
            if "FINISHED" not in result:
                return result
            runtime.apply_sculpt_brush_settings(context, settings)
            return {"FINISHED"}
        except Exception as exc:
            LOGGER.exception("Sculpt brush profile activation failed")
            self.report({"ERROR"}, f"Pie Customizer: {exc}")
            return {"CANCELLED"}


VOXEL_REMESH_PROPERTY_IDS = (
    "remesh_voxel_size",
    "remesh_voxel_adaptivity",
    "use_remesh_fix_poles",
    "use_remesh_preserve_volume",
    "use_remesh_preserve_attributes",
)


def apply_voxel_remesh_settings(properties, mesh, *, apply_all=False) -> int:
    """Apply the Voxel Remesh values selected by an action or its dialog."""

    applied = 0
    for property_id in VOXEL_REMESH_PROPERTY_IDS:
        if not apply_all and not _operator_property_is_set(properties, property_id):
            continue
        try:
            setattr(mesh, property_id, getattr(properties, property_id))
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            continue
        applied += 1
    return applied


def seed_voxel_remesh_settings(properties, mesh) -> int:
    """Fill unset dialog values from the active Mesh's current settings."""

    seeded = 0
    for property_id in VOXEL_REMESH_PROPERTY_IDS:
        if _operator_property_is_set(properties, property_id):
            continue
        try:
            setattr(properties, property_id, getattr(mesh, property_id))
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            continue
        seeded += 1
    return seeded


def _operator_property_is_set(properties, property_id: str) -> bool:
    property_state = getattr(properties, "properties", properties)
    is_property_set = getattr(property_state, "is_property_set", None)
    if not callable(is_property_set):
        return True
    try:
        return bool(is_property_set(property_id, ghost=False))
    except TypeError:
        try:
            return bool(is_property_set(property_id))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return False
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return False


class PC_OT_VoxelRemesh(bpy.types.Operator):
    bl_idname = "pie_customizer.voxel_remesh"
    bl_label = "Voxel Remesh"
    bl_description = "Run Voxel Remesh with optional settings saved in this pie action"
    bl_options = {"REGISTER", "UNDO"}

    remesh_voxel_size: FloatProperty(  # type: ignore
        name="Voxel Size",
        description=(
            "Size of the voxel in object space; lower values preserve finer details"
        ),
        default=0.1,
        min=0.0001,
        soft_min=0.0001,
        subtype="DISTANCE",
        unit="LENGTH",
        precision=4,
        options={"SKIP_SAVE"},
    )
    remesh_voxel_adaptivity: FloatProperty(  # type: ignore
        name="Adaptivity",
        description=(
            "Simplify geometry where detail is not needed; values above zero disable Fix Poles"
        ),
        default=0.0,
        min=0.0,
        max=1.0,
        subtype="FACTOR",
        precision=4,
        options={"SKIP_SAVE"},
    )
    use_remesh_fix_poles: BoolProperty(  # type: ignore
        name="Fix Poles",
        description="Produce fewer poles and a better topology flow",
        default=False,
        options={"SKIP_SAVE"},
    )
    use_remesh_preserve_volume: BoolProperty(  # type: ignore
        name="Preserve Volume",
        description="Project the result to preserve the original volume and details",
        default=False,
        options={"SKIP_SAVE"},
    )
    use_remesh_preserve_attributes: BoolProperty(  # type: ignore
        name="Preserve Attributes",
        description="Transfer all attributes to the new mesh",
        default=False,
        options={"SKIP_SAVE"},
    )
    use_dialog_values: BoolProperty(  # type: ignore
        default=False,
        options={"HIDDEN", "SKIP_SAVE"},
    )

    @classmethod
    def poll(cls, context):
        active_object = getattr(context, "object", None)
        return (
            active_object is not None
            and getattr(active_object, "type", "") == "MESH"
            and bpy.ops.object.voxel_remesh.poll()
        )

    def invoke(self, context, event):
        active_object = getattr(context, "object", None)
        mesh = getattr(active_object, "data", None)
        if mesh is None:
            return {"CANCELLED"}
        seed_voxel_remesh_settings(self, mesh)
        self.use_dialog_values = True
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, "remesh_voxel_size")
        layout.prop(self, "remesh_voxel_adaptivity")
        fix_poles = layout.row()
        fix_poles.enabled = self.remesh_voxel_adaptivity == 0.0
        fix_poles.prop(self, "use_remesh_fix_poles")
        layout.prop(self, "use_remesh_preserve_volume")
        layout.prop(self, "use_remesh_preserve_attributes")

    def execute(self, context):
        active_object = getattr(context, "object", None)
        mesh = getattr(active_object, "data", None)
        if mesh is None:
            return {"CANCELLED"}
        apply_voxel_remesh_settings(
            self,
            mesh,
            apply_all=self.use_dialog_values,
        )
        return bpy.ops.object.voxel_remesh("EXEC_DEFAULT")


DYNTOPO_PROPERTY_IDS = (
    "detail_type_method",
    "detail_refine_method",
    "detail_size",
    "constant_detail_resolution",
    "detail_percent",
)


def apply_dynamic_topology_settings(properties, sculpt) -> int:
    applied = 0
    for property_id in DYNTOPO_PROPERTY_IDS:
        if not _operator_property_is_set(properties, property_id):
            continue
        try:
            setattr(sculpt, property_id, getattr(properties, property_id))
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            continue
        applied += 1
    return applied


class PC_OT_DynamicTopologyToggle(bpy.types.Operator):
    bl_idname = "pie_customizer.dynamic_topology_toggle"
    bl_label = "Dynamic Topology"
    bl_description = "Toggle Dynamic Topology with optional saved detail settings"
    bl_options = {"REGISTER", "UNDO"}

    detail_type_method: EnumProperty(  # type: ignore
        name="Detailing",
        description="How Dynamic Topology calculates mesh detail size",
        items=(
            ("RELATIVE", "Relative Detail", "Use screen-space pixel size"),
            ("CONSTANT", "Constant Detail", "Use a Blender-unit resolution"),
            ("BRUSH", "Brush Detail", "Use a percentage of the brush radius"),
            ("MANUAL", "Manual Detail", "Use a constant manual resolution"),
        ),
        default="RELATIVE",
        options={"SKIP_SAVE"},
    )
    detail_refine_method: EnumProperty(  # type: ignore
        name="Refine Method",
        description="How Dynamic Topology adds or removes mesh detail",
        items=(
            ("SUBDIVIDE", "Subdivide Edges", "Add detail by subdividing edges"),
            ("COLLAPSE", "Collapse Edges", "Remove detail by collapsing edges"),
            (
                "SUBDIVIDE_COLLAPSE",
                "Subdivide Collapse",
                "Add and remove detail as needed",
            ),
        ),
        default="SUBDIVIDE_COLLAPSE",
        options={"SKIP_SAVE"},
    )
    detail_size: FloatProperty(  # type: ignore
        name="Detail Size",
        description="Maximum edge length in pixels for Relative Detail",
        default=12.0,
        min=0.5,
        max=40.0,
        precision=2,
        options={"SKIP_SAVE"},
    )
    constant_detail_resolution: FloatProperty(  # type: ignore
        name="Resolution",
        description=(
            "Constant or Manual detail resolution; higher values create smaller edges"
        ),
        default=3.0,
        min=0.0001,
        soft_min=0.001,
        soft_max=1000.0,
        precision=4,
        options={"SKIP_SAVE"},
    )
    detail_percent: FloatProperty(  # type: ignore
        name="Detail Percent",
        description="Maximum edge length as a percentage of the brush radius",
        default=25.0,
        min=0.5,
        max=100.0,
        subtype="PERCENTAGE",
        precision=2,
        options={"SKIP_SAVE"},
    )

    @classmethod
    def poll(cls, context):
        return (
            getattr(context, "sculpt_object", None) is not None
            and getattr(getattr(context, "tool_settings", None), "sculpt", None)
            is not None
            and bpy.ops.sculpt.dynamic_topology_toggle.poll()
        )

    def execute(self, context):
        sculpt = getattr(getattr(context, "tool_settings", None), "sculpt", None)
        if sculpt is None:
            return {"CANCELLED"}
        apply_dynamic_topology_settings(self, sculpt)
        return bpy.ops.sculpt.dynamic_topology_toggle("EXEC_DEFAULT")


SYMMETRIZE_PROPERTY_IDS = (
    "symmetrize_direction",
    "merge_tolerance",
)


def apply_symmetrize_direction(properties, sculpt, *, apply_all=False) -> int:
    if (
        not apply_all
        and not _operator_property_is_set(properties, "symmetrize_direction")
    ):
        return 0
    try:
        sculpt.symmetrize_direction = properties.symmetrize_direction
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return 0
    return 1


def seed_symmetrize_settings(properties, sculpt, native_properties=None) -> int:
    """Fill unset dialog values from the current Sculpt and native settings."""

    seeded = 0
    if not _operator_property_is_set(properties, "symmetrize_direction"):
        try:
            properties.symmetrize_direction = sculpt.symmetrize_direction
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            pass
        else:
            seeded += 1
    if (
        native_properties is not None
        and not _operator_property_is_set(properties, "merge_tolerance")
    ):
        try:
            properties.merge_tolerance = native_properties.merge_tolerance
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            pass
        else:
            seeded += 1
    return seeded


class PC_OT_Symmetrize(bpy.types.Operator):
    bl_idname = "pie_customizer.symmetrize"
    bl_label = "Symmetrize"
    bl_description = "Symmetrize with an optional saved direction and merge distance"
    bl_options = {"REGISTER", "UNDO"}

    symmetrize_direction: EnumProperty(  # type: ignore
        name="Direction",
        description="Source and destination for the Symmetrize operation",
        items=(
            ("NEGATIVE_X", "-X to +X", "Copy the negative X side to positive X"),
            ("POSITIVE_X", "+X to -X", "Copy the positive X side to negative X"),
            ("NEGATIVE_Y", "-Y to +Y", "Copy the negative Y side to positive Y"),
            ("POSITIVE_Y", "+Y to -Y", "Copy the positive Y side to negative Y"),
            ("NEGATIVE_Z", "-Z to +Z", "Copy the negative Z side to positive Z"),
            ("POSITIVE_Z", "+Z to -Z", "Copy the positive Z side to negative Z"),
        ),
        default="NEGATIVE_X",
        options={"SKIP_SAVE"},
    )
    merge_tolerance: FloatProperty(  # type: ignore
        name="Merge Distance",
        description="Distance within which mirrored vertices are merged",
        default=0.0005,
        min=0.0,
        subtype="DISTANCE",
        unit="LENGTH",
        precision=6,
        options={"SKIP_SAVE"},
    )
    use_dialog_values: BoolProperty(  # type: ignore
        default=False,
        options={"HIDDEN", "SKIP_SAVE"},
    )

    @classmethod
    def poll(cls, context):
        return (
            getattr(context, "sculpt_object", None) is not None
            and bpy.ops.sculpt.symmetrize.poll()
        )

    def invoke(self, context, event):
        sculpt = getattr(getattr(context, "tool_settings", None), "sculpt", None)
        if sculpt is None:
            return {"CANCELLED"}
        try:
            native_properties = context.window_manager.operator_properties_last(
                "sculpt.symmetrize"
            )
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            native_properties = None
        seed_symmetrize_settings(self, sculpt, native_properties)
        self.use_dialog_values = True
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, "symmetrize_direction")
        layout.prop(self, "merge_tolerance")

    def execute(self, context):
        sculpt = getattr(getattr(context, "tool_settings", None), "sculpt", None)
        if sculpt is None:
            return {"CANCELLED"}
        apply_symmetrize_direction(
            self,
            sculpt,
            apply_all=self.use_dialog_values,
        )
        if self.use_dialog_values or _operator_property_is_set(
            self,
            "merge_tolerance",
        ):
            return bpy.ops.sculpt.symmetrize(
                "EXEC_DEFAULT",
                merge_tolerance=self.merge_tolerance,
            )
        return bpy.ops.sculpt.symmetrize("EXEC_DEFAULT")


class PC_OT_OpenPie(bpy.types.Operator):
    bl_idname = "pie_customizer.open_pie"
    bl_label = "Open Pie Menu"
    bl_description = "Close this menu and open the selected pie menu"

    menu_id: StringProperty(default="")  # type: ignore
    navigation_path: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore

    def execute(self, context):
        identifier = self.menu_id.strip()
        error = runtime.pie_menu_error(identifier, context)
        if error:
            self.report({"WARNING"}, t(runtime.get_preferences(context), error))
            return {"CANCELLED"}
        runtime.schedule_pie_menu(identifier, context, self.navigation_path)
        return {"FINISHED"}


class PC_OT_OpenPanel(bpy.types.Operator):
    bl_idname = "pie_customizer.open_panel"
    bl_label = "Open Panel"
    bl_description = "Open a registered Blender panel near the cursor"

    panel_id: StringProperty(default="")  # type: ignore

    def execute(self, context):
        from .panel_actions import panel_error, schedule_panel_popup
        identifier = self.panel_id.strip()
        error = panel_error(identifier, context)
        if error:
            message = t(runtime.get_preferences(context), error)
            if error == "panel_wrong_editor":
                from .panel_actions import registered_panels, EDITOR_LABELS
                panel = registered_panels().get(identifier)
                if panel is not None:
                    message += ": " + EDITOR_LABELS[panel.bl_space_type][0]
            self.report({"WARNING"}, message)
            return {"CANCELLED"}
        try:
            schedule_panel_popup(identifier, context)
            return {"FINISHED"}
        except (RuntimeError, TypeError) as exc:
            self.report({"WARNING"}, f"{t(runtime.get_preferences(context), 'panel_unavailable')}: {exc}")
            return {"CANCELLED"}


class PC_OT_RunAction(bpy.types.Operator):
    bl_idname = "pie_customizer.run_action"
    bl_label = "Run Pie Menu Action"
    bl_description = "Run an action assigned to a pie menu"
    bl_options = {"REGISTER", "UNDO"}

    action_type: EnumProperty(  # type: ignore
        items=(
            ("OPERATOR", "Operator", ""),
            ("PROPERTY", "Property", ""),
        ),
        default="OPERATOR",
    )
    command: StringProperty(default="")  # type: ignore
    operator_context: StringProperty(default="INVOKE_DEFAULT")  # type: ignore
    context_space_type: StringProperty(default="", options={"HIDDEN"})  # type: ignore
    tooltip: StringProperty(default="", options={"HIDDEN"})  # type: ignore

    @classmethod
    def description(cls, context, properties):
        return properties.tooltip or cls.bl_description

    def execute(self, context):
        try:
            if self.action_type == "OPERATOR":
                return runtime.run_operator_command(self.command, self.operator_context)
            if self.action_type == "PROPERTY":
                return runtime.run_property_command(
                    self.command,
                    context,
                    self.context_space_type,
                )
        except Exception as exc:
            LOGGER.exception("Pie action failed | type=%s", self.action_type)
            self.report({"ERROR"}, f"Pie Customizer: {exc}")
            return {"CANCELLED"}

        return {"CANCELLED"}


class PC_OT_ExportPreset(bpy.types.Operator, ExportHelper):
    bl_idname = "pie_customizer.export_preset"
    bl_label = "Export Pie Menus"
    bl_description = "Export custom pie menus to a JSON file"

    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})  # type: ignore

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        payload = {
            "version": 1,
            "addon": "pie_customizer",
            "pie_menus": runtime.serialize_menus(prefs),
        }
        try:
            Path(self.filepath).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as exc:
            LOGGER.exception("Preset export failed")
            self.report({"ERROR"}, f"{t(prefs, 'export_failed')}: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{t(prefs, 'exported')}: {len(payload['pie_menus'])}")
        return {"FINISHED"}


class PC_OT_ImportPreset(bpy.types.Operator, ImportHelper):
    bl_idname = "pie_customizer.import_preset"
    bl_label = "Import Pie Menus"
    bl_description = "Import custom pie menus from a JSON file"

    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})  # type: ignore
    merge_mode: EnumProperty(  # type: ignore
        name="Import Mode",
        items=(
            ("APPEND", "Append", "Append imported menus to the existing menus"),
            ("REPLACE", "Replace", "Remove existing menus and load the imported menus"),
        ),
        default="APPEND",
    )

    def draw(self, context):
        self.layout.prop(self, "merge_mode", expand=True)

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        backup = runtime.serialize_menus(prefs)
        try:
            payload = json.loads(Path(self.filepath).read_text(encoding="utf-8"))
            items = payload.get("pie_menus")
            if not isinstance(items, list):
                raise ValueError(t(prefs, "missing_menus"))
            runtime.load_menus(prefs, items, replace=self.merge_mode == "REPLACE")
        except Exception as exc:
            LOGGER.exception("Preset import failed")
            if runtime.serialize_menus(prefs) != backup:
                runtime.load_menus(prefs, backup, replace=True)
            self.report({"ERROR"}, f"{t(prefs, 'import_failed')}: {exc}")
            return {"CANCELLED"}

        prefs.active_menu_index = max(0, len(prefs.pie_menus) - 1)
        runtime.rebuild_dynamic_menus(context)
        self.report({"INFO"}, f"{t(prefs, 'imported')}: {len(items)}")
        return {"FINISHED"}


CLASSES = (
    PC_OT_AddPieMenu,
    PC_OT_RemovePieMenu,
    PC_OT_DuplicatePieMenu,
    PC_OT_RebuildPieMenus,
    PC_OT_ConfigureMenuAvailability,
    PC_OT_ConfigureShortcut,
    PC_OT_ClearShortcut,
    PC_OT_CaptureShortcut,
    PC_OT_AssignBrowserAction,
    PC_OT_ToggleFavorite,
    PC_OT_CatalogPage,
    PC_OT_SelectCatalogSection,
    PC_OT_SelectCatalogGroup,
    PC_OT_SearchEntireCatalog,
    PC_OT_SelectOperatorGroup,
    PC_OT_ConfigureOperator,
    PC_OT_ChooseSlotIcon,
    PC_OT_ClearSlot,
    PC_OT_SelectSlot,
    PC_OT_AddMirrorXCleanSeam,
    PC_OT_ActivateSculptBrushProfile,
    PC_OT_VoxelRemesh,
    PC_OT_DynamicTopologyToggle,
    PC_OT_Symmetrize,
    PC_OT_RunAction,
    PC_OT_OpenPanel,
    PC_OT_OpenPie,
    PC_OT_ExportPreset,
    PC_OT_ImportPreset,
)
