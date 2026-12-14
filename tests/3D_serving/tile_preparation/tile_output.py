"""Shared writer for a generated tile list, used by both main.py and
main_implicit.py so their output stays in the same format regardless of
which one actually ran.

Writes two files instead of one big JSON blob:
- the tiles themselves, as a flat CSV (url,layer) - read back via Locust's
  own CSVReader pattern (see utils/csv_reader.py), which streams through
  the file row by row instead of loading it all into memory at once. Matters
  once a real tile list grows into the thousands of rows, not at the small
  scale we've tested with so far.
- a small sibling tile_metadata.json next to it, for the handful of
  non-tabular values (model_name, model_id, entry_path, ...) that don't fit
  a flat CSV row.
"""

import csv
import json
import os

METADATA_FILENAME = "tile_metadata.json"


def write_tile_output(output_path: str, tiles: list[dict], **metadata) -> str:
    """Writes `tiles` (each a {"url": ..., "layer": ...} dict) to
    `output_path` as CSV, and `metadata` as JSON alongside it. Returns the
    metadata file's path.
    """
    output_dir = os.path.dirname(output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["url", "layer"])
        writer.writeheader()
        writer.writerows(tiles)

    metadata_path = os.path.join(output_dir, METADATA_FILENAME) if output_dir else METADATA_FILENAME
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)

    return metadata_path
