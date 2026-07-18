"""
Memory management utility functions for the Census app
"""

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from config import RETENTION_DAYS
from src.clients import load_json_file, save_json_file
from src.domain.memory_persistence_contract import (
    CacheIndexFileV2,
    UserMemoryFileV2,
    migrate_cache_index_file,
    migrate_user_memory_file,
)
from src.domain.strict_json import JsonMap
from src.domain.time_utils import is_older_than
from src.state.workflow_plan import WorkflowPlan

logger = logging.getLogger(__name__)


def _as_json_map(value: JsonMap | dict[str, Any] | None) -> JsonMap:
    return JsonMap.model_validate(value or {})


def prune_history_by_age(
    history: list[dict[str, Any]] | list[JsonMap], retention_days: int
) -> list[JsonMap]:
    """Remove history entries older than retention_days"""
    if not history:
        return []

    pruned: list[JsonMap] = []
    for entry in history:
        try:
            entry_map = _as_json_map(entry)
            timestamp = entry_map.root.get("timestamp")
            if not is_older_than(timestamp, retention_days):
                pruned.append(entry_map)
        except Exception as e:
            logger.warning(f"Error processing history entry: {e}")
            continue

    return pruned


def prune_cache_by_age(
    cache_index: dict[str, Any] | JsonMap, retention_days: int
) -> JsonMap:
    """Remove cache entries older than retention_days and delete files"""
    if not cache_index:
        return JsonMap.model_validate({})

    entries = _as_json_map(cache_index)

    pruned_cache: dict[str, Any] = {}
    for signature, metadata in entries.root.items():
        try:
            if not isinstance(metadata, dict):
                logger.warning(f"Skipping non-object cache entry {signature}")
                continue
            timestamp = metadata.get("timestamp")
            if not is_older_than(timestamp, retention_days):
                pruned_cache[signature] = metadata
            else:
                # Delete the cached file
                file_path = metadata.get("file_path")
                if isinstance(file_path, str) and Path(file_path).exists():
                    try:
                        Path(file_path).unlink()
                        logger.info(f"Deleted old cache file: {file_path}")
                    except Exception as e:
                        logger.warning(f"Error deleting cache file {file_path}: {e}")
        except Exception as e:
            logger.warning(f"Error processing cache entry {signature}: {e}")
            continue

    return JsonMap.model_validate(pruned_cache)


def _summarize_plan(plan: WorkflowPlan | dict[str, Any] | None) -> str:
    """Build a short summary string for Track 2 workflow plans."""
    if plan is None:
        return ""

    if isinstance(plan, WorkflowPlan):
        parts: list[str] = []
        temporal_intent = plan.resolved_temporal_intent()
        if temporal_intent:
            parts.append(f"temporal={temporal_intent.mode}")
        benchmark_intent = plan.resolved_benchmark_intent()
        if benchmark_intent:
            parts.append(f"benchmark={benchmark_intent.benchmark_type}")
            if benchmark_intent.baseline_anchor_year is not None:
                parts.append(f"baseline={benchmark_intent.baseline_anchor_year}")
        if plan.comparison:
            parts.append(f"years={plan.comparison.query_years}")
        if plan.requires_clarification:
            parts.append("clarification_required")
        return "; ".join(parts)

    if plan.get("queries"):
        query_count = len(plan["queries"])
        years = [query.year for query in plan["queries"]]
        datasets = [query.dataset for query in plan["queries"]]
        return f"{query_count} queries for years {years} using {datasets}"

    return ""


def build_history_record(
    messages: list[dict[str, Any]],
    final: dict[str, Any] | JsonMap,
    intent: dict[str, Any] | JsonMap,
    geo: dict[str, Any] | JsonMap,
    plan: WorkflowPlan | dict[str, Any] | None,
    user_id: str,
) -> JsonMap:
    """Build a history record for a conversation"""

    # Get user question from last message
    user_question = ""
    if messages:
        last_message = messages[-1]
        if isinstance(last_message, dict) and "content" in last_message:
            user_question = last_message["content"]

    plan_summary = _summarize_plan(plan)

    final_map = _as_json_map(final)

    return JsonMap.model_validate(
        {
            "timestamp": pd.Timestamp.now().isoformat(),
            "user_id": user_id,
            "question": user_question,
            "intent": _as_json_map(intent).root,
            "geo": _as_json_map(geo).root,
            "plan_summary": plan_summary,
            "answer_type": final_map.root.get("type", "Unknown"),
            "success": "error" not in final_map.root,
        }
    )


