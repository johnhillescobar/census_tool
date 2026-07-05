# Plan 01 — Typed Contracts

## Goal
Define and validate all typed contract models that every other plan
builds against. This is the ground truth file. Nothing else is
implemented in this plan.

## Deliverable
One new file: `src/domain/contracts.py`

No other files are created or modified.

## Models to define

### 1. GeographyLevel (enum)
Promote from `src/tools/geography_schemas.py`.
No changes to values — reuse as-is.

### 2. CensusDataset (enum)
The valid dataset paths the Census API accepts.
Examples: `acs/acs5`, `acs/acs5/subject`, `acs/acs5/profile`,
`acs/acs5/cprofile`, `acs/acs1`, `acs/acs1/profile`.
Promote from `src/domain/comparison_plan.py` CensusDataset Literal —
convert to a proper enum.

### 3. TemporalMode (enum)
Plan 1 scope only: `point_in_time`, `range`.
Do NOT include: rolling, multi_period_compare, latest_available.
Those are future plans.

### 4. MissingYearPolicy (enum)
Promote from `src/domain/temporal_contract.py` as-is:
`skip_with_note`, `fail_closed`.

### 5. TemporalIntent
Promote from `src/domain/temporal_contract.py`.
Restrict `mode` field to Plan 1 TemporalMode only.
Keep existing model_validator logic for point_in_time and range.
Drop validators for modes not included in Plan 1.

### 6. GeographyResolution
New model. Represents a fully resolved geography ready to build
a Census API request from.

Fields:
- `target_level: GeographyLevel` — the level being requested
  (e.g. tract, county, state)
- `for_value: str` — the value for the `for=` clause
  (e.g. `"*"` for all, or a specific code like `"043"`)
- `in_clause: dict[str, str]` — ordered parent chain as
  `{geo_token: code}` pairs, e.g.
  `{"state": "17", "county": "043"}`
  Empty dict when target is nation or standalone state.
- `display_name: str` — human readable, e.g.
  "DuPage County, IL — Census Tracts"
- `requires_parent_call: bool` — True when the question requires
  both the target-level data AND an aggregate at the parent level
  (e.g. tract-level data plus county median for comparison).
  False for simple single-level queries.

Validation rules:
- `in_clause` must be empty when `target_level` is `state` or
  higher (nation, region, division).
- `in_clause` must contain at least `state` when `target_level`
  is `county`, `place`, or `tract`.
- `in_clause` must contain both `state` and `county` when
  `target_level` is `tract` or `block_group`.

### 7. CensusAPICall
Represents one atomic Census API call. The execution runner
iterates over a list of these.

Fields:
- `year: int` — must be between 2009 and 2023 inclusive
- `dataset: CensusDataset`
- `variables: list[str]` — at least one variable required.
  Always includes `"NAME"` and `"GEO_ID"`.
- `geography: GeographyResolution`
- `purpose: str` — human readable label for what this call
  fetches, used in PDF provenance section.
  Examples: `"tract_level_2022"`, `"county_aggregate_2022"`,
  `"time_series_2018"`, `"time_series_2019"`

Validation rules:
- `variables` list must not be empty.
- `"NAME"` must be present in `variables`.
- `year` must be between 2009 and 2023.

### 8. ExecutionPlan
The complete plan for executing a user question. Produced by the
LLM step. Validated before execution begins.

Fields:
- `calls: list[CensusAPICall]` — ordered, at least one required.
  For multi-year queries, one call per year.
  For parent-aggregate queries, the parent call comes last.
- `temporal: TemporalIntent | None` — None for single-year
  queries, populated for range queries.
- `analysis_required: bool` — True when the question asks for
  differences, rankings, trends, or comparisons across results.
- `analysis_type: Literal["difference", "trend", "rank"] | None`
  — required when analysis_required is True, None otherwise.
