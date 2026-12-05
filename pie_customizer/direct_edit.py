"""Transactional button editing from an inert pie, plus routed native popups."""
import bpy
from types import SimpleNamespace
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import runtime, navigation
from .action_parser import parse_operator_command, parse_property_command
from .availability import mode_label
from .localization import t
from .model import _slot_type_items, OPERATOR_CONTEXT_ITEMS
from .panel_actions import schedule_popup
from .radial_layout import is_radial, slot_count, RADIAL_ORDER, position_label
from .slot_transfer import slot_state, _write_state
from .discovery import filter_actions

_MENU_ITEMS = {}
_ICON_ITEMS = None
_COMMAND_DRAFTS = {}


def reset_command_drafts():
    _COMMAND_DRAFTS.clear()


def command_draft(self):
    # RNA callbacks receive OperatorProperties, not the Python Operator instance.
    return _COMMAND_DRAFTS.get(self.as_pointer())


def command_candidates(self, context, edit_text):
    """Search the shared catalog without touching Preferences or the saved slot."""
    draft = command_draft(self)
    if draft is None:
        return ()
    matches = filter_actions(draft.actions, edit_text, rank_matches=True,
                             context_mode=draft.mode, fuzzy_fallback=True)
    return tuple((command_choice(action), action.description) for action in matches[:40])


def command_choice(action):
    # Commands distinguish identically named operators and configured variants.
    label = action.label
    if action.kind == 'BRUSH_TOOL':
        # Blender 4.2 reuses tool IDs across brush modes.
        brush_modes = {
            'sculpt_tool': 'SCULPT', 'curves_sculpt_tool': 'SCULPT_CURVES',
            'image_tool': 'PAINT_TEXTURE', 'vertex_tool': 'PAINT_VERTEX',
            'weight_tool': 'PAINT_WEIGHT', 'gpencil_tool': 'GP_DRAW',
            'gpencil_vertex_tool': 'GP_VERTEX', 'gpencil_sculpt_tool': 'GP_SCULPT',
            'gpencil_weight_tool': 'GP_WEIGHT',
        }
        enum_property = action.item_id.split(':')[1]
        mode = mode_label(brush_modes.get(enum_property, enum_property), 'EN')
        label = f'{label} ({mode})'
    return f'{label}  ·  {action.command}'


def select_command(self, context):
    draft = command_draft(self)
    action = draft.choices.get(self.command_search) if draft is not None else None
    if action is None:
        return
    self.label, self.icon = action.label, runtime.safe_icon(action.icon)
    self.slot_type, self.command = action.slot_type, action.command
    self.operator_context = action.operator_context
    self.enabled = True
    self.custom_target = True
    draft.catalog_command = action.command


def menu_items(self, context):
    prefs = runtime.get_preferences(context)
    signature = tuple((m.uid, m.name) for m in getattr(prefs, 'pie_menus', ()))
    if signature not in _MENU_ITEMS:
        _MENU_ITEMS[signature] = tuple((uid, name or uid, '', i) for i, (uid, name) in enumerate(signature))
    return _MENU_ITEMS[signature]


def icon_items(self, context):
    global _ICON_ITEMS
    if _ICON_ITEMS is None:
        _ICON_ITEMS = tuple((name, name.replace('_', ' ').title(), name, name, i)
                            for i, name in enumerate(runtime.builtin_icon_names()))
    return _ICON_ITEMS


def resolve(menu_uid, position=None):
    prefs = runtime.get_preferences()
    menu = next((m for m in getattr(prefs, 'pie_menus', ()) if m.uid == menu_uid), None)
    if position is None:
        return menu
    slot = menu.slots[position] if menu is not None and 0 <= position < min(slot_count(menu), len(menu.slots)) else None
    return menu, slot


class PC_OT_ShowNavigatedPie(bpy.types.Operator):
    bl_idname = 'pie_customizer.show_navigated_pie'
    bl_label = 'Open Pie Menu'
    bl_options = {'INTERNAL'}
    menu_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})  # type: ignore
    navigation_path: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})  # type: ignore

    def invoke(self, context, event):
        menu = resolve(self.menu_uid)
        if menu is None or runtime.pie_menu_error(runtime.menu_id_for(menu), context):
            return {'CANCELLED'}
        route = navigation.enter_route(navigation.read_route(self.navigation_path), menu.uid)
        if is_radial(menu):
            bpy.ops.pie_customizer.radial_menu('INVOKE_DEFAULT', menu_uid=menu.uid,
                                              navigation_path=navigation.route_json(route))
        else:
            context.window_manager.popup_menu_pie(event,
                lambda popup, ctx: runtime.draw_navigated_pie(popup.layout, menu, ctx, route),
                title=navigation.route_label(route, runtime.get_preferences(context).pie_menus))
        return {'FINISHED'}


