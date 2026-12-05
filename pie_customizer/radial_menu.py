"""Experimental 3D View ring. Explicit clicks only; no release-to-run gestures."""

from math import cos, pi, sin

import blf
import bpy
import gpu
from bpy.props import BoolProperty, StringProperty
from gpu_extras.batch import batch_for_shader

from . import runtime, navigation, slot_transfer
from .localization import t
from .radial_icons import ICON_SPACING, IconRenderer
from .radial_layout import RADIAL_ORDER, fit_buttons, hit_button, is_radial, layout_bounds, next_radial_position, radial_slot_visible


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


def _text(text, x, y, size, color, max_width=None, *, align="CENTER"):
    blf.size(0, size)
    if max_width is not None:
        original = text
        while text and blf.dimensions(0, text)[0] > max_width:
            original = original[:-1]
            text = original + "…" if original else ""
    width, _ = blf.dimensions(0, text)
    blf.position(0, x - width / 2 if align == "CENTER" else x, y, 0)
    blf.color(0, *color)
    blf.draw(0, text)


def _rounded_rectangle(shader, rectangle, radius):
    left, bottom, right, top = rectangle
    vertices = [((left + right) / 2, (bottom + top) / 2)]
    for x, y, angle in ((right - radius, top - radius, 0),
                         (left + radius, top - radius, pi / 2),
                         (left + radius, bottom + radius, pi),
                         (right - radius, bottom + radius, 3 * pi / 2)):
        for step in range(7):
            a = angle + pi / 2 * step / 6
            vertices.append((x + radius * cos(a), y + radius * sin(a)))
    count = len(vertices) - 1
    indices = [(0, i, i + 1 if i < count else 1) for i in range(1, count + 1)]
    return batch_for_shader(shader, "TRIS", {"pos": vertices}, indices=indices)


def _button_colors(context):
    # These are the native pie widget colors, not the toolbar button palette.
    # See Blender's widget_state_pie_menu_item / widget_menu_pie_itembut.
    colors = context.preferences.themes[0].user_interface.wcol_pie_menu
    outline_selected = getattr(colors, "outline_sel", colors.outline)
    return {
        "normal": tuple(colors.inner),
        "hover": tuple(colors.item),
        "selected": tuple(colors.inner_sel),
        "text": (*colors.text[:3], 1.0),
        "selected_text": (*colors.text_sel[:3], 1.0),
        "outline": tuple(colors.outline),
        "hover_outline": tuple((a + b) / 2 for a, b in zip(colors.outline, outline_selected)),
        "selected_outline": tuple(outline_selected),
        "disabled_text": (*((a + b) / 2 for a, b in zip(colors.text[:3], colors.inner[:3])), 1.0),
    }


def dispatch_action(context, action):
    """Invoke after removing the overlay, in the captured 3D View context."""
    if action["slot_type"] == "PIE":
        return bpy.ops.pie_customizer.open_pie("INVOKE_DEFAULT", menu_id=action["command"],
                                              navigation_path=action.get("navigation_path", ""))
    if action["slot_type"] == "MENU":
        prefs = runtime.get_preferences(context)
        nested = runtime.menu_config_for_id(prefs, action["command"])
        if nested is not None:
            if not nested.enabled or not runtime.menu_matches_context(nested, context):
                return {"CANCELLED"}
            return bpy.ops.wm.call_menu("INVOKE_DEFAULT", name=runtime.list_menu_id_for(nested))
        return bpy.ops.wm.call_menu("INVOKE_DEFAULT", name=action["command"])
    if action["slot_type"] == "PANEL":
        return bpy.ops.pie_customizer.open_panel("INVOKE_DEFAULT", panel_id=action["command"])
    if action["slot_type"] == "OPERATOR":
        return runtime.run_operator_command(action["command"], action["operator_context"])
    # Use the existing wrapper to preserve property undo and error reporting.
    return bpy.ops.pie_customizer.run_action(
        "EXEC_DEFAULT", action_type=action["slot_type"], command=action["command"],
        operator_context=action["operator_context"],
        context_space_type=action["context_space_type"],
    )


