# Staging: Nauvis-exit how-skill catalog

**Status:** staging for local/PM ingest (cloud-originated).  
**Target path:** `decisions/nauvis-exit-how-catalog.md` in workspace `default` / project `factogent`.  
**Related:** [#375](https://github.com/s1rlon/factogent/issues/375); plan [`plans/375-nauvis-exit-how-catalog.md`](plans/375-nauvis-exit-how-catalog.md); supersedes narrow steam-only [#400](https://github.com/s1rlon/factogent/pull/400) / Goal-only [#401](https://github.com/s1rlon/factogent/pull/401).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

---

# Nauvis-exit how-skill catalog (expand #375)

**Decision:** Expand [#375](https://github.com/s1rlon/factogent/issues/375) into a **how-only skill catalog** (Nauvis-exit + surface-unique planets/space). **Each skill = its own GitHub Issue + PR**; workflows run **in parallel** (no serial stack). Catalog plan [#402](https://github.com/s1rlon/factogent/pull/402) + coherence audit [#423](https://github.com/s1rlon/factogent/issues/423) stay as coordinating artifacts. How-only; surface-agnostic shared mechanics; Goal/SI is [#404](https://github.com/s1rlon/factogent/issues/404).

**Why:** Consultant wants reviewable per-skill delivery without megaprs or false steam gating; board Issues (#403–#422) make parallel fan-out explicit.

**Consequences:** PM spawns parallel plan-or-impl workers per child Issue after catalog SIGNOFF (or per explicit waiver); [#193](https://github.com/s1rlon/factogent/issues/193) topology stays separate.
