"""Home Assistant admin tool-pool snapshot and Pareto trace telemetry helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from home_assistant_datasets.metrics.trace_events import (
    AGENT_DETAIL_EVENT_TYPE,
    find_tool_stats,
)
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.auth.models import User
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm

__all__ = [
    "ToolPoolSnapshot",
    "async_create_admin_context",
    "async_snapshot_tool_pool",
    "extract_trace_telemetry",
]


@dataclass(frozen=True)
class ToolPoolSnapshot:
    """Snapshot of the registered LLM tool pool for a collection run."""

    api_ids: list[str]
    loaded_components: list[str]
    total_tools_registered: int
    tools_by_integration: dict[str, int]
    registered_tools: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a YAML/JSON-safe dictionary."""
        return {
            "api_ids": list(self.api_ids),
            "loaded_components": list(self.loaded_components),
            "total_tools_registered": self.total_tools_registered,
            "tools_by_integration": dict(self.tools_by_integration),
            "registered_tools": list(self.registered_tools),
        }


async def async_create_admin_context(
    hass: HomeAssistant,
    *,
    name: str = "Control Eval Admin",
) -> tuple[User, Context]:
    """Create (or reuse) an admin user and return `(user, Context(user_id=...))`."""
    existing = await hass.auth.async_get_users()
    for user in existing:
        if user.name == name and user.is_admin:
            return user, Context(user_id=user.id)
    user = await hass.auth.async_create_user(name, group_ids=[GROUP_ID_ADMIN])
    return user, Context(user_id=user.id)


async def async_snapshot_tool_pool(
    hass: HomeAssistant,
    api_ids: Sequence[str] = (llm.LLM_API_HOME_ASSISTANT,),
    *,
    context: Context | None = None,
    loaded_components: Sequence[str] | None = None,
    agent_id: str | None = None,
) -> ToolPoolSnapshot:
    """Inspect all tools registered on the specified LLM API(s)."""
    if context is None:
        _, context = await async_create_admin_context(hass)

    llm_context = llm.LLMContext(
        platform="control_evals",
        context=context,
        language="en",
        assistant="conversation",
        device_id=None,
        agent_id=agent_id,
    )
    api_list = list(api_ids)
    api_instance = await llm.async_get_api(hass, api_list, llm_context)

    tools_by_integration: dict[str, int] = {}
    tool_names: list[str] = []
    for tool in api_instance.tools:
        tool_names.append(tool.name)
        domain = tool.integration or "unknown"
        tools_by_integration[domain] = tools_by_integration.get(domain, 0) + 1

    return ToolPoolSnapshot(
        api_ids=api_list,
        loaded_components=sorted(
            loaded_components
            if loaded_components is not None
            else list(hass.config.components)
        ),
        total_tools_registered=len(api_instance.tools),
        tools_by_integration=dict(sorted(tools_by_integration.items())),
        registered_tools=sorted(tool_names),
    )


