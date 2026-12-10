# Staging: Nauvis-exit how-skill catalog

**Status:** staging for local/PM ingest (cloud-originated).  
**Target path:** `decisions/nauvis-exit-how-catalog.md` in workspace `default` / project `factogent`.  
**Related:** [#375](https://github.com/s1rlon/factogent/issues/375); plan [`plans/375-nauvis-exit-how-catalog.md`](plans/375-nauvis-exit-how-catalog.md); supersedes narrow steam-only [#400](https://github.com/s1rlon/factogent/pull/400) / Goal-only [#401](https://github.com/s1rlon/factogent/pull/401).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

---

# Nauvis-exit how-skill catalog (expand #375)

**Decision:** Expand [#375](https://github.com/s1rlon/factogent/issues/375) from a steam/fluids tip batch into a **how-only skill catalog through leaving Nauvis** (rocket silo → platform starter / orbit path). The plan lists the series; **each skill is its own stacked PR** (not one megapr); **steam first**, then the rest. Keep skills how-only; Goal/SI automation note is a separate docs PR in the series. Enforce surface-agnostic shared mechanics.

**Why:** Consultant chose catalog scope (b) with per-skill PRs so mid-game how-knowledge stays reviewable and ordered; the original coast-pump vs land-boiler defect remains mandatory as PR-1.

**Consequences:** Implementors follow [`plans/375-nauvis-exit-how-catalog.md`](plans/375-nauvis-exit-how-catalog.md) stack order; other-planet unique skills and [#193](https://github.com/s1rlon/factogent/issues/193) topology stay later; #299 tip themes continue as series rows.
