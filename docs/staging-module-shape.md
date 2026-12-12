# Staging: ai-memory `decisions/module-shape.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/module-shape.md` in workspace `default` / project `factogent`.  
**Seed:** consultant standing rule (code structure / module shape); complements PR-size guidance in [`workflow.md`](workflow.md).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.  
**How it works (git):** [`architecture.md`](architecture.md#code-structure-module-shape).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Prefer domain modules over megafiles

**Decision:** Keep source files and packages **domain-shaped**: split catch-all megafiles into focused modules, keep layouts consistent across tools, and use helpers to cut duplication. This is standing **file/module shape** policy. It **complements** (does not replace) the delivery-loop PR-size rule (aim under 1000 lines net; reject ~5000+ dumps).

**Why:** Megafiles are hard to edit, review, and extend safely even when a PR stays under the line budget. Domain modules keep diffs local, make ownership obvious, and reduce merge/conflict noise. Helpers beat copy-paste without creating a repo-root kitchen-sink package (tools already live in their own top-level dirs). Rejected: “one big `control.lua` / `server.py` forever” and “shared misc at the repo root.”

**Consequences:**

- Implementors: when a file is hard to navigate or a change spans unrelated domains in one file, split by domain before piling on the next feature.
- Planners / PM: plan splits that respect both PR size **and** module boundaries (a small PR that only grows a megafile still violates shape).
- Reviewers: flag new megafile growth and inconsistent package layout as review findings (may be `REQUEST CHANGES` when the file is already hard to edit).
- Layout rules in root `AGENTS.md` / architecture (one tool per top-level dir) stay in force; helpers live inside those tool trees.
