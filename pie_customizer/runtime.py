"""Dynamic pie menu and keymap registration."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Iterable

import bpy

from .availability import menu_matches_context
from .action_parser import (
    parse_operator_command,
    parse_property_command,
    validate_property_path,
)
from .localization import t
from .editor_state import MenuApplicationState
from .radial_layout import is_radial, slot_count
from .model import KEYMAP_CONTEXT_GROUPS, KEYMAP_CONTEXTS
from .preset import normalize_preset_items
from .quick_add_data import SUPPORTED_RNA_PROPERTY_TYPES
from .shortcuts import is_unsafe_plain_shortcut, normalize_key_event


ADDON_ID = __package__ or "pie_customizer"
_dynamic_menu_classes: list[type[bpy.types.Menu]] = []
_dynamic_keymaps: list[tuple[bpy.types.KeyMap, bpy.types.KeyMapItem]] = []
_builtin_icon_names: set[str] | None = None
_menu_application_state = MenuApplicationState()
LOGGER = logging.getLogger(__name__)

_TOOL_ICON_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,160}$")
_PROPERTY_COMPONENT_RE = re.compile(
    r"^(?P<name>[A-Za-z_]\w*)(?:\[(?P<index>0)\])?$"
)
_SCULPT_MIRROR_PROPERTY_RE = re.compile(
    r"^context\.(?:"
    r"object\.(?:use_mesh_mirror|data\.use_mirror)_[xyz]"
    r"|(?:scene\.)?tool_settings\.sculpt\.use_symmetry_[xyz]"
    r")$"
)
_TOOL_FALLBACK_ICON = "TOOL_SETTINGS"

_LEGACY_PROPERTY_PATHS = {
    "context.scene.tool_settings.sculpt.use_symmetry_x": (
        "context.object.data.use_mirror_x"
    ),
}

_SCULPT_SYMMETRIZE_SETTINGS_PATH = (
    "context.window_manager.pie_customizer_sculpt_symmetrize"
)

_OPERATOR_ENUM_ALIASES = {
    ("object.convert", "target"): {
        "GPENCIL": "GREASEPENCIL",
        "GREASEPENCIL": "GPENCIL",
    },
}

_SCULPT_CONTEXT_BRUSH_PROPERTIES = (
    ("has_auto_smooth", "auto_smooth_factor"),
    ("has_normal_weight", "normal_weight"),
    ("has_pinch_factor", "crease_pinch_factor"),
    ("has_rake_factor", "rake_factor"),
    ("has_plane_offset", "plane_offset"),
    ("has_plane_offset", "plane_trim"),
    ("has_height", "height"),
)

_CONFIGURABLE_SCULPT_ACTIONS = {
    "object.voxel_remesh": (
        "pie_customizer.voxel_remesh",
        "sculpt_voxel_remesh",
    ),
    "sculpt.dynamic_topology_toggle": (
        "pie_customizer.dynamic_topology_toggle",
        "sculpt_dyntopo_toggle",
    ),
    "sculpt.symmetrize": (
        "pie_customizer.symmetrize",
        "sculpt_symmetrize",
    ),
}


def get_preferences(context=None):
    context = context or bpy.context
    addon = context.preferences.addons.get(ADDON_ID)
    if addon is None:
        return None
    return addon.preferences


def ensure_initial_preferences():
    prefs = get_preferences()
    if prefs is None:
        return
    for menu in prefs.pie_menus:
        ensure_menu_shape(menu)
        migrate_configurable_sculpt_actions(menu)
        migrate_generic_node_labels(menu)
        migrate_generic_toolbar_actions(menu)
        migrate_generic_brush_actions(menu)
        migrate_sculpt_mirror_icons(menu)
    migrate_configurable_sculpt_favorites(prefs)
    migrate_sculpt_mirror_favorites(prefs)


def ensure_menu_shape(menu_config):
    _ensure_menu_uid(menu_config)
    _ensure_slots(menu_config)
    if not is_radial(menu_config) and menu_config.get("active_slot_position", 0) >= 8:
        menu_config.active_slot_position = "0"


def initialize_empty_menu(menu_config):
    ensure_menu_shape(menu_config)
    menu_config.active_slot_position = "0"
    for slot in menu_config.slots:
        clear_slot(slot)


def clear_slot(slot):
    slot.radial_visible = False
    slot.enabled = False
    slot.label = ""
    slot.icon = "NONE"
    slot.tool_icon = ""
    slot.slot_type = "SEPARATOR"
    slot.command = ""
    slot.context_space_type = ""
    slot.operator_context = "INVOKE_DEFAULT"


def migrate_configurable_sculpt_actions(menu_config) -> int:
    """Upgrade Sculpt actions whose useful settings live outside the operator."""

    updated = 0
    for slot in getattr(menu_config, "slots", ()):
        if getattr(slot, "slot_type", "") != "OPERATOR":
            continue
        command = getattr(slot, "command", "")
        migrated = configurable_sculpt_command(command)
        changed = migrated != command
        if changed:
            slot.command = migrated
        operator_context = configurable_sculpt_operator_context(
            migrated,
            getattr(slot, "operator_context", "INVOKE_DEFAULT"),
        )
        if operator_context != getattr(slot, "operator_context", ""):
            slot.operator_context = operator_context
            changed = True
        if changed:
            updated += 1
    return updated


def configurable_sculpt_command(command: str) -> str:
    """Replace a native Sculpt action with its configurable wrapper when safe."""

    try:
        parsed = parse_operator_command(command)
    except (AttributeError, TypeError, ValueError):
        return command
    replacement = _CONFIGURABLE_SCULPT_ACTIONS.get(parsed.operator_id)
    if replacement is None:
        return command
    if parsed.operator_id != "sculpt.symmetrize" and parsed.kwargs:
        return command
    return _format_operator_command(replacement[0], parsed.kwargs)


def configurable_sculpt_operator_context(
    command: str,
    operator_context: str,
) -> str:
    """Open configurable destructive Sculpt actions before executing them."""

    try:
        operator_id = parse_operator_command(command).operator_id
    except (AttributeError, TypeError, ValueError):
        return operator_context
    if operator_id in {
        "pie_customizer.voxel_remesh",
        "pie_customizer.symmetrize",
    }:
        return "INVOKE_DEFAULT"
    return operator_context


def migrate_configurable_sculpt_favorites(prefs) -> int:
    """Upgrade saved catalog favorites to the configurable Sculpt wrappers."""

    from .command_catalog import action_by_id, action_label, catalog_action_group
    from .localization import effective_language

    updated = 0
    for favorite in getattr(prefs, "favorite_actions", ()):
        if getattr(favorite, "slot_type", "") != "OPERATOR":
            continue
        try:
            parsed = parse_operator_command(getattr(favorite, "command", ""))
        except (AttributeError, TypeError, ValueError):
            continue
        replacement = _CONFIGURABLE_SCULPT_ACTIONS.get(parsed.operator_id)
        if replacement is None:
            if parsed.operator_id in {
                "pie_customizer.voxel_remesh",
                "pie_customizer.symmetrize",
            }:
                operator_context = configurable_sculpt_operator_context(
                    favorite.command,
                    getattr(favorite, "operator_context", "INVOKE_DEFAULT"),
                )
                if operator_context != getattr(favorite, "operator_context", ""):
                    favorite.operator_context = operator_context
                    updated += 1
            continue
        if parsed.operator_id != "sculpt.symmetrize" and parsed.kwargs:
            continue
        operator_id, action_id = replacement
        action = action_by_id(action_id)
        favorite.command = _format_operator_command(operator_id, parsed.kwargs)
        favorite.token = f"CURATED:{action_id}"
        favorite.kind = "CURATED"
        favorite.item_id = action_id
        if action is not None:
            favorite.group = catalog_action_group(action)
            favorite.label = action_label(action, effective_language())
            favorite.description = action.command
            favorite.icon = action.icon
        favorite.operator_context = configurable_sculpt_operator_context(
            favorite.command,
            getattr(favorite, "operator_context", "INVOKE_DEFAULT"),
        )
        updated += 1
    return updated


def sculpt_mirror_property_icon(command: str) -> str:
    """Return the Blender Mirror icon for Sculpt symmetry axis properties."""

    try:
        path = parse_property_command(command).path
    except (AttributeError, TypeError, ValueError):
        return ""
    return "MOD_MIRROR" if _SCULPT_MIRROR_PROPERTY_RE.fullmatch(path) else ""


def migrate_sculpt_mirror_icons(menu_config) -> int:
    """Replace the old generic RNA icon without overriding user choices."""

    updated = 0
    for slot in getattr(menu_config, "slots", ()):
        if (
            getattr(slot, "slot_type", "") == "PROPERTY"
            and getattr(slot, "icon", "") == "RNA"
            and sculpt_mirror_property_icon(getattr(slot, "command", ""))
        ):
            slot.icon = "MOD_MIRROR"
            updated += 1
    return updated


def migrate_sculpt_mirror_favorites(prefs) -> int:
    """Upgrade generic icons on saved Sculpt symmetry property favorites."""

    updated = 0
    for favorite in getattr(prefs, "favorite_actions", ()):
        if (
            getattr(favorite, "slot_type", "") == "PROPERTY"
            and getattr(favorite, "icon", "") == "RNA"
            and sculpt_mirror_property_icon(getattr(favorite, "command", ""))
        ):
            favorite.icon = "MOD_MIRROR"
            updated += 1
    return updated


def assign_slot_action(
    slot,
    *,
    label: str,
    icon: str,
    slot_type: str,
    command: str,
    operator_context: str = "INVOKE_DEFAULT",
    context_space_type: str = "",
    tool_icon: str = "",
):
    """Assign one validated action without touching any other pie position."""

    slot.enabled = True
    slot.label = label
    slot.icon = icon or "NONE"
    slot.tool_icon = normalize_tool_icon_name(tool_icon)
    slot.slot_type = slot_type
    slot.command = (
        configurable_sculpt_command(command)
        if slot_type == "OPERATOR"
        else command
    )
    slot.context_space_type = context_space_type
    slot.operator_context = (
        configurable_sculpt_operator_context(slot.command, operator_context)
        if slot_type == "OPERATOR"
        else operator_context
    )


def node_type_label(operator_id: str, kwargs: dict) -> str:
    """Return Blender's display name for a concrete node.add_node action."""

    if operator_id != "node.add_node":
        return ""
    node_type_id = kwargs.get("type")
    if not isinstance(node_type_id, str) or not node_type_id:
        return ""
    try:
        rna = bpy.types.Node.bl_rna_get_subclass(node_type_id)
        if rna is None:
            return ""
        label = rna.name or node_type_id
        return bpy.app.translations.pgettext_iface(
            label,
            getattr(rna, "translation_context", "*"),
        )
    except Exception:
        return ""


