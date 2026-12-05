"""Track menu registration state without treating editor navigation as edits.

This is a registration baseline, not a draft buffer. Existing Blender menus
read their slots live; applying refreshes menu classes and keyboard shortcuts.
"""

from __future__ import annotations


MENU_CONFIGURATION_FIELDS = (
    ("uid", ""),
    ("display_mode", "NATIVE"),
    ("enabled", True),
    ("name", ""),
    ("mode_filter_enabled", False),
    ("keymap_context", "VIEW_3D"),
    ("custom_keymap_name", "3D View"),
    ("custom_space_type", "VIEW_3D"),
    ("custom_region_type", "WINDOW"),
    ("key", ""),
    ("event_value", "PRESS"),
    ("ctrl", False),
    ("shift", False),
    ("alt", False),
    ("oskey", False),
)

SLOT_CONFIGURATION_FIELDS = (
    ("enabled", False),
    ("label", ""),
    ("icon", "NONE"),
    ("tool_icon", ""),
    ("slot_type", "SEPARATOR"),
    ("command", ""),
    ("context_space_type", ""),
    ("operator_context", "INVOKE_DEFAULT"),
    ("radial_visible", False),
)


def menu_configuration_signature(prefs) -> tuple:
    """Capture semantic configuration as immutable tuples, without JSON/RNA IDs.

    Explicit fields keep UI selection, search, favorites and hierarchy caches
    out of pending state. Tuples also work with Blender preference proxies and
    avoid allocating export dictionaries or evaluating commands on every draw.
    """

    return tuple(
        (
            *(getattr(menu, name, default) for name, default in MENU_CONFIGURATION_FIELDS),
            tuple(sorted(getattr(menu, "allowed_modes", ()))),
            tuple(
                tuple(
                    getattr(slot, name, default)
                    for name, default in SLOT_CONFIGURATION_FIELDS
                )
                for slot in getattr(menu, "slots", ())
            ),
        )
        for menu in getattr(prefs, "pie_menus", ())
    )


class MenuApplicationState:
    """Remember only a successfully registered configuration for this session."""

    def __init__(self):
        self._applied_signature = None

    def reset(self):
        """Invalidate after unregistering or attempting a failed rebuild."""
        self._applied_signature = None

    def mark_applied(self, prefs):
        if prefs is not None:
            self._applied_signature = menu_configuration_signature(prefs)

    def has_pending_changes(self, prefs) -> bool:
        if prefs is None:
            return False
        return menu_configuration_signature(prefs) != self._applied_signature

    def has_applied_configuration(self, prefs) -> bool:
        return (
            prefs is not None
            and self._applied_signature is not None
            and not self.has_pending_changes(prefs)
        )
