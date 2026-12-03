"""Conservative correction for auto-sized Figma text with letter spacing."""
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from mdap_u2c.config.font_config import FontConfig
from mdap_u2c.config.path_config import PathConfig
from mdap_u2c.enums import dsl_enum


def _pixels(value):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?|\.\d+)px\s*", value or "")
    return float(match.group(1)) if match else None


@lru_cache(maxsize=128)
def _font(path, size):
    return ImageFont.truetype(path, size)


def correct_centered_auto_text_spacing(component, parent):
    """Exclude the browser's final letter spacing from a proven auto text width.

    Figma's auto-width box may omit the final spacing, while CSS includes it.
    Only act when the bundled font and original width make that distinction
    measurable. Unknown or ambiguous cases retain the existing layout.
    """
    style, figma = component.style, component.figma
    if component.type != dsl_enum.ComponentType.TEXT.value or not style or not figma:
        return
    if figma.text_auto_resize != "WIDTH_AND_HEIGHT" or style.text_align != "center":
        return
    parent_style = parent.style if parent else None
    if (not parent_style or parent_style.display not in ("flex", "inline-flex")
            or parent_style.flex_direction not in ("column", "column-reverse")
            or (style.align_self != "center" and not
                (style.align_self in (None, "auto") and parent_style.align_items == "center"))):
        return
    if (style.white_space != "nowrap" or style.width not in (None, "auto")
            or style.min_width is not None or style.max_width is not None
            or style.position not in (None, "static") or style.display not in (None, "inline", "inline-block")
            or style.margin is not None or style.margin_left is not None or style.margin_right is not None
            or style.padding is not None or style.padding_left is not None or style.padding_right is not None
            or style.text_indent is not None or style.text_transform is not None
            or style.text_overflow is not None or style.overflow is not None
            or style.font_style not in (None, "normal") or style.flex_grow not in (None, "0")
            or style.background is not None or style.background_color is not None
            or style.background_image is not None or style.box_shadow is not None
            or style.border_width is not None or style.border_color is not None
            or component.children):
        return
    text = getattr(component.props, "text", None) if component.props else None
    spacing, size = _pixels(style.letter_spacing), _pixels(style.font_size)
    if (not isinstance(text, str) or len(text) < 2 or len(text) > 256
            or text != text.strip() or "  " in text or spacing is None or spacing <= 0
            or size is None or size <= 0):
        return
    # Avoid guessing grapheme counts, directionality, or emoji shaping.
    if any(unicodedata.bidirectional(ch) in ("R", "AL", "AN")
           or unicodedata.category(ch)[0] not in ("L", "N", "P", "Z") for ch in text):
        return
    original_width = figma.bounding_box_size.width if figma.bounding_box_size else figma.width
    if not isinstance(original_width, (int, float)) or original_width <= 0:
        return
    family = style.font_family
    if not family or family != figma.font_post_script_name:
        return
    filename = FontConfig.get_font_file(family)
    weight = FontConfig.get_font_weight(family)
    if not filename or (style.font_weight is not None and str(style.font_weight) != str(weight)):
        return
    try:
        # Measure at 100x to retain fractional font-size precision.
        font = _font(str(Path(PathConfig.get_assets_dir()) / "fonts" / filename), round(size * 100))
        try:
            advances = font.getlength(text, features=["-liga", "-clig"]) / 100
        except KeyError:
            # Pillow without libraqm can still measure simple Latin and CJK
            # runs; do not guess the shaping of other scripts in this mode.
            if not all(ord(ch) < 128 or "CJK UNIFIED IDEOGRAPH" in unicodedata.name(ch, "") for ch in text):
                return
            advances = font.getlength(text) / 100
    except (OSError, ValueError, TypeError, KeyError):
        return
    without_last = advances + (len(text) - 1) * spacing
    with_last = without_last + spacing
    design_error = abs(original_width - without_last)
    browser_error = abs(original_width - with_last)
    # Figma rounds some box dimensions; require a measurable preference for
    # the no-final-spacing interpretation rather than guessing at tiny deltas.
    if design_error <= 1 and browser_error >= design_error + 1:
        style.margin_right = f"-{spacing:g}px"
