import logging
from pathlib import Path
from typing import Any

import pandas as pd
from langchain_core.runnables import RunnableConfig

from config import RETENTION_DAYS
from src.clients import load_json_file, save_json_file
from src.domain.memory_persistence_contract import (
    CacheIndexFileV2,
    UserMemoryFileV2,
    cache_index_for_state,
    memory_profile_to_state_profile,
    migrate_cache_index_file,
    migrate_user_memory_file,
)
from src.domain.strict_json import JsonMap
from src.services import (
    build_history_record,
    enforce_retention_policies,
    prune_cache_by_age,
    prune_history_by_age,
    update_profile,
)
from src.state.types import CensusState
from src.workflows.graph_patch import CensusGraphPatch

logger = logging.getLogger(__name__)


def memory_load_node(state: CensusState, config: RunnableConfig) -> dict[str, Any]:
    """Load user profile, history, and cache index"""

    # Get user_id from config
    user_id = config.get("configurable", {}).get("user_id")

    if not user_id:
        logger.error("User ID is required")
        return CensusGraphPatch(
            error="user_id is required in config",
            logs=["memory_load: ERROR - user_id missing"],
        ).as_langgraph_update()

    logger.info(f"Loading user memory for user_id: {user_id}")

    # Initialize user memory
    memory_dir = Path("memory")
    memory_dir.mkdir(parents=True, exist_ok=True)

    # Load user profile and history
    profile_file = memory_dir / f"user_{user_id}.json"
    raw_profile = load_json_file(profile_file, {})

    # Initialize profile with defaults if empty
    if raw_profile:
        profile_doc = migrate_user_memory_file(
            dict(raw_profile), fallback_user_id=str(user_id)
        )
    else:
        profile_doc = UserMemoryFileV2(user_id=str(user_id))

    # Load and prune history
    history = profile_doc.history
    pruned_history = prune_history_by_age(history, RETENTION_DAYS)

    if len(history) != len(pruned_history):
        logger.info(f"Pruned {len(history) - len(pruned_history)} old history items")
        profile_doc = profile_doc.model_copy(update={"history": pruned_history})
        save_json_file(profile_file, profile_doc.model_dump(mode="json"))

    # Load and prune cache index
    cache_index_file = memory_dir / f"cache_index_{user_id}.json"
    raw_cache_index = load_json_file(cache_index_file, {})
    cache_index_doc = migrate_cache_index_file(dict(raw_cache_index or {}))
    pruned_cache_index = prune_cache_by_age(cache_index_doc.entries, RETENTION_DAYS)

    if len(cache_index_doc.entries.root) != len(pruned_cache_index.root):
        logger.info(
            "Pruned "
            f"{len(cache_index_doc.entries.root) - len(pruned_cache_index.root)} "
            "old cache items"
        )
        cache_index_doc = CacheIndexFileV2(entries=pruned_cache_index)
        save_json_file(cache_index_file, cache_index_doc.model_dump(mode="json"))

    log_entry = (
        f"memory_load: loaded profile for user_{user_id}, "
        f"{len(pruned_history)} history entries, "
        f"{len(pruned_cache_index.root)} cache entries"
    )

    return CensusGraphPatch(
        profile=memory_profile_to_state_profile(profile_doc),
        history=pruned_history,
        cache_index=cache_index_for_state(cache_index_doc),
        logs=[log_entry],
    ).as_langgraph_update()


def memory_write_node(state: CensusState, config: RunnableConfig) -> dict[str, Any]:
    """Write user profile, history, and cache index"""

    # Get user_id from config
    user_id = config.get("configurable", {}).get("user_id")

    if not user_id:
        logger.error("User ID is required")
        return CensusGraphPatch(
            error="user_id is required in config",
            logs=["memory_write: ERROR - user_id missing"],
        ).as_langgraph_update()

    logger.info(f"Writing user memory for user_id: {user_id}")

    # Get profile and history from state
    profile = migrate_user_memory_file(
        dict(state.profile or {}), fallback_user_id=str(user_id)
    )
    history = [JsonMap.model_validate(row) for row in state.history or []]
    cache_index = state.cache_index or {}
    messages = state.messages or []
    intent = state.intent or {}
    geo = state.geo or {}
    plan = state.plan or {}
    final = state.final or {}

    # Initialize memory directory
    memory_dir = Path("memory")
    memory_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 1. Build history record for this conversation
        if messages and final:
            history_record = build_history_record(
                messages, final, intent, geo, plan, user_id
            )
            history.append(history_record)

        # 2. Update profile with latest intent and geo
        updated_profile = update_profile(profile, intent, geo, final)

        # 3. Save profile and history
        profile_file = memory_dir / f"user_{user_id}.json"
        updated_profile = updated_profile.model_copy(
            update={
                "history": history,
                "user_id": str(user_id),
                "last_updated": pd.Timestamp.now().isoformat(),
            }
        )
        profile_out = UserMemoryFileV2.model_validate(updated_profile)

        save_success = save_json_file(profile_file, profile_out.model_dump(mode="json"))
        if not save_success:
            logger.error(f"Failed to save profile for user_{user_id}")
            return CensusGraphPatch(
                error="failed to save profile",
                logs=["memory_write: ERROR - failed to save profile"],
            ).as_langgraph_update()

        # 4. Save cache index
        cache_index_file = memory_dir / f"cache_index_{user_id}.json"
        cache_index_out = CacheIndexFileV2(entries=JsonMap.model_validate(cache_index))
        cache_success = save_json_file(
            cache_index_file, cache_index_out.model_dump(mode="json")
        )
        if not cache_success:
            logger.error(f"Failed to save cache index for user_{user_id}")
            return CensusGraphPatch(
                error="failed to save cache index",
                logs=["memory_write: ERROR - failed to save cache index"],
            ).as_langgraph_update()

        # 5. Enforce retention policies
        enforce_retention_policies(profile_file, cache_index_file, user_id)

        log_entry = (
            f"memory_write: saved profile and {len(history)} "
            f"history entries for user_{user_id}"
        )

        return CensusGraphPatch(
            profile=memory_profile_to_state_profile(profile_out),
            cache_index=cache_index_for_state(cache_index_out),
            logs=[log_entry],
        ).as_langgraph_update()

    except Exception as e:
        logger.error(f"Error writing memory for user {user_id}: {str(e)}")
        return CensusGraphPatch(
            error=f"Error writing memory: {str(e)}",
            logs=[f"memory_write: ERROR - {str(e)}"],
        ).as_langgraph_update()
