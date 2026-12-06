import re


class ContrastInputError(ValueError):
    pass


_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_COLOR = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.I)


def parse_color(value):
    if not isinstance(value, str):
        raise ContrastInputError("Colors must be #RGB, #RRGGBB, or rgb(r, g, b).")
    if _HEX_COLOR.fullmatch(value):
        digits = value[1:]
        if len(digits) == 3:
            digits = "".join(character * 2 for character in digits)
        return tuple(int(digits[index:index + 2], 16) for index in (0, 2, 4))
    match = _RGB_COLOR.fullmatch(value)
    if match:
        channels = tuple(int(channel) for channel in match.groups())
        if all(channel <= 255 for channel in channels):
            return channels
    raise ContrastInputError("Colors must be #RGB, #RRGGBB, or rgb(r, g, b).")


def _channel(component):
    normalized = component / 255
    return normalized / 12.92 if normalized <= 0.04045 else ((normalized + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb):
    red, green, blue = (_channel(component) for component in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(foreground, background):
    first = relative_luminance(parse_color(foreground))
    second = relative_luminance(parse_color(background))
    lighter, darker = max(first, second), min(first, second)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def evaluate(foreground, background):
    ratio = contrast_ratio(foreground, background)
    return {
        "foreground": foreground,
        "background": background,
        "ratio": ratio,
        "passes_normal": ratio >= 4.5,
        "passes_large": ratio >= 3.0,
    }