def node_type_label_from_command(command: str) -> str:
    try:
        parsed = parse_operator_command(normalize_operator_command(command))
    except (AttributeError, TypeError, ValueError):
        return ""
    return node_type_label(parsed.operator_id, parsed.kwargs)


def normalize_tool_icon_name(icon_name: str) -> str:
    """Validate a Blender toolbar icon handle before storing or loading it."""

    icon = str(icon_name or "").strip()
    return icon if _TOOL_ICON_NAME_RE.fullmatch(icon) else ""


def _toolbar_tool_class(space_type: str):
    try:
        from bl_ui.space_toolsystem_common import ToolSelectPanelHelper

        return ToolSelectPanelHelper._tool_class_from_space_type(space_type)
    except Exception:
        return None


def _toolbar_tool_items(tool_class, *, context=None, context_mode: str = ""):
    """Yield ToolDefs, preferring the currently visible mode when available."""

    try:
        from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    except Exception:
        return

    if context is not None:
        try:
            tools = tool_class.tools_from_context(
                context,
                context_mode or None,
            )
            yield from ToolSelectPanelHelper._tools_flatten_with_dynamic(
                tools,
                context=context,
            )
            return
        except Exception:
            LOGGER.debug(
                "Context toolbar discovery failed; falling back to all tools",
                exc_info=True,
            )

    try:
        all_tools = tuple(tool_class.tools_all())
    except Exception:
        return
    preferred_mode = (context_mode or "").upper()
    if preferred_mode:
        all_tools = tuple(
            sorted(
                all_tools,
                key=lambda entry: 0 if str(entry[0] or "").upper() == preferred_mode else 1,
            )
        )
    for _mode, tools in all_tools:
        try:
            yield from ToolSelectPanelHelper._tools_flatten_with_dynamic(
                tools,
                context=None,
            )
        except Exception:
            continue


def toolbar_tool_metadata(
    operator_id: str,
    kwargs: dict,
    space_type: str = "VIEW_3D",
    context=None,
    context_mode: str = "",
) -> dict | None:
    """Resolve the concrete name and native icon behind wm.tool_set_by_id."""

    if operator_id != "wm.tool_set_by_id":
        return None
    tool_id = kwargs.get("name")
    if (
        not isinstance(tool_id, str)
        or not tool_id
        or tool_id.startswith("builtin_brush.")
    ):
        return None
    resolved_space_type = str(kwargs.get("space_type") or space_type or "VIEW_3D")
    tool_class = _toolbar_tool_class(resolved_space_type)
    if tool_class is None:
        return None
    for item in _toolbar_tool_items(
        tool_class,
        context=context,
        context_mode=context_mode,
    ):
        if item is None or getattr(item, "idname", "") != tool_id:
            continue
        source_label = str(getattr(item, "label", "") or tool_id)
        try:
            label = bpy.app.translations.pgettext_iface(source_label)
        except Exception:
            label = source_label
        return {
            "idname": tool_id,
            "label": label,
            "icon": normalize_tool_icon_name(getattr(item, "icon", "")),
            "space_type": resolved_space_type,
        }
    return None


def toolbar_tool_metadata_from_command(
    command: str,
    space_type: str = "VIEW_3D",
    context=None,
    context_mode: str = "",
) -> dict | None:
    try:
        parsed = parse_operator_command(command)
    except (AttributeError, TypeError, ValueError):
        return None
    return toolbar_tool_metadata(
        parsed.operator_id,
        parsed.kwargs,
        space_type,
        context,
        context_mode,
    )


def toolbar_tool_fallback_icon(metadata: dict | None) -> str:
    """Return a built-in fallback for UI controls that cannot draw tool icons."""

    if metadata is None:
        return ""
    return safe_icon(_TOOL_FALLBACK_ICON)


def tool_icon_value(icon_name: str) -> int:
    """Load one of Blender's native toolbar icons, returning zero on failure."""

    icon = normalize_tool_icon_name(icon_name)
    if not icon:
        return 0
    try:
        from bl_ui.space_toolsystem_common import ToolSelectPanelHelper

        return int(ToolSelectPanelHelper._icon_value_from_icon_handle(icon) or 0)
    except Exception:
        return 0


def icon_draw_kwargs(icon_name: str, tool_icon: str = "") -> dict:
    """Build UILayout icon arguments with native toolbar-icon support."""

    icon_value = tool_icon_value(tool_icon)
    if icon_value:
        return {"icon_value": icon_value}
    return {"icon": safe_icon(icon_name)}