class PC_OT_EditPieMenu(bpy.types.Operator):
    bl_idname = 'pie_customizer.edit_pie_menu'
    bl_label = 'Edit Pie Menu'
    bl_description = 'Choose a pie menu, then click a button to edit without running its action'
    bl_property = 'menu_uid'
    menu_uid: EnumProperty(name='Menu', items=menu_items)  # type: ignore

    @classmethod
    def poll(cls, context):
        prefs = runtime.get_preferences(context)
        return context.area is not None and bool(getattr(prefs, 'pie_menus', ()))

    def invoke(self, context, _event):
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        uid = self.menu_uid
        if resolve(uid) is None:
            return {'CANCELLED'}
        schedule_popup(context, lambda ctx: bpy.ops.pie_customizer.show_edit_pie('INVOKE_DEFAULT', menu_uid=uid))
        return {'FINISHED'}


class PC_OT_ShowEditPie(bpy.types.Operator):
    bl_idname = 'pie_customizer.show_edit_pie'
    bl_label = 'Edit Pie Menu'
    bl_options = {'INTERNAL'}
    menu_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})  # type: ignore

    def invoke(self, context, event):
        menu = resolve(self.menu_uid)
        if menu is None:
            return {'CANCELLED'}
        prefs = runtime.get_preferences(context)
        def draw(popup, ctx):
            # Native pies have eight directions. The twelve-slot editor uses a
            # compact grid; every item invokes only the editor, never its action.
            layout = popup.layout
            grid = layout.grid_flow(columns=3) if is_radial(menu) else layout.menu_pie()
            order = RADIAL_ORDER if is_radial(menu) else range(8)
            for index in order:
                slot = menu.slots[index]
                row = grid.row() if is_radial(menu) else grid
                row.operator_context = 'INVOKE_DEFAULT'
                op = row.operator('pie_customizer.edit_pie_button',
                    text=slot.label or t(prefs, 'empty_slot'),
                    **runtime.icon_draw_kwargs(slot.icon, slot.tool_icon))
                op.menu_uid, op.slot_position = menu.uid, index
        if is_radial(menu):
            context.window_manager.popup_menu(draw, title=t(prefs, 'direct_edit_title') + ': ' + menu.name)
        else:
            context.window_manager.popup_menu_pie(event, draw, title=t(prefs, 'direct_edit_title') + ': ' + menu.name)
        return {'FINISHED'}


