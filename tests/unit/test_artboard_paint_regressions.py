import unittest

from mdap_u2c.enums.dsl_enum import ComponentType
from mdap_u2c.figma.component_converters.type_resolver import TypeResolver
from mdap_u2c.models.dsl_model import ContainerComponent, ContainerComponentProps, DSL, Metadata, Style, FigmaInfo, Size
from types import SimpleNamespace
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService
from mdap_u2c.services.export_service import ExportService
from mdap_u2c.utils.component_style_utils import is_transparent_control


class ArtboardPaintRegressionTest(unittest.TestCase):
    def test_outside_border_only_rectangle_paints_outside_its_box(self):
        def make():
            return SimpleNamespace(type='container', children=[],
                figma=FigmaInfo(type='RECTANGLE', stroke_align='OUTSIDE',
                                bounding_box_size=Size(width=399, height=94)),
                layout=SimpleNamespace(size=Size(width=399, height=94)),
                style=Style(border_style='solid', border_width='1.5px',
                            border_color='rgba(255,255,255,1)', border_radius='12px'))
        node = make()
        ExportService._preserve_outside_rectangle_stroke(node, object())
        self.assertEqual(node.style.box_shadow, '0 0 0 1.5px rgba(255,255,255,1)')
        self.assertIsNone(node.style.border_width)
        self.assertEqual(node.style.border_radius, '12px')

        for case in ('inside', 'center', 'fill', 'children', 'sides', 'shadow', 'resized', 'root'):
            with self.subTest(case=case):
                node = make()
                parent = object()
                if case in ('inside', 'center'):
                    node.figma.stroke_align = case.upper()
                elif case == 'fill':
                    node.style.background_color = 'rgba(0,0,0,1)'
                elif case == 'children':
                    node.children = [object()]
                elif case == 'sides':
                    node.style.border_left_width = '1px'
                elif case == 'shadow':
                    node.style.box_shadow = '0 1px 2px red'
                elif case == 'resized':
                    node.layout.size.width = 398
                else:
                    parent = None
                ExportService._preserve_outside_rectangle_stroke(node, parent)
                self.assertEqual(node.style.border_width, '1.5px')

    def test_border_only_does_not_occlude_its_interior(self):
        node = ContainerComponent(id='border', props=ContainerComponentProps(),
            style=Style(border_style='solid', border_width='1.5px', border_color='rgba(255,255,255,1)'))
        self.assertEqual(is_transparent_control(node), 2)
        node.style.background_color = 'rgba(255,255,255,1)'
        self.assertEqual(is_transparent_control(node), 0)

    def test_subtract_without_visible_operands_still_exports_a_shape(self):
        node = {'type': 'BOOLEAN_OPERATION', 'booleanOperation': 'SUBTRACT', 'children': [],
                'absoluteBoundingBox': {'x': 0, 'y': 0, 'width': 127, 'height': 88},
                'absoluteRenderBounds': {'x': 0, 'y': 0, 'width': 127, 'height': 88}}
        self.assertEqual(TypeResolver(node).get_type(), ComponentType.IMAGE)

    def test_only_inside_root_stroke_uses_layout_free_outline(self):
        metadata = Metadata(url='', node_id='1:2', width=100, height=100, name='', image_url='',
                            file_key='', image_scale=1, extra_dict={'root_stroke_align': 'INSIDE'})
        root = ContainerComponent(id='root', props=ContainerComponentProps(),
                                  style=Style(width='100px', border_style='solid', border_width='1px',
                                              border_color='rgba(1,2,3,1)'))
        service = DslToWebCodeService(DSL(version='1', metadata=metadata, components=[root]))
        html = service.to_web_code()
        self.assertIn('outline: 1px solid rgba(1,2,3,1)', html)
        self.assertIn('outline-offset: -1px', html)
        self.assertNotIn('border-width: 1px', html)
        self.assertEqual(root.style.border_width, '1px')
        metadata.extra_dict['root_stroke_align'] = 'OUTSIDE'
        self.assertIn('border-width: 1px', service.to_web_code())


if __name__ == '__main__':
    unittest.main()
