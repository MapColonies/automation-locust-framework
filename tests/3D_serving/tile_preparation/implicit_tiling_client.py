"""Client for OGC 3D Tiles 1.1 "implicit tiling" - a quadtree/octree
compression scheme where a tile's real children aren't listed explicitly in
tileset.json. Instead, a tile with an "implicitTiling" object (and a
templated content URI like "content/{level}/{x}/{y}.b3dm", placeholders and
all) describes an entire subdivision scheme, and the actual available
tiles/content/deeper-subtrees are encoded as compact bitstreams inside
separate ".subtree" files.

Without this, _expand_node (tile_sampling_strategies.py) would treat that
templated content URI as a real, fetchable tile URL - saving the literal,
unresolved "{level}/{x}/{y}" string into the generated tile list, which 404s on every
request instead of failing loudly at generation time.

Spec: https://github.com/CesiumGS/3d-tiles/tree/main/specification/ImplicitTiling

Known limitations (not yet needed by any MapColonies model we've tested
against, so left out to keep this file's scope honest rather than guessed):
- Only the binary ".subtree" container format is supported (the common case
  produced by standard 3D Tiles tooling). A subtree published as plain JSON
  with an externally-referenced .bin buffer file is not handled.
- Multiple contents per tile (the 3DTILES_multiple_contents extension) is
  not handled - only a single contentAvailability is read.
"""

import json
import os
import struct
import sys
from collections import deque
from itertools import product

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

_SUBTREE_MAGIC = b"subt"
# magic (4s), version (uint32), jsonByteLength (uint64), binaryByteLength (uint64)
_HEADER_FORMAT = "<4sIQQ"
_HEADER_SIZE = struct.calcsize(_HEADER_FORMAT)

_SUBDIVISION_SCHEMES = {
    "QUADTREE": 2,  # tile coordinates: (x, y)
    "OCTREE": 3,  # tile coordinates: (x, y, z)
}


def _parse_subtree_binary(data: bytes) -> tuple[dict, bytes]:
    """Parse the binary .subtree container: a 24-byte header, then a JSON
    chunk (the declared length already accounts for any padding), then a
    binary buffer chunk holding the actual availability bitstreams.
    """
    if len(data) < _HEADER_SIZE:
        raise ValueError("subtree file too short to contain a valid header")

    magic, version, json_length, binary_length = struct.unpack(_HEADER_FORMAT, data[:_HEADER_SIZE])
    if magic != _SUBTREE_MAGIC:
        raise ValueError(f"not a binary subtree file (expected magic {_SUBTREE_MAGIC!r}, got {magic!r})")
    if version != 1:
        raise ValueError(f"unsupported subtree version: {version}")

    json_start = _HEADER_SIZE
    json_end = json_start + json_length
    binary_start = json_end
    binary_end = binary_start + binary_length

    subtree_json = json.loads(data[json_start:json_end].decode("utf-8"))
    buffer_bytes = data[binary_start:binary_end]
    return subtree_json, buffer_bytes


def _get_bit(buffer_bytes: bytes, bit_index: int) -> bool:
    byte_index, bit_offset = divmod(bit_index, 8)
    return bool(buffer_bytes[byte_index] & (1 << bit_offset))


def _is_available(availability: dict, local_index: int, subtree_json: dict, buffer_bytes: bytes) -> bool:
    """availability is one of tileAvailability / contentAvailability /
    childSubtreeAvailability from a parsed subtree file.
    """
    if "constant" in availability:
        return bool(availability["constant"])

    # "bitstream" is the current spec name; "bufferView" is an older alias
    # for the same thing - accept either.
    buffer_view_index = availability.get("bitstream", availability.get("bufferView"))
    buffer_view = subtree_json["bufferViews"][buffer_view_index]
    byte_offset = buffer_view["byteOffset"]
    return _get_bit(buffer_bytes, byte_offset * 8 + local_index)


