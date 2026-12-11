"""
样式转换器
负责将 Figma 节点的通用样式信息转换为 DSL Style 对象
"""
from typing import Dict, Any
import math
import logging

from mdap_u2c.models import dsl_model
from mdap_u2c.enums import dsl_enum, figma_enum
from .base import BaseConverter
from mdap_u2c.utils import StyleValueUtils
from .color_parse_resolver import ColorParseResolver
from ..simple_vector_line import is_simple_vector_line

_logger = logging.getLogger(__name__)


class StyleConverter(BaseConverter):
    """样式转换器"""
    _component_type: dsl_enum.ComponentType
    _node_type: str
    _node: Dict[str, Any]
    _style: dsl_model.Style

    def set_data(self, component_type: dsl_enum.ComponentType, node: Dict[str, Any]):
        self._style = dsl_model.Style()
        self._component_type = component_type
        self._node = node
        self._node_type = node.get("type")
        return self

    def get_common_style(self) -> dsl_model.Style:
        self._handle_background_blur()
        if self._component_type == dsl_enum.ComponentType.IMAGE:
            return self._style

        if self._component_type == dsl_enum.ComponentType.CONTAINER:
            self._handle_background_style()     # 背景色和渐变
            self._handle_border_style()         # 边框
            self._handle_border_radius()        # 圆角

        self._handle_shadow_style()             # 阴影
        self._handle_other_style()              # 其他效果

        return self._style

    def _handle_background_blur(self):
        """Convert visible uniform Figma background blurs to CSS backdrop filters."""
        filters = []
        for effect in self._node.get("effects", []) or []:
            if not isinstance(effect, dict) or effect.get("type") != "BACKGROUND_BLUR" or not effect.get("visible", True):
                continue
            if effect.get("blurType", "NORMAL") != "NORMAL":
                _logger.warning("暂不支持渐变背景模糊: node=%s", self._node.get("id"))
                continue
            radius = effect.get("radius")
            if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
                continue
            # Figma Dev Mode 对均匀背景模糊使用一半的 Figma Blur 值。
            filters.append(f"blur({StyleValueUtils.format_value_with_unit(radius / 2)})")
        if filters:
            self._style.backdrop_filter = " ".join(filters)

    def _handle_background_style(self):
        """从填充中提取背景信息"""
        color_info = ColorParseResolver(self._node.get("fills", []), self._node.get("absoluteBoundingBox")).get_values()
        if not color_info:
            return

        if color_info.is_only_one_solid_color:
            self._style.background_color = color_info.colors[0]
            return

        self._style.background = ", ".join(color_info.colors)

    def _handle_border_style(self):
        strokes = self._node.get("strokes", [])
        if not strokes:
            return

        color_info = ColorParseResolver(self._node.get("strokes", [])).get_values()
        if not color_info:
            return

        if color_info.is_only_one_solid_color:
            self._style.border_color = color_info.colors[0]
        else:
            # 多个颜色兼容问题 设置边框颜色标识
            color_value = ", ".join(color_info.colors)
            self._style.border_color = f"background_{color_value}"

        # A straight Figma LINE is a single painted stroke, not the four
        # borders of a box. A filled render-bounds box keeps fractional widths
        # without CSS rounding two separate borders to whole device pixels.
        bounds = self._node.get('absoluteBoundingBox') or {}
        if ((self._node_type == figma_enum.FigmaNodeType.LineNode or is_simple_vector_line(self._node))
                and color_info.is_only_one_solid_color
                and not self._node.get('strokeDashes')
                and self._node.get('strokeCap', 'NONE') in ('NONE', None)
                and (bounds.get('width') == 0 or bounds.get('height') == 0 or is_simple_vector_line(self._node))):
            self._style.background_color = color_info.colors[0]
            self._style.border_color = None
            return

        # 处理描边宽度
        stroke_weight = self._node.get("strokeWeight")
        if stroke_weight is not None:
            stroke_weight = StyleValueUtils.format_value_with_unit(stroke_weight)
        else:
            # 如果没有 strokeWeight，默认使用 1
            stroke_weight = StyleValueUtils.format_value_with_unit(1)

        weights = self._node.get("individualStrokeWeights")
        sides = ("top", "right", "bottom", "left")
        if (isinstance(weights, dict) and all(
            isinstance(weights.get(side), (int, float))
            and not isinstance(weights.get(side), bool)
            and math.isfinite(weights[side]) and weights[side] >= 0
            for side in sides
        )):
            for side in sides:
                setattr(self._style, f"border_{side}_width",
                        StyleValueUtils.format_value_with_unit(weights[side]))
        else:
            self._style.border_width = stroke_weight

        # 处理虚线样式
        stroke_dashes = self._node.get("strokeDashes", [])
        if stroke_dashes:
            self._style.border_style = "dashed"
        else:
            self._style.border_style = "solid"

        self._style.box_sizing = "border-box"

    def _handle_shadow_style(self):
        """提取阴影效果"""
        shadows = []
        is_text = self._component_type == dsl_enum.ComponentType.TEXT
        effects = self._node.get("effects", [])
        for effect in effects:
            if not effect.get("visible", True):
                continue

            effect_type = effect.get("type")
            offset_x = effect.get("offset", {}).get("x", 0)
            offset_y = effect.get("offset", {}).get("y", 0)
            radius = effect.get("radius", 0)
            color = self.convert_color(effect.get("color", {}), effect.get("opacity"))
            if effect_type == "DROP_SHADOW":
                shadows.append(f"{StyleValueUtils.format_value_with_unit(offset_x)} {StyleValueUtils.format_value_with_unit(offset_y)} {StyleValueUtils.format_value_with_unit(radius)} {color}")

            elif effect_type == "INNER_SHADOW":
                # CSS 不支持文字内阴影；box-shadow 会错误地给文字边界画一个矩形。
                if not is_text:
                    shadows.append(f"inset {StyleValueUtils.format_value_with_unit(offset_x)} {StyleValueUtils.format_value_with_unit(offset_y)} {StyleValueUtils.format_value_with_unit(radius)} {color}")

        if is_text:
            self._style.text_shadow = ", ".join(shadows) if shadows else None
        else:
            self._style.box_shadow = ", ".join(shadows) if shadows else None

    def _handle_border_radius(self):
        """处理圆角（包括统一圆角和独立圆角）"""
        if self._component_type == dsl_enum.ComponentType.CONTAINER and self._node_type == figma_enum.FigmaNodeType.EllipseNode:
            self._style.border_radius = "50%"
            return

        # 统一圆角
        corner_radius = self._node.get("cornerRadius")
        if corner_radius is not None:
            self._style.border_radius = StyleValueUtils.format_value_with_unit(corner_radius)
            return

        rectangle_corner_radii = self._node.get("rectangleCornerRadii", [])
        if not rectangle_corner_radii:
            return

        # 判断rectangle_corner_radii四个角是否都为0
        if all(radius == 0 for radius in rectangle_corner_radii):
            return

        rectangle_corner_radii = list(rectangle_corner_radii)
        # Large matching radii on one vertical edge describe a pill end in
        # Figma. CSS instead scales *all* four corners together when that pair
        # exceeds the height, making an unrelated small corner nearly square.
        bounds = self._node.get("absoluteBoundingBox") or {}
        width, height = bounds.get("width"), bounds.get("height")
        if (len(rectangle_corner_radii) == 4 and isinstance(width, (int, float))
                and isinstance(height, (int, float)) and width > 0 and height > 0
                and all(isinstance(r, (int, float)) and r >= 0 for r in rectangle_corner_radii)):
            for a, b, other_a, other_b in ((1, 2, 0, 3), (0, 3, 1, 2)):
                if (rectangle_corner_radii[a] == rectangle_corner_radii[b]
                        and rectangle_corner_radii[a] >= height
                        and rectangle_corner_radii[other_a] + rectangle_corner_radii[other_b] <= height
                        and max(rectangle_corner_radii[other_a], rectangle_corner_radii[other_b]) + height / 2 <= width):
                    rectangle_corner_radii[a] = rectangle_corner_radii[b] = height / 2
                    break

        self._style.border_top_left_radius = StyleValueUtils.format_value_with_unit(rectangle_corner_radii[0])
        self._style.border_top_right_radius = StyleValueUtils.format_value_with_unit(rectangle_corner_radii[1])
        self._style.border_bottom_right_radius = StyleValueUtils.format_value_with_unit(rectangle_corner_radii[2])
        self._style.border_bottom_left_radius = StyleValueUtils.format_value_with_unit(rectangle_corner_radii[3])


    def _handle_other_style(self):
        """处理其他效果（如模糊等），这些效果在 DSL 模型中没有直接对应，但可以记录在 extensions 中"""

        # 透明度
        opacity = self._node.get("opacity", 1.0)
        self._style.opacity = StyleValueUtils.format_number(opacity)

        # 溢出裁剪
        if self._node.get("clipsContent"):
            self._style.overflow = "hidden"

