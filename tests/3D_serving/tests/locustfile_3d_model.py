"""Load test for a MapColonies 3D model (OGC 3D Tiles), hitting content
tiles that main.py already collected and saved to tile_urls/tile_urls.csv
(plus a sibling tile_metadata.json).

Tile generation is a separate, explicit step from running the load test -
run tile_preparation/main.py first, inspect/trust the result, then
start the test whenever you're ready:

    python tile_preparation/main.py
    MAPCOLONIES_TOKEN=... locust -f tests/locustfile_3d_model.py --headless -u 20 -r 5 -t 2m

See common/config/config.py's Model3DServingConfig for which model/entry_path
tile_urls/tile_urls.csv was built from.
"""

import json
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

from locust import FastHttpUser, task
from locust import stats as locust_stats

from common.config.config import Model3DServingConfig as Model3DConfig
from common.config.config import build_3d_serving_wait_time as build_wait_time
from common.config.config import require_3d_serving_env as require
from tile_preparation.tile_output import METADATA_FILENAME
from utils.csv_reader import CSVDictReader
from utils.response_time_tracking import register_latency_breakdown

# Locust's end-of-run "Response time percentiles" table reports a fixed list
# of percentiles by default (50/66/75/80/90/95/98/99/99.9/99.99/100). There's
# no CLI flag for this table specifically, so we narrow it down to just the
# median here.
locust_stats.PERCENTILES_TO_REPORT = [0.5]

TOKEN = require(Model3DConfig.TOKEN, "MAPCOLONIES_TOKEN")

with open(os.path.join(os.path.dirname(Model3DConfig.TILE_URLS_FILE), METADATA_FILENAME)) as f:
    MODEL_NAME = json.load(f)["model_name"]

# Shared across every simulated user. CSVDictReader streams through the file
# row by row (not loaded into memory all at once, unlike json.load()) and
# loops back to the start once exhausted - this guarantees every tile in the
# file actually gets requested over a run, instead of leaving coverage to
# chance via random.choice(). Safe to share without a lock: gevent greenlets
# only switch on an actual blocking call, and next() on this reader does no
# I/O once the file's already open, so it can't be interrupted mid-step.
TILE_READER = CSVDictReader(Model3DConfig.TILE_URLS_FILE)

register_latency_breakdown(Model3DConfig.RESPONSE_TIME_RANGES)


class ModelTileUser(FastHttpUser):
    wait_time = build_wait_time(Model3DConfig)
    # Informational only - each request below uses a full URL already baked
    # into tile_urls/tile_urls.csv by main.py, which is what
    # actually decides the target environment (via MAPCOLONIES_TILES_HOST at
    # generation time). Changing this alone does NOT redirect traffic -
    # re-run main.py for that.
    host = f"https://{Model3DConfig.TILES_HOST}"

    @task
    def get_next_tile(self):
        tile = next(TILE_READER)  # {"url": str, "layer": str} - CSV values are always strings
        name = f"/{MODEL_NAME}/layer_{tile['layer']}"
        with self.client.get(
            tile["url"],
            params={"token": TOKEN},
            name=name,
            catch_response=True,
            timeout=Model3DConfig.REQUEST_TIMEOUT_SECONDS,
        ) as response:
            if not response.ok:
                response.failure(f"status code {response.status_code}")
            # Kept deliberately - catches a 200 that isn't actually the right
            # content (misconfigured proxy/cache, wrong route, etc.), which a
            # status-code check alone can't see. EXPECTED_CONTENT_TYPES is
            # based on real verified responses, not a guess - but we've never
            # actually hit this case in practice, so this is a safety net for
            # a failure mode we haven't observed yet, not a fix for one we
            # have. Its value depends on keeping that set accurate as more
            # formats get tested.
            elif response.headers.get("Content-Type") not in Model3DConfig.EXPECTED_CONTENT_TYPES:
                response.failure(f"unexpected content-type: {response.headers.get('Content-Type')}")
