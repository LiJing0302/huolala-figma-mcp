import unittest
from types import SimpleNamespace as NS

from treelib import Tree
from mdap_u2c.dsl_processors.layout.tree_rebuild import _preserve_shadow_paint_order
from mdap_u2c.models.dsl_model import Style


def node(uid, x, y, width, height, seq, style=None):
    component = NS(style=style or Style())
    return NS(uid=uid, x=x, y=y, width=width, height=height,
              seq=seq, src=component)


class ShadowPaintOrderTest(unittest.TestCase):
    def setup_case(self):
        tree = Tree()
        parent = node('root', 0, 0, 375, 812, 0, Style(display='flex'))
        previous = node('previous', 0, 0, 375, 726, 1)
        overlay = node('overlay', 0, 662, 375, 64, 2,
                       Style(position='absolute', background_color='white'))
        shadow = node('shadow', 12, 726, 351, 66, 3,
                      Style(box_shadow='0px 4px 10px rgba(0,0,0,0.25)'))
        tree.create_node('root', 'root', data=parent)
        tree.create_node('previous', 'previous', parent='root', data=previous)
        tree.create_node('overlay', 'overlay', parent='previous', data=overlay)
        tree.create_node('shadow', 'shadow', parent='root', data=shadow)
        return tree, parent, previous, overlay, shadow

    def run_case(self, tree, parent, previous, shadow):
        _preserve_shadow_paint_order(tree, parent, [(tree.get_node('previous'), previous.src),
                                                   (tree.get_node('shadow'), shadow.src)])
        return shadow.src.style.z_index

    def test_earlier_positioned_element_does_not_hide_shadow(self):
        tree, parent, previous, overlay, shadow = self.setup_case()
        self.assertEqual(self.run_case(tree, parent, previous, shadow), 0)
        self.assertIsNone(shadow.src.style.position)

    def test_unrelated_and_explicit_layers_are_untouched(self):
        for change in ('far', 'normal_flow', 'later', 'explicit_layer', 'inset', 'no_shadow', 'block'):
            with self.subTest(change=change):
                tree, parent, previous, overlay, shadow = self.setup_case()
                if change == 'far': overlay.y = 500
                if change == 'normal_flow': overlay.src.style.position = None
                if change == 'later': overlay.seq = 4
                if change == 'explicit_layer': overlay.src.style.z_index = 2
                if change == 'inset': shadow.src.style.box_shadow = 'inset 0px 4px 10px rgba(0,0,0,0.25)'
                if change == 'no_shadow': shadow.src.style.box_shadow = None
                if change == 'block': parent.src.style.display = 'block'
                self.assertIsNone(self.run_case(tree, parent, previous, shadow))


if __name__ == '__main__':
    unittest.main()
