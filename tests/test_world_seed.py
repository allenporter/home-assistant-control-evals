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
from homeassistant.setup import async_setup_component

from control_evals.world_seed import (
    async_apply_world_seed,
    task_metadata_from_eval_task,
)
from control_evals.world_seed_runtime import expand_automation_entries
from control_evals.yaml_config import init_isolated_config_dir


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


def test_task_metadata_round_trips_forbid_tools(tmp_path: pathlib.Path) -> None:
    """forbid_tools is parsed from EvalTask.metadata and omitted from to_task_dict when empty."""
    rec = tmp_path / "forbid.yaml"
    rec.write_text(
        "category: test\n"
        "tests:\n"
        "  - sentences: ['Turn on the lamp']\n"
        "    forbid_tools: ['search', 'execute']\n"
    )
    meta = task_metadata_from_eval_task(_load_first_task(rec))
    assert meta.forbid_tools == ["search", "execute"]
    assert meta.to_task_dict()["forbid_tools"] == ["search", "execute"]

    empty_rec = tmp_path / "no_forbid.yaml"
    empty_rec.write_text("category: test\ntests:\n  - sentences: ['No forbids']\n")
    empty_meta = task_metadata_from_eval_task(_load_first_task(empty_rec))
    assert empty_meta.forbid_tools == []
    assert "forbid_tools" not in empty_meta.to_task_dict()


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


def test_expand_automation_entries_preserves_jinja_braces() -> None:
    """Repeat templates substitute only {i}/{i:<fmt>} and leave Jinja {{ }} intact."""
    expanded = expand_automation_entries(
        [
            {"id": "explicit", "alias": "Explicit"},
            {
                "repeat": 2,
                "template": {
                    "id": "filler_{i:02d}",
                    "alias": "Filler {i}",
                    "actions": [
                        {
                            "action": "notify.test",
                            "data": {
                                "message": "Auto {i}: {{ trigger.id }} {{i}}",
                            },
                        }
                    ],
                },
            },
        ]
    )
    assert [item["id"] for item in expanded] == ["explicit", "filler_01", "filler_02"]
    assert (
        expanded[1]["actions"][0]["data"]["message"] == "Auto 1: {{ trigger.id }} {{i}}"
    )
    assert (
        expanded[2]["actions"][0]["data"]["message"] == "Auto 2: {{ trigger.id }} {{i}}"
    )


@pytest.mark.parametrize(
    ("raw_items", "match"),
    [
        ([{"repeat": 0, "template": {}}], "positive integer"),
        ([{"repeat": True, "template": {}}], "positive integer"),
        ([{"repeat": 2, "template": {}, "extra": 1}], "only 'repeat' and 'template'"),
    ],
)
def test_expand_automation_entries_rejects_invalid_repeat(
    raw_items: list, match: str
) -> None:
    """Malformed repeat blocks raise ValueError."""
    with pytest.raises(ValueError, match=match):
        expand_automation_entries(raw_items)


def test_expand_automation_entries_rejects_non_mapping_template() -> None:
    """Non-mapping repeat template raises TypeError."""
    with pytest.raises(TypeError, match="must be a mapping"):
        expand_automation_entries([{"repeat": 2, "template": "bad"}])


@pytest.mark.parametrize(
    ("content", "match"),
    [
        (
            "automation: []\nscript: !include scripts.yaml\nscene: !include scenes.yaml\n",
            "automation: !include automations.yaml",
        ),
        (
            "# automation: !include automations.yaml\nscript: !include scripts.yaml\nscene: !include scenes.yaml\n",
            "automation: !include automations.yaml",
        ),
        (
            "automation: !include other.yaml\nscript: !include scripts.yaml\nscene: !include scenes.yaml\n",
            "automation: !include automations.yaml",
        ),
    ],
)
def test_init_isolated_config_dir_validates_includes(
    tmp_path: pathlib.Path, content: str, match: str
) -> None:
    """Existing configuration.yaml must contain exact !include directives without writing stubs."""
    (tmp_path / "configuration.yaml").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        init_isolated_config_dir(tmp_path)
    assert not (tmp_path / "automations.yaml").exists()


@pytest.mark.parametrize(
    ("seed", "match"),
    [
        ({"automations": [{"id": "a", "alias": "A"}]}, "automation"),
        ({"scripts": {"s": {"alias": "S", "sequence": []}}}, "script"),
        ({"scenes": [{"id": "sc", "name": "Sc", "entities": {}}]}, "scene"),
        ({"traces": [{"domain": "automation", "item_id": "a"}]}, "trace"),
        (
            {"config_entries": [{"domain": "group", "title": "G", "setup": True}]},
            "not loaded",
        ),
        (
            {"flows_in_progress": [{"domain": "hue", "source": "user"}]},
            "invalid source",
        ),
        (
            {"flows_in_progress": [{"domain": "hue", "source": "reconfigure"}]},
            "invalid source",
        ),
        ({"flows_in_progress": [{"source": "reauth"}]}, "domain"),
        ({"users": [{"is_admin": True}]}, "name"),
        ({"users": [{"name": "Disabled Owner", "is_active": False}]}, "owner"),
    ],
)
async def test_apply_world_seed_runtime_fails_fast(
    hass: HomeAssistant, seed: dict, match: str
) -> None:
    """New runtime seeders fail fast on invalid schemas or unloaded components."""
    with pytest.raises(ValueError, match=match):
        await async_apply_world_seed(hass, seed)


@pytest.mark.parametrize(
    ("seed", "match"),
    [
        (
            {
                "automations": [
                    {"id": "dup", "alias": "A", "triggers": [], "actions": []},
                    {"id": "dup", "alias": "B", "triggers": [], "actions": []},
                ]
            },
            "duplicate id",
        ),
        (
            {"scripts": {"reload": {"alias": "Bad", "sequence": []}}},
            "invalid script_id",
        ),
        (
            {"scripts": {"Not-A-Slug": {"alias": "Bad", "sequence": []}}},
            "invalid script_id",
        ),
        (
            {
                "traces": [
                    {
                        "domain": "automation",
                        "item_id": "a",
                        "steps": [],
                        "trace": {},
                    }
                ]
            },
            "both 'steps' and 'trace'",
        ),
        (
            {"traces": [{"domain": "automation", "item_id": "a", "run_id": "12"}]},
            "at least 4 characters",
        ),
        (
            {
                "flows_in_progress": [
                    {"domain": "hue", "source": "reauth", "entry_title": "Missing"}
                ]
            },
            "matched 0 entries",
        ),
    ],
)
async def test_seed_validation_for_loaded_components(
    hass: HomeAssistant, tmp_path: pathlib.Path, seed: dict, match: str
) -> None:
    """Seeders reject invalid script IDs, duplicate IDs, bad traces, and ambiguous flows."""
    init_isolated_config_dir(tmp_path)
    hass.config.config_dir = str(tmp_path)
    for comp in ("automation", "script", "scene", "trace"):
        assert await async_setup_component(hass, comp, {})
    await hass.async_block_till_done()

    with pytest.raises(ValueError, match=match):
        await async_apply_world_seed(hass, seed)
