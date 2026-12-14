"""Low-level client for MapColonies' 3D Tiles (b3dm) API - the raw HTTP and
URL-resolution plumbing only. Deciding *which* tiles to fetch (sampling
strategy, tree traversal) lives one layer up, in tile_sampling_strategies.py
and tile_sampling_service.py.

Base API, confirmed by watching the catalog's own 3D viewer
(catalog.mapcolonies.net/tools/simple-catalog-viewer?model_ids=<id>) talk to
the tile server:

    https://tiles.mapcolonies.net/api/3d/v1/b3dm/<model_id>/<entry_path>

`model_id` is the catalog record's id (shown as the record's identifier in
the catalog UI's details panel) - not the human-readable name shown in the
catalog list.

`entry_path` is the relative path to that model's tileset JSON. It is NOT
always "tileset.json" - it depends on the model's ingestion pipeline. Some
models (e.g. ones processed through a "draco_repaired" pipeline) mirror
their original source folder structure under model_id instead, with an
entry file named after the data source (e.g.
"<...>/DataSource_<name>.json"). When "tileset.json" 404s, find the real
entry path by opening the model in the catalog and checking the browser's
Network tab for the first .json request - then pass it as entry_path.
"""

import os
import sys
from urllib.parse import urljoin

import requests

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
from common.config.config import Serving3DConfig as Config

BASE_URL = f"https://{Config.TILES_HOST}/api/3d/v1/b3dm"


def directory_of(tileset_url: str) -> str:
    without_query = tileset_url.split("?", 1)[0]
    return without_query.rsplit("/", 1)[0] + "/"


def tile_url(directory: str, uri: str) -> str:
    """Resolve uri (often "./B3DM/x.b3dm") against directory via proper
    relative-URL resolution rather than string concatenation.

    requests/urllib3 silently normalizes a "./" segment away before sending
    a request, so naive concatenation looked fine when tested with requests
    or curl - but a client that sends the path exactly as written (Postman,
    a browser address bar paste) gets a 404, because the server does a
    literal lookup and there's no object whose key contains "./".

    Deliberately token-free: the token is only ever attached at the moment
    of an actual HTTP request (as a `params` dict, never baked into a URL
    string), so it never ends up persisted in a saved tile list.
    """
    return urljoin(directory, uri)


def fetch_tileset_json(url: str, token: str, session: requests.Session, cache: dict) -> dict | None:
    """Fetch and parse a tileset JSON, memoized in cache so the same nested
    tileset reached by two different sampling strategies is only fetched
    once.
    """
    if url in cache:
        return cache[url]
    response = session.get(url, params={"token": token}, timeout=Config.REQUEST_TIMEOUT_SECONDS)
    try:
        tileset = response.json() if response.ok else None
    except requests.exceptions.JSONDecodeError:
        tileset = None
    cache[url] = tileset
    return tileset