class PC_OT_EditPieButton(bpy.types.Operator):
    bl_idname = 'pie_customizer.edit_pie_button'
    bl_label = 'Edit Pie Button'
    bl_description = 'Edit this button without executing its action; Cancel keeps the original settings'
    menu_uid: StringProperty(options={'HIDDEN'})  # type: ignore
    slot_position: IntProperty(default=0, min=0, max=11, options={'HIDDEN'})  # type: ignore
    label: StringProperty(name='Label')  # type: ignore
    enabled: BoolProperty(name='Enabled', default=True)  # type: ignore
    icon: EnumProperty(name='Icon', items=icon_items)  # type: ignore
    slot_type: EnumProperty(name='Type', items=_slot_type_items)  # type: ignore
    command: StringProperty(name='Command')  # type: ignore
    operator_context: EnumProperty(name='Run Mode', items=OPERATOR_CONTEXT_ITEMS, default='INVOKE_DEFAULT')  # type: ignore
    target_menu: EnumProperty(name='Menu', items=menu_items)  # type: ignore
    custom_target: BoolProperty(default=False)  # type: ignore
    command_search: StringProperty(name='Find Command', search=command_candidates,
        description='Search by name or operator ID; selecting a result only changes this draft',
        search_options={'SUGGESTION'}, update=select_command,
        options={'SKIP_SAVE'})  # type: ignore

    def invoke(self, context, _event):
        menu, slot = resolve(self.menu_uid, self.slot_position)
        if slot is None:
            return {'CANCELLED'}
        self._before = slot_state(slot)
        from .preferences import _searchable_browser_actions
        actions = _searchable_browser_actions(runtime.get_preferences(context))
        self._command_draft_key = self.properties.as_pointer()
        _COMMAND_DRAFTS[self._command_draft_key] = SimpleNamespace(
            actions=actions, choices={command_choice(a): a for a in actions},
            mode=context.mode, catalog_command=None)
        self.command_search = ''
        self.label = slot.label
        self.enabled = slot.enabled or slot.slot_type == 'SEPARATOR'
        self.icon = runtime.safe_icon(slot.icon)
        self._initial_icon = self.icon
        self.slot_type, self.command = slot.slot_type, slot.command
        self.operator_context = slot.operator_context
        target = runtime.menu_config_for_id(runtime.get_preferences(context), slot.command.strip())
        self.custom_target = slot.slot_type in {'MENU', 'PIE'} and bool(slot.command) and target is None
        alternative = next((m for m in runtime.get_preferences(context).pie_menus if m.uid != menu.uid), menu)
        self.target_menu = target.uid if target is not None else alternative.uid
        try:
            return context.window_manager.invoke_props_dialog(self, width=440)
        except Exception:
            self.cancel(context)
            raise

    def cancel(self, context):
        _COMMAND_DRAFTS.pop(getattr(self, '_command_draft_key', None), None)

    def draw(self, context):
        prefs = runtime.get_preferences(context)
        menu, slot = resolve(self.menu_uid, self.slot_position)
        if slot is None:
            self.layout.label(text=t(prefs, 'direct_edit_missing'), icon='ERROR')
            return
        layout = self.layout
        def field_row(label):
            # Share one label column, including rows containing two controls.
            row = layout.split(factor=0.25, align=True)
            row.label(text=label + ':')
            return row.row()

        layout.label(text=menu.name + ' · ' + position_label(menu, self.slot_position, prefs), icon='MENU_PANEL')
        field_row(t(prefs, 'direct_find_command')).prop(self, 'command_search', text='', icon='VIEWZOOM')
        field_row(t(prefs, 'label')).prop(self, 'label', text='')
        controls = field_row(t(prefs, 'icon'))
        controls.prop(self, 'icon', text='')
        controls.prop(self, 'enabled', text=t(prefs, 'editor_enabled'))
        field_row(t(prefs, 'slot_type')).prop(self, 'slot_type', text='')
        if self.slot_type in {'MENU', 'PIE'}:
            layout.prop(self, 'custom_target', text=t(prefs, 'direct_custom_id'))
            field_row(t(prefs, 'command') if self.custom_target else t(prefs, 'menus_title')).prop(
                self, 'command' if self.custom_target else 'target_menu', text='')
        elif self.slot_type != 'SEPARATOR':
            field_row(t(prefs, 'command')).prop(self, 'command', text='')
        if self.slot_type == 'OPERATOR':
            field_row(t(prefs, 'run_mode')).prop(self, 'operator_context', text='')
        layout.label(text=t(prefs, 'direct_edit_hint'), icon='INFO')

    def execute(self, context):
        try:
            return self.apply_changes(context)
        finally:
            self.cancel(context)

    def apply_changes(self, context):
        prefs = runtime.get_preferences(context)
        menu, slot = resolve(self.menu_uid, self.slot_position)
        if slot is None:
            self.report({'WARNING'}, t(prefs, 'direct_edit_missing'))
            return {'CANCELLED'}
        before = slot_state(slot)
        if hasattr(self, '_before') and before != self._before:
            self.report({'WARNING'}, t(prefs, 'direct_edit_changed'))
            return {'CANCELLED'}
        command = self.command.strip()
        try:
            if self.slot_type in {'MENU', 'PIE'} and not self.custom_target:
                target = resolve(self.target_menu)
                if target is None:
                    raise ValueError(t(prefs, 'pie_missing'))
                command = runtime.menu_id_for(target)
            if self.slot_type == 'OPERATOR':
                parsed = parse_operator_command(command)
                module, name = parsed.operator_id.split('.')
                getattr(getattr(bpy.ops, module), name).get_rna_type()
            elif self.slot_type == 'PROPERTY':
                parse_property_command(command)
            elif self.slot_type != 'SEPARATOR' and not command:
                raise ValueError(t(prefs, 'direct_edit_command'))
        except (ValueError, AttributeError, RuntimeError, KeyError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        try:
            if self.slot_type == 'SEPARATOR':
                runtime.clear_slot(slot)
            else:
                draft = _COMMAND_DRAFTS.get(getattr(self, '_command_draft_key', None))
                icon_changed = (self.icon != getattr(self, '_initial_icon', runtime.safe_icon(before['icon']))
                    or (draft is not None and command == draft.catalog_command))
                slot.label, slot.enabled = self.label, self.enabled
                slot.slot_type, slot.command = self.slot_type, command
                slot.icon = self.icon if icon_changed else before['icon']
                slot.tool_icon = '' if icon_changed else before['tool_icon']
                slot.operator_context = self.operator_context
                if self.slot_type != before['slot_type'] or command != before['command']:
                    slot.context_space_type = (context.area.type if self.slot_type == 'PROPERTY'
                        and parse_property_command(command).path.startswith('context.space_data.')
                        and context.area else '')
            errors = runtime.rebuild_dynamic_menus(context)
            if errors:
                raise RuntimeError('; '.join(errors))
        except Exception as exc:
            _write_state(slot, before)
            runtime.rebuild_dynamic_menus(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, t(prefs, 'direct_edit_saved'))
        return {'FINISHED'}


def draw_edit_entry(layout, context):
    if PC_OT_EditPieMenu.poll(context):
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator('pie_customizer.edit_pie_menu', text=t(runtime.get_preferences(context), 'direct_edit_title'), icon='GREASEPENCIL')


CLASSES = (PC_OT_ShowNavigatedPie, PC_OT_EditPieMenu, PC_OT_ShowEditPie, PC_OT_EditPieButton)
