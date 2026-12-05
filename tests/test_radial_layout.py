"""Geometry, preservation and transfer regressions for twelve-position menus."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from pie_customizer.radial_layout import (RADIAL_ORDER, button_rects, fit_buttons,
    hit_button, layout_bounds, radial_preferences_rows)
from pie_customizer.preset import normalize_preset_items
from pie_customizer.slot_transfer import SLOT_DEFAULTS, commit_transfer, plan_transfer, undo_transfer


class RadialLayoutTests(unittest.TestCase):
    def test_sparse_counts_preserve_ids_and_do_not_overlap(self):
        # Leave a gap in the stored positions instead of testing only a prefix.
        order = (0, 3, 5, 6, 8, 10, 11, 1, 2, 4, 7, 9)
        for count in range(13):
            indices = sorted(order[:count])
            menu = SimpleNamespace(slots=[SimpleNamespace(**SLOT_DEFAULTS) for _ in range(12)])
            for i in indices:
                menu.slots[RADIAL_ORDER[i]].radial_visible = True
            rows = radial_preferences_rows(menu)
            shown = [pos for row in rows for _, pos in row if isinstance(pos, int)]
            self.assertCountEqual(shown, [RADIAL_ORDER[i] for i in indices])
            self.assertEqual(sum(pos == 'ADD' for row in rows for _, pos in row), 1)
            for row in rows:
                self.assertAlmostEqual(sum(width for width, _ in row), 1)
                self.assertTrue(all(width > 0 for width, _ in row))
            for widths in ([80] * 12, [184] * 12, [80 + i * 9 for i in range(12)]):
                rectangles = button_rects((500, 400), 1, widths, indices)
                for i, a in enumerate(rectangles):
                    if i not in indices:
                        self.assertEqual(a, (0, 0, 0, 0))
                        continue
                    self.assertEqual(hit_button(rectangles,
                        ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)), i)
                    for j in indices:
                        if i >= j:
                            continue
                        b = rectangles[j]
                        self.assertFalse(a[0] < b[2] and a[2] > b[0]
                            and a[1] < b[3] and a[3] > b[1], (count, i, j))
                self.assertIsNone(hit_button(rectangles, (0, 0)))

    def test_all_button_centers_and_native_cardinals(self):
        rectangles = button_rects((350, 400), 1, [120] * 12)
        for i, (left, bottom, right, top) in enumerate(rectangles):
            self.assertEqual(hit_button(rectangles, ((left + right) / 2, (bottom + top) / 2), 5), i)
        self.assertEqual([RADIAL_ORDER[i] for i in (0, 3, 6, 9)], [3, 1, 2, 0])

    def test_center_gaps_and_rounded_corners_do_not_select(self):
        rectangles = button_rects((0, 0), 1, [120] * 12)
        self.assertIsNone(hit_button(rectangles, (0, 0), 5))
        self.assertIsNone(hit_button(rectangles, (65, 120), 5))
        left, bottom, right, top = rectangles[0]
        self.assertIsNone(hit_button(rectangles, (left, top), 5))
        self.assertEqual(hit_button(rectangles, ((left + right) / 2, top - 1), 5), 0)
        self.assertIsNone(hit_button(rectangles, (right + 1, (top + bottom) / 2), 5))

    def test_long_labels_do_not_overlap(self):
        for widths in ([80] * 12, [184] * 12, [96 + i * 8 for i in range(12)]):
            rectangles = button_rects((0, 0), 1, widths)
            for i, a in enumerate(rectangles):
                for b in rectangles[i + 1:]:
                    self.assertFalse(a[0] < b[2] and a[2] > b[0]
                                     and a[1] < b[3] and a[3] > b[1], (a, b))

    def test_small_viewport_and_edges(self):
        self.assertIsNone(fit_buttons(200, 180, (10, 10), [184] * 12))
        for widths in ([80] * 12, [184] * 12):
            for cursor in ((0, 0), (1200, 800), (500, 400)):
                _, scale, rectangles = fit_buttons(1200, 800, cursor, widths, 2)
                left, bottom, right, top = layout_bounds(rectangles)
                self.assertGreaterEqual(left, 0)
                self.assertLessEqual(right, 1200)
                self.assertGreaterEqual(bottom - 58 * scale, 0)
                self.assertLessEqual(top, 800)

    def test_preset_retains_twelve_slots_in_both_modes(self):
        for mode in ('RADIAL_12', 'NATIVE'):
            source = dict(display_mode=mode, slots=[dict(label=str(i)) for i in range(12)])
            menu = normalize_preset_items([source])[0]
            self.assertEqual(menu['display_mode'], mode)
            self.assertEqual([s['label'] for s in menu['slots']], [str(i) for i in range(12)])
        self.assertEqual(normalize_preset_items([dict(slots=[])])[0]['display_mode'], 'NATIVE')
        with self.assertRaisesRegex(ValueError, 'display_mode'):
            normalize_preset_items([dict(display_mode='invalid')])

    @patch("pie_customizer.radial_layout.EXPERIMENTAL_ENABLED", True)
    def test_transfer_twelfth_slot_to_native_and_undo(self):
        radial = SimpleNamespace(uid='ring', display_mode='RADIAL_12',
            slots=[SimpleNamespace(**SLOT_DEFAULTS) for _ in range(12)])
        native = SimpleNamespace(uid='native', display_mode='NATIVE',
            slots=[SimpleNamespace(**SLOT_DEFAULTS) for _ in range(8)])
        radial.slots[11].command = 'view3d.view_all()'
        radial.slots[11].slot_type = 'OPERATOR'
        radial.slots[11].label = 'Full label'
        radial.slots[11].enabled = True
        menus = [radial, native]
        record = plan_transfer(menus, 'MOVE', 'ring', '11', 'native', '0')
        commit_transfer(menus, record)
        self.assertEqual(native.slots[0].label, 'Full label')
        self.assertEqual(radial.slots[11].command, '')
        undo_transfer(menus, record)
        self.assertEqual(radial.slots[11].label, 'Full label')
        self.assertEqual(native.slots[0].command, '')
