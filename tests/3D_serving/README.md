# 3D Serving Load Test

Load-testing tool for MapColonies' tile service (3D models and terrain), used to size
how many pods the service needs and how much load one pod can handle.

## How it works

A 3D model isn't a flat list of files you can just hit with requests - it's a tree
(`tileset.json`, with nested tiles and children), so before we can load-test it, we
first have to discover which tile URLs actually exist. That's why this tool works in
two separate phases:

1. **Generate** - walk the model's tree once, collect a sample of real tile URLs, and
   save them to a file.
2. **Run** - point Locust at that already-generated file and fire real traffic at it.

Keeping these separate means the (potentially slow) tree-walk never pollutes the load
test's own timing, and lets you inspect the generated tile list before trusting it.

**How the tree is sampled:** since a tree can be huge, we don't walk every tile - we
combine three different sampling approaches, each giving a different kind of coverage:
**breadth** (a few tiles from every branch, spreads evenly across the model),
**depth** (drills all the way down one branch, simulating a user zooming into one
area), and **root_leaves** (only the coarsest and the most detailed tiles, skipping the
middle). The mix between them is tunable in `Model3DServingConfig` (see below for
where that actually lives).

**Mixed tiling schemes:** most of a model's tree lists its tiles explicitly (every tile
names its own children), but some branches instead use OGC 3D Tiles 1.1 "implicit
tiling" - a whole subdivision scheme described in separate `.subtree` files rather than
listed out tile by tile. A single model can genuinely mix both (confirmed on a real
model, where `terrain`/`buildings` were explicit and `roof_furniture`/`trees` were
implicit). The generation step handles this automatically - whichever kind of branch it
runs into, it resolves real tile URLs either way, with no extra steps needed from you.

## What you actually need to do to run it

1. **Install the repo's dependencies** (from the repo root) and set your working
   directory to this folder, `tests/3D_serving/`.
2. **Get a MapColonies token** with access to the service you're testing, and make it
   available as the `MAPCOLONIES_TOKEN` environment variable. VPN access is also needed
   if you're testing against an internal/non-prod environment.
3. **Point the tool at the model you want to test** - every model needs a `MODEL_ID`
   (the catalog record's id) and an `ENTRY_PATH` (the relative path to that model's
   tileset JSON - not always `tileset.json`, so check rather than assume: open the
   model in the catalog's 3D viewer, DevTools → Network tab, and the first `.json`
   request is it). Set these as env vars, or edit the defaults directly on
   `Model3DServingConfig` (see "Where the settings live" below).
4. **Generate the tile list**: run `tile_preparation/main.py`. This walks the model's
   tree (handling both tiling schemes automatically, as above) and writes the result to
   `tile_urls/tile_urls.csv` (plus a small sibling `tile_metadata.json`) - worth a quick
   look to confirm it's not empty before trusting it. The tile list is CSV rather than
   JSON specifically so it can be streamed row by row instead of loaded into memory all
   at once, which matters once a real run's tile count gets into the thousands.
   Everything else tunable about this step (how many tiles, which sampling mix,
   timeouts) also lives on `Model3DServingConfig`.
5. **Run the load test**: point Locust at `tests/locustfile_3d_model.py` (or
   `tests/locustfile_terrain.py` for the terrain/DEM service instead - that one builds
   its own tile list live at test start, so there's no separate generation step for
   it). You can either open Locust's web UI to watch live and start the run yourself,
   or run it headless for a scripted pass with a fixed number of simulated users,
   ramp-up rate, and duration.

### Reading the results

- Locust's own stats are broken down by **model and layer** (e.g. `/efula/layer_6`) -
  layer is how deep in the tileset tree that tile sits, so you can compare cost by
  level of detail.
- `GET /response_time_breakdown` on the running Locust instance gives a JSON summary of
  what percentage of requests fell into each latency bucket.
- The end-of-run "Response time percentiles" table only shows the median, to keep it
  readable.

## Testing one known-implicit branch in isolation

If you already know a specific `entry_path` uses implicit tiling and just want to
generate tiles for that one branch alone (without walking the rest of the model), two
standalone scripts exist for that, independent of the normal pipeline above:
`tile_preparation/main_implicit.py` (you already know it's implicit) and
`tile_preparation/detect_and_run.py` (checks first, then runs whichever generator
actually matches). Both only look at the *one* tile `ENTRY_PATH` points to, not every
branch underneath it - `main.py` is what handles a whole model with mixed branches in
one run.

## Running in Docker

The repo's root `Dockerfile` builds this folder in too, so the same two steps above
(generate, then run) work the same way inside a container - build the image from the
repo root, then run it with your working directory set to this folder inside the
container, same flags as running locally. The one container-specific thing to know: if
using the web UI, Locust needs to be told explicitly to bind to `0.0.0.0` (some
container network setups otherwise fail to start its web server), and the container's
port needs to be published to reach it from your browser.

## Where the settings live

All settings (models, tile counts, timeouts, wait time, etc.) live in the repo's shared
`common/config/config.py`, in `Model3DServingConfig` and `TerrainServingConfig` - not in
a `config.py` inside this folder. They're deliberately **not** subclasses of that file's
own `Config` class: its `TOKEN` reads a different env var (`SECRET_VALUE_API`) than the
`MAPCOLONIES_TOKEN` this whole test suite uses, and inheriting it would either silently
break that convention or need overriding right back - see the comment above those
classes in that file for the full reasoning.

## Project layout

```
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
    tile_output.py                       Shared writer: tiles as CSV + a sibling tile_metadata.json
utils/
    csv_reader.py                        Streams the tile CSV row by row (vendored, matches the
                                          rest of this repo's own CSVReader convention)
    response_time_tracking.py            Latency-range tracking + the /response_time_breakdown endpoint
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
