"""The three tree-walk strategies used to sample content tiles from a
MapColonies 3D model's tileset tree, plus the shared node-expansion logic
they all build on. Built on top of the raw API client in
model_tile_client.py. See tile_sampling_service.py for the public entry
point (generate_tiles()) that actually splits a tile budget across these
strategies and combines the result.

- "breadth": a few tiles from every branch at the current depth before
  dropping deeper - spreads evenly across the whole model.
- "depth": drills all the way down one branch before moving to the next -
  simulates a user zooming into one area.
- "root_leaves": samples only the shallowest (lowest-detail) and deepest
  (highest-detail) tiles, skipping the middle - the two extremes of LOD.

Each strategy returns a list of (tile_url, depth) pairs - depth is 0-based
here (the entry tileset's root is depth 0); generate_tiles() converts this
to the 1-based "layer" that's actually exposed to callers.

All three strategies share one requests.Session (connection reuse) and one
tileset-JSON fetch cache (model_tile_client.fetch_tileset_json), so a
nested tileset file that multiple strategies both reach - which happens
often near the root - is only fetched once.
"""

import os
import sys
from collections import deque

import requests

# Adds this project's root (tests/3D_serving/, one level above this file's own
# folder) to the import path, so imports like "from tile_preparation import ..."
# below work no matter which directory this script is actually run from.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tile_preparation.implicit_tiling_client import collect_implicit_tiles
from tile_preparation.model_tile_client import directory_of, fetch_tileset_json, tile_url

# Equal mix by default - override per call, or centrally via Model3DServingConfig
# (see common/config/config.py), to shift the balance. Keys must match
# STRATEGIES below; values are weights, not required to sum to 1 - they're
# normalized automatically.
DEFAULT_STRATEGY_MIX: dict[str, float] = {
    "depth": 1 / 3,
    "breadth": 1 / 3,
    "root_leaves": 1 / 3,
}

# Ceiling on nodes visited while searching for true leaf tiles (root_leaves
# strategy) - bounds the cost of searching a huge tree for its deepest dead
# ends. Scaled down for small budgets in _walk_root_and_leaves, so asking
# for a handful of tiles doesn't still cost up to this many node visits on
# a deep/branchy tree (this is what made generation slow for efula, whose
# tree reaches ~15 levels, even with a small max_tiles).
_LEAF_EXPLORATION_CEILING = 1000


def _expand_node(
    node: dict, directory: str, token: str, session: requests.Session, cache: dict
) -> tuple[list[tuple[str, int]], list[tuple[dict, str]]]:
    """Resolve one tree node's content - a mesh tile, a pointer to a further
    nested tileset, or (if the node has real, non-null "implicitTiling" - a
    model can mix this with ordinary explicit tiles in other branches, as
    confirmed on a real model) a whole implicit-tiling subtree - and list
    where traversal continues from here: the nested tileset's root (if any)
    plus this node's own children.

    Returns (mesh_tiles, next_items): mesh_tiles is a list of (url,
    depth_offset) pairs rather than a single optional URL, since an implicit
    node can resolve to many real tiles at once, each at its own depth
    relative to this node (0 for an ordinary single mesh tile).
    """
    if node.get("implicitTiling"):
        # Fully resolved by collect_implicit_tiles() already - nothing left
        # to recurse into via the normal children-array walk below.
        return collect_implicit_tiles(node, directory, token, session, cache), []

    next_items: list[tuple[dict, str]] = []
    mesh_tiles: list[tuple[str, int]] = []

    content = node.get("content")
    if content and "uri" in content:
        resolved_url = tile_url(directory, content["uri"])
        if resolved_url.endswith(".json"):
            nested = fetch_tileset_json(resolved_url, token, session, cache)
            if nested is not None:
                next_items.append((nested["root"], directory_of(resolved_url)))
        else:
            mesh_tiles.append((resolved_url, 0))

    next_items.extend((child, directory) for child in node.get("children", []))
    return mesh_tiles, next_items