def brush_action_label(operator_id: str, kwargs: dict) -> str:
    """Return the concrete brush name stored in a brush activation command."""

    if operator_id == "brush.asset_activate":
        identifier = kwargs.get("relative_asset_identifier")
        if not isinstance(identifier, str):
            return ""
        normalized = identifier.replace("\\", "/").strip("/")
        marker = "/Brush/"
        if marker in f"/{normalized}":
            return f"/{normalized}".split(marker, 1)[1].strip()
        return ""

    if operator_id == "wm.tool_set_by_id":
        tool_id = kwargs.get("name")
        prefix = "builtin_brush."
        if isinstance(tool_id, str) and tool_id.startswith(prefix):
            return tool_id[len(prefix) :].strip()
        return ""

    if operator_id != "paint.brush_select":
        return ""
    for property_id, identifier in kwargs.items():
        if not property_id.endswith("_tool") or not isinstance(identifier, str):
            continue
        try:
            prop = bpy.ops.paint.brush_select.get_rna_type().properties.get(property_id)
            for item in getattr(prop, "enum_items_static", ()):
                if item.identifier == identifier:
                    return bpy.app.translations.pgettext_iface(item.name)
        except Exception:
            LOGGER.debug("Brush enum label lookup failed", exc_info=True)
        return identifier.replace("_", " ").title()
    return ""


def brush_action_label_from_command(command: str) -> str:
    try:
        parsed = parse_operator_command(command)
    except (AttributeError, TypeError, ValueError):
        return ""
    return brush_action_label(parsed.operator_id, parsed.kwargs)


def brush_action_icon(operator_id: str, kwargs: dict, context_mode: str = "") -> str:
    """Return the default icon for a concrete sculpt or paint brush action."""

    if not brush_action_label(operator_id, kwargs):
        return ""
    if "SCULPT" in (context_mode or "").upper():
        return "SCULPTMODE_HLT"
    if operator_id == "brush.asset_activate":
        identifier = str(kwargs.get("relative_asset_identifier", ""))
        library = identifier.replace("\\", "/").split("/Brush/", 1)[0]
        if "sculpt" in library.rsplit("/", 1)[-1].casefold():
            return "SCULPTMODE_HLT"
    if operator_id == "paint.brush_select" and any(
        "sculpt" in property_id.casefold() for property_id in kwargs
    ):
        return "SCULPTMODE_HLT"
    return "BRUSH_DATA"


def brush_action_icon_from_command(command: str, context_mode: str = "") -> str:
    try:
        parsed = parse_operator_command(command)
    except (AttributeError, TypeError, ValueError):
        return ""
    return brush_action_icon(parsed.operator_id, parsed.kwargs, context_mode)


def brush_action_description(command: str) -> str:
    """Return a localized tooltip for one concrete brush action."""

    label = brush_action_label_from_command(command)
    if not label:
        return ""
    return t(get_preferences(), "brush_action_description").format(name=label)


def _sculpt_unified_paint_settings(context):
    paint = context.tool_settings.sculpt
    settings = getattr(paint, "unified_paint_settings", None)
    if settings is not None:
        return settings
    return context.tool_settings.unified_paint_settings


def _sculpt_size_property(owner, size_mode: str) -> str:
    if size_mode != "SCENE":
        return "size"
    if hasattr(owner, "unprojected_size"):
        return "unprojected_size"
    return "unprojected_radius"


def capture_sculpt_brush_settings(context) -> dict:
    """Capture the effective settings shown by Blender's Sculpt RMB panel."""

    paint = context.tool_settings.sculpt
    brush = paint.brush
    if brush is None:
        raise ValueError(t(get_preferences(context), "sculpt_brush_unavailable"))
    ups = _sculpt_unified_paint_settings(context)

    use_unified_size = bool(getattr(ups, "use_unified_size", False))
    use_unified_strength = bool(getattr(ups, "use_unified_strength", False))
    size_owner = ups if use_unified_size else brush
    strength_owner = ups if use_unified_strength else brush
    size_mode = str(getattr(size_owner, "use_locked_size", "VIEW"))
    size_property = _sculpt_size_property(size_owner, size_mode)

    brush_values = {}
    for property_id in ("use_pressure_size", "use_pressure_strength"):
        if hasattr(brush, property_id):
            brush_values[property_id] = bool(getattr(brush, property_id))

    capabilities = getattr(brush, "sculpt_capabilities", None)
    for capability_id, property_id in _SCULPT_CONTEXT_BRUSH_PROPERTIES:
        if (
            capabilities is not None
            and bool(getattr(capabilities, capability_id, False))
            and hasattr(brush, property_id)
        ):
            brush_values[property_id] = float(getattr(brush, property_id))

    if capabilities is not None and bool(getattr(capabilities, "has_color", False)):
        use_unified_color = bool(getattr(ups, "use_unified_color", False))
        color_owner = ups if use_unified_color else brush
        if hasattr(color_owner, "color"):
            brush_values["color"] = [float(value) for value in color_owner.color]
            brush_values["use_unified_color"] = use_unified_color
        if hasattr(brush, "blend"):
            brush_values["blend"] = str(brush.blend)

    return {
        "version": 1,
        "use_unified_size": use_unified_size,
        "use_unified_strength": use_unified_strength,
        "size_mode": size_mode,
        "size": getattr(size_owner, size_property),
        "strength": float(strength_owner.strength),
        "brush": brush_values,
    }


def _apply_rna_value(owner, property_id: str, value) -> bool:
    if owner is None or not hasattr(owner, property_id):
        return False
    try:
        setattr(owner, property_id, value)
        return True
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False


def apply_sculpt_brush_settings(context, settings: dict) -> int:
    """Apply a previously captured Sculpt RMB settings snapshot."""

    if not isinstance(settings, dict) or settings.get("version") != 1:
        raise ValueError("Unsupported Sculpt brush settings snapshot")
    paint = context.tool_settings.sculpt
    brush = paint.brush
    if brush is None:
        raise ValueError(t(get_preferences(context), "sculpt_brush_unavailable"))
    ups = _sculpt_unified_paint_settings(context)

    use_unified_size = bool(settings.get("use_unified_size", False))
    use_unified_strength = bool(settings.get("use_unified_strength", False))
    applied = int(_apply_rna_value(ups, "use_unified_size", use_unified_size))
    applied += int(
        _apply_rna_value(ups, "use_unified_strength", use_unified_strength)
    )

    size_owner = ups if use_unified_size else brush
    strength_owner = ups if use_unified_strength else brush
    size_mode = str(settings.get("size_mode", "VIEW"))
    applied += int(_apply_rna_value(size_owner, "use_locked_size", size_mode))
    size_property = _sculpt_size_property(size_owner, size_mode)
    applied += int(_apply_rna_value(size_owner, size_property, settings.get("size")))
    applied += int(
        _apply_rna_value(strength_owner, "strength", settings.get("strength"))
    )

    brush_values = settings.get("brush", {})
    if isinstance(brush_values, dict):
        use_unified_color = bool(brush_values.get("use_unified_color", False))
        if "use_unified_color" in brush_values:
            applied += int(
                _apply_rna_value(ups, "use_unified_color", use_unified_color)
            )
        for property_id, value in brush_values.items():
            if property_id in {"use_unified_color", "color"}:
                continue
            applied += int(_apply_rna_value(brush, property_id, value))
        if "color" in brush_values:
            color_owner = ups if use_unified_color else brush
            applied += int(_apply_rna_value(color_owner, "color", brush_values["color"]))
    return applied


