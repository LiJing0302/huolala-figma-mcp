import unittest

from mdap_u2c.enums import dsl_enum
from mdap_u2c.figma.component_converters.style.style import StyleConverter
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService


class TextShadowTest(unittest.TestCase):
    def test_text_shadow_is_not_drawn_as_a_rectangle(self):
        node = {"type": "TEXT", "effects": [
            {"type": "INNER_SHADOW", "offset": {"x": 1, "y": 1}, "radius": 2,
             "color": {"r": 1, "g": 0, "b": 0, "a": 1}},
            {"type": "DROP_SHADOW", "offset": {"x": 2, "y": 3}, "radius": 4,
             "color": {"r": 0, "g": 0, "b": 0, "a": 1}},
        ]}
        style = StyleConverter().set_data(dsl_enum.ComponentType.TEXT, node).get_common_style()
        self.assertIsNone(style.box_shadow)
        css = DslToWebCodeService._build_style(style)
        self.assertIn("text-shadow: 2px 3px 4px", css)
        self.assertNotIn("inset", css)

    def test_container_inner_shadow_is_preserved(self):
        node = {"type": "FRAME", "effects": [{"type": "INNER_SHADOW", "radius": 2,
                                                "color": {"r": 0, "g": 0, "b": 0, "a": 1}}]}
        style = StyleConverter().set_data(dsl_enum.ComponentType.CONTAINER, node).get_common_style()
        self.assertIn("inset", style.box_shadow)
        self.assertIsNone(style.text_shadow)


if __name__ == "__main__":
    unittest.main()
