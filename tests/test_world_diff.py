"""Unit tests for WorldDiffFixture against real Home Assistant registries."""

import pathlib

import pytest
import yaml
from home_assistant_datasets.yaml_loaders import yaml_dump
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import label_registry as lr
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from control_evals.world_diff import WorldDiffFixture, _diff_registry
from control_evals.yaml_config import init_isolated_config_dir


def test_diff_requires_baseline(hass: HomeAssistant) -> None:
    """Calling diff() before capture_baseline() raises ValueError."""
    fixture = WorldDiffFixture(hass)
    with pytest.raises(ValueError, match="capture_baseline"):
        fixture.diff()


def test_noop_produces_empty_diff(hass: HomeAssistant) -> None:
    """Unmodified registries produce an empty WorldDiff."""
    fixture = WorldDiffFixture(hass)
    fixture.capture_baseline()
    diff = fixture.diff()
    assert diff.is_empty
    assert diff.to_dict() == {}


def test_area_floor_label_mutations(hass: HomeAssistant) -> None:
    """Area, floor, and label additions, updates, and removals are captured."""
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    label_reg = lr.async_get(hass)

    existing_area = area_reg.async_create("Garage")
    removed_area = area_reg.async_create("Old Shed")

    fixture = WorldDiffFixture(hass)
    fixture.capture_baseline()

    floor = floor_reg.async_create("Upstairs", level=1)
    label = label_reg.async_create("Night Mode", color="indigo")
    new_area = area_reg.async_create("Studio", floor_id=floor.floor_id)
    area_reg.async_update(existing_area.id, labels={label.label_id})
    area_reg.async_delete(removed_area.id)

    diff = fixture.diff()
    assert not diff.is_empty

    assert floor.floor_id in diff.floors.added
    assert diff.floors.added[floor.floor_id]["name"] == "Upstairs"
    assert diff.floors.added[floor.floor_id]["level"] == 1

    assert label.label_id in diff.labels.added
    assert diff.labels.added[label.label_id]["name"] == "Night Mode"

    assert new_area.id in diff.areas.added
    assert diff.areas.added[new_area.id]["floor_id"] == floor.floor_id
    assert removed_area.id in diff.areas.removed
    assert diff.areas.updated[existing_area.id]["labels"] == {
        "before": [],
        "after": [label.label_id],
    }

    serialized = diff.to_dict()
    assert set(serialized.keys()) == {"areas", "floors", "labels"}


def test_entity_and_device_registry_mutations(hass: HomeAssistant) -> None:
    """Entity and device updates (area/label assignment) are captured."""
    area_reg = ar.async_get(hass)
    label_reg = lr.async_get(hass)
    device_reg = dr.async_get(hass)
    entity_reg = er.async_get(hass)

    entry = MockConfigEntry(domain="test")
    entry.add_to_hass(hass)
    office = area_reg.async_create("Office")
    label = label_reg.async_create("Critical")
    device = device_reg.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("test", "dev_1")},
        name="Desk Lamp",
    )
    entity = entity_reg.async_get_or_create(
        "light", "test", "desk_lamp", config_entry=entry, device_id=device.id
    )

    fixture = WorldDiffFixture(hass)
    fixture.capture_baseline()

    device_reg.async_update_device(device.id, area_id=office.id)
    entity_reg.async_update_entity(
        entity.entity_id,
        name="Primary Desk Lamp",
        labels={label.label_id},
    )

    diff = fixture.diff()
    assert diff.devices.updated[device.id]["area_id"] == {
        "before": None,
        "after": office.id,
    }
    assert diff.entities.updated[entity.entity_id]["name"] == {
        "before": None,
        "after": "Primary Desk Lamp",
    }
    assert diff.entities.updated[entity.entity_id]["labels"] == {
        "before": [],
        "after": [label.label_id],
    }


