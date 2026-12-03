import copy
import unittest

from treelib import Tree

from mdap_u2c.dsl_processors.layout import tree_rebuild, calc_layout_position, flex_provenance
from mdap_u2c.dsl_processors.layout.dsl_preprocess_and_to_tree import TreeExtraInfo, dsl_to_tree
from mdap_u2c.enums import dsl_enum as E
from mdap_u2c.models.dsl_model import Flexbox, Layout, Position, Size, Spacing, Style
from mdap_u2c.models.dsl_model.container_component import ContainerComponent, ContainerComponentProps
from mdap_u2c.models.dsl_model.text_component import TextComponent, TextComponentProps


def make_case(direction=E.FlexDirection.ROW, justify=E.JustifyContent.FLEX_START,
              align=E.AlignItems.CENTER, width=20, child_width=20):
    child = TextComponent(id="text", props=TextComponentProps(text="券"),
                          style=Style(font_size="14px", line_height="20px", height="20px"),
                          layout=Layout(position=Position(x=0, y=0), size=Size(width=child_width, height=20)))
    parent = ContainerComponent(id="parent", props=ContainerComponentProps(),
        layout=Layout(position=Position(x=0, y=0), size=Size(width=width, height=20),
                      display=E.DisplayMode.FLEX,
                      flexbox=Flexbox(direction=direction, justify_content=justify,
                                      align_items=align, wrap=E.FlexWrap.NOWRAP)),
        style=Style(width=f"{width}px", height="20px", border_width="1.5px",
                    border_style="solid", box_sizing="border-box"), children=[child])
    snapshot = flex_provenance.capture([parent])
    tree = Tree()
    info = TreeExtraInfo()
    info.root_width, info.root_height = width, 20
    dsl_to_tree(parent, tree, None, info)
    return tree, snapshot


class SingleFlexPreservationTest(unittest.TestCase):
    def calculate(self, tree, snapshot):
        parent = tree.get_node(tree.root)
        children = tree.children(tree.root)
        calc_layout_position.calc_flex_relative_layout(tree, parent, children, {flex_provenance.KEY: snapshot})
        return parent.data.src.style, children[0].data.src.style

    def test_coupon_preserves_original_alignment_and_text_sizing(self):
        tree, snapshot = make_case()
        parent, child = self.calculate(tree, snapshot)
        self.assertEqual((parent.flex_direction, parent.justify_content, parent.align_items),
                         ("row", "flex-start", "center"))
        self.assertIsNone(child.height)
        self.assertIsNone(child.margin_bottom)

    def test_vertical_and_padding_are_preserved_together(self):
        tree, snapshot = make_case(E.FlexDirection.COLUMN, E.JustifyContent.CENTER, E.AlignItems.FLEX_END)
        parent_node = tree.get_node(tree.root)
        parent_node.data.src.layout.padding = Spacing(top=2, right=3, bottom=4, left=5)
        snapshot["parent"] = (snapshot["parent"][0], copy.deepcopy(parent_node.data.src.layout), snapshot["parent"][2])
        parent, _ = self.calculate(tree, snapshot)
        self.assertEqual((parent.flex_direction, parent.justify_content, parent.align_items),
                         ("column", "center", "flex-end"))
        self.assertEqual((parent.padding_top, parent.padding_right, parent.padding_bottom, parent.padding_left),
                         ("2px", "3px", "4px", "5px"))

    def test_changed_child_relationship_falls_back(self):
        tree, snapshot = make_case()
        tree.children(tree.root)[0].data.src.id = "replaced"
        flex_provenance.invalidate_changed_tree(snapshot, tree)
        parent, _ = self.calculate(tree, snapshot)
        self.assertEqual(parent.flex_direction, "column")
        self.assertEqual(parent.justify_content, "flex-end")

    def test_changed_geometry_and_pre_tree_merge_invalidate(self):
        tree, snapshot = make_case()
        tree.children(tree.root)[0].data.x += 1
        flex_provenance.invalidate_changed_tree(snapshot, tree)
        self.assertNotIn("parent", snapshot)
        tree, snapshot = make_case()
        component = tree.get_node(tree.root).data.src
        component.children = []
        flex_provenance.invalidate_changed_components(snapshot, [component])
        self.assertNotIn("parent", snapshot)

    def test_temporarily_changed_relationship_stays_invalid(self):
        tree, snapshot = make_case()
        child = tree.children(tree.root)[0]
        original_id = child.data.src.id
        child.data.src.id = "different"
        flex_provenance.invalidate_changed_tree(snapshot, tree)
        child.data.src.id = original_id
        parent, _ = self.calculate(tree, snapshot)
        self.assertEqual(parent.flex_direction, "column")

    def test_explicit_child_alignment_is_restored(self):
        tree, snapshot = make_case()
        child = tree.children(tree.root)[0]
        child.data.src.layout.flexbox = Flexbox(align_self="flex-end", flex_grow=1)
        snapshot["parent"] = (snapshot["parent"][0], snapshot["parent"][1], copy.deepcopy(child.data.src.layout))
        parent, style = self.calculate(tree, snapshot)
        self.assertEqual(parent.flex_direction, "row")
        self.assertEqual(style.align_self, "flex-end")
        self.assertEqual(style.flex_grow, "1")

    def test_recalculation_flag_and_missing_snapshot_fall_back(self):
        tree, snapshot = make_case()
        tree.get_node(tree.root).data.extra_dict["need_re_calc"] = 1
        parent, _ = self.calculate(tree, snapshot)
        self.assertEqual(parent.flex_direction, "column")
        tree, _ = make_case()
        parent, _ = self.calculate(tree, {})
        self.assertEqual(parent.flex_direction, "column")

    def test_responsive_width_inference_keeps_legacy_strategy(self):
        tree, snapshot = make_case(width=200, child_width=200)
        tree.children(tree.root)[0].data.src.style.width = "200px"
        parent, child = self.calculate(tree, snapshot)
        self.assertEqual(parent.flex_direction, "column")
        self.assertIsNone(child.width)


if __name__ == "__main__":
    unittest.main()
