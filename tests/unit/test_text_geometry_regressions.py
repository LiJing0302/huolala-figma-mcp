"""Regression tests for measured text and small-overlap geometry."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from mdap_u2c.dsl_processors.layout import tree_rebuild, text_dimension_processor
from mdap_u2c.dsl_processors.layout.calc_layout_position import _calc_unregular_row_vertical_margins, _calc_one_elem_flex_layout
from mdap_u2c.dsl_processors.layout.overlap_layout_processor import _calc_column_cross_big_layout
from mdap_u2c.dsl_processors.layout.parent_padding import get_parent_padding
from mdap_u2c.models.dsl_model import Style


def node(y, height, style=None, kind='container', x=0, width=100, layout=None):
    component = NS(type=kind, style=style or Style(), layout=layout, props=NS(text='sample'))
    data = NS(x=x, y=y, width=width, height=height, src=component, extra_dict={}, uid='node')
    return NS(data=data), component


class NearCenteredTextTest(unittest.TestCase):
    def test_four_value_padding_preserves_each_side(self):
        parent, _ = node(0, 20, Style(padding='1px 2px 3px 4px'))
        self.assertEqual(get_parent_padding(parent), (4, 2, 1, 3))

    def test_only_known_single_line_text_gets_relative_offset(self):
        parent, _ = node(0, 20, Style(align_items='center', height='20px'))
        text, component = node(2, 18, Style(line_height='18px', white_space='nowrap'), kind='text')
        other, other_component = node(0, 20, Style())
        _calc_unregular_row_vertical_margins(parent, [text, other])
        self.assertEqual((component.style.position, component.style.top), ('relative', '1px'))
        self.assertIsNone(other_component.style.top)

    def test_unknown_height_existing_position_and_asymmetric_padding_are_preserved(self):
        for parent_style, text_style in [
            (Style(align_items='center', height='20px'), Style(line_height='normal', white_space='nowrap')),
            (Style(align_items='center', height='20px'), Style(line_height='18px', white_space='normal')),
            (Style(align_items='center', height='20px'), Style(line_height='18px', white_space='nowrap', top='3px')),
            (Style(align_items='center', height='20px', padding_top='1px'), Style(line_height='18px', white_space='nowrap')),
            (Style(align_items='center', height='20px', padding='1px 0 2px 0'), Style(line_height='18px', white_space='nowrap')),
            (Style(align_items='center', height='auto'), Style(line_height='18px', white_space='nowrap')),
        ]:
            parent, _ = node(0, 20, parent_style)
            text, component = node(2, 18, text_style, kind='text')
            before = component.style.top
            _calc_unregular_row_vertical_margins(parent, [text])
            self.assertEqual(component.style.top, before)


class MixedSizeRichTextFlowTest(unittest.TestCase):
    def make_case(self, *, sizes=('12px', '24px'), resize='HEIGHT', whitespace='nowrap',
                  parent_type=0, next_y=28, text='100'):
        fragments = [NS(type='text', style=Style(font_size=sizes[0]), props=NS(text='¥')),
                     NS(type='text', style=Style(font_size=sizes[1]), props=NS(text=text))]
        src = NS(type='container_rich', style=Style(font_size='24px', line_height='28px',
                                                    white_space=whitespace, height='28px'),
                 figma=NS(text_auto_resize=resize), children=fragments)
        rich = NS(identifier='rich', data=NS(src=src, height=28, y=0, extra_dict={}))
        sibling = NS(identifier='next', data=NS(y=next_y, src=NS(style=Style())))
        parent = NS(identifier='parent', data=NS(layout_type=parent_type))
        tree = NS(get_node=lambda uid: rich, parent=lambda uid: parent,
                  children=lambda uid: [rich, sibling])
        return tree, rich

    def test_preserves_single_line_mixed_size_height_in_column_flow(self):
        for resize in ('HEIGHT', 'WIDTH_AND_HEIGHT'):
            tree, rich = self.make_case(resize=resize)
            self.assertFalse(text_dimension_processor.remove_text_height(tree, 'rich'))
            self.assertEqual(rich.data.src.style.height, '28px')
            self.assertNotIn('edit_height', rich.data.extra_dict)

    def test_other_text_modes_keep_existing_height_removal(self):
        for case in ({'sizes': ('24px', '24px')},
                     {'whitespace': 'normal'}, {'parent_type': 1}, {'next_y': 10},
                     {'text': '1\n00'}):
            with self.subTest(case=case):
                tree, rich = self.make_case(**case)
                self.assertTrue(text_dimension_processor.remove_text_height(tree, 'rich'))
                self.assertIsNone(rich.data.src.style.height)


class SmallColumnOverlapTest(unittest.TestCase):
    def setUp(self):
        self.parent = NS(y=0, height=40, src=NS(style=Style(display='flex', flex_direction='column',
                                                            justify_content='flex-start', height='40px')))

    def test_fixed_children_keep_half_pixel_overlap_and_do_not_shrink(self):
        a = node(0, 20, Style(height='20px'))
        b = node(19.5, 20, Style(height='20px', margin='0 2px 0 1px'))
        tree_rebuild._preserve_small_column_overlaps(self.parent, [a, b])
        self.assertEqual(b[1].style.margin, '-0.5px 2px 0 1px')
        self.assertEqual([a[1].style.flex_shrink, b[1].style.flex_shrink], ['0', '0'])

    def test_dynamic_or_large_overlap_uses_existing_layout(self):
        for height, offset, flex in [('auto', 19.5, None), ('20px', 18, None),
                                     ('20px', 19.5, NS(flex_grow=1, flex_shrink=None, flex_basis=None))]:
            a = node(0, 20, Style(height=height))
            b = node(offset, 20, Style(height='20px'), layout=NS(flexbox=flex))
            tree_rebuild._preserve_small_column_overlaps(self.parent, [a, b])
            self.assertIsNone(a[1].style.flex_shrink)
            self.assertIsNone(b[1].style.margin_top)


class BorderedOverlapTextTest(unittest.TestCase):
    def run_layout(self, top_width='0.5px', bottom_width='0.5px', y=2):
        parent, component = node(0, 24, Style(border_style='solid', border_top_width=top_width,
                                                border_bottom_width=bottom_width,
                                                border_left_width='0.5px', border_right_width='0.5px'))
        text, text_component = node(y, 20, Style(), kind='text', x=2, width=65)
        icon, _ = node(8, 8, Style(), kind='image', x=62, width=4)
        with patch('mdap_u2c.dsl_processors.layout.overlap_layout_processor._calc_absolute_layout'), \
             patch('mdap_u2c.dsl_processors.layout.overlap_layout_processor.calc_no_width_layout', return_value=False):
            _calc_column_cross_big_layout(None, parent, [text, icon])
        return component.style, text_component.style

    def test_symmetric_border_centers_text_inside_actual_browser_border(self):
        parent, text = self.run_layout()
        self.assertEqual(parent.justify_content, 'center')
        self.assertIsNone(text.margin_top)
        self.assertEqual(text.align_self, 'center')
        self.assertEqual(text.margin_right, '31px')
        self.assertIsNone(text.margin_left)

    def test_asymmetric_border_or_text_keeps_existing_margin(self):
        for args in [('0.5px', '1px', 2), ('0.5px', '0.5px', 1)]:
            parent, text = self.run_layout(*args)
            self.assertIsNone(parent.justify_content)
            self.assertIsNotNone(text.margin_top)

    def test_absolute_icon_is_measured_from_border_box_center(self):
        parent, _ = node(0, 24, Style(width='77px', height='24px', border_style='solid',
                                      border_width='0.5px'), width=77)
        text, _ = node(2, 20, Style(), kind='text', x=2, width=65)
        icon, component = node(8, 8, Style(), kind='image', x=62, width=4.4)
        def make_absolute(_tree, _parent, children):
            for child in children:
                child.data.src.style.position = 'absolute'
        with patch('mdap_u2c.dsl_processors.layout.overlap_layout_processor._calc_absolute_layout',
                   side_effect=make_absolute), \
             patch('mdap_u2c.dsl_processors.layout.overlap_layout_processor.calc_no_width_layout', return_value=False):
            _calc_column_cross_big_layout(None, parent, [text, icon])
        self.assertEqual(component.style.left, 'calc(50% + 23.5px)')
        self.assertEqual(component.style.top, 'calc(50% - 4px)')
        self.assertIsNone(component.style.right)


class EqualHeightBorderTextTest(unittest.TestCase):
    def check_case(self, border_top='0.5px', border_bottom='0.5px', text_y=0, text_height=14, padding=0):
        parent, parent_component = node(0, 14, Style(height='14px', border_style='solid',
                                               border_top_width=border_top, border_bottom_width=border_bottom))
        text, text_component = node(text_y, text_height, Style(line_height='14px', white_space='nowrap'), kind='text', x=4, width=52)
        with patch('mdap_u2c.dsl_processors.layout.calc_layout_position._remove_text_height'), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position._calc_no_width_layout', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.calc_layout_position._calc_column_container_padding', return_value=(0, 0, padding, 0, False)):
            _calc_one_elem_flex_layout(None, parent, [text])
        return parent_component.style, text_component.style

    def test_equal_height_text_centers_across_symmetric_border(self):
        parent, text = self.check_case()
        self.assertEqual(parent.justify_content, 'center')
        self.assertIsNone(text.margin_top)
        self.assertIsNone(text.margin_bottom)

    def test_other_geometry_keeps_existing_alignment(self):
        for kwargs in ({'border_bottom': '1px'}, {'border_top': '0px'}, {'text_y': 1, 'text_height': 12}, {'padding': 1}):
            with self.subTest(kwargs=kwargs):
                parent, _ = self.check_case(**kwargs)
                if kwargs.get('text_y') == 1:
                    continue
                self.assertEqual(parent.justify_content, 'flex-end')


if __name__ == '__main__':
    unittest.main()
