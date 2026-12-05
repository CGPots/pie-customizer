"""Value-only navigation routes; no global history shared between windows."""
import json

MAX_DEPTH = 32


def read_route(value):
    try:
        route = json.loads(value) if value else []
    except (ValueError, TypeError):
        route = []
    if not isinstance(route, list) or not all(isinstance(uid, str) and uid for uid in route):
        route = []
    return tuple(route[-MAX_DEPTH:])


def route_from_json(value, current_uid):
    route = read_route(value)
    return tuple(route) if route and route[-1] == current_uid else (current_uid,)


def enter_route(route, target_uid):
    if target_uid in route:
        return tuple(route[:route.index(target_uid) + 1])
    return tuple((*route, target_uid)[-MAX_DEPTH:])


def route_json(route):
    return json.dumps(route)


def route_label(route, menus):
    names = {menu.uid: menu.name for menu in menus}
    return ' › '.join(names[uid] for uid in route if uid in names)


def back_position(slots, parent_id):
    """None means a manual Back exists, -1 means use a supplemental control."""
    if any(slot.enabled and slot.slot_type == 'PIE' and slot.command.strip() == parent_id
           for slot in slots):
        return None
    for index in (2, 7, 6, 4, 5, 0, 1, 3):
        if index < len(slots) and (slots[index].slot_type == 'SEPARATOR' or not slots[index].command.strip()):
            return index
    return -1
