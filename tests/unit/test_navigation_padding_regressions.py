import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from treelib import Tree
from mdap_u2c.dsl_processors.layout import tree_rebuild
from mdap_u2c.dsl_processors.layout import calc_layout_position as calc
from mdap_u2c.dsl_processors.layout.preset_layout_processor import fix_preset_layout_on_container_remove
from mdap_u2c.models.dsl_model import Layout, Position, Size, Spacing, Style


def wrapper_tree(parent_padding=None, wrapper_padding=None, bounds=(12, 10, 351, 24), style=None):
    def layout(padding=None):
        return Layout(position=Position(x=0, y=0), size=Size(width=375, height=44), padding=padding)
    parent = NS(type='container', layout=layout(parent_padding), style=style or Style())
    wrapper = NS(type='container', layout=layout(wrapper_padding), style=Style())
    t = Tree()
    t.create_node('parent', 'parent', data=NS(uid='parent', src=parent, x=0, y=0, width=375, height=44))
    x, y, w, h = bounds
    t.create_node('wrapper', 'wrapper', parent='parent', data=NS(uid='wrapper', src=wrapper, x=x, y=y, width=w, height=h))
    return t, parent


class WrapperPaddingTest(unittest.TestCase):
    def test_existing_parent_padding_is_not_counted_twice(self):
        tree, parent = wrapper_tree(Spacing(top=10, right=12, bottom=10, left=12))
        fix_preset_layout_on_container_remove(tree, 'wrapper')
        p = parent.layout.padding
        self.assertEqual((p.top, p.right, p.bottom, p.left), (10, 12, 10, 12))

    def test_wrapper_padding_and_real_margin_are_kept(self):
        tree, parent = wrapper_tree(Spacing(top=10, right=12, bottom=10, left=12),
                                    Spacing(top=2, right=3, bottom=4, left=5),
                                    bounds=(15, 11, 344, 21))
        fix_preset_layout_on_container_remove(tree, 'wrapper')
        p = parent.layout.padding
        self.assertEqual((p.top, p.right, p.bottom, p.left), (13, 19, 16, 20))

    def test_existing_style_padding_takes_precedence(self):
        tree, parent = wrapper_tree(Spacing(top=10, right=12, bottom=10, left=12),
                                    style=Style(padding='10px 12px'))
        fix_preset_layout_on_container_remove(tree, 'wrapper')
        p = parent.layout.padding
        self.assertEqual((p.top, p.right, p.bottom, p.left), (10, 12, 10, 12))


class OuterCenterTest(unittest.TestCase):
    def compute(self, pl, pr, center=187.5, margin=None, grow=None):
        parent = NS(data=NS(x=0, y=0, width=375, height=44,
                           src=NS(style=Style(padding_left=f'{pl}px', padding_right=f'{pr}px'))))
        side = NS(data=NS(x=12, y=10, width=72, height=24, src=NS(style=Style())))
        title = NS(data=NS(x=center - 91.5, y=10, width=183, height=24,
                            src=NS(style=Style(margin_left=margin, flex_grow=grow), layout=None)))
        metrics = calc.ElementMetrics(left_margin=12, right_margin=291, top_margin=10, bottom_margin=10,
                                      is_horizontal_center=False, is_vertical_center=True)
        with patch.object(calc, '_set_vertical_align'):
            calc._calc_center_with_absolute_layout(None, parent, [side, title], metrics, None, False, [], [])
        return parent.data.src.style, side.data.src.style, title.data.src.style

    def test_asymmetric_padding_compensated_in_both_directions(self):
        for pl, pr, left, right in [(12, 24, '12px', None), (24, 12, None, '12px')]:
            with self.subTest(pl=pl, pr=pr):
                parent, side, title = self.compute(pl, pr)
                self.assertEqual(parent.justify_content, 'center')
                self.assertEqual(side.left, '12px')
                self.assertEqual((title.margin_left, title.margin_right), (left, right))

    def test_symmetric_and_other_alignment_are_unchanged(self):
        self.assertIsNone(self.compute(12, 12)[2].margin_left)
        self.assertIsNone(self.compute(12, 24, center=181.5)[2].margin_left)
        self.assertEqual(self.compute(12, 24, margin='3px')[2].margin_left, '3px')
        self.assertIsNone(self.compute(12, 24, grow='1')[2].margin_left)


class UniformSpacingPaddingTest(unittest.TestCase):
    def run_layout(self, padding, xs, widths, gaps):
        parent = NS(data=NS(x=0, width=600, src=NS(style=Style(padding_left=f'{padding}px', padding_right=f'{padding}px'))))
        children = [NS(data=NS(x=x, width=w, src=NS(style=Style()))) for x, w in zip(xs, widths)]
        calc._calc_row_uniform_spacing(parent, children, gaps)
        return parent.data.src.style, [c.data.src.style for c in children]

    def test_padding_does_not_count_as_space_around(self):
        parent, children = self.run_layout(24, [24, 96, 552], [24, 408, 24], [49, 49])
        self.assertEqual(parent.justify_content, 'space-between')
        self.assertIsNone(children[0].margin_left)
        self.assertIsNone(children[-1].margin_right)

    def test_space_around_uses_content_edge_gaps(self):
        parent, _ = self.run_layout(24, [40, 96, 536], [24, 408, 24], [33, 33])
        self.assertEqual(parent.justify_content, 'space-around')

    def test_unpadded_space_around_is_unchanged(self):
        parent, _ = self.run_layout(0, [25, 225, 425], [150, 150, 150], [51, 51])
        self.assertEqual(parent.justify_content, 'space-around')


if __name__ == '__main__':
    unittest.main()