def sculpt_brush_settings_summary(settings: dict) -> str:
    """Return a compact localized summary for the Quick Add dialog."""

    size = settings.get("size", "-")
    if isinstance(size, float):
        size = f"{size:.4g}"
    strength = settings.get("strength", "-")
    if isinstance(strength, (int, float)):
        strength = f"{strength:.3g}"
    smooth = settings.get("brush", {}).get("auto_smooth_factor")
    smooth_text = "-" if smooth is None else f"{smooth:.3g}"
    return t(get_preferences(), "sculpt_brush_settings_summary").format(
        size=size,
        strength=strength,
        smooth=smooth_text,
    )


def migrate_generic_node_labels(menu_config) -> int:
    """Replace legacy Add Node labels while preserving custom slot names."""

    generic_labels = {"Add Node"}
    try:
        operator_rna = bpy.ops.node.add_node.get_rna_type()
        operator_label = operator_rna.name or "Add Node"
        generic_labels.add(operator_label)
        generic_labels.add(
            bpy.app.translations.pgettext_iface(
                operator_label,
                getattr(operator_rna, "translation_context", "*"),
            )
        )
    except Exception:
        LOGGER.debug("Node label migration could not inspect node.add_node", exc_info=True)

    updated = 0
    for slot in getattr(menu_config, "slots", ()):
        if (
            not getattr(slot, "enabled", False)
            or getattr(slot, "slot_type", "") != "OPERATOR"
            or getattr(slot, "label", "") not in generic_labels
        ):
            continue
        label = node_type_label_from_command(getattr(slot, "command", ""))
        if not label:
            continue
        slot.label = label
        updated += 1
    return updated


def migrate_generic_brush_actions(menu_config) -> int:
    """Repair labels and fallback icons created by older Quick Add versions."""

    generic_labels = {
        "Activate Brush Asset",
        "Brush Select",
        "Set Tool by Name",
    }
    for operator_id in (
        "brush.asset_activate",
        "paint.brush_select",
        "wm.tool_set_by_id",
    ):
        try:
            module_name, operator_name = operator_id.split(".", 1)
            operator_rna = getattr(getattr(bpy.ops, module_name), operator_name).get_rna_type()
            operator_label = operator_rna.name or ""
            if operator_label:
                generic_labels.add(operator_label)
                generic_labels.add(
                    bpy.app.translations.pgettext_iface(
                        operator_label,
                        getattr(operator_rna, "translation_context", "*"),
                    )
                )
        except Exception:
            LOGGER.debug(
                "Brush label migration could not inspect %s",
                operator_id,
                exc_info=True,
            )

    updated = 0
    for slot in getattr(menu_config, "slots", ()):
        if (
            not getattr(slot, "enabled", False)
            or getattr(slot, "slot_type", "") != "OPERATOR"
        ):
            continue
        label = brush_action_label_from_command(getattr(slot, "command", ""))
        if not label:
            continue
        target_icon = brush_action_icon_from_command(getattr(slot, "command", ""))
        changed = False
        if getattr(slot, "label", "") in generic_labels:
            slot.label = label
            changed = True
        current_icon = getattr(slot, "icon", "NONE")
        replaceable_icons = {"PLAY"}
        if target_icon == "SCULPTMODE_HLT":
            replaceable_icons.add("BRUSH_DATA")
        if target_icon and current_icon in replaceable_icons:
            slot.icon = target_icon
            changed = True
        if changed:
            updated += 1
    return updated


def migrate_generic_toolbar_actions(menu_config) -> int:
    """Repair generic wm.tool_set_by_id labels and preserve native tool icons."""

    generic_labels = {"Set Tool by Name"}
    try:
        operator_rna = bpy.ops.wm.tool_set_by_id.get_rna_type()
        operator_label = operator_rna.name or "Set Tool by Name"
        generic_labels.add(operator_label)
        generic_labels.add(
            bpy.app.translations.pgettext_iface(
                operator_label,
                getattr(operator_rna, "translation_context", "*"),
            )
        )
    except Exception:
        LOGGER.debug(
            "Toolbar label migration could not inspect wm.tool_set_by_id",
            exc_info=True,
        )

    updated = 0
    for slot in getattr(menu_config, "slots", ()):
        if (
            not getattr(slot, "enabled", False)
            or getattr(slot, "slot_type", "") != "OPERATOR"
        ):
            continue
        metadata = toolbar_tool_metadata_from_command(
            getattr(slot, "command", ""),
            getattr(slot, "context_space_type", "") or "VIEW_3D",
        )
        if metadata is None:
            continue
        changed = False
        if getattr(slot, "label", "") in generic_labels:
            slot.label = metadata["label"]
            changed = True
        native_icon = metadata.get("icon", "")
        current_icon = getattr(slot, "icon", "NONE")
        existing_tool_icon = getattr(slot, "tool_icon", "")
        automatic_icon = current_icon in {"NONE", "PLAY", _TOOL_FALLBACK_ICON}
        if (
            native_icon
            and (existing_tool_icon or automatic_icon)
            and existing_tool_icon != native_icon
        ):
            slot.tool_icon = native_icon
            changed = True
        if native_icon and current_icon in {"NONE", "PLAY"}:
            slot.icon = toolbar_tool_fallback_icon(metadata)
            changed = True
        if not getattr(slot, "context_space_type", ""):
            slot.context_space_type = metadata["space_type"]
            changed = True
        if changed:
            updated += 1
    return updated


def rename_menu_references(menu, previous_name):
    """Follow renamed targets without replacing deliberately customized labels."""
    prefs = get_preferences()
    if prefs is None:
        return
    target_id = menu_id_for(menu)
    for parent in prefs.pie_menus:
        for slot in parent.slots:
            if (slot.slot_type in {"MENU", "PIE"} and slot.command.strip() == target_id
                    and slot.label == previous_name):
                slot.label = menu.name
    # Full native registration (including Blender's cached menu title) is
    # refreshed by Apply, along with the other pending menu settings.


def clear_menu_shortcut(menu):
    """Remove only this menu's installed bindings; retain its registered menus."""
    prefs = get_preferences()
    was_applied = _menu_application_state.has_applied_configuration(prefs)
    remaining, errors = [], []
    for keymap, item in _dynamic_keymaps:
        matches = ((item.idname == "wm.call_menu_pie"
                    and item.properties.name == menu_id_for(menu))
                   or (item.idname == "pie_customizer.radial_menu"
                       and item.properties.menu_uid == menu.uid))
        if not matches:
            remaining.append((keymap, item))
            continue
        try:
            keymap.keymap_items.remove(item)
        except Exception as exc:
            remaining.append((keymap, item))
            errors.append(str(exc))
    _dynamic_keymaps[:] = remaining
    if not errors:
        menu.key = ""
        menu.ctrl = menu.shift = menu.alt = menu.oskey = False
        if was_applied:
            _menu_application_state.mark_applied(prefs)
    return errors


