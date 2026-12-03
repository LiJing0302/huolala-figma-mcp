import unittest
from mdap_u2c.enums import dsl_enum
from mdap_u2c.figma.component_converters.style.style import StyleConverter


def convert(radii, width=111, height=18):
    node = {'type': 'FRAME', 'rectangleCornerRadii': radii,
            'absoluteBoundingBox': {'width': width, 'height': height}}
    return StyleConverter().set_data(dsl_enum.ComponentType.CONTAINER, node).get_common_style()


class CornerRadiusTest(unittest.TestCase):
    def values(self, s):
        return (s.border_top_left_radius, s.border_top_right_radius,
                s.border_bottom_right_radius, s.border_bottom_left_radius)

    def test_right_pill_does_not_shrink_left_corners(self):
        self.assertEqual(self.values(convert([10, 100, 100, 2])), ('10px', '9px', '9px', '2px'))

    def test_left_pill_does_not_shrink_right_corners(self):
        self.assertEqual(self.values(convert([100, 2, 10, 100])), ('9px', '2px', '10px', '9px'))

    def test_other_layouts_keep_existing_values(self):
        for radii in ([10, 8, 8, 2], [10, 100, 80, 2], [100, 100, 100, 100]):
            with self.subTest(radii=radii):
                self.assertEqual(self.values(convert(radii)), tuple(f'{r}px' for r in radii))


if __name__ == '__main__':
    unittest.main()
