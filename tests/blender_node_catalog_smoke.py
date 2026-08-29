"""Verify Shift+A built-in node discovery against Blender's registered node types.

Run with:
    blender --factory-startup --background \
        --python tests/blender_node_catalog_smoke.py -- /path/to/project
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy


TREE_TYPE_BY_GROUP = {
    "node_geometry": "GeometryNodeTree",
    "node_shader": "ShaderNodeTree",
    "node_texture": "TextureNodeTree",
}

MINIMUM_ACTIONS_BY_VERSION = {
    (4, 2): 430,
    (4, 5): 465,
    (5, 2): 540,
}


class RecordingLayout:
    def __init__(self):
        self.operator_context = None
        self.entries = []

    def grid_flow(self, **kwargs):
        return self

    def row(self, **kwargs):
        return self

    def operator(self, operator_id, text, icon, **kwargs):
        properties = SimpleNamespace()
        self.entries.append((operator_id, properties, text, icon))
        return properties


def main() -> None:
    source_root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sys.path.insert(0, str(source_root))

    module = addon_utils.enable("pie_customizer", default_set=True, persistent=False)
    assert module is not None

    from pie_customizer import discovery, preferences, runtime

    prefs = bpy.context.preferences.addons["pie_customizer"].preferences
    actions = discovery.discover_node_actions()
    version = tuple(bpy.app.version[:2])
    minimum = MINIMUM_ACTIONS_BY_VERSION.get(version, 400)
    assert len(actions) >= minimum, (bpy.app.version_string, len(actions), minimum)
    assert len({action.token for action in actions}) == len(actions)
    assert len({action.item_id for action in actions}) == len(actions)

    by_id = {action.item_id: action for action in actions}
    for node_type_id in (
        "GeometryNodeMeshCircle",
        "GeometryNodeJoinGeometry",
        "ShaderNodeMath",
        "ShaderNodeBsdfPrincipled",
        "CompositorNodeBlur",
        "NodeFrame",
        "NodeReroute",
    ):
        assert node_type_id in by_id, (bpy.app.version_string, node_type_id)
        action = by_id[node_type_id]
        assert action.kind == "NODE_TYPE"
        assert action.icon == "NODETREE"
        assert discovery.broad_category_for_action(action) == "NODES"

    matches = discovery.filter_actions(actions, "mesh circle", rank_matches=True)
    assert matches and matches[0].item_id == "GeometryNodeMeshCircle"
    identifier_matches = discovery.filter_actions(actions, "CompositorNodeBlur")
    assert any(action.item_id == "CompositorNodeBlur" for action in identifier_matches)

    prefs.pie_menus.clear()
    menu = prefs.pie_menus.add()
    runtime.initialize_empty_menu(menu)
    menu.uid = "node-catalog-smoke"
    menu.name = "Node Catalog Smoke"
    mesh_circle = by_id["GeometryNodeMeshCircle"]
    result = bpy.ops.pie_customizer.assign_browser_action(
        item_id=mesh_circle.item_id,
        label=mesh_circle.label,
        tooltip=mesh_circle.description,
        command=mesh_circle.command,
        icon=mesh_circle.icon,
        slot_type=mesh_circle.slot_type,
        operator_context=mesh_circle.operator_context,
    )
    assert result == {"FINISHED"}
    slot = menu.slots[0]
    assert slot.command == mesh_circle.command
    layout = RecordingLayout()
    runtime._draw_slot(layout, slot, bpy.context)
    assert layout.entries[0][0] == "node.add_node"
    assert layout.entries[0][1].type == "GeometryNodeMeshCircle"
    assert layout.entries[0][1].use_transform is True
    assert layout.operator_context == "INVOKE_DEFAULT"

    searchable = preferences._searchable_browser_actions(prefs)
    assert preferences._searchable_browser_actions(prefs) is searchable
    searchable_tokens = {action.token for action in searchable}
    assert {action.token for action in actions}.issubset(searchable_tokens)
    assert not any(action.item_id == "node.add_node" for action in searchable)

    technical_matches = discovery.filter_actions(
        searchable,
        "mesh.primitive",
        rank_matches=True,
        context_mode="OBJECT",
    )
    technical_prefix = tuple(
        action
        for action in technical_matches
        if action.item_id.startswith("mesh.primitive")
        or action.command.startswith("mesh.primitive")
    )
    assert len(technical_prefix) >= 10
    assert technical_matches[: len(technical_prefix)] == technical_prefix

    short_matches = discovery.filter_actions(
        searchable,
        "s",
        rank_matches=True,
        context_mode="OBJECT",
        short_query_limit=36,
    )
    assert len(short_matches) == 36

    delete_matches = discovery.filter_actions(
        searchable,
        "delete",
        rank_matches=True,
        context_mode="OBJECT",
        diversify_labels=True,
    )
    assert sum(
        action.label.casefold() == "delete"
        for action in delete_matches[:12]
    ) <= 2
    delete_action = next(
        action for action in searchable if action.command == "object.delete()"
    )
    delete_tooltip = preferences._browser_action_tooltip(delete_action)
    assert "object.delete()" in delete_tooltip
    assert delete_tooltip.count("object.delete()") == 1

    xyz_matches = discovery.filter_actions(
        searchable,
        "xyz",
        rank_matches=True,
    )
    export_bvh = next(action for action in xyz_matches if action.label == "Export BVH")
    assert discovery.search_match_kind(export_bvh, "xyz") == "DETAILS"
    original_query = prefs.command_search
    prefs.command_search = "xyz"
    search_layout = RecordingLayout()
    preferences._draw_action_grid(search_layout, prefs, (export_bvh,), columns=1)
    prefs.command_search = original_query
    assign_entry = search_layout.entries[0]
    expected_note = preferences.t(prefs, "search_match_description")
    assert expected_note in assign_entry[2]
    assert expected_note in assign_entry[1].tooltip
    assert export_bvh.command in assign_entry[1].tooltip

    for action in actions:
        runtime.normalize_operator_command(action.command)

    trees = {
        group: bpy.data.node_groups.new(f"Pie Customizer {group}", tree_type)
        for group, tree_type in TREE_TYPE_BY_GROUP.items()
    }
    owned_trees = list(trees.values())
    scene = bpy.context.scene
    if hasattr(scene, "compositing_node_group"):
        compositor_tree = bpy.data.node_groups.new(
            "Pie Customizer node_compositor",
            "CompositorNodeTree",
        )
        scene.compositing_node_group = compositor_tree
        owned_trees.append(compositor_tree)
    else:
        scene.use_nodes = True
        compositor_tree = scene.node_tree
    trees["node_compositor"] = compositor_tree
    failed = []
    try:
        for action in actions:
            if not action.token.startswith("NODE_TYPE:"):
                continue
            candidate_trees = (
                tuple(trees.values())
                if action.group == "node_shared"
                else (trees[action.group],)
            )
            for tree in candidate_trees:
                try:
                    node = tree.nodes.new(action.item_id)
                except RuntimeError:
                    continue
                tree.nodes.remove(node)
                break
            else:
                failed.append((action.item_id, action.group))
    finally:
        if hasattr(scene, "compositing_node_group"):
            scene.compositing_node_group = None
        else:
            scene.use_nodes = False
        for tree in owned_trees:
            bpy.data.node_groups.remove(tree)

    assert not failed, failed[:20]

    addon_utils.disable("pie_customizer", default_set=True)
    print(
        "PIE_CUSTOMIZER_NODE_CATALOG_OK",
        bpy.app.version_string,
        len(actions),
    )


if __name__ == "__main__":
    main()
