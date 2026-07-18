import json
from pathlib import Path

from src.domain.memory_persistence_contract import (
    CacheIndexFileV2,
    UserMemoryFileV2,
    cache_index_for_state,
    memory_profile_to_state_profile,
    migrate_cache_index_file,
    migrate_user_memory_file,
)
from src.domain.strict_json import JsonMap
from src.state.types import CensusState
from src.workflows.memory import memory_load_node, memory_write_node


def test_migrate_legacy_profile_blob_to_v2():
    legacy = {
        "user_id": "u1",
        "default_geo": {"display_name": "Austin, TX"},
        "history": [{"timestamp": "2024-01-01", "question": "q"}],
        "junk_extra_will_drop": True,
    }

    doc = migrate_user_memory_file(legacy, fallback_user_id="fallback")

    assert isinstance(doc, UserMemoryFileV2)
    assert doc.schema_version == 2
    assert doc.user_id == "u1"
    dumped = doc.model_dump(mode="json")
    assert dumped["schema_version"] == 2
    assert "junk_extra_will_drop" not in dumped
    assert isinstance(memory_profile_to_state_profile(doc), JsonMap)


def test_migrate_flat_cache_legacy_to_envelope_roundtrip():
    flat = {"sig_a": {"timestamp": "2030-01-01", "file_path": None}}

    doc = migrate_cache_index_file(flat)

    assert isinstance(doc, CacheIndexFileV2)
    assert doc.entries == JsonMap.model_validate(flat)
    assert isinstance(cache_index_for_state(doc), JsonMap)
    round_doc = migrate_cache_index_file(doc.model_dump(mode="json"))
    assert round_doc.entries == JsonMap.model_validate(flat)


def test_memory_load_accepts_legacy_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    memory_dir = Path("memory")
    memory_dir.mkdir()
    (memory_dir / "user_u1.json").write_text(
        json.dumps(
            {
                "user_id": "u1",
                "history": [{"timestamp": "2030-01-01", "question": "old shape"}],
            }
        ),
        encoding="utf-8",
    )
    (memory_dir / "cache_index_u1.json").write_text(
        json.dumps({"sig": {"timestamp": "2030-01-01", "file_path": None}}),
        encoding="utf-8",
    )

    result = memory_load_node(
        CensusState(
            messages=[],
            original_query=None,
            intent=None,
            geo={},
            candidates={},
            plan=None,
            artifacts={},
            final=None,
            logs=[],
            error=None,
            summary=None,
            profile={},
            history=[],
            cache_index={},
        ),
        {"configurable": {"user_id": "u1", "thread_id": "t1"}},
    )

    assert result["profile"]["schema_version"] == 2
    assert result["history"][0]["question"] == "old shape"
    assert result["cache_index"]["sig"]["file_path"] is None


def test_memory_write_persists_v2_envelopes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = CensusState(
        messages=[{"role": "user", "content": "population in Austin"}],
        original_query=None,
        intent={"dataset": "acs/acs5", "measures": ["population"]},
        geo={"display_name": "Austin, TX"},
        candidates={},
        plan=None,
        artifacts={},
        final={"type": "number", "value": "1"},
        logs=[],
        error=None,
        summary=None,
        profile={},
        history=[],
        cache_index={"sig": {"timestamp": "2030-01-01", "file_path": None}},
    )

    result = memory_write_node(
        state, {"configurable": {"user_id": "u1", "thread_id": "t1"}}
    )

    profile_doc = json.loads(Path("memory/user_u1.json").read_text(encoding="utf-8"))
    cache_doc = json.loads(
        Path("memory/cache_index_u1.json").read_text(encoding="utf-8")
    )
    assert profile_doc["schema_version"] == 2
    assert profile_doc["history"][0]["plan_summary"] == ""
    assert cache_doc["schema_version"] == 2
    assert cache_doc["entries"]["sig"]["file_path"] is None
    assert result["profile"]["schema_version"] == 2
