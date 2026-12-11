# Staging: tree-safe mine default duration

**Source:** Issue [#390](https://github.com/s1rlon/factogent/issues/390); QA reproduce (Cloud in-VM Factorio 2.1.25, seed 284042001, MCP 0.3.22 / mod 0.3.26); plan [`docs/plans/390-tree-mine-duration.md`](plans/390-tree-mine-duration.md). Related closed: [#319](https://github.com/s1rlon/factogent/issues/319) / [#334](https://github.com/s1rlon/factogent/pull/334) (nil `unit_number` — different bug).

**Target ai-memory page (when local/PM can reach memory):** `decisions/tree-mine-duration.md` (create).

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Mine default duration is tree-safe; stumps are not remine targets

**Decision:** Factorio MCP/mod `mine` uses a **default duration of 10 seconds** so a typical vanilla tree fells in **one gated call** without requiring the caller to know a special tree timeout. When the selected target is `type=tree`, caller `duration` below 10 is **raised to 10** (milestone agents still pass `duration:1`). Progressive `mining_state` + `get_state` polling stay binding — no one-shot deplete-as-done. Mid-job **deplete/fell clears the job without `last_error`** (success noise must not look like failure). After a fell, Factorio may leave a `*-stump` **corpse**; that remnant is **not** minable and must **not** become a new MCP pickup/chop path. Optional `name` must be a real entity **prototype**; type ids like `tree` fail with a clear short error before `find_entities_filtered` throws into pcall-`bad arguments`.

**Why:** QA showed short defaults (and sub-second durations) can flip a living `tree-NN` into `tree-NN-stump` (`type=corpse`). Remine with the original prototype name then returns sync `no resource`; aiming the stump also fails. Smokes/demos already used 10–12s while the tool default stayed 1s — agents that omit `duration` hit the footgun. After #390, agents still thrashed: (1) explicit `duration:1` bypassed the default, (2) successful fell set async `last_error=no resource`. Making stumps minable would fight vanilla remnants; default + tree floor + quiet deplete keep #77’s time-gated contract without teaching failure-on-success.

**Consequences:** #390 shipped the default; #474 ships tree floor + quiet deplete. #319/#320 stay closed (identity vs duration). Ore/pile short duration unchanged. Move polish (#387/#389) stays separate.