class PC_OT_RadialMenu(bpy.types.Operator):
    bl_idname = "pie_customizer.radial_menu"
    bl_label = "Pie Customizer: Open 12 Button Menu"
    bl_description = "Open the active twelve-button menu in 3D View; click to select"

    menu_uid: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore
    preview: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})  # type: ignore
    navigation_path: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})  # type: ignore

    @classmethod
    def poll(cls, context):
        return (not bpy.app.background and context.area is not None
                and context.area.type == "VIEW_3D"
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
        if not self.preview and (not menu.enabled or not runtime.menu_matches_context(menu, context)):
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
                          (event.mouse_x - context.region.x, event.mouse_y - context.region.y),
                          widths, context.preferences.system.ui_scale,
                          indices=[i for i, pos in enumerate(RADIAL_ORDER)
                                   if radial_slot_visible(menu.slots[pos])])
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
        self._colors = _button_colors(context)
        pie_theme = context.preferences.themes[0].user_interface.wcol_pie_menu
        self._corner_radius = min(15, 10 * pie_theme.roundness) * self._scale
        self._window, self._area, self._region = context.window, context.area, context.region
        self._region_size = (context.region.width, context.region.height)
        self._title = navigation.route_label(self._route, prefs.pie_menus)
        self._hint = t(prefs, "radial_preview" if self.preview else "radial_hint")
        self._empty = t(prefs, "radial_empty")
        self._items = [dict(
            label=menu.slots[i].label or menu.slots[i].command or self._empty,
            enabled=menu.slots[i].enabled, slot_type=menu.slots[i].slot_type,
            command=menu.slots[i].command, operator_context=menu.slots[i].operator_context,
            context_space_type=menu.slots[i].context_space_type,
            icon=menu.slots[i].icon, tool_icon=menu.slots[i].tool_icon,
            navigation_path=navigation.route_json(self._route),
        ) for i in RADIAL_ORDER]
        self._visible = [radial_slot_visible(menu.slots[i]) for i in RADIAL_ORDER]
        self._hover = None
        self._pressed = None
        self._closed = False
        self._handle = None
        self._timer = None
        self._wm = context.window_manager
        try:
            self._shader = gpu.shader.from_builtin("UNIFORM_COLOR")
            self._back_batch = _rounded_rectangle(self._shader, self._back_rect, 5 * self._scale)
            self._icon_renderer = IconRenderer()
            self._icons = [self._icon_renderer.prepare(item["icon"], item["tool_icon"], rect, self._scale)
                           for item, rect in zip(self._items, self._rects)]
            self._batches, self._borders = [], []
            for left, bottom, right, top in self._rects:
                self._borders.append(_rounded_rectangle(self._shader,
                    (left, bottom, right, top), self._corner_radius))
                inset = self._scale
                self._batches.append(_rounded_rectangle(self._shader,
                    (left + inset, bottom + inset, right - inset, top - inset),
                    max(0, self._corner_radius - inset)))
            self._handle = bpy.types.SpaceView3D.draw_handler_add(self.draw_ring, (), "WINDOW", "POST_PIXEL")
            self._timer = self._wm.event_timer_add(0.2, window=self._window)
            _ACTIVE.append(self)
            self._wm.modal_handler_add(self)
            self._area.tag_redraw()
        except Exception:
            self.cleanup()
            raise
        return {"RUNNING_MODAL"}

    def available(self, index):
        if index is None:
            return False
        item = self._items[index]
        return item["enabled"] and item["slot_type"] != "SEPARATOR" and bool(item["command"].strip())

    def draw_ring(self):
        if self._closed or bpy.context.area != self._area or bpy.context.region != self._region:
            return
        previous_blend = gpu.state.blend_get()
        gpu.state.blend_set("ALPHA")
        try:
            self._shader.bind()
            colors = self._colors
            for i, batch in enumerate(self._batches):
                if not self._visible[i]:
                    continue
                hovered = self._hover == i and self.available(i)
                pressed = hovered and self._pressed == i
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
            # Route and editing hint stay outside the action buttons.
            cx, cy = self._center
            left, bottom, right, _ = layout_bounds((*self._rects,
                (cx - 110 * self._scale, cy - 100 * self._scale,
                 cx + 110 * self._scale, cy + 60 * self._scale)))
            if self._back_id and not self.preview:
                self._shader.uniform_float("color", colors["hover" if self._back_hover else "normal"])
                self._back_batch.draw(self._shader)
                _text(t(runtime.get_preferences(), "navigation_back"), self._center[0],
                      self._center[1] - self._font_size * 0.35 * self._scale,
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
            if self.preview:
                selected = self._hint
            if not selected:
                selected = t(runtime.get_preferences(), "direct_ring_hint")
            if selected:
                _text(selected, (left + right) / 2, bottom - 43 * self._scale,
                      self._font_size * self._scale, colors["text"], right - left)
        except Exception:
            self.cleanup()
            raise
        finally:
            gpu.state.blend_set(previous_blend)

    def modal(self, context, event):
        if self._closed:
            return {"CANCELLED"}
        try:
            if (self._area.type != "VIEW_3D"
                    or not any(area == self._area for area in self._window.screen.areas)
                    or self._window.screen != context.window.screen
                    or (self._region.width, self._region.height) != self._region_size):
                self.cleanup()
                return {"CANCELLED"}
            prefs = runtime.get_preferences(context)
            menu = next((m for m in getattr(prefs, "pie_menus", ()) if m.uid == self.menu_uid), None)
            if menu is None or not is_radial(menu) or (
                not self.preview and (not menu.enabled or not runtime.menu_matches_context(menu, context))
            ):
                self.cleanup()
                return {"CANCELLED"}
            if event.type == "RIGHTMOUSE" and event.value == "PRESS" and not self.preview:
                chosen = hit_button(self._rects,
                    (event.mouse_x - self._region.x, event.mouse_y - self._region.y), self._corner_radius)
                self.cleanup()
                if chosen is not None and self._visible[chosen]:
                    from .panel_actions import schedule_popup
                    uid, position = self.menu_uid, RADIAL_ORDER[chosen]
                    with context.temp_override(window=self._window, area=self._area, region=self._region):
                        schedule_popup(context, lambda ctx: bpy.ops.pie_customizer.edit_pie_button(
                            "INVOKE_DEFAULT", menu_uid=uid, slot_position=position))
                return {"CANCELLED"}
            if event.type in {"ESC", "RIGHTMOUSE", "WINDOW_DEACTIVATE"}:
                self.cleanup()
                return {"CANCELLED"}
            if event.type in {"MOUSEMOVE", "LEFTMOUSE"}:
                self._hover = hit_button(self._rects,
                    (event.mouse_x - self._region.x, event.mouse_y - self._region.y),
                    self._corner_radius)
                if self._hover is not None and not self._visible[self._hover]:
                    self._hover = None
                x, y = event.mouse_x - self._region.x, event.mouse_y - self._region.y
                left, bottom, right, top = self._back_rect
                self._back_hover = bool(self._back_id) and not self.preview and left <= x <= right and bottom <= y <= top
                self._area.tag_redraw()
            if event.type == "LEFTMOUSE":
                if self._back_hover:
                    if event.value == "PRESS":
                        self._back_pressed = True
                    elif event.value == "RELEASE" and self._back_pressed:
                        self.cleanup()
                        with context.temp_override(window=self._window, area=self._area, region=self._region):
                            runtime.schedule_pie_menu(self._back_id, context, navigation.route_json(self._route))
                        return {"FINISHED"}
                    return {"RUNNING_MODAL"}
                self._back_pressed = False
                if self._hover is None:
                    self.cleanup()
                    return {"CANCELLED"}
                if event.value == "PRESS":
                    self._pressed = self._hover
                elif event.value == "RELEASE":
                    chosen, self._pressed = self._pressed, None
                    if chosen == self._hover and self.available(chosen):
                        action = self._items[chosen]
                        self.cleanup()
                        if not self.preview:
                            with context.temp_override(window=self._window, area=self._area, region=self._region):
                                dispatch_action(context, action)
                        return {"FINISHED"}
            # Consume events while open so clicks and hotkeys cannot edit the scene.
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cleanup()
            self.report({"ERROR"}, f"Pie Customizer: {exc}")
            return {"CANCELLED"}

    def cleanup(self):
        self._closed = True
        if getattr(self, "_handle", None) is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, "WINDOW")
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


