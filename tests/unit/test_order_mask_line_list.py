import unittest
from mdap_u2c.enums.dsl_enum import ComponentType
from mdap_u2c.figma.component_converters.factory import ComponentFactory
from mdap_u2c.figma.component_converters.type_resolver import TypeResolver
from mdap_u2c.figma.component_converters.coordinate_resolver import CoordinateResolver
from mdap_u2c.figma.component_converters.style.style import StyleConverter
from mdap_u2c.figma.component_converters.rich_text_resolver import RichTextResolver
from mdap_u2c.models.dsl_model import Style
from mdap_u2c.services.figma_service import FigmaService


def box(x, y, w, h):
    return dict(x=x, y=y, width=w, height=h)


class MaskLineListTest(unittest.TestCase):
    def test_opaque_rectangular_mask_keeps_clip(self):
        bounds = box(10, 20, 351, 98)
        mask = dict(type='RECTANGLE', isMask=True, maskType='ALPHA', absoluteBoundingBox=bounds,
                    fills=[dict(type='SOLID', color=dict(r=1, g=1, b=1, a=1))], cornerRadius=12)
        group = dict(type='GROUP', absoluteBoundingBox=bounds, children=[mask, dict(type='GROUP')])
        self.assertTrue(FigmaService._check_visible(mask))
        self.assertFalse(FigmaService._check_visible(dict(mask, visible=False)))
        style = Style()
        ComponentFactory._apply_simple_alpha_mask(group, style)
        self.assertEqual((style.overflow, style.border_radius), ('hidden', '12px'))
        mask['opacity'] = .5
        style = Style()
        ComponentFactory._apply_simple_alpha_mask(group, style)
        self.assertIsNone(style.overflow)

    def test_simple_vector_line_is_drawn_in_css(self):
        n = dict(type='VECTOR', rotation=9.064079620202367e-08, absoluteBoundingBox=box(10, 20, 327, .00003),
                 absoluteRenderBounds=box(10, 19.75, 327, .5), fills=[],
                 strokes=[dict(type='SOLID', opacity=.1, color=dict(r=0, g=0, b=0, a=1))],
                 strokeWeight=.5)
        self.assertEqual(TypeResolver(n).get_type(), ComponentType.CONTAINER)
        style = StyleConverter().set_data(ComponentType.CONTAINER, n).get_common_style()
        self.assertEqual(style.background_color, 'rgba(0,0,0,0.1)')
        self.assertIsNone(style.border_width)
        resolver = CoordinateResolver(dict(id='root', absoluteBoundingBox=box(0, 0, 375, 812)))
        rect = resolver.set_check_node(n, ComponentType.CONTAINER).get_position()
        self.assertEqual((rect.y, rect.width, rect.height), (19.75, 327, .5))
        n['strokeDashes'] = [2, 2]
        self.assertEqual(TypeResolver(n).get_type(), ComponentType.IMAGE)
        n['strokeDashes'] = []
        n['rotation'] = .01
        self.assertEqual(TypeResolver(n).get_type(), ComponentType.IMAGE)

    def test_simple_ordered_list_uses_font_relative_indent(self):
        node = dict(characters='title\nfirst\nsecond', style=dict(fontSize=12),
                    lineTypes=['NONE', 'ORDERED', 'ORDERED'], lineIndentations=[0, 1, 1])
        result = RichTextResolver._resolve_rich_text(node, 'parent')
        ordered = next(c for c in result if c.type == ComponentType.ORDERED_LIST)
        self.assertEqual(ordered.style.padding_inline_start, '1.5em')
        node['lineIndentations'] = [0, 1, 2]
        result = RichTextResolver._resolve_rich_text(node, 'parent')
        self.assertEqual(next(c for c in result if c.type == ComponentType.ORDERED_LIST).style.padding_inline_start, '16px')


if __name__ == '__main__':
    unittest.main()