def rebuild_dynamic_menus(context=None):
    errors = unregister_dynamic_menus()
    if errors:
        return errors
    prefs = get_preferences(context)
    if prefs is None:
        return []

    wm = (context or bpy.context).window_manager
    keyconfig = wm.keyconfigs.addon if wm is not None else None

    for menu_config in prefs.pie_menus:
        ensure_menu_shape(menu_config)
        if not menu_config.enabled:
            continue

        menu_id = menu_id_for(menu_config)
        list_menu_id = list_menu_id_for(menu_config)
        menu_cls = type(
            menu_id,
            (bpy.types.Menu,),
            {
                "bl_idname": menu_id,
                "bl_label": menu_config.name or t(prefs, "custom_pie"),
                "poll": classmethod(_make_menu_poll(menu_config.uid)),
                "draw": _make_menu_draw(menu_config.uid),
            },
        )
        list_menu_cls = type(
            list_menu_id,
            (bpy.types.Menu,),
            {
                "bl_idname": list_menu_id,
                "bl_label": menu_config.name or t(prefs, "custom_pie"),
                "poll": classmethod(_make_menu_poll(menu_config.uid)),
                "draw": _make_menu_list_draw(menu_config.uid),
            },
        )

        registered_classes = []
        try:
            for menu_class in (menu_cls, list_menu_cls):
                bpy.utils.register_class(menu_class)
                registered_classes.append(menu_class)
        except Exception as exc:
            LOGGER.exception("Failed to register dynamic menu %s", menu_id)
            errors.append(f"{menu_config.name}: {t(prefs, 'dynamic_menu_failed')}: {exc}")
            for menu_class in reversed(registered_classes):
                try:
                    bpy.utils.unregister_class(menu_class)
                except Exception:
                    _dynamic_menu_classes.append(menu_class)
                    LOGGER.debug(
                        "Dynamic menu rollback could not unregister %s",
                        menu_class.__name__,
                        exc_info=True,
                    )
            continue

        _dynamic_menu_classes.extend(registered_classes)
        if menu_config.key.strip() and keyconfig is None:
            errors.append(f"{menu_config.name}: {t(prefs, 'keyconfig_unavailable')}")
        elif menu_config.key.strip():
            error = _register_keymap(keyconfig, menu_config, menu_id)
            if error:
                errors.append(error)

    if not errors:
        _menu_application_state.mark_applied(prefs)
    return errors


def has_pending_changes(prefs) -> bool:
    """Whether Apply is needed to refresh registered menus and shortcuts.

    This does not imply a transactional draft: registered menus read action
    labels, icons and commands directly from preferences at draw time.
    """
    return _menu_application_state.has_pending_changes(prefs)


def has_applied_configuration(prefs) -> bool:
    """Whether the current configuration was successfully applied this session.

    This says nothing about Blender's separate Save Preferences operation.
    """
    return _menu_application_state.has_applied_configuration(prefs)


def unregister_dynamic_menus():
    _menu_application_state.reset()
    prefs = get_preferences()
    errors = []
    remaining_keymaps = []
    for keymap, keymap_item in _dynamic_keymaps:
        try:
            keymap.keymap_items.remove(keymap_item)
        except Exception as exc:
            remaining_keymaps.append((keymap, keymap_item))
            errors.append(f"{t(prefs, 'dynamic_keymap_cleanup_failed')}: {exc}")
            LOGGER.debug("Could not remove a dynamic keymap item", exc_info=True)
    _dynamic_keymaps[:] = remaining_keymaps

    remaining_classes = []
    for menu_cls in reversed(_dynamic_menu_classes):
        try:
            bpy.utils.unregister_class(menu_cls)
        except Exception as exc:
            remaining_classes.append(menu_cls)
            errors.append(f"{t(prefs, 'dynamic_menu_cleanup_failed')}: {exc}")
            LOGGER.debug(
                "Could not unregister dynamic menu %s",
                menu_cls.__name__,
                exc_info=True,
            )
    _dynamic_menu_classes[:] = reversed(remaining_classes)
    return errors


def menu_id_for(menu_config) -> str:
    return _menu_id_for_uid(menu_config.uid or _new_uid())


def list_menu_id_for(menu_config) -> str:
    return _list_menu_id_for_uid(menu_config.uid or _new_uid())


def _menu_id_for_uid(uid: str) -> str:
    return f"PC_MT_custom_pie_{_safe_uid_fragment(uid)}"


def _list_menu_id_for_uid(uid: str) -> str:
    return f"PC_MT_custom_list_{_safe_uid_fragment(uid)}"


def _safe_uid_fragment(uid: str) -> str:
    return "".join(char if char.isalnum() else "_" for char in uid)


def menu_config_for_id(prefs, menu_id: str):
    if prefs is None or not menu_id:
        return None
    for menu_config in prefs.pie_menus:
        if menu_id_for(menu_config) == menu_id:
            return menu_config
    return None


def pie_menu_error(identifier, context):
    from .radial_layout import is_radial
    menu = menu_config_for_id(get_preferences(context), identifier)
    if menu is not None:
        if not menu.enabled or not menu_matches_context(menu, context):
            return "pie_unavailable"
        if is_radial(menu):
            if (context.area is None or context.area.type != "VIEW_3D"
                    or context.region is None or context.region.type != "WINDOW"):
                return "pie_wrong_editor"
            return ""
    cls = bpy.types.Menu.bl_rna_get_subclass_py(identifier)
    if cls is None:
        return "pie_missing"
    try:
        if hasattr(cls, "poll") and not cls.poll(context):
            return "pie_unavailable"
    except Exception:
        return "pie_unavailable"
    return ""


def schedule_pie_menu(identifier, context, navigation_path=""):
    from .panel_actions import schedule_popup

    def open_pie(current_context):
        if pie_menu_error(identifier, current_context):
            return
        menu = menu_config_for_id(get_preferences(current_context), identifier)
        if menu is not None:
            bpy.ops.pie_customizer.show_navigated_pie("INVOKE_DEFAULT", menu_uid=menu.uid,
                                                    navigation_path=navigation_path)
        else:
            bpy.ops.wm.call_menu_pie("INVOKE_DEFAULT", name=identifier)
    schedule_popup(context, open_pie)


def keymap_tuples(menu_config):
    if menu_config.keymap_context == "CUSTOM":
        return (
            (
                menu_config.custom_keymap_name or "3D View",
                menu_config.custom_space_type or "EMPTY",
                menu_config.custom_region_type or "WINDOW",
            ),
        )
    grouped = KEYMAP_CONTEXT_GROUPS.get(menu_config.keymap_context)
    if grouped is not None:
        return grouped
    return (
        KEYMAP_CONTEXTS.get(
            menu_config.keymap_context,
            KEYMAP_CONTEXTS["VIEW_3D"],
        ),
    )


def keymap_tuple(menu_config):
    """Return the first keymap tuple for compatibility with older callers."""

    return keymap_tuples(menu_config)[0]


def run_operator_command(command: str, operator_context: str):
    prefs = get_preferences()
    parsed = parse_operator_command(normalize_operator_command(command))
    if (
        parsed.operator_id == "object.set_proportional_falloff"
        and not parsed.kwargs.get("falloff_shape")
    ):
        raise ValueError(t(prefs, "proportional_falloff_wrapper"))
    if (
        parsed.operator_id == "object.origin_set_any_mode"
        and not parsed.kwargs.get("type")
    ):
        raise ValueError(t(prefs, "origin_set_wrapper"))
    module_name, operator_name = parsed.operator_id.split(".", 1)
    module = getattr(bpy.ops, module_name, None)
    if module is None:
        raise ValueError(f"{t(prefs, 'unknown_operator_module')}: {module_name}")
    operator = getattr(module, operator_name, None)
    if operator is None:
        raise ValueError(f"{t(prefs, 'unknown_operator')}: {parsed.operator_id}")
    return operator(operator_context, **parsed.kwargs)


