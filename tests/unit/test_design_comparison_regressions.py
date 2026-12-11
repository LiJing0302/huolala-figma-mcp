"""Regression coverage for geometry and system bars in design comparisons."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from PIL import Image

from mdap_u2c.dsl_processors.layout import tree_rebuild  # Initializes the layout modules.
from mdap_u2c.dsl_processors.layout.calc_layout_position import _calc_column_horizontal_align
from mdap_u2c.dsl_processors.layout.find_special_control import remove_sys_bar
from mdap_u2c.models.dsl_model import Style
from mdap_u2c.services.export_service import ExportService


class ColumnContentAlignmentTest(unittest.TestCase):
    def test_alignment_uses_content_box(self):
        parent = NS(data=NS(x=0, width=600, src=NS(style=Style(padding_left='24px', padding_right='0px'))))
        for x, width, expected in [(24, 552, 'left'), (36, 552, None), (48, 552, 'right')]:
            with self.subTest(x=x):
                self.assertEqual(_calc_column_horizontal_align(NS(data=NS(x=x, width=width)), parent), expected)

    def test_symmetric_padding_preserves_center(self):
        parent = NS(data=NS(x=0, width=600, src=NS(style=Style(padding_left='24px', padding_right='24px'))))
        self.assertIsNone(_calc_column_horizontal_align(NS(data=NS(x=24, width=552)), parent))


def image_component(bbox=(562.7, 115.1, 528.6, 214.6), rendered=(562.7, 115.1, 37.3, 214.6)):
    x, y, w, h = bbox
    rx, ry, rw, rh = rendered
    return NS(type='image', figma=NS(bounding_box_position=NS(x=x, y=y),
        bounding_box_size=NS(width=w, height=h), render_bounds_position=NS(x=rx, y=ry),
        render_bounds_size=NS(width=rw, height=rh)), layout=NS(size=NS(width=w, height=h)),
        style=Style(width=f'{w}px', height=f'{h}px'))


class RootClippedImageTest(unittest.TestCase):
    def setUp(self):
        self.export = ExportService([2])
        self.export._root_clip_bounds = (0, 0, 600, 3404)

    def test_only_image_with_matching_root_intersection_uses_full_box(self):
        image = image_component()
        self.export._record_crop_info_if_needed('a', image)
        self.assertIn('a', self.export._node_id_root_clip_info)
        self.assertNotIn('a', self.export._node_id_crop_info)
        image.figma.render_bounds_size.width = 20  # A nested clip can still retain the original CSS box.
        self.export._record_crop_info_if_needed('b', image)
        self.assertIn('b', self.export._node_id_root_clip_info)
        image = image_component()
        image.style.width = '100%'
        self.export._record_crop_info_if_needed('c', image)
        self.assertIn('c', self.export._node_id_crop_info)

    def test_inner_clip_keeps_original_pixels_and_box(self):
        image = image_component(bbox=(168, 651, 107, 100), rendered=(168, 651, 107, 83))
        self.export._record_crop_info_if_needed('card', image)
        self.assertIn('card', self.export._node_id_root_clip_info)
        self.assertNotIn('card', self.export._node_id_crop_info)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'card.png'
            for scale in (1, 2, 3):
                Image.new('RGBA', (107 * scale, 100 * scale), 'blue').save(path)
                self.export._normalize_root_clipped_image(str(path), 'card', scale)
                with Image.open(path) as result:
                    self.assertEqual(result.size, (107 * scale, 100 * scale))
                    self.assertEqual(result.getpixel((0, 90 * scale)), (0, 0, 255, 255))
                Image.new('RGBA', (107 * scale, 83 * scale), 'red').save(path)
                self.export._normalize_root_clipped_image(str(path), 'card', scale)
                with Image.open(path) as result:
                    self.assertEqual(result.size, (107 * scale, 100 * scale))
                    self.assertEqual(result.getpixel((0, 82 * scale)), (255, 0, 0, 255))
                    self.assertEqual(result.getpixel((0, 90 * scale))[3], 0)

    def test_different_render_box_and_background_stay_on_existing_path(self):
        for change in ('size', 'background', 'expanded'):
            image = image_component(bbox=(168, 651, 107, 100), rendered=(168, 651, 107, 83))
            if change == 'size':
                image.layout.size.height = 83
                image.style.height = '83px'
            elif change == 'background':
                image.type = 'container'
            else:
                image.figma.render_bounds_position.x = 167
            self.export._record_crop_info_if_needed(change, image)
            self.assertIn(change, self.export._node_id_crop_info)
            self.assertNotIn(change, self.export._node_id_root_clip_info)

    def test_visible_only_export_is_padded_and_full_export_is_preserved(self):
        self.export._record_crop_info_if_needed('a', image_component())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'image.png'
            Image.new('RGBA', (75, 429), 'red').save(path)
            self.export._normalize_root_clipped_image(str(path), 'a', 2)
            with Image.open(path) as im:
                self.assertEqual(im.size, (1057, 429))
                self.assertEqual(im.getpixel((0, 0)), (255, 0, 0, 255))
                self.assertEqual(im.getpixel((100, 0))[3], 0)
            Image.new('RGBA', (1058, 430), 'blue').save(path)
            self.export._normalize_root_clipped_image(str(path), 'a', 2)
            with Image.open(path) as im:
                self.assertEqual(im.size, (1058, 430))
                self.assertEqual(im.getpixel((100, 0)), (0, 0, 255, 255))

    def test_left_and_top_clipped_export_keeps_offset_at_multiple_scales(self):
        self.export._record_crop_info_if_needed(
            'offset', image_component(bbox=(-20, -10, 100, 60), rendered=(0, 0, 80, 50)))
        with tempfile.TemporaryDirectory() as tmp:
            for scale in (1, 2, 3):
                with self.subTest(scale=scale):
                    path = Path(tmp) / f'image-{scale}.png'
                    Image.new('RGBA', (80 * scale, 50 * scale), 'red').save(path)
                    self.export._normalize_root_clipped_image(str(path), 'offset', scale)
                    with Image.open(path) as im:
                        self.assertEqual(im.size, (100 * scale, 60 * scale))
                        self.assertEqual(im.getpixel((0, 0))[3], 0)
                        self.assertEqual(im.getpixel((20 * scale, 10 * scale)), (255, 0, 0, 255))

    def test_nested_left_clip_preserves_visible_pixels_in_emitted_box(self):
        image = image_component(bbox=(-23, 10, 64, 64), rendered=(24, 10, 17, 64))
        image.layout.size.width = 41
        image.style.width = '41px'
        self.export._record_crop_info_if_needed('nested', image)
        self.assertIn('nested', self.export._node_id_root_clip_info)
        self.assertNotIn('nested', self.export._node_id_crop_info)
        with tempfile.TemporaryDirectory() as tmp:
            for scale in (1, 2, 3):
                path = Path(tmp) / f'{scale}.png'
                Image.new('RGBA', (17 * scale, 64 * scale), 'red').save(path)
                self.export._normalize_root_clipped_image(str(path), 'nested', scale)
                with Image.open(path) as result:
                    self.assertEqual(result.size, (41 * scale, 64 * scale))
                    self.assertEqual(result.getpixel((0, 0))[3], 0)
                    self.assertEqual(result.getpixel((24 * scale, 0)), (255, 0, 0, 255))
                Image.new('RGBA', (64 * scale, 64 * scale), 'blue').save(path)
                self.export._normalize_root_clipped_image(str(path), 'nested', scale)
                with Image.open(path) as result:
                    self.assertEqual(result.size, (41 * scale, 64 * scale))
                    self.assertEqual(result.getpixel((0, 0)), (0, 0, 255, 255))

    def test_nested_left_clip_rejects_different_css_size(self):
        image = image_component(bbox=(-23, 10, 64, 64), rendered=(24, 10, 17, 64))
        image.layout.size.width = 41
        image.style.width = '100%'
        self.export._record_crop_info_if_needed('nested', image)
        self.assertNotIn('nested', self.export._node_id_root_clip_info)
        self.assertIn('nested', self.export._node_id_crop_info)


class HomebarModeTest(unittest.TestCase):
    def test_preserve_keeps_bottom_but_default_still_crops(self):
        for preserve in (False, True):
            with self.subTest(preserve=preserve):
                root = NS(data=NS(height=3404, extra_dict={}))
                tree = NS(root='root', get_node=lambda uid: root)
                with patch('mdap_u2c.dsl_processors.layout.find_special_control.get_top_bar_heigth', return_value=(0, False)), \
                     patch('mdap_u2c.dsl_processors.layout.find_special_control.find_homebar_control', return_value=(True, ['bar'], True, 34)), \
                     patch('mdap_u2c.dsl_processors.layout.find_special_control.bg_image_remove_sys_bar', return_value='cropped') as crop, \
                     patch('mdap_u2c.dsl_processors.layout.find_special_control.tree_remove_sys_bar') as remove:
                    result = remove_sys_bar(tree, 'original', preserve_homebar=preserve)
                self.assertEqual(result[0], 'original' if preserve else 'cropped')
                self.assertEqual(result[2], 0 if preserve else 34)
                self.assertEqual(remove.call_args.args[2:4], (0, False) if preserve else (34, True))
                self.assertEqual(crop.called, not preserve)


if __name__ == '__main__':
    unittest.main()
