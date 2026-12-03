import unittest

from mdap_u2c.enums import dsl_enum
from mdap_u2c.figma.component_converters.style.style import StyleConverter
from mdap_u2c.figma.optimizer.component_after_optimizer import ComponentAfterOptimizer
from mdap_u2c.models.dsl_model import Style, Layout, Position, Size
from mdap_u2c.models.dsl_model.container_component import ContainerComponent, ContainerComponentProps
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService
from mdap_u2c.utils.component_style_utils import have_border, is_transparent_container


def convert(weights=None, stroke_weight=1):
    node = {
        "type": "FRAME",
        "strokeWeight": stroke_weight,
        "strokes": [{"type": "SOLID", "color": {"r": 1, "g": 0, "b": 0, "a": 1}}],
    }
    if weights is not None:
        node["individualStrokeWeights"] = weights
    return StyleConverter().set_data(dsl_enum.ComponentType.CONTAINER, node).get_common_style()


def component(style):
    return ContainerComponent(id="test", style=style, props=ContainerComponentProps(),
                              layout=Layout(position=Position(x=10, y=20),
                                            size=Size(width=100, height=40)))


class IndividualStrokeWeightsTest(unittest.TestCase):
    def test_right_border_is_emitted_and_container_is_retained(self):
        style = convert({"top": 0, "right": 0.5, "bottom": 0, "left": 0})
        css = DslToWebCodeService._build_style(style)
        for declaration in ("border-top-width: 0px", "border-right-width: 0.5px",
                            "border-bottom-width: 0px", "border-left-width: 0px"):
            self.assertIn(declaration, css)
        self.assertIsNone(style.border_width)
        self.assertTrue(have_border(component(style)))
        self.assertFalse(is_transparent_container(component(style)))

    def test_complete_different_widths_and_all_zero(self):
        style = convert({"top": 1, "right": 2, "bottom": 3, "left": 4})
        self.assertEqual((style.border_top_width, style.border_right_width,
                          style.border_bottom_width, style.border_left_width),
                         ("1px", "2px", "3px", "4px"))
        zero = convert(dict.fromkeys(("top", "right", "bottom", "left"), 0))
        self.assertFalse(have_border(component(zero)))
        self.assertTrue(is_transparent_container(component(zero)))

    def test_absent_or_invalid_individual_data_preserves_legacy_width(self):
        for weights in (None, {"right": 1}, {"top": 0, "right": -1, "bottom": 0, "left": 0},
                        {"top": 0, "right": float("nan"), "bottom": 0, "left": 0},
                        {"top": 0, "right": True, "bottom": 0, "left": 0}):
            with self.subTest(weights=weights):
                style = convert(weights, 2)
                self.assertEqual(style.border_width, "2px")
                self.assertIsNone(style.border_right_width)
                self.assertTrue(have_border(component(style)))

    def test_individual_zero_overrides_uniform_width(self):
        style = Style(border_color="red", border_width="2px", border_top_width="0px",
                      border_bottom_width="0px", border_left_width="0px", border_right_width="0px")
        self.assertFalse(have_border(component(style)))
        self.assertIsNone(ComponentAfterOptimizer._get_border_width_info(style))
        style.border_right_width = "0.5px"
        widths = ComponentAfterOptimizer._get_border_width_info(style)
        self.assertEqual((widths.top, widths.right, widths.bottom, widths.left), (0, 0.5, 0, 0))
        inner = ComponentAfterOptimizer._get_new_component_layout(component(style).layout, widths)
        self.assertEqual((inner.position.x, inner.position.y, inner.size.width, inner.size.height),
                         (10, 20, 99.5, 40))

    def test_no_width_is_transparent(self):
        self.assertTrue(is_transparent_container(component(Style(border_color="red"))))


if __name__ == "__main__":
    unittest.main()
