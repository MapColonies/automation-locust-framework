"""Generates the tile URL list for the 3D model load test and saves it to
tile_urls/tile_urls.json - a separate, explicit step from actually running
the load test, so you can inspect and verify the tiles before committing
to a run.

Run this first:

    python tile_generator/prepare_tiles.py

Then start the load test whenever you're ready:

    locust -f load_test/locustfile_3d_model.py --headless -u 20 -r 5 -t 2m
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Model3DConfig, require
from tile_generator.tile_sampling_service import generate_tiles


def main():
    token = require(Model3DConfig.TOKEN, "MAPCOLONIES_TOKEN")

    tiles = generate_tiles(
        Model3DConfig.MODEL_ID,
        max_tiles=Model3DConfig.MAX_TILES,
        token=token,
        entry_path=Model3DConfig.ENTRY_PATH,
        strategy_mix=Model3DConfig.STRATEGY_MIX,
    )
    if not tiles:
        raise SystemExit(
            f"No tiles generated for model_id={Model3DConfig.MODEL_ID!r}, "
            f"entry_path={Model3DConfig.ENTRY_PATH!r} - check those values in config.py "
            "before trusting tile_urls.json"
        )

    os.makedirs(os.path.dirname(Model3DConfig.TILE_URLS_FILE), exist_ok=True)
    with open(Model3DConfig.TILE_URLS_FILE, "w") as f:
        json.dump(
            {
                "model_name": Model3DConfig.MODEL_NAME,
                "model_id": Model3DConfig.MODEL_ID,
                "entry_path": Model3DConfig.ENTRY_PATH,
                "strategy_mix": Model3DConfig.STRATEGY_MIX,
                "tiles": tiles,
            },
            f,
            indent=2,
        )

    print(f"Generated {len(tiles)} tiles -> {Model3DConfig.TILE_URLS_FILE}")


if __name__ == "__main__":
    main()
