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
