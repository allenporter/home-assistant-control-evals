"""Tests for Home Assistant admin tool-pool loading and trace telemetry."""

from __future__ import annotations

import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import llm

from control_evals.tool_pool import (
    ADMIN_COMPONENTS,
    ToolPoolSnapshot,
    async_create_admin_context,
    async_setup_admin_components,
    async_snapshot_tool_pool,
    extract_trace_telemetry,
)


async def test_setup_admin_components_and_tool_pool(hass: HomeAssistant) -> None:
    """Full realistic admin component set registers a large homeassistant tool pool."""
    loaded = await async_setup_admin_components(hass)
    assert set(ADMIN_COMPONENTS).issubset(set(loaded))

    _, admin_ctx = await async_create_admin_context(hass)
    snapshot = await async_snapshot_tool_pool(
        hass,
        [llm.LLM_API_HOME_ASSISTANT],
        context=admin_ctx,
        loaded_components=loaded,
    )

    assert snapshot.api_ids == ["homeassistant"]
    assert snapshot.total_tools_registered >= 90
    assert snapshot.tools_by_integration["config"] >= 25
    assert "config__update_entity_settings" in snapshot.registered_tools
    assert "repairs__ignore_issue" in snapshot.registered_tools
    assert "system_log__get_entries" in snapshot.registered_tools
    assert "search__search" in snapshot.registered_tools
    assert "logger__set_log_level" in snapshot.registered_tools

    serialized = snapshot.to_dict()
    assert serialized["total_tools_registered"] == snapshot.total_tools_registered


async def test_homeassistant_api_requires_admin_context(hass: HomeAssistant) -> None:
    """Calling the homeassistant LLM API without an admin user raises Unauthorized."""
    await async_setup_admin_components(hass, ("homeassistant", "llm", "config"))

    with pytest.raises(Unauthorized):
        await async_snapshot_tool_pool(
            hass,
            [llm.LLM_API_HOME_ASSISTANT],
            context=Context(),
        )


def test_extract_trace_telemetry_pareto_metrics() -> None:
    """Pareto telemetry tracks registered pool size, per-turn tools sent, calls, and tokens."""
    pool = ToolPoolSnapshot(
        api_ids=["homeassistant"],
        loaded_components=["config", "search"],
        total_tools_registered=98,
        tools_by_integration={"config": 30, "search": 2},
        registered_tools=["config__update_entity_settings", "search__search"],
    )
    trace = [
        {
            "event_type": "agent_detail",
            "data": {
                "tools": [{"name": "search__search"}, {"name": "tool_search"}],
                "stats": {
                    "input_tokens": 1000,
                    "cached_input_tokens": 800,
                    "output_tokens": 50,
                },
            },
        },
        {
            "event_type": "tool_call",
            "data": {
                "tool_name": "search__search",
                "tool_args": {"query": "garage wifi"},
            },
        },
        {
            "event_type": "agent_detail",
            "data": {
                "tools": [
                    {"name": "search__search"},
                    {"name": "tool_search"},
                    {"name": "config__update_entity_settings"},
                ],
                "stats": {
                    "input_tokens": 1200,
                    "cached_input_tokens": 1000,
                    "output_tokens": 70,
                },
            },
        },
        {
            "event_type": "tool_call",
            "data": {
                "tool_name": "config__update_entity_settings",
                "tool_args": {
                    "entity_id": "sensor.garage_wifi_signal",
                    "disabled_by": "user",
                },
            },
        },
    ]

    telemetry = extract_trace_telemetry(trace, tool_pool=pool, duration_ms=412.5)
    assert telemetry["total_tools_registered"] == 98
    assert telemetry["tools_sent_per_turn"] == [2, 3]
    assert telemetry["max_tools_sent"] == 3
    assert telemetry["avg_tools_sent"] == 2.5
    assert telemetry["tools_called"] == [
        "search__search",
        "config__update_entity_settings",
    ]
    assert telemetry["tool_call_count"] == 2
    assert telemetry["round_trips"] == 2
    assert telemetry["duration_ms"] == 412.5
    assert telemetry["token_stats"]["input_tokens"] == 2200
    assert telemetry["token_stats"]["cached_input_tokens"] == 1800
    assert telemetry["token_stats"]["output_tokens"] == 120
    assert telemetry["token_stats"]["cache_ratio"] == round(1800 / 2200, 3)


