## Summary

<!-- What changed and why. Reference the Issue / plan when this is a feature slice. -->

## Test plan

- [ ] **Offline CI** green (`.github/workflows/ci.yml` — `factorio-mcp` + `world-state`; no need to re-run those discovers by hand once the check passes)
- [ ] Live / `FACTOGENT_LIVE=1` / join-and-watch only if this PR needs them (still local or Cloud e2e — not Actions)

Agents do not merge.
