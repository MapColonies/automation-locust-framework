"""generate_tiles() - the single public entry point for sampling content
tiles from a MapColonies 3D model's tileset tree. The actual strategies it
runs (breadth/depth/root+leaves) live in tile_sampling_strategies.py; this
file is just "how to split a tile budget across them and combine the
result," not the tree-walking logic itself.

Tile URLs are deliberately token-free - the token is attached only at the
moment of an actual HTTP request, so it's never written into a saved tile
list on disk.
"""

import os
import sys

import requests

# Adds this project's root (tests/3D_serving/, one level above this file's own
# folder) to the import path, so imports like "from tile_preparation import ..."
# below work no matter which directory this script is actually run from.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)
# Also adds the repo root (so "from common.config.config import ..." resolves) -
# inserted right after _PROJECT_ROOT, not appended: a pip package literally
# named "common" can be installed in site-packages (a real dependency pulled
# in by requirements.txt), and site-packages comes before anything appended
# to the end of sys.path - this has to outrank that, while _PROJECT_ROOT still
# outranks everything (its own utils/ package included).
sys.path.insert(1, os.path.dirname(os.path.dirname(_PROJECT_ROOT)))
from tile_preparation.model_tile_client import BASE_URL
from tile_preparation.tile_sampling_strategies import DEFAULT_STRATEGY_MIX, STRATEGIES


def _split_budget(total: int, strategy_mix: dict[str, float]) -> dict[str, int]:
    """Turn percentage-ish weights into exact integer tile counts summing to
    total, via largest-remainder rounding. Weights don't need to sum to 1.
    """
    total_weight = sum(strategy_mix.values())
    if total_weight <= 0:
        raise ValueError(f"strategy_mix weights must sum to a positive number, got {strategy_mix!r}")
    raw = {name: total * weight / total_weight for name, weight in strategy_mix.items()}
    counts = {name: int(value) for name, value in raw.items()}

    remainder = total - sum(counts.values())
    by_leftover_fraction = sorted(strategy_mix, key=lambda name: raw[name] - counts[name], reverse=True)
    for name in by_leftover_fraction[:remainder]:
        counts[name] += 1
    return counts


def generate_tiles(
    model_id: str,
    max_tiles: int,
    token: str,
    entry_path: str = "tileset.json",
    strategy_mix: dict[str, float] | None = None,
) -> list[dict]:
    """Walk model_id's 3D Tiles tree, returning up to max_tiles content
    tiles (mostly .b3dm mesh files) sampled via a mix of strategies (see
    tile_sampling_strategies.py and STRATEGIES) - depth-first, breadth-first
    and root+leaves - split across max_tiles by strategy_mix's weights
    (default: equal thirds).

    Each result is {"url": <token-free URL>, "layer": <tree depth, 1-based>}
    - the entry tileset's root is layer 1, its direct children layer 2, and
    so on.

    entry_path defaults to "tileset.json", which works for models served
    flat at their model_id root. Pass the real relative path for models
    that don't use that convention (see model_tile_client.py).

    A tile reachable by more than one strategy is only returned once, so
    the result may be a little short of max_tiles when strategies overlap
    (common near the root) - the returned list is always deduplicated.
    """
    strategy_mix = strategy_mix or DEFAULT_STRATEGY_MIX
    budgets = _split_budget(max_tiles, strategy_mix)
    entry_url = f"{BASE_URL}/{model_id}/{entry_path}"
    cache: dict[str, dict | None] = {}

    content_tiles: list[tuple[str, int]] = []
    with requests.Session() as session:
        for name, budget in budgets.items():
            if budget <= 0:
                continue
            content_tiles.extend(STRATEGIES[name](entry_url, token, budget, session, cache))

    seen = set()
    deduplicated = []
    for url, depth in content_tiles:
        if url not in seen:
            seen.add(url)
            deduplicated.append({"url": url, "layer": depth + 1})  # 1-based: see docstring
    return deduplicated[:max_tiles]


if __name__ == "__main__":
    from common.config.config import Serving3DConfig as Config
    from common.config.config import require_3d_serving_env as require

    token = require(Config.TOKEN, "MAPCOLONIES_TOKEN")
    model_id = "d124d1b5-dd6c-49ae-8b5c-0c18fd8aacfd"
    tiles = generate_tiles(model_id, max_tiles=30, token=token)
    print(f"{len(tiles)} tiles")
