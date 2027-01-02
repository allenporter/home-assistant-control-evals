"""Before/after snapshot and diff fixture for Home Assistant admin world state.

Captures mutations across Home Assistant's core registries (areas, floors,
labels, entities, devices) as well as admin control surfaces (config entries,
repair issues, voice-assistant entity exposure, core config, logger levels,
persons, zones, persistent notifications) and YAML-backed automations, scripts,
and scenes so evaluations can assert both expected mutations and zero unintended
side effects.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from homeassistant.config import (
    AUTOMATION_CONFIG_PATH,
    SCENE_CONFIG_PATH,
    SCRIPT_CONFIG_PATH,
)
from homeassistant.const import CONF_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import label_registry as lr

from control_evals.yaml_config import load_yaml_dict, load_yaml_list

__all__ = [
    "BUCKET_IDENTITY_FIELDS",
    "RegistryDiff",
    "WorldDiff",
    "WorldDiffFixture",
    "WorldSnapshot",
    "async_snapshot_world",
    "snapshot_world",
]

# Single source of truth for all diffed world buckets and their stable identity fields.
BUCKET_IDENTITY_FIELDS: dict[str, tuple[str, ...]] = {
    "areas": ("name",),
    "floors": ("name",),
    "labels": ("name",),
    "entities": ("name",),
    "devices": ("name", "name_by_user"),
    "config_entries": ("domain", "title"),
    "issues": ("domain", "issue_id"),
    "exposed_entities": (),
    "core_config": (),
    "log_levels": ("name",),
    "persons": ("name",),
    "zones": ("name",),
    "notifications": ("title",),
    "automations": ("alias",),
    "scripts": ("alias",),
    "scenes": ("name",),
}


@dataclass(frozen=True)
class RegistryDiff:
    """Changes observed within a single Home Assistant registry or state bucket."""

    added: dict[str, dict[str, Any]] = field(default_factory=dict)
    removed: dict[str, dict[str, Any]] = field(default_factory=dict)
    updated: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    identities: dict[str, dict[str, Any]] = field(default_factory=dict)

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
            if self.identities:
                result["identities"] = self.identities
        return result


@dataclass(frozen=True)
class WorldSnapshot:
    """Normalized snapshot of Home Assistant registry and admin state."""

    areas: dict[str, dict[str, Any]]
    floors: dict[str, dict[str, Any]]
    labels: dict[str, dict[str, Any]]
    entities: dict[str, dict[str, Any]]
    devices: dict[str, dict[str, Any]]
    config_entries: dict[str, dict[str, Any]] = field(default_factory=dict)
    issues: dict[str, dict[str, Any]] = field(default_factory=dict)
    exposed_entities: dict[str, dict[str, Any]] = field(default_factory=dict)
    core_config: dict[str, dict[str, Any]] = field(default_factory=dict)
    log_levels: dict[str, dict[str, Any]] = field(default_factory=dict)
    persons: dict[str, dict[str, Any]] = field(default_factory=dict)
    zones: dict[str, dict[str, Any]] = field(default_factory=dict)
    notifications: dict[str, dict[str, Any]] = field(default_factory=dict)
    automations: dict[str, dict[str, Any]] = field(default_factory=dict)
    scripts: dict[str, dict[str, Any]] = field(default_factory=dict)
    scenes: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class WorldDiff:
    """Structured diff between two WorldSnapshots."""

    areas: RegistryDiff = field(default_factory=RegistryDiff)
    floors: RegistryDiff = field(default_factory=RegistryDiff)
    labels: RegistryDiff = field(default_factory=RegistryDiff)
    entities: RegistryDiff = field(default_factory=RegistryDiff)
    devices: RegistryDiff = field(default_factory=RegistryDiff)
    config_entries: RegistryDiff = field(default_factory=RegistryDiff)
    issues: RegistryDiff = field(default_factory=RegistryDiff)
    exposed_entities: RegistryDiff = field(default_factory=RegistryDiff)
    core_config: RegistryDiff = field(default_factory=RegistryDiff)
    log_levels: RegistryDiff = field(default_factory=RegistryDiff)
    persons: RegistryDiff = field(default_factory=RegistryDiff)
    zones: RegistryDiff = field(default_factory=RegistryDiff)
    notifications: RegistryDiff = field(default_factory=RegistryDiff)
    automations: RegistryDiff = field(default_factory=RegistryDiff)
    scripts: RegistryDiff = field(default_factory=RegistryDiff)
    scenes: RegistryDiff = field(default_factory=RegistryDiff)

    def _buckets(self) -> tuple[tuple[str, RegistryDiff], ...]:
        return tuple((name, getattr(self, name)) for name in BUCKET_IDENTITY_FIELDS)

    @property
    def is_empty(self) -> bool:
        """Return True when all registries and admin buckets are unchanged."""
        return all(diff.is_empty for _, diff in self._buckets())

    def to_dict(self) -> dict[str, Any]:
        """Serialize non-empty registry diffs to a plain dictionary."""
        return {
            name: diff.to_dict() for name, diff in self._buckets() if not diff.is_empty
        }


def _values_equal(left: Any, right: Any) -> bool:
    """Compare normalized values without conflating bool and int (e.g. True vs 1)."""
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _values_equal(left[k], right[k]) for k in left
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _values_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)


def _diff_registry(
    before: dict[str, dict[str, Any]],
    after: dict[str, dict[str, Any]],
    identity_fields: tuple[str, ...] = (),
) -> RegistryDiff:
    """Compute added, removed, and field-level updated entries between snapshots."""
    added = {k: after[k] for k in sorted(after) if k not in before}
    removed = {k: before[k] for k in sorted(before) if k not in after}
    updated: dict[str, dict[str, dict[str, Any]]] = {}
    identities: dict[str, dict[str, Any]] = {}
    for key in sorted(before.keys() & after.keys()):
        before_entry = before[key]
        after_entry = after[key]
        field_diffs = {
            field_name: {
                "before": before_entry.get(field_name),
                "after": after_entry.get(field_name),
            }
            for field_name in sorted(before_entry.keys() | after_entry.keys())
            if not _values_equal(
                before_entry.get(field_name), after_entry.get(field_name)
            )
        }
        if field_diffs:
            updated[key] = field_diffs
            if identity_fields:
                identities[key] = {
                    field_name: after_entry.get(field_name)
                    for field_name in identity_fields
                }
    return RegistryDiff(
        added=added,
        removed=removed,
        updated=updated,
        identities=identities,
    )


def _snapshot_exposed_entities(
    hass: HomeAssistant, entity_reg: er.EntityRegistry
) -> dict[str, dict[str, Any]]:
    """Snapshot effective voice-assistant exposure settings if loaded."""
    from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
    from homeassistant.components.homeassistant.exposed_entities import KNOWN_ASSISTANTS

    exposed = hass.data.get(DATA_EXPOSED_ENTITIES)
    if exposed is None:
        return {}
    entity_ids = sorted(
        {
            *entity_reg.entities,
            *exposed.entities,
            *hass.states.async_entity_ids(),
        }
    )
    snapshot: dict[str, dict[str, Any]] = {
        "__expose_new__": {
            assistant: bool(exposed.async_get_expose_new_entities(assistant))
            for assistant in KNOWN_ASSISTANTS
        }
    }
    for entity_id in entity_ids:
        snapshot[entity_id] = {
            assistant: bool(exposed.async_get_should_expose(assistant, entity_id))
            for assistant in KNOWN_ASSISTANTS
        }
    return snapshot


def _snapshot_core_config(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Snapshot mutable Home Assistant core configuration fields."""
    cfg = hass.config
    return {
        "core": {
            "location_name": cfg.location_name,
            "latitude": cfg.latitude,
            "longitude": cfg.longitude,
            "elevation": cfg.elevation,
            "radius": cfg.radius,
            "time_zone": cfg.time_zone,
            "country": cfg.country,
            "currency": cfg.currency,
            "language": cfg.language,
            "unit_system": dict(cfg.units.as_dict()),
            "internal_url": cfg.internal_url,
            "external_url": cfg.external_url,
        }
    }