- `join_key: str | None` — the field to join results on when
  multiple calls produce data that must be combined.
  Example: `"GEO_ID"` for joining tract and county results.
  None when calls are independent (time series).

Validation rules:
- `calls` must not be empty.
- When `analysis_required` is True, `analysis_type` must be set.
- When `analysis_required` is False, `analysis_type` must be None.
- When `temporal` is set with mode `range`, `calls` must contain
  one call per year in the range (start_year to end_year
  inclusive).
- When any call has `requires_parent_call=True`, the list must
  contain a corresponding parent-level call.

### 9. CensusAPIResponse
Represents the validated response from one CensusAPICall.
Mirrors the structure from the notebook `CensusApiResponse` —
promote and extend.

Fields:
- `call: CensusAPICall` — the call that produced this response
- `headers: list[str]` — column names from first row of API
  response
- `rows: list[list[str]]` — data rows
- `url: str` — the exact URL used for this call. Stored for
  PDF provenance section.
- `success: bool`
- `error: str | None` — None when success is True

Class methods:
- `from_api_payload(raw: list, call: CensusAPICall, url: str)`
  — validates shape, returns instance
- `to_records() -> list[dict]` — rows as list of dicts keyed
  by header. Used by analysis and output tools.

### 10. ExecutionResult
The complete result of executing an ExecutionPlan.

Fields:
- `plan: ExecutionPlan` — the plan that was executed
- `responses: list[CensusAPIResponse]` — one per call,
  in same order as plan.calls
- `provenance_verified: bool` — True when every call in the
  plan has a corresponding successful response.

### 11. CensusData
Promote from `src/agents/census_query_agent.py` as-is.
Keep `success`, `data`, `variables` fields unchanged.
This is the legacy output shape — kept for backward
compatibility with existing output tools during transition.

### 12. AgentOutput
Promote from `src/agents/census_query_agent.py` as-is.
Fields: `census_data`, `data_summary`, `reasoning_trace`,
`answer_text`, `charts_needed`, `tables_needed`, `footnotes`.
No changes to field definitions.

---

## Out of scope
- No tool changes
- No agent changes
- No workflow changes
- No graph changes
- No LLM calls
- No Census API calls
- No file I/O
- Do NOT modify any existing file

---

## Dependencies
None. This is Plan 01.

---

## Acceptance criteria

### Gate 1 — Code quality
```bash
uv run ruff check src/domain/contracts.py
uv run ruff format --check src/domain/contracts.py
```
Both pass clean with zero warnings.

### Gate 2 — Unit tests
```bash
uv run pytest app_test_scripts/test_plan_01_contracts.py -v
```

Tests must cover:
- GeographyResolution rejects missing `state` in `in_clause`
  when `target_level` is `county`
- GeographyResolution rejects missing `county` in `in_clause`
  when `target_level` is `tract`
- GeographyResolution accepts empty `in_clause` when
  `target_level` is `state`
- CensusAPICall rejects year outside 2009-2023
- CensusAPICall rejects `variables` list missing `"NAME"`
- CensusAPICall rejects empty `variables`
- ExecutionPlan rejects empty `calls`
- ExecutionPlan rejects `analysis_type=None` when
  `analysis_required=True`
- ExecutionPlan rejects `analysis_type` set when
  `analysis_required=False`
- ExecutionPlan rejects range temporal with wrong call count
- CensusAPIResponse.from_api_payload validates shape correctly
- CensusAPIResponse.to_records returns correct dict structure
- TemporalIntent rejects `point_in_time` without `anchor_year`
- TemporalIntent rejects `range` without `start_year`/`end_year`
- TemporalIntent rejects `range` where `start_year > end_year`

Minimum 15 tests. All must pass.

### Gate 3 — End to end smoke test
Not applicable for Plan 01. No execution path exists yet.
Mark as: `DEFERRED to Plan 05`.

---

## Notes for reviewer
Before implementation begins, share the proposed model
definitions for review. Do not write implementation code
until models are approved.