def _walk_breadth_first(
    entry_url: str, token: str, budget: int, session: requests.Session, cache: dict
) -> list[tuple[str, int]]:
    """A few tiles from every branch at the current depth before dropping
    into the next level - never drilled all the way down one branch while
    its siblings go untouched.
    """
    if budget <= 0:
        return []
    root_json = fetch_tileset_json(entry_url, token, session, cache)
    if root_json is None:
        return []

    frontier = deque([(root_json["root"], directory_of(entry_url), 0)])
    tiles: list[tuple[str, int]] = []
    while frontier and len(tiles) < budget:
        node, directory, depth = frontier.popleft()
        mesh_tiles, next_items = _expand_node(node, directory, token, session, cache)
        for url, depth_offset in mesh_tiles:
            tiles.append((url, depth + depth_offset))
        frontier.extend((child_node, child_dir, depth + 1) for child_node, child_dir in next_items)
    return tiles


def _walk_depth_first(
    entry_url: str, token: str, budget: int, session: requests.Session, cache: dict
) -> list[tuple[str, int]]:
    """Drills all the way down one branch before moving to the next
    sibling - simulates following one path deep into the model.
    """
    if budget <= 0:
        return []
    root_json = fetch_tileset_json(entry_url, token, session, cache)
    if root_json is None:
        return []

    stack = [(root_json["root"], directory_of(entry_url), 0)]
    tiles: list[tuple[str, int]] = []
    while stack and len(tiles) < budget:
        node, directory, depth = stack.pop()
        mesh_tiles, next_items = _expand_node(node, directory, token, session, cache)
        for url, depth_offset in mesh_tiles:
            tiles.append((url, depth + depth_offset))
        stack.extend((child_node, child_dir, depth + 1) for child_node, child_dir in reversed(next_items))
    return tiles


def _walk_root_and_leaves(
    entry_url: str, token: str, budget: int, session: requests.Session, cache: dict
) -> list[tuple[str, int]]:
    """Samples only the shallowest (root-level, lowest-detail) tiles and the
    deepest (true leaf, highest-detail) tiles, skipping the middle levels -
    the two extremes of level-of-detail.

    One breadth-first pass serves both halves at once: root tiles are just
    the first ones a breadth-first walk encounters, and leaf tiles are
    found by tracking each content tile's depth and keeping the deepest
    ones whose node has no further children.
    """
    if budget <= 0:
        return []
    root_budget = (budget + 1) // 2
    leaf_budget = budget - root_budget

    root_json = fetch_tileset_json(entry_url, token, session, cache)
    if root_json is None:
        return []

    # Scaled to the budget actually requested, capped at the ceiling - a
    # small budget on a deep tree shouldn't still cost ~1000 node visits.
    # Floor of 50 gives even a tiny budget some room to actually find a
    # real leaf, since most visited nodes along the way won't be one.
    exploration_cap = min(_LEAF_EXPLORATION_CEILING, max(50, budget * 5))

    frontier = deque([(root_json["root"], directory_of(entry_url), 0)])
    root_tiles: list[tuple[str, int]] = []
    leaf_candidates: list[tuple[int, str]] = []
    visited_nodes = 0

    while frontier and visited_nodes < exploration_cap:
        node, directory, depth = frontier.popleft()
        visited_nodes += 1
        mesh_tiles, next_items = _expand_node(node, directory, token, session, cache)
        # An implicit-tiling node resolves to zero or more tiles at once, at
        # varying depths, with nothing further to recurse into (next_items is
        # always empty for it) - so every one of its tiles is both a root-tile
        # candidate and a leaf candidate, same as an ordinary childless tile.
        for url, depth_offset in mesh_tiles:
            tile_depth = depth + depth_offset
            if len(root_tiles) < root_budget:
                root_tiles.append((url, tile_depth))
            if not next_items:
                leaf_candidates.append((tile_depth, url))
        frontier.extend((child_node, child_dir, depth + 1) for child_node, child_dir in next_items)

    leaf_candidates.sort(key=lambda candidate: candidate[0], reverse=True)
    leaf_tiles = [(url, depth) for depth, url in leaf_candidates[:leaf_budget]]
    return root_tiles + leaf_tiles


STRATEGIES = {
    "depth": _walk_depth_first,
    "breadth": _walk_breadth_first,
    "root_leaves": _walk_root_and_leaves,
}
