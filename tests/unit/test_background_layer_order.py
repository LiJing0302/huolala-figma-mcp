import unittest
from types import SimpleNamespace as NS

from mdap_u2c.figma.component_converters.type_resolver import TypeResolver


def make_resolver(earlier=True, visible=True, overlap=True, fill=True):
    box = dict(x=0, y=0, width=100, height=30)
    background = dict(id='background', type='RECTANGLE', absoluteBoundingBox=box,
                      absoluteRenderBounds=box, fills=[dict(type='SOLID')] if fill else [])
    sibling_box = dict(x=10 if overlap else 110, y=5, width=20, height=10)
    sibling = dict(id='text', type='TEXT', visible=visible, absoluteBoundingBox=sibling_box,
                   absoluteRenderBounds=sibling_box)
    children = [sibling, background] if earlier else [background, sibling]
    parent = dict(type='GROUP', absoluteBoundingBox=box, children=children)
    component = NS(layout=NS(size=NS(width=100, height=30)))
    return TypeResolver(background, parent, component)


class BackgroundLayerOrderTest(unittest.TestCase):
    def test_covering_earlier_sibling_must_stay_a_layer(self):
        self.assertFalse(make_resolver()._is_merge_node_style_to_parent_node())

    def test_ordinary_background_can_still_merge(self):
        for kwargs in (dict(earlier=False), dict(visible=False), dict(overlap=False), dict(fill=False)):
            with self.subTest(kwargs=kwargs):
                self.assertTrue(make_resolver(**kwargs)._is_merge_node_style_to_parent_node())


if __name__ == '__main__':
    unittest.main()
