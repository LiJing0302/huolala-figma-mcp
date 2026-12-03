import unittest

from mdap_u2c.enums.dsl_enum import ComponentType
from mdap_u2c.figma.component_converters.style.text_style import TextStyleConverter
from mdap_u2c.figma.component_converters.factory import ComponentFactory
from mdap_u2c.models import common_model
from mdap_u2c.models.dsl_model import (
    BrComponent, BrComponentProps, ContainerComponent, ContainerComponentProps,
    Style, TextComponent, TextComponentProps,
)
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService


class TextVerticalAlignmentTest(unittest.TestCase):
    def setUp(self):
        self.service = DslToWebCodeService(None)

    def text(self, style, value="莎莎同款"):
        return TextComponent(id="text", style=style, props=TextComponentProps(text=value))

    def test_fixed_height_center_preserves_box_and_centers_content(self):
        style = Style(height="27px", font_size="14px", line_height=1.2,
                      vertical_align="middle", text_align="center", margin="8px 0 0 0")
        html = self.service._convert_component(self.text(style))
        self.assertIn('height: 27px', html)
        self.assertIn('margin: 8px 0 0 0', html)
        self.assertIn('justify-content: center', html)
        self.assertIn('text-align: center', html)
        self.assertNotIn('vertical-align: middle', html)
        self.assertEqual(style.display, None)  # rendering must not mutate the DSL

    def test_bottom_and_unconstrained_text(self):
        self.assertIn('justify-content: flex-end', self.service._convert_component(
            self.text(Style(height="30px", vertical_align="bottom"))))
        for style in (Style(vertical_align="middle"), Style(height="auto", vertical_align="middle"),
                      Style(height="27px")):
            self.assertNotIn('inline-flex', self.service._convert_component(self.text(style)))

    def test_clamped_and_ellipsis_properties_stay_on_inner_text(self):
        for display in ('inline-block', '-webkit-box'):
            style = Style(height="40px", width="100px", vertical_align="middle",
                          display=display, overflow="hidden", text_overflow="ellipsis",
                          webkit_line_clamp=2 if display == '-webkit-box' else None,
                          webkit_box_orient='vertical' if display == '-webkit-box' else None)
            html = self.service._convert_component(self.text(style))
            outer, inner = html.split('><span style=', 1)
            self.assertIn('display: inline-flex', outer)
            self.assertNotIn('overflow:', outer)
            self.assertIn('overflow: hidden', inner)
            self.assertIn('text-overflow: ellipsis', inner)
            if display == '-webkit-box':
                self.assertIn('display: -webkit-box', inner)
                self.assertIn('-webkit-line-clamp: 2', inner)

    def test_rich_text_keeps_fragments_inline_and_newlines(self):
        fragment = self.text(Style(height="27px", vertical_align="middle"), 'A ')
        rich = ContainerComponent(id='rich', type=ComponentType.CONTAINER_RICH.value,
            style=Style(height='60px', vertical_align='middle', text_align='right'),
            props=ContainerComponentProps(), children=[fragment,
                BrComponent(id='br', style=Style(), props=BrComponentProps()),
                self.text(Style(font_size='18px'), 'B')])
        html = self.service._convert_component(rich)
        self.assertEqual(html.count('inline-flex'), 1)
        self.assertIn('justify-content: center', html)
        self.assertIn('text-align: right', html)
        self.assertIn('A </span><br /><span', html)

    def test_figma_semantic_and_nonstandard_display_fallback(self):
        style = TextStyleConverter.get_style_with_style(Style(height='27px'),
                                                       {'fontSize': 14, 'textAlignVertical': 'CENTER'})
        self.assertIn('justify-content: center', self.service._convert_component(self.text(style)))
        style.display = 'grid'
        self.assertNotIn('inline-flex', self.service._convert_component(self.text(style)))

    def test_auto_resize_reads_figma_style_and_legacy_node(self):
        for node in ({'style': {'textAutoResize': 'WIDTH_AND_HEIGHT'}},
                     {'style': {}, 'textAutoResize': 'WIDTH_AND_HEIGHT'}):
            style = Style()
            TextStyleConverter._resolve_text_wrap_default(style, node['style'], 12, node)
            self.assertEqual(style.white_space, 'nowrap')
            info = ComponentFactory._build_figma_info({**node, 'type': 'TEXT'},
                                                       common_model.Rect(x=0, y=0, width=20, height=10))
            self.assertEqual(info.text_auto_resize, 'WIDTH_AND_HEIGHT')


if __name__ == '__main__':
    unittest.main()