def _snapshot_log_levels(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Snapshot stored integration/module log level settings if logger is loaded."""
    from homeassistant.components.logger.helpers import DATA_LOGGER

    logger_data = hass.data.get(DATA_LOGGER)
    if logger_data is None:
        return {}
    settings = logger_data.settings.async_get_settings()
    return {
        name: {
            "name": name,
            "level": setting.level.lower(),
            "persistence": str(setting.persistence),
            "type": str(setting.type),
        }
        for name, setting in settings.items()
    }


def _snapshot_persons(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Snapshot stored persons if the person integration is loaded."""
    from homeassistant.components.person import DATA_PERSON

    person_data = hass.data.get(DATA_PERSON)
    if person_data is None:
        return {}
    return {
        item["id"]: {
            "name": item.get("name"),
            "user_id": item.get("user_id"),
            "device_trackers": sorted(item.get("device_trackers") or []),
        }
        for item in person_data.storage_collection.async_items()
    }


def _snapshot_zones(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Snapshot stored zones if the zone integration is loaded."""
    from homeassistant.components.zone.const import DATA_ZONE

    zone_data = hass.data.get(DATA_ZONE)
    if zone_data is None:
        return {}
    return {
        item["id"]: {
            "name": item.get("name"),
            "latitude": item.get("latitude"),
            "longitude": item.get("longitude"),
            "radius": item.get("radius"),
            "icon": item.get("icon"),
            "passive": bool(item.get("passive", False)),
        }
        for item in zone_data.storage_collection.async_items()
    }


def _snapshot_notifications(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Snapshot active persistent notifications if the integration is loaded."""
    from homeassistant.components import persistent_notification

    if persistent_notification.DOMAIN not in hass.config.components:
        return {}
    notifications = persistent_notification._async_get_or_create_notifications(hass)
    return {
        notif_id: {
            "title": notif.get("title"),
            "message": notif.get("message"),
        }
        for notif_id, notif in notifications.items()
    }


def _normalize_yaml_value(value: Any) -> Any:
    """Recursively normalize MappingProxyType, Enum, set, tuple, and annotatedyaml subclasses."""
    if isinstance(value, Enum):
        return _normalize_yaml_value(value.value)
    if isinstance(value, Mapping):
        return {
            _normalize_yaml_value(k): _normalize_yaml_value(v) for k, v in value.items()
        }
    if isinstance(value, (set, frozenset)):
        normalized = [_normalize_yaml_value(v) for v in value]
        try:
            return sorted(normalized)
        except TypeError:
            return sorted(normalized, key=lambda v: (type(v).__name__, repr(v)))
    if isinstance(value, (list, tuple)):
        return [_normalize_yaml_value(v) for v in value]
    # HA's load_yaml returns annotatedyaml subclasses (e.g. NodeStrClass) rejected by safe_dump.
    if isinstance(value, str) and type(value) is not str:
        return str(value)
    return value


async def _snapshot_id_based_yaml(
    hass: HomeAssistant, domain: str, config_path: str
) -> dict[str, dict[str, Any]]:
    """Snapshot an ID-based YAML config file (automations/scenes) via executor."""
    if domain not in hass.config.components:
        return {}
    items = await hass.async_add_executor_job(
        load_yaml_list, hass.config.path(config_path)
    )
    snapshot: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(items):
        raw_id = item.get(CONF_ID)
        if raw_id is None or not str(raw_id):
            raise ValueError(
                f"{config_path}[{idx}] is missing an 'id' field required for stable WorldDiff"
            )
        item_id = str(raw_id)
        if item_id in snapshot:
            raise ValueError(f"{config_path} contains duplicate id {item_id!r}")
        snapshot[item_id] = _normalize_yaml_value(item)
    return snapshot


async def _snapshot_scripts_yaml(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Snapshot `scripts.yaml` keyed by script_id via executor."""
    if "script" not in hass.config.components:
        return {}
    scripts = await hass.async_add_executor_job(
        load_yaml_dict, hass.config.path(SCRIPT_CONFIG_PATH)
    )
    return {
        str(script_id): _normalize_yaml_value(cfg) for script_id, cfg in scripts.items()
    }


def _compute_world_diff(before: WorldSnapshot, after: WorldSnapshot) -> WorldDiff:
    """Compute a WorldDiff across every registered bucket."""
    return WorldDiff(
        **{
            name: _diff_registry(
                getattr(before, name),
                getattr(after, name),
                identity_fields=id_fields,
            )
            for name, id_fields in BUCKET_IDENTITY_FIELDS.items()
        }
    )


def snapshot_world(hass: HomeAssistant) -> WorldSnapshot:
    """Capture in-memory Home Assistant registries and admin state.

    Omits YAML-backed `automations`, `scripts`, and `scenes` to avoid blocking
    the event loop; use `async_snapshot_world(hass)` to include them.
    """
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    label_reg = lr.async_get(hass)
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)
    issue_reg = ir.async_get(hass)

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
            "icon": entry.icon,
            "entity_category": (
                str(entry.entity_category) if entry.entity_category else None
            ),
            "area_id": entry.area_id,
            "labels": sorted(entry.labels),
            "aliases": sorted(a for a in entry.aliases if isinstance(a, str)),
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
    config_entries = {
        entry.entry_id: {
            "domain": entry.domain,
            "title": entry.title,
            "disabled_by": str(entry.disabled_by) if entry.disabled_by else None,
            "state": entry.state.value,
            "pref_disable_new_entities": entry.pref_disable_new_entities,
            "pref_disable_polling": entry.pref_disable_polling,
            "options": _normalize_yaml_value(entry.options),
        }
        for entry in hass.config_entries.async_entries()
    }
    issues = {
        f"{domain}:{issue_id}": {
            "domain": entry.domain,
            "issue_id": entry.issue_id,
            "dismissed_version": entry.dismissed_version,
            "severity": str(entry.severity),
            "is_fixable": entry.is_fixable,
        }
        for (domain, issue_id), entry in issue_reg.issues.items()
    }

    return WorldSnapshot(
        areas=areas,
        floors=floors,
        labels=labels,
        entities=entities,
        devices=devices,
        config_entries=config_entries,
        issues=issues,
        exposed_entities=_snapshot_exposed_entities(hass, entity_reg),
        core_config=_snapshot_core_config(hass),
        log_levels=_snapshot_log_levels(hass),
        persons=_snapshot_persons(hass),
        zones=_snapshot_zones(hass),
        notifications=_snapshot_notifications(hass),
    )


async def async_snapshot_world(hass: HomeAssistant) -> WorldSnapshot:
    """Capture registries, admin state, and YAML-backed automations, scripts, and scenes."""
    base = snapshot_world(hass)
    automations = await _snapshot_id_based_yaml(
        hass, "automation", AUTOMATION_CONFIG_PATH
    )
    scripts = await _snapshot_scripts_yaml(hass)
    scenes = await _snapshot_id_based_yaml(hass, "scene", SCENE_CONFIG_PATH)
    return replace(base, automations=automations, scripts=scripts, scenes=scenes)


class WorldDiffFixture:
    """Fixture helper that records a baseline world snapshot and computes diffs."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the fixture bound to a Home Assistant instance."""
        self._hass = hass
        self._before: WorldSnapshot | None = None
        self._before_includes_yaml: bool | None = None

    def capture_baseline(self) -> WorldSnapshot:
        """Record the pre-action in-memory snapshot (excludes YAML-backed buckets)."""
        self._before = snapshot_world(self._hass)
        self._before_includes_yaml = False
        return self._before

    async def async_capture_baseline(self) -> WorldSnapshot:
        """Record the pre-action snapshot including YAML-backed automations/scripts/scenes."""
        self._before = await async_snapshot_world(self._hass)
        self._before_includes_yaml = True
        return self._before

    def diff(self) -> WorldDiff:
        """Compute mutations since capture_baseline() (excludes YAML-backed buckets)."""
        if self._before is None:
            raise ValueError("capture_baseline() must be called before diff()")
        if self._before_includes_yaml:
            raise ValueError(
                "diff() cannot follow async_capture_baseline(); call async_diff()"
            )
        return _compute_world_diff(self._before, snapshot_world(self._hass))

    async def async_diff(self) -> WorldDiff:
        """Compute mutations since async_capture_baseline(), including YAML buckets."""
        if self._before is None:
            raise ValueError(
                "async_capture_baseline() must be called before async_diff()"
            )
        if not self._before_includes_yaml:
            raise ValueError(
                "async_diff() cannot follow capture_baseline(); call async_capture_baseline()"
            )
        return _compute_world_diff(self._before, await async_snapshot_world(self._hass))
