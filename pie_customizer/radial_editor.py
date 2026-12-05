"""Modal circular button editor inside the Preferences window; never runs actions."""
import blf
import bpy
import gpu
from bpy.props import StringProperty
from . import runtime, navigation, slot_transfer
from .localization import t
from .radial_icons import ICON_SPACING, IconRenderer
from .radial_layout import RADIAL_ORDER, button_rects, fit_buttons, hit_button, is_radial, layout_bounds, next_radial_position
from .radial_menu import _text, _rounded_rectangle, _button_colors

_ACTIVE = []


def close_all():
    for operator in tuple(_ACTIVE):
        operator.cleanup()


@bpy.app.handlers.persistent
def _before_load(_unused):
    close_all()


def register_handlers():
    if _before_load not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(_before_load)


def unregister_handlers():
    close_all()
    if _before_load in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_before_load)


class PC_OT_RadialEditor(bpy.types.Operator):
    bl_idname = "pie_customizer.radial_editor"
    bl_label = "Edit Circular Menu"
    bl_description = "Arrange buttons in Preferences without running their actions"

    menu_uid: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore
    preview = False
    bl_options = {"INTERNAL"}
    navigation_path: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore

    @classmethod
    def poll(cls, context):
        return (not bpy.app.background and context.area is not None
                and context.area.type == "PREFERENCES"
                and context.region is not None and context.region.type == "WINDOW")

    def invoke(self, context, event):
        prefs = runtime.get_preferences(context)
        if not self.menu_uid and prefs is not None and prefs.pie_menus:
            index = min(max(prefs.active_menu_index, 0), len(prefs.pie_menus) - 1)
            self.menu_uid = prefs.pie_menus[index].uid
        menu = next((m for m in getattr(prefs, "pie_menus", ())
                     if m.uid == self.menu_uid), None)
        if menu is None or not is_radial(menu):
            self.report({"INFO"}, t(prefs, "radial_select"))
            return {"CANCELLED"}
        runtime.ensure_menu_shape(menu)
        labels = [menu.slots[i].label or menu.slots[i].command or t(prefs, "radial_empty")
                  for i in RADIAL_ORDER]
        self._font_size = context.preferences.ui_styles[0].widget.points
        blf.size(0, self._font_size)
        icon_spacing = [ICON_SPACING if (runtime.safe_icon(menu.slots[i].icon) != "NONE"
                        or menu.slots[i].tool_icon) else 0 for i in RADIAL_ORDER]
        widths = [min(184, max(80, blf.dimensions(0, label)[0] + 28 + spacing))
                  for label, spacing in zip(labels, icon_spacing)]
        fit = fit_buttons(context.region.width, context.region.height,
                          (context.region.width / 2, context.region.height / 2),
                          [184] * 12, context.preferences.system.ui_scale)
        if fit is None:
            self.report({"WARNING"}, t(prefs, "radial_small"))
            return {"CANCELLED"}
        close_all()
        self._center, self._scale, self._rects = fit
        self._route = navigation.route_from_json(self.navigation_path, menu.uid)
        self._back_menu = next((m for m in prefs.pie_menus if len(self._route) > 1
                               and m.uid == self._route[-2]), None)
        self._back_id = runtime.menu_id_for(self._back_menu) if self._back_menu else ""
        cx, cy = self._center
        self._back_rect = (cx - 48 * self._scale, cy - 16 * self._scale,
                           cx + 48 * self._scale, cy + 16 * self._scale)
        self._back_hover = self._back_pressed = False
        add_x = cx + 72 * self._scale if self._back_id else cx
        self._add_rect = (add_x - 16 * self._scale, cy + 19 * self._scale,
                          add_x + 16 * self._scale, cy + 51 * self._scale)
        self._add_hover = self._add_pressed = False
        self._colors = _button_colors(context)
        self._panel_color = (*context.preferences.themes[0].user_interface.wcol_menu_back.inner[:3], 1.0)
        pie_theme = context.preferences.themes[0].user_interface.wcol_pie_menu
        self._corner_radius = min(15, 10 * pie_theme.roundness) * self._scale
        self._window, self._area, self._region = context.window, context.area, context.region
        self._region_size = (context.region.width, context.region.height)
        self._title = navigation.route_label(self._route, prefs.pie_menus)
        self._hint = t(prefs, "radial_editor_hint")
        self._empty = t(prefs, "radial_empty")
        self._widths = widths
        self._refresh_items(menu)
        self._hover = None
        self._pressed = None
        self._dragging = False
        self._press_point = self._mouse = (0, 0)
        self._press_states = None
        self._last_drag_record = slot_transfer._LAST_TRANSFER if slot_transfer.can_undo_transfer(prefs) else None
        self._drag_status = ""
        # Respect Blender's mouse threshold, including Retina / UI scaling.
        self._drag_threshold = max(6, context.preferences.inputs.drag_threshold_mouse) * self._scale
        self._closed = False
        self._handle = None
        self._timer = None
        self._wm = context.window_manager
        try:
            self._shader = gpu.shader.from_builtin("UNIFORM_COLOR")
            self._panel_batch = _rounded_rectangle(self._shader,
                (0, 0, context.region.width, context.region.height), 0)
            self._control_rects = {}
            for key, dx, dy in (("edit", -44, -10), ("remove", 44, -10),
                                ("undo", -44, -47), ("done", 44, -47)):
                self._control_rects[key] = (cx + (dx - 40) * self._scale, cy + (dy - 15) * self._scale,
                                           cx + (dx + 40) * self._scale, cy + (dy + 15) * self._scale)
            self._control_borders = {key: _rounded_rectangle(self._shader, rect, 4 * self._scale)
                                     for key, rect in self._control_rects.items()}
            self._control_batches = {key: _rounded_rectangle(self._shader,
                (rect[0] + self._scale, rect[1] + self._scale,
                 rect[2] - self._scale, rect[3] - self._scale), 3 * self._scale)
                for key, rect in self._control_rects.items()}
            self._control_hover = self._control_pressed = None
            self._back_batch = _rounded_rectangle(self._shader, self._back_rect, 5 * self._scale)
            self._add_batch = _rounded_rectangle(self._shader, self._add_rect, 5 * self._scale)
            self._icon_renderer = IconRenderer()
            self._rebuild_buttons()
            self._handle = bpy.types.SpacePreferences.draw_handler_add(self.draw_ring, (), "WINDOW", "POST_PIXEL")
            self._timer = self._wm.event_timer_add(0.2, window=self._window)
            _ACTIVE.append(self)
            self._wm.modal_handler_add(self)
            self._area.tag_redraw()
        except Exception:
            self.cleanup()
            raise
        return {"RUNNING_MODAL"}

    def _refresh_items(self, menu):
        self._selected = RADIAL_ORDER.index(int(menu.active_slot_position))
        self._states = [slot_transfer.slot_state(menu.slots[i]) for i in RADIAL_ORDER]
        self._items = [dict(state, label=state["label"] or state["command"] or self._empty,
                            navigation_path=navigation.route_json(self._route))
                       for state in self._states]
        indices = tuple(i for i in range(12) if self.visible(i))
        self._rects = button_rects(self._center, self._scale, self._widths, indices)
        if hasattr(self, "_icon_renderer"):
            self._rebuild_buttons()

    def _rebuild_buttons(self):
        self._icons, self._batches, self._borders = [], [], []
        for i, (item, rect) in enumerate(zip(self._items, self._rects)):
            if not self.visible(i):
                self._icons.append(None)
                self._batches.append(None)
                self._borders.append(None)
                continue
            self._icons.append(self._icon_renderer.prepare(
                item["icon"], item["tool_icon"], rect, self._scale))
            left, bottom, right, top = rect
            self._borders.append(_rounded_rectangle(self._shader, rect, self._corner_radius))
            inset = self._scale
            self._batches.append(_rounded_rectangle(self._shader,
                (left + inset, bottom + inset, right - inset, top - inset),
                max(0, self._corner_radius - inset)))

    def _cancel_drag(self):
        self._dragging = False
        self._pressed = None
        self._press_states = None
        self._area.tag_redraw()

    def _drop(self, context, prefs, menu):
        source, target = self._pressed, self._hover
        try:
            if target is None or target == source:
                return
            # Use the states shown at mouse-down, not whatever happens to be in
            # Preferences at mouse-up. Never overwrite a concurrent edit.
            operation = "SWAP" if slot_transfer.is_assigned(self._press_states[target]) else "MOVE"
            record = slot_transfer.plan_transfer(
                prefs.pie_menus, operation, menu.uid, str(RADIAL_ORDER[source]),
                menu.uid, str(RADIAL_ORDER[target]),
                menu_identifiers=slot_transfer._menu_identifiers(prefs.pie_menus),
            )
            if (record.source_before, record.destination_before) != (
                self._press_states[source], self._press_states[target],
            ):
                raise slot_transfer.TransferError("slot_transfer_changed")
            slot_transfer.commit_transfer(prefs.pie_menus, record)
            slot_transfer._LAST_TRANSFER = self._last_drag_record = record
            slot_transfer._LAST_OWNER = slot_transfer._owner_key(prefs)
            menu.active_slot_position = str(RADIAL_ORDER[target])
            self._drag_status = t(prefs, "radial_drag_done")
            slot_transfer._redraw(context)
        except slot_transfer.TransferError as exc:
            self._drag_status = t(prefs, str(exc))
            self.report({"WARNING"}, self._drag_status)
        finally:
            self._cancel_drag()
            self._refresh_items(menu)

    def available(self, index):
        if index is None:
            return False
        item = self._items[index]
        return item["enabled"] and item["slot_type"] != "SEPARATOR" and bool(item["command"].strip())

    def visible(self, index):
        return index is not None and (self._states[index]["radial_visible"]
                                     or slot_transfer.is_assigned(self._states[index]))

    def _edit_button(self, context, index):
        from .panel_actions import schedule_popup
        uid, position = self.menu_uid, RADIAL_ORDER[index]
        prefs = runtime.get_preferences(context)
        menu = next(m for m in prefs.pie_menus if m.uid == uid)
        menu.active_slot_position = str(position)
        self.cleanup()
        with context.temp_override(window=self._window, area=self._area, region=self._region):
            schedule_popup(context, lambda ctx: bpy.ops.pie_customizer.edit_pie_button(
                "INVOKE_DEFAULT", menu_uid=uid, slot_position=position, return_to_radial_editor=True))

    def draw_ring(self):
        if self._closed or bpy.context.area != self._area or bpy.context.region != self._region:
            return
        previous_blend = gpu.state.blend_get()
        gpu.state.blend_set("ALPHA")
        try:
            self._shader.bind()
            colors = self._colors
            self._shader.uniform_float("color", self._panel_color)
            self._panel_batch.draw(self._shader)
            for i, batch in enumerate(self._batches):
                if not self.visible(i):
                    continue
                hovered = self._hover == i and (self._dragging or self.visible(i))
                pressed = i == self._selected or (hovered and self._pressed == i) or (self._dragging and self._pressed == i)
                border = "selected_outline" if pressed else "hover_outline" if hovered else "outline"
                gpu.state.blend_set("ALPHA")
                self._shader.bind()
                self._shader.uniform_float("color", colors[border])
                self._borders[i].draw(self._shader)
                background = "selected" if pressed else "hover" if hovered else "normal"
                self._shader.uniform_float("color", colors[background])
                batch.draw(self._shader)
                left, bottom, right, top = self._rects[i]
                color = (colors["disabled_text"] if not self.available(i) else
                         colors["selected_text"] if hovered else colors["text"])
                self._icon_renderer.draw(self._icons[i], color)
                spacing = ICON_SPACING if self._icons[i] is not None else 0
                _text(self._items[i]["label"], left + (8 + spacing) * self._scale,
                      (bottom + top) / 2 - self._font_size * 0.35 * self._scale,
                      self._font_size * self._scale, color,
                      right - left - (16 + spacing) * self._scale, align="LEFT")
            self._draw_controls()
            if self._dragging:
                self._draw_dragged_button()
            # Route and editing hint stay outside the action buttons.
            cx, cy = self._center
            left, bottom, right, _ = layout_bounds((*self._rects,
                (cx - 110 * self._scale, cy - 100 * self._scale,
                 cx + 110 * self._scale, cy + 60 * self._scale)))
            self._shader.bind()
            if self._back_id and not self.preview:
                self._shader.uniform_float("color", colors["hover" if self._back_hover else "normal"])
                self._back_batch.draw(self._shader)
                _text(t(runtime.get_preferences(), "navigation_back"), self._center[0],
                      self._center[1] - self._font_size * 0.35 * self._scale,
                      self._font_size * self._scale, colors["text"])
            if not self.preview and not all(self.visible(i) for i in range(12)):
                self._shader.bind()
                self._shader.uniform_float("color", colors["hover" if self._add_hover else "normal"])
                self._add_batch.draw(self._shader)
                _text("+", (self._add_rect[0] + self._add_rect[2]) / 2,
                      (self._add_rect[1] + self._add_rect[3]) / 2 - self._font_size * 0.35 * self._scale,
                      self._font_size * self._scale, colors["text"])
            _text(self._title, (left + right) / 2, bottom - 22 * self._scale,
                  self._font_size * self._scale, colors["text"], right - left)
            selected = ""
            if self._hover is not None:
                label = self._items[self._hover]["label"]
                rect = self._rects[self._hover]
                blf.size(0, self._font_size * self._scale)
                spacing = ICON_SPACING if self._icons[self._hover] is not None else 0
                if blf.dimensions(0, label)[0] > rect[2] - rect[0] - (16 + spacing) * self._scale:
                    selected = label
            if self._dragging:
                selected = t(runtime.get_preferences(), "radial_drag_hint")
            elif self._add_hover:
                selected = t(runtime.get_preferences(), "radial_add_hint")
            elif self._drag_status:
                selected = self._drag_status
            if self.preview:
                selected = self._hint
            if not selected:
                selected = self._hint
            if selected:
                _text(selected, (left + right) / 2, bottom - 43 * self._scale,
                      self._font_size * self._scale, colors["text"], right - left)
        except Exception:
            self.cleanup()
            raise
        finally:
            gpu.state.blend_set(previous_blend)

    def _draw_dragged_button(self):
        """Reuse prepared geometry and icon resources for the cursor's ghost."""
        index = self._pressed
        dx, dy = (self._mouse[i] - self._press_point[i] for i in (0, 1))
        color = self._colors["selected_text"]
        with gpu.matrix.push_pop():
            gpu.matrix.translate((dx, dy, 0))
            self._shader.bind()
            self._shader.uniform_float("color", self._colors["selected_outline"])
            self._borders[index].draw(self._shader)
            self._shader.uniform_float("color", (*self._colors["selected"][:3], 0.85))
            self._batches[index].draw(self._shader)
            self._icon_renderer.draw(self._icons[index], color)
        left, bottom, right, top = self._rects[index]
        spacing = ICON_SPACING if self._icons[index] is not None else 0
        _text(self._items[index]["label"], left + dx + (8 + spacing) * self._scale,
              (bottom + top) / 2 + dy - self._font_size * 0.35 * self._scale,
              self._font_size * self._scale, color,
              right - left - (16 + spacing) * self._scale, align="LEFT")

    def _control_enabled(self, key):
        if key in {"edit", "remove"}:
            return self.visible(self._selected)
        if key == "undo":
            return slot_transfer.can_undo_transfer(runtime.get_preferences())
        return True

    def _draw_controls(self):
        prefs = runtime.get_preferences()
        for key, batch in self._control_batches.items():
            enabled = self._control_enabled(key)
            self._shader.bind()
            self._shader.uniform_float("color", self._colors["outline"])
            self._control_borders[key].draw(self._shader)
            self._shader.uniform_float("color", self._colors[
                "hover" if enabled and self._control_hover == key else "normal"])
            batch.draw(self._shader)
            left, bottom, right, top = self._control_rects[key]
            _text(t(prefs, "radial_editor_" + key), (left + right) / 2,
                  (bottom + top) / 2 - self._font_size * 0.35 * self._scale,
                  self._font_size * self._scale,
                  self._colors["text" if enabled else "disabled_text"], right - left - 8 * self._scale)

    def _control_action(self, context, menu, key):
        if not self._control_enabled(key):
            return {"RUNNING_MODAL"}
        if key == "done":
            self.cleanup()
            return {"FINISHED"}
        if key == "edit":
            self._edit_button(context, self._selected)
            return {"FINISHED"}
        if key == "remove":
            runtime.clear_slot(menu.slots[RADIAL_ORDER[self._selected]])
            self._drag_status = ""
        elif key == "undo":
            bpy.ops.pie_customizer.undo_slot_transfer()
            self._drag_status = t(runtime.get_preferences(context), "slot_transfer_undone")
        elif key == "add":
            bpy.ops.pie_customizer.add_radial_slot(menu_uid=menu.uid)
            self._drag_status = t(runtime.get_preferences(context), "radial_editor_added")
        self._refresh_items(menu)
        slot_transfer._redraw(context)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if self._closed:
            return {"CANCELLED"}
        try:
            if (self._area.type != "PREFERENCES"
                    or not any(area == self._area for area in self._window.screen.areas)
                    or self._window.screen != context.window.screen
                    or (self._region.width, self._region.height) != self._region_size):
                self.cleanup()
                return {"CANCELLED"}
            prefs = runtime.get_preferences(context)
            menu = next((m for m in getattr(prefs, "pie_menus", ()) if m.uid == self.menu_uid), None)
            if menu is None or not is_radial(menu):
                self.cleanup()
                return {"CANCELLED"}
            if self._dragging and event.type in {"ESC", "RIGHTMOUSE"} and event.value == "PRESS":
                self._cancel_drag()
                return {"RUNNING_MODAL"}
            if event.type == "WINDOW_DEACTIVATE" or (event.type == "ESC" and event.value == "PRESS"):
                self.cleanup()
                return {"CANCELLED"}
            if (event.type == "Z" and event.value == "PRESS" and not self._dragging
                    and (getattr(event, "ctrl", False) or getattr(event, "oskey", False))):
                return self._control_action(context, menu, "undo")
            if event.type == "RIGHTMOUSE" and event.value == "PRESS":
                chosen = hit_button(self._rects,
                    (event.mouse_x - self._region.x, event.mouse_y - self._region.y), self._corner_radius)
                if self.visible(chosen):
                    self._edit_button(context, chosen)
                else:
                    self.cleanup()
                return {"FINISHED"}
            if event.type in {"MOUSEMOVE", "LEFTMOUSE"}:
                self._mouse = (event.mouse_x - self._region.x, event.mouse_y - self._region.y)
                if (self._pressed is not None and self._press_states is not None
                        and slot_transfer.is_assigned(self._press_states[self._pressed])
                        and sum((a - b) ** 2 for a, b in zip(self._mouse, self._press_point))
                        > self._drag_threshold ** 2):
                    self._dragging = True
                self._hover = hit_button(self._rects, self._mouse, self._corner_radius)
                if not self._dragging and not self.visible(self._hover):
                    self._hover = None
                x, y = self._mouse
                self._control_hover = None
                if not self._dragging:
                    for key, (left, bottom, right, top) in self._control_rects.items():
                        if left <= x <= right and bottom <= y <= top:
                            self._control_hover = key
                    left, bottom, right, top = self._add_rect
                    if (next_radial_position(menu) is not None
                            and left <= x <= right and bottom <= y <= top):
                        self._control_hover = "add"
                self._add_hover = self._control_hover == "add"
                self._area.tag_redraw()
            if event.type == "LEFTMOUSE":
                if self._dragging:
                    if event.value == "RELEASE":
                        self._drop(context, prefs, menu)
                    return {"RUNNING_MODAL"}
                if event.value == "PRESS":
                    self._control_pressed = self._control_hover
                    if self._control_hover is not None:
                        self._pressed = None
                    elif self._hover is not None:
                        self._pressed = self._selected = self._hover
                        menu.active_slot_position = str(RADIAL_ORDER[self._selected])
                        self._press_point = self._mouse
                        self._press_states = [dict(state) for state in self._states]
                        self._drag_status = ""
                elif event.value == "RELEASE":
                    key, self._control_pressed = self._control_pressed, None
                    self._pressed = None
                    self._press_states = None
                    if key is not None and key == self._control_hover:
                        return self._control_action(context, menu, key)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cleanup()
            self.report({"ERROR"}, f"Pie Customizer: {exc}")
            return {"CANCELLED"}

    def cleanup(self):
        self._closed = True
        if getattr(self, "_handle", None) is not None:
            bpy.types.SpacePreferences.draw_handler_remove(self._handle, "WINDOW")
            self._handle = None
        if getattr(self, "_timer", None) is not None:
            self._wm.event_timer_remove(self._timer)
            self._timer = None
        if hasattr(self, "_icon_renderer"):
            self._icons = []
            self._icon_renderer.clear()
        if self in _ACTIVE:
            _ACTIVE.remove(self)
        try:
            self._area.tag_redraw()
        except (AttributeError, ReferenceError):
            pass

    def cancel(self, context):
        self.cleanup()



CLASSES = (PC_OT_RadialEditor,)