def normalize_operator_command(command: str) -> str:
    """Validate an operator command against this Blender and migrate known aliases."""

    parsed = parse_operator_command(command)
    module_name, operator_name = parsed.operator_id.split(".", 1)
    module = getattr(bpy.ops, module_name, None)
    operator = getattr(module, operator_name, None) if module is not None else None
    if operator is None:
        raise ValueError(
            f"Operator {parsed.operator_id!r} is unavailable in Blender "
            f"{bpy.app.version_string}"
        )

    try:
        properties = operator.get_rna_type().properties
    except Exception:
        # Some context-sensitive operators expose RNA only in their editor.
        return command

    kwargs = dict(parsed.kwargs)
    for name, value in tuple(kwargs.items()):
        prop = properties.get(name)
        if prop is None:
            raise ValueError(
                f"Operator {parsed.operator_id!r} has no parameter {name!r} "
                f"in Blender {bpy.app.version_string}"
            )

        type_error = _operator_value_error(prop, value)
        if type_error:
            raise ValueError(
                f"Invalid value for {parsed.operator_id}.{name} in Blender "
                f"{bpy.app.version_string}: {type_error}"
            )

        if prop.type == "ENUM":
            identifiers = _enum_identifiers(prop)
            if getattr(prop, "is_enum_flag", False):
                unknown = set(value) - identifiers
                if identifiers and unknown:
                    raise ValueError(
                        f"Unsupported values {sorted(unknown)!r} for "
                        f"{parsed.operator_id}.{name} in Blender {bpy.app.version_string}"
                    )
                continue

            if identifiers and (
                not isinstance(value, str) or value not in identifiers
            ):
                alias = _OPERATOR_ENUM_ALIASES.get((parsed.operator_id, name), {}).get(value)
                if alias in identifiers:
                    kwargs[name] = alias
                    continue
                raise ValueError(
                    f"Unsupported value {value!r} for {parsed.operator_id}.{name} "
                    f"in Blender {bpy.app.version_string}"
                )

    return _format_operator_command(parsed.operator_id, kwargs)


def _operator_value_error(prop, value) -> str:
    if getattr(prop, "is_array", False):
        return ""
    if prop.type == "BOOLEAN" and not isinstance(value, bool):
        return "expected a boolean"
    if prop.type == "INT" and (
        not isinstance(value, int) or isinstance(value, bool)
    ):
        return "expected an integer"
    if prop.type == "FLOAT" and (
        not isinstance(value, (int, float)) or isinstance(value, bool)
    ):
        return "expected a number"
    if prop.type == "STRING" and not isinstance(value, str):
        return "expected a string"
    if prop.type == "ENUM":
        if getattr(prop, "is_enum_flag", False):
            if not isinstance(value, (set, tuple, list)):
                return "expected an enum flag collection"
        elif not isinstance(value, str):
            return "expected an enum identifier"
    return ""


def _enum_identifiers(prop) -> set[str]:
    try:
        return {item.identifier for item in prop.enum_items_static if item.identifier}
    except (AttributeError, RuntimeError, TypeError):
        return set()


def _format_operator_command(operator_id: str, kwargs: dict) -> str:
    arguments = ", ".join(
        f"{name}={_format_literal(value)}" for name, value in kwargs.items()
    )
    return f"{operator_id}({arguments})"


def _format_literal(value) -> str:
    if isinstance(value, set):
        if not value:
            return "set()"
        return "{" + ", ".join(sorted(repr(item) for item in value)) + "}"
    return repr(value)


def run_property_command(command: str, context, required_space_type: str = ""):
    prefs = get_preferences(context)
    if required_space_type:
        space_data = getattr(context, "space_data", None)
        actual_space_type = getattr(space_data, "type", "")
        if actual_space_type != required_space_type:
            raise ValueError(
                t(prefs, "property_editor_required").format(editor=required_space_type)
            )
    parsed = parse_property_command(command)
    path = _LEGACY_PROPERTY_PATHS.get(parsed.path, parsed.path)
    symmetrize_prefix = f"{_SCULPT_SYMMETRIZE_SETTINGS_PATH}."
    if path.startswith(symmetrize_prefix):
        attribute = path[len(symmetrize_prefix) :]
        if not attribute.isidentifier():
            raise ValueError("Invalid Sculpt Symmetrize property path")
        owner = context.window_manager.operator_properties_last("sculpt.symmetrize")
    else:
        owner, attribute = _resolve_property_owner(path, context)
    _validate_writable_rna_property(owner, attribute)
    if parsed.has_value:
        setattr(owner, attribute, parsed.value)
        return {"FINISHED"}

    current = getattr(owner, attribute)
    if not isinstance(current, bool):
        raise ValueError(t(prefs, "bool_property_required"))
    setattr(owner, attribute, not current)
    return {"FINISHED"}


def serialize_menus(prefs) -> list[dict]:
    data = []
    for menu in prefs.pie_menus:
        data.append(
            {
                "uid": menu.uid,
                "display_mode": menu.display_mode,
                "enabled": menu.enabled,
                "name": menu.name,
                "mode_filter_enabled": menu.mode_filter_enabled,
                "allowed_modes": sorted(menu.allowed_modes),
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
                "slots": [
                    {
                        "radial_visible": slot.radial_visible,
                        "enabled": slot.enabled,
                        "label": slot.label,
                        "icon": slot.icon,
                        "tool_icon": slot.tool_icon,
                        "slot_type": slot.slot_type,
                        "command": slot.command,
                        "context_space_type": slot.context_space_type,
                        "operator_context": slot.operator_context,
                    }
                    for slot in menu.slots
                ],
            }
        )
    return data


def load_menus(prefs, items: Iterable[dict], replace: bool):
    normalized = normalize_preset_items(list(items))
    normalized = _normalize_imported_commands(normalized)
    normalized = _prepare_import_uids(prefs, normalized, replace)

    if replace:
        prefs.pie_menus.clear()

    for item in normalized:
        menu = prefs.pie_menus.add()
        menu.uid = item.get("uid") or _new_uid()
        menu.display_mode = item.get("display_mode", "NATIVE")
        menu.enabled = bool(item.get("enabled", True))
        menu.name = item.get("name", t(prefs, "custom_pie"))
        menu.mode_filter_enabled = bool(item.get("mode_filter_enabled", False))
        menu.allowed_modes = set(item.get("allowed_modes", ()))
        menu.keymap_context = item.get("keymap_context", "VIEW_3D")
        menu.custom_keymap_name = item.get("custom_keymap_name", "3D View")
        menu.custom_space_type = item.get("custom_space_type", "VIEW_3D")
        menu.custom_region_type = item.get("custom_region_type", "WINDOW")
        menu.key = item.get("key", "")
        menu.event_value = item.get("event_value", "PRESS")
        menu.ctrl = bool(item.get("ctrl", False))
        menu.shift = bool(item.get("shift", False))
        menu.alt = bool(item.get("alt", False))
        menu.oskey = bool(item.get("oskey", False))
        _ensure_slots(menu)

        for index, slot_data in enumerate(item.get("slots", [])[:12]):
            while len(menu.slots) <= index:
                menu.slots.add()
            slot = menu.slots[index]
            slot.radial_visible = bool(slot_data.get("radial_visible", False))
            slot.enabled = bool(slot_data.get("enabled", True))
            slot.label = slot_data.get("label", "Action")
            slot.icon = slot_data.get("icon", "NONE")
            slot.tool_icon = normalize_tool_icon_name(slot_data.get("tool_icon", ""))
            slot.slot_type = slot_data.get("slot_type", "SEPARATOR")
            slot.command = slot_data.get("command", "")
            slot.context_space_type = slot_data.get("context_space_type", "")
            slot.operator_context = slot_data.get("operator_context", "INVOKE_DEFAULT")
        migrate_generic_node_labels(menu)
        migrate_generic_toolbar_actions(menu)
        migrate_generic_brush_actions(menu)
        migrate_sculpt_mirror_icons(menu)
        migrate_configurable_sculpt_actions(menu)


def _normalize_imported_commands(items: list[dict]) -> list[dict]:
    normalized = []
    for item in items:
        slots = []
        for slot in item["slots"]:
            command = slot["command"]
            if slot["slot_type"] == "OPERATOR" and command:
                command = normalize_operator_command(command)
            elif slot["slot_type"] == "PROPERTY" and command:
                parse_property_command(command)
            slots.append({**slot, "command": command})
        normalized.append({**item, "slots": slots})
    return normalized


