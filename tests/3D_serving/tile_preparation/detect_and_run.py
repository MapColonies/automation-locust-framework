"""Checks whether the configured model's entry tileset uses OGC 3D Tiles 1.1
implicit tiling or plain explicit tiling, then runs the matching generator
for you - main_implicit.py or main.py - so you don't have to already know
which kind a given MODEL_ID/ENTRY_PATH is before running anything.

    python tile_preparation/detect_and_run.py

Known limitation (same one main_implicit.py already documents): only checks
the entry tileset's own root tile. A single model can mix implicit and
explicit tiling in different branches further down its tree (confirmed on a
real model - "shumar"'s terrain/buildings branches are explicit, its
roof_furniture/trees branches are implicit) - this only looks at the one
tile ENTRY_PATH actually points to, not every branch under it.
"""

import argparse
import os
import sys

# Adds this project's root (tests/3D_serving/, one level above tile_preparation/)
# to the import path, so "from tile_preparation import ..." below works no
# matter which directory this script is actually run from.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)
# Also adds the repo root (so "from common.config.config import ..." resolves) -
# inserted right after _PROJECT_ROOT, not appended: a pip package literally
# named "common" can be installed in site-packages (a real dependency pulled
# in by requirements.txt), and site-packages comes before anything appended
# to the end of sys.path - this has to outrank that, while _PROJECT_ROOT still
# outranks everything (its own utils/ package included).
sys.path.insert(1, os.path.dirname(os.path.dirname(_PROJECT_ROOT)))

import requests

from common.config.config import Model3DServingConfig as Model3DConfig
from common.config.config import require_3d_serving_env as require
from tile_preparation.model_tile_client import BASE_URL, fetch_tileset_json


def entry_uses_implicit_tiling(token: str) -> bool:
    """Fetch the entry tileset and check whether its root tile has real
    implicit tiling data - not just whether the key is present, since real
    tilesets commonly carry "implicitTiling": null as an unused placeholder.
    """
    entry_url = f"{BASE_URL}/{Model3DConfig.MODEL_ID}/{Model3DConfig.ENTRY_PATH}"
    tileset = fetch_tileset_json(entry_url, token, requests.Session(), cache={})
    if tileset is None:
        raise SystemExit(f"Could not fetch/parse the entry tileset at {entry_url!r}")
    return bool(tileset["root"].get("implicitTiling"))


def main(output_path=None, max_depth=None):
    token = require(Model3DConfig.TOKEN, "MAPCOLONIES_TOKEN")

    if entry_uses_implicit_tiling(token):
        from tile_preparation import main_implicit

        print(f"'{Model3DConfig.ENTRY_PATH}' uses implicit tiling - running main_implicit.py")
        main_implicit.main(output_path or main_implicit._DEFAULT_OUTPUT, max_depth=max_depth)
    else:
        from tile_preparation import main as explicit_main

        print(f"'{Model3DConfig.ENTRY_PATH}' uses explicit tiling - running main.py")
        explicit_main.main(output_path or Model3DConfig.TILE_URLS_FILE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--output",
        default=None,
        help="Where to save the generated tile list (default depends on which generator ends up running)",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=None,
        help="Only used if the model turns out to use implicit tiling - caps how deep to walk",
    )
    args = parser.parse_args()

    main(args.output, max_depth=args.max_depth)
