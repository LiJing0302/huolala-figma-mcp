import unittest
from html.parser import HTMLParser

from mdap_u2c.enums.dsl_enum import ComponentType
from mdap_u2c.models.dsl_model import (
    BrComponent, BrComponentProps, ContainerComponent, ContainerComponentProps,
    Style, TextComponent, TextComponentProps, Layout, Position, Size, FigmaInfo,
)
from mdap_u2c.figma.component_converters.rich_text_resolver import RichTextResolver
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService


class TextReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.parts.append("\n")


class RichTextHtmlTest(unittest.TestCase):
    def test_figma_box_alignment_does_not_shift_inline_runs(self):
        node = {
            'type': 'TEXT', 'characters': '5小时25分钟',
            'style': {'fontSize': 14, 'textAlignVertical': 'CENTER'},
            'styleOverrideTable': {'1': {'fontSize': 12}},
            'characterStyleOverrides': [0, 1, 1, 0, 0, 1, 1],
        }
        rich = RichTextResolver.create_component(
            node=node, layout=Layout(position=Position(x=0, y=0), size=Size(width=80, height=20)),
            style=Style(height='20px'), component_id='rich', figma_info=FigmaInfo(node_id='1:2'))
        self.assertEqual(rich.style.vertical_align, 'middle')
        self.assertTrue(all(child.style.vertical_align is None for child in rich.children))
        html = DslToWebCodeService(None)._convert_component(rich)
        self.assertIn('justify-content: center', html)
        self.assertNotIn('vertical-align: middle', html)

    def test_figma_rich_text_uses_actual_fragment_size_for_line_box(self):
        node = {
            "type": "TEXT", "characters": "¥560",
            "style": {"fontSize": 19.2, "fontPostScriptName": "SFProDisplay-Semibold",
                      "lineHeightUnit": "INTRINSIC_%", "lineHeightPx": 22.848},
            "styleOverrideTable": {"1": {"fontSize": 8}, "2": {"fontSize": 12}},
            "characterStyleOverrides": [1, 2, 2, 2],
            "absoluteBoundingBox": {"width": 28, "height": 14},
            "absoluteRenderBounds": {"width": 28, "height": 14},
        }
        rich = RichTextResolver.create_component(
            node=node, layout=Layout(position=Position(x=0, y=0), size=Size(width=28, height=14)),
            style=Style(), component_id="rich", figma_info=FigmaInfo(node_id="1:2"))
        self.assertEqual(rich.style.font_size, "12px")
        self.assertEqual([part.style.font_size for part in rich.children], ["8px", "12px"])

    def test_oversized_default_font_does_not_expand_single_line(self):
        children = [TextComponent(id="yen", style=Style(font_size="8px"), props=TextComponentProps(text="¥")),
                    TextComponent(id="value", style=Style(font_size="12px"), props=TextComponentProps(text="560"))]
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  style=Style(font_size="19.2px", line_height=1.19),
                                  layout=Layout(position=Position(x=0, y=0), size=Size(width=35, height=14)),
                                  props=ContainerComponentProps(), children=children)
        RichTextResolver._fix_oversized_single_line_strut(rich)
        self.assertEqual(rich.style.font_size, "12px")
        self.assertEqual([c.style.font_size for c in children], ["8px", "12px"])
        rich.style.font_size = "19.2px"
        rich.children.append(BrComponent(id="br", style=Style(), props=BrComponentProps()))
        RichTextResolver._fix_oversized_single_line_strut(rich)
        self.assertEqual(rich.style.font_size, "19.2px")
        rich.children.pop()
        rich.style.line_height = "23px"
        RichTextResolver._fix_oversized_single_line_strut(rich)
        self.assertEqual(rich.style.font_size, "19.2px")

    def test_fragments_keep_original_whitespace_styles_and_line_break(self):
        children = [
            TextComponent(id="s", style=Style(font_size="16px"), props=TextComponentProps(text="S")),
            TextComponent(id="rest", style=Style(font_size="17px"), props=TextComponentProps(text="mart life ")),
            BrComponent(id="br", style=Style(), props=BrComponentProps()),
            TextComponent(id="last", style=Style(), props=TextComponentProps(text="会员 & more")),
        ]
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  style=Style(), props=ContainerComponentProps(), children=children)
        service = DslToWebCodeService(None)
        html = service._convert_component(rich, 4)
        reader = TextReader()
        reader.feed(html.lstrip())
        self.assertEqual("".join(reader.parts), "Smart life \n会员 & more")
        self.assertIn('font-size: 16px', html)
        self.assertIn('font-size: 17px', html)
        self.assertIn('</span><span', html)

    def test_ordinary_container_retains_formatting(self):
        child = TextComponent(id="text", style=Style(), props=TextComponentProps(text="hello"))
        parent = ContainerComponent(id="parent", style=Style(), props=ContainerComponentProps(), children=[child])
        html = DslToWebCodeService(None)._convert_component(parent, 0)
        self.assertIn('>\n    <span', html)

    def test_preserves_spaces_across_fragments_without_mutating_styles(self):
        children = [
            TextComponent(id="a", style=Style(white_space="nowrap"), props=TextComponentProps(text="购买家电立享  ")),
            TextComponent(id="b", style=Style(), props=TextComponentProps(text="  折优惠")),
        ]
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  style=Style(white_space="nowrap"), props=ContainerComponentProps(), children=children)
        html = DslToWebCodeService(None)._convert_component(rich)
        self.assertEqual(html.count("white-space: pre"), 2)
        self.assertIn("立享  </span><span", html)
        self.assertEqual(rich.style.white_space, "nowrap")
        self.assertEqual(children[0].style.white_space, "nowrap")

    def test_preserves_only_significant_whitespace_and_existing_wrap_policy(self):
        service = DslToWebCodeService(None)
        for text, existing, expected in [
            ("one two", "nowrap", "nowrap"),
            ("  one", "nowrap", "pre"),
            ("one  two", "normal", "pre-wrap"),
            ("one  two", None, "pre-wrap"),
            ("one  two", "pre-line", "pre-line"),
            ("one\n two", "normal", "pre-wrap"),
        ]:
            with self.subTest(text=text, existing=existing):
                component = TextComponent(id="text", style=Style(white_space=existing), props=TextComponentProps(text=text))
                self.assertIn(f"white-space: {expected}", service._convert_component(component))

    def test_aligned_truncated_text_retains_ellipsis_and_spaces(self):
        component = TextComponent(id="text", style=Style(white_space="nowrap", height="20px",
                                  vertical_align="middle", overflow="hidden", text_overflow="ellipsis"),
                                  props=TextComponentProps(text="one  two"))
        html = DslToWebCodeService(None)._convert_component(component)
        self.assertIn("white-space: pre", html)
        self.assertIn("text-overflow: ellipsis", html)
        self.assertIn("overflow: hidden", html)

    def test_rich_text_trailing_spaces_do_not_expand_auto_width(self):
        children = [TextComponent(id="first", style=Style(), props=TextComponentProps(text="S")),
                    TextComponent(id="rest", style=Style(), props=TextComponentProps(text="mart life   "))]
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  style=Style(white_space="nowrap"), props=ContainerComponentProps(), children=children)
        html = DslToWebCodeService(None)._convert_component(rich)
        self.assertIn("white-space: nowrap", html)
        self.assertNotIn("white-space: pre", html)
        self.assertIn("mart life   </span>", html)

    def test_auto_width_preserves_interior_and_collapses_trailing_spaces_across_fragments(self):
        children = [TextComponent(id="a", style=Style(), props=TextComponentProps(text="Smart  life ")),
                    TextComponent(id="b", style=Style(), props=TextComponentProps(text="  "))]
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  text_auto_resize="WIDTH_AND_HEIGHT", style=Style(white_space="nowrap"),
                                  props=ContainerComponentProps(), children=children)
        html = DslToWebCodeService(None)._convert_component(rich)
        reader = TextReader()
        reader.feed(html)
        self.assertEqual("".join(reader.parts), "Smart  life   ")
        self.assertIn("white-space: pre", html)
        self.assertEqual(html.count('<span style="white-space: nowrap">'), 2)
        self.assertIn("Smart  life<span", html)

    def test_trailing_adjustment_requires_single_line_auto_width_evidence(self):
        for mode, white_space, expect in [("WIDTH_AND_HEIGHT", "nowrap", True),
                                          ("WIDTH_AND_HEIGHT", "normal", False),
                                          ("HEIGHT", "nowrap", False),
                                          (None, "nowrap", False)]:
            with self.subTest(mode=mode, white_space=white_space):
                text = TextComponent(id="text", text_auto_resize=mode, style=Style(white_space=white_space),
                                     props=TextComponentProps(text="one  two   "))
                html = DslToWebCodeService(None)._convert_component(text)
                self.assertEqual('<span style="white-space: nowrap">   </span>' in html, expect)
                reader = TextReader()
                reader.feed(html)
                self.assertEqual("".join(reader.parts), "one  two   ")

        for style, text_value in [
            (Style(white_space="pre"), "one  two   "),
            (Style(white_space="nowrap", text_align="center"), "one  two   "),
            (Style(white_space="nowrap", text_align="right"), "one  two   "),
            (Style(white_space="nowrap", width="120px"), "one  two   "),
            (Style(white_space="nowrap", max_width="120px", text_overflow="ellipsis"), "one  two   "),
            (Style(white_space="nowrap"), "one  two\nthree   "),
        ]:
            with self.subTest(style=style, text=text_value):
                text = TextComponent(id="text", text_auto_resize="WIDTH_AND_HEIGHT", style=style,
                                     props=TextComponentProps(text=text_value))
                html = DslToWebCodeService(None)._convert_component(text)
                self.assertNotIn('<span style="white-space: nowrap">   </span>', html)

    def test_explicit_preserved_whitespace_on_fragment_is_not_overridden(self):
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  text_auto_resize="WIDTH_AND_HEIGHT", style=Style(white_space="nowrap"),
                                  props=ContainerComponentProps(), children=[
                                      TextComponent(id="a", style=Style(), props=TextComponentProps(text="one  two")),
                                      TextComponent(id="b", style=Style(white_space="pre"), props=TextComponentProps(text="   "))])
        html = DslToWebCodeService(None)._convert_component(rich)
        self.assertNotIn('<span style="white-space: nowrap">   </span>', html)
        self.assertIn('white-space: pre">   </span>', html)


if __name__ == "__main__":
    unittest.main()
