"""
组件工厂
"""
from typing import Dict, Any, Optional

from mdap_u2c.models import dsl_model, common_model
from mdap_u2c.enums import dsl_enum
from .type_resolver import TypeResolver
from .coordinate_resolver import CoordinateResolver
from .rich_text_resolver import RichTextResolver
from .style import StyleConverter
from mdap_u2c.utils.generator_utils import GeneratorUtils
from mdap_u2c.utils import StyleValueUtils
from .layout import LayoutConverter


class ComponentFactory:
    """组件工厂 - 统一创建组件的入口"""

    def __init__(self):
        self._style_converter = StyleConverter()

    def of(
            self,
            node: Dict[str, Any],
            coordinate: CoordinateResolver,
            node_id_map: Dict[str, Dict[str, Any]],
            component_id: Optional[str] = None,
            parent_component: Optional[dsl_model.AbstractComponent] = None
    ) -> dsl_model.AbstractComponent | None:
        """
        创建组件
        :param node:  figma节点对象
        :param coordinate: 坐标解析对象
        :param component_id: 组件id(可选，默认自动生成)
        :param parent_component: 父组件(可选，默认无)
        :param node_id_map: figma组件id和对应关系
        :return: 组件对象或None
        """
        if component_id is None:
            component_id = GeneratorUtils.get_instance().generate_component_id()

        parent_node = None
        if parent_component:
            parent_node = node_id_map.get(parent_component.figma.node_id, None)
        component_type = TypeResolver(parent_node=parent_node, node=node, parent_component=parent_component).get_type()
        if component_type is None:
            sub_style = self._style_converter.set_data(dsl_enum.ComponentType.CONTAINER, node).get_common_style()
            self._style_converter.style_merge(parent_component.style, sub_style)
            return None

        coordinate.set_check_node(node, component_type)
        node_rect = coordinate.get_position()
        figma_info = self._build_figma_info(node, node_rect)
        layout = LayoutConverter(node, node_rect, parent_component).to_layout()
        common_style = self._style_converter.set_data(component_type, node).get_common_style()

        if component_type == dsl_enum.ComponentType.TEXT:
            if self._is_rich_text(node):
                return RichTextResolver.create_component(
                    node=node,
                    layout=layout,
                    style=common_style,
                    component_id=component_id,
                    parent_component=parent_component,
                    figma_info=figma_info
                )

            # 普通文本组件
            return dsl_model.TextComponent.create_with_node(
                node=node,
                layout=layout,
                style=common_style,
                component_id=component_id,
                parent_component=parent_component,
                figma_info=figma_info
            )

        elif component_type == dsl_enum.ComponentType.IMAGE:
            self._apply_rectangular_mask_radius(node, parent_node, common_style)
            if CoordinateResolver._is_single_stroked_vector_group(node):
                vector = next(child for child in node['children'] if child.get('visible', True))
                radius = node.get('cornerRadius')
                if (isinstance(radius, (int, float)) and radius > 0
                        and vector.get('cornerRadius') == radius):
                    common_style.border_radius = StyleValueUtils.format_value_with_unit(radius)
            return dsl_model.ImageComponent.create_with_node(
                node=node,
                layout=layout,
                style=common_style,
                component_id=component_id,
                parent_component=parent_component,
                figma_info=figma_info
            )

        else:
            self._apply_simple_alpha_mask(node, common_style)
            return dsl_model.ContainerComponent.create_container(
                node=node,
                layout=layout,
                style=common_style,
                component_id=component_id,
                parent_component=parent_component,
                figma_info=figma_info
            )

    @staticmethod
    def _apply_simple_alpha_mask(node, style):
        """Represent an opaque rounded rectangular group mask by CSS clipping."""
        children = [c for c in node.get('children', []) if c.get('visible', True)]
        if node.get('type') != 'GROUP' or len(children) < 2:
            return
        mask = children[0]
        if (mask.get('type') != 'RECTANGLE' or not mask.get('isMask')
                or mask.get('maskType') != 'ALPHA' or mask.get('opacity', 1) != 1
                or mask.get('rotation', 0) not in (None, 0)
                or mask.get('cornerSmoothing', 0) not in (None, 0)
                or any(c.get('isMask') for c in children[1:])
                or any(e.get('visible', True) for e in mask.get('effects', []))):
            return
        fills = [f for f in mask.get('fills', []) if f.get('visible', True)]
        if (len(fills) != 1 or fills[0].get('type') != 'SOLID'
                or fills[0].get('opacity', 1) != 1 or fills[0].get('color', {}).get('a', 1) != 1):
            return
        a, b = node.get('absoluteBoundingBox'), mask.get('absoluteBoundingBox')
        if not a or not b or any(abs(a.get(k, 0) - b.get(k, 0)) > .01 for k in ('x', 'y', 'width', 'height')):
            return
        mask_style = StyleConverter().set_data(dsl_enum.ComponentType.CONTAINER, mask).get_common_style()
        for field in ('border_radius', 'border_top_left_radius', 'border_top_right_radius',
                      'border_bottom_right_radius', 'border_bottom_left_radius'):
            setattr(style, field, getattr(mask_style, field))
        style.overflow = 'hidden'

    def _apply_rectangular_mask_radius(self, node, parent_node, style):
        """Preserve a simple same-sized sibling vector mask on an exported image."""
        if not parent_node or node.get('type') != 'RECTANGLE':
            return
        if node.get('cornerRadius') not in (None, 0) or any(node.get('rectangleCornerRadii') or []):
            return
        siblings = parent_node.get('children') or []
        index = next((i for i, child in enumerate(siblings) if child.get('id') == node.get('id')), None)
        if index is None:
            return
        mask = next((child for child in reversed(siblings[:index])
                     if child.get('isMask') and child.get('visible', True)), None)
        if not mask or mask.get('type') != 'RECTANGLE' or mask.get('maskType') != 'VECTOR':
            return
        if (mask.get('opacity', 1) != 1 or mask.get('rotation', 0) not in (None, 0)
                or node.get('rotation', 0) not in (None, 0)
                or mask.get('cornerSmoothing', 0) not in (None, 0)
                or any(effect.get('visible', True) for effect in mask.get('effects', []) or [])):
            return
        mask_bounds, image_bounds = mask.get('absoluteBoundingBox'), node.get('absoluteBoundingBox')
        if not mask_bounds or not image_bounds:
            return
        if any(not isinstance(mask_bounds.get(k), (int, float)) or
               not isinstance(image_bounds.get(k), (int, float)) or
               abs(mask_bounds[k] - image_bounds[k]) > 0.01 for k in ('x', 'y', 'width', 'height')):
            return
        mask_style = StyleConverter().set_data(dsl_enum.ComponentType.CONTAINER, mask).get_common_style()
        for field in ('border_radius', 'border_top_left_radius', 'border_top_right_radius',
                      'border_bottom_right_radius', 'border_bottom_left_radius'):
            setattr(style, field, getattr(mask_style, field))

    @staticmethod
    def _build_figma_info(node: Dict[str, Any], node_rect: common_model.Rect):
        """构建 Figma 元数据"""
        bounding_box_size = None
        render_bounds_size = None
        bounding = node.get('absoluteBoundingBox')
        render = node.get('absoluteRenderBounds')

        render_bounds_position = None
        bounding_box_position = None
        if bounding:
            bounding_box_size = dsl_model.Size(
                width=StyleValueUtils.format_number(bounding.get("width", 0)),
                height=StyleValueUtils.format_number(bounding.get("height", 0))
            )
            bounding_box_position = dsl_model.Point(
                x=StyleValueUtils.format_number(bounding.get("x", 0)),
                y=StyleValueUtils.format_number(bounding.get("y", 0))
            )
        if render:
            render_bounds_size = dsl_model.Size(
                width=StyleValueUtils.format_number(render.get("width", 0)),
                height=StyleValueUtils.format_number(render.get("height", 0))
            )
            render_bounds_position = dsl_model.Point(
                x=StyleValueUtils.format_number(render.get("x", 0)),
                y=StyleValueUtils.format_number(render.get("y", 0))
            )

        return dsl_model.FigmaInfo(
            node_id=node.get("id", ""),
            name=node.get("name", ""),
            type=node.get("type", "FRAME"),
            stroke_align=node.get("strokeAlign"),
            width=node_rect.width,
            height=node_rect.height,
            font_post_script_name=node.get("style", {}).get("fontPostScriptName", None),
            text_auto_resize=(node.get("style", {}).get("textAutoResize") or node.get("textAutoResize")) if node.get("type") == "TEXT" else None,
            layout_sizing_horizontal=node.get("layoutSizingHorizontal") if node.get("type") == "TEXT" else None,
            bounding_box_size=bounding_box_size,
            render_bounds_size=render_bounds_size,
            render_bounds_position=render_bounds_position,
            bounding_box_position=bounding_box_position
        )

    @staticmethod
    def _is_rich_text(node: Dict[str, Any]):
        """
        判断节点是否为富文本
        富文本包括：
        1. 混合样式文本（有styleOverrideTable，即文本中有不同的样式，如颜色、字体等）
        2. 列表文本（有序列表或无序列表，即lineTypes中包含ORDERED或UNORDERED）

        :param node: Figma API 返回的节点信息
        :return: True 表示富文本，False 表示普通文本
        """
        has_mixed_styles = bool(node.get("styleOverrideTable", {}))
        line_types = node.get("lineTypes", [])
        line_indentations = node.get("lineIndentations", [])
        # 检查是否有列表类型（排除空数组和只包含NONE/none的情况）
        has_list = bool(line_types) and any(lt not in ("NONE", "none") for lt in line_types)

        return has_mixed_styles or has_list or len(line_indentations) > 1

