"""Shared config for the 3D model load test - one source of truth for
scripts/prepare_tiles.py (generates the tile list) and
locustfiles/locustfile_3d_model.py (runs the load test against it).
Everything tunable about the test lives here - change a value, no code
changes needed elsewhere.
"""

import os

MODEL_NAME = "efula"  # human-readable label shown in Locust's stats rows and tile_urls.json
MODEL_ID = "d124d1b5-dd6c-49ae-8b5c-0c18fd8aacfd"  # עפולה
ENTRY_PATH = "tileset.json"
MAX_TILES = 100

# How services.tile_sampling_service.generate_tiles() mixes its sampling
# strategies - change these to shift the balance (e.g. {"depth": 0.3,
# "breadth": 0.5, "root_leaves": 0.2}). Keys must match
# services.tile_sampling_service.STRATEGIES; values don't need to sum to 1,
# they're normalized automatically.
STRATEGY_MIX = {
    "depth": 1 / 3,
    "breadth": 1 / 3,
    "root_leaves": 1 / 3,
}

# Project root (one level up from this config/ folder) - anchors paths
# below so scripts/prepare_tiles.py and locustfiles/locustfile_3d_model.py
# agree on the same file regardless of which directory they're invoked from.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILE_URLS_FILE = os.path.join(_PROJECT_ROOT, "tile_urls", "tile_urls.json")

# Fixed pause between one request finishing and the next starting, per
# simulated user (locust.constant). Note this is NOT the same as requests/
# second per user when response times exceed this value - the real cycle
# time is response_time + WAIT_TIME_SECONDS, since Locust waits for a
# response before starting the next request for that user.
WAIT_TIME_SECONDS = 1.0

# Confirmed by inspecting a real response header - a tile that comes back
# with any other Content-Type is a sign something broke upstream even if
# the status code still says 200.
EXPECTED_CONTENT_TYPE = "application/octet-stream"

# Boundaries (ms) for bucketing response times into a quick pass/fail shape
# of the distribution, e.g. "200-500ms" - independent from Locust's own
# percentile chart, exposed as its own endpoint on the web UI
# (/response_time_breakdown).
RESPONSE_TIME_BUCKETS_MS = [200, 500, 1000, 3000]
