#!/usr/bin/env python3
"""Offline tests for factorio-api/api_docs.py (#745).

Fixture cache JSON only — no RCON, no network, no Factorio. The live smoke
gate (dump against a running server) stays local per docs/operations.md.
"""

from __future__ import annotations

import io
import json
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import api_docs

RUNTIME_FIXTURE = {
    "api_version": 6,
    "stage": "runtime",
    "classes": [
        {
            "name": "LuaBase",
            "parent": None,
            "description": "base class",
            "attributes": [
                {"name": "base_attr", "read_type": "uint"},
                {"name": "base_write_only", "write_type": "string"},
            ],
            "methods": [
                {"name": "get_base_thing", "parameters": []},
                {"name": "set_base_thing",
                 "parameters": [{"name": "v", "optional": False}]},
            ],
        },
        {
            "name": "LuaWidget",
            "parent": "LuaBase",
            "description": "a widget entity",
            "attributes": [
                {"name": "health", "read_type": "float"},
                {"name": "debug_name", "write_type": "string"},
            ],
            "methods": [
                {"name": "get_health_ratio", "parameters": []},
                {"name": "get_label",
                 "parameters": [{"name": "quality", "optional": True}]},
                {"name": "get_inventory_size",
                 "parameters": [{"name": "index", "optional": False}]},
                {"name": "to_be_deconstructed", "parameters": []},
            ],
        },
        {
            "name": "LuaWidgetPrototype",
            "parent": "LuaWidgetBase",
            "description": "data-stage widget prototype",
            "attributes": [
                {"name": "p_attr", "read_type": "string"},
                {"name": "p_write", "write_type": "uint"},
            ],
            "methods": [
                {"name": "get_max_health",
                 "parameters": [{"name": "quality", "optional": True}]},
                {"name": "get_inventory_size",
                 "parameters": [{"name": "index", "optional": False}]},
            ],
        },
        {"name": "LuaWidgetBase", "parent": None, "attributes": [
            {"name": "pbase_attr", "read_type": "uint"},
        ], "methods": [
            {"name": "get_pbase_thing", "parameters": []},
        ]},
        # Minimal real-chain stubs so cmd_dump's default LuaEntity /
        # LuaEntityPrototype walk resolves against the fixture cache.
        {"name": "LuaControl", "parent": None, "attributes": [
            {"name": "unit_number", "read_type": "uint"},
        ], "methods": [
            {"name": "get_main_inventory", "parameters": []},
        ]},
        {"name": "LuaEntity", "parent": "LuaControl", "attributes": [
            {"name": "name", "read_type": "string"},
        ], "methods": [
            {"name": "get_health_ratio", "parameters": []},
        ]},
        {"name": "LuaPrototypeBase", "parent": None, "attributes": [
            {"name": "order", "read_type": "uint"},
        ], "methods": []},
        {"name": "LuaEntityPrototype", "parent": "LuaPrototypeBase",
         "attributes": [
            {"name": "type", "read_type": "string"},
        ], "methods": [
            {"name": "get_name",
             "parameters": [{"name": "quality", "optional": True}]},
        ]},
        {"name": "LuaUnrelated", "parent": None, "attributes": [],
         "methods": []},
    ],
    "concepts": [
        {"name": "WidgetFilters", "description": "filter table",
         "type": {"complex_type": "table",
                  "parameters": [
                      {"name": "name", "optional": True, "type": "string"},
                      {"name": "position", "optional": True,
                       "type": "MapPosition"},
                  ]}},
    ],
    "defines": [
        {"name": "widget_status",
         "values": [{"name": "ok", "description": ""},
                    {"name": "broken", "description": "not working"}]},
    ],
}

PROTO_FIXTURE = {
    "api_version": 6,
    "stage": "prototype",
    "types": [
        {"name": "WidgetType", "description": "data-stage widget type",
         "properties": [{"name": "max_health", "type": "HealthStrengthID"}]},
    ],
    "prototypes": [
        {"name": "WidgetPrototype", "description": "widget data definition"},
    ],
    "defines": [],
}


