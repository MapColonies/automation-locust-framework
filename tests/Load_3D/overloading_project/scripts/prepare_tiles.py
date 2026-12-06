"""Generates the tile URL list for the 3D model load test and saves it to
tile_urls/tile_urls.json - a separate, explicit step from actually running
the load test, so you can inspect and verify the tiles before committing
to a run.

Run this first:

    python scripts/prepare_tiles.py

Then start the load test whenever you're ready:

    locust -f locustfiles/locustfile_3d_model.py --headless -u 20 -r 5 -t 2m
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

# Loaded before the project imports below: services/clients read
# MAPCOLONIES_TILES_HOST at their own import time, so .env must already be
# in the environment by then, not just before main() runs.
load_dotenv()

from config.load_test_config import ENTRY_PATH, MAX_TILES, MODEL_ID, MODEL_NAME, STRATEGY_MIX, TILE_URLS_FILE
from services.tile_sampling_service import generate_tiles


def main():
    token = os.environ["MAPCOLONIES_TOKEN"]

    tiles = generate_tiles(
        MODEL_ID, max_tiles=MAX_TILES, token=token, entry_path=ENTRY_PATH, strategy_mix=STRATEGY_MIX
    )

    os.makedirs(os.path.dirname(TILE_URLS_FILE), exist_ok=True)
    with open(TILE_URLS_FILE, "w") as f:
        json.dump(
            {
                "model_name": MODEL_NAME,
                "model_id": MODEL_ID,
                "entry_path": ENTRY_PATH,
                "strategy_mix": STRATEGY_MIX,
                "tiles": tiles,
            },
            f,
            indent=2,
        )

    print(f"Generated {len(tiles)} tiles -> {TILE_URLS_FILE}")


if __name__ == "__main__":
    main()