class PC_OT_AddRadialSlot(bpy.types.Operator):
    bl_idname = "pie_customizer.add_radial_slot"
    bl_label = "Add Pie Button"
    bl_description = "Add an empty button to the experimental ring, up to twelve"
    bl_options = {"INTERNAL"}
    menu_uid: StringProperty(options={"HIDDEN", "SKIP_SAVE"})  # type: ignore

    @classmethod
    def description(cls, context, properties):
        return t(runtime.get_preferences(context), "radial_add_hint")

    def execute(self, context):
        prefs = runtime.get_preferences(context)
        menu = next((m for m in getattr(prefs, "pie_menus", ()) if m.uid == self.menu_uid), None)
        if menu is None or not is_radial(menu):
            return {"CANCELLED"}
        runtime.ensure_menu_shape(menu)
        position = next_radial_position(menu)
        if position is None:
            return {"CANCELLED"}
        menu.slots[position].radial_visible = True
        menu.active_slot_position = str(position)
        slot_transfer._redraw(context)
        return {"FINISHED"}


class PC_OT_RadialDemo(bpy.types.Operator):
    bl_idname = "pie_customizer.radial_demo"
    bl_label = "Pie Customizer: 12 Button Demo"
    bl_description = "Create or reopen an editable twelve-button demo in 3D View"

    @classmethod
    def poll(cls, context):
        return PC_OT_RadialMenu.poll(context)

    def invoke(self, context, event):
        prefs = runtime.get_preferences(context)
        if prefs is None:
            return {"CANCELLED"}
        uid = "experimental-twelve-demo"
        menu = next((m for m in prefs.pie_menus if m.uid == uid), None)
        actions = (
            ("Top", "OPERATOR", "view3d.view_axis(type='TOP')"),
            ("Front", "OPERATOR", "view3d.view_axis(type='FRONT')"),
            ("Right", "OPERATOR", "view3d.view_axis(type='RIGHT')"),
            ("Back", "OPERATOR", "view3d.view_axis(type='BACK')"),
            ("Bottom", "OPERATOR", "view3d.view_axis(type='BOTTOM')"),
            ("Left", "OPERATOR", "view3d.view_axis(type='LEFT')"),
            ("Perspective", "OPERATOR", "view3d.view_persportho()"),
            ("Frame All", "OPERATOR", "view3d.view_all(center=False)"),
            ("Wireframe", "PROPERTY", "context.space_data.shading.type = 'WIREFRAME'"),
            ("Solid", "PROPERTY", "context.space_data.shading.type = 'SOLID'"),
            ("Overlays", "PROPERTY", "context.space_data.overlay.show_overlays"),
            ("Camera", "OPERATOR", "view3d.view_camera()"),
        )
        if menu is None:
            menu = prefs.pie_menus.add()
            menu.uid, menu.name = uid, t(prefs, "radial_demo")
            menu.display_mode = "RADIAL_12"
            runtime.initialize_empty_menu(menu)
            for position, (label, kind, command) in zip(RADIAL_ORDER, actions):
                runtime.assign_slot_action(menu.slots[position], label=label, icon="NONE",
                                           slot_type=kind, command=command)
                menu.slots[position].context_space_type = "VIEW_3D"
            runtime.rebuild_dynamic_menus(context)
        if not menu.get("radial_demo_icons", False):
            demo_icons = ("AXIS_TOP", "AXIS_FRONT", "AXIS_SIDE", "AXIS_FRONT", "AXIS_TOP",
                          "AXIS_SIDE", "VIEW_PERSPECTIVE", "VIEWZOOM", "SHADING_WIRE",
                          "SHADING_SOLID", "OVERLAY", "VIEW_CAMERA")
            for position, icon, action in zip(RADIAL_ORDER, demo_icons, actions):
                slot = menu.slots[position]
                if (slot.icon == "NONE" and not slot.tool_icon
                        and slot.command == action[2] and slot.slot_type == action[1]):
                    slot.icon = runtime.safe_icon(icon)
            menu["radial_demo_icons"] = True
        menu.display_mode = "RADIAL_12"
        prefs.active_menu_index = next(i for i, m in enumerate(prefs.pie_menus) if m.uid == uid)
        result = bpy.ops.pie_customizer.radial_menu("INVOKE_DEFAULT", menu_uid=uid)
        return {"FINISHED"} if "RUNNING_MODAL" in result else result


CLASSES = (PC_OT_RadialMenu, PC_OT_AddRadialSlot, PC_OT_RadialDemo)
