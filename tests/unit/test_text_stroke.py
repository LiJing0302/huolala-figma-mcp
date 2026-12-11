import unittest

from mdap_u2c.figma.component_converters.style.text_style import TextStyleConverter
from mdap_u2c.models.dsl_model import Style, TextComponent, TextComponentProps
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService


GREEN = {"type": "SOLID", "color": {"r": 0, "g": 180 / 255, "b": 42 / 255}}


class TextStrokeTest(unittest.TestCase):
    def render(self, node):
        style = TextStyleConverter.get_style_with_node(Style(), node)
        component = TextComponent(id="text", style=style, props=TextComponentProps(text="国补"))
        return style, DslToWebCodeService(None)._convert_component(component)

    def test_unfilled_text_with_stroke(self):
        style, html = self.render({"style": {}, "fills": [], "strokes": [GREEN], "strokeWeight": 0.5})
        self.assertEqual(style.color, "rgba(0,180,42,1)")
        self.assertNotIn("text-stroke", html)
        self.assertIn("color: rgba(0,180,42,1)", html)

    def test_hidden_fill_uses_stroke_color(self):
        style, _ = self.render({"style": {}, "fills": [{**GREEN, "visible": False}],
                                "strokes": [GREEN], "strokeWeight": 0.5})
        self.assertEqual(style.color, "rgba(0,180,42,1)")

    def test_fill_and_stroke_are_independent(self):
        red = {"type": "SOLID", "color": {"r": 1, "g": 0, "b": 0}}
        style, html = self.render({"style": {}, "fills": [red], "strokes": [{**GREEN, "opacity": 0.5}], "strokeWeight": 1})
        self.assertEqual(style.color, "rgba(255,0,0,1)")
        self.assertIn("-webkit-text-stroke: 1px rgba(0,180,42,0.5)", html)

    def test_ordinary_and_hidden_strokes_unchanged(self):
        for node in (
            {"fills": [], "strokes": [], "strokeWeight": 1},
            {"fills": [], "strokes": [{**GREEN, "visible": False}], "strokeWeight": 1},
            {"fills": [], "strokes": [GREEN], "strokeWeight": 0},
            {"fills": [], "strokes": [{"type": "GRADIENT_LINEAR"}], "strokeWeight": 1},
        ):
            style, html = self.render({"style": {}, **node})
            self.assertIsNone(style.color)
            self.assertNotIn("text-stroke", html)


if __name__ == "__main__":
    unittest.main()
