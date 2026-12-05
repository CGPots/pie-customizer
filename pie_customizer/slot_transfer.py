"""Transactional, editor-local copy, move and swap of complete pie actions."""

from __future__ import annotations

from dataclasses import dataclass

from .radial_layout import RADIAL_POSITION_ITEMS, is_radial, position_label, slot_count


SLOT_DEFAULTS = {
    "radial_visible": False,
    "name": "",
    "enabled": False,
    "label": "",
    "icon": "NONE",
    "tool_icon": "",
    "slot_type": "SEPARATOR",
    "command": "",
    "context_space_type": "",
    "operator_context": "INVOKE_DEFAULT",
}


class TransferError(ValueError):
    """An expected editor error, identified by its localization key."""


@dataclass(frozen=True)
class TransferRecord:
    source_uid: str
    source_position: str
    destination_uid: str
    destination_position: str
    source_before: dict
    destination_before: dict
    source_after: dict
    destination_after: dict


def slot_state(slot) -> dict:
    """Copy every persistent action field, including disabled and custom icons."""
    return {name: getattr(slot, name, default) for name, default in SLOT_DEFAULTS.items()}


def is_assigned(state: dict) -> bool:
    return state["slot_type"] != "SEPARATOR" and bool(state["command"].strip())


def resolve_slot(menus, uid: str, position: str):
    try:
        index = int(position)
    except (TypeError, ValueError) as exc:
        raise TransferError("slot_transfer_missing") from exc
    if index not in range(12):
        raise TransferError("slot_transfer_missing")
    matching = [menu for menu in menus if menu.uid == uid and uid]
    if len(matching) != 1 or index >= min(slot_count(matching[0]), len(matching[0].slots)):
        raise TransferError("slot_transfer_missing")
    return matching[0], matching[0].slots[index]


def plan_transfer(
    menus, operation, source_uid, source_position, destination_uid,
    destination_position, *, replace_existing=False, menu_identifiers=None,
) -> TransferRecord:
    """Validate the operation and describe both results without writing anything."""
    if operation not in {"COPY", "MOVE", "SWAP"}:
        raise TransferError("slot_transfer_invalid")
    _, source = resolve_slot(menus, source_uid, source_position)
    _, destination = resolve_slot(menus, destination_uid, destination_position)
    if source_uid == destination_uid and int(source_position) == int(destination_position):
        raise TransferError("slot_transfer_same")
    before_source, before_destination = slot_state(source), slot_state(destination)
    if not is_assigned(before_source):
        raise TransferError("slot_transfer_empty")
    if operation != "SWAP" and is_assigned(before_destination) and not replace_existing:
        raise TransferError("quick_add_replace_required")
    after_source = (
        dict(before_source) if operation == "COPY" else
        dict(SLOT_DEFAULTS) if operation == "MOVE" else dict(before_destination)
    )
    record = TransferRecord(
        source_uid, str(source_position), destination_uid, str(destination_position),
        before_source, before_destination, after_source, dict(before_source),
    )
    if menu_identifiers is not None:
        for uid, state in ((source_uid, record.source_after),
                           (destination_uid, record.destination_after)):
            if state["slot_type"] in {"MENU", "PIE"} and state["command"].strip() in menu_identifiers.get(uid, ()):
                raise TransferError("slot_transfer_self_reference")
    return record


def _write_state(slot, state):
    for name, value in state.items():
        if getattr(slot, name) != value:
            setattr(slot, name, value)


def _write_pair(source, destination, source_state, destination_state):
    before = (slot_state(source), slot_state(destination))
    try:
        _write_state(source, source_state)
        _write_state(destination, destination_state)
    except Exception as exc:
        failures = []
        for slot, state in zip((source, destination), before):
            try:
                _write_state(slot, state)
            except Exception as rollback_error:
                failures.append(rollback_error)
        if failures:
            raise TransferError("slot_transfer_rollback_failed") from exc
        raise TransferError("slot_transfer_failed") from exc


def commit_transfer(menus, record: TransferRecord):
    """Commit only while both slots still match the validated snapshots."""
    _, source = resolve_slot(menus, record.source_uid, record.source_position)
    _, destination = resolve_slot(menus, record.destination_uid, record.destination_position)
    if (slot_state(source), slot_state(destination)) != (
        record.source_before, record.destination_before,
    ):
        raise TransferError("slot_transfer_changed")
    _write_pair(source, destination, record.source_after, record.destination_after)


def record_can_undo(menus, record: TransferRecord) -> bool:
    try:
        _, source = resolve_slot(menus, record.source_uid, record.source_position)
        _, destination = resolve_slot(menus, record.destination_uid, record.destination_position)
    except TransferError:
        return False
    return (slot_state(source), slot_state(destination)) == (
        record.source_after, record.destination_after,
    )


