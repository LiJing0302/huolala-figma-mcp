import unittest

from mdap_u2c.enums.dsl_enum import ComponentType
from mdap_u2c.figma.component_converters.coordinate_resolver import CoordinateResolver
from mdap_u2c.figma.component_converters.style.style import StyleConverter


def box(x, y, w, h):
    return {'x': x, 'y': y, 'width': w, 'height': h}


class LineAndStrokeImageTest(unittest.TestCase):
    def test_fractional_lines_use_one_fill_and_render_bounds(self):
        for bounds, render in ((box(10, 10, 0, 18), box(10, 10, .5, 18)),
                               (box(10, 10, 18, 0), box(10, 10, 18, .5))):
            with self.subTest(bounds=bounds):
                line = {'id': 'line', 'type': 'LINE', 'absoluteBoundingBox': bounds,
                        'absoluteRenderBounds': render, 'strokeWeight': .5,
                        'strokes': [{'type': 'SOLID', 'color': {'r': .6, 'g': .6, 'b': .6, 'a': 1}}]}
                style = StyleConverter().set_data(ComponentType.CONTAINER, line).get_common_style()
                self.assertIsNone(style.border_width)
                self.assertIsNotNone(style.background_color)
                coordinate = CoordinateResolver({'id': 'root', 'absoluteBoundingBox': box(0, 0, 100, 100)})
                rect = coordinate.set_check_node(line, ComponentType.CONTAINER).get_position()
                self.assertEqual((rect.width, rect.height), (render['width'], render['height']))

    def test_only_simple_stroke_group_uses_geometric_bounds(self):
        bounds, render = box(12, 10, 39, 16), box(11.5, 9.5, 40, 17)
        vector = {'type': 'VECTOR', 'strokeAlign': 'CENTER', 'absoluteBoundingBox': bounds,
                  'fills': [], 'strokes': [{'type': 'SOLID'}]}
        group = {'type': 'GROUP', 'absoluteBoundingBox': bounds, 'absoluteRenderBounds': render,
                 'children': [vector]}
        resolver = CoordinateResolver({'id': 'root', 'absoluteBoundingBox': box(0, 0, 100, 100)})
        def size():
            r = resolver.set_check_node(group, ComponentType.IMAGE).get_position()
            return r.x, r.y, r.width, r.height
        self.assertEqual(size(), (12, 10, 39, 16))
        vector['fills'] = [{'type': 'SOLID'}]
        self.assertEqual(size(), (11.5, 9.5, 40, 17))
        vector['fills'] = []
        group['effects'] = [{'type': 'DROP_SHADOW'}]
        self.assertEqual(size(), (11.5, 9.5, 40, 17))


if __name__ == '__main__':
    unittest.main()
