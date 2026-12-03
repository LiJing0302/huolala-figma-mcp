"""Auto-sized text only compensates a final spacing when Figma geometry supports it."""
import unittest
from unittest.mock import patch

from mdap_u2c.models.dsl_model import (DSL, ContainerComponent, ContainerComponentProps, FigmaInfo, Metadata, Size, Style,
                                       TextComponent, TextComponentProps)
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService
from mdap_u2c.services.export_service import ExportService
from mdap_u2c.utils.text_spacing_utils import correct_centered_auto_text_spacing


def make_text(**style_overrides):
    style = dict(font_family="TestFont", font_size="10px", font_weight=400,
                 letter_spacing="15.7px", text_align="center", white_space="nowrap")
    style.update(style_overrides)
    return TextComponent(id="text", style=Style(**style), props=TextComponentProps(text="新品热销中"),
                         figma=FigmaInfo(node_id="1:1", font_post_script_name="TestFont",
                                         text_auto_resize="WIDTH_AND_HEIGHT",
                                         bounding_box_size=Size(width=113, height=14)))


class _Font:
    def getlength(self, text, features):
        return len(text) * 10 * 100


class TextSpacingCorrectionTest(unittest.TestCase):
    def setUp(self):
        self.parent = ContainerComponent(id="parent", props=ContainerComponentProps(), style=Style(display="flex", flex_direction="column", align_items="center"))
        self.font = patch("mdap_u2c.utils.text_spacing_utils._font", return_value=_Font())
        self.file = patch("mdap_u2c.utils.text_spacing_utils.FontConfig.get_font_file", return_value="test.otf")
        self.weight = patch("mdap_u2c.utils.text_spacing_utils.FontConfig.get_font_weight", return_value=400)
        self.font.start()
        self.file.start()
        self.weight.start()
        self.addCleanup(self.font.stop)
        self.addCleanup(self.file.stop)
        self.addCleanup(self.weight.stop)

    def test_measured_design_width_corrects_export_and_html(self):
        text = make_text()
        metadata = Metadata(url="", node_id="1:1", width=375, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        self.parent.children = [text]
        dsl = DSL(metadata=metadata, components=[self.parent])
        ExportService()._traversal_component(dsl)
        self.assertEqual(text.style.margin_right, "-15.7px")
        self.assertIsNone(text.figma)
        self.assertIn("margin-right: -15.7px", DslToWebCodeService(dsl).to_web_code())

    def test_matches_other_font_sizes_and_latin_text(self):
        text = make_text(letter_spacing="4px")
        text.props.text = "ABCDE"
        text.figma.bounding_box_size = Size(width=66, height=14)
        correct_centered_auto_text_spacing(text, self.parent)
        self.assertEqual(text.style.margin_right, "-4px")

    def test_ambiguous_or_incompatible_layouts_keep_original_style(self):
        variants = [
            {"text_align": "left"}, {"width": "113px"}, {"max_width": "113px"},
            {"white_space": "normal"}, {"overflow": "hidden"}, {"position": "absolute"},
            {"margin": "0 3px"}, {"margin_right": "5px"}, {"font_style": "italic"},
            {"letter_spacing": "0px"}, {"letter_spacing": "0.6px"},
        ]
        for changes in variants:
            with self.subTest(changes=changes):
                text = make_text(**changes)
                if changes.get("letter_spacing") == "0.6px":
                    text.figma.bounding_box_size = Size(width=52.4, height=14)
                before = text.style.margin_right
                correct_centered_auto_text_spacing(text, self.parent)
                self.assertEqual(text.style.margin_right, before)

    def test_unknown_data_and_complex_text_keep_original_style(self):
        for mutate in (
            lambda t: setattr(t.figma, "text_auto_resize", "HEIGHT"),
            lambda t: setattr(t.figma.bounding_box_size, "width", 128.5),
            lambda t: setattr(t.figma, "font_post_script_name", "DifferentFont"),
            lambda t: setattr(t.props, "text", "新品\n热销中"),
            lambda t: setattr(t.props, "text", "新品热销中 "),
            lambda t: setattr(t.props, "text", "新品👨‍👩‍👧"),
            lambda t: setattr(t.props, "text", "مرحبا"),
        ):
            text = make_text()
            mutate(text)
            correct_centered_auto_text_spacing(text, self.parent)
            self.assertIsNone(text.style.margin_right)

    def test_parent_must_center_in_column(self):
        for style in (Style(display="flex", flex_direction="row", align_items="center"),
                      Style(display="flex", flex_direction="column", align_items="stretch"),
                      Style(display="grid", align_items="center")):
            text = make_text()
            correct_centered_auto_text_spacing(text, ContainerComponent(id="parent", props=ContainerComponentProps(), style=style))
            self.assertIsNone(text.style.margin_right)

    def test_fallback_without_raqm_for_simple_text(self):
        class BasicFont:
            def getlength(self, text, **kwargs):
                if kwargs:
                    raise KeyError("no libraqm")
                return 5000
        with patch("mdap_u2c.utils.text_spacing_utils._font", return_value=BasicFont()):
            text = make_text()
            correct_centered_auto_text_spacing(text, self.parent)
            self.assertEqual(text.style.margin_right, "-15.7px")

    def test_unknown_font_keeps_original_style(self):
        with patch("mdap_u2c.utils.text_spacing_utils.FontConfig.get_font_file", return_value=None):
            text = make_text()
            correct_centered_auto_text_spacing(text, self.parent)
            self.assertIsNone(text.style.margin_right)


class ActualFontSpacingTest(unittest.TestCase):
    def test_figma_sample_with_bundled_font_when_available(self):
        from mdap_u2c.config.font_config import FontConfig
        if not FontConfig.get_font_file("PingFangSC-Regular"):
            self.skipTest("The optional PingFang font is not installed")
        parent = ContainerComponent(id="parent", props=ContainerComponentProps(),
                                    style=Style(display="flex", flex_direction="column", align_items="center"))
        text = make_text(font_family="PingFangSC-Regular")
        text.figma.font_post_script_name = "PingFangSC-Regular"
        correct_centered_auto_text_spacing(text, parent)
        self.assertEqual(text.style.margin_right, "-15.7px")


if __name__ == "__main__":
    unittest.main()
