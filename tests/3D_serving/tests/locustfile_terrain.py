"""Load test for MapColonies' terrain tile service, hitting every tile the
layer advertises (see tile_preparation/terrain_tile_client.py for why that's
possible without tree-recursion for this format).

Requires MAPCOLONIES_TOKEN in the environment - get this from your own QA
access, never hardcode it here.

Run headless:

    MAPCOLONIES_TOKEN=... locust -f tests/locustfile_terrain.py --headless -u 20 -r 5 -t 2m

Tune MAX_LEVEL via the MAX_LEVEL env var before a real run - it bounds how
many tiles get walked; the full terrain pyramid can be millions of tiles at
high zoom.
"""

import itertools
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

from locust import FastHttpUser, events, task
from locust import stats as locust_stats

from common.config.config import TerrainServingConfig as TerrainConfig
from common.config.config import build_3d_serving_wait_time as build_wait_time
from common.config.config import require_3d_serving_env as require
from tile_preparation.terrain_tile_client import BASE_URL, collect_tile_urls

# See locustfile_3d_model.py for why this is set - narrows the end-of-run
# "Response time percentiles" table down to just the median.
locust_stats.PERCENTILES_TO_REPORT = [0.5]

TILE_URLS: list[str] = []
# Created only once TILE_URLS is actually populated (see load_tile_urls below) -
# None until then, so the task can tell "not ready yet" apart from "ready."
TILE_CYCLE: itertools.cycle | None = None


@events.test_start.add_listener
def load_tile_urls(environment, **kwargs):
    global TILE_CYCLE
    token = require(TerrainConfig.TOKEN, "MAPCOLONIES_TOKEN")
    TILE_URLS[:] = collect_tile_urls(BASE_URL, token, max_level=TerrainConfig.MAX_LEVEL)
    if not TILE_URLS:
        # raise SystemExit here only kills this listener's own greenlet, not the
        # whole headless run - users can already be mid-spawn and start calling
        # get_next_tile() with TILE_CYCLE still None. environment.runner.quit()
        # is Locust's actual API for stopping a run from an event listener.
        print(
            f"No terrain tile URLs collected up to level {TerrainConfig.MAX_LEVEL} - "
            "check BASE_URL/credentials before trusting this test run"
        )
        environment.runner.quit()
        return
    # Cycles through the whole list in order (wrapping back to the start once
    # exhausted) rather than random.choice() - guarantees every tile actually
    # gets requested over a run, instead of leaving coverage to chance.
    TILE_CYCLE = itertools.cycle(TILE_URLS)
    print(f"Loaded {len(TILE_URLS)} tile URLs up to level {TerrainConfig.MAX_LEVEL}")


class TerrainTileUser(FastHttpUser):
    wait_time = build_wait_time(TerrainConfig)
    host = f"https://{TerrainConfig.TILES_HOST}"

    @task
    def get_next_tile(self):
        if TILE_CYCLE is None:
            # Not redundant with the guard in load_tile_urls above - that one
            # only stops its own listener greenlet (environment.runner.quit()
            # schedules a shutdown, it doesn't happen instantly), so an
            # already-spawned user can still reach this task in the brief
            # window before the run actually stops. Confirmed by removing
            # this check: it crashes with IndexError: Cannot choose from an
            # empty sequence instead of just waiting out the shutdown.
            return
        url = next(TILE_CYCLE)
        with self.client.get(
            url,
            name=f"/terrains/{TerrainConfig.TERRAIN_ID}/[z]/[x]/[y].terrain",
            catch_response=True,
            timeout=TerrainConfig.REQUEST_TIMEOUT_SECONDS,
        ) as response:
            if not response.ok:
                response.failure(f"status code {response.status_code}")
            elif response.headers.get("Content-Type") not in TerrainConfig.EXPECTED_CONTENT_TYPES:
                response.failure(f"unexpected content-type: {response.headers.get('Content-Type')}")
