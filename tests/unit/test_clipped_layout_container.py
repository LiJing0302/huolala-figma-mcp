import unittest
from types import SimpleNamespace as NS

from treelib import Tree

from mdap_u2c.dsl_processors.layout import tree_rebuild  # initialize layout modules
from mdap_u2c.dsl_processors.layout.container_width_processor import remove_control_width
from mdap_u2c.dsl_processors.layout.remove_redundancy import (
    _is_clipped_layout_container, _is_special_overlap_control, is_reserve_container,
)
from mdap_u2c.models.dsl_model import Style


def make_tree(overflow='hidden', child_bounds=(333, 100, 314, 225), with_content=True):
    tree = Tree()
    def add(uid, parent, bounds, style):
        x, y, width, height = bounds
        component = NS(type='container', style=style)
        data = NS(uid=uid, src=component, x=x, y=y, width=width, height=height,
                  layout_type=None, extra_dict={})
        tree.create_node(uid, uid, parent=parent, data=data)
    add('root', None, (0, 0, 375, 1000), Style())
    add('clip', 'root', (332.5, 100, 42, 225), Style(overflow=overflow))
    add('card', 'clip', child_bounds, Style(width=f'{child_bounds[2]}px'))
    if with_content:
        add('content', 'card', (349.5, 111, 134, 22), Style())
    return tree


class ClippedLayoutContainerTest(unittest.TestCase):
    def test_preserves_clipped_container_coordinate_space(self):
        tree = make_tree()
        self.assertTrue(_is_clipped_layout_container(tree, tree.get_node('card')))
        self.assertTrue(is_reserve_container(tree, 'card'))
        self.assertTrue(_is_special_overlap_control(tree, tree.get_node('card')))
        self.assertFalse(remove_control_width(tree, 'card'))
        self.assertEqual(tree.get_node('card').data.src.style.width, '314px')

    def test_only_clipped_overflowing_containers_with_children_are_protected(self):
        for tree in (make_tree(overflow=None),
                     make_tree(child_bounds=(333, 100, 40, 225)),
                     make_tree(with_content=False)):
            with self.subTest(tree=tree):
                self.assertFalse(_is_clipped_layout_container(tree, tree.get_node('card')))

    def test_non_clipping_parent_preserves_overflowing_width(self):
        tree = make_tree(overflow=None)
        self.assertFalse(remove_control_width(tree, 'card'))
        self.assertEqual(tree.get_node('card').data.src.style.width, '314px')

    def test_each_clipped_edge_preserves_the_layout_container(self):
        for bounds in ((331, 100, 42, 225), (333, 100, 44, 225),
                       (333, 98, 40, 225), (333, 100, 40, 227)):
            with self.subTest(bounds=bounds):
                tree = make_tree(child_bounds=bounds)
                self.assertTrue(_is_clipped_layout_container(tree, tree.get_node('card')))


if __name__ == '__main__':
    unittest.main()