class FakeRcon:
    """Stand-in for rcon_client.RconClient (context manager + command)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    def command(self, body):
        self.sent.append(body)
        return self.responses.pop(0) if self.responses else ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def make_cache(tmp: Path) -> Path:
    cache = tmp / "factorio-docs"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / api_docs.RUNTIME_FILE).write_text(
        json.dumps(RUNTIME_FIXTURE), encoding="utf-8")
    (cache / api_docs.PROTO_FILE).write_text(
        json.dumps(PROTO_FIXTURE), encoding="utf-8")
    (cache / api_docs.SIDECAR_FILE).write_text("9.9.9\n", encoding="utf-8")
    return cache


def dump_plan(runtime=RUNTIME_FIXTURE):
    return api_docs.build_dump_plan(
        runtime, entity_class="LuaWidget",
        prototype_class="LuaWidgetPrototype")


class WhitelistTests(unittest.TestCase):
    def setUp(self):
        self.by = api_docs.runtime_class_index(RUNTIME_FIXTURE)

    def test_chain_follows_parent(self):
        chain = api_docs.class_chain(self.by, "LuaWidget")
        self.assertEqual([c["name"] for c in chain], ["LuaWidget", "LuaBase"])

    def test_readable_attrs_exclude_write_only(self):
        plan = dump_plan()
        self.assertIn("health", plan["runtime_attrs"])
        self.assertIn("base_attr", plan["runtime_attrs"])
        self.assertNotIn("debug_name", plan["runtime_attrs"])
        self.assertNotIn("base_write_only", plan["runtime_attrs"])
        self.assertIn("p_attr", plan["proto_attrs"])
        self.assertIn("pbase_attr", plan["proto_attrs"])
        self.assertNotIn("p_write", plan["proto_attrs"])

    def test_getter_whitelist_rule(self):
        plan = dump_plan()
        g = plan["runtime_getters"]
        # zero-arg and all-optional getters are included ...
        self.assertIn("get_base_thing", g)
        self.assertIn("get_health_ratio", g)
        self.assertIn("get_label", g)
        # ... required-arg getters, set_*, and non-get_* methods are not.
        self.assertNotIn("get_inventory_size", g)
        self.assertNotIn("set_base_thing", g)
        self.assertNotIn("to_be_deconstructed", g)
        pg = plan["proto_getters"]
        self.assertIn("get_max_health", pg)
        self.assertIn("get_pbase_thing", pg)
        self.assertNotIn("get_inventory_size", pg)

    def test_missing_chain_fails_clearly(self):
        with self.assertRaises(api_docs.DocsError):
            api_docs.build_dump_plan({"classes": []})


class ProbeGenerationTests(unittest.TestCase):
    def setUp(self):
        self.script = api_docs.build_probe_script(
            dump_plan(), "small-electric-pole", 12.5, -3.0, None, None)

    def test_single_line_and_verify_only_shape(self):
        self.assertNotIn("\n", self.script)
        self.assertTrue(self.script.startswith("do"))
        # every member read is pcall-wrapped
        self.assertGreaterEqual(self.script.count("pcall("), 4)
        # unified dot-call rule: LuaObject methods are self-baked closures
        # (receiver bound at __index) — no explicit self anywhere; a self/
        # colon call shifts the receiver into an optional first param
        self.assertIn("ent[g]()", self.script)
        self.assertIn("proto[g]()", self.script)
        self.assertNotIn("ent[g](ent)", self.script)
        # table-arg surface search is dot-called (colon -> arity error)
        self.assertIn("surf.find_entities_filtered{", self.script)
        # no mutating calls anywhere
        self.assertNotIn("set_", self.script)
        # bounded JSON writer + sanitizer present
        self.assertIn("jenc", self.script)
        self.assertIn("san(", self.script)
        self.assertIn("<max-depth>", self.script)
        self.assertIn("<userdata>", self.script)

    def test_entity_resolution_uses_filtered_search(self):
        self.assertIn(
            "find_entities_filtered{name=\"small-electric-pole\","
            "position={x=12.5,y=-3.0},radius=8,limit=256}",
            self.script)

    def test_unit_number_is_numeric_literal(self):
        script = api_docs.build_probe_script(
            dump_plan(), "x", 0, 0, None, 42)
        self.assertIn("if 42 then", script)
        self.assertIn("e.unit_number==42", script)

    def test_surface_selection(self):
        default = api_docs.build_probe_script(
            dump_plan(), "x", 0, 0, None, None)
        self.assertIn("game.surfaces[1]", default)
        named = api_docs.build_probe_script(
            dump_plan(), "x", 0, 0, "nauvis", None)
        self.assertIn('game.surfaces["nauvis"]', named)

    def test_substituted_template_has_no_leftover_tokens(self):
        import re
        self.assertEqual(re.findall(r"__[A-Z0-9_]+__", self.script), [])


class LookupSearchDefinesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = make_cache(Path(self.tmp.name))
        self.addCleanup(self.tmp.cleanup)
        self.runtime, self.proto = api_docs.load_cache(self.cache)

    def test_lookup_class_concept_define_prototype(self):
        out = api_docs._lookup_target("LuaWidget", self.runtime, self.proto)
        self.assertIn("class LuaWidget (runtime)", out)
        self.assertIn("parent: LuaBase", out)
        self.assertIn("health: float", out)
        self.assertNotIn("debug_name", out)
        self.assertIn("get_health_ratio()", out)
        out = api_docs._lookup_target("WidgetFilters", self.runtime, self.proto)
        self.assertIn("concept WidgetFilters", out)
        self.assertIn("name?: string", out)
        out = api_docs._lookup_target("widget_status", self.runtime, self.proto)
        self.assertIn("defines.widget_status", out)
        self.assertIn("broken — not working", out)
        out = api_docs._lookup_target("WidgetType", self.runtime, self.proto)
        self.assertIn("prototype type WidgetType", out)
        self.assertIn("max_health", out)
        out = api_docs._lookup_target(
            "WidgetPrototype", self.runtime, self.proto)
        self.assertIn("prototype WidgetPrototype", out)

    def test_lookup_miss_is_none(self):
        self.assertIsNone(
            api_docs._lookup_target("Nope", self.runtime, self.proto))

    def test_search_hits_and_cap(self):
        args = types.SimpleNamespace(query="health", cache_dir=str(self.cache))
        err = io.StringIO()
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(err):
            self.assertEqual(api_docs.cmd_search(args), 0)
        self.assertIn("LuaWidget.get_health_ratio()", out.getvalue())
        self.assertIn("docs cache: 9.9.9", err.getvalue())

    def test_search_no_match_fails(self):
        args = types.SimpleNamespace(
            query="zzz-nope", cache_dir=str(self.cache))
        with self.assertRaises(api_docs.DocsError):
            api_docs.cmd_search(args)

    def test_defines_group_and_prefix_form(self):
        for group in ("widget_status", "defines.widget_status"):
            args = types.SimpleNamespace(group=group, cache_dir=str(self.cache))
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                self.assertEqual(api_docs.cmd_defines(args), 0)
            self.assertIn("defines.widget_status", out.getvalue())

    def test_defines_unknown_lists_groups(self):
        args = types.SimpleNamespace(group="nope", cache_dir=str(self.cache))
        with self.assertRaises(api_docs.DocsError) as ctx:
            api_docs.cmd_defines(args)
        self.assertIn("widget_status", str(ctx.exception))

    def test_missing_cache_error_names_setup_command(self):
        empty = Path(self.tmp.name) / "empty-cache"
        args = types.SimpleNamespace(name="LuaWidget", cache_dir=str(empty))
        with self.assertRaises(api_docs.DocsError) as ctx:
            api_docs.cmd_lookup(args)
        msg = str(ctx.exception)
        self.assertIn("docs cache missing", msg)
        self.assertIn("start-server.sh", msg)


class DumpEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = make_cache(Path(self.tmp.name))
        self.addCleanup(self.tmp.cleanup)
        self.good = json.dumps({"runtime": {"name": "small-electric-pole"},
                                "prototype": {"name": "small-electric-pole"}})

    def run_dump(self, responses, monkey_open=None):
        args = types.SimpleNamespace(
            name="small-electric-pole", position="1,2", surface=None,
            unit_number=None, host="h", port=1, password_file=None,
            cache_dir=str(self.cache))
        fake = FakeRcon(responses)
        import api_docs.dump as dump_mod
        real = dump_mod._open_rcon
        dump_mod._open_rcon = lambda _args: fake
        self.addCleanup(setattr, dump_mod, "_open_rcon", real)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = api_docs.cmd_dump(args)
        return code, fake, out.getvalue()

    def test_dump_prints_clean_json(self):
        code, fake, out = self.run_dump([self.good])
        self.assertEqual(code, 0)
        parsed = json.loads(out)
        self.assertEqual(set(parsed), {"runtime", "prototype"})
        self.assertTrue(fake.sent[0].startswith("/silent-command do"))

    def test_dump_retries_once_on_empty_body(self):
        code, fake, out = self.run_dump(["", self.good])
        self.assertEqual(code, 0)
        self.assertEqual(len(fake.sent), 2)
        self.assertIn("runtime", json.loads(out))

    def test_dump_server_error_exit_1(self):
        code, _, out = self.run_dump([json.dumps({"error": "no entity"})])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), {"error": "no entity"})

    def test_dump_non_json_exit_2(self):
        with self.assertRaises(api_docs.DocsError) as ctx:
            self.run_dump(["Lua error: boom"])
        self.assertEqual(ctx.exception.code, 2)


class MiscTests(unittest.TestCase):
    def test_parse_position(self):
        self.assertEqual(api_docs.parse_position("1,2"), (1.0, 2.0))
        self.assertEqual(api_docs.parse_position(" -1.5 , 3 "), (-1.5, 3.0))
        for bad in ("1", "1,2,3", "a,b", ""):
            with self.assertRaises(api_docs.DocsError):
                api_docs.parse_position(bad)

    def test_helper_has_no_docs_fetching_network_code(self):
        # The no-web QA constraint is structural: no HTTP/web client imports
        # anywhere in the helper (entry + package; the RCON console channel
        # comes from rcon_client.py, not from this code).
        pkg = Path(api_docs.__file__).parent
        sources = [Path(api_docs.__file__), pkg.parent / "api_docs.py"]
        sources += sorted(pkg.glob("*.py"))
        for src_path in sources:
            src = src_path.read_text(encoding="utf-8")
            for banned in ("urllib", "http.client", "requests", "socket",
                           "wget", "curl"):
                self.assertNotIn(banned, src,
                                 f"{banned} in {src_path.name}")


if __name__ == "__main__":
    unittest.main()
