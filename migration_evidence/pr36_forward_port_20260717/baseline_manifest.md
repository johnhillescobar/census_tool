# PR #36 Forward-Port Manifest

Date: 2026-07-17
Branch sequence:

- `pr36-forward-port/pr0-hygiene`
- `pr36-forward-port/pr1-census-boundary`
- `pr36-forward-port/pr2-typed-state`
- `pr36-forward-port/pr3-rendering`
- `pr36-forward-port/pr4-memory`
- `pr36-forward-port/pr5-tooling-docs`

## Decision

PR `#36` is superseded by this selective forward-port sequence. Do not merge PR
`#36` directly into `main`.

## Why

PR #36 contained useful boundary-hardening work, but it also mixed several
concerns into one broad branch. The forward-port keeps the useful pieces while
preserving the current `main` architecture:

- strict Census client/tool contracts
- typed graph patch boundary
- typed rendering and presentation artifacts
- versioned memory persistence
- explicit CI/documentation gates

## Deferred From PR #36

- `pyarrow` / Parquet support is intentionally not forward-ported. Treat it as
  a separate dependency and export-contract decision.
- Full-project mypy is not enabled yet. A trial run currently reaches legacy
  modules and untyped third-party imports; keep type checking incremental until
  those scopes are ready.

## Required Gates

```bash
uv run ruff check <forward-port allowlist from .github/workflows/ci.yml>
uv run pytest app_test_scripts/ -m "not integration" -q
uv run pytest app_test_scripts/test_track2_graph_invoke.py -q
```

## Latest Local Evidence

- PR 4 memory checkpoint: `272 passed, 10 deselected`
- Graph smoke: `1 passed`
- Ruff on PR 4 touched files: all checks passed