def _deduplicate_streamed_stats(
    raw_stats: Sequence[dict[str, Any]],
) -> list[dict[str, float]]:
    """Collapse repeated per-chunk streaming usage_metadata events into per-turn totals.

    Integrations like `google_generative_ai_conversation` emit an `agent_detail`
    `stats` event on every streamed chunk with identical `input_tokens` and
    monotonically non-decreasing `cached_input_tokens` and `output_tokens`.
    Some models (e.g. `gemini-3.8-flash`) also finalize `cached_input_tokens`
    (0 -> >0) and adjust `input_tokens` upward on the final stream chunk while
    keeping `output_tokens` unchanged. Collapsing both patterns yields one
    record per actual LLM API request.
    """
    turns: list[dict[str, float]] = []
    turn_closed = False
    for stats in raw_stats:
        input_tokens = float(stats.get("input_tokens") or 0)
        cached_tokens = float(stats.get("cached_input_tokens") or 0)
        output_tokens = float(stats.get("output_tokens") or 0)
        if not turns:
            turns.append(
                {
                    "input_tokens": input_tokens,
                    "cached_input_tokens": cached_tokens,
                    "output_tokens": output_tokens,
                }
            )
            turn_closed = False
            continue

        prev = turns[-1]
        same_input_stream = (
            prev["input_tokens"] == input_tokens
            and cached_tokens >= prev["cached_input_tokens"]
            and output_tokens >= prev["output_tokens"]
        )
        final_billing_chunk = (
            not turn_closed
            and prev["cached_input_tokens"] == 0
            and cached_tokens > 0
            and input_tokens >= prev["input_tokens"]
            and output_tokens == prev["output_tokens"]
            and output_tokens > 0
        )
        if same_input_stream or final_billing_chunk:
            if output_tokens > 0 and output_tokens == prev["output_tokens"]:
                turn_closed = True
            prev["input_tokens"] = input_tokens
            prev["cached_input_tokens"] = cached_tokens
            prev["output_tokens"] = output_tokens
        else:
            turns.append(
                {
                    "input_tokens": input_tokens,
                    "cached_input_tokens": cached_tokens,
                    "output_tokens": output_tokens,
                }
            )
            turn_closed = False
    return turns


def extract_trace_telemetry(
    conversation_trace: Sequence[dict[str, Any]],
    *,
    tool_pool: ToolPoolSnapshot | None = None,
    duration_ms: float | None = None,
) -> dict[str, Any]:
    """Extract Pareto tool-search and execution telemetry from a conversation trace.

    Delegates multi-turn tool-call and per-turn tool-count extraction to
    `home_assistant_datasets.metrics.trace_events.find_tool_stats`, while
    deduplicating per-chunk streaming `agent_detail.stats` events for accurate
    Gemini round-trip and token totals.
    """
    trace_list = list(conversation_trace)
    tool_stats = find_tool_stats(
        trace_list,
        total_tools_registered=(
            tool_pool.total_tools_registered if tool_pool is not None else None
        ),
    )

    raw_stats: list[dict[str, Any]] = [
        stats
        for event in trace_list
        if isinstance(event, dict)
        and str(event.get("event_type", "")) == AGENT_DETAIL_EVENT_TYPE
        and isinstance(data := event.get("data"), dict)
        and isinstance(stats := data.get("stats"), dict)
    ]
    dedup_turns = _deduplicate_streamed_stats(raw_stats)

    tools_called = list(dict.fromkeys(tool_stats.tools_called))

    telemetry: dict[str, Any] = {
        "total_tools_registered": tool_stats.total_tools_registered,
        "tools_sent_per_turn": list(tool_stats.tools_sent_per_turn),
        "max_tools_sent": tool_stats.max_tools_sent,
        "avg_tools_sent": tool_stats.avg_tools_sent,
        "tool_calls": list(tool_stats.tool_calls),
        "tools_called": tools_called,
        "tool_call_count": len(tool_stats.tool_calls),
        "round_trips": max(len(dedup_turns), len(tool_stats.tools_sent_per_turn)),
    }
    if duration_ms is not None:
        telemetry["duration_ms"] = round(float(duration_ms), 2)

    if dedup_turns:
        total_input = sum(t["input_tokens"] for t in dedup_turns)
        total_cached = sum(t["cached_input_tokens"] for t in dedup_turns)
        total_output = sum(t["output_tokens"] for t in dedup_turns)
        telemetry["token_stats"] = {
            "input_tokens": int(total_input)
            if total_input.is_integer()
            else total_input,
            "cached_input_tokens": (
                int(total_cached) if total_cached.is_integer() else total_cached
            ),
            "output_tokens": (
                int(total_output) if total_output.is_integer() else total_output
            ),
            "cache_ratio": (
                round(total_cached / total_input, 3) if total_input else 0.0
            ),
            "llm_requests": len(dedup_turns),
        }

    return telemetry
