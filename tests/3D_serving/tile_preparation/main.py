"""Generates the tile URL list for the 3D model load test and saves it to
tile_urls/tile_urls.csv by default - a separate, explicit step from actually
running the load test, so you can inspect and verify the tiles before
committing to a run.

Run this first:

    python tile_preparation/main.py

Then start the load test whenever you're ready:

    locust -f tests/locustfile_3d_model.py --headless -u 20 -r 5 -t 2m

To save the tile list somewhere else (e.g. a shared drive, a different run's
output folder), pass --output. Point locustfile_3d_model.py at that same
location via the TILE_URLS_FILE env var when you run the load test:

    python tile_preparation/main.py --output /path/to/tiles.csv
    TILE_URLS_FILE=/path/to/tiles.csv locust -f tests/locustfile_3d_model.py ...
"""

import argparse
import os
import sys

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

from common.config.config import Model3DServingConfig as Model3DConfig
from common.config.config import require_3d_serving_env as require
from tile_preparation.tile_output import write_tile_output
from tile_preparation.tile_sampling_service import generate_tiles


def main(output_path):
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
            "before trusting tile_urls.csv"
        )

    metadata_path = write_tile_output(
        output_path,
        tiles,
        model_name=Model3DConfig.MODEL_NAME,
        model_id=Model3DConfig.MODEL_ID,
        entry_path=Model3DConfig.ENTRY_PATH,
        strategy_mix=Model3DConfig.STRATEGY_MIX,
    )

    print(f"Generated {len(tiles)} tiles -> {output_path} (metadata -> {metadata_path})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--output",
        default=Model3DConfig.TILE_URLS_FILE,
        help="Where to save the generated tile list (default: %(default)s)",
    )
    args = parser.parse_args()

    main(args.output)
