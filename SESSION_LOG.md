# Session log
<!-- last_commit: 8dff442d5c4601247d0eeb645e49938b321458b8 -->

Append-only. One entry per work session, newest at the bottom. This exists
because work on this project happens across different machines, IDEs, and
tool sessions that don't share memory with each other -- this file is the
one thing that does.

**Mode: solo.** Just your own running notes -- first person, informal is fine.

---
## 2026-11-16

<!-- TODO: what happened, what was decided, what's unresolved/next. -->

Commits since last entry:
```
8dff442 2026-09-17 Run the test suite in CI
cf79f30 2026-09-17 Document that the page format is pickle, so a .db file is code
29e5e47 2026-08-27 Add README.md and RESULTS.md, make test output ASCII
4263783 2026-08-21 Untrack CLAUDE.md and OBSERVE.md
2b1f830 2026-08-21 Implement mini relational database engine from scratch
```

---

## 2026-12-02

Engineering loop run by Claude (standard depth: baseline tests, UI and backend start check, ruff bug-class lint, passive secrets scan).

- Tests: **PASS** `pytest` - 1 passed, 1 warning in 0.74s
- UI/backend: PASS: starts through the launcher and renders (ZERO spec)
- Changed: none
- Nothing committed. Report: `C:\Projects\engineering\projects\mini-db-engine.md`

---

## 2026-12-03 (Phase D remediation)

Fix by Claude, approved by the user.

- Defect (Medium) fixed: INSERT column list is optional (fills declared columns in order); value count must match the columns (ValueError otherwise); README example fixed to 3 values.
- Files: `parser.py`, `cli.py`, `README.md` (+16 / -7). Patch: `engineering/evidence/phaseD/remediation/`.
- Regression test `test_insert_forms.py`: fails on the old code (3 failed on the old parser/cli), passes on the fix.
- Suite `python -m pytest -q`: 1 passed -> 4 passed; eval_queries.py 8/8. Phase D: FAIL (10/11 scenarios) -> PASS (11/11 scenarios).
- Earlier uncommitted work preserved. Nothing committed.
- Report: `C:\Projects\engineering\PHASE_D_REMEDIATION.md`

---
