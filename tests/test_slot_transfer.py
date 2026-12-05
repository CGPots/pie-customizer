import unittest
from types import SimpleNamespace

from pie_customizer.slot_transfer import (
    SLOT_DEFAULTS,
    TransferError,
    commit_transfer,
    plan_transfer,
    record_can_undo,
    slot_state,
    undo_transfer,
)


def make_slot(**values):
    return SimpleNamespace(**(SLOT_DEFAULTS | values))


def make_menu(uid):
    return SimpleNamespace(uid=uid, name=uid, slots=[make_slot() for _ in range(8)])


class SlotTransferTest(unittest.TestCase):
    def setUp(self):
        self.source = make_menu("source")
        self.destination = make_menu("destination")
        self.menus = [self.source, self.destination]
        self.source.slots[0] = make_slot(
            enabled=False, label="My custom bevel", icon="HEART", tool_icon="ops.mesh.bevel",
            slot_type="OPERATOR", command="mesh.bevel(offset=0.125, segments=4)",
            context_space_type="VIEW_3D", operator_context="EXEC_DEFAULT",
        )
        self.original = slot_state(self.source.slots[0])

    def plan(self, operation="COPY", **kwargs):
        options = dict(
            source_uid="source", source_position="0", destination_uid="destination",
            destination_position="3", replace_existing=False,
        )
        options.update(kwargs)
        return plan_transfer(self.menus, operation, **options)

    def test_planning_does_not_mutate(self):
        self.plan("MOVE")
        self.assertEqual(slot_state(self.source.slots[0]), self.original)
        self.assertEqual(slot_state(self.destination.slots[3]), SLOT_DEFAULTS)

    def test_copy_preserves_every_field_and_disabled_state(self):
        record = self.plan()
        commit_transfer(self.menus, record)
        self.assertEqual(slot_state(self.destination.slots[3]), self.original)
        self.assertEqual(slot_state(self.source.slots[0]), self.original)

    def test_move_clears_all_source_fields(self):
        commit_transfer(self.menus, self.plan("MOVE"))
        self.assertEqual(slot_state(self.source.slots[0]), SLOT_DEFAULTS)
        self.assertEqual(slot_state(self.destination.slots[3]), self.original)

    def test_swap_preserves_distinct_complete_actions(self):
        target = make_slot(enabled=True, label="A property", icon="MOD_MIRROR",
                           slot_type="PROPERTY", command="context.object.hide_viewport = True")
        self.destination.slots[3] = target
        target_before = slot_state(target)
        commit_transfer(self.menus, self.plan("SWAP"))
        self.assertEqual(slot_state(self.source.slots[0]), target_before)
        self.assertEqual(slot_state(self.destination.slots[3]), self.original)

    def test_swap_with_empty_slot_works(self):
        commit_transfer(self.menus, self.plan("SWAP"))
        self.assertEqual(slot_state(self.source.slots[0]), SLOT_DEFAULTS)
        self.assertEqual(slot_state(self.destination.slots[3]), self.original)

    def test_nested_menu_action_copied_without_execution(self):
        self.source.slots[0] = make_slot(slot_type="MENU", command="PC_MT_child_uid", enabled=True)
        commit_transfer(self.menus, self.plan())
        self.assertEqual(self.destination.slots[3].command, "PC_MT_child_uid")
        self.assertEqual(self.destination.slots[3].slot_type, "MENU")

    def test_native_submenu_cannot_be_copied_or_moved_into_itself(self):
        identifiers = {"destination": ("PC_MT_custom_pie_destination", "PC_MT_custom_list_destination")}
        for command in identifiers["destination"]:
            self.source.slots[0] = make_slot(slot_type="MENU", command=command, enabled=False)
            for operation in ("COPY", "MOVE", "SWAP"):
                with self.subTest(command=command, operation=operation), self.assertRaisesRegex(
                    TransferError, "slot_transfer_self_reference",
                ):
                    self.plan(operation, menu_identifiers=identifiers)

    def test_swap_cannot_create_a_self_reference_in_source(self):
        self.destination.slots[3] = make_slot(slot_type="MENU", command="PC_MT_custom_pie_source")
        with self.assertRaisesRegex(TransferError, "slot_transfer_self_reference"):
            self.plan("SWAP", menu_identifiers={"source": ("PC_MT_custom_pie_source",)})

    def test_external_blender_menu_is_not_rejected(self):
        self.source.slots[0] = make_slot(slot_type="MENU", command="VIEW3D_MT_transform", enabled=True)
        record = self.plan(menu_identifiers={"destination": ("PC_MT_custom_pie_destination",)})
        commit_transfer(self.menus, record)
        self.assertEqual(self.destination.slots[3].command, "VIEW3D_MT_transform")

    def test_occupied_copy_and_move_require_confirmation_even_if_disabled(self):
        self.destination.slots[3] = make_slot(slot_type="OPERATOR", command="object.delete()")
        for operation in ("COPY", "MOVE"):
            with self.subTest(operation=operation), self.assertRaisesRegex(
                TransferError, "quick_add_replace_required",
            ):
                self.plan(operation)
        commit_transfer(self.menus, self.plan(replace_existing=True))
        self.assertEqual(slot_state(self.destination.slots[3]), self.original)

    def test_same_target_rejected_including_alternate_integer_spelling(self):
        with self.assertRaisesRegex(TransferError, "slot_transfer_same"):
            self.plan(destination_uid="source", destination_position="00")

    def test_unassigned_source_rejected(self):
        with self.assertRaisesRegex(TransferError, "slot_transfer_empty"):
            self.plan(source_position="1")

    def test_missing_and_invalid_targets_rejected(self):
        for position in ("8", "-1", "not a position"):
            with self.subTest(position=position), self.assertRaises(TransferError):
                self.plan(destination_position=position)
        with self.assertRaises(TransferError):
            self.plan(destination_uid="deleted")
        self.menus.append(make_menu("destination"))
        with self.assertRaises(TransferError):
            self.plan()

    def test_reordered_menu_collection_uses_uid(self):
        record = self.plan("MOVE")
        self.menus.reverse()
        commit_transfer(self.menus, record)
        self.assertEqual(slot_state(self.destination.slots[3]), self.original)

    def test_pending_plan_does_not_overwrite_newer_edits(self):
        record = self.plan()
        self.destination.slots[3].label = "Edited afterwards"
        with self.assertRaisesRegex(TransferError, "slot_transfer_changed"):
            commit_transfer(self.menus, record)
        self.assertEqual(self.destination.slots[3].label, "Edited afterwards")

    def test_undo_restores_replaced_action_and_source(self):
        self.destination.slots[3] = make_slot(label="Existing", enabled=True,
                                             slot_type="OPERATOR", command="object.delete()")
        target_before = slot_state(self.destination.slots[3])
        record = self.plan("MOVE", replace_existing=True)
        commit_transfer(self.menus, record)
        self.assertTrue(record_can_undo(self.menus, record))
        undo_transfer(self.menus, record)
        self.assertEqual(slot_state(self.source.slots[0]), self.original)
        self.assertEqual(slot_state(self.destination.slots[3]), target_before)

    def test_undo_rejects_changed_source_or_target(self):
        record = self.plan()
        commit_transfer(self.menus, record)
        self.source.slots[0].icon = "MESH_CUBE"
        self.assertFalse(record_can_undo(self.menus, record))
        with self.assertRaisesRegex(TransferError, "slot_transfer_undo_unavailable"):
            undo_transfer(self.menus, record)
        self.source.slots[0].icon = self.original["icon"]
        self.destination.slots[3].label = "New edit"
        self.assertFalse(record_can_undo(self.menus, record))

    def test_undo_rejects_deleted_menu_but_allows_unrelated_edits(self):
        record = self.plan()
        commit_transfer(self.menus, record)
        self.source.slots[6].label = "Unrelated"
        self.assertTrue(record_can_undo(self.menus, record))
        self.menus.remove(self.destination)
        self.assertFalse(record_can_undo(self.menus, record))

    def test_partial_write_failure_restores_both_actions(self):
        class FailOnce(SimpleNamespace):
            def __setattr__(self, name, value):
                if name == "command" and value != "" and getattr(self, "fail_once", False):
                    object.__setattr__(self, "fail_once", False)
                    raise RuntimeError("simulated RNA write failure")
                super().__setattr__(name, value)

        self.destination.slots[3] = FailOnce(**SLOT_DEFAULTS, fail_once=True)
        record = self.plan("MOVE")
        with self.assertRaisesRegex(TransferError, "slot_transfer_failed"):
            commit_transfer(self.menus, record)
        self.assertEqual(slot_state(self.source.slots[0]), self.original)
        self.assertEqual(slot_state(self.destination.slots[3]), SLOT_DEFAULTS)


if __name__ == "__main__":
    unittest.main()
