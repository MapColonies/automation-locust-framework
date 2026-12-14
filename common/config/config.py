import json
import os
from plistlib import loads


class Config:
    TOKEN = os.environ.get("SECRET_VALUE_API", None)
    HOST = os.environ.get("HOST", "Enter a host")
    WAIT_TIME_FUNC = int(os.environ.get("wait_function", 1))
    WAIT_TIME = int(os.environ.get("wait_time", 1))
    MAX_WAIT = int(os.environ.get("max_wait", 1))
    MIN_WAIT = int(os.environ.get("min_wait", 1))
    LAYERS_LIST = os.environ.get("layer_list", "shay44").split(",")
    WMTS_CAPABILITIES_URL = os.environ.get("wmts_capabilities_url", "")
    RESULTS_PATH = os.environ.get("result_path", f"{os.getcwd()}")
    percent_ranges = os.environ.get("percent_ranges", [100, 500])
    MAX_ROWS_PER_FILE = os.environ.get("MAX_ROWS_PER_FILE", 5000)
    OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "request_logs")


class WmtsConfig(Config):
    LAYER_TYPE = os.environ.get("layer_type", "wmts")
    LAYER_NAME = os.environ.get("layer", "aza_south-Orthophoto")
    GRID_NAME = os.environ.get("gridName", "WorldCRS84")
    TOKEN = os.environ.get("SECRET_VALUE_API", None)
    IMAGE_FORMAT = os.environ.get("imageType", ".png")
    # IMAGE_FORMAT = os.environ.get("imageType", ".jpeg")
    WMTS_CSV_PATH = os.environ.get("wmts_csv_path", "test_data/tiles.csv")
    REQUESTS_RECORDS_CSV = os.environ.get(
        "requests_records_csv", f"{os.getcwd()}/tests/stats.csv"
    )


class PycswConfig(Config):
    PYCSW_ID_PROPERTY = os.environ.get("mc_id_property", "mc:id")
    PYCSW_REGION_PROPERTY = os.environ.get("mc_region_property", "mc:region")
    PYCSW_POLYGON_PROPERTY = os.environ.get(
        "mc_polygon_property", "mc:layerPolygonParts"
    )
    PYCSW_ID_VALUE = os.environ.get(
        "mc_id_value", "d53a03e3-650b-4f4e-9047-071667741c08"
    )
    PYCSW_REGION_VALUE = os.environ.get("mc_region_value", "string")
    PYCSW_POLYGON_VALUE = os.environ.get("mc_polygon_value", "s")


class ProActiveConfig(Config):
    pyscw_host = os.environ.get("pyscw_host_value", None)
    wmts_host = os.environ.get("wmts_host_value", None)
    layers_amount = os.environ.get("layers_amount", None)
    column_names = ["product_id", "max_resolution_deg", "product_bbox"]
    db_for_query = "records"