def undo_transfer(menus, record: TransferRecord):
    """Never overwrite a subsequent edit, even if a menu was reordered or deleted."""
    if not record_can_undo(menus, record):
        raise TransferError("slot_transfer_undo_unavailable")
    _, source = resolve_slot(menus, record.source_uid, record.source_position)
    _, destination = resolve_slot(menus, record.destination_uid, record.destination_position)
    _write_pair(source, destination, record.source_before, record.destination_before)


_LAST_TRANSFER = None
_LAST_OWNER = None
_MENU_ITEMS = ()
_MENU_ENUM_VALUES = {}


def reset_transfer_history():
    global _LAST_TRANSFER, _LAST_OWNER, _MENU_ITEMS
    _LAST_TRANSFER = None
    _LAST_OWNER = None
    _MENU_ITEMS = ()
    _MENU_ENUM_VALUES.clear()


def _owner_key(prefs):
    return prefs.as_pointer() if hasattr(prefs, "as_pointer") else id(prefs)


def can_undo_transfer(prefs) -> bool:
    return bool(
        prefs is not None and _LAST_TRANSFER is not None
        and _LAST_OWNER == _owner_key(prefs)
        and record_can_undo(prefs.pie_menus, _LAST_TRANSFER)
    )


try:
    import bpy
except ModuleNotFoundError:
    bpy = None


