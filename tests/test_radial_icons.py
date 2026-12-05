"""Verify the shipped offline assets, including transparency and source availability."""
from pathlib import Path
import unittest
from zipfile import ZipFile


class RadialIconAssetsTest(unittest.TestCase):
    def test_bundle_contains_renderings_and_corresponding_sources(self):
        bundle = Path(__file__).resolve().parents[1] / 'pie_customizer/icons/blender_icons.bin'
        with ZipFile(bundle) as archive:
            names = set(archive.namelist())
            for icon in ('axis_top', 'axis_front', 'axis_side', 'view_camera', 'view_perspective',
                         'viewzoom', 'shading_wire', 'shading_solid', 'overlay', 'question'):
                self.assertIn(icon + '.rgba', names)
            for name in sorted(names):
                if name.endswith('.rgba'):
                    with self.subTest(icon=name):
                        pixels = archive.read(name)
                        self.assertEqual(len(pixels), 64 * 64 * 4)
                        self.assertIn(0, pixels[3::4], 'Icons must retain transparency')
                        self.assertIn(name.replace('.rgba', '.svg'), names)


if __name__ == '__main__':
    unittest.main()
