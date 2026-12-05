"""Pure geometry and slot policy for the experimental twelve-button ring."""

from math import cos, pi, sin


# Keep the native cardinal positions when changing display mode. The four
# diagonals move by 15 degrees, leaving room for four new positions.
RADIAL_ORDER = (3, 8, 5, 1, 7, 9, 2, 10, 6, 0, 4, 11)
RADIAL_POSITION_ITEMS = tuple(
    (str(slot), f"{number + 1:02d} · {number * 30}°", "Clockwise from the top", slot)
    for number, slot in enumerate(RADIAL_ORDER)
)


# Stable builds retain experimental preset data but only expose native pies.
EXPERIMENTAL_ENABLED = False


def is_radial(menu):
    return EXPERIMENTAL_ENABLED and getattr(menu, "display_mode", "NATIVE") == "RADIAL_12"


def radial_slot_visible(slot):
    return (getattr(slot, "radial_visible", False)
            or (slot.slot_type != "SEPARATOR" and bool(slot.command.strip())))


def visible_radial_positions(menu):
    return tuple(i for i in RADIAL_ORDER if radial_slot_visible(menu.slots[i]))


def radial_preferences_rows(menu):
    """Evenly distribute visible slot IDs; never move their stored actions."""
    positions = visible_radial_positions(menu)
    levels = {0.0: [(0.5, "ADD")]}
    for index, position in enumerate(positions):
        angle = 2 * pi * index / len(positions)
        x, y = 0.5 + 0.4 * sin(angle), round(cos(angle), 6)
        levels.setdefault(y, []).append((x, position))
    rows = []
    for y in sorted(levels, reverse=True):
        row, end = [], 0.0
        for x, position in sorted(levels[y]):
            left = max(0.0, x - 0.1)
            if left - end > 1e-6:
                row.append((left - end, None))
            row.append((0.2, position))
            end = left + 0.2
        if 1.0 - end > 1e-6:
            row.append((1.0 - end, None))
        rows.append(tuple(row))
    return tuple(rows)


def next_radial_position(menu):
    return next((i for i in RADIAL_ORDER if not radial_slot_visible(menu.slots[i])), None)


def slot_count(menu):
    return 12 if is_radial(menu) else 8


def position_label(menu, position, prefs=None):
    from .localization import t

    if is_radial(menu):
        number = RADIAL_ORDER.index(int(position))
        return f"{number + 1:02d} · {number * 30}°"
    return t(prefs, "editor_direction_" + str(position))


def point_on_ring(center, radius, index):
    angle = pi / 2 - index * pi / 6
    return (center[0] + radius * cos(angle), center[1] + radius * sin(angle))


def button_rects(center, scale, widths, indices=None):
    """Place horizontal buttons outside circle anchors, keeping the center clear.

    The longest label sets the minimum radius so their neighboring
    buttons cannot overlap even with long translated labels.
    """
    indices = tuple(range(len(widths))) if indices is None else tuple(indices)
    radius = max(124.0, max(widths, default=80) + 8)
    rectangles = [(0, 0, 0, 0)] * len(widths)
    for rank, index in enumerate(indices):
        width = widths[index]
        angle = pi / 2 - rank * 2 * pi / len(indices)
        x, y = center[0] + radius * scale * cos(angle), center[1] + radius * scale * sin(angle)
        w, h = width * scale, 30 * scale
        if abs(cos(angle)) < 1e-6:
            left = x - w / 2
        elif cos(angle) > 0:
            left = x + 10 * scale
        else:
            left = x - 10 * scale - w
        rectangles[index] = (left, y - h / 2, left + w, y + h / 2)
    return tuple(rectangles)


def layout_bounds(rectangles):
    rectangles = tuple(r for r in rectangles if r[2] > r[0] and r[3] > r[1])
    if not rectangles:
        return (0, 0, 0, 0)
    return (min(r[0] for r in rectangles), min(r[1] for r in rectangles),
            max(r[2] for r in rectangles), max(r[3] for r in rectangles))


def hit_button(rectangles, point, corner_radius=0):
    """Only visible buttons are clickable; gaps have no directional hit area."""
    x, y = point
    for index, (left, bottom, right, top) in enumerate(rectangles):
        if right <= left or top <= bottom:
            continue
        if not (left <= x <= right and bottom <= y <= top):
            continue
        radius = min(corner_radius, (right - left) / 2, (top - bottom) / 2)
        nearest_x = max(left + radius, min(right - radius, x))
        nearest_y = max(bottom + radius, min(top - radius, y))
        if (x - nearest_x) ** 2 + (y - nearest_y) ** 2 <= radius ** 2:
            return index
    return None


def fit_buttons(width, height, cursor, widths, ui_scale=1.0, indices=None):
    """Fit buttons plus a two-line footer into the viewport; reject tiny regions."""
    left, bottom, right, top = layout_bounds(
        (*button_rects((0, 0), 1, widths, indices), (-110, -100, 110, 60)))
    bottom -= 58  # menu name / hover label and usage hint
    scale = min(ui_scale, (width - 24) / (right - left), (height - 24) / (top - bottom))
    if scale < 0.65:
        return None
    x = max(12 - left * scale, min(width - 12 - right * scale, cursor[0]))
    y = max(12 - bottom * scale, min(height - 12 - top * scale, cursor[1]))
    center = (x, y)
    return center, scale, button_rects(center, scale, widths, indices)