if bpy is not None:
    from bpy.props import BoolProperty, EnumProperty, StringProperty

    from . import runtime
    from .localization import effective_language, t, tr

    _POSITION_ITEMS = {
        language: tuple((str(i), tr(language, f"editor_direction_{i}"), "", i) for i in range(8))
        for language in ("EN", "RU")
    }

    def _position_items(self, context):
        prefs = runtime.get_preferences(context)
        menu = next((m for m in getattr(prefs, "pie_menus", ())
                     if m.uid == self.destination_menu_uid), None)
        return RADIAL_POSITION_ITEMS if is_radial(menu) else _POSITION_ITEMS[effective_language(context)]

    def _destination_items(self, context):
        global _MENU_ITEMS
        prefs = runtime.get_preferences(context)
        items = []
        for menu in getattr(prefs, "pie_menus", ()):
            if not menu.uid:
                continue
            value = _MENU_ENUM_VALUES.setdefault(menu.uid, len(_MENU_ENUM_VALUES) + 1)
            items.append((menu.uid, menu.name, "", value))
        candidate = tuple(items) or (("__NONE__", t(prefs, "empty_slot"), "", 0),)
        if candidate != _MENU_ITEMS:
            _MENU_ITEMS = candidate
        return _MENU_ITEMS

    def _destination_changed(self, context):
        self.replace_existing = False

    def _destination_menu_changed(self, context):
        self.replace_existing = False
        self.destination_position = "0"

    def _menu_identifiers(menus):
        return {
            menu.uid: (runtime.menu_id_for(menu), runtime.list_menu_id_for(menu))
            for menu in menus if menu.uid
        }

    def _redraw(context):
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()

    class PC_OT_TransferSlot(bpy.types.Operator):
        bl_idname = "pie_customizer.transfer_slot"
        bl_label = "Transfer Pie Action"
        bl_description = "Copy, move or swap a complete pie action without running it"
        bl_options = {"INTERNAL"}

        operation: EnumProperty(items=(  # type: ignore
            ("COPY", "Copy", ""), ("MOVE", "Move", ""), ("SWAP", "Swap", ""),
        ), default="COPY", options={"HIDDEN", "SKIP_SAVE"})
        source_menu_uid: StringProperty(options={"HIDDEN", "SKIP_SAVE"})  # type: ignore
        source_position: StringProperty(default="0", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore
        destination_menu_uid: EnumProperty(  # type: ignore
            items=_destination_items, update=_destination_menu_changed, options={"SKIP_SAVE"},
        )
        destination_position: EnumProperty(  # type: ignore
            items=_position_items, update=_destination_changed, options={"SKIP_SAVE"},
        )
        replace_existing: BoolProperty(default=False, options={"SKIP_SAVE"})  # type: ignore

        @classmethod
        def description(cls, context, properties):
            operation = getattr(properties, "operation", "")
            key = ("slot_transfer_" + operation.lower() + "_help"
                   if operation in {"COPY", "MOVE", "SWAP"} else "slot_transfer_help")
            return t(runtime.get_preferences(context), key)

        def invoke(self, context, event):
            prefs = runtime.get_preferences(context)
            try:
                menu, source = resolve_slot(prefs.pie_menus, self.source_menu_uid, self.source_position)
                if not is_assigned(slot_state(source)):
                    raise TransferError("slot_transfer_empty")
            except (AttributeError, TransferError) as exc:
                key = str(exc) if isinstance(exc, TransferError) else "slot_transfer_missing"
                self.report({"ERROR"}, t(prefs, key))
                return {"CANCELLED"}
            self._source_at_invoke = slot_state(source)
            self.source_position = str(int(self.source_position))
            self.destination_menu_uid = menu.uid
            targets = [str(i) for i in range(min(slot_count(menu), len(menu.slots))) if str(i) != self.source_position]
            if not targets:
                self.report({"ERROR"}, t(prefs, "slot_transfer_missing"))
                return {"CANCELLED"}
            empty = [position for position in targets if not is_assigned(slot_state(menu.slots[int(position)]))]
            self.destination_position = (empty or targets)[0]
            self.replace_existing = False
            return context.window_manager.invoke_props_dialog(
                self, width=440, title=t(prefs, "slot_transfer_" + self.operation.lower()),
            )

        def draw(self, context):
            prefs = runtime.get_preferences(context)
            layout = self.layout
            layout.prop(self, "destination_menu_uid", text=t(prefs, "slot_transfer_menu"))
            layout.prop(self, "destination_position", text=t(prefs, "slot_transfer_position"))
            try:
                record = plan_transfer(
                    prefs.pie_menus, self.operation, self.source_menu_uid, self.source_position,
                    self.destination_menu_uid, self.destination_position, replace_existing=True,
                    menu_identifiers=_menu_identifiers(prefs.pie_menus),
                )
                source_menu, _ = resolve_slot(prefs.pie_menus, self.source_menu_uid, self.source_position)
                destination_menu, _ = resolve_slot(prefs.pie_menus, self.destination_menu_uid, self.destination_position)
            except (AttributeError, TransferError) as exc:
                key = str(exc) if isinstance(exc, TransferError) else "slot_transfer_missing"
                layout.label(text=t(prefs, key), icon="ERROR")
                return
            box = layout.box()
            box.label(text=t(prefs, "slot_transfer_after"))
            for menu, position, state in (
                (source_menu, self.source_position, record.source_after),
                (destination_menu, self.destination_position, record.destination_after),
            ):
                column = box.column(align=True)
                column.label(text=f"{menu.name} · {position_label(menu, position, prefs)}")
                name = state["label"] or state["command"] if is_assigned(state) else t(prefs, "empty_slot")
                kwargs = runtime.icon_draw_kwargs(state["icon"], state["tool_icon"])
                column.label(text=name, **kwargs)
                if is_assigned(state) and not state["enabled"]:
                    column.label(text=t(prefs, "slot_transfer_disabled"))
            if self.operation != "SWAP" and is_assigned(record.destination_before):
                layout.label(
                    text=t(prefs, "slot_transfer_replacing").format(
                        name=record.destination_before["label"] or record.destination_before["command"],
                    ), icon="ERROR",
                )
                layout.prop(self, "replace_existing", text=t(prefs, "slot_transfer_replace"))
            layout.label(text=t(prefs, "slot_transfer_help"), icon="INFO")

        def execute(self, context):
            global _LAST_TRANSFER, _LAST_OWNER
            prefs = runtime.get_preferences(context)
            try:
                record = plan_transfer(
                    prefs.pie_menus, self.operation, self.source_menu_uid, self.source_position,
                    self.destination_menu_uid, self.destination_position,
                    replace_existing=self.replace_existing,
                    menu_identifiers=_menu_identifiers(prefs.pie_menus),
                )
                if record.source_before != getattr(self, "_source_at_invoke", record.source_before):
                    raise TransferError("slot_transfer_changed")
                commit_transfer(prefs.pie_menus, record)
            except (AttributeError, TransferError) as exc:
                key = str(exc) if isinstance(exc, TransferError) else "slot_transfer_missing"
                self.report({"ERROR"}, t(prefs, key))
                return {"CANCELLED"}
            _LAST_TRANSFER, _LAST_OWNER = record, _owner_key(prefs)
            _redraw(context)
            self.report({"INFO"}, t(prefs, "slot_transfer_done"))
            return {"FINISHED"}

    class PC_OT_UndoSlotTransfer(bpy.types.Operator):
        bl_idname = "pie_customizer.undo_slot_transfer"
        bl_label = "Undo Last Transfer"
        bl_description = "Undo the last pie action transfer, without changing the scene"
        bl_options = {"INTERNAL"}

        @classmethod
        def description(cls, context, properties):
            return t(runtime.get_preferences(context), "slot_transfer_undo_help")

        @classmethod
        def poll(cls, context):
            return can_undo_transfer(runtime.get_preferences(context))

        def execute(self, context):
            global _LAST_TRANSFER, _LAST_OWNER
            prefs = runtime.get_preferences(context)
            if not can_undo_transfer(prefs):
                self.report({"ERROR"}, t(prefs, "slot_transfer_undo_unavailable"))
                return {"CANCELLED"}
            try:
                undo_transfer(prefs.pie_menus, _LAST_TRANSFER)
            except TransferError as exc:
                self.report({"ERROR"}, t(prefs, str(exc)))
                return {"CANCELLED"}
            _LAST_TRANSFER, _LAST_OWNER = None, None
            _redraw(context)
            self.report({"INFO"}, t(prefs, "slot_transfer_undone"))
            return {"FINISHED"}

    CLASSES = (PC_OT_TransferSlot, PC_OT_UndoSlotTransfer)
else:
    CLASSES = ()
