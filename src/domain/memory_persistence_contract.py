"""Versioned JSON envelopes for user memory and cache persistence."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.strict_json import JsonMap, empty_json_map

CURRENT_USER_MEMORY_SCHEMA_VERSION: Literal[2] = 2
CURRENT_CACHE_INDEX_SCHEMA_VERSION: Literal[2] = 2


class UserMemoryFileV2(BaseModel):
    """Canonical on-disk ``user_<id>.json`` profile envelope."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[2] = 2
    user_id: str
    default_geo: JsonMap = Field(default_factory=empty_json_map)
    preferred_dataset: str = "acs/acs5"
    default_year_range: list[int] = Field(default_factory=lambda: [2012, 2023])
    preferred_level: str = "place"
    var_aliases: dict[str, str] = Field(default_factory=dict)
    last_geo: str | None = None
    usage_stats: JsonMap | None = None
    history: list[JsonMap] = Field(default_factory=list)
    last_updated: str | None = None


class CacheIndexFileV2(BaseModel):
    """Canonical on-disk ``cache_index_<user>.json`` envelope."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[2] = 2
    entries: JsonMap = Field(default_factory=empty_json_map)


def migrate_user_memory_file(
    raw: dict[str, Any], *, fallback_user_id: str
) -> UserMemoryFileV2:
    """Accept legacy unversioned profile JSON and return the V2 envelope."""
    if raw.get("schema_version") == CURRENT_USER_MEMORY_SCHEMA_VERSION:
        return UserMemoryFileV2.model_validate(raw)

    history_rows: list[JsonMap] = []
    for row in raw.get("history") or []:
        history_rows.append(JsonMap.model_validate(row))

    usage_raw = raw.get("usage_stats")
    usage_stats = JsonMap.model_validate(usage_raw) if isinstance(usage_raw, dict) else None

    return UserMemoryFileV2(
        user_id=str(raw.get("user_id") or fallback_user_id),
        default_geo=JsonMap.model_validate(raw.get("default_geo") or {}),
        preferred_dataset=str(raw.get("preferred_dataset") or "acs/acs5"),
        default_year_range=list(raw.get("default_year_range") or [2012, 2023]),
        preferred_level=str(raw.get("preferred_level") or "place"),
        var_aliases=dict(raw.get("var_aliases") or {}),
        last_geo=raw.get("last_geo"),
        usage_stats=usage_stats,
        history=history_rows,
        last_updated=raw.get("last_updated"),
    )


def migrate_cache_index_file(raw: dict[str, Any]) -> CacheIndexFileV2:
    """Accept legacy flat cache-index JSON and return the V2 envelope."""
    if raw.get("schema_version") == CURRENT_CACHE_INDEX_SCHEMA_VERSION:
        return CacheIndexFileV2.model_validate(raw)

    legacy_entries = dict(raw)
    legacy_entries.pop("schema_version", None)
    legacy_entries.pop("entries", None)
    return CacheIndexFileV2(entries=JsonMap.model_validate(legacy_entries))


def memory_profile_to_state_profile(doc: UserMemoryFileV2) -> JsonMap:
    """Prepare a typed profile map for the LangGraph boundary patch."""
    return JsonMap.model_validate(doc.model_dump(mode="json"))


def cache_index_for_state(doc: CacheIndexFileV2) -> JsonMap:
    """Prepare a typed flat cache-index map for the LangGraph boundary patch."""
    return doc.entries.model_copy()
