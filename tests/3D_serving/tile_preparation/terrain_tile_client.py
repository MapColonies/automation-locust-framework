"""Client for MapColonies' Cesium quantized-mesh terrain layer - yields
every tile URL it advertises (catalog.mapcolonies.net's terrain layer,
served at tiles.mapcolonies.net/api/dem/v1/terrains/<id>/).

This is NOT the OGC 3D Tiles format (tileset.json + children[] + .b3dm,
see model_tile_client.py) - it's Cesium's older terrain layer format, which
is simpler: layer.json's `available` array already lists every existing
tile as {startX, endX, startY, endY} rectangles per zoom level, so there's
no tree to recurse into - just iterate the rectangles and build URLs from
the tile template.
"""

import itertools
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
from common.config.config import Serving3DConfig as Config
from common.config.config import TerrainServingConfig as TerrainConfig

BASE_URL = f"https://{Config.TILES_HOST}/api/dem/v1/terrains/{TerrainConfig.TERRAIN_ID}"


def fetch_layer_json(base_url: str, token: str) -> dict:
    response = requests.get(
        f"{base_url}/layer.json", params={"token": token}, timeout=Config.REQUEST_TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return response.json()


def iter_tile_urls(layer_json: dict, base_url: str, token: str, max_level: int | None = None):
    """Yield every tile URL the layer advertises as available.

    `max_level` caps how deep to go - the number of tiles grows roughly
    4x per level, so walking every level of a real-world terrain can mean
    millions of requests. Leave it None only once you've sized the target
    level range deliberately.
    """
    tile_template = layer_json["tiles"][0]  # e.g. "{z}/{x}/{y}.terrain?v={version}" - the
    # version query param is already part of this template, read from the
    # layer's own "version" field rather than a separately hardcoded
    # constant that could drift out of sync with it.
    version = layer_json["version"]
    available_by_level = layer_json["available"]
    if max_level is not None:
        available_by_level = available_by_level[: max_level + 1]

    for level, rectangles in enumerate(available_by_level):
        for rectangle in rectangles:
            x_range = range(rectangle["startX"], rectangle["endX"] + 1)
            y_range = range(rectangle["startY"], rectangle["endY"] + 1)
            for x, y in itertools.product(x_range, y_range):
                path = tile_template.format(z=level, x=x, y=y, version=version)
                # Defensive: don't assume the template already has a "?"
                # query string (it does today, via "?v={version}", but that
                # could change upstream and silently produce a malformed
                # URL with a stray leading "&").
                separator = "&" if "?" in path else "?"
                yield f"{base_url}/{path}{separator}token={token}"


def collect_tile_urls(base_url: str, token: str, max_level: int | None = None) -> list[str]:
    layer_json = fetch_layer_json(base_url, token)
    return list(iter_tile_urls(layer_json, base_url, token, max_level=max_level))


if __name__ == "__main__":
    from common.config.config import require_3d_serving_env as require

    token = require(Config.TOKEN, "MAPCOLONIES_TOKEN")
    urls = collect_tile_urls(BASE_URL, token, max_level=5)
    print(f"{len(urls)} tile URLs up to level 5")
