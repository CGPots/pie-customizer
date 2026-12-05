import unittest
from types import SimpleNamespace as NS

from pie_customizer import navigation as nav


class NavigationTests(unittest.TestCase):
    def test_roundtrip_and_bad_input(self):
        self.assertEqual(nav.read_route(nav.route_json(('a', 'b'))), ('a', 'b'))
        for value in ('broken', '{}', '[1]', '[""]', None):
            self.assertEqual(nav.read_route(value), ())
        self.assertEqual(nav.route_from_json('["a", "b"]', 'c'), ('c',))

    def test_return_and_cycles_trim_history(self):
        self.assertEqual(nav.enter_route(('a', 'b', 'c'), 'b'), ('a', 'b'))
        self.assertEqual(nav.enter_route(('a', 'b'), 'c'), ('a', 'b', 'c'))
        self.assertEqual(nav.enter_route(('a',), 'a'), ('a',))

    def test_history_is_bounded(self):
        route = tuple(map(str, range(100)))
        self.assertEqual(len(nav.read_route(nav.route_json(route))), nav.MAX_DEPTH)
        self.assertEqual(len(nav.enter_route(route, 'new')), nav.MAX_DEPTH)

    def test_current_names_and_deleted_menus(self):
        menus = [NS(uid='a', name='Tools'), NS(uid='c', name='New Name')]
        self.assertEqual(nav.route_label(('a', 'deleted', 'c'), menus), 'Tools › New Name')

    def test_back_never_replaces_assigned_action(self):
        slots = [NS(enabled=True, slot_type='OPERATOR', command='mesh.add()') for _ in range(8)]
        self.assertEqual(nav.back_position(slots, 'parent'), -1)
        slots[2].enabled = False
        self.assertEqual(nav.back_position(slots, 'parent'), -1)
        slots[7].slot_type = 'SEPARATOR'
        self.assertEqual(nav.back_position(slots, 'parent'), 7)
        slots[2].command = ''
        self.assertEqual(nav.back_position(slots, 'parent'), 2)

    def test_manual_back_is_not_duplicated(self):
        slots = [NS(enabled=True, slot_type='PIE', command=' parent ')]
        self.assertIsNone(nav.back_position(slots, 'parent'))
        slots[0].enabled = False
        self.assertEqual(nav.back_position(slots, 'parent'), -1)
