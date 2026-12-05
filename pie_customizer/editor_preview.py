"""Draft pie previews that never dispatch the configured actions.

The popup is built from a value snapshot rather than a registered runtime menu.
Its only clickable operator is a no-op, including for property and submenu slots.
"""

from __future__ import annotations

from dataclasses import dataclass

import bpy
from bpy.props import StringProperty

from . import runtime
from .radial_layout import RADIAL_ORDER, is_radial, slot_count
from .localization import t


@dataclass(frozen=True)
class PreviewSlot:
    """Presentation-only values; no executable command is retained."""

    label: str
    icon: str
    tool_icon: str
    assigned: bool
    enabled: bool


def snapshot_preview_slots(menu_config) -> tuple[PreviewSlot, ...]:
    """Capture visible positions without normalizing or modifying a menu."""

    slots = tuple(getattr(menu_config, "slots", ()))[:slot_count(menu_config)]
    snapshot = []
    for position in range(slot_count(menu_config)):
        slot = slots[position] if position < len(slots) else None
        command = getattr(slot, "command", "")
        snapshot.append(PreviewSlot(
            label=getattr(slot, "label", "") or command,
            icon=getattr(slot, "icon", "NONE"),
            tool_icon=getattr(slot, "tool_icon", ""),
            assigned=(
                getattr(slot, "slot_type", "SEPARATOR") != "SEPARATOR"
                and bool(command.strip())
            ),
            enabled=bool(getattr(slot, "enabled", False)),
        ))
    return tuple(snapshot)


def draw_preview_slots(pie, slots: tuple[PreviewSlot, ...], prefs) -> None:
    """Keep Blender's direction order while drawing only inert preview buttons."""

    pie.operator_context = "EXEC_DEFAULT"
    for slot in slots:
        if not slot.assigned:
            pie.separator()
            continue
        row = pie.row(align=True)
        row.enabled = slot.enabled
        operator = row.operator(
            "pie_customizer.preview_item",
            text=slot.label or t(prefs, "label"),
            **runtime.icon_draw_kwargs(slot.icon, slot.tool_icon),
        )
        operator.tooltip = t(prefs, "editor_preview_hint")
        if not slot.enabled:
            operator.tooltip += "\n" + t(prefs, "editor_preview_disabled")


class PC_OT_PreviewItem(bpy.types.Operator):
    bl_idname = "pie_customizer.preview_item"
    bl_label = "Preview Action (No Execution)"
    bl_description = "Preview only — commands are not executed."
    bl_options = {"INTERNAL"}

    tooltip: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore

    @classmethod
    def description(cls, context, properties):
        return properties.tooltip or t(
            runtime.get_preferences(context), "editor_preview_hint"
        )

    def execute(self, context):
        self.report(
            {"INFO"}, t(runtime.get_preferences(context), "editor_preview_hint")
        )
        return {"FINISHED"}


class PC_OT_PreviewMenu(bpy.types.Operator):
    bl_idname = "pie_customizer.preview_menu"
    bl_label = "Preview Menu"
    bl_description = "Preview only — commands are not executed."
    bl_options = {"INTERNAL"}

    menu_uid: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore

    @classmethod
    def description(cls, context, properties):
        return t(runtime.get_preferences(context), "editor_preview_hint")

    def invoke(self, context, event):
        prefs = runtime.get_preferences(context)
        menu = next(
            (item for item in prefs.pie_menus if item.uid == self.menu_uid),
            None,
        ) if prefs is not None else None
        if menu is None:
            self.report({"WARNING"}, t(prefs, "no_active_menu"))
            return {"CANCELLED"}
        if bpy.app.background or context.window is None or event is None:
            self.report({"INFO"}, t(prefs, "editor_preview_window_required"))
            return {"CANCELLED"}

        if is_radial(menu):
            if context.area.type == "VIEW_3D":
                result = bpy.ops.pie_customizer.radial_menu(
                    "INVOKE_DEFAULT", menu_uid=menu.uid, preview=True)
                return {"FINISHED"} if "RUNNING_MODAL" in result else result
            # Preferences can be a separate window: use an inert full list there.
            slots = snapshot_preview_slots(menu)
            def draw_list(popup, _context):
                draw_preview_slots(popup.layout.column(), tuple(slots[i] for i in RADIAL_ORDER), prefs)
            context.window_manager.popup_menu(draw_list, title=menu.name, icon="HIDE_OFF")
            return {"FINISHED"}
        slots = snapshot_preview_slots(menu)
        if not any(slot.assigned for slot in slots):
            self.report({"INFO"}, t(prefs, "nested_menu_no_actions"))
            return {"CANCELLED"}
        title = t(prefs, "editor_preview_title").format(menu=menu.name)

        def draw(popup, _context):
            draw_preview_slots(popup.layout.menu_pie(), slots, prefs)

        context.window_manager.popup_menu_pie(
            event, draw, title=title, icon="HIDE_OFF"
        )
        self.report({"INFO"}, t(prefs, "editor_preview_hint"))
        return {"FINISHED"}

    def execute(self, context):
        # A real event is required to position a native pie. Do not silently run
        # the normal menu when invoked programmatically without a UI event.
        self.report(
            {"INFO"},
            t(runtime.get_preferences(context), "editor_preview_window_required"),
        )
        return {"CANCELLED"}


CLASSES = (PC_OT_PreviewItem, PC_OT_PreviewMenu)