class ElevationConfig(Config):
    response_schema = {
        "type": "object",
        "required": ["data", "products"],
        "properties": {
            "data": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["longitude", "latitude", "height"],
                    "properties": {
                        "longitude": {
                            "type": "number",
                            "format": "double"
                        },
                        "latitude": {
                            "type": "number",
                            "format": "double"
                        },
                        "height": {
                            "type": "number",
                            "nullable": True,
                            "format": "double"
                        },
                        "productId": {
                            "type": "string"
                        }
                    }
                }
            },
            "products": {
                "type": "object",
                "additionalProperties": {
                    "type": "object",
                    "properties": {
                        "productType": {
                            "oneOf": [
                                {"$ref": "#/definitions/productTypeEnum"}
                            ]
                        },
                        "resolutionMeter": {
                            "type": "number",
                            "format": "double"
                        },
                        "absoluteAccuracyLEP90": {
                            "type": "number",
                            "format": "double"
                        },
                        "updateDate": {
                            "type": "string",
                            "format": "date-time"
                        }
                    }
                }
            }
        },
        "definitions": {
            "productTypeEnum": {
                "type": "string",
                "enum": ["DSM", "DTM", "MIXED"]
            }
        }
    }
    elevation_host = os.environ.get("elevation_host_value", None)
    positions_path = os.environ.get(
        "positions_path_value",
        "/home/shayavr/Desktop/git/automation-locust-framework/test_data/myJson.json",
    )
    headers = os.environ.get(
        "headers_value",
        {"Content-Type": "application/octet-stream", "Cache-Control": "no-cache"},
    )
    results_path = os.environ.get("results_path", f"{os.getcwd()}")
    # percent_ranges = os.environ.get(
    #     "percent_ranges", [(0, 100), (101, 500), (501, float('inf'))]
    # )
    percent_ranges = os.environ.get(
        "percent_ranges", [100, 500]
    )

    bulks_root_folder = os.environ.get(
        "bulks_root_folder", "/home/shayavr/Documents/bulks_input"
    )
    wait_time = os.environ.get("wait_time", 1)
    graph_name = os.environ.get("graph_name", "avg_rps_vs_user_amount")
    terrain_csv_path = os.environ.get("terrain_csv_path",
                                      "/home/shayavr/Desktop/git/automation-locust-framework/test_data/new.csv")
    payload_flag = os.environ.get("payload_flag", True)
    token_flag = os.environ.get("token_flag", True)
    # payload_flag = os.environ.get("payload_flag", True)
    # token_flag = os.environ.get("token_flag", True)
    points_amount_range = os.environ.get("points_amount_range", 5)
    poly = os.environ.get(
        "polygon",
        [[
            (34.78599261466954, 30.62650484692135),
            (34.78599261466954, 30.56735846770877),
            (34.873818350199315, 30.56735846770877),
            (34.873818350199315, 30.62650484692135),
            (34.78599261466954, 30.62650484692135),
        ],
            [
                (34.75686905280091, 30.674265565587575),
                (34.75686905280091, 30.668797385759987),
                (34.756895479083596, 30.668797385759987),
                (34.756895479083596, 30.674265565587575),
                (34.75686905280091, 30.674265565587575),
            ]
        ]
    )
    exclude_fields = os.environ.get("exclude_fields", True)
    TERRAIN_lAYER = os.environ.get("layer_type", "terrains")
    TERRAIN_NAME = os.environ.get("terrain_name", "combined_srtm_30_100_il_ever")
    TERRAIN_FORMAT = os.environ.get("terrain_format", ".terrain")


class Config3D(Config):
    CSV_DATA_PATH = os.environ.get(
        "CSV_3D_DATA_PATH",
        "/home/shayavr/Desktop/git/automation-locust-framework/test_data/lol.csv",
    )
    exclude_fields = os.environ.get("exclude_fields", False)
    normality_threshold = os.environ.get(
        "normality_threshold", {"low_response_time": 20, "high_response_time": 800}
    )


class WfsConfig(Config):
    REQUEST_METHOD = os.getenv("REQUEST_METHOD", "POST")
    BBOX_MAPPING = os.getenv("BBOX_MAPPING",
                             "/home/shayavr/Desktop/git/automation-locust-framework/test_data/type_by_bbox.json")
    ATTRIBUTE_MAPPING = os.getenv("ATTTRIBUTE_MAPPING",
                                  "/home/shayavr/Desktop/git/automation-locust-framework/test_data/attribute_query.json")
    WFS_URL = os.getenv("WFS_URL",
                        "https://geoserver-2-27-vector-dev.apps.j1lk3njp.eastus.aroapp.io/geoserver/core/wfs")
    MIN_RADIUS = int(os.getenv("MIN_RADIUS", 100))
    MAX_RADIUS = int(os.getenv("MAX_RADIUS", 5000))
    VERSION = os.getenv("VERSION", "2.0.0")
    ID_LIST = os.getenv("ID_LIST",
                        ["004CAF38-2758-99B6-6A29-6E648A5CA573", "03C9B549-AA0C-8164-84FF-819755085F6B4"])
    ROI_PATH = os.environ.get("ROI_PATH", "/home/shayavr/Desktop/git/automation-locust-framework/test_data/roi.geojson")
    TYPE_NAMES = os.environ.get("TYPE_NAMES", '{"key":"SWAP_TEST-RasterVectorBest"}')
    MIN_WIDTH = float(os.environ.get("MIN_WIDTH", 1))
    MAX_WIDTH = float(os.environ.get("MAX_WIDTH", 100))
    MIN_HEIGHT = float(os.environ.get("MIN_HEIGHT", 1))
    MAX_HEIGHT = float(os.environ.get("MAX_HEIGHT", 100))
    VERTEX_COUNT = int(os.environ.get("VERTEX_COUNT", 5))
    SRS_NAME = os.environ.get("SRS_NAME", "EPSG:4326")
    PROPERTY_NAME = os.environ.get("PROPERTY_NAME", "geom")
    TYPE_NAME = os.environ.get("TYPE_NAME", "buildings")


# --- 3D serving load tests (tests/3D_serving/) ---
#
# Deliberately NOT a subclass of the Config above: that one's TOKEN reads
# SECRET_VALUE_API, while every command/doc for this test suite uses
# MAPCOLONIES_TOKEN - inheriting it would either silently break that convention
# or need immediately overriding right back, so these stand on their own
# instead. tests/3D_serving/config.py re-exports everything below so the rest
# of that test suite's own files don't need to change their imports.


