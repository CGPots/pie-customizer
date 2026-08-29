import unittest

from pie_customizer.preset import normalize_preset_items


class PresetShortcutEventTests(unittest.TestCase):
    def test_toolbar_icon_handle_is_preserved_for_runtime_validation(self):
        menus = normalize_preset_items(
            [
                {
                    "name": "Toolbar",
                    "slots": [
                        {
                            "slot_type": "OPERATOR",
                            "command": "wm.tool_set_by_id(name='builtin.inset_faces')",
                            "tool_icon": "ops.mesh.inset",
                        }
                    ],
                }
            ]
        )
        self.assertEqual(menus[0]["slots"][0]["tool_icon"], "ops.mesh.inset")

    def test_legacy_preset_defaults_to_3d_view(self):
        menus = normalize_preset_items([{"name": "Legacy", "slots": []}])
        self.assertEqual(menus[0]["keymap_context"], "VIEW_3D")

    def test_combined_3d_and_node_editor_context_is_accepted(self):
        menus = normalize_preset_items(
            [
                {
                    "name": "Shared Editors",
                    "keymap_context": "VIEW_3D_NODE_EDITOR",
                    "slots": [],
                }
            ]
        )
        self.assertEqual(
            menus[0]["keymap_context"],
            "VIEW_3D_NODE_EDITOR",
        )

    def test_legacy_preset_defaults_to_press(self):
        menus = normalize_preset_items([{"name": "Legacy", "slots": []}])
        self.assertEqual(menus[0]["event_value"], "PRESS")

    def test_all_shortcut_event_types_round_trip_through_validation(self):
        event_values = ("PRESS", "RELEASE", "CLICK", "DOUBLE_CLICK", "CLICK_DRAG")
        menus = normalize_preset_items(
            [
                {"name": event_value, "event_value": event_value, "slots": []}
                for event_value in event_values
            ]
        )
        self.assertEqual(
            [menu["event_value"] for menu in menus],
            list(event_values),
        )

    def test_drag_label_is_imported_as_blender_click_drag_value(self):
        menus = normalize_preset_items(
            [{"name": "Drag", "event_value": "DRAG", "slots": []}]
        )
        self.assertEqual(menus[0]["event_value"], "CLICK_DRAG")

    def test_unknown_shortcut_event_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "event_value"):
            normalize_preset_items(
                [{"name": "Invalid", "event_value": "HOLD", "slots": []}]
            )

    def test_import_rejects_property_actions_outside_safe_context_roots(self):
        with self.assertRaisesRegex(ValueError, r"slots\[0\]\.command"):
            normalize_preset_items(
                [
                    {
                        "name": "Unsafe",
                        "slots": [
                            {
                                "slot_type": "PROPERTY",
                                "command": (
                                    "context.preferences.filepaths."
                                    "use_scripts_auto_execute = True"
                                ),
                            }
                        ],
                    }
                ]
            )

    def test_import_accepts_supported_property_action(self):
        menus = normalize_preset_items(
            [
                {
                    "name": "Safe",
                    "slots": [
                        {
                            "slot_type": "PROPERTY",
                            "command": "context.space_data.overlay.show_overlays",
                        }
                    ],
                }
            ]
        )
        self.assertEqual(
            menus[0]["slots"][0]["command"],
            "context.space_data.overlay.show_overlays",
        )


if __name__ == "__main__":
    unittest.main()