def _prepare_import_uids(prefs, items: list[dict], replace: bool) -> list[dict]:
    reserved_ids = set()
    if not replace:
        reserved_ids = {_menu_id_for_uid(menu.uid) for menu in prefs.pie_menus if menu.uid}

    uid_map = {}
    prepared = []
    for item in items:
        source_uid = item["uid"]
        target_uid = source_uid or _new_uid()
        while _menu_id_for_uid(target_uid) in reserved_ids:
            target_uid = _new_uid()
        reserved_ids.add(_menu_id_for_uid(target_uid))
        if source_uid and source_uid not in uid_map:
            uid_map[source_uid] = target_uid
        prepared.append({**item, "uid": target_uid})

    nested_ids = {
        _menu_id_for_uid(source_uid): _menu_id_for_uid(target_uid)
        for source_uid, target_uid in uid_map.items()
        if source_uid != target_uid
    }
    if nested_ids:
        for item in prepared:
            item["slots"] = [
                {
                    **slot,
                    "command": nested_ids.get(slot["command"], slot["command"]),
                }
                for slot in item["slots"]
            ]
    return prepared


def _register_keymap(keyconfig, menu_config, menu_id: str):
    prefs = get_preferences()
    key_type = normalize_key_event(menu_config.key)
    if not key_type:
        return f"{menu_config.name}: {t(prefs, 'invalid_key')}"
    if is_unsafe_plain_shortcut(
        key_type,
        menu_config.ctrl,
        menu_config.shift,
        menu_config.alt,
        menu_config.oskey,
    ):
        return f"{menu_config.name}: {t(prefs, 'shortcut_requires_modifier')}"

    registered = []
    try:
        for keymap_name, space_type, region_type in keymap_tuples(menu_config):
            if is_radial(menu_config) and space_type not in {"VIEW_3D", "EMPTY"}:
                raise ValueError("The experimental ring requires a 3D View shortcut")
            keymap = keyconfig.keymaps.get(keymap_name)
            if keymap is None:
                keymap = keyconfig.keymaps.new(
                    name=keymap_name,
                    space_type=space_type,
                    region_type=region_type,
                )

            keymap_item = keymap.keymap_items.new(
                "pie_customizer.radial_menu" if is_radial(menu_config) else "wm.call_menu_pie",
                key_type,
                menu_config.event_value,
                ctrl=menu_config.ctrl,
                shift=menu_config.shift,
                alt=menu_config.alt,
                oskey=menu_config.oskey,
            )
            if is_radial(menu_config):
                keymap_item.properties.menu_uid = menu_config.uid
            else:
                keymap_item.properties.name = menu_id
            keymap_item.active = True
            registered.append((keymap, keymap_item))
    except Exception as exc:
        for keymap, keymap_item in reversed(registered):
            try:
                keymap.keymap_items.remove(keymap_item)
            except Exception:
                LOGGER.debug(
                    "Shortcut rollback could not remove a keymap item",
                    exc_info=True,
                )
        message = f"{menu_config.name}: {t(prefs, 'keymap_failed')}: {exc}"
        LOGGER.exception("Failed to register shortcut for %s", menu_id)
        return message

    _dynamic_keymaps.extend(registered)

    return None


def _make_menu_draw(menu_uid: str):
    def draw(self, context):
        prefs = get_preferences(context)
        menu_config = _find_menu_by_uid(prefs, menu_uid) if prefs else None
        if menu_config is None:
            self.layout.label(text=t(prefs, "pie_not_found"), icon="ERROR")
            return
        draw_navigated_pie(self.layout, menu_config, context, (menu_uid,))

    return draw


def draw_navigated_pie(layout, menu, context, route):
    from .navigation import back_position, route_json
    prefs = get_preferences(context)
    _ensure_slots(menu)
    pie = layout.menu_pie()
    parent = _find_menu_by_uid(prefs, route[-2]) if len(route) > 1 else None
    parent_id = menu_id_for(parent) if parent is not None else ""
    position = back_position(menu.slots[:8], parent_id) if parent is not None else None

    def back(row):
        row.operator_context = "INVOKE_DEFAULT"
        op = row.operator("pie_customizer.open_pie", text=t(prefs, "navigation_back"), icon="BACK")
        op.menu_id, op.navigation_path = parent_id, route_json(route)

    for index, slot in enumerate(menu.slots[:8]):
        if index == position:
            back(pie)
        elif index == 7 and position == -1:
            column = pie.column(align=True)
            _draw_slot(column, slot, context, route)
            back(column.row())
        else:
            _draw_slot(pie, slot, context, route)


def _make_menu_poll(menu_uid: str):
    def poll(_cls, context):
        prefs = get_preferences(context)
        menu_config = _find_menu_by_uid(prefs, menu_uid) if prefs else None
        return menu_config is not None and menu_matches_context(menu_config, context)

    return poll


def _make_menu_list_draw(menu_uid: str):
    def draw(self, context):
        prefs = get_preferences(context)
        menu_config = _find_menu_by_uid(prefs, menu_uid) if prefs else None
        if menu_config is None:
            self.layout.label(text=t(prefs, "pie_not_found"), icon="ERROR")
            return
        draw_menu_as_list(self.layout, menu_config, context)

    return draw


def _draw_slot(layout, slot, context, route=()):
    if not slot.enabled or slot.slot_type == "SEPARATOR":
        layout.separator()
        return

    icon_kwargs = icon_draw_kwargs(
        slot.icon,
        getattr(slot, "tool_icon", ""),
    )
    prefs = get_preferences(context)
    label = slot.label or slot.command or t(prefs, "label")

    if slot.slot_type == "OPERATOR":
        try:
            parsed = parse_operator_command(normalize_operator_command(slot.command))
            layout.operator_context = slot.operator_context
            if brush_action_label(parsed.operator_id, parsed.kwargs):
                operator = layout.operator(
                    "pie_customizer.run_action",
                    text=label,
                    **icon_kwargs,
                )
                operator.action_type = "OPERATOR"
                operator.command = slot.command
                operator.operator_context = slot.operator_context
                operator.tooltip = brush_action_description(slot.command)
                return
            operator = layout.operator(parsed.operator_id, text=label,
                                       depress=slot_is_active(slot, context, parsed), **icon_kwargs)
            for name, value in parsed.kwargs.items():
                setattr(operator, name, value)
            return
        except Exception:
            operator = layout.operator(
                "pie_customizer.run_action",
                text=label,
                **icon_kwargs,
            )
            operator.action_type = "OPERATOR"
            operator.command = slot.command
            operator.operator_context = slot.operator_context
            return

    if slot.slot_type == "PIE":
        layout.operator_context = "INVOKE_DEFAULT"
        operator = layout.operator("pie_customizer.open_pie", text=label, **icon_kwargs)
        operator.menu_id = slot.command.strip()
        if route:
            from .navigation import route_json
            operator.navigation_path = route_json(route)
        return

    if slot.slot_type == "PANEL":
        layout.operator_context = "INVOKE_DEFAULT"
        operator = layout.operator("pie_customizer.open_panel", text=label, **icon_kwargs)
        operator.panel_id = slot.command.strip()
        return

    if slot.slot_type == "MENU":
        menu_id = slot.command.strip()
        nested_menu = menu_config_for_id(prefs, menu_id)
        nested_list_id = list_menu_id_for(nested_menu) if nested_menu is not None else ""
        if nested_menu is not None and nested_menu.enabled and hasattr(bpy.types, nested_list_id):
            layout.menu(nested_list_id, text=label, **icon_kwargs)
        elif menu_id and hasattr(bpy.types, menu_id):
            layout.menu(menu_id, text=label, **icon_kwargs)
        else:
            layout.label(text=label, icon="ERROR")
        return

    operator = layout.operator(
        "pie_customizer.run_action",
        text=label,
        depress=slot_is_active(slot, context),
        **icon_kwargs,
    )
    operator.action_type = slot.slot_type
    operator.command = slot.command
    operator.operator_context = slot.operator_context
    operator.context_space_type = slot.context_space_type


