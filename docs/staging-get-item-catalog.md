# Staging: get_item catalog vs list_craftable

**Intended ai-memory path:** `decisions/get-item-catalog.md`  
**Source:** cloud implementor for [#258](https://github.com/s1rlon/factogent/issues/258) after plan SIGNOFF [#264](https://github.com/s1rlon/factogent/issues/264). Local/PM: ingest when memory MCP is reachable.

## Decision

Ship a read-only MCP/mod **`get_item`** as the item/recipe **catalog**: unlock path + craft ingredients + place cost, with optional filters (`unlocked` / `locked` / `placeable` / `hand-craftable`), prefix, exact name, and bounded paging. Keep **live craftable counts** (`get_craftable_count` / `list_craftable`) on [#134](https://github.com/s1rlon/factogent/issues/134) — inventory-dependent, complementary, not this surface.

## Why

Agents were guessing prototype ids or probing with failing `craft`/`place`. `get_research` already covers tech costs; item craft/build costs and unlock paths were missing. Mixing catalog introspection with “what can I craft *right now*?” would blur contracts and bloat payloads.

## Consequences

- Filter booleans use the **full** producing-recipe set; the per-item `recipes[]` cap (8) is payload-only.
- `hand-craftable` uses default `character` prototype crafting categories — never spawns the agent character.
- Compose `get_research` for tech prerequisite trees / science_cost; do not embed them on every `get_item` recipe row.
- Docs must keep `get_item` (catalog) distinct from future `list_craftable` (live counts).