def require_3d_serving_env(value: str | None, env_var_name: str) -> str:
    """Fail clearly and immediately if a required env var is missing, instead of
    letting a blank/None value flow silently into a request later on.
    """
    if not value:
        raise RuntimeError(f"{env_var_name} is not set - export it before running")
    return value


# tests/3D_serving/, independent of wherever this file itself lives, so
# TILE_URLS_FILE below still defaults next to that test suite's own files.
_3D_SERVING_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tests", "3D_serving"
)


class Serving3DConfig:
    TOKEN = os.environ.get("MAPCOLONIES_TOKEN")
    TILES_HOST = os.environ.get("MAPCOLONIES_TILES_HOST") or "tiles.mapcolonies.net"
    REQUEST_TIMEOUT_SECONDS = int(os.environ.get("REQUEST_TIMEOUT_SECONDS", 30))

    # How long each simulated user pauses between one request finishing and the
    # next starting. "constant" (the default) uses a fixed pause of exactly
    # WAIT_TIME_SECONDS - deliberately exact, not a range, so requests/second per
    # user stays predictable and easy to reason about. "random" instead uses a
    # random pause between WAIT_TIME_MIN_SECONDS and WAIT_TIME_MAX_SECONDS, for
    # more varied (less predictable) simulated behavior.
    WAIT_TIME_MODE = os.environ.get("WAIT_TIME_MODE", "constant")
    WAIT_TIME_SECONDS = float(os.environ.get("WAIT_TIME_SECONDS", 1.0))
    WAIT_TIME_MIN_SECONDS = float(os.environ.get("WAIT_TIME_MIN_SECONDS", 0.5))
    WAIT_TIME_MAX_SECONDS = float(os.environ.get("WAIT_TIME_MAX_SECONDS", 2.0))


def build_3d_serving_wait_time(config: type[Serving3DConfig]):
    """Builds the actual Locust wait_time callable for a locustfile's User
    class, based on that config's WAIT_TIME_MODE - keeps the mode switch in
    one place instead of duplicated per locustfile.
    """
    from locust import between, constant

    if config.WAIT_TIME_MODE == "random":
        return between(config.WAIT_TIME_MIN_SECONDS, config.WAIT_TIME_MAX_SECONDS)
    return constant(config.WAIT_TIME_SECONDS)


class Model3DServingConfig(Serving3DConfig):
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
    # its own endpoint on the web UI (/response_time_breakdown). Comma-separated via
    # env var, e.g. RESPONSE_TIME_RANGES=100,500 for this repo's own 0-100/100-500/500+
    # convention instead of the default below.
    RESPONSE_TIME_RANGES = [
        int(boundary) for boundary in os.environ.get("RESPONSE_TIME_RANGES", "200,500,1000,3000").split(",")
    ]

    # Where main.py saves the generated tile list (as CSV - see
    # tile_preparation/tile_output.py), and locustfile_3d_model.py reads it back
    # from - defaults next to that test suite's own files so both agree without
    # any setup, but overridable (env var, or main.py's --output flag) to
    # save/load somewhere else. A sibling tile_metadata.json lives alongside it
    # (same folder).
    TILE_URLS_FILE = os.environ.get(
        "TILE_URLS_FILE",
        os.path.join(_3D_SERVING_ROOT, "tile_urls", "tile_urls.csv"),
    )


class TerrainServingConfig(Serving3DConfig):
    # Which terrain layer to test - was hardcoded before, meaning this test could
    # only ever run against this one specific terrain regardless of environment.
    TERRAIN_ID = os.environ.get("TERRAIN_ID", "srtm100")

    # Bounds how many tiles get walked - the full terrain pyramid can be millions of
    # tiles at high zoom.
    MAX_LEVEL = int(os.environ.get("MAX_LEVEL", 8))

    # Confirmed by fetching several real tiles across multiple zoom levels - all
    # consistently returned this type (same as the 3D model tiles' confirmed type).
    EXPECTED_CONTENT_TYPES = {
        "application/octet-stream",
    }


config_obj = {
    "wmts": WmtsConfig,
    "pycsw": PycswConfig,
    "pro_active": ProActiveConfig,
    "_3d": Config3D,
    "default": Config,
    "elevation": ElevationConfig,
    "wfs": WfsConfig,
    "3d_serving_model": Model3DServingConfig,
    "3d_serving_terrain": TerrainServingConfig,
}
