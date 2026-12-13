"""Config for the 3D serving load tests - follows this repo's common/config/config.py
convention (a Config base class + per-area subclasses, read from the environment,
aggregated into config_obj), kept local to this folder rather than merged into the
shared common/config/config.py.

No .env / python-dotenv here, matching the rest of this repo: env vars are supplied by
whatever runs the test (export in your shell, CI config, a docker -e flag, etc.), not
loaded from a file.
"""

import os


def require(value: str | None, env_var_name: str) -> str:
    """Fail clearly and immediately if a required env var is missing, instead of
    letting a blank/None value flow silently into a request later on.
    """
    if not value:
        raise RuntimeError(f"{env_var_name} is not set - export it before running")
    return value


class Config:
    TOKEN = os.environ.get("MAPCOLONIES_TOKEN")
    TILES_HOST = os.environ.get("MAPCOLONIES_TILES_HOST") or "tiles.mapcolonies.net"
    REQUEST_TIMEOUT_SECONDS = int(os.environ.get("REQUEST_TIMEOUT_SECONDS", 30))


class Model3DConfig(Config):
    # Whichever model was tested last - not a deliberate default. Swap these four
    # values (and MAX_TILES) for whichever model you're testing next.
    MODEL_NAME = os.environ.get("MODEL_NAME", "efula")
    MODEL_ID = os.environ.get("MODEL_ID", "d124d1b5-dd6c-49ae-8b5c-0c18fd8aacfd")  # עפולה
    ENTRY_PATH = os.environ.get("ENTRY_PATH", "tileset.json")
    MAX_TILES = int(os.environ.get("MAX_TILES", 100))  # kept small - efula's tree is unusually
    # deep/slow to walk, see tile_sampling_service.py's _LEAF_EXPLORATION_CEILING scaling

    # How tile_sampling_service.generate_tiles() mixes its sampling strategies - keys
    # must match tile_sampling_service.STRATEGIES; values don't need to sum to 1,
    # they're normalized automatically.
    STRATEGY_MIX = {
        "depth": 1 / 3,
        "breadth": 1 / 3,
        "root_leaves": 1 / 3,
    }

    # Fixed pause between one request finishing and the next starting, per simulated
    # user (locust.constant). Not the same as requests/second/user when response
    # times exceed this value - the real cycle time is response_time + this value.
    WAIT_TIME_SECONDS = float(os.environ.get("WAIT_TIME_SECONDS", 1.0))

    # A tile that comes back with a Content-Type outside this set is a sign
    # something broke upstream even if the status code still says 200.
    # "application/octet-stream" is confirmed by inspecting a real response
    # header (b3dm/i3dm/pnts/cmpt tiles, served as generic binary). The glTF
    # ones are per the OGC 3D Tiles spec for .gltf (JSON)/.glb (binary) content,
    # not yet confirmed against this service - update them if a real response
    # ever disagrees.
    EXPECTED_CONTENT_TYPES = {
        "application/octet-stream",
        "model/gltf+json",
        "model/gltf-binary",
    }

    # Boundaries (ms) for bucketing response times into a quick pass/fail shape of
    # the distribution - independent from Locust's own percentile chart, exposed as
    # its own endpoint on the web UI (/response_time_breakdown).
    RESPONSE_TIME_BUCKETS_MS = [200, 500, 1000, 3000]

    # Where main.py saves the generated tile list, and locustfile_3d_model.py reads
    # it back from - defaults next to this file so both agree without any setup, but
    # overridable (env var, or main.py's --output flag) to save/load somewhere else.
    TILE_URLS_FILE = os.environ.get(
        "TILE_URLS_FILE",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "tile_urls", "tile_urls.json"),
    )


class TerrainConfig(Config):
    # Bounds how many tiles get walked - the full terrain pyramid can be millions of
    # tiles at high zoom.
    MAX_LEVEL = int(os.environ.get("MAX_LEVEL", 8))


config_obj = {
    "3d_model": Model3DConfig,
    "terrain": TerrainConfig,
}
