# 3D Serving Load Test

Load-testing tool for MapColonies' tile service (3D models and terrain), built to help
size how many pods the service needs and how much load one pod can handle.

It works in two explicit steps:

1. **Generate** a list of real tile URLs by walking a model's actual tileset tree.
2. **Run** a Locust load test against that pre-generated list.

Keeping these separate means the tree-walk's own time never pollutes the load test's
timing, and you can inspect the generated tile list before trusting it.

## Requirements

- Python 3.10+ (the code uses `X | None` type hints)
- VPN access to the tile service, if testing against an internal/non-prod environment
- A MapColonies token with access to the service you're testing

## Setup

This folder has no `requirements.txt` of its own - it depends only on what the repo
already has (`locust`, `requests`). From the **repo root**:

```bash
pip install -r requirements.txt
```

Then, every command below assumes your working directory is **this folder**
(`tests/3D_serving/`):

```bash
cd tests/3D_serving
export MAPCOLONIES_TOKEN=<your token>
```

No `.env` file here, matching the rest of this repo - env vars are read straight from
whatever's already in the environment (`config.py` uses `os.environ.get(...)`
throughout, same as `common/config/config.py`), not loaded from a file. Export what you
need in your shell before running, or set it in your IDE's run configuration / CI job.

`MAPCOLONIES_TILES_HOST` is optional - leave it unset to use the default
(`tiles.mapcolonies.net`), or export it to point at a different environment (e.g. a
non-prod tile service) without touching any code.

## Running a test

### 1. Configure what to test

Edit `config.py` - everything tunable lives there, as class attributes on
`Model3DConfig` (and `TerrainConfig` for the terrain variant), each overridable by an
env var of the same name:

| Value | Env var | What it controls |
|---|---|---|
| `MODEL_NAME` / `MODEL_ID` / `ENTRY_PATH` | `MODEL_NAME` / `MODEL_ID` / `ENTRY_PATH` | Which 3D model to test (see "Finding a model's `entry_path`" below) |
| `MAX_TILES` | `MAX_TILES` | How many tiles to generate |
| `STRATEGY_MIX` | - (edit in code) | How the tile sample is split across the three sampling strategies (see below) |
| `WAIT_TIME_SECONDS` | `WAIT_TIME_SECONDS` | Fixed pause between one request finishing and the next starting, per simulated user |
| `EXPECTED_CONTENT_TYPE` | - (edit in code) | What a correct tile response's `Content-Type` should be |
| `RESPONSE_TIME_BUCKETS_MS` | - (edit in code) | Latency bucket boundaries for the `/response_time_breakdown` endpoint |
| `REQUEST_TIMEOUT_SECONDS` | `REQUEST_TIMEOUT_SECONDS` | Timeout for every HTTP request this tool makes |
| `MAX_LEVEL` (terrain only) | `MAX_LEVEL` | Bounds how deep the terrain pyramid gets walked |

### 2. Generate the tile list

```bash
python tile_preparation/prepare_tiles.py
```

This walks the configured model's tileset tree and writes the result to
`tile_urls/tile_urls.json` (gitignored - it's generated, and the tiles inside are
token-free by design, see "Secrets" below).

### 3. Run the load test

With the Locust web UI (open `http://localhost:8089` to watch live and start the run
yourself):

```bash
locust -f tests/locustfile_3d_model.py
```

Headless, for a scripted run:

```bash
locust -f tests/locustfile_3d_model.py --headless -u 10 -r 10 -t 5m
```

(`-u` = number of simulated users, `-r` = ramp-up rate per second, `-t` = run duration)

For the terrain/DEM service instead of a 3D model, use `tests/locustfile_terrain.py` the
same way (it generates its own tile list live at test start, via `MAX_LEVEL` - no
separate `prepare_tiles.py` step needed for terrain).

### Reading the results

- Locust's own web UI shows request stats, broken down by **model and layer**
  (`/efula/layer_6`, for example) - layer is how deep in the tileset tree that tile
  sits, so you can compare how cost varies by level of detail.
- `GET /response_time_breakdown` on the running Locust instance gives a JSON summary
  of what percentage of requests fell into each latency bucket.
- The end-of-run "Response time percentiles" table is narrowed down to just the
  median - both locustfiles set `locust.stats.PERCENTILES_TO_REPORT = [0.5]`, since
  Locust has no CLI flag for that specific table.

## Running in Docker

The repo's root `Dockerfile` pulls in this folder automatically, but at the moment it's
broken for an unrelated reason: `locustio/locust:latest` now ships Python 3.14, which
breaks the pinned `numpy` version in the root `requirements.txt`. `Dockerfile.verify`
(in this folder) is a drop-in copy of the root Dockerfile pinned to an older, working
base image tag - just for verifying this folder's own code in a container, without
touching the shared root Dockerfile.