def _property_is_active(path, context, value=None, has_value=False):
    """Read supported RNA state without invoking an operator or writing data."""
    path = validate_property_path(path)
    path = _LEGACY_PROPERTY_PATHS.get(path, path)
    owner, attribute = _resolve_property_owner(path, context)
    prop = _rna_property_descriptor(owner, attribute)
    if prop is None or prop.type not in {"BOOLEAN", "ENUM"} or getattr(prop, "is_array", False):
        return False
    current = getattr(owner, attribute)
    if not has_value:
        return prop.type == "BOOLEAN" and current is True
    if prop.type == "BOOLEAN":
        return isinstance(value, bool) and current == value
    return isinstance(value, (str, set)) and current == value


def slot_is_active(slot, context, parsed=None):
    """Recognize explicit stateful actions; unknown commands stay unhighlighted.

    Read on every menu draw so external shortcuts and changes in another editor
    never leave a cached selection behind. Do not infer state from button labels.
    """
    if not slot.enabled:
        return False
    try:
        if slot.slot_type == "PROPERTY":
            required = getattr(slot, "context_space_type", "")
            if required and getattr(context.space_data, "type", "") != required:
                return False
            prop = parse_property_command(slot.command)
            return _property_is_active(prop.path, context, prop.value, prop.has_value)
        if slot.slot_type != "OPERATOR":
            return False
        parsed = parsed or parse_operator_command(normalize_operator_command(slot.command))
        op, args = parsed.operator_id, parsed.kwargs
        if op == "object.mode_set":
            obj = context.active_object
            return obj is not None and obj.mode == args.get("mode", "OBJECT")
        mode_toggles = {
            "object.editmode_toggle": "EDIT",
            "object.posemode_toggle": "POSE",
            "sculpt.sculptmode_toggle": "SCULPT",
            "paint.vertex_paint_toggle": "VERTEX_PAINT",
            "paint.weight_paint_toggle": "WEIGHT_PAINT",
            "paint.texture_paint_toggle": "TEXTURE_PAINT",
        }
        if op in mode_toggles:
            obj = context.active_object
            return obj is not None and obj.mode == mode_toggles[op]
        if op in {"wm.context_toggle", "wm.context_set_boolean", "wm.context_set_enum"}:
            path = "context." + args.get("data_path", "")
            if op == "wm.context_toggle":
                return _property_is_active(path, context)
            if "value" in args:
                return _property_is_active(path, context, args["value"], True)
        if op == "view3d.toggle_xray" and context.space_data.type == "VIEW_3D":
            view, obj = context.space_data, context.active_object
            mode = obj.mode if obj is not None else "OBJECT"
            if mode == "POSE" or (mode == "WEIGHT_PAINT" and context.pose_object is not None):
                return bool(view.overlay.show_xray_bone)
            if view.shading.type == "WIREFRAME":
                return bool(view.shading.show_xray_wireframe)
            return bool(view.shading.show_xray)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError):
        # Missing objects, editor-specific paths and unsupported imported actions
        # must not prevent the rest of a menu from being drawn.
        return False
    return False


def draw_menu_as_list(layout, menu_config, context):
    prefs = get_preferences(context)
    _ensure_slots(menu_config)
    visible_slots = tuple(
        slot
        for slot in menu_config.slots[:slot_count(menu_config)]
        if slot.enabled and slot.slot_type != "SEPARATOR"
    )
    if not visible_slots:
        layout.label(text=t(prefs, "nested_menu_no_actions"), icon="INFO")
        return

    column = layout.column(align=True)
    for slot in visible_slots:
        _draw_slot(column, slot, context)


def _resolve_property_owner(path: str, context):
    """Resolve an allow-listed path through Blender RNA pointer properties."""

    normalized = validate_property_path(path)
    parts = normalized.split(".")
    target = getattr(context, parts[1], None)
    if target is None:
        raise ValueError(f"Property owner {'.'.join(parts[:2])!r} is unavailable")

    for component in parts[2:-1]:
        match = _PROPERTY_COMPONENT_RE.fullmatch(component)
        if match is None:
            raise ValueError(f"Invalid property path component: {component!r}")
        attribute = match.group("name")
        descriptor = _rna_property_descriptor(target, attribute)
        expected_type = "COLLECTION" if match.group("index") is not None else "POINTER"
        if descriptor is None or getattr(descriptor, "type", "") != expected_type:
            raise ValueError(
                f"Property path component {attribute!r} is not an RNA {expected_type.lower()}"
            )
        target = getattr(target, attribute)
        if match.group("index") is not None:
            try:
                target = target[0]
            except (IndexError, KeyError, TypeError) as exc:
                raise ValueError(f"Property collection {attribute!r} is empty") from exc
        if target is None:
            raise ValueError(f"Property path component {attribute!r} is unavailable")

    return target, parts[-1]


def _rna_property_descriptor(owner, attribute: str):
    rna = getattr(owner, "bl_rna", None)
    properties = getattr(rna, "properties", None)
    if properties is None:
        return None
    try:
        return properties.get(attribute)
    except (AttributeError, KeyError, TypeError):
        return None


def _validate_writable_rna_property(owner, attribute: str):
    """Reject Python attributes, pointers, collections, and read-only RNA."""

    descriptor = _rna_property_descriptor(owner, attribute)
    if descriptor is None:
        raise ValueError(f"Unknown Blender property: {attribute!r}")
    property_type = getattr(descriptor, "type", "")
    if property_type not in SUPPORTED_RNA_PROPERTY_TYPES:
        raise ValueError(f"Unsupported Blender property type: {property_type or 'unknown'}")
    if bool(getattr(descriptor, "is_readonly", False)):
        raise ValueError(f"Blender property {attribute!r} is read-only")
    return descriptor


def safe_icon(icon_name: str) -> str:
    icon = (icon_name or "NONE").strip().upper() or "NONE"
    if icon == "NONE":
        return icon
    if icon in _get_builtin_icon_names():
        return icon
    return "NONE"


def builtin_icon_names() -> tuple[str, ...]:
    """Return Blender's public built-in UI icon identifiers in a stable order."""

    names = _get_builtin_icon_names()
    return (
        "NONE",
        *(
            sorted(
                name
                for name in names
                if name
                not in {
                    "NONE",
                    "BLANK1",
                    "COLORSET_17_VEC",
                    "COLORSET_18_VEC",
                    "COLORSET_19_VEC",
                    "COLORSET_20_VEC",
                }
                and "BLENDER" not in name
            )
        ),
    )


def _get_builtin_icon_names() -> set[str]:
    global _builtin_icon_names
    if _builtin_icon_names is None:
        try:
            parameter = bpy.types.UILayout.bl_rna.functions["operator"].parameters["icon"]
            _builtin_icon_names = {item.identifier for item in parameter.enum_items}
        except Exception:
            _builtin_icon_names = {"NONE"}
    return _builtin_icon_names


def _find_menu_by_uid(prefs, uid: str):
    for menu in prefs.pie_menus:
        if menu.uid == uid:
            return menu
    return None


def _ensure_menu_uid(menu_config):
    if not menu_config.uid:
        menu_config.uid = _new_uid()


def _ensure_slots(menu_config):
    while len(menu_config.slots) < slot_count(menu_config):
        menu_config.slots.add()
    # Retain extra actions when switching back to native mode.
    # They become visible again when the twelve-button ring is selected.


def _new_uid() -> str:
    return uuid.uuid4().hex