def update_profile(
    profile: UserMemoryFileV2,
    intent: dict[str, Any] | JsonMap,
    geo: dict[str, Any] | JsonMap,
    final: dict[str, Any] | JsonMap,
) -> UserMemoryFileV2:
    """Update the profile with new information"""

    updated_profile = profile.model_dump(mode="json")
    intent_map = _as_json_map(intent)
    geo_map = _as_json_map(geo)
    final_map = _as_json_map(final)

    # Update default geography if this was successful
    if final_map.root and "error" not in final_map.root and geo_map.root:
        geo_name = geo_map.root.get("display_name", "Unknown")

        if geo_name:
            updated_profile["default_geo"] = geo_map.root
            updated_profile["last_geo"] = geo_name

    # Update preferred dataset if user specific terms
    if final_map.root and "error" not in final_map.root and intent_map.root:
        dataset = intent_map.root.get("dataset", "Unknown")

        if dataset:
            updated_profile["preferred_dataset"] = dataset

    # Update var_aliases if they were used
    if intent_map.root and intent_map.root.get("measures"):
        raw_measures = intent_map.root["measures"]
        measures = raw_measures if isinstance(raw_measures, list) else [raw_measures]
        var_aliases = updated_profile.get("var_aliases", {})
        if not isinstance(var_aliases, dict):
            var_aliases = {}

        for measure in measures:
            measure_key = str(measure)
            if measure_key not in var_aliases:
                # Try to find corresponding variable code from final answer
                if final_map.root and "variable" in final_map.root:
                    var_aliases[measure_key] = str(final_map.root["variable"])

        updated_profile["var_aliases"] = var_aliases

    # Update usage statistics
    if not isinstance(updated_profile.get("usage_stats"), dict):
        updated_profile["usage_stats"] = {
            "total_queries": 0,
            "success_queries": 0,
            "last_query_date": None,
        }

    updated_profile["usage_stats"]["total_queries"] += 1
    if final_map.root and "error" not in final_map.root:
        updated_profile["usage_stats"]["success_queries"] += 1
    updated_profile["usage_stats"]["last_query_date"] = pd.Timestamp.now().isoformat()
    return UserMemoryFileV2.model_validate(updated_profile)


def enforce_retention_policies(
    profile_file: Path, cache_index_file: Path, user_id: str
):
    """Enforce retention policies on profile and cache index"""

    try:
        # Load current profile and history, accepting legacy unversioned files.
        profile = migrate_user_memory_file(
            dict(load_json_file(profile_file, {}) or {}),
            fallback_user_id=user_id,
        )
        history = profile.history

        # Prune history
        pruned_history = prune_history_by_age(history, RETENTION_DAYS)

        if len(history) != len(pruned_history):
            logger.info(
                f"Pruned {len(history) - len(pruned_history)} old history entries"
            )
            profile = profile.model_copy(
                update={
                    "history": [JsonMap.model_validate(row) for row in pruned_history]
                }
            )
            save_json_file(profile_file, profile.model_dump(mode="json"))

        # Load and prune cache index
        cache_index = migrate_cache_index_file(
            dict(load_json_file(cache_index_file, {}) or {})
        )
        pruned_cache_index = JsonMap.model_validate(
            prune_cache_by_age(cache_index.entries, RETENTION_DAYS)
        )

        if len(cache_index.entries.root) != len(pruned_cache_index.root):
            logger.info(
                "Pruned "
                f"{len(cache_index.entries.root) - len(pruned_cache_index.root)} "
                "old cache entries"
            )
            save_json_file(
                cache_index_file,
                CacheIndexFileV2(
                    entries=pruned_cache_index
                ).model_dump(mode="json"),
            )

    except Exception as e:
        logger.error(f"Error enforcing retention policies for user {user_id}: {str(e)}")
