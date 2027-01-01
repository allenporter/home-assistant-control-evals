"""Before/after snapshot and diff fixture for Home Assistant registries.

Captures mutations across Home Assistant's area, floor, label, entity, and
device registries so control and tool-search evaluations can assert both
expected registry changes and zero unintended side effects.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import label_registry as lr

__all__ = [
    "RegistryDiff",
    "WorldDiff",
    "WorldDiffFixture",
    "WorldSnapshot",
]


@dataclass(frozen=True)
class RegistryDiff:
    """Changes observed within a single Home Assistant registry."""

    added: dict[str, dict[str, Any]] = field(default_factory=dict)
    removed: dict[str, dict[str, Any]] = field(default_factory=dict)
    updated: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        """Return True when no entries were added, removed, or updated."""
        return not (self.added or self.removed or self.updated)

    def to_dict(self) -> dict[str, Any]:
        """Serialize non-empty diff buckets to plain YAML/JSON-safe dicts."""
        result: dict[str, Any] = {}
        if self.added:
            result["added"] = self.added
        if self.removed:
            result["removed"] = self.removed
        if self.updated:
            result["updated"] = self.updated
        return result


@dataclass(frozen=True)
class WorldSnapshot:
    """Normalized snapshot of Home Assistant registry state."""

    areas: dict[str, dict[str, Any]]
    floors: dict[str, dict[str, Any]]
    labels: dict[str, dict[str, Any]]
    entities: dict[str, dict[str, Any]]
    devices: dict[str, dict[str, Any]]


@dataclass(frozen=True)
class WorldDiff:
    """Structured diff between two WorldSnapshots."""

    areas: RegistryDiff = field(default_factory=RegistryDiff)
    floors: RegistryDiff = field(default_factory=RegistryDiff)
    labels: RegistryDiff = field(default_factory=RegistryDiff)
    entities: RegistryDiff = field(default_factory=RegistryDiff)
    devices: RegistryDiff = field(default_factory=RegistryDiff)

    @property
    def is_empty(self) -> bool:
        """Return True when all registries are unchanged."""
        return all(
            diff.is_empty
            for diff in (
                self.areas,
                self.floors,
                self.labels,
                self.entities,
                self.devices,
            )
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize non-empty registry diffs to a plain dictionary."""
        result: dict[str, Any] = {}
        for name, diff in (
            ("areas", self.areas),
            ("floors", self.floors),
            ("labels", self.labels),
            ("entities", self.entities),
            ("devices", self.devices),
        ):
            if not diff.is_empty:
                result[name] = diff.to_dict()
        return result


def _diff_registry(
    before: dict[str, dict[str, Any]],
    after: dict[str, dict[str, Any]],
) -> RegistryDiff:
    """Compute added, removed, and field-level updated entries between snapshots."""
    added = {k: after[k] for k in sorted(after) if k not in before}
    removed = {k: before[k] for k in sorted(before) if k not in after}
    updated: dict[str, dict[str, dict[str, Any]]] = {}
    for key in sorted(before.keys() & after.keys()):
        before_entry = before[key]
        after_entry = after[key]
        field_diffs = {
            field_name: {
                "before": before_entry.get(field_name),
                "after": after_entry.get(field_name),
            }
            for field_name in sorted(before_entry.keys() | after_entry.keys())
            if before_entry.get(field_name) != after_entry.get(field_name)
        }
        if field_diffs:
            updated[key] = field_diffs
    return RegistryDiff(added=added, removed=removed, updated=updated)


def snapshot_world(hass: HomeAssistant) -> WorldSnapshot:
    """Capture normalized snapshots of core Home Assistant registries."""
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    label_reg = lr.async_get(hass)
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    areas = {
        entry.id: {
            "name": entry.name,
            "floor_id": entry.floor_id,
            "icon": entry.icon,
            "labels": sorted(entry.labels),
            "aliases": sorted(entry.aliases),
        }
        for entry in area_reg.async_list_areas()
    }
    floors = {
        entry.floor_id: {
            "name": entry.name,
            "level": entry.level,
            "icon": entry.icon,
            "aliases": sorted(entry.aliases),
        }
        for entry in floor_reg.async_list_floors()
    }
    labels = {
        entry.label_id: {
            "name": entry.name,
            "color": entry.color,
            "description": entry.description,
            "icon": entry.icon,
        }
        for entry in label_reg.async_list_labels()
    }
    entities = {
        entry.entity_id: {
            "name": entry.name,
            "area_id": entry.area_id,
            "labels": sorted(entry.labels),
            "aliases": sorted(entry.aliases),
            "disabled_by": str(entry.disabled_by) if entry.disabled_by else None,
            "hidden_by": str(entry.hidden_by) if entry.hidden_by else None,
        }
        for entry in entity_reg.entities.values()
    }
    device_entries = (
        device_reg.devices.values()
        if isinstance(device_reg.devices, Mapping)
        else device_reg.devices
    )
    devices = {
        entry.id: {
            "name": entry.name,
            "name_by_user": entry.name_by_user,
            "area_id": entry.area_id,
            "labels": sorted(entry.labels),
            "disabled_by": str(entry.disabled_by) if entry.disabled_by else None,
        }
        for entry in device_entries
    }
    return WorldSnapshot(
        areas=areas,
        floors=floors,
        labels=labels,
        entities=entities,
        devices=devices,
    )


class WorldDiffFixture:
    """Fixture helper that records a baseline world snapshot and computes diffs."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the fixture bound to a Home Assistant instance."""
        self._hass = hass
        self._before: WorldSnapshot | None = None

    def capture_baseline(self) -> WorldSnapshot:
        """Record the pre-action world snapshot."""
        self._before = snapshot_world(self._hass)
        return self._before

    def diff(self) -> WorldDiff:
        """Compute registry mutations since capture_baseline() was called."""
        if self._before is None:
            raise ValueError("capture_baseline() must be called before diff()")
        after = snapshot_world(self._hass)
        return WorldDiff(
            areas=_diff_registry(self._before.areas, after.areas),
            floors=_diff_registry(self._before.floors, after.floors),
            labels=_diff_registry(self._before.labels, after.labels),
            entities=_diff_registry(self._before.entities, after.entities),
            devices=_diff_registry(self._before.devices, after.devices),
        )
