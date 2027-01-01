"""Declarative admin world seeding and task metadata loading for control evals."""

from __future__ import annotations

import logging
import pathlib
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import yaml
from homeassistant.config_entries import ConfigEntry, ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import label_registry as lr

__all__ = [
    "ControlTaskMetadata",
    "async_apply_world_seed",
    "load_task_metadata",
]

_SEVERITY_MAP: dict[str, ir.IssueSeverity] = {
    "warning": ir.IssueSeverity.WARNING,
    "error": ir.IssueSeverity.ERROR,
    "critical": ir.IssueSeverity.CRITICAL,
}

_LOG_LEVEL_MAP: dict[str, int] = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


@dataclass(frozen=True)
class ControlTaskMetadata:
    """Extra admin/tool-search evaluation metadata attached to a dataset task."""

    task_slice: str | None = None
    world_seed: dict[str, Any] = field(default_factory=dict)
    expect_tools: list[str] = field(default_factory=list)
    expect_world_diff: dict[str, Any] = field(default_factory=dict)
    forbid_mutations: bool = False
    expect_response_any: list[str] = field(default_factory=list)
    expect_response_all: list[str] = field(default_factory=list)
    expect_response_groups: list[list[str]] = field(default_factory=list)

    def to_task_dict(self) -> dict[str, Any]:
        """Serialize non-empty evaluation metadata for storage in ModelOutput.task."""
        result: dict[str, Any] = {}
        if self.task_slice:
            result["task_slice"] = self.task_slice
        if self.expect_tools:
            result["expect_tools"] = list(self.expect_tools)
        if self.expect_world_diff:
            result["expect_world_diff"] = self.expect_world_diff
        if self.forbid_mutations:
            result["forbid_mutations"] = True
        if self.expect_response_any:
            result["expect_response_any"] = list(self.expect_response_any)
        if self.expect_response_all:
            result["expect_response_all"] = list(self.expect_response_all)
        if self.expect_response_groups:
            result["expect_response_groups"] = [
                list(group) for group in self.expect_response_groups
            ]
        return result


def _parse_response_groups(raw_groups: Any, source: pathlib.Path) -> list[list[str]]:
    if raw_groups is None:
        return []
    if not isinstance(raw_groups, list):
        raise TypeError(f"{source}: expect_response_groups must be a list of lists")
    groups: list[list[str]] = []
    for group in raw_groups:
        if not isinstance(group, list) or not all(
            isinstance(item, str) for item in group
        ):
            raise ValueError(
                f"{source}: each item in expect_response_groups must be a list of strings, got {group!r}"
            )
        groups.append(list(group))
    return groups


def load_task_metadata(record_path: pathlib.Path, sentence: str) -> ControlTaskMetadata:
    """Load optional control-eval metadata for a specific sentence in a record YAML."""
    raw = yaml.safe_load(record_path.read_text())
    if not isinstance(raw, dict):
        return ControlTaskMetadata()

    record_slice = raw.get("task_slice")
    record_seed = raw.get("world_seed") or {}

    matches: list[dict[str, Any]] = []
    for test_entry in raw.get("tests") or []:
        if not isinstance(test_entry, dict):
            continue
        sentences = test_entry.get("sentences") or []
        if sentence in sentences:
            matches.append(test_entry)

    if len(matches) > 1:
        raise ValueError(
            f"{record_path}: duplicate sentence {sentence!r} across multiple test blocks"
        )
    if not matches:
        return ControlTaskMetadata(
            task_slice=record_slice, world_seed=dict(record_seed)
        )

    test_entry = matches[0]
    merged_seed = _merge_seeds(record_seed, test_entry.get("world_seed") or {})
    return ControlTaskMetadata(
        task_slice=test_entry.get("task_slice") or record_slice,
        world_seed=merged_seed,
        expect_tools=list(test_entry.get("expect_tools") or []),
        expect_world_diff=dict(test_entry.get("expect_world_diff") or {}),
        forbid_mutations=bool(test_entry.get("forbid_mutations", False)),
        expect_response_any=list(test_entry.get("expect_response_any") or []),
        expect_response_all=list(test_entry.get("expect_response_all") or []),
        expect_response_groups=_parse_response_groups(
            test_entry.get("expect_response_groups"), record_path
        ),
    )


