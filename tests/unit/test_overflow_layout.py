"""几何溢出时保留固定尺寸，同时尊重自适应和显式弹性。"""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from mdap_u2c.dsl_processors.layout.tree_rebuild import _preserve_overflowing_flex_sizes
from mdap_u2c.dsl_processors.layout.dsl_preprocess_and_to_tree import beyond_screen_process
from mdap_u2c.dsl_processors.layout.text_dimension_processor import remove_text_width_in_column, remove_text_width_in_row
from mdap_u2c.enums import dsl_enum
from mdap_u2c.figma.component_converters.factory import ComponentFactory
from mdap_u2c.models.dsl_model import Style


def make_node(x, y, width, height, style, flexbox=None):
    component = NS(style=style, layout=NS(flexbox=flexbox))
    return NS(data=NS(x=x, y=y, width=width, height=height, src=component)), component


class OverflowLayoutTest(unittest.TestCase):
    def setUp(self):
        self.parent = NS(x=10, y=20, width=200, height=100,
                         src=NS(style=Style(display='flex', flex_direction='column', height='100px', width='200px')))

    def test_vertical_overflow_preserves_fixed_in_flow_items(self):
        card = make_node(10, 20, 100, 60, Style(height='60px'))
        following = make_node(10, 90, 100, 100, Style(height='100px'))
        _preserve_overflowing_flex_sizes(self.parent, [card, following])
        self.assertEqual(card[1].style.flex_shrink, '0')
        self.assertEqual(following[1].style.flex_shrink, '0')

    def test_no_overflow_or_absolute_only_does_not_change_styles(self):
        card = make_node(10, 20, 100, 60, Style(height='60px'))
        absolute = make_node(10, 90, 100, 100, Style(height='100px', position='absolute'))
        _preserve_overflowing_flex_sizes(self.parent, [card, absolute])
        self.assertIsNone(card[1].style.flex_shrink)
        self.assertIsNone(absolute[1].style.flex_shrink)

    def test_explicit_flexible_and_auto_sizes_are_preserved(self):
        fixed = make_node(10, 20, 100, 30, Style(height='30px'))
        explicit = make_node(10, 50, 100, 30, Style(height='30px', flex_shrink='1'))
        grow = make_node(10, 80, 100, 30, Style(height='30px', flex_grow='1'))
        source_grow = make_node(10, 110, 100, 30, Style(height='30px'), NS(flex_grow=1, flex_shrink=None))
        auto = make_node(10, 140, 100, 40, Style(height='100%'))
        _preserve_overflowing_flex_sizes(self.parent, [fixed, explicit, grow, source_grow, auto])
        self.assertEqual(fixed[1].style.flex_shrink, '0')
        self.assertEqual(explicit[1].style.flex_shrink, '1')
        for item in (grow, source_grow, auto):
            self.assertIsNone(item[1].style.flex_shrink)

    def test_horizontal_overflow_in_nested_container(self):
        self.parent.src.style.flex_direction = 'row'
        fixed = make_node(10, 20, 90, 50, Style(width='90px'))
        overflowing = make_node(110, 20, 150, 50, Style(width='150px'))
        _preserve_overflowing_flex_sizes(self.parent, [fixed, overflowing])
        self.assertEqual(fixed[1].style.flex_shrink, '0')
        self.assertEqual(overflowing[1].style.flex_shrink, '0')

    def test_horizontal_overflow_with_responsive_parent(self):
        self.parent.src.style.flex_direction = 'row'
        self.parent.src.style.width = 'calc(100% - 12px)'
        fixed = make_node(10, 20, 90, 50, Style(width='90px'))
        overflowing = make_node(110, 20, 150, 50, Style(width='150px'))
        _preserve_overflowing_flex_sizes(self.parent, [fixed, overflowing])
        self.assertEqual(fixed[1].style.flex_shrink, '0')
        self.assertEqual(overflowing[1].style.flex_shrink, '0')

    def test_grid_and_wrapping_are_not_reinterpreted(self):
        overflowing = make_node(10, 90, 100, 100, Style(height='100px'))
        self.parent.src.style.flex_wrap = 'wrap'
        _preserve_overflowing_flex_sizes(self.parent, [overflowing])
        self.assertIsNone(overflowing[1].style.flex_shrink)
        self.parent.src.style.display = 'grid'
        _preserve_overflowing_flex_sizes(self.parent, [overflowing])
        self.assertIsNone(overflowing[1].style.flex_shrink)


