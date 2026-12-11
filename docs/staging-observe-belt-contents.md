# Staging: observe `belt_contents` (transport-line summary)

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/583-observe-belt-contents.md`](plans/583-observe-belt-contents.md). Issue: [#583](https://github.com/s1rlon/factogent/issues/583).

## Decision

1. Enrich live belt-family **`observe` detail** rows with **`belt_contents`**: per-lane `{index, side, items[]}` plus cross-lane **`total`**, sourced from `get_transport_line` / `get_contents` (aggregated name→count).
2. Keep inventory tools rejecting belts; do **not** add a dedicated belt-contents MCP tool (Option C) or dense positional dumps (Option B) or `observe_counts` tallies (Option E) in this slice.
3. Ship skill honesty in the same PR: stop overclaiming that observe already shows items-on-belt; teach the new field.

## Why

QA baseline on tip observe scored **HIGH FRICTION**: agents cannot answer “is iron on this belt?” or name mid-line jam occupancy from belt rows (`status=working` matches empty), while skills still point at observe for items-on-belt. Option A is the cheapest MCP spike that matches the existing enrichment pattern and the skills’ already-chosen verb.

## Consequences

- Dense belt fields cost more tokens per observe page — escalate to B/C/E only if A fails the QA stop rule or payload cost becomes the complaint.
- Left/right `side` values are engine transport-line ids, not world compass labels — skills must not invent rotations.
- `#583` stays **`parallel`** beside `#575` `active-plan` until PM retargets.
