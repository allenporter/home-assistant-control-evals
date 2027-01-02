"""Unit tests for WorldDiffFixture against real Home Assistant registries."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import label_registry as lr
from pytest_homeassistant.common import MockConfigEntry

from control_evals.world_diff import WorldDiffFixture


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
