"""Verify-only whitelist walk over runtime-api.json (#745).

WHITELIST RULE (do not widen without a plan amend + re-signoff):
- readable attributes: schema entry carries `read_type` (write-only attrs
  lack it — indexing them would mutate; verified 2 such on LuaEntity).
- getters: `get_*` with zero params or ALL-optional params only. Required-
  arg getters are excluded (e.g. LuaEntityPrototype.get_inventory_size(
  index) — cannot be called safely without inventing an argument); `set_*`
  and every other method are excluded (mutating / not read-only).
- call style: Factorio 2.x LuaObject methods are self-baked closures (the
  receiver is bound at `__index`), so whitelisted getters are DOT-called
  with no explicit self — `ent[g]()`, `proto[g]()` (verified live 2.1.25;
  an explicit-self/colon call shifts the receiver into the first declared
  param and silently breaks optional-param getters under pcall).
"""

from __future__ import annotations

from api_docs.cache import SETUP_HINT, DocsError


def class_chain(by_name: dict, start: str) -> list[dict]:
    chain: list[dict] = []
    seen: set[str] = set()
    cur: str | None = start
    while cur and cur not in seen:
        cls = by_name.get(cur)
        if cls is None:
            break
        seen.add(cur)
        chain.append(cls)
        cur = cls.get("parent")
    return chain


def readable_attributes(chain: list[dict]) -> list[str]:
    return [a["name"] for cls in chain
            for a in cls.get("attributes", []) if "read_type" in a]


def safe_getters(chain: list[dict]) -> list[str]:
    out: list[str] = []
    for cls in chain:
        for m in cls.get("methods", []):
            if not m["name"].startswith("get_"):
                continue
            if all(p.get("optional") for p in m.get("parameters", [])):
                out.append(m["name"])
    return out


def runtime_class_index(runtime: dict) -> dict:
    return {c["name"]: c for c in runtime.get("classes", [])}


def build_dump_plan(runtime: dict, entity_class: str = "LuaEntity",
                    prototype_class: str = "LuaEntityPrototype") -> dict:
    """Attribute/getter whitelist for the dump probe (runtime-api.json walk)."""
    by = runtime_class_index(runtime)
    ent_chain = class_chain(by, entity_class)
    proto_chain = class_chain(by, prototype_class)
    if not ent_chain or not proto_chain:
        raise DocsError(
            f"runtime-api.json lacks {entity_class}/"
            f"{prototype_class} chain — wrong cache? re-fetch: {SETUP_HINT}")
    return {
        "runtime_attrs": readable_attributes(ent_chain),
        "runtime_getters": safe_getters(ent_chain),
        "proto_attrs": readable_attributes(proto_chain),
        "proto_getters": safe_getters(proto_chain),
    }