async def test_admin_world_state_mutations(hass: HomeAssistant) -> None:
    """Admin state diffs capture issues, core config, log levels, persons, zones, exposure."""
    from homeassistant.components.homeassistant.exposed_entities import (
        async_expose_entity,
    )
    from homeassistant.components.logger.helpers import (
        DATA_LOGGER,
        LoggerSetting,
        LogPersistance,
        LogSettingsType,
    )
    from homeassistant.components.person import DATA_PERSON
    from homeassistant.components.zone.const import DATA_ZONE
    from homeassistant.config_entries import ConfigEntryDisabler
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.setup import async_setup_component

    for comp in (
        "homeassistant",
        "logger",
        "person",
        "zone",
        "repairs",
        "persistent_notification",
    ):
        assert await async_setup_component(hass, comp, {comp: {}})

    from homeassistant.components import persistent_notification

    persistent_notification.async_create(
        hass, "Backup failed", title="Backup", notification_id="backup_warn"
    )

    entry = MockConfigEntry(domain="met", title="Weather Station")
    entry.add_to_hass(hass)
    ir.async_create_issue(
        hass,
        "legacy_yaml",
        "deprecated_config",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="deprecated_config",
    )
    entity_reg = er.async_get(hass)
    lock_entity = entity_reg.async_get_or_create(
        "lock", "test", "front_door", config_entry=entry
    )
    async_expose_entity(hass, "conversation", lock_entity.entity_id, True)

    fixture = WorldDiffFixture(hass)
    fixture.capture_baseline()

    await hass.config.async_update(location_name="Cedar Cottage")
    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    ir.async_ignore_issue(hass, "legacy_yaml", "deprecated_config", True)
    async_expose_entity(hass, "conversation", lock_entity.entity_id, False)
    await hass.data[DATA_LOGGER].settings.async_update(
        hass,
        "mqtt",
        LoggerSetting(
            level="DEBUG",
            persistence=LogPersistance.NONE,
            type=LogSettingsType.INTEGRATION,
        ),
    )
    await hass.data[DATA_PERSON].storage_collection.async_create_item(
        {"name": "Alex", "user_id": None}
    )
    await hass.data[DATA_ZONE].storage_collection.async_create_item(
        {"name": "Work", "latitude": 37.422, "longitude": -122.0841, "radius": 150.0}
    )
    persistent_notification.async_dismiss(hass, "backup_warn")

    diff = fixture.diff()
    assert diff.core_config.updated["core"]["location_name"]["after"] == "Cedar Cottage"
    assert diff.config_entries.updated[entry.entry_id]["disabled_by"]["after"] == "user"
    assert (
        diff.issues.updated["legacy_yaml:deprecated_config"]["dismissed_version"][
            "after"
        ]
        is not None
    )
    assert (
        diff.exposed_entities.updated[lock_entity.entity_id]["conversation"]["after"]
        is False
    )
    assert diff.log_levels.added["mqtt"]["level"] == "debug"
    assert any(p["name"] == "Alex" for p in diff.persons.added.values())
    assert any(z["name"] == "Work" for z in diff.zones.added.values())
    assert "backup_warn" in diff.notifications.removed


def test_config_entry_options_diff_and_yaml_normalization(hass: HomeAssistant) -> None:
    """config_entries snapshots normalize nested options and capture updates cleanly."""
    from enum import IntEnum, StrEnum
    from types import MappingProxyType

    import yaml

    class Mode(StrEnum):
        FAST = "fast"

    class Priority(IntEnum):
        HIGH = 1

    nested = MappingProxyType(
        {
            "mode": Mode.FAST,
            "priority": Priority.HIGH,
            "tags": frozenset({"b", "a"}),
            "mixed": {1, "a", None},
            "pair": ("x", "y"),
        }
    )
    expected_nested = {
        "mode": "fast",
        "priority": 1,
        "tags": ["a", "b"],
        "mixed": [None, 1, "a"],
        "pair": ["x", "y"],
    }

    entry = MockConfigEntry(
        domain="group",
        title="Downstairs lights",
        options={
            "entities": ["light.kitchen", "light.living_room"],
            "nested": nested,
        },
    )
    entry.add_to_hass(hass)

    fixture = WorldDiffFixture(hass)
    fixture.capture_baseline()

    hass.config_entries.async_update_entry(
        entry,
        options={
            "entities": [
                "light.kitchen",
                "light.living_room",
                "light.office_desk_lamp",
            ],
            "nested": nested,
        },
    )

    diff = fixture.diff()
    assert diff.config_entries.updated[entry.entry_id]["options"] == {
        "before": {
            "entities": ["light.kitchen", "light.living_room"],
            "nested": expected_nested,
        },
        "after": {
            "entities": [
                "light.kitchen",
                "light.living_room",
                "light.office_desk_lamp",
            ],
            "nested": expected_nested,
        },
    }
    serialized = diff.to_dict()
    assert yaml.safe_load(yaml.safe_dump(serialized)) == serialized


def test_bool_vs_int_update_is_not_dropped() -> None:
    """_diff_registry treats bool and int as distinct values (True != 1)."""
    diff = _diff_registry({"k": {"val": 1}}, {"k": {"val": True}})
    assert diff.updated["k"]["val"] == {"before": 1, "after": True}

    nested_diff = _diff_registry(
        {"k": {"nested": [0]}},
        {"k": {"nested": [False]}},
    )
    assert nested_diff.updated["k"]["nested"] == {
        "before": [0],
        "after": [False],
    }


