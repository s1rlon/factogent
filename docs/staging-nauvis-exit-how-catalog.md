# Staging: Nauvis-exit how-skill catalog

**Status:** staging for local/PM ingest (cloud-originated).  
**Target path:** `decisions/nauvis-exit-how-catalog.md` in workspace `default` / project `factogent`.  
**Related:** [#375](https://github.com/s1rlon/factogent/issues/375); plan [`plans/375-nauvis-exit-how-catalog.md`](plans/375-nauvis-exit-how-catalog.md); supersedes narrow steam-only [#400](https://github.com/s1rlon/factogent/pull/400) / Goal-only [#401](https://github.com/s1rlon/factogent/pull/401).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

---

# Nauvis-exit how-skill catalog (expand #375)

**Decision:** Expand [#375](https://github.com/s1rlon/factogent/issues/375) from a steam/fluids tip batch into a **how-only skill catalog through leaving Nauvis** (rocket silo → platform starter / orbit path), shipping in one larger feature PR after auditor SIGNOFF. Keep skills how-only; Goal/SI automation note stays in `player/instructions.md`, not skill bodies. Enforce surface-agnostic shared mechanics.

**Why:** Consultant chose catalog scope (b) so mid-game mechanical knowledge is coherent before multi-planet play; the original coast-pump vs land-boiler defect remains mandatory inside the catalog.

**Consequences:** Implementors follow [`plans/375-nauvis-exit-how-catalog.md`](plans/375-nauvis-exit-how-catalog.md); other-planet unique skills and [#193](https://github.com/s1rlon/factogent/issues/193) topology stay later; #299 tip program continues as theme rows inside the catalog rather than steam-only.
