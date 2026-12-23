#!/usr/bin/env python3
"""Offline tests: stdlib schematic PNG renderer + observe_schematic (#736).

Fixture-driven (no Factorio, no RCON): deterministic PNG bytes on a fixed
observe_map payload, PNG structure (signature / IHDR / CRC / zlib), distinct
pixel colors per layer (fog / water / ore / entity / agent / red+green port /
pile / charted dimming), and the MCP tools/call image+text content-block
shape with fail-closed error paths.
"""

from __future__ import annotations

import base64
import json
import struct
import unittest
import zlib
from unittest import mock

import mcp_announce
import mcp_schematic
import mcp_test_support
from mcp_test_support import load_server


def _fixture_payload() -> dict:
    """Deterministic 5x5 observe_map-style payload (#734 schema)."""
    return {
        "ok": True,
        "center": {"x": 0, "y": 0},
        "radius": 2,
        "bounds": {"x_min": -2, "x_max": 2, "y_min": -2, "y_max": 2},
        "charted_tiles": 22,
        "uncharted_tiles": 3,
        "tile_counts": {"dry-dirt": 18, "water": 1},
        "grid": [
            "    -2 -1  0  1  2",
            " -2| ?? ?? ~~ .. F1",
            " -1| ?? Fe M1 M2 ..",
            "  0| .. Fe C1 oo ..",
            "  1| ** .. B> I> ..",
            "  2| .. @@ .. TT ..",
        ],
        "legend": [
            {
                "id": "M1",
                "name": "burner-mining-drill",
                "position": {"x": 0, "y": -1},
                "unit_number": 11,
                "direction": "south",
                "drop_position": {"x": 0, "y": 0},
                "drop_target": {"name": "wooden-chest", "unit_number": 22},
            },
            {
                "id": "M2",
                "name": "burner-mining-drill",
                "position": {"x": 1, "y": -1},
                "unit_number": 12,
                "direction": "south",
                "drop_position": {"x": 1, "y": 0},
                "drop_target": "ground",
            },
            {
                "id": "C1",
                "name": "wooden-chest",
                "position": {"x": 0, "y": 0},
                "unit_number": 22,
            },
            {
                "id": "F1",
                "name": "stone-furnace",
                "position": {"x": 2, "y": -2},
                "unit_number": 33,
                "visibility": "charted",
            },
        ],
        "legend_truncated": False,
        "symbol_key": "..=walk ~~=water",
        "agent_tile": {"x": -1, "y": 2},
        "tick": 123,
    }


