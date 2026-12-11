"""
Figma节点坐标系计算
"""
from typing import Dict, Any
from mdap_u2c.models import common_model
from mdap_u2c.enums import dsl_enum
from mdap_u2c.utils import StyleValueUtils
from .simple_vector_line import is_simple_vector_line


class CoordinateResolver:
    """Figma节点坐标系计算"""
    _root_node_id: str = ""                 # 根节点id(此处为figma的节点id)
    _page_size: common_model.Rect           # 页面画布实际大小(坐标系构建对象)
    _check_node: Dict[str, Any]             # 需要检测的目标节点
    _component_type: dsl_enum.ComponentType # 组件类型
    _root_node_size: common_model.Rect      # 页面实际坐标尺寸(figma坐标系)

    def __init__(self, page_node: Dict[str, Any]):
        absoluteBoundingBox = page_node.get('absoluteBoundingBox')

        self._root_node_id = page_node.get("id", "")
        self._page_size = common_model.Rect(
            x=0, y=0,
            width=StyleValueUtils.format_number(absoluteBoundingBox.get("width", 0)),
            height=StyleValueUtils.format_number(absoluteBoundingBox.get("height", 0))
        )
        self._root_node_size = common_model.Rect(
            x=StyleValueUtils.format_number(absoluteBoundingBox.get("x", 0)),
            y=StyleValueUtils.format_number(absoluteBoundingBox.get("y", 0)),
            width=StyleValueUtils.format_number(absoluteBoundingBox.get("width", 0)),
            height=StyleValueUtils.format_number(absoluteBoundingBox.get("height", 0))
        )

    def get_page_size(self) -> common_model.Rect:
        """获取页面大小"""
        return self._page_size

    def set_check_node(self, node: Dict[str, Any], component_type: dsl_enum.ComponentType):
        """设置检查节点"""
        self._check_node = node
        self._component_type = component_type
        return self


    def get_position(self) -> common_model.Rect:
        """获取节点位置"""
        node = self._get_check_node()
        box = node.get('absoluteBoundingBox')
        # 图片节点必须使用渲染矩阵计算
        if self._component_type == dsl_enum.ComponentType.IMAGE:
            box = node.get("absoluteRenderBounds")
            if not box:
                box = node.get('absoluteBoundingBox')
            elif self._is_single_stroked_vector_group(node):
                # Figma exports this simple group to the geometric bounds,
                # even though render bounds include the centered stroke.
                box = node['absoluteBoundingBox']
        elif is_simple_vector_line(node) or box.get("width", 0) == 0 or (node.get('type') == 'LINE' and box.get('height', 0) == 0):
            box = node.get("absoluteRenderBounds")
            if not box:
                box = node.get('absoluteBoundingBox')

        x = box.get("x", 0)
        y = box.get("y", 0)
        return common_model.Rect(
            x=StyleValueUtils.format_number(x - self._root_node_size.x),
            y=StyleValueUtils.format_number(y - self._root_node_size.y),
            width=StyleValueUtils.format_number(box.get("width", 0)),
            height=StyleValueUtils.format_number(box.get("height", 0))
        )

    @staticmethod
    def _is_single_stroked_vector_group(node):
        if node.get('type') != 'GROUP' or node.get('rotation', 0) not in (None, 0):
            return False
        children = [child for child in node.get('children', []) if child.get('visible', True)]
        if len(children) != 1:
            return False
        child = children[0]
        if (child.get('type') != 'VECTOR' or child.get('rotation', 0) not in (None, 0)
                or child.get('strokeAlign') != 'CENTER'
                or not any(p.get('visible', True) for p in child.get('strokes', []))
                or any(p.get('visible', True) for p in child.get('fills', []))
                or any(e.get('visible', True) for item in (node, child) for e in item.get('effects', []))):
            return False
        bounds, vector_bounds = node.get('absoluteBoundingBox'), child.get('absoluteBoundingBox')
        if not bounds or not vector_bounds:
            return False
        return all(isinstance(bounds.get(k), (int, float))
                   and isinstance(vector_bounds.get(k), (int, float))
                   and abs(bounds[k] - vector_bounds[k]) < 0.01 for k in ('x', 'y', 'width', 'height'))

    def _get_check_node(self):
        if not self._check_node:
            raise ValueError("未设置检查节点")

        return self._check_node


