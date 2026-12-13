# 3D Serving Load Test

Load-testing tool for MapColonies' tile service (3D models and terrain), used to size
how many pods the service needs and how much load one pod can handle.

It works in two steps: first **generate** a list of real tile URLs by walking a
model's tileset tree, then **run** a Locust load test against that list. Keeping these
separate means the tree-walk's own time never pollutes the load test's timing, and you
can inspect the generated tile list before trusting it.

## Setup

```bash
pip install -r requirements.txt        # from the repo root
cd tests/3D_serving
export MAPCOLONIES_TOKEN=<your token>  # a MapColonies token with access to the service
```

VPN access is needed too if you're testing against an internal/non-prod environment.

## Testing a new model

1. Open the model in the catalog's 3D viewer:
   `catalog.mapcolonies.net/tools/simple-catalog-viewer?model_ids=<id>`.
2. Open the browser's DevTools → Network tab, reload the page, and find the **first
   `.json` request** - that path is the model's `entry_path` (it's not always
   `tileset.json`, so always check rather than assume).
3. Point the config at the model:
   ```bash
   export MODEL_ID=<the model's id>
   export ENTRY_PATH=<the entry path from step 2>
   ```
4. Generate its tile list:
   ```bash
   python tile_preparation/main.py
   ```
   This writes `tile_urls/tile_urls.json`. Worth a quick look to confirm it's not empty
   before trusting it. To save it somewhere else instead, pass `--output
   /path/to/tiles.json` - then point the load test at that same file with
   `TILE_URLS_FILE=/path/to/tiles.json` when you run it (see below).
5. Run the load test (see below).

Everything else tunable (how many tiles, wait time between requests, timeouts, etc.)
lives in `config.py` - open it and adjust as needed, either by editing the defaults or
exporting an env var of the same name.

## Running the load test

With the web UI (open `http://localhost:8089` to watch live and start the run
yourself):

```bash
locust -f tests/locustfile_3d_model.py
```

Headless, for a scripted run:

```bash
locust -f tests/locustfile_3d_model.py --headless -u 10 -r 10 -t 5m
```

(`-u` = number of simulated users, `-r` = ramp-up rate per second, `-t` = run duration)

For the terrain/DEM service instead, use `tests/locustfile_terrain.py` the same way -
it builds its own tile list live at test start (via `MAX_LEVEL` in `config.py`), so
there's no `main.py` step for terrain.

### Reading the results

- The web UI shows request stats broken down by **model and layer** (e.g.
  `/efula/layer_6`) - layer is how deep in the tileset tree that tile sits, so you can
  compare cost by level of detail.
- `GET /response_time_breakdown` on the running Locust instance gives a JSON summary of
  what percentage of requests fell into each latency bucket.
- The end-of-run "Response time percentiles" table only shows the median, to keep it
  readable.

## Running in Docker

The repo's root `Dockerfile` builds this folder in too. Build it from the **repo
root**:

```bash
docker build -t automation-locust-framework .
```

Run it headless, pointed at this folder:

```bash
docker run --rm -e MAPCOLONIES_TOKEN=<your token> -w /mnt/locust/tests/3D_serving \
    automation-locust-framework -f tests/locustfile_3d_model.py --headless -u 10 -r 10 -t 5m
```

Or with the web UI:

```bash
docker run --rm -p 8089:8089 -e MAPCOLONIES_TOKEN=<your token> -w /mnt/locust/tests/3D_serving \
    automation-locust-framework -f tests/locustfile_3d_model.py --web-host 0.0.0.0
```

Then open `http://localhost:8089`. (`--web-host 0.0.0.0` is needed because some
container network setups otherwise fail to start Locust's web server.)

## The three sampling strategies

A 3D model is a tree, not a flat list of tiles, so sampling it means walking it three
different ways and combining the results:

- **breadth** - a few tiles from every branch before dropping deeper. Spreads evenly
  across the model.
- **depth** - drills all the way down one branch before moving to the next. Simulates
  a user zooming into one area.
- **root_leaves** - only the coarsest and the most detailed tiles, skipping the middle.

`Model3DConfig.STRATEGY_MIX` in `config.py` controls the split between them.

## Implicit tiling

A model's tree is usually explicit (every tile lists its own children directly in
`tileset.json`), but some branches use OGC 3D Tiles 1.1 "implicit tiling" instead - a
tile describes a whole quadtree/octree subdivision scheme, and which tiles actually
exist is encoded as compact bitstreams in separate `.subtree` files rather than listed
out. A single model can mix both: on a real model we tested, `terrain`/`buildings` were
explicit while `roof_furniture`/`trees` were implicit.

`main.py` handles this automatically - no extra steps needed. While walking the tree,
if it hits a tile using real implicit tiling, it fetches and decodes the relevant
`.subtree` files instead of treating that tile's templated content URL
(`content/{level}/{x}/{y}.b3dm`, placeholders and all) as a literal tile.

Two extra, standalone scripts exist for testing just one known-implicit branch in
isolation, without touching the normal pipeline above:

```bash
python tile_preparation/main_implicit.py          # you already know ENTRY_PATH is implicit
python tile_preparation/detect_and_run.py         # checks ENTRY_PATH first, then runs
                                                   # main.py or main_implicit.py accordingly
```

Both only check the *one* tile `ENTRY_PATH` points to, not every branch underneath it -
`main.py` is what actually handles a model with mixed branches in one run.

## Project layout

```
config.py                               All settings - models, tile counts, timeouts, etc.
tile_preparation/
    model_tile_client.py                 Raw HTTP/URL plumbing for the 3D tiles (b3dm) API
    terrain_tile_client.py               Raw HTTP/URL plumbing for the terrain (DEM) API
    implicit_tiling_client.py            Parses .subtree files for implicit-tiling branches
    tile_sampling_strategies.py          The three tree-walk strategies
    tile_sampling_service.py             Splits a tile budget across the strategies above
    main.py                               The tile-collection entry point - run this to generate tiles
    main_implicit.py                     Standalone: generate tiles for one known-implicit entry
    detect_and_run.py                    Standalone: checks one entry, then runs main.py or
                                          main_implicit.py accordingly
tests/
    locustfile_3d_model.py               The 3D model load test
    locustfile_terrain.py                The terrain load test
tile_urls/                               Generated output (gitignored)
```

## Known limitations

- **No automated tests** - everything here has been verified by running it against the
  real service, not by a unit test suite.
- **The terrain path is less battle-tested** than the 3D model path - it works, but
  it's been run far fewer times.
- **A recurring, unexplained transport error** ("connection broken: incomplete read")
  shows up across multiple models during real runs. It looks infrastructure-level
  rather than tied to any one model; Locust's own `HttpSession` already catches
  transport-level errors like this and turns them into a `status_code=0` response
  rather than crashing the task, so our existing status-code check records it as a
  normal failure with no custom handling needed (same as every other locustfile in
  this repo).