def _morton_index(coords: tuple[int, ...]) -> int:
    """Interleave the bits of a tile's (x, y) or (x, y, z) coordinates into a
    single Morton (Z-order) index - how 3D Tiles numbers sibling tiles
    within one level of an implicit quadtree/octree. The least significant
    bit belongs to x, per spec.

    Written as a plain bit-by-bit loop (not a bit-twiddling one-liner) so
    it's easy to verify by hand - there's no real implicit-tiled model to
    test this against yet, so obvious correctness matters more than speed.
    """
    dims = len(coords)
    max_value = max(coords) if coords else 0
    bit_count = max_value.bit_length() or 1
    index = 0
    for bit in range(bit_count):
        for dim, value in enumerate(coords):
            if value & (1 << bit):
                index |= 1 << (bit * dims + dim)
    return index


def _level_offset(level: int, base: int) -> int:
    """How many nodes exist in all levels above `level` within one subtree
    (level 0..level-1) - i.e. where level `level`'s own nodes start, in the
    flat per-subtree bit numbering. base is 4 for quadtree, 8 for octree.
    """
    return (base**level - 1) // (base - 1)


def _local_availability_index(level: int, coords: tuple[int, ...], base: int) -> int:
    return _level_offset(level, base) + _morton_index(coords)


def fetch_subtree_bytes(url: str, token: str, session: requests.Session, cache: dict) -> bytes | None:
    """Fetch a .subtree file's raw bytes, memoized so the same subtree
    reached twice (e.g. by more than one sampling strategy) is only
    downloaded once. Returns None on a failed/invalid fetch rather than
    raising, matching fetch_tileset_json's behavior elsewhere in this
    project.
    """
    if url in cache:
        return cache[url]
    try:
        response = session.get(url, params={"token": token}, timeout=Config.REQUEST_TIMEOUT_SECONDS)
        content = response.content if response.ok else None
    except requests.exceptions.RequestException:
        content = None
    cache[url] = content
    return content


def collect_implicit_tiles(
    node: dict,
    directory: str,
    token: str,
    session: requests.Session,
    cache: dict,
    max_depth: int | None = None,
) -> list[tuple[str, int]]:
    """Walk an implicit tiling tile's real tiles/content, returning
    (tile_url, level) pairs - the same shape _walk_breadth_first() etc.
    return in tile_sampling_strategies.py, so this can slot into the same
    sampling pipeline once wired in there.

    `node` is the tile dict that has both "content" (with a templated uri)
    and "implicitTiling" - the same node _expand_node() would otherwise
    mishandle. `directory` is the base directory the content/subtree URI
    templates are resolved against (same convention as tile_url()
    elsewhere).
    """
    implicit_tiling = node["implicitTiling"]
    scheme = implicit_tiling["subdivisionScheme"]
    if scheme not in _SUBDIVISION_SCHEMES:
        raise ValueError(f"unsupported subdivisionScheme: {scheme!r}")
    dims = _SUBDIVISION_SCHEMES[scheme]
    base = 2**dims

    subtree_levels = implicit_tiling["subtreeLevels"]
    available_levels = implicit_tiling.get("availableLevels")
    depth_limit = min(filter(None, [available_levels, max_depth])) if (available_levels or max_depth) else None

    content_template = node["content"]["uri"]
    subtree_template = implicit_tiling["subtrees"]["uri"]

    tiles: list[tuple[str, int]] = []
    # Queue of subtree roots still to fetch and walk: absolute (level, coords).
    subtree_queue: deque[tuple[int, tuple[int, ...]]] = deque([(0, (0,) * dims)])

    while subtree_queue:
        root_level, root_coords = subtree_queue.popleft()
        if depth_limit is not None and root_level >= depth_limit:
            continue

        subtree_uri = _format_template(subtree_template, root_level, root_coords)
        subtree_url = _resolve(directory, subtree_uri)
        raw = fetch_subtree_bytes(subtree_url, token, session, cache)
        if raw is None:
            continue
        try:
            subtree_json, buffer_bytes = _parse_subtree_binary(raw)
        except ValueError:
            continue

        tile_availability = subtree_json["tileAvailability"]
        # contentAvailability is defined as an array even for a single content
        # (confirmed against a real subtree file) - multiple contents per tile
        # (the 3DTILES_multiple_contents extension) isn't handled, only the
        # first entry is read.
        content_availability_list = subtree_json.get("contentAvailability")
        content_availability = content_availability_list[0] if content_availability_list else None
        child_subtree_availability = subtree_json.get("childSubtreeAvailability")

        # BFS within this one subtree, local coordinates (0,0[,0]) = this
        # subtree's own root. Stops exploring a branch the moment a tile is
        # unavailable, per spec guarantee that unavailable implies every
        # descendant is unavailable too.
        local_queue: deque[tuple[int, tuple[int, ...]]] = deque([(0, (0,) * dims)])
        while local_queue:
            local_level, local_coords = local_queue.popleft()

            if local_level == subtree_levels:
                # Boundary level: not a tile in this subtree - this position
                # is only ever checked against childSubtreeAvailability, to
                # see if a deeper subtree is rooted here.
                if child_subtree_availability is None:
                    continue
                index = _local_availability_index(local_level, local_coords, base)
                if _is_available(child_subtree_availability, index, subtree_json, buffer_bytes):
                    absolute_level = root_level + local_level
                    absolute_coords = tuple(
                        root_coord * (2**local_level) + local_coord
                        for root_coord, local_coord in zip(root_coords, local_coords)
                    )
                    subtree_queue.append((absolute_level, absolute_coords))
                continue

            index = _local_availability_index(local_level, local_coords, base)
            if not _is_available(tile_availability, index, subtree_json, buffer_bytes):
                continue  # this branch doesn't exist - don't descend further

            absolute_level = root_level + local_level
            absolute_coords = tuple(
                root_coord * (2**local_level) + local_coord for root_coord, local_coord in zip(root_coords, local_coords)
            )

            if content_availability is not None and _is_available(
                content_availability, index, subtree_json, buffer_bytes
            ):
                tile_uri = _format_template(content_template, absolute_level, absolute_coords)
                tiles.append((_resolve(directory, tile_uri), absolute_level))

            if depth_limit is None or absolute_level + 1 < depth_limit:
                for offset in product((0, 1), repeat=dims):
                    child_coords = tuple(c * 2 + o for c, o in zip(local_coords, offset))
                    local_queue.append((local_level + 1, child_coords))

    return tiles


