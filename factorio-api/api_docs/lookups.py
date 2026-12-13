"""Local lookup commands: lookup / search / defines over the cached JSONs."""

from __future__ import annotations

import sys
from pathlib import Path

from api_docs.cache import DocsError, cache_version, load_cache
from api_docs.whitelist import runtime_class_index

SEARCH_CAP = 40


def _first_desc(text: str, limit: int = 100) -> str:
    flat = " ".join((text or "").split())
    return flat[: limit - 3] + "..." if len(flat) > limit else flat


def _fmt_params(params: list[dict]) -> str:
    parts = []
    for p in params:
        opt = "?" if p.get("optional") else ""
        ptype = p.get("type")
        if isinstance(ptype, dict):
            ptype = ptype.get("complex_type", "?")
        parts.append(f"{p.get('name', '?')}{opt}: {ptype}")
    return ", ".join(parts)


def _type_name(t) -> str:
    """Unwrap a schema type (str or complex_type dict) for display."""
    if isinstance(t, dict):
        return t.get("complex_type", "?")
    return str(t) if t is not None else "?"


def _render_class(cls: dict) -> str:
    lines = [f"class {cls['name']} (runtime)"]
    if cls.get("parent"):
        lines.append(f"parent: {cls['parent']}")
    if cls.get("description"):
        lines.append(_first_desc(cls["description"], 300))
    attrs = [a for a in cls.get("attributes", []) if "read_type" in a]
    lines.append(f"readable attributes ({len(attrs)}):")
    for a in attrs:
        lines.append(f"  {a['name']}: {_type_name(a.get('read_type'))}")
    meths = cls.get("methods", [])
    lines.append(f"methods ({len(meths)}; params marked ? are optional):")
    for m in meths:
        rets = ", ".join(_type_name(r.get("type"))
                         for r in m.get("return_values", []))
        ret = f" -> {rets}" if rets else ""
        if rets and any(r.get("optional") for r in m.get("return_values", [])):
            ret += " (may be nil)"
        # dot notation (Class.method) — matches cmd_search; Factorio 2.x
        # LuaObject methods are self-baked closures, dot-called everywhere
        sig = (f"{cls['name']}.{m['name']}"
               f"({_fmt_params(m.get('parameters', []))})")
        lines.append(f"  {sig}{ret}")
    return "\n".join(lines)


def _render_concept(con: dict) -> str:
    lines = [f"concept {con['name']}"]
    if con.get("description"):
        lines.append(_first_desc(con["description"], 300))
    t = con.get("type") or {}
    params = t.get("parameters") or []
    if params:
        lines.append("fields (marked ? are optional):")
        for p in params:
            ptype = p.get("type")
            if isinstance(ptype, dict):
                ptype = ptype.get("complex_type", "?")
            mark = "?" if p.get("optional") else ""
            lines.append(f"  {p.get('name', '?')}{mark}: {ptype}")
    elif t:
        lines.append(f"type: {t.get('complex_type', t)}")
    return "\n".join(lines)


def _render_define_group(group: dict) -> str:
    lines = [f"defines.{group['name']}"]
    if group.get("description"):
        lines.append(_first_desc(group["description"], 300))
    lines.append(f"values ({len(group.get('values', []))}):")
    for v in group.get("values", []):
        desc = (f" — {_first_desc(v['description'], 80)}"
                if v.get("description") else "")
        lines.append(f"  {v['name']}{desc}")
    return "\n".join(lines)


def _render_proto_type(t: dict) -> str:
    lines = [f"prototype type {t['name']} (prototype-api.json, data stage)"]
    if t.get("description"):
        lines.append(_first_desc(t["description"], 300))
    props = t.get("properties") or []
    if props:
        lines.append(f"properties ({len(props)}):")
        for p in props[:60]:
            ptype = p.get("type")
            if isinstance(ptype, dict):
                ptype = ptype.get("complex_type", "?")
            lines.append(f"  {p.get('name', '?')}: {ptype}")
        if len(props) > 60:
            lines.append(f"  ... ({len(props) - 60} more)")
    return "\n".join(lines)


