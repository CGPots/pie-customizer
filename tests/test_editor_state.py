import copy
import unittest
from types import SimpleNamespace

from pie_customizer.editor_state import (
    MENU_CONFIGURATION_FIELDS,
    SLOT_CONFIGURATION_FIELDS,
    MenuApplicationState,
    menu_configuration_signature,
)


def configuration():
    slot = SimpleNamespace(**dict(SLOT_CONFIGURATION_FIELDS))
    slot.enabled = True
    slot.slot_type = "OPERATOR"
    slot.command = "mesh.bevel(offset=0.1)"
    slot.label = "My Bevel"
    slot.icon = "MOD_BEVEL"
    slot.tool_icon = "ops.mesh.bevel"
    menu = SimpleNamespace(**dict(MENU_CONFIGURATION_FIELDS))
    menu.uid = "editor-test"
    menu.name = "Modeling"
    menu.allowed_modes = {"EDIT_MESH", "OBJECT"}
    menu.active_slot_position = "0"
    menu.slots = [copy.deepcopy(slot) for _ in range(8)]
    return SimpleNamespace(pie_menus=[menu], active_menu_index=0)


class EditorStateTest(unittest.TestCase):
    def test_initial_apply_and_reset(self):
        prefs = configuration()
        state = MenuApplicationState()
        self.assertTrue(state.has_pending_changes(prefs))
        self.assertFalse(state.has_applied_configuration(prefs))
        state.mark_applied(prefs)
        self.assertFalse(state.has_pending_changes(prefs))
        self.assertTrue(state.has_applied_configuration(prefs))
        state.reset()
        self.assertTrue(state.has_pending_changes(prefs))
        self.assertFalse(state.has_applied_configuration(prefs))

    def test_navigation_and_catalogue_do_not_mark_pending(self):
        prefs = configuration()
        state = MenuApplicationState()
        state.mark_applied(prefs)
        prefs.active_menu_index = 9
        prefs.active_hierarchy_index = 2
        prefs.command_search = "bevel"
        prefs.catalog_mode = "FAVORITES"
        prefs.catalog_group = "ALL"
        prefs.catalog_page = 7
        prefs.language = "RU"
        prefs.pie_menus[0].active_slot_position = "5"
        self.assertFalse(state.has_pending_changes(prefs))

    def test_every_exported_menu_field_marks_pending(self):
        for field, default in MENU_CONFIGURATION_FIELDS:
            with self.subTest(field=field):
                prefs = configuration()
                state = MenuApplicationState()
                state.mark_applied(prefs)
                value = not default if isinstance(default, bool) else f"{default}-changed"
                setattr(prefs.pie_menus[0], field, value)
                self.assertTrue(state.has_pending_changes(prefs))
                self.assertFalse(state.has_applied_configuration(prefs))

    def test_every_exported_slot_field_marks_pending(self):
        for field, default in SLOT_CONFIGURATION_FIELDS:
            with self.subTest(field=field):
                prefs = configuration()
                state = MenuApplicationState()
                state.mark_applied(prefs)
                slot = prefs.pie_menus[0].slots[0]
                value = getattr(slot, field)
                setattr(slot, field, not value if isinstance(value, bool) else f"{value}-changed")
                self.assertTrue(state.has_pending_changes(prefs))

    def test_modes_are_order_independent_but_changes_are_detected(self):
        prefs = configuration()
        state = MenuApplicationState()
        state.mark_applied(prefs)
        prefs.pie_menus[0].allowed_modes = ["OBJECT", "EDIT_MESH"]
        self.assertFalse(state.has_pending_changes(prefs))
        prefs.pie_menus[0].allowed_modes = {"SCULPT"}
        self.assertTrue(state.has_pending_changes(prefs))

    def test_edits_can_be_reverted_to_last_applied_values(self):
        prefs = configuration()
        state = MenuApplicationState()
        state.mark_applied(prefs)
        slot = prefs.pie_menus[0].slots[0]
        original = slot.command
        slot.command = "mesh.subdivide()"
        self.assertTrue(state.has_pending_changes(prefs))
        slot.command = original
        self.assertFalse(state.has_pending_changes(prefs))

    def test_baseline_is_detached_from_mutable_configuration(self):
        prefs = configuration()
        before = menu_configuration_signature(prefs)
        prefs.pie_menus[0].slots[0].label = "Changed"
        prefs.pie_menus[0].allowed_modes.add("SCULPT")
        self.assertNotEqual(before, menu_configuration_signature(prefs))

    def test_menu_add_remove_reorder_and_slot_reorder(self):
        prefs = configuration()
        state = MenuApplicationState()
        state.mark_applied(prefs)
        second = copy.deepcopy(prefs.pie_menus[0])
        second.uid = "second"
        prefs.pie_menus.append(second)
        self.assertTrue(state.has_pending_changes(prefs))
        state.mark_applied(prefs)
        prefs.pie_menus.reverse()
        self.assertTrue(state.has_pending_changes(prefs))
        state.mark_applied(prefs)
        prefs.pie_menus.pop()
        self.assertTrue(state.has_pending_changes(prefs))
        first_slot = prefs.pie_menus[0].slots[0]
        first_slot.label = "Distinct"
        state.mark_applied(prefs)
        prefs.pie_menus[0].slots.reverse()
        self.assertTrue(state.has_pending_changes(prefs))

    def test_proxy_reads_same_config_without_rna_identity(self):
        prefs = configuration()
        state = MenuApplicationState()
        state.mark_applied(prefs)

        class Proxy:
            def __getattr__(self, name):
                return getattr(prefs, name)

        self.assertTrue(state.has_applied_configuration(Proxy()))

    def test_missing_preferences_and_empty_applied_configuration(self):
        state = MenuApplicationState()
        self.assertFalse(state.has_pending_changes(None))
        self.assertFalse(state.has_applied_configuration(None))
        state.mark_applied(None)
        prefs = SimpleNamespace(pie_menus=[])
        self.assertTrue(state.has_pending_changes(prefs))
        state.mark_applied(prefs)
        self.assertTrue(state.has_applied_configuration(prefs))


if __name__ == "__main__":
    unittest.main()