def test_extract_trace_telemetry_deduplicates_streamed_stats() -> None:
    """Repeated streaming usage_metadata chunks collapse to one record per LLM turn."""
    trace = [
        {"event_type": "agent_detail", "data": {"tools": [{"name": "a"}]}},
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18000,
                    "cached_input_tokens": 16000,
                    "output_tokens": None,
                }
            },
        },
        {
            "event_type": "tool_call",
            "data": {"tool_name": "config__create_label", "tool_args": {}},
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18000,
                    "cached_input_tokens": 16000,
                    "output_tokens": 25,
                }
            },
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18200,
                    "cached_input_tokens": 0,
                    "output_tokens": 5,
                }
            },
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18200,
                    "cached_input_tokens": 16000,
                    "output_tokens": 15,
                }
            },
        },
    ]
    telemetry = extract_trace_telemetry(trace)
    assert telemetry["round_trips"] == 2
    assert telemetry["token_stats"] == {
        "input_tokens": 36200,
        "cached_input_tokens": 32000,
        "output_tokens": 40,
        "cache_ratio": round(32000 / 36200, 3),
        "llm_requests": 2,
    }


def test_extract_trace_telemetry_deduplicates_final_billing_chunk_input_bump() -> None:
    """Gemini 3.8 final stream chunks bump input_tokens when finalizing cache; collapse them."""
    trace = [
        # Turn 1: already closed by duplicate chunk (cached=0); Turn 2 must NOT merge into it
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 17957,
                    "cached_input_tokens": 0,
                    "output_tokens": 20,
                }
            },
        },
        {
            "event_type": "tool_call",
            "data": {"tool_name": "system_log__get_entries", "tool_args": {}},
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 17957,
                    "cached_input_tokens": 0,
                    "output_tokens": 20,
                }
            },
        },
        # Turn 2: intermediate chunk cached=0, then final billing chunk bumps input_tokens + cache
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18320,
                    "cached_input_tokens": 0,
                    "output_tokens": 20,
                }
            },
        },
        {
            "event_type": "tool_call",
            "data": {"tool_name": "system_log__get_entries", "tool_args": {}},
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18437,
                    "cached_input_tokens": 15951,
                    "output_tokens": 20,
                }
            },
        },
        # Turn 3: streamed text chunks then final billing chunk bumps input_tokens + cache
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18842,
                    "cached_input_tokens": 0,
                    "output_tokens": 15,
                }
            },
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18842,
                    "cached_input_tokens": 0,
                    "output_tokens": 73,
                }
            },
        },
        {
            "event_type": "agent_detail",
            "data": {
                "stats": {
                    "input_tokens": 18990,
                    "cached_input_tokens": 16497,
                    "output_tokens": 73,
                }
            },
        },
    ]
    telemetry = extract_trace_telemetry(trace)
    assert telemetry["round_trips"] == 3
    assert telemetry["token_stats"] == {
        "input_tokens": 17957 + 18437 + 18990,
        "cached_input_tokens": 15951 + 16497,
        "output_tokens": 20 + 20 + 73,
        "cache_ratio": round((15951 + 16497) / (17957 + 18437 + 18990), 3),
        "llm_requests": 3,
    }


async def test_admin_context_wrapper_composes_with_mocked_device_id() -> None:
    """Admin context injection works with positional args and MagicMock-wrapped async_converse."""
    from unittest.mock import MagicMock

    from control_evals.collector.conftest import (
        _wrap_async_converse_with_admin_context,
    )

    captured: list[dict] = []

    async def fake_real_converse(
        hass,
        text,
        conversation_id,
        context,
        language=None,
        agent_id=None,
        device_id=None,
    ):
        captured.append({"context": context, "device_id": device_id, "text": text})
        return "ok"

    # Simulate pytest_scrape's patch_device_id wrapping async_converse in a MagicMock
    async def add_device_id(*args, **kwargs):
        kwargs["device_id"] = "dev_123"
        return await fake_real_converse(*args, **kwargs)

    mocked_by_device_id = MagicMock(side_effect=add_device_id)
    admin_ctx = Context(user_id="admin-user-1")
    wrapped = _wrap_async_converse_with_admin_context(mocked_by_device_id, admin_ctx)

    # Positional userless Context (args[3])
    await wrapped("hass", "hello", None, Context())
    # Keyword missing Context
    await wrapped("hass", "world", None, context=None)
    # Existing authenticated Context is preserved
    custom_ctx = Context(user_id="custom-user")
    await wrapped("hass", "keep", None, custom_ctx)

    assert captured[0] == {
        "context": admin_ctx,
        "device_id": "dev_123",
        "text": "hello",
    }
    assert captured[1] == {
        "context": admin_ctx,
        "device_id": "dev_123",
        "text": "world",
    }
    assert captured[2] == {
        "context": custom_ctx,
        "device_id": "dev_123",
        "text": "keep",
    }
