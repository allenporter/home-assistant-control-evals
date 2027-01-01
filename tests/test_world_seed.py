"""Unit tests for world_seed fail-fast validation and task metadata loading."""

from __future__ import annotations

import pathlib

import pytest
from homeassistant.core import HomeAssistant

from control_evals.world_seed import async_apply_world_seed, load_task_metadata


def test_load_task_metadata_rejects_duplicate_sentence(tmp_path: pathlib.Path) -> None:
    """Duplicate sentences across test blocks raise ValueError."""
    rec = tmp_path / "dup.yaml"
    rec.write_text(
        "category: test\n"
        "tests:\n"
        "  - sentences: ['Do thing']\n"
        "  - sentences: ['Do thing']\n"
    )
    with pytest.raises(ValueError, match="duplicate sentence"):
        load_task_metadata(rec, "Do thing")


def test_load_task_metadata_rejects_flat_string_response_groups(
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
        load_task_metadata(rec, "Check status")


def test_load_task_metadata_deep_merges_world_seed(tmp_path: pathlib.Path) -> None:
    """Record-level and test-level nested world_seed dicts merge recursively."""
    rec = tmp_path / "merge.yaml"
    rec.write_text(
        "category: test\n"
        "world_seed:\n"
        "  entity_settings:\n"
        "    light.a:\n"
        "      name: Lamp A\n"
        "tests:\n"
        "  - sentences: ['Test']\n"
        "    world_seed:\n"
        "      entity_settings:\n"
        "        light.a:\n"
        "          labels: ['critical']\n"
    )
    meta = load_task_metadata(rec, "Test")
    assert meta.world_seed["entity_settings"]["light.a"] == {
        "name": "Lamp A",
        "labels": ["critical"],
    }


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
