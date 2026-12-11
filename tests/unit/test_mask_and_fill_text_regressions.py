import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import cv2
import numpy as np
from mdap_u2c.figma.component_converters.factory import ComponentFactory
from mdap_u2c.services.figma_service import FigmaService
from mdap_u2c.services.del_same_img import find_duplicate_images
from mdap_u2c.models.dsl_model import Style
from mdap_u2c.dsl_processors.layout import tree_rebuild
from mdap_u2c.dsl_processors.layout import calc_layout_position as layout


class MaskRadiusTest(unittest.TestCase):
    def setUp(self):
        self.bounds = dict(x=10, y=20, width=106, height=106)
        self.mask = dict(id='mask', type='RECTANGLE', isMask=True, maskType='VECTOR',
                         absoluteBoundingBox=self.bounds.copy(), cornerRadius=8)
        self.image = dict(id='image', type='RECTANGLE', absoluteBoundingBox=self.bounds.copy())

    def apply(self, mask=None, image=None, preceding=None):
        image = image or copy.deepcopy(self.image)
        children = (preceding if preceding is not None else [mask or copy.deepcopy(self.mask)]) + [image]
        style = Style()
        ComponentFactory()._apply_rectangular_mask_radius(image, {'children': children}, style)
        return style

    def test_simple_mask_and_independent_corners(self):
        self.assertEqual(self.apply().border_radius, '8px')
        mask = copy.deepcopy(self.mask)
        del mask['cornerRadius']
        mask['rectangleCornerRadii'] = [1, 2, 3, 4]
        style = self.apply(mask)
        self.assertEqual([style.border_top_left_radius, style.border_top_right_radius,
                          style.border_bottom_right_radius, style.border_bottom_left_radius],
                         ['1px', '2px', '3px', '4px'])

    def test_unsafe_masks_and_existing_image_corners_are_untouched(self):
        for change in ({'maskType': 'ALPHA'}, {'visible': False}, {'opacity': 0.5},
                       {'rotation': 10}, {'cornerSmoothing': 0.5},
                       {'absoluteBoundingBox': dict(x=11, y=20, width=106, height=106)}):
            mask = copy.deepcopy(self.mask)
            mask.update(change)
            with self.subTest(change=change):
                self.assertIsNone(self.apply(mask).border_radius)
        image = copy.deepcopy(self.image)
        image['cornerRadius'] = 3
        self.assertIsNone(self.apply(image=image).border_radius)
        other = dict(id='mask2', type='ELLIPSE', isMask=True, maskType='VECTOR')
        self.assertIsNone(self.apply(preceding=[self.mask, other]).border_radius)

    def test_invisible_mask_geometry_survives_filter_without_becoming_a_layer(self):
        mask = copy.deepcopy(self.mask)
        mask['absoluteRenderBounds'] = None
        image = copy.deepcopy(self.image)
        image['absoluteRenderBounds'] = image['absoluteBoundingBox'].copy()
        image['fills'] = [{'type': 'IMAGE'}]
        parent = dict(type='GROUP', absoluteBoundingBox=self.bounds.copy(),
                      absoluteRenderBounds=self.bounds.copy(), children=[mask, image])
        service = FigmaService('file', 'root', None)
        self.assertEqual(len(service._filter_invisible_node_before_cache(parent)['children']), 2)
        mask['visible'] = False
        self.assertEqual(len(service._filter_invisible_node_before_cache(parent)['children']), 1)


class FillTextGapTest(unittest.TestCase):
    def run_layout(self, sizing='FILL', gap=4, parent_width=271, overflow='ellipsis'):
        first = NS(data=NS(uid='a', x=0, y=0, width=52, height=18,
                           src=NS(type='text', style=Style(), figma=NS())))
        second = NS(data=NS(uid='b', x=52+gap, y=0, width=215, height=18,
                            src=NS(type='text', style=Style(text_overflow=overflow, white_space='nowrap'),
                                   figma=NS(layout_sizing_horizontal=sizing))))
        parent = NS(data=NS(x=0, y=0, width=parent_width, height=18, src=NS(style=Style())))
        root = NS(data=NS(width=375))
        tree = NS(root='root', get_node=lambda uid: root, children=lambda uid: [])
        with patch.object(layout, '_set_vertical_align'), \
             patch.object(layout.component_style_utils, 'is_transparent_container', return_value=False):
            layout._calc_row_two_children_layout(tree, parent, [first, second], [], [])
        return parent.data.src.style, first.data.src.style, second.data.src.style

    def test_fill_truncated_text_keeps_measured_gap(self):
        parent, first, text = self.run_layout()
        self.assertEqual(parent.justify_content, 'flex-start')
        self.assertEqual(text.margin_left, '4px')
        self.assertEqual(text.flex_grow, '1')
        self.assertEqual(text.min_width, '0px')
        self.assertEqual(first.flex_shrink, '0')

    def test_other_layouts_keep_existing_distribution(self):
        for kw in ({'sizing': 'FIXED'}, {'overflow': None}, {'gap': 20, 'parent_width': 287},
                   {'parent_width': 290}):
            with self.subTest(kw=kw):
                parent, _, text = self.run_layout(**kw)
                self.assertEqual(parent.justify_content, 'space-between')
                self.assertIsNone(text.flex_grow)


class DuplicateImageAlphaTest(unittest.TestCase):
    def test_rounded_edge_cannot_be_deduplicated_with_square_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            square = np.full((212, 212, 4), 255, dtype=np.uint8)
            rounded = square.copy()
            rounded[:5, :5, 3] = 0  # less than 1% of pixels
            cv2.imwrite(str(Path(tmp) / 'square.png'), square)
            cv2.imwrite(str(Path(tmp) / 'rounded.png'), rounded)
            cv2.imwrite(str(Path(tmp) / 'same.png'), square)
            duplicates = find_duplicate_images(tmp)
            self.assertNotIn('rounded.png', duplicates)
            self.assertNotIn('rounded.png', duplicates.values())
            self.assertEqual(len(duplicates), 1)


if __name__ == '__main__':
    unittest.main()
