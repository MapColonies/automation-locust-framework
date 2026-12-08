"""Load test for a MapColonies 3D model (OGC 3D Tiles), hitting content
tiles that prepare_tiles.py already collected and saved to
tile_urls/tile_urls.json.

Tile generation is a separate, explicit step from running the load test -
run tile_preparation/prepare_tiles.py first, inspect/trust the result, then
start the test whenever you're ready:

    python tile_preparation/prepare_tiles.py
    MAPCOLONIES_TOKEN=... locust -f tests/locustfile_3d_model.py --headless -u 20 -r 5 -t 2m

See config.py for which model/entry_path tile_urls/tile_urls.json was built from.
"""

import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
from locust import HttpUser, constant, events, task
from locust import stats as locust_stats

from config import Model3DConfig, require

# Locust's end-of-run "Response time percentiles" table reports a fixed list
# of percentiles by default (50/66/75/80/90/95/98/99/99.9/99.99/100). There's
# no CLI flag for this table specifically, so we narrow it down to just the
# median here.
locust_stats.PERCENTILES_TO_REPORT = [0.5]

TOKEN = require(Model3DConfig.TOKEN, "MAPCOLONIES_TOKEN")

with open(Model3DConfig.TILE_URLS_FILE) as f:
    _tile_data = json.load(f)
MODEL_NAME = _tile_data["model_name"]
TILES: list[dict] = _tile_data["tiles"]


def _bucket_labels(boundaries: list[int]) -> list[str]:
    labels = []
    previous = 0
    for boundary in boundaries:
        labels.append(f"{previous}-{boundary}ms")
        previous = boundary
    labels.append(f">{boundaries[-1]}ms")
    return labels


def _bucket_label_for(response_time_ms: float, boundaries: list[int]) -> str:
    previous = 0
    for boundary in boundaries:
        if response_time_ms < boundary:
            return f"{previous}-{boundary}ms"
        previous = boundary
    return f">{boundaries[-1]}ms"


response_time_counts = {label: 0 for label in _bucket_labels(Model3DConfig.RESPONSE_TIME_BUCKETS_MS)}


@events.test_start.add_listener
def reset_response_time_counts(environment, **kwargs):
    for label in response_time_counts:
        response_time_counts[label] = 0


@events.request.add_listener
def track_response_time_bucket(response_time, **kwargs):
    response_time_counts[_bucket_label_for(response_time, Model3DConfig.RESPONSE_TIME_BUCKETS_MS)] += 1


@events.init.add_listener
def register_response_time_breakdown_endpoint(environment, **kwargs):
    if not environment.web_ui:
        return

    @environment.web_ui.app.route("/response_time_breakdown")
    def response_time_breakdown():
        total = sum(response_time_counts.values())
        if total == 0:
            return {"total_requests": 0, "percent_by_bucket": {}}
        percent_by_bucket = {
            label: round(count / total * 100, 1) for label, count in response_time_counts.items()
        }
        return {"total_requests": total, "percent_by_bucket": percent_by_bucket}


class ModelTileUser(HttpUser):
    wait_time = constant(Model3DConfig.WAIT_TIME_SECONDS)
    # Informational only - each request below uses a full URL already baked
    # into tile_urls/tile_urls.json by prepare_tiles.py, which is what
    # actually decides the target environment (via MAPCOLONIES_TILES_HOST at
    # generation time). Changing this alone does NOT redirect traffic -
    # re-run prepare_tiles.py for that.
    host = f"https://{Model3DConfig.TILES_HOST}"

    @task
    def get_random_tile(self):
        tile = random.choice(TILES)
        name = f"/{MODEL_NAME}/layer_{tile['layer']}"
        with self.client.get(
            tile["url"],
            params={"token": TOKEN},
            name=name,
            catch_response=True,
            timeout=Model3DConfig.REQUEST_TIMEOUT_SECONDS,
        ) as response:
            try:
                if not response.ok:
                    response.failure(f"status code {response.status_code}")
                elif response.headers.get("Content-Type") != Model3DConfig.EXPECTED_CONTENT_TYPE:
                    response.failure(f"unexpected content-type: {response.headers.get('Content-Type')}")
            except requests.exceptions.RequestException as exc:
                # A transport-level error (e.g. the connection dropping
                # mid-transfer) surfaces here, not as a normal status code -
                # record it as a failure instead of letting it crash the
                # task and hide in Locust's separate Exceptions tab.
                response.failure(str(exc))
