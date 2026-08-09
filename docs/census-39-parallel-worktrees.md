# CENSUS-39 parallel worktrees and phase ordering

Epic **CENSUS-39** implements agent-first grounded planning per [agent-first-grounded-planning.md](./agent-first-grounded-planning.md) (Migration phases section).

**Base branch:** `main` @ `84d6abf` (after PR #55 / CENSUS-41 merge).

## Phase status (2026-08-08)

| Ticket | Phase | Status | PR |
|--------|-------|--------|-----|
| **CENSUS-40** | 1 — Agent planning turn | **Done** | #54 merged |
| **CENSUS-41** | 2 — Validator harness | **Done** | #55 merged |
| **CENSUS-44** | 3 — Agent-driven clarification | **Active** | worktree open (Wave 3) |
| **CENSUS-42** | 4 – Retire planner select | **Pending** | after **CENSUS-44** merges |
| **CENSUS-45** | 5 — Chroma index metadata | Parallel (off critical path) | — |
| **CENSUS-43** | Follow-up: turn-1 table selection | Pending | after 40 |

**Next graph ticket (strict order):** **CENSUS-44**, then CENSUS-42. No CENSUS-42 worktree until 44 lands (Phase 4 depends on agent clarification).

## Git worktrees

Worktrees live under repo root `.worktree/` (not part of the main index; each checkout is its own working tree).

| Path | Branch | Ticket | Status |
|------|--------|--------|--------|
| `.worktree/census-44-agent-clarification` | `feat/census-44-agent-clarification` | CENSUS-44 | **Active** — branched from `origin/main` @ `84d6abf` |
| `.worktree/census-45-chroma-metadata` | `feat/census-45-chroma-metadata` | CENSUS-45 | Create when resuming metadata work |

**Retired worktrees** (merged; removed):

| Path | Ticket | Notes |
|------|--------|-------|
| `.worktree/census-40-agent-planning-turn` | CENSUS-40 | PR #54 merged — dir removed |
| `.worktree/census-41-validator-harness` | CENSUS-41 | PR #55 merged — removed 2026-08-08 (robocopy + `git worktree remove --force`) |

**Remote feature branches** (pruned 2026-08-08 after `git fetch --prune origin`):

- **Deleted:** `origin/feat/census-40-agent-planning-turn`, `origin/feat/census-41-validator-harness` (merged; remotes removed on GitHub).
- **Preserved:** `origin/feat/census-42-retire-planner-select` for post-**CENSUS-44** (Wave 4). Local `.worktree/census-42-retire-planner-select` removed; recreate that worktree from this remote after CENSUS-44 merges.
- **Active worktree:** `.worktree/census-44-agent-clarification` only.


## Parallel vs sequential matrix

| Ticket | Phase | Depends on | Parallel with (same wave) | Rationale |
|--------|-------|------------|---------------------------|-----------|
| **CENSUS-40** | 1 — Agent planning turn after temporal | Doc alignment (done) | **CENSUS-45** | Reorders graph / agent loop (`src/workflows/*`, `census_query_agent.py`). Foundation for phases 2–4. |
| **CENSUS-45** | 5 — Chroma index metadata | None (index builders) | **CENSUS-40** | Touches `index/build_index_table.py` and catalog metadata; no production graph authority change. Low merge conflict vs graph work if merged early. |
| **CENSUS-41** | 2 — Validator harness node | **CENSUS-40** (agent plan turn exists) | — | Replaces `geography_node` authority; same workflow files as 40. **Sequential after 40.** |
| **CENSUS-44** | 3 — Agent-driven clarification | **CENSUS-40**; practically **CENSUS-41** | — | Merges resume/clarify into agent checkpoint flow; overlaps `geography_clarification_resume`, graph routing. **After 41 recommended.** |
| **CENSUS-42** | 4 — Retire planner select in production | **CENSUS-40–44** | — | Demotes `select_grounded_plan`; must run when agent+validator+clarify paths own decisions. **Last graph phase.** |
| **CENSUS-43** | Follow-up: turn-1 table selection | **CENSUS-40** | — | Extends phase 1 behavior; same agent/graph surface as 40. **After 40 merges** (or stacked PR). |

### Waves (recommended)

| Wave | Tickets | Notes |
|------|---------|--------|
| **Wave 1** | CENSUS-40, CENSUS-45 | Only pair safe to develop in parallel from `main`. **40 done.** |
| **Wave 2** | CENSUS-41 | Merge CENSUS-40 first (CENSUS-45 can land anytime in wave 1–2). **41 done.** |
| **Wave 3** | **CENSUS-44** | Agent clarification on top of validator harness. **Current wave.** |
| **Wave 4** | CENSUS-42 | Remove score-rank planner from production path. |
| **Wave 5** | CENSUS-43 | Follow-up polish on turn-1 table selection. |

**Strict sequence (graph-critical path):** 40 ? 41 ? **44** ? 42. **CENSUS-45** is off the critical path. **CENSUS-43** branches from 40 outcomes.

Create worktrees from current `main`:

```powershell
cd c:\Users\johnh\Dropbox\Python\census_tool
git fetch origin
git worktree add .worktree/census-44-agent-clarification -b feat/census-44-agent-clarification origin/main
```

Optional follow-ups (same pattern from updated `main`):

```powershell
git worktree add .worktree/census-43-turn1-table-selection -b feat/census-43-turn1-table-selection origin/main
git worktree add .worktree/census-45-chroma-metadata -b feat/census-45-chroma-metadata origin/main
```

## Useful commands

```powershell
git worktree list
git worktree remove .worktree/census-44-agent-clarification   # after branch merged/abandoned
```

Open in editor: use `census_tool.code-workspace` (main + active worktree) or open `.worktree/<name>` directly.

## `.gitignore`

Do **not** add `.worktree/` to `.gitignore` unless you want to hide local worktree folders from untracked listings; worktree checkouts are never committed to `main`. This doc is the canonical layout reference in-repo.