def _lookup_target(name: str, runtime: dict, proto: dict) -> str | None:
    by = runtime_class_index(runtime)
    if name in by:
        return _render_class(by[name])
    for con in runtime.get("concepts", []):
        if con["name"] == name:
            return _render_concept(con)
    for grp in runtime.get("defines", []):
        if grp["name"] == name:
            return _render_define_group(grp)
    for t in proto.get("types", []):
        if t["name"] == name:
            return _render_proto_type(t)
    for p in proto.get("prototypes", []):
        if p["name"] == name:
            head = f"prototype {p['name']} (prototype-api.json, data stage)"
            desc = _first_desc(p.get("description", ""), 300)
            return head + ("\n" + desc if desc else "")
    return None


def _footer(cache_dir: str) -> str:
    return (f"# docs cache: {cache_version(Path(cache_dir))} "
            f"({Path(cache_dir)})")


def cmd_lookup(args) -> int:
    runtime, proto = load_cache(Path(args.cache_dir))
    rendered = _lookup_target(args.name, runtime, proto)
    if rendered is None:
        raise DocsError(
            f"not found: {args.name!r} — try: search {args.name} "
            "(classes, concepts, defines, prototype types)")
    print(rendered)
    print(_footer(args.cache_dir), file=sys.stderr)
    return 0


def cmd_search(args) -> int:
    runtime, proto = load_cache(Path(args.cache_dir))
    q = args.query.lower()
    hits: list[str] = []

    def add(kind: str, label: str, note: str = "") -> None:
        hits.append(f"{kind:<8} {label}" + (f"  ({note})" if note else ""))

    for cls in runtime.get("classes", []):
        if q in cls["name"].lower():
            note = f"parent {cls['parent']}" if cls.get("parent") else ""
            add("class", cls["name"], note)
        for m in cls.get("methods", []):
            if q in m["name"].lower():
                add("method", f"{cls['name']}.{m['name']}()")
        for a in cls.get("attributes", []):
            if q in a["name"].lower():
                rw = "read" if "read_type" in a else "write-only"
                add("attr", f"{cls['name']}.{a['name']}", rw)
    for con in runtime.get("concepts", []):
        if q in con["name"].lower():
            add("concept", con["name"])
    for grp in runtime.get("defines", []):
        if q in grp["name"].lower():
            add("defines", f"defines.{grp['name']}")
        for v in grp.get("values", []):
            if q in v["name"].lower():
                add("define-value", f"defines.{grp['name']}.{v['name']}")
    for t in proto.get("types", []):
        if q in t["name"].lower():
            add("proto-type", t["name"])
    for p in proto.get("prototypes", []):
        if q in p["name"].lower():
            add("prototype", p["name"])

    if not hits:
        raise DocsError(f"no matches for {args.query!r} in the local cache")
    total = len(hits)
    for line in hits[:SEARCH_CAP]:
        print(line)
    if total > SEARCH_CAP:
        print(f"... {total - SEARCH_CAP} more (refine the query)")
    print(f"# {total} match(es); docs cache: "
          f"{cache_version(Path(args.cache_dir))}", file=sys.stderr)
    return 0


def cmd_defines(args) -> int:
    runtime, _proto = load_cache(Path(args.cache_dir))
    groups = {g["name"]: g for g in runtime.get("defines", [])}
    name = args.group
    if name.startswith("defines."):
        name = name[len("defines."):]
    if name not in groups:
        raise DocsError(
            f"unknown defines group: {args.group!r} — available: "
            + ", ".join(sorted(groups)))
    print(_render_define_group(groups[name]))
    print(_footer(args.cache_dir), file=sys.stderr)
    return 0
