import unittest
from types import SimpleNamespace as NS

from mdap_u2c.dsl_processors.layout.parent_padding import calc_column_container_padding
from mdap_u2c.figma.component_converters.style.gradient_color_resolver import GradientColorResolver


class IndicatorPaddingTest(unittest.TestCase):
    def test_reparented_child_limits_bottom_padding_in_narrow_column(self):
        padding = NS(left=0, right=0, top=12, bottom=12)
        parent = NS(data=NS(x=0, y=0, width=68, height=44, src=NS(layout=NS(padding=padding))))
        children = [NS(data=NS(x=4, y=11, width=60, height=22)),
                    NS(data=NS(x=18, y=37, width=32, height=2))]
        self.assertEqual(calc_column_container_padding(parent, children, 600)[2:4], (12, 5))
        children[-1].data.y = 30
        self.assertEqual(calc_column_container_padding(parent, children, 600)[3], 11)


class GradientHandleTest(unittest.TestCase):
    def resolve(self, start, end):
        paint = {'gradientHandlePositions': [start, end], 'gradientStops': [
            {'position': 0, 'color': {'r': 1, 'g': 1, 'b': 1, 'a': 1}},
            {'position': 1, 'color': {'r': 1, 'g': 1, 'b': 1, 'a': 0}}]}
        return GradientColorResolver(paint, 'GRADIENT_LINEAR').get_value()

    def test_partial_vertical_and_reverse_horizontal_handles(self):
        self.assertIn('91.7%', self.resolve({'x': .5, 'y': .9170259}, {'x': .5, 'y': 1}))
        result = self.resolve({'x': .8, 'y': .5}, {'x': .2, 'y': .5})
        self.assertIn('270deg', result)
        self.assertIn('20%', result)
        self.assertIn('80%', result)

    def test_diagonal_keeps_existing_stop_positions(self):
        result = self.resolve({'x': .2, 'y': .2}, {'x': .8, 'y': .8})
        self.assertIn('0%', result)
        self.assertIn('100%', result)

    def test_figma_affine_handles_use_element_dimensions(self):
        paint = {'gradientHandlePositions': [
            {'x': .1994302133, 'y': .95}, {'x': .1837607051, 'y': .000000106},
            {'x': .2090689315, 'y': .942165225}], 'gradientStops': [
            {'position': 0, 'color': {'r': 1, 'g': .96, 'b': .91, 'a': 0}},
            {'position': 1, 'color': {'r': 1, 'g': .96, 'b': .91, 'a': 1}}]}
        result = GradientColorResolver(paint, 'GRADIENT_LINEAR', {'width': 351, 'height': 50}).get_value()
        self.assertIn('353.4deg', result)
        self.assertIn('38.65%', result)
        self.assertIn('91.76%', result)
        self.assertNotEqual(result, GradientColorResolver(paint, 'GRADIENT_LINEAR', {'width': 50, 'height': 351}).get_value())

    def test_three_handle_axis_gradient_and_degenerate_fallback(self):
        paint = {'gradientHandlePositions': [{'x': 0, 'y': .25}, {'x': 0, 'y': .75}, {'x': .5, 'y': .25}],
                 'gradientStops': [{'position': 0, 'color': {'a': 1}}, {'position': 1, 'color': {'a': 0}}]}
        result = GradientColorResolver(paint, 'GRADIENT_LINEAR', {'width': 200, 'height': 50}).get_value()
        self.assertIn('180deg', result)
        self.assertIn('25%', result)
        self.assertIn('75%', result)
        paint['gradientHandlePositions'][2] = {'x': 0, 'y': .25}
        self.assertEqual(result, GradientColorResolver(paint, 'GRADIENT_LINEAR', {'width': 200, 'height': 50}).get_value())


if __name__ == '__main__':
    unittest.main()
