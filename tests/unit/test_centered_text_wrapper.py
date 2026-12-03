import unittest
from types import SimpleNamespace as NS
from treelib import Tree

from mdap_u2c.dsl_processors.layout.preset_layout_processor import (
    _can_recalculate_centered_text_padding, fix_preset_layout_on_container_remove)
from mdap_u2c.enums import dsl_enum as E
from mdap_u2c.models.dsl_model import Flexbox, Layout, Position, Size, Spacing, Style


def build():
    def layout(**kwargs):
        return Layout(position=Position(x=0, y=0), size=Size(), **kwargs)
    flex = Flexbox(direction=E.FlexDirection.COLUMN, justify_content=E.JustifyContent.CENTER,
                   align_items=E.AlignItems.CENTER)
    parent = NS(type=E.ComponentType.CONTAINER, layout=layout(display=E.DisplayMode.FLEX,
        flexbox=flex, padding=Spacing(top=10, bottom=10, left=12, right=12)), style=Style())
    wrapper = NS(type=E.ComponentType.CONTAINER, layout=layout(), style=Style())
    text = NS(type=E.ComponentType.TEXT, layout=layout(), style=Style())
    tree = Tree()
    for uid, src, x, y, width, height, ancestor in [
        ('parent', parent, 0, 0, 72, 28, None),
        ('wrapper', wrapper, 12, 5, 48, 18, 'parent'),
        ('text', text, 12, 5, 48, 18, 'wrapper')]:
        tree.create_node(uid, uid, parent=ancestor,
                         data=NS(uid=uid, src=src, x=x, y=y, width=width, height=height))
    return tree


class CenteredTextWrapperTest(unittest.TestCase):
    def test_recalculates_unrepresentable_padding(self):
        tree = build()
        fix_preset_layout_on_container_remove(tree, 'wrapper')
        parent = tree.get_node('parent').data.src
        self.assertIsNone(parent.layout.padding)
        self.assertIsNone(parent.layout.flexbox)

    def test_other_cases_do_not_use_special_path(self):
        def has_special_path(tree):
            return _can_recalculate_centered_text_padding(
                tree, tree.get_node('parent'), tree.get_node('wrapper'), tree.children('parent'))
        cases = {
            'non_centered': lambda t: setattr(t.get_node('text').data, 'y', 4),
            'inner_padding': lambda t: setattr(t.get_node('wrapper').data.src.layout, 'padding', Spacing(top=1)),
            'absolute': lambda t: setattr(t.get_node('text').data.src.style, 'position', 'absolute'),
            'fits': lambda t: setattr(t.get_node('parent').data.src.layout, 'padding', Spacing(top=5, bottom=5)),
            'different_alignment': lambda t: setattr(t.get_node('parent').data.src.layout.flexbox, 'justify_content', E.JustifyContent.FLEX_START),
            'overflow': lambda t: setattr(t.get_node('text').data, 'height', 30),
        }
        for name, change in cases.items():
            with self.subTest(name=name):
                tree = build(); change(tree)
                self.assertFalse(has_special_path(tree))
        tree = build()
        tree.create_node('another', 'another', parent='wrapper', data=tree.get_node('text').data)
        self.assertFalse(has_special_path(tree))


if __name__ == '__main__':
    unittest.main()
