"""Conservative provenance for preserving one-child Figma flex layouts."""
import copy

from mdap_u2c.enums import dsl_enum


KEY = "_original_single_flex"


def capture(components):
    result = {}
    def visit(component):
        layout = component.layout
        if (layout and layout.display == dsl_enum.DisplayMode.FLEX and layout.flexbox
                and len(component.children) == 1 and component.id):
            child = component.children[0]
            if child.id and child.layout:
                result[component.id] = (child.id, copy.deepcopy(layout), copy.deepcopy(child.layout))
        for child in component.children:
            visit(child)
    for component in components:
        visit(component)
    return result


def invalidate_changed_components(snapshot, components):
    """Invalidate relationships changed before the tree is created (e.g. image merging)."""
    seen = set()
    def visit(component):
        record = snapshot.get(component.id)
        if record:
            seen.add(component.id)
            if (len(component.children) != 1 or component.children[0].id != record[0]
                    or component.layout != record[1] or component.children[0].layout != record[2]):
                snapshot.pop(component.id, None)
        for child in component.children:
            visit(child)
    for component in components:
        visit(component)
    for component_id in set(snapshot) - seen:
        snapshot.pop(component_id, None)


def invalidate_changed_tree(snapshot, tree):
    """Invalidate changed parent/child relations after each tree-processing stage."""
    if not tree.root:
        return
    seen = set()
    for node in tree.all_nodes():
        record = snapshot.get(node.data.src.id)
        if not record:
            continue
        seen.add(node.data.src.id)
        children = tree.children(node.identifier)
        if (len(children) != 1 or children[0].data.src.id != record[0]
                or node.data.src.layout != record[1]
                or children[0].data.src.layout != record[2]
                or _bounds(node.data) != _layout_bounds(record[1])
                or _bounds(children[0].data) != _layout_bounds(record[2])):
            snapshot.pop(node.data.src.id, None)
    for component_id in set(snapshot) - seen:
        snapshot.pop(component_id, None)


def _bounds(data):
    return (data.x, data.y, data.width, data.height)


def _layout_bounds(layout):
    return (layout.position.x, layout.position.y, layout.size.width, layout.size.height)
