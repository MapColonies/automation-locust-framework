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

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from locust import HttpUser, between, events, task
from locust import stats as locust_stats

from config import TerrainConfig, require
from tile_preparation.terrain_tile_client import BASE_URL, collect_tile_urls

# See locustfile_3d_model.py for why this is set - narrows the end-of-run
# "Response time percentiles" table down to just the median.
locust_stats.PERCENTILES_TO_REPORT = [0.5]

TILE_URLS: list[str] = []


@events.test_start.add_listener
def load_tile_urls(environment, **kwargs):
    token = require(TerrainConfig.TOKEN, "MAPCOLONIES_TOKEN")
    TILE_URLS[:] = collect_tile_urls(BASE_URL, token, max_level=TerrainConfig.MAX_LEVEL)
    if not TILE_URLS:
        # raise SystemExit here only kills this listener's own greenlet, not the
        # whole headless run - users can already be mid-spawn and start calling
        # get_random_tile() with TILE_URLS still empty. environment.runner.quit()
        # is Locust's actual API for stopping a run from an event listener.
        print(
            f"No terrain tile URLs collected up to level {TerrainConfig.MAX_LEVEL} - "
            "check BASE_URL/credentials before trusting this test run"
        )
        environment.runner.quit()
        return
    print(f"Loaded {len(TILE_URLS)} tile URLs up to level {TerrainConfig.MAX_LEVEL}")


class TerrainTileUser(HttpUser):
    wait_time = between(0.5, 2)
    host = f"https://{TerrainConfig.TILES_HOST}"

    @task
    def get_random_tile(self):
        if not TILE_URLS:
            # Covers the brief window before load_tile_urls finishes (or while
            # its environment.runner.quit() shutdown is still in progress) -
            # without this, random.choice crashes with IndexError instead of
            # just skipping until the run actually stops.
            return
        url = random.choice(TILE_URLS)
        with self.client.get(
            url,
            name="/terrains/srtm100/[z]/[x]/[y].terrain",
            catch_response=True,
            timeout=TerrainConfig.REQUEST_TIMEOUT_SECONDS,
        ) as response:
            if not response.ok:
                response.failure(f"status code {response.status_code}")
            # No content-type check here (unlike locustfile_3d_model.py) -
            # the expected Content-Type for this format has never been
            # confirmed against a real response, so asserting one would
            # be a guess, not a verified check.
