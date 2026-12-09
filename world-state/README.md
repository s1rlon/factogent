# world-state

Typed observation layer over Factorio MCP `observe`. Stdlib Python only — no Factorio import, no I/O.

## Contract

Frozen dataclasses:

| Type | Fields |
|---|---|
| `Position` | `x`, `y` |
| `EntityRef` | `name`, `position` |
| `ResourcePatch` | `name`, `position`, `amount` |
| `Observation` | `center`, `radius`, `entity_count`, `counts`, `entities`, `resources` |

Parser: `observation_from_result(dict)` / `observation_from_text(str)` validate the `{ok,...}` envelope and raise `WorldStateError` on `ok=false`, malformed, or missing fields. A missing or empty `resources` list is fine (becomes `()`).

Selection helpers (pure; only return patches that were observed):

- `resources_by_name(obs, name)`
- `nearest_resource(obs, name=None, origin=None)` — origin defaults to `obs.center`
- `richest_resource(obs, name=None)`

## Read path

```text
player → MCP observe → world-state parse → selection helper → MCP mine (ResourcePatch coords)
```

**Reads real entities only; never invents resources.** World-state does not create, spawn, or persist ore — it only types what `observe` already returned. Hand `nearest_resource` / `richest_resource` coordinates to MCP `mine` (#62). The no-LLM mine-iron vertical (#8) consumes `nearest_resource(..., name="iron-ore")` in-process over observe JSON (`factorio-mcp/smoke_mine_iron.py`).

## Tests

```bash
# offline (no Factorio)
python3 -m unittest discover -s world-state -v
```

The same offline discover runs on every PR/`main` push via [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (see [Offline CI vs live](../docs/operations.md#offline-ci-vs-live)).
