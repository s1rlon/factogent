# Staging: QA `ai-memory` friction & stale-page retirement lifecycle

> **Cloud staging note (for PM backport to `ai-memory` `decisions/qa-memory-friction-lifecycle.md`):** Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`. Backport this decision into `default` / `factogent` `decisions/` on the next local PM session.

## Decision (consultant, 2026-12-15)

Retire verified-fixed friction pages out of active `friction/` in `qa` / `session1` ai-memory via a 3-stage lifecycle owned by the PM / coordinator:

1. **`active` (`friction/<N>-<slug>.md`):** open friction; loaded by QA on `milestone-run` Start (`memory_recent(path_prefix="friction/")`).
2. **`fix-merged` (`friction/<N>-<slug>.md`):** when the linked GitHub Issue `#N` closes, PM/coordinator marks `status: fix-merged` + `fix_pr: #M` so the next QA step touching that surface verifies the fix once.
3. **`resolved` (retired out of `friction/`):** once a post-fix QA step confirms `resolved`, PM/coordinator copies the page to `friction-resolved/<N>-<slug>.md` (adding `resolved_run` + `resolved_versions`) and deletes `friction/<N>-<slug>.md` (fallback if delete is unavailable: mark `status: resolved` at the top and QA Start skips it).

Apply the same coordinator/PM hygiene sweep to `layouts/` and `learnings/` pages flagged stale by QA (update in place or archive/delete).

## Why

- Previously `qa/instructions.md` forbade updating old `friction/` pages, causing resolved issues to accumulate under `friction/` forever and waste context/time on every `milestone-run` dispatch.
- Archiving verified-fixed items under `friction-resolved/` keeps `memory_recent(path_prefix="friction/")` strictly active-only while preserving historical auditability.
