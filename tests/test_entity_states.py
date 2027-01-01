"""Unit tests for safe synthetic-home entity state diffing."""

from __future__ import annotations

from home_assistant_datasets.entity_state import EntityState
from home_assistant_datasets.yaml_loaders import yaml_dump
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from control_evals.entity_states import (
    capture_synthetic_entity_states,
    compute_entity_state_diffs,
)
from control_evals.world_diff import RegistryDiff, WorldDiff


def test_capture_handles_none_config_entry(hass: HomeAssistant) -> None:
    """Capturing entity states with config_entry=None returns empty dict."""
    assert capture_synthetic_entity_states(hass, None, er.async_get(hass)) == {}


def test_disabled_entity_tolerated_unless_in_expect_changes() -> None:
    """Disabled entities are ignored normally, but fail if expect_changes expected a state."""
    before = {
        "sensor.wifi": EntityState(state="-70", attributes={}),
        "light.desk": EntityState(state="off", attributes={}),
    }
    after = {"light.desk": EntityState(state="off", attributes={})}
    wd = WorldDiff(
        entities=RegistryDiff(
            updated={"sensor.wifi": {"disabled_by": {"before": None, "after": "user"}}}
        )
    )

    unexpected, missing = compute_entity_state_diffs(before, after, None, None, wd)
    assert unexpected == {}
    assert missing == {}

    # If expect_changes explicitly targeted the disabled entity, it must NOT be skipped.
    unexpected2, _ = compute_entity_state_diffs(
        before, after, {"sensor.wifi": EntityState(state="-50")}, None, wd
    )
    assert "sensor.wifi" in unexpected2


def test_passive_missing_vs_unexpected_and_frozenset_yaml_safe() -> None:
    """Passive non-change goes to missing_expected, and frozensets serialize cleanly."""
    before = {
        "light.lamp": EntityState(
            state="off",
            attributes={"supported_color_modes": frozenset({"brightness"})},
        )
    }
    after = {
        "light.lamp": EntityState(
            state="off",
            attributes={"supported_color_modes": frozenset({"brightness", "hs"})},
        )
    }
    unexpected, missing = compute_entity_state_diffs(
        before,
        after,
        {"light.lamp": EntityState(state="on")},
        None,
        WorldDiff(),
    )
    assert "light.lamp" in missing
    assert "state" in missing["light.lamp"]
    assert "light.lamp" in unexpected
    # Must serialize cleanly without yaml RepresenterError.
    dumped = yaml_dump({"unexpected": unexpected, "missing": missing})
    assert "brightness" in dumped