def _format_template(template: str, level: int, coords: tuple[int, ...]) -> str:
    kwargs = {"level": level, "x": coords[0], "y": coords[1]}
    if len(coords) > 2:
        kwargs["z"] = coords[2]
    return template.format(**kwargs)


def _resolve(directory: str, uri: str) -> str:
    from tile_preparation.model_tile_client import tile_url

    return tile_url(directory, uri)


if __name__ == "__main__":
    # Self-test with a hand-built binary subtree (no real implicit-tiled
    # MapColonies model to test against yet): a 2-level quadtree subtree
    # (levels 0 and 1 are real tile levels; level 2 is the child-subtree
    # boundary). Root tile available with content, exactly one of its 4
    # children (local (0,0)) available with content, no deeper subtrees.
    tile_availability_bits = 0b1  # bit 0: root (level 0), available
    tile_availability_bits |= 0b1 << 1  # bit 1: child (0,0) at level 1, available
    content_availability_bits = tile_availability_bits  # every available tile also has content

    def _bits_to_byte(bits: int) -> bytes:
        return bits.to_bytes(1, "little")

    buffer_bytes = _bits_to_byte(tile_availability_bits) + _bits_to_byte(content_availability_bits)
    subtree_json = {
        "tileAvailability": {"bitstream": 0},
        "contentAvailability": [{"bitstream": 1}],
        "childSubtreeAvailability": {"constant": 0},  # no deeper subtrees
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 1},
            {"buffer": 0, "byteOffset": 1, "byteLength": 1},
        ],
    }
    json_bytes = json.dumps(subtree_json).encode("utf-8")
    header = struct.pack(_HEADER_FORMAT, _SUBTREE_MAGIC, 1, len(json_bytes), len(buffer_bytes))
    fake_subtree_file = header + json_bytes + buffer_bytes

    parsed_json, parsed_buffer = _parse_subtree_binary(fake_subtree_file)
    assert parsed_json == subtree_json
    assert parsed_buffer == buffer_bytes
    print("binary subtree parsing: OK")

    cache = {"https://example.test/subtrees/0.0.0.subtree": fake_subtree_file}
    node = {
        "content": {"uri": "content/{level}/{x}/{y}.b3dm"},
        "implicitTiling": {
            "subdivisionScheme": "QUADTREE",
            "subtreeLevels": 2,
            "subtrees": {"uri": "subtrees/{level}.{x}.{y}.subtree"},
        },
    }

    class _FakeSession:
        def get(self, url, params=None, timeout=None):
            class _R:
                ok = True
                content = fake_subtree_file

            return _R()

    tiles = collect_implicit_tiles(node, "https://example.test/", "fake-token", _FakeSession(), {})
    print("tiles found:", tiles)
    assert tiles == [
        ("https://example.test/content/0/0/0.b3dm", 0),
        ("https://example.test/content/1/0/0.b3dm", 1),
    ], tiles
    print("implicit tile walk (single subtree): OK")

    # Second test: a 1-level root subtree whose only tile (level 0) has no
    # content of its own, but DOES have a child subtree rooted at absolute
    # (level=1, x=0, y=1) - checks that absolute coordinates are computed
    # correctly once we cross into a second subtree file.
    root_tile_avail = _bits_to_byte(0b1)  # just the root, available
    root_content_avail = _bits_to_byte(0b0)  # no content anywhere in this subtree
    # childSubtreeAvailability is checked at local level 1 (== subtreeLevels):
    # 4 candidate positions (0,0),(1,0),(0,1),(1,1) -> bit index 1,2,3,4.
    # Mark (0,1) (bit index 1 + morton(0,1)=2 -> bit 3) as having a child subtree.
    root_child_subtree_avail = _bits_to_byte(0b1 << 3)
    root_subtree_json = {
        "tileAvailability": {"bitstream": 0},
        "contentAvailability": [{"bitstream": 1}],
        "childSubtreeAvailability": {"bitstream": 2},
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 1},
            {"buffer": 0, "byteOffset": 1, "byteLength": 1},
            {"buffer": 0, "byteOffset": 2, "byteLength": 1},
        ],
    }
    root_buffer_bytes = root_tile_avail + root_content_avail + root_child_subtree_avail
    root_json_bytes = json.dumps(root_subtree_json).encode("utf-8")
    root_header = struct.pack(_HEADER_FORMAT, _SUBTREE_MAGIC, 1, len(root_json_bytes), len(root_buffer_bytes))
    root_subtree_file = root_header + root_json_bytes + root_buffer_bytes

    # The deeper subtree, rooted at absolute (level=1, x=0, y=1): its own
    # root tile (local (0,0), i.e. absolute (1,0,1)) is available with content.
    deep_tile_avail = _bits_to_byte(0b1)
    deep_content_avail = _bits_to_byte(0b1)
    deep_subtree_json = {
        "tileAvailability": {"bitstream": 0},
        "contentAvailability": [{"bitstream": 1}],
        "childSubtreeAvailability": {"constant": 0},
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 1},
            {"buffer": 0, "byteOffset": 1, "byteLength": 1},
        ],
    }
    deep_buffer_bytes = deep_tile_avail + deep_content_avail
    deep_json_bytes = json.dumps(deep_subtree_json).encode("utf-8")
    deep_header = struct.pack(_HEADER_FORMAT, _SUBTREE_MAGIC, 1, len(deep_json_bytes), len(deep_buffer_bytes))
    deep_subtree_file = deep_header + deep_json_bytes + deep_buffer_bytes

    node_two_subtrees = {
        "content": {"uri": "content/{level}/{x}/{y}.b3dm"},
        "implicitTiling": {
            "subdivisionScheme": "QUADTREE",
            "subtreeLevels": 1,
            "subtrees": {"uri": "subtrees/{level}.{x}.{y}.subtree"},
        },
    }

    class _FakeSessionTwoSubtrees:
        def get(self, url, params=None, timeout=None):
            class _R:
                ok = True
                content = root_subtree_file if url.endswith("subtrees/0.0.0.subtree") else deep_subtree_file

            return _R()

    tiles2 = collect_implicit_tiles(
        node_two_subtrees, "https://example.test/", "fake-token", _FakeSessionTwoSubtrees(), {}
    )
    print("tiles found (crossing into a second subtree):", tiles2)
    assert tiles2 == [("https://example.test/content/1/0/1.b3dm", 1)], tiles2
    print("implicit tile walk (crossing subtree boundary): OK")