def _merge_seeds(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge two world_seed dicts, concatenating list entries."""
    merged = dict(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], list) and isinstance(value, list):
            merged[key] = [*merged[key], *value]
        elif (
            key in merged and isinstance(merged[key], dict) and isinstance(value, dict)
        ):
            merged[key] = _merge_seeds(merged[key], value)
        else:
            merged[key] = value
    return merged


async def async_apply_world_seed(hass: HomeAssistant, seed: dict[str, Any]) -> None:
    """Seed Home Assistant registries and admin state before baseline capture.

    Fails fast with `ValueError` if a seed references a missing entity, floor,
    unloaded component, or invalid enum value.
    """
    if not seed:
        return

    if core_cfg := seed.get("core_config"):
        await hass.config.async_update(**core_cfg)

    floor_reg = fr.async_get(hass)
    for floor_cfg in seed.get("floors") or []:
        existing = floor_reg.async_get_floor_by_name(floor_cfg["name"])
        if existing is None:
            floor_reg.async_create(
                floor_cfg["name"],
                level=floor_cfg.get("level"),
                icon=floor_cfg.get("icon"),
                aliases=set(floor_cfg.get("aliases") or []),
            )

    label_reg = lr.async_get(hass)
    for label_cfg in seed.get("labels") or []:
        existing = label_reg.async_get_label_by_name(label_cfg["name"])
        if existing is None:
            label_reg.async_create(
                label_cfg["name"],
                color=label_cfg.get("color"),
                icon=label_cfg.get("icon"),
                description=label_cfg.get("description"),
            )

    area_reg = ar.async_get(hass)
    for area_cfg in seed.get("areas") or []:
        existing = area_reg.async_get_area_by_name(area_cfg["name"])
        floor_id = area_cfg.get("floor_id")
        if floor_id is None and (floor_name := area_cfg.get("floor")):
            found_floor = floor_reg.async_get_floor_by_name(floor_name)
            if found_floor is None:
                raise ValueError(
                    f"world_seed.areas[{area_cfg['name']!r}] references unknown floor {floor_name!r}"
                )
            floor_id = found_floor.floor_id
        if existing is None:
            area_reg.async_create(
                area_cfg["name"],
                floor_id=floor_id,
                icon=area_cfg.get("icon"),
                aliases=set(area_cfg.get("aliases") or []),
                labels=set(area_cfg.get("labels") or []),
            )
        elif floor_id is not None or area_cfg.get("labels") is not None:
            update_kwargs: dict[str, Any] = {}
            if floor_id is not None:
                update_kwargs["floor_id"] = floor_id
            if area_cfg.get("labels") is not None:
                update_kwargs["labels"] = set(area_cfg["labels"])
            area_reg.async_update(existing.id, **update_kwargs)

    entity_reg = er.async_get(hass)
    for entity_id, settings in (seed.get("entity_settings") or {}).items():
        if entity_reg.async_get(entity_id) is None:
            raise ValueError(
                f"world_seed.entity_settings references unknown entity_id {entity_id!r}"
            )
        update_kwargs = {}
        if "name" in settings:
            update_kwargs["name"] = settings["name"]
        if "area_id" in settings:
            update_kwargs["area_id"] = settings["area_id"]
        if "labels" in settings:
            update_kwargs["labels"] = set(settings["labels"])
        if "aliases" in settings:
            update_kwargs["aliases"] = set(settings["aliases"])
        if "disabled_by" in settings:
            val = settings["disabled_by"]
            update_kwargs["disabled_by"] = (
                er.RegistryEntryDisabler(val) if val else None
            )
        if "hidden_by" in settings:
            val = settings["hidden_by"]
            update_kwargs["hidden_by"] = er.RegistryEntryHider(val) if val else None
        if update_kwargs:
            entity_reg.async_update_entity(entity_id, **update_kwargs)

    if exposed_cfgs := seed.get("exposed_entities"):
        from homeassistant.components.homeassistant.exposed_entities import (
            async_expose_entity,
        )

        for exposure_cfg in exposed_cfgs:
            assistant = exposure_cfg.get("assistant", "conversation")
            should_expose = bool(exposure_cfg.get("should_expose", True))
            async_expose_entity(
                hass, assistant, exposure_cfg["entity_id"], should_expose
            )

    for entry_cfg in seed.get("config_entries") or []:
        disabled_by = entry_cfg.get("disabled_by")
        entry = ConfigEntry(
            version=int(entry_cfg.get("version", 1)),
            minor_version=int(entry_cfg.get("minor_version", 1)),
            domain=entry_cfg["domain"],
            title=entry_cfg["title"],
            data=dict(entry_cfg.get("data") or {}),
            options=dict(entry_cfg.get("options") or {}),
            source=str(entry_cfg.get("source", "user")),
            unique_id=entry_cfg.get("unique_id"),
            discovery_keys=MappingProxyType({}),
            subentries_data=None,
            disabled_by=ConfigEntryDisabler(disabled_by) if disabled_by else None,
        )
        hass.config_entries._entries[entry.entry_id] = entry

    for issue_cfg in seed.get("issues") or []:
        severity_str = str(issue_cfg.get("severity", "warning")).lower()
        if severity_str not in _SEVERITY_MAP:
            raise ValueError(
                f"world_seed.issues invalid severity {severity_str!r}; "
                f"expected one of {sorted(_SEVERITY_MAP)}"
            )
        ir.async_create_issue(
            hass,
            issue_cfg["domain"],
            issue_cfg["issue_id"],
            is_fixable=bool(issue_cfg.get("is_fixable", False)),
            severity=_SEVERITY_MAP[severity_str],
            translation_key=issue_cfg.get("translation_key", issue_cfg["issue_id"]),
            translation_placeholders=issue_cfg.get("translation_placeholders"),
            learn_more_url=issue_cfg.get("learn_more_url"),
        )

    for log_cfg in seed.get("system_log") or []:
        logger_name = log_cfg.get("logger", "homeassistant.components.control_evals")
        level_name = str(log_cfg.get("level", "error")).upper()
        if level_name not in _LOG_LEVEL_MAP:
            raise ValueError(
                f"world_seed.system_log invalid level {level_name!r}; "
                f"expected one of {sorted(_LOG_LEVEL_MAP)}"
            )
        logging.getLogger(logger_name).log(
            _LOG_LEVEL_MAP[level_name], "%s", log_cfg["message"]
        )

    if notif_cfgs := seed.get("notifications"):
        from homeassistant.components import persistent_notification

        if persistent_notification.DOMAIN not in hass.config.components:
            raise ValueError(
                "world_seed.notifications specified but 'persistent_notification' component is not loaded"
            )
        for notif_cfg in notif_cfgs:
            persistent_notification.async_create(
                hass,
                notif_cfg["message"],
                title=notif_cfg.get("title"),
                notification_id=notif_cfg.get("notification_id"),
            )

    if persons := seed.get("persons"):
        from homeassistant.components.person import DATA_PERSON

        person_data = hass.data.get(DATA_PERSON)
        if person_data is None:
            raise ValueError(
                "world_seed.persons specified but 'person' component is not loaded"
            )
        for person_cfg in persons:
            await person_data.storage_collection.async_create_item(
                {
                    "name": person_cfg["name"],
                    "user_id": person_cfg.get("user_id"),
                    "device_trackers": list(person_cfg.get("device_trackers") or []),
                }
            )

    if zones := seed.get("zones"):
        from homeassistant.components.zone.const import DATA_ZONE

        zone_data = hass.data.get(DATA_ZONE)
        if zone_data is None:
            raise ValueError(
                "world_seed.zones specified but 'zone' component is not loaded"
            )
        for zone_cfg in zones:
            item: dict[str, Any] = {
                "name": zone_cfg["name"],
                "latitude": float(zone_cfg["latitude"]),
                "longitude": float(zone_cfg["longitude"]),
                "radius": float(zone_cfg.get("radius", 100)),
            }
            if zone_cfg.get("icon"):
                item["icon"] = zone_cfg["icon"]
            await zone_data.storage_collection.async_create_item(item)

    if log_levels := seed.get("log_levels"):
        from homeassistant.components.logger.helpers import (
            DATA_LOGGER,
            LoggerSetting,
            LogPersistance,
            LogSettingsType,
        )

        logger_data = hass.data.get(DATA_LOGGER)
        if logger_data is None:
            raise ValueError(
                "world_seed.log_levels specified but 'logger' component is not loaded"
            )
        for integration, level in log_levels.items():
            level_upper = str(level).upper()
            if level_upper not in _LOG_LEVEL_MAP and level_upper != "NOTSET":
                raise ValueError(
                    f"world_seed.log_levels invalid level {level!r} for {integration!r}"
                )
            await logger_data.settings.async_update(
                hass,
                integration,
                LoggerSetting(
                    level=level_upper,
                    persistence=LogPersistance.NONE,
                    type=LogSettingsType.INTEGRATION,
                ),
            )

    await hass.async_block_till_done()
