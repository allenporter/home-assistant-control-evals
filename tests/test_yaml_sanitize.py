"""Tests for collector YAML-safe value sanitization."""

from __future__ import annotations

import dataclasses
import datetime
import enum
import pathlib
from types import MappingProxyType
from typing import Any

import pytest
import yaml
from annotatedyaml.objects import NodeDictClass, NodeListClass, NodeStrClass
from home_assistant_datasets.yaml_loaders import yaml_dump
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from homeassistant.util.read_only_dict import ReadOnlyDict

from control_evals.tool_pool import async_create_admin_context
from control_evals.world_seed import async_apply_world_seed
from control_evals.yaml_config import init_isolated_config_dir, sanitize_yaml_value


class _CustomInt(int):
    pass


class _CustomFloat(float):
    pass


class _Color(enum.StrEnum):
    RED = "red"


class _LegacyStatus(str, enum.Enum):
    OK = "ok"


class _Priority(enum.IntEnum):
    HIGH = 2


def test_sanitize_yaml_value_normalizes_subclasses_and_preserves_dates() -> None:
    """Subclasses normalize to plain YAML-safe types while preserving bools and dates."""
    created_at = datetime.datetime(2027, 1, 2, 1, 30, tzinfo=datetime.UTC)
    created_on = datetime.date(2027, 1, 2)

    node_dict = NodeDictClass(
        {
            NodeStrClass("id"): NodeStrClass("auto_1"),
            NodeStrClass("triggers"): NodeListClass([NodeStrClass("motion")]),
        }
    )
    payload = {
        NodeStrClass("nested"): node_dict,
        "readonly": ReadOnlyDict({"mode": _Color.RED, "status": _LegacyStatus.OK}),
        "proxy": MappingProxyType({"priority": _Priority.HIGH, "pair": (1, 2)}),
        "flags": [True, False, _CustomInt(7), _CustomFloat(1.5)],
        "empty": None,
        "timestamp": created_at,
        "date": created_on,
    }

    sanitized = sanitize_yaml_value(payload)
    assert type(sanitized["nested"]) is dict
    assert type(next(iter(sanitized["nested"]))) is str
    assert type(sanitized["nested"]["id"]) is str
    assert type(sanitized["nested"]["triggers"]) is list
    assert type(sanitized["nested"]["triggers"][0]) is str
    assert type(sanitized["readonly"]) is dict
    assert sanitized["readonly"] == {"mode": "red", "status": "ok"}
    assert type(sanitized["readonly"]["mode"]) is str
    assert type(sanitized["readonly"]["status"]) is str
    assert type(sanitized["proxy"]) is dict
    assert type(sanitized["proxy"]["priority"]) is int
    assert type(sanitized["proxy"]["pair"]) is list
    assert sanitized["flags"] == [True, False, 7, 1.5]
    assert type(sanitized["flags"][0]) is bool
    assert type(sanitized["flags"][1]) is bool
    assert type(sanitized["flags"][2]) is int
    assert type(sanitized["flags"][3]) is float
    assert sanitized["empty"] is None
    assert sanitized["timestamp"] is created_at
    assert sanitized["date"] is created_on

    dumped = yaml_dump(sanitized)
    reloaded = yaml.safe_load(dumped)
    assert reloaded == {
        "nested": {"id": "auto_1", "triggers": ["motion"]},
        "readonly": {"mode": "red", "status": "ok"},
        "proxy": {"priority": 2, "pair": [1, 2]},
        "flags": [True, False, 7, 1.5],
        "empty": None,
        "timestamp": created_at,
        "date": created_on,
    }


def test_sanitize_yaml_value_converts_pydantic_models() -> None:
    """Pydantic-like SDK objects (e.g. OpenAI ResponseReasoningItem) dump cleanly."""

    class _FakeReasoningItem:
        def model_dump(self) -> dict[str, Any]:
            return {
                "id": "rs_123",
                "type": "reasoning",
                "summary": [],
                "status": _Color.RED,
            }

    sanitized = sanitize_yaml_value({"native": _FakeReasoningItem()})
    assert sanitized == {
        "native": {"id": "rs_123", "type": "reasoning", "summary": [], "status": "red"}
    }
    assert yaml.safe_load(yaml_dump(sanitized)) == sanitized


def test_sanitize_yaml_value_converts_dataclasses() -> None:
    """Dataclass SDK/integration payloads (e.g. Anthropic ContentDetails) dump cleanly."""

    @dataclasses.dataclass
    class _FakeContentDetails:
        message_id: str
        color: _Color

    sanitized = sanitize_yaml_value(
        {"native": _FakeContentDetails(message_id="msg_1", color=_Color.RED)}
    )
    assert sanitized == {"native": {"message_id": "msg_1", "color": "red"}}
    assert yaml.safe_load(yaml_dump(sanitized)) == sanitized


@pytest.fixture(name="hass_config_dir")
def hass_config_dir_fixture(hass_tmp_config_dir: str) -> str:
    """Provide an isolated per-test config directory wired for YAML reloads."""
    init_isolated_config_dir(pathlib.Path(hass_tmp_config_dir))
    return hass_tmp_config_dir


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_automation_get_config_trace_roundtrips_yaml_dump(
    hass: HomeAssistant,
    hass_config_dir: str,
) -> None:
    """Real automation__get_config output with annotatedyaml nodes dumps cleanly."""
    for comp in ("homeassistant", "conversation", "config", "automation"):
        assert await async_setup_component(hass, comp, {})
    await hass.async_block_till_done()

    await async_apply_world_seed(
        hass,
        {
            "automations": [
                {
                    "id": "hallway_motion",
                    "alias": "Hallway Motion Light",
                    "triggers": [
                        {"trigger": "state", "entity_id": "binary_sensor.hallway"}
                    ],
                    "actions": [
                        {
                            "action": "notify.mobile_app",
                            "data": {"message": "Motion detected"},
                        }
                    ],
                }
            ]
        },
    )

    _, admin_ctx = await async_create_admin_context(hass)
    llm_ctx = llm.LLMContext(
        platform="test_yaml_sanitize",
        context=admin_ctx,
        language="en",
        assistant="conversation",
        device_id=None,
    )
    api = await llm.async_get_api(hass, llm.LLM_API_HOME_ASSISTANT, llm_ctx)

    result = await api.async_call_tool(
        llm.ToolInput(
            tool_name="automation__get_config",
            tool_args={"entity_id": "automation.hallway_motion_light"},
        )
    )
    assert not result.error, result.data
    raw_trace: dict[str, Any] = {
        "conversation_trace": [
            {
                "event_type": "tool_call",
                "timestamp": datetime.datetime(2027, 1, 2, 1, 31, tzinfo=datetime.UTC),
                "data": {
                    "tool_name": "automation__get_config",
                    "tool_result": result.data,
                },
            }
        ]
    }

    dumped = yaml_dump(sanitize_yaml_value(raw_trace))
    reloaded = yaml.safe_load(dumped)
    trace_result = reloaded["conversation_trace"][0]["data"]["tool_result"]
    assert trace_result["config"]["id"] == "hallway_motion"
    assert trace_result["config"]["alias"] == "Hallway Motion Light"
