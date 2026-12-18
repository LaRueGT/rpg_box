---
sessionId: session-261218-094309-1pw2
---

# Requirements

### Goal
Update `planning.md` to reflect the current project and recommend a focused path toward the first playable adventure.

- Replace obsolete claims that encounters and treasure are inert with verified progress and remaining limitations.
- Reassess the one-room milestone and prioritize actionable next steps without expanding into a general-purpose engine.
- Distinguish implemented features, unverified playtesting, deferred work, and possible future ideas.

# Technical Design

### Assessment approach
- Cross-check `planning.md` against `data/maps/first_room.json`, `data/encounters/encounters.json`, `docs/encounters.md`, encounter rules, session state, and the item-management and FSM flows.
- Document automatic cell-entry triggers, one-time/chance rules, data-driven doors and choices, treasure rolls, party distribution, and in-memory resume. Note that leaving treasure abandons remaining items and that damage, direct rewards, recruitment, and combat are defined but not executable.
- Replace superseded inspect/search, whole-pile pickup, and inert-chest assumptions rather than presenting them as completed requirements. Preserve genuine caveats, including legacy transition paths, inventory correctness, and absent persistence, after checking current code.
- Recommend playtesting and hardening the existing loop first, then propose a small next vertical slice based on the verified gaps; list other ideas as candidates rather than commitments. Avoid claiming manual playtesting or persistence without evidence.

# Validation

### Checks
- Verify updated statements against implementation and existing tests, including `tests/test_encounters.py`, `tests/test_treasure_flow.py`, and `tests/test_door_encounters.py`.
- Review the entire document for conflicting milestones, stale dates and duplicate priorities. If citing test results, use a fresh run or explicitly identify the prior 161-test run as historical.

# Delivery Steps

### ✓ Step 1: Reconcile documented progress
The current-state and milestone sections accurately describe the implemented room and encounter loop.

- Compare map, encounter, session, UI, and test behavior with `planning.md`.
- Replace obsolete chest and door descriptions and record verified limitations and validation status.

### ✓ Step 2: Prioritize the next playable slice
The plan presents a concise, evidence-based sequence for future work.

- Revise milestone, recommended steps, and deferred-work sections to eliminate contradictions.
- Prioritize validating and hardening the existing treasure loop; identify a small follow-on slice and optional future ideas.
- Check the finished document against the code and existing tests without changing implementation.