def _decode_png(png: bytes) -> tuple[int, int, list[tuple[int, int, int]]]:
    """Parse chunks (CRC-checked), decompress IDAT, unfilter (filter 0 only).

    Returns (width, height, flat RGB pixel list, row-major).
    """
    assert png[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature"
    pos = 8
    ihdr = None
    idat = b""
    while pos < len(png):
        (length,) = struct.unpack(">I", png[pos:pos + 4])
        tag = png[pos + 4:pos + 8]
        data = png[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", png[pos + 8 + length:pos + 12 + length])
        assert crc == zlib.crc32(tag + data) & 0xFFFFFFFF, f"bad CRC {tag}"
        if tag == b"IHDR":
            ihdr = data
        elif tag == b"IDAT":
            idat += data
        pos += 12 + length
    assert ihdr is not None, "missing IHDR"
    width, height, depth, color_type, comp, filt, interlace = struct.unpack(
        ">IIBBBBB", ihdr
    )
    assert (depth, color_type, comp, filt, interlace) == (8, 2, 0, 0, 0)
    raw = zlib.decompress(idat)
    stride = width * 3
    assert len(raw) == height * (1 + stride), "scanline size mismatch"
    pixels: list[tuple[int, int, int]] = []
    for y in range(height):
        row_off = y * (1 + stride)
        assert raw[row_off] == 0, "only filter 0 is produced"
        for x in range(width):
            off = row_off + 1 + x * 3
            pixels.append((raw[off], raw[off + 1], raw[off + 2]))
    return width, height, pixels


def _grid_png(radius: int = 2) -> dict:
    """Payload with an all-walkable radius-sized grid (canvas-size tests)."""
    x_min, x_max = -radius, radius
    rows = [" " * 4 + " ".join(f"{x:2d}" for x in range(x_min, x_max + 1))]
    for y in range(x_min, x_max + 1):
        rows.append(f"{y:3d}| " + " ".join([".."] * (2 * radius + 1)))
    return {
        "center": {"x": 0, "y": 0},
        "radius": radius,
        "bounds": {
            "x_min": x_min, "x_max": x_max, "y_min": x_min, "y_max": x_max,
        },
        "grid": rows,
        "legend": [],
    }


def _tile_has(pixels: list[tuple[int, int, int]], width: int, tx: int,
              ty: int, color: tuple[int, int, int],
              x_min: int = -2) -> bool:
    """True when `color` appears anywhere inside the (tx, ty) tile."""
    ox = mcp_schematic.MARGIN_PX + (tx - x_min) * mcp_schematic.TILE_PX
    oy = mcp_schematic.MARGIN_PX + (ty - x_min) * mcp_schematic.TILE_PX
    return any(
        pixels[(oy + dy) * width + ox + dx] == color
        for dy in range(1, mcp_schematic.TILE_PX)
        for dx in range(1, mcp_schematic.TILE_PX)
    )


class TestPngEncoder(unittest.TestCase):
    def test_signature_ihdr_crc_roundtrip(self) -> None:
        png = mcp_schematic.render_schematic_png(_fixture_payload())
        width, height, pixels = _decode_png(png)
        self.assertEqual((width, height), (104, 104))  # 24 + 5*16
        self.assertEqual(len(pixels), 104 * 104)

    def test_deterministic_bytes(self) -> None:
        payload = _fixture_payload()
        self.assertEqual(
            mcp_schematic.render_schematic_png(payload),
            mcp_schematic.render_schematic_png(payload),
        )

    def test_canvas_sizes(self) -> None:
        # radius=10 -> 21x21 tiles -> 360x360; radius=16 -> 33x33 -> 552.
        for radius, expected in ((10, 360), (16, 552)):
            png = mcp_schematic.render_schematic_png(_grid_png(radius))
            width, height, _ = _decode_png(png)
            self.assertEqual((width, height), (expected, expected))

    def test_base64_roundtrip(self) -> None:
        png = mcp_schematic.render_schematic_png(_fixture_payload())
        self.assertEqual(base64.b64decode(mcp_schematic.encode_png_base64(png)),
                         png)

    def test_malformed_payloads_raise(self) -> None:
        bad_cases = (
            {},  # missing bounds/grid
            {"bounds": {"x_min": 0, "x_max": 1, "y_min": 0, "y_max": 1},
             "grid": ["0| .. .."]},  # row count mismatch
            {"bounds": {"x_min": 0, "x_max": 1, "y_min": 0, "y_max": 1},
             "grid": ["0| .. .. ..", "1| .. .."]},  # width mismatch
            {"bounds": {"x_min": 2, "x_max": 0, "y_min": 0, "y_max": 1},
             "grid": ["0| .."]},  # inverted bounds
            {"bounds": {"x_min": 0, "x_max": 0, "y_min": 0, "y_max": 0},
             "grid": ["x| .."]},  # bad row label
        )
        for payload in bad_cases:
            with self.assertRaises(ValueError, msg=payload):
                mcp_schematic.render_schematic_png(payload)
        with self.assertRaises(ValueError):
            mcp_schematic.render_schematic_png("not a dict")  # type: ignore

    def test_duplicate_row_labels_rejected(self) -> None:
        # 4 data rows over a 3-row y-bounds: the distinct-set count passes,
        # so the duplicate-label check must fire (review #937 nit 1).
        payload = {
            "center": {"x": 0, "y": 0},
            "radius": 1,
            "bounds": {"x_min": 0, "x_max": 1, "y_min": 0, "y_max": 2},
            "grid": [" 0 1", " 0| .. ..", " 1| .. ..",
                     " 1| .. ..", " 2| .. .."],
            "legend": [],
        }
        with self.assertRaisesRegex(ValueError, "duplicate row label"):
            mcp_schematic.render_schematic_png(payload)


class TestSchematicPixels(unittest.TestCase):
    def setUp(self) -> None:
        self.width, self.height, self.pixels = _decode_png(
            mcp_schematic.render_schematic_png(_fixture_payload())
        )

    def _tile(self, tx: int, ty: int) -> list[tuple[int, int, int]]:
        ox = mcp_schematic.MARGIN_PX + (tx + 2) * mcp_schematic.TILE_PX
        oy = mcp_schematic.MARGIN_PX + (ty + 2) * mcp_schematic.TILE_PX
        out = []
        for dy in range(1, mcp_schematic.TILE_PX):
            for dx in range(1, mcp_schematic.TILE_PX):
                out.append(self.pixels[(oy + dy) * self.width + ox + dx])
        return out

    def _tile_center(self, tx: int, ty: int) -> tuple[int, int, int]:
        ox = mcp_schematic.MARGIN_PX + (tx + 2) * mcp_schematic.TILE_PX + 8
        oy = mcp_schematic.MARGIN_PX + (ty + 2) * mcp_schematic.TILE_PX + 8
        return self.pixels[oy * self.width + ox]

    def test_fog_water_ore_tree_colors(self) -> None:
        self.assertEqual(self._tile_center(-2, -2), mcp_schematic.FOG)
        self.assertEqual(self._tile_center(0, -2), mcp_schematic.WATER)
        self.assertEqual(self._tile_center(-1, -1),
                         mcp_schematic.ORE_COLORS["Fe"])
        # (0,0) carries the C1 chest that covers M1's drop tile; the green
        # port dot intentionally overlays the drop-tile center.
        self.assertIn(mcp_schematic.ENTITY_COLORS["C"], set(self._tile(0, 0)))
        self.assertIn(mcp_schematic.PORT_GREEN, set(self._tile(0, 0)))
        self.assertEqual(self._tile_center(1, 2), mcp_schematic.TREE)

    def test_ore_not_painted_as_entity(self) -> None:
        # "Fe"/"Ur"-style codes must not leak into the entity palette.
        tile = set(self._tile(-1, -1))
        self.assertNotIn(mcp_schematic.ENTITY_COLORS["F"], tile)

    def test_entity_agent_pile_ports_distinct(self) -> None:
        self.assertIn(mcp_schematic.ENTITY_COLORS["M"], set(self._tile(0, -1)))
        self.assertIn(mcp_schematic.ARROW_WHITE, set(self._tile(0, -1)))
        self.assertIn(mcp_schematic.AGENT_CYAN, set(self._tile(-1, 2)))
        self.assertIn(mcp_schematic.PILE_YELLOW, set(self._tile(-2, 1)))
        # connected drop_target -> green; uncovered oo / "ground" -> red.
        self.assertIn(mcp_schematic.PORT_GREEN, set(self._tile(0, 0)))
        self.assertIn(mcp_schematic.PORT_RED, set(self._tile(1, 0)))

    def test_belt_inserter_arrows(self) -> None:
        self.assertIn(mcp_schematic.ENTITY_COLORS["B"], set(self._tile(0, 1)))
        self.assertIn(mcp_schematic.ARROW_WHITE, set(self._tile(0, 1)))
        self.assertIn(mcp_schematic.ENTITY_COLORS["I"], set(self._tile(1, 1)))
        self.assertIn(mcp_schematic.ARROW_WHITE, set(self._tile(1, 1)))

    def test_charted_entity_dimmed_not_bright(self) -> None:
        tile = set(self._tile(2, -2))
        self.assertIn(mcp_schematic._dim(mcp_schematic.ENTITY_COLORS["F"]),
                      tile)
        self.assertNotIn(mcp_schematic.ENTITY_COLORS["F"], tile)

    def test_all_fog_payload(self) -> None:
        payload = {
            "center": {"x": 0, "y": 0},
            "radius": 1,
            "bounds": {"x_min": -1, "x_max": 1, "y_min": -1, "y_max": 1},
            "grid": [
                "   -1 0 1",
                " -1| ?? ?? ??",
                "  0| ?? ?? ??",
                "  1| ?? ?? ??",
            ],
            "legend": [],
        }
        _, _, pixels = _decode_png(mcp_schematic.render_schematic_png(payload))
        width = mcp_schematic.MARGIN_PX + 3 * mcp_schematic.TILE_PX
        cx = mcp_schematic.MARGIN_PX + mcp_schematic.TILE_PX + 8
        cy = cx
        self.assertEqual(pixels[cy * width + cx], mcp_schematic.FOG)

    def test_negative_fractional_connected_drop_floors(self) -> None:
        # drop_position is a float MapPosition (tile + 0.5): the renderer
        # must floor it exactly like observe_map.lua:544. int() truncates
        # toward zero: (-0.5, -1.5) -> (0, -1) instead of (-1, -2)
        # (review #937 blocking).
        payload = _grid_png(2)
        payload["legend"] = [
            {
                "id": "M1",
                "name": "burner-mining-drill",
                "position": {"x": 0, "y": 0},
                "unit_number": 11,
                "drop_position": {"x": -0.5, "y": -1.5},
                "drop_target": {"name": "wooden-chest", "unit_number": 22},
            },
        ]
        _, _, pixels = _decode_png(mcp_schematic.render_schematic_png(payload))
        width = mcp_schematic.MARGIN_PX + 5 * mcp_schematic.TILE_PX
        self.assertTrue(_tile_has(pixels, width, -1, -2,
                                  mcp_schematic.PORT_GREEN))
        self.assertFalse(_tile_has(pixels, width, 0, -1,
                                   mcp_schematic.PORT_GREEN))

    def test_negative_fractional_ground_drop_no_phantom(self) -> None:
        # "ground" drops paint ONE red dot on the floor tile — int() would
        # add a phantom second dot at the truncated position (review #937).
        payload = _grid_png(2)
        payload["legend"] = [
            {
                "id": "M2",
                "name": "burner-mining-drill",
                "position": {"x": 1, "y": 0},
                "unit_number": 12,
                "drop_position": {"x": -0.5, "y": 0.5},
                "drop_target": "ground",
            },
        ]
        _, _, pixels = _decode_png(mcp_schematic.render_schematic_png(payload))
        width = mcp_schematic.MARGIN_PX + 5 * mcp_schematic.TILE_PX
        self.assertTrue(_tile_has(pixels, width, -1, 0,
                                  mcp_schematic.PORT_RED))
        self.assertFalse(_tile_has(pixels, width, 0, 0,
                                   mcp_schematic.PORT_RED))

    def test_marker_and_ghost_tiles_walkable_underneath(self) -> None:
        # ** / oo / @@ / Gh never sit on uncharted tiles: WALKABLE ground
        # must show under the markers/outlines, not FOG (review #937 nit 2).
        payload = _grid_png(2)
        payload["grid"] = [
            "    -2 -1  0  1  2",
            " -2| ?? ?? ?? ?? ??",
            " -1| ?? @@ ** oo ??",
            "  0| ?? Gh ?? ?? ??",
            "  1| ?? ?? ?? ?? ??",
            "  2| ?? ?? ?? ?? ??",
        ]
        _, _, pixels = _decode_png(mcp_schematic.render_schematic_png(payload))
        width = mcp_schematic.MARGIN_PX + 5 * mcp_schematic.TILE_PX
        for tx, ty in ((-1, -1), (0, -1), (1, -1), (-1, 0)):
            self.assertTrue(
                _tile_has(pixels, width, tx, ty, mcp_schematic.WALKABLE),
                f"tile ({tx}, {ty}) missing WALKABLE under marker",
            )


class TestObserveSchematicTool(unittest.TestCase):
    def _dispatch(self, arguments: dict, rcon_return: object = None,
                  rcon_side_effect: object = None) -> dict:
        mod = load_server()
        with mock.patch(
            "mcp_actions.remote_call_with_args",
            return_value=rcon_return,
            side_effect=rcon_side_effect,
        ):
            return mod._dispatch_tool_call("observe_schematic", arguments)

    def _fixture_raw(self) -> str:
        return json.dumps(_fixture_payload(), separators=(",", ":"))

    def test_tools_call_image_and_text_blocks(self) -> None:
        res = self._dispatch({"radius": 2}, rcon_return=self._fixture_raw())
        self.assertFalse(res.get("isError", False), res)
        blocks = res["content"]
        self.assertEqual([b["type"] for b in blocks], ["image", "text"])
        image, text = blocks
        self.assertEqual(image["mimeType"], "image/png")
        png = base64.b64decode(image["data"])
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        legend = json.loads(text["text"])
        self.assertEqual(legend["center"], {"x": 0, "y": 0})
        self.assertEqual(legend["radius"], 2)
        self.assertEqual(
            legend["bounds"],
            {"x_min": -2, "x_max": 2, "y_min": -2, "y_max": 2},
        )
        self.assertEqual(legend["agent_tile"], {"x": -1, "y": 2})
        self.assertEqual(len(legend["legend"]), 4)

    def test_handle_request_full_path(self) -> None:
        mod = load_server()
        with mock.patch(
            "mcp_actions.remote_call_with_args",
            return_value=self._fixture_raw(),
        ):
            reply = mod.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "observe_schematic",
                        "arguments": {"radius": 2},
                    },
                }
            )
        result = reply["result"]
        self.assertFalse(result.get("isError", False))
        self.assertEqual([c["type"] for c in result["content"]],
                         ["image", "text"])

    def test_fail_closed_no_broken_image_block(self) -> None:
        # RCON down.
        from mcp_rcon import RconError

        res = self._dispatch({}, rcon_side_effect=RconError("boom"))
        self.assertTrue(res.get("isError"))
        self.assertEqual([b["type"] for b in res["content"]], ["text"])
        # Mod error envelope.
        res = self._dispatch(
            {},
            rcon_return=json.dumps({"ok": False, "error": "no character"}),
        )
        self.assertTrue(res.get("isError"))
        self.assertEqual(res["content"][0]["text"], "no character")
        # Malformed observe_map payload -> stable render error, text only.
        res = self._dispatch(
            {},
            rcon_return=json.dumps(
                {"ok": True, "center": {"x": 0, "y": 0}, "radius": 2}
            ),
        )
        self.assertTrue(res.get("isError"))
        self.assertEqual(res["content"][0]["text"], "schematic render error")

    def test_bad_arguments_rejected(self) -> None:
        # Single-quote args fail closed pre-RCON (validate_args_json).
        res = self._dispatch({"x": "it's"}, rcon_return="{}")
        self.assertTrue(res.get("isError"))
        self.assertEqual(res["content"][0]["text"], "invalid arguments")
        # Non-dict arguments.
        mod = load_server()
        with mock.patch("mcp_actions.remote_call_with_args") as mocked:
            res = mod._dispatch_tool_call("observe_schematic", ["x"])
        self.assertTrue(res.get("isError"))
        mocked.assert_not_called()

    def test_registration_and_silence_guards(self) -> None:
        mod = load_server()
        tool_map = {t["name"]: t for t in mod.TOOLS}
        self.assertIn("observe_schematic", tool_map)
        tool = tool_map["observe_schematic"]
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        schema = tool["inputSchema"]
        self.assertEqual(
            set(schema["properties"]), {"x", "y", "radius", "surface"}
        )
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn("required", schema)
        # Dispatched by name, not via ACTION_TOOLS; silent read (no announce).
        import mcp_actions

        self.assertNotIn("observe_schematic", mcp_actions.ACTION_TOOLS)
        self.assertNotIn("observe_schematic", mcp_announce.ANNOUNCE_TOOLS)
        self.assertIn("observe_schematic", tool["description"])


if __name__ == "__main__":
    unittest.main()