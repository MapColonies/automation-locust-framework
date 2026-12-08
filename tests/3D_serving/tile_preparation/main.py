"""Generates the tile URL list for the 3D model load test and saves it to
tile_urls/tile_urls.json by default - a separate, explicit step from actually
running the load test, so you can inspect and verify the tiles before
committing to a run.

Run this first:

    python tile_preparation/main.py

Then start the load test whenever you're ready:

    locust -f tests/locustfile_3d_model.py --headless -u 20 -r 5 -t 2m

To save the tile list somewhere else (e.g. a shared drive, a different run's
output folder), pass --output. Point locustfile_3d_model.py at that same
location via the TILE_URLS_FILE env var when you run the load test:

    python tile_preparation/main.py --output /path/to/tiles.json
    TILE_URLS_FILE=/path/to/tiles.json locust -f tests/locustfile_3d_model.py ...
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Model3DConfig, require
from tile_preparation.tile_sampling_service import generate_tiles


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--output",
        default=Model3DConfig.TILE_URLS_FILE,
        help="Where to save the generated tile list (default: %(default)s)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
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

    output_dir = os.path.dirname(args.output)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
    with open(args.output, "w") as f:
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

    print(f"Generated {len(tiles)} tiles -> {args.output}")


if __name__ == "__main__":
    main()