class ScreenBoundaryTest(unittest.TestCase):
    def test_partially_visible_right_side_keeps_design_geometry(self):
        component = NS(id='card', layout=NS(position=NS(x=312, y=20), size=NS(width=142, height=169)))
        self.assertFalse(beyond_screen_process(component, NS(root_width=375, root_height=1000, clip_horizontal=True)))
        self.assertEqual((component.layout.position.x, component.layout.size.width), (312, 142))

    def test_spanning_group_with_fully_visible_child_keeps_viewport_width(self):
        child = NS(layout=NS(position=NS(x=12), size=NS(width=142)), children=[])
        component = NS(id='group', children=[child], layout=NS(position=NS(x=12, y=20), size=NS(width=442, height=169)))
        self.assertFalse(beyond_screen_process(component, NS(root_width=375, root_height=1000, clip_horizontal=True)))
        self.assertEqual(component.layout.size.width, 363)

    def test_image_already_cropped_to_edge_does_not_shorten_card(self):
        child = NS(layout=NS(position=NS(x=312), size=NS(width=63)), children=[])
        component = NS(id='card', children=[child], layout=NS(position=NS(x=312, y=20), size=NS(width=142, height=169)))
        self.assertFalse(beyond_screen_process(component, NS(root_width=375, root_height=1000, clip_horizontal=True)))
        self.assertEqual(component.layout.size.width, 142)

    def test_fully_outside_right_side_is_still_removed(self):
        component = NS(id='hidden', layout=NS(position=NS(x=375, y=20), size=NS(width=142, height=169)))
        self.assertTrue(beyond_screen_process(component, NS(root_width=375, root_height=1000)))

    def test_root_without_clipping_keeps_previous_width_behavior(self):
        component = NS(id='card', layout=NS(position=NS(x=312, y=20), size=NS(width=142, height=169)))
        self.assertFalse(beyond_screen_process(component, NS(root_width=375, root_height=1000, clip_horizontal=False)))
        self.assertEqual(component.layout.size.width, 63)

    def test_clipped_centered_fixed_width_text_retains_its_width(self):
        style = Style(width='125px', text_align='center')
        src = NS(type=dsl_enum.ComponentType.TEXT, style=style, figma=NS(text_auto_resize='HEIGHT'))
        node = NS(data=NS(src=src, x=321, width=125))
        root = NS(data=NS(x=0, width=375))
        tree = NS(root='root', get_node=lambda uid: root if uid == 'root' else node,
                  siblings=lambda uid: [], children=lambda uid: [], parent=lambda uid: root)
        self.assertFalse(remove_text_width_in_column(tree, 'text'))
        self.assertEqual(style.width, '125px')

    def test_visible_centered_fixed_width_text_retains_its_width(self):
        style = Style(width='125px', text_align='center')
        src = NS(type=dsl_enum.ComponentType.TEXT, style=style, figma=NS(text_auto_resize='HEIGHT'))
        node = NS(data=NS(src=src, x=171, width=125))
        root = NS(data=NS(x=0, width=375))
        tree = NS(root='root', get_node=lambda uid: root if uid == 'root' else node,
                  siblings=lambda uid: [], children=lambda uid: [], parent=lambda uid: root)
        self.assertFalse(remove_text_width_in_column(tree, 'text'))
        self.assertEqual(style.width, '125px')

    def test_fixed_width_left_aligned_text_retains_width_in_column_and_row(self):
        for width in ('462px', '100%', 'calc(100% - 24px)'):
            for remove in (remove_text_width_in_column, remove_text_width_in_row):
                with self.subTest(width=width, remove=remove.__name__):
                    style = Style(width=width, text_align=None, white_space='nowrap')
                    src = NS(type=dsl_enum.ComponentType.TEXT, style=style, figma=NS(text_auto_resize='HEIGHT'))
                    node = NS(data=NS(src=src, x=78, width=462, extra_dict={}))
                    parent = NS(data=NS(x=0, width=552))
                    tree = NS(root='root', get_node=lambda uid: node, siblings=lambda uid: [],
                              children=lambda uid: [], parent=lambda uid: parent)
                    self.assertFalse(remove(tree, 'text'))
                    self.assertEqual(style.width, width)
                    self.assertEqual(node.data.extra_dict, {})

    def test_fixed_sizing_centered_and_right_text_retains_width(self):
        for align in ('center', 'right'):
            for resize in (None, 'NONE'):
                for remove in (remove_text_width_in_column, remove_text_width_in_row):
                    with self.subTest(align=align, resize=resize, remove=remove.__name__):
                        style = Style(width='86px', text_align=align)
                        src = NS(type=dsl_enum.ComponentType.TEXT, style=style,
                                 figma=NS(text_auto_resize=resize, layout_sizing_horizontal='FIXED'))
                        node = NS(data=NS(src=src, x=0, width=86, extra_dict={}))
                        parent = NS(data=NS(x=0, width=67))
                        tree = NS(get_node=lambda uid: node, siblings=lambda uid: [],
                                  children=lambda uid: [], parent=lambda uid: parent)
                        self.assertFalse(remove(tree, 'text'))
                        self.assertEqual(style.width, '86px')

    def test_sizing_fixed_auto_width_and_left_aligned_keep_existing_row_behavior(self):
        for resize, align in (('WIDTH_AND_HEIGHT', 'center'), (None, 'left')):
            with self.subTest(resize=resize, align=align):
                style = Style(width='100px', text_align=align, white_space='nowrap')
                src = NS(type=dsl_enum.ComponentType.TEXT, style=style,
                         figma=NS(text_auto_resize=resize, layout_sizing_horizontal='FIXED'))
                node = NS(data=NS(src=src, width=100, extra_dict={}))
                tree = NS(get_node=lambda uid: node, children=lambda uid: [], parent=lambda uid: None)
                with patch('mdap_u2c.dsl_processors.layout.text_dimension_processor._is_text_multiline', return_value=False), \
                     patch('mdap_u2c.dsl_processors.layout.text_dimension_processor._is_text_rendering_width_full', return_value=True):
                    self.assertTrue(remove_text_width_in_row(tree, 'text'))
                self.assertIsNone(style.width)

    def test_auto_width_text_still_uses_existing_row_logic(self):
        style = Style(width='100px', white_space='nowrap')
        src = NS(type=dsl_enum.ComponentType.TEXT, style=style, figma=NS(text_auto_resize='WIDTH_AND_HEIGHT'))
        node = NS(data=NS(src=src, width=100, extra_dict={}))
        tree = NS(get_node=lambda uid: node, children=lambda uid: [], parent=lambda uid: None)
        with patch('mdap_u2c.dsl_processors.layout.text_dimension_processor._is_text_multiline', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.text_dimension_processor._is_text_rendering_width_full', return_value=True):
            self.assertTrue(remove_text_width_in_row(tree, 'text'))
        self.assertIsNone(style.width)

    def test_fill_width_text_still_uses_existing_row_logic(self):
        style = Style(width='100px', white_space='nowrap')
        src = NS(type=dsl_enum.ComponentType.TEXT, style=style,
                 figma=NS(text_auto_resize='HEIGHT', layout_sizing_horizontal='FILL'))
        node = NS(data=NS(src=src, width=100, extra_dict={}))
        tree = NS(get_node=lambda uid: node, children=lambda uid: [], parent=lambda uid: None)
        with patch('mdap_u2c.dsl_processors.layout.text_dimension_processor._is_text_multiline', return_value=False), \
             patch('mdap_u2c.dsl_processors.layout.text_dimension_processor._is_text_rendering_width_full', return_value=True):
            self.assertTrue(remove_text_width_in_row(tree, 'text'))
        self.assertIsNone(style.width)

    def test_figma_horizontal_fill_is_carried_into_text_metadata(self):
        info = ComponentFactory._build_figma_info(
            {'type': 'TEXT', 'style': {'textAutoResize': 'HEIGHT'},
             'layoutSizingHorizontal': 'FILL'}, NS(width=100, height=20))
        self.assertEqual(info.text_auto_resize, 'HEIGHT')
        self.assertEqual(info.layout_sizing_horizontal, 'FILL')


if __name__ == '__main__':
    unittest.main()
