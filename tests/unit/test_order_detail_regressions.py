"""Regression tests for order detail geometry and image preservation."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from mdap_u2c.dsl_processors.layout import calc_list_layout, calc_layout_position, gen_tree, image_merge
from mdap_u2c.dsl_processors.layout.find_special_control import remove_sys_bar
from mdap_u2c.models.dsl_model import Style


def item(uid, x, y, width, height):
    return NS(data=NS(uid=uid, x=x, y=y, width=width, height=height,
                      ai_type=None, extra_dict={}, src=NS(style=Style(), type='text')))


class GeometryTest(unittest.TestCase):
    def test_unequal_columns_are_not_regularized(self):
        children = [item('layout_1', 204, 384, 39, 40), item('layout_2', 243, 384, 55, 40),
                    item('layout_3', 300, 384, 35, 40)]
        tree = NS(children=lambda uid: children)
        calc_list_layout.regularization_horizon_list_size(tree, 'parent')
        self.assertEqual([n.data.width for n in children], [39, 55, 35])
        self.assertEqual([n.data.x for n in children], [204, 243, 300])

    def test_equal_columns_still_regularize(self):
        children = [item('layout_1', 0, 0, 40, 20), item('layout_2', 42, 0, 41, 20),
                    item('layout_3', 84, 0, 40, 20)]
        calc_list_layout.regularization_horizon_list_size(NS(children=lambda uid: children), 'parent')
        self.assertEqual([n.data.width for n in children], [41, 41, 41])

    def test_irregular_grid_keeps_design_positions(self):
        children = [item('a', 141, 1294, 28, 18), item('b', 173, 1292, 45, 20),
                    item('c', 155, 1312, 20, 18), item('d', 179, 1312, 39, 18)]
        parent = NS(data=NS(x=141, y=1292, width=77, height=38, src=NS(style=Style(height='38px'), layout=None)))
        with patch.object(calc_list_layout, 'judge_list'), \
             patch.object(calc_layout_position, '_has_layout_padding', return_value=False), \
             patch.object(calc_layout_position.component_style_utils, 'is_transparent_container', return_value=False):
            self.assertTrue(calc_layout_position._calc_grid_layout_strategy(None, parent, children))
        self.assertEqual(parent.data.src.style.position, 'relative')
        self.assertEqual([(n.data.src.style.left, n.data.src.style.top) for n in children],
                         [('0px', '2px'), ('32px', '0px'), ('14px', '20px'), ('38px', '20px')])

    def test_irregular_auto_height_grid_keeps_in_flow_children(self):
        children = [item('a', 141, 1294, 28, 18), item('b', 173, 1292, 45, 20),
                    item('c', 155, 1312, 20, 18), item('d', 179, 1312, 39, 18)]
        parent = NS(data=NS(x=141, y=1292, width=77, height=38, src=NS(style=Style(height='auto'), layout=None)))
        with patch.object(calc_list_layout, 'judge_list'), \
             patch.object(calc_layout_position, '_has_layout_padding', return_value=False), \
             patch.object(calc_layout_position.component_style_utils, 'is_transparent_container', return_value=False):
            self.assertTrue(calc_layout_position._calc_grid_layout_strategy(None, parent, children))
        self.assertEqual(parent.data.src.style.display, 'grid')
        self.assertTrue(all(n.data.src.style.position != 'absolute' for n in children))

    def test_sibling_badge_not_nested_in_rounded_clip(self):
        container = NS(x=315, y=1225, width=48, height=48,
                       src=NS(parent_id='group', style=Style(overflow='hidden', border_radius='999px')))
        badge = NS(x=344, y=1225, width=19, height=14,
                   src=NS(parent_id='group', style=Style()))
        self.assertTrue(gen_tree._rounded_clip_would_hide_sibling(container, badge))
        badge.src.parent_id = 'actual-child'
        self.assertFalse(gen_tree._rounded_clip_would_hide_sibling(container, badge))
        badge.src.parent_id = 'group'
        container.src.style.overflow = None
        self.assertFalse(gen_tree._rounded_clip_would_hide_sibling(container, badge))


class ImageAndStatusTest(unittest.TestCase):
    def test_rich_text_is_not_merged_into_an_image(self):
        rich = NS(type='container_rich', children=[NS(), NS()], layout=NS())
        parent = NS(type='container', children=[rich])
        image_merge.icon_merge(parent, {})
        self.assertIs(parent.children[0], rich)

    def test_unclipped_child_outside_parent_prevents_flattening(self):
        layout = lambda x,y,w,h: NS(position=NS(x=x,y=y), size=NS(width=w,height=h))
        child = NS(layout=layout(18,-2,8,8))
        component = NS(layout=layout(0,0,24,24), style=Style(), children=[child])
        self.assertTrue(image_merge._has_unclipped_child_overflow(component))
        component.style.overflow = 'hidden'
        self.assertFalse(image_merge._has_unclipped_child_overflow(component))

    def test_debug_can_preserve_status_bar_and_default_still_removes_it(self):
        for preserve in (False, True):
            root = NS(data=NS(height=100, extra_dict={}))
            tree = NS(root='root', get_node=lambda uid: root)
            with patch('mdap_u2c.dsl_processors.layout.find_special_control.get_top_bar_heigth', return_value=(0, True)), \
                 patch('mdap_u2c.dsl_processors.layout.find_special_control.find_homebar_control', return_value=(False, [], False, 0)), \
                 patch('mdap_u2c.dsl_processors.layout.find_special_control.tree_remove_sys_bar') as remove:
                result = remove_sys_bar(tree, 'image', preserve_statusbar=preserve)
            self.assertEqual(result[3], not preserve)
            self.assertEqual(remove.call_args.args[5], not preserve)


if __name__ == '__main__':
    unittest.main()
