"""Unit tests for world_seed fail-fast validation and EvalTask metadata parsing."""

from __future__ import annotations

import pathlib

import pytest
from home_assistant_datasets.datasets.assist_data_loader import (
    RecordSource,
    read_record,
)
from home_assistant_datasets.datasets.assist_eval_task import (
    generate_assist_eval_tasks,
)
from homeassistant.core import HomeAssistant

from control_evals.world_seed import (
    async_apply_world_seed,
    task_metadata_from_eval_task,
)


def _load_first_task(yaml_file: pathlib.Path):
    record = read_record(yaml_file)
    record.record_source = RecordSource(record_id="test", record_path=yaml_file)
    return next(generate_assist_eval_tasks(record, count=1))


def test_task_metadata_from_eval_task_inherits_record_and_action_fields(
    tmp_path: pathlib.Path,
) -> None:
    """EvalTask.metadata preserves record- and action-level custom keys without re-parsing YAML."""
    rec = tmp_path / "sample.yaml"
    rec.write_text(
        "category: test\n"
        "task_slice: semantic_gap\n"
        "tests:\n"
        "  - sentences: ['Check status']\n"
        "    world_seed:\n"
        "      issues:\n"
        "        - domain: zwave_js\n"
        "          issue_id: fw\n"
        "    expect_tools: ['repairs__get_issues']\n"
        "    forbid_mutations: true\n"
        "    expect_response_groups:\n"
        "      - ['firmware', 'zwave']\n"
    )
    meta = task_metadata_from_eval_task(_load_first_task(rec))
    assert meta.task_slice == "semantic_gap"
    assert meta.world_seed == {"issues": [{"domain": "zwave_js", "issue_id": "fw"}]}
    assert meta.expect_tools == ["repairs__get_issues"]
    assert meta.forbid_mutations is True
    assert meta.expect_response_groups == [["firmware", "zwave"]]


def test_task_metadata_rejects_flat_string_response_groups(
    tmp_path: pathlib.Path,
) -> None:
    """Flat string list in expect_response_groups raises ValueError instead of char-splitting."""
    rec = tmp_path / "bad_groups.yaml"
    rec.write_text(
        "category: test\n"
        "tests:\n"
        "  - sentences: ['Check status']\n"
        "    expect_response_groups: ['firmware', 'backup']\n"
    )
    with pytest.raises(ValueError, match="list of strings"):
        task_metadata_from_eval_task(_load_first_task(rec))


def test_task_metadata_round_trips_require_tools(tmp_path: pathlib.Path) -> None:
    """require_tools is parsed from EvalTask.metadata and omitted from to_task_dict when empty."""
    rec = tmp_path / "req.yaml"
    rec.write_text(
        "category: test\n"
        "tests:\n"
        "  - sentences: ['Check integrations']\n"
        "    expect_tools: ['config__search_integrations']\n"
        "    require_tools: ['config__search_integrations']\n"
    )
    meta = task_metadata_from_eval_task(_load_first_task(rec))
    assert meta.require_tools == ["config__search_integrations"]
    assert meta.to_task_dict()["require_tools"] == ["config__search_integrations"]

    empty_rec = tmp_path / "no_req.yaml"
    empty_rec.write_text("category: test\ntests:\n  - sentences: ['No requirements']\n")
    empty_meta = task_metadata_from_eval_task(_load_first_task(empty_rec))
    assert empty_meta.require_tools == []
    assert "require_tools" not in empty_meta.to_task_dict()


@pytest.mark.parametrize(
    ("seed", "match"),
    [
        (
            {"entity_settings": {"light.nonexistent": {"name": "X"}}},
            "unknown entity_id",
        ),
        ({"areas": [{"name": "Den", "floor": "NoSuchFloor"}]}, "unknown floor"),
        (
            {"issues": [{"domain": "d", "issue_id": "i", "severity": "bogus"}]},
            "severity",
        ),
        ({"system_log": [{"message": "m", "level": "bogus"}]}, "invalid level"),
        ({"persons": [{"name": "Alex"}]}, "person"),
        ({"zones": [{"name": "Work", "latitude": 1.0, "longitude": 2.0}]}, "zone"),
        ({"log_levels": {"mqtt": "debug"}}, "logger"),
        ({"notifications": [{"message": "hi"}]}, "persistent_notification"),
    ],
)
async def test_apply_world_seed_fails_fast(
    hass: HomeAssistant, seed: dict, match: str
) -> None:
    """Invalid seeds or unloaded target components raise ValueError immediately."""
    with pytest.raises(ValueError, match=match):
        await async_apply_world_seed(hass, seed)
