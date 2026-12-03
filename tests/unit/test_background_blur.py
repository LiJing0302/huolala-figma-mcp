"""Background blur survives conversion, optimization and HTML generation."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import msgspec

from mdap_u2c.dsl_processors.layout.image_merge import icon_merge
from mdap_u2c.dsl_processors.layout.remove_redundancy import same_color_with_parent
from mdap_u2c.enums import dsl_enum
from mdap_u2c.figma.check.image_merge_check import ImageMergeCheck
from mdap_u2c.figma.component_converters.style.style import StyleConverter
from mdap_u2c.models.dsl_model import Style
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService
from mdap_u2c.utils.component_style_utils import is_transparent_container, is_transparent_control


def convert(effects, component_type=dsl_enum.ComponentType.CONTAINER):
    return StyleConverter().set_data(component_type, {"id": "test", "type": "FRAME", "effects": effects}).get_common_style()


class BackgroundBlurTest(unittest.TestCase):
    def test_uniform_blur_reaches_dsl_and_css_with_shadows(self):
        effects = [{"type": "BACKGROUND_BLUR", "visible": True, "radius": 12},
                   {"type": "DROP_SHADOW", "radius": 4, "color": {"a": 1}}]
        style = convert(effects)
        self.assertEqual(style.backdrop_filter, "blur(6px)")
        self.assertEqual(msgspec.json.decode(msgspec.json.encode(style))["backdrop_filter"], "blur(6px)")
        css = DslToWebCodeService._build_style(style)
        self.assertIn("backdrop-filter: blur(6px)", css)
        self.assertIn("box-shadow:", css)

    def test_fractional_zero_hidden_invalid_and_unrelated_effects(self):
        for radius, expected in ((3, "blur(1.5px)"), (2.5, "blur(1.25px)")):
            with self.subTest(radius=radius):
                self.assertEqual(convert([{"type": "BACKGROUND_BLUR", "radius": radius}]).backdrop_filter, expected)
        for effect in ({"type": "BACKGROUND_BLUR", "radius": 0},
                       {"type": "BACKGROUND_BLUR", "radius": -1},
                       {"type": "BACKGROUND_BLUR", "radius": float("nan")},
                       {"type": "BACKGROUND_BLUR", "radius": True},
                       {"type": "BACKGROUND_BLUR", "radius": 12, "visible": False},
                       {"type": "LAYER_BLUR", "radius": 12}):
            with self.subTest(effect=effect):
                self.assertIsNone(convert([effect]).backdrop_filter)

    def test_progressive_blur_is_not_misrepresented_as_uniform(self):
        with self.assertLogs("mdap_u2c.figma.component_converters.style.style", level="WARNING"):
            style = convert([{"type": "BACKGROUND_BLUR", "blurType": "PROGRESSIVE", "radius": 12}])
        self.assertIsNone(style.backdrop_filter)

    def test_image_and_multiple_effects(self):
        style = convert([{"type": "BACKGROUND_BLUR", "radius": 4},
                         {"type": "BACKGROUND_BLUR", "radius": 8}], dsl_enum.ComponentType.IMAGE)
        self.assertEqual(style.backdrop_filter, "blur(2px) blur(4px)")

    def test_blur_only_container_is_not_discarded_as_transparent_or_same_color(self):
        style = Style(backdrop_filter="blur(6px)", background_color="rgba(255,255,255,1)")
        comp = NS(type=dsl_enum.ComponentType.CONTAINER, style=style)
        self.assertFalse(is_transparent_container(comp))
        self.assertEqual(is_transparent_control(comp), 2)
        child = NS(data=NS(src=comp))
        parent = NS(data=NS(src=NS(style=Style(background_color="rgba(255,255,255,1)"))))
        tree = NS(root="root", get_node=lambda uid: child, parent=lambda uid: parent)
        self.assertFalse(same_color_with_parent(tree, "child"))
        comp.style.background_color = None
        self.assertFalse(is_transparent_container(comp))

    def test_prevent_flattening_blur_or_its_ancestors(self):
        child = {"type": "RECTANGLE", "effects": [{"type": "BACKGROUND_BLUR", "radius": 12}]}
        group = {"type": "FRAME", "name": "icon", "absoluteRenderBounds": {"width": 20, "height": 20},
                 "children": [child]}
        self.assertFalse(ImageMergeCheck.check(group))
        child["effects"][0]["visible"] = False
        self.assertTrue(ImageMergeCheck.check(group))

        leaf = NS(style=Style(backdrop_filter="blur(6px)"), children=[], layout=NS(size=NS(width=20, height=20)))
        ancestor = NS(style=Style(), children=[leaf], layout=NS(size=NS(width=20, height=20)))
        root = NS(children=[ancestor])
        with patch("mdap_u2c.dsl_processors.layout.image_merge.replace_node_by_image") as flatten:
            icon_merge(root, {})
        flatten.assert_not_called()
        self.assertIs(root.children[0], ancestor)


if __name__ == "__main__":
    unittest.main()