async def test_async_diff_requires_matching_baseline_mode(hass: HomeAssistant) -> None:
    """Mixing sync and async baseline/diff calls fails fast with ValueError."""
    fixture = WorldDiffFixture(hass)
    with pytest.raises(ValueError, match="async_capture_baseline"):
        await fixture.async_diff()

    fixture.capture_baseline()
    with pytest.raises(ValueError, match="async_capture_baseline"):
        await fixture.async_diff()

    await fixture.async_capture_baseline()
    with pytest.raises(ValueError, match="async_diff"):
        fixture.diff()


async def test_async_snapshot_yaml_buckets_and_safe_dump(
    hass: HomeAssistant,
    tmp_path: pathlib.Path,
) -> None:
    """Async diffs capture automations/scripts/scenes and normalize annotatedyaml."""
    init_isolated_config_dir(tmp_path)
    hass.config.config_dir = str(tmp_path)
    for comp in ("automation", "script", "scene"):
        assert await async_setup_component(hass, comp, {})
    await hass.async_block_till_done()

    (tmp_path / "automations.yaml").write_text(
        "- id: old_auto\n"
        "  alias: Old Auto\n"
        "  triggers:\n"
        "    - trigger: time\n"
        "      at: '23:00:00'\n"
        "  actions: []\n",
        encoding="utf-8",
    )
    (tmp_path / "scripts.yaml").write_text(
        "old_script:\n  alias: Old Script\n  sequence: []\n",
        encoding="utf-8",
    )
    (tmp_path / "scenes.yaml").write_text(
        "- id: reading\n"
        "  name: Reading\n"
        "  entities:\n"
        "    light.lamp:\n"
        "      state: 'on'\n"
        "      brightness: 102\n",
        encoding="utf-8",
    )

    fixture = WorldDiffFixture(hass)
    await fixture.async_capture_baseline()

    (tmp_path / "automations.yaml").write_text(
        "- id: new_auto\n"
        "  alias: New Auto\n"
        "  triggers:\n"
        "    - trigger: time\n"
        "      at: '23:00:00'\n"
        "  actions: []\n",
        encoding="utf-8",
    )
    (tmp_path / "scripts.yaml").write_text(
        "old_script:\n  alias: Updated Script\n  sequence: []\n",
        encoding="utf-8",
    )
    (tmp_path / "scenes.yaml").write_text(
        "- id: reading\n"
        "  name: Reading\n"
        "  entities:\n"
        "    light.lamp:\n"
        "      state: 'on'\n"
        "      brightness_pct: 40\n",
        encoding="utf-8",
    )

    diff = await fixture.async_diff()
    assert list(diff.automations.added) == ["new_auto"]
    assert list(diff.automations.removed) == ["old_auto"]
    assert diff.scripts.updated["old_script"]["alias"] == {
        "before": "Old Script",
        "after": "Updated Script",
    }
    assert diff.scripts.identities["old_script"] == {"alias": "Updated Script"}
    assert diff.scenes.updated["reading"]["entities"] == {
        "before": {"light.lamp": {"state": "on", "brightness": 102}},
        "after": {"light.lamp": {"state": "on", "brightness_pct": 40}},
    }
    assert diff.scenes.identities["reading"] == {"name": "Reading"}

    serialized = diff.to_dict()
    dumped = yaml_dump(serialized)
    assert yaml.safe_load(dumped) == serialized


async def test_async_snapshot_rejects_missing_and_duplicate_yaml_ids(
    hass: HomeAssistant,
    tmp_path: pathlib.Path,
) -> None:
    """Missing or duplicate IDs in automations.yaml raise ValueError."""
    init_isolated_config_dir(tmp_path)
    hass.config.config_dir = str(tmp_path)
    assert await async_setup_component(hass, "automation", {})

    fixture = WorldDiffFixture(hass)
    await fixture.async_capture_baseline()

    (tmp_path / "automations.yaml").write_text(
        "- alias: No ID\n  triggers: []\n  actions: []\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing an 'id'"):
        await fixture.async_diff()

    (tmp_path / "automations.yaml").write_text(
        "- id: dup\n  alias: First\n- id: dup\n  alias: Second\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate id"):
        await fixture.async_diff()


async def test_async_snapshot_ignores_unloaded_yaml_components(
    hass: HomeAssistant,
    tmp_path: pathlib.Path,
) -> None:
    """Unloaded automation/script/scene components yield empty buckets."""
    init_isolated_config_dir(tmp_path)
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "automations.yaml").write_text("not a list\n", encoding="utf-8")

    fixture = WorldDiffFixture(hass)
    snap = await fixture.async_capture_baseline()
    assert snap.automations == {}
    assert snap.scripts == {}
    assert snap.scenes == {}
