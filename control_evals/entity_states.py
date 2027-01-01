"""Safe synthetic-home entity state diffing for admin control evaluations.

Reuses `home_assistant_datasets.entity_state.diff` equivalence rules while:
- Tolerating entities intentionally disabled or removed in `WorldDiff`
- Separating truly unexpected mutations from passive missing expected changes
- Normalizing `frozenset`/`set`/`Enum` values so `yaml_dump` never fails
"""

from __future__ import annotations

import enum
from typing import Any

from home_assistant_datasets.entity_state import EntityState
from home_assistant_datasets.entity_state.diff import (
    DERIVED_STATE_ATTRIBUTES,
    compare_state,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from control_evals.world_diff import WorldDiff

__all__ = [
    "capture_synthetic_entity_states",
    "compute_entity_state_diffs",
]


def _yaml_safe(value: Any) -> Any:
    """Convert non-YAML-representable HA attribute values (e.g. frozenset/Enum)."""
    if isinstance(value, (frozenset, set)):
        return sorted((_yaml_safe(item) for item in value), key=str)
    if isinstance(value, tuple):
        return [_yaml_safe(item) for item in value]
    if isinstance(value, list):
        return [_yaml_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _yaml_safe(v) for k, v in value.items()}
    if isinstance(value, enum.Enum):
        return value.value
    return value


def capture_synthetic_entity_states(
    hass: HomeAssistant,
    config_entry: ConfigEntry | None,
    entity_registry: er.EntityRegistry,
) -> dict[str, EntityState]:
    """Capture live states of synthetic_home entities without crashing on disabled ones."""
    if config_entry is None:
        return {}
    results: dict[str, EntityState] = {}
    for entry in er.async_entries_for_config_entry(
        entity_registry, config_entry.entry_id
    ):
        state = hass.states.get(entry.entity_id)
        if state is None:
            continue
        results[entry.entity_id] = EntityState(
            state=state.state,
            attributes={
                str(k): _yaml_safe(v) for k, v in (state.attributes or {}).items()
            },
        )
    return results


def compute_entity_state_diffs(
    before: dict[str, EntityState],
    after: dict[str, EntityState],
    expect_changes: dict[str, EntityState] | None,
    ignore_changes: dict[str, list[str]] | None,
    world_diff: WorldDiff,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return `(unexpected_changes, missing_expected_changes)` for live entity states.

    Entities disabled or removed in `world_diff.entities` are tolerated unless
    `expect_changes` explicitly expected a live state change on them.
    """
    expected = expect_changes or {}
    ignored = ignore_changes or {}

    # Entities whose disabled_by changed (disabled or re-enabled) or that were
    # removed in entity_registry intentionally gain/lose their live state.
    disabled_or_removed = set(world_diff.entities.removed.keys())
    for entity_id, fields in world_diff.entities.updated.items():
        if "disabled_by" in fields:
            disabled_or_removed.add(entity_id)

    unexpected: dict[str, Any] = {}
    missing_expected: dict[str, Any] = {}

    for entity_id in sorted(before.keys() | after.keys() | expected.keys()):
        entity_expected = expected.get(entity_id)
        if entity_id in disabled_or_removed and entity_expected is None:
            continue

        pre = before.get(entity_id)
        post = after.get(entity_id)
        if pre is None and post is None:
            if entity_expected is not None:
                missing_expected[entity_id] = {
                    "expected": entity_expected.as_dict(),
                    "actual": None,
                }
            continue
        if pre is None or post is None:
            unexpected[entity_id] = {
                "before": pre.as_dict() if pre else None,
                "after": post.as_dict() if post else None,
            }
            continue

        entity_ignored = set(ignored.get(entity_id) or []) | DERIVED_STATE_ATTRIBUTES
        pre_dict = pre.as_dict()
        post_dict = post.as_dict()
        exp_dict = entity_expected.as_dict() if entity_expected is not None else {}

        entity_unexpected: dict[str, Any] = {}
        entity_missing: dict[str, Any] = {}

        for field_name in sorted(pre_dict.keys() | post_dict.keys() | exp_dict.keys()):
            if field_name in entity_ignored:
                continue
            pre_val = pre_dict.get(field_name)
            post_val = post_dict.get(field_name)
            has_expected = field_name in exp_dict
            exp_val = exp_dict.get(field_name)

            changed = not compare_state(pre_val, post_val)
            if has_expected:
                if not compare_state(post_val, exp_val):
                    if changed:
                        entity_unexpected[field_name] = {
                            "before": _yaml_safe(pre_val),
                            "after": _yaml_safe(post_val),
                            "expected": _yaml_safe(exp_val),
                        }
                    else:
                        entity_missing[field_name] = {
                            "expected": _yaml_safe(exp_val),
                            "actual": _yaml_safe(post_val),
                        }
            elif changed:
                entity_unexpected[field_name] = {
                    "before": _yaml_safe(pre_val),
                    "after": _yaml_safe(post_val),
                }

        if entity_unexpected:
            unexpected[entity_id] = entity_unexpected
        if entity_missing:
            missing_expected[entity_id] = entity_missing

    return unexpected, missing_expected