Build it from the **repo root** (so it can see the root `requirements.txt`):

```bash
docker build -f tests/3D_serving/Dockerfile.verify -t automation-locust-framework:verify .
```

Run it headless:

```bash
docker run --rm -e MAPCOLONIES_TOKEN=<your token> -w /mnt/locust/tests/3D_serving \
    automation-locust-framework:verify -f tests/locustfile_3d_model.py --headless -u 10 -r 10 -t 5m
```

Or with the web UI - publish the port, and pass `--web-host 0.0.0.0` explicitly (without
it, Locust's web server can fail to start in some container network setups with
`OSError: [Errno 97] Address family not supported by protocol`):

```bash
docker run --rm -p 8089:8089 -e MAPCOLONIES_TOKEN=<your token> -w /mnt/locust/tests/3D_serving \
    automation-locust-framework:verify -f tests/locustfile_3d_model.py --web-host 0.0.0.0
```

Then open `http://localhost:8089`. Note there's no `locust` word in these commands -
the image's `ENTRYPOINT` is already `locust`, so adding it would be passed as an
(invalid) User class name.

## The three sampling strategies

A 3D model has no flat list of tiles - it's a tree, and reaching real tile files means
walking it. `tile_preparation/tile_sampling_strategies.py` implements three strategies
(combined by `tile_sampling_service.py`'s `generate_tiles()`) so the sample isn't
biased toward one traversal order:

- **breadth** - a few tiles from every branch at the current depth before dropping
  deeper. Spreads evenly across the model.
- **depth** - drills all the way down one branch before moving to the next.
  Simulates a user zooming into one area.
- **root_leaves** - only the coarsest and the most detailed tiles, skipping the
  middle. The two extremes of level of detail.

`Model3DConfig.STRATEGY_MIX` controls the split (weights don't need to sum to 1 -
they're normalized automatically). Requesting `max_tiles` tiles doesn't guarantee
exactly that many back: tiles reachable by more than one strategy are only returned
once, so the result can come in a little short when strategies overlap (common near
the root).

## Finding a model's `entry_path`

`ENTRY_PATH` is the relative path to a model's tileset JSON, and it is **not always**
`"tileset.json"` - it depends on the model's ingestion pipeline. Some models mirror
their original source folder structure under their `model_id` instead, with an entry
file named after the data source.

To find the real one for a new model: open it in the catalog's 3D viewer
(`catalog.mapcolonies.net/tools/simple-catalog-viewer?model_ids=<id>`), open the
browser's DevTools Network tab, and look for the first `.json` request - that's the
real entry path.

## Project layout

```
config.py                               Config / Model3DConfig / TerrainConfig + config_obj,
                                         following this repo's common/config/config.py shape
Dockerfile.verify                       Local-verification-only Dockerfile, see "Running in
                                         Docker" above
tile_preparation/
    model_tile_client.py                 Raw HTTP/URL plumbing for the 3D tiles (b3dm) API
    terrain_tile_client.py                Raw HTTP/URL plumbing for the terrain (DEM) API
    tile_sampling_strategies.py           The three tree-walk strategies - the real
                                          algorithmic complexity
    tile_sampling_service.py              generate_tiles(): splits a tile budget across
                                          the strategies above and combines the result
    prepare_tiles.py                      The tile-collection entry point
tests/
    locustfile_3d_model.py                The 3D model load test
    locustfile_terrain.py                 The terrain load test
tile_urls/                               Generated output (gitignored)
```

`tile_preparation/` is named for what it does - it finds and collects real,
already-existing tile URLs by walking the tileset tree; it doesn't generate any tile
content itself.

## Secrets

Your token lives only in the environment - never in a file this project writes. It's
never written to a saved tile list either: it's attached to each HTTP request as a
query parameter at the moment the request is made, not baked into any URL string that
gets persisted to disk.

## Known limitations

- **No automated tests.** Everything here has been verified by running it against the
  real service, not by a unit test suite.
- **The terrain path (`tests/locustfile_terrain.py` /
  `tile_preparation/terrain_tile_client.py`) is less battle-tested** than the 3D model
  path - it works, but it's been run far fewer times.
- **A recurring, unexplained transport error** ("connection broken: incomplete read")
  has shown up across multiple models and tile sizes during real runs. It looks
  infrastructure-level rather than tied to any one model, but the root cause hasn't
  been investigated yet. The load test catches and counts it as a normal failure
  rather than crashing, so it'll show up in Locust's stats if it happens again.
