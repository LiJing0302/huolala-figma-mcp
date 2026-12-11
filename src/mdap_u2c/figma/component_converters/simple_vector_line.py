"""Recognize only axis-aligned, unfilled straight vector strokes."""

def is_simple_vector_line(node):
    rotation = node.get('rotation') or 0
    if node.get('type') != 'VECTOR' or not isinstance(rotation, (int, float)) or abs(rotation) > 1e-6:
        return False
    bounds = node.get('absoluteBoundingBox') or {}
    render = node.get('absoluteRenderBounds') or {}
    width, height = bounds.get('width'), bounds.get('height')
    if not all(isinstance(x, (int, float)) for x in (width, height)):
        return False
    if not ((width > 1 and abs(height) < .001) or (height > 1 and abs(width) < .001)):
        return False
    strokes = [s for s in node.get('strokes', []) if s.get('visible', True) and s.get('opacity', 1) > 0]
    return (len(strokes) == 1 and strokes[0].get('type') == 'SOLID'
            and not any(f.get('visible', True) and f.get('opacity', 1) > 0 for f in node.get('fills', []))
            and not node.get('strokeDashes') and node.get('strokeCap', 'NONE') in (None, 'NONE')
            and not any(e.get('visible', True) for e in node.get('effects', []))
            and render.get('width', 0) > 0 and render.get('height', 0) > 0)
