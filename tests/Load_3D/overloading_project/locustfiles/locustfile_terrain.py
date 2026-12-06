"""Load test for MapColonies' terrain tile service, hitting every tile the
layer advertises (see clients/terrain_tile_client.py for why that's possible
without tree-recursion for this format).

Requires MAPCOLONIES_TOKEN in the environment - get this from your own QA
access, never hardcode it here.

Run headless:

    MAPCOLONIES_TOKEN=... locust -f locustfiles/locustfile_terrain.py --headless -u 20 -r 5 -t 2m

Tune MAX_LEVEL below before a real run - it bounds how many tiles get
walked; the full terrain pyramid can be millions of tiles at high zoom.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

# Loaded before the client import below: it reads MAPCOLONIES_TILES_HOST at
# its own import time, so .env must already be in the environment by then.
load_dotenv()

from locust import HttpUser, between, events, task

from clients.terrain_tile_client import BASE_URL, TILES_HOST, collect_tile_urls

MAX_LEVEL = 8

TILE_URLS: list[str] = []


@events.test_start.add_listener
def load_tile_urls(environment, **kwargs):
    token = os.environ["MAPCOLONIES_TOKEN"]
    TILE_URLS[:] = collect_tile_urls(BASE_URL, token, max_level=MAX_LEVEL)
    print(f"Loaded {len(TILE_URLS)} tile URLs up to level {MAX_LEVEL}")


class TerrainTileUser(HttpUser):
    wait_time = between(0.5, 2)
    host = f"https://{TILES_HOST}"

    @task
    def get_random_tile(self):
        url = random.choice(TILE_URLS)
        self.client.get(url, name="/terrains/srtm100/[z]/[x]/[y].terrain")
