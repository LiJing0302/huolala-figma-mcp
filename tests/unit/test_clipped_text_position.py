import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from mdap_u2c.dsl_processors.layout import tree_rebuild
from mdap_u2c.dsl_processors.layout.calc_layout_position import (
    _position_clipped_column_child, calc_flex_relative_layout,
)
from mdap_u2c.models.dsl_model import Style


def pair(parent_style=None, child_style=None, child_x=112.4, child_width=26.3,
         figma=None, flexbox=None):
    parent = NS(data=NS(x=100, y=0, width=19.7, height=40,
                        src=NS(style=parent_style or Style(overflow='hidden'))))
    child = NS(data=NS(x=child_x, y=15, width=child_width, height=14,
                       src=NS(style=child_style or Style(), figma=figma,
                              layout=NS(flexbox=flexbox))))
    return child, parent


class ClippedColumnPositionTest(unittest.TestCase):
    def test_preserves_right_clipped_text_and_vertical_margin(self):
        child, parent = pair(child_style=Style(margin_top='14.59px', align_self='flex-end'))
        self.assertTrue(_position_clipped_column_child(child, parent))
        style = child.data.src.style
        self.assertEqual((style.width, style.align_self, style.margin_left, style.margin_top),
                         ('26.3px', 'flex-start', '12.4px', '14.59px'))
        self.assertIsNone(style.margin_right)

    def test_left_overflow_and_parent_padding_border(self):
        parent_style = Style(overflow='hidden', border_style='solid', border_width='2px', padding='0 1px 0 3px')
        child, parent = pair(parent_style, child_x=97, child_width=26.3)
        self.assertTrue(_position_clipped_column_child(child, parent))
        self.assertEqual(child.data.src.style.margin_left, '-8px')

    def test_non_clipped_and_unclipped_elements_keep_existing_alignment(self):
        for p, x, w in [(Style(), 112.4, 26.3), (Style(overflow='hidden'), 103, 12)]:
            with self.subTest(x=x, w=w, overflow=p.overflow):
                child, parent = pair(p, Style(align_self='flex-end'), x, w)
                self.assertFalse(_position_clipped_column_child(child, parent))
                self.assertEqual(child.data.src.style.align_self, 'flex-end')

    def test_responsive_positioned_and_explicit_flex_items_are_untouched(self):
        for style, figma, flexbox in [
            (Style(width='100%'), None, None),
            (Style(max_width='100%'), None, None),
            (Style(position='absolute'), None, None),
            (Style(left='2px'), None, None),
            (Style(transform='translateX(1px)'), None, None),
            (Style(flex_grow='1'), None, None),
            (Style(), NS(layout_sizing_horizontal='FILL'), None),
            (Style(), None, NS(flex_grow=1)),
        ]:
            with self.subTest(style=style, figma=figma, flexbox=flexbox):
                child, parent = pair(child_style=style, figma=figma, flexbox=flexbox)
                self.assertFalse(_position_clipped_column_child(child, parent))
                self.assertIsNone(style.margin_left)

    def test_unknown_border_width_does_not_guess(self):
        child, parent = pair(Style(overflow='hidden', border_style='solid', border_width='thin'))
        self.assertFalse(_position_clipped_column_child(child, parent))

    def test_overlap_fallback_preserves_clipped_position_after_alignment(self):
        child, parent = pair()
        child.data.uid, child.data.ai_type, child.data.extra_dict = 'child', None, {}
        parent.data.uid, parent.data.extra_dict = 'parent', {}

        def overlapping_layout(_tree, parent_node, children, **_kwargs):
            parent_node.data.src.style.flex_direction = 'column'
            children[0].data.src.style.align_self = 'flex-end'
            return True

        with patch('mdap_u2c.dsl_processors.layout.calc_layout_position.component_style_utils.is_rich_text_container', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position.component_style_utils.is_redpoint_bubble', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.preset_layout_processor.get_non_flex_elem_list', return_value=[]), \
             patch('mdap_u2c.dsl_processors.layout.preset_layout_processor.process_preset_grid_layout', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position._try_preserve_single_flex', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position._calc_flex_layout', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position.calc_overlap_layout', side_effect=overlapping_layout), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position._calc_redpoint_relative_layout'):
            calc_flex_relative_layout(None, parent, [child])
        self.assertEqual((child.data.src.style.align_self, child.data.src.style.margin_left),
                         ('flex-start', '12.4px'))


if __name__ == '__main__':
    unittest.main()
