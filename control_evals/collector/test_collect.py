"""Collector for Home Assistant admin control and tool-search evaluations."""

from __future__ import annotations

import dataclasses
import logging
import uuid
from typing import Any

import pytest
from home_assistant_datasets.agent import ConversationAgent
from home_assistant_datasets.datasets.assist_eval_task import EvalTask
from home_assistant_datasets.scrape import ModelOutput, ModelOutputWriter
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from control_evals.entity_states import (
    capture_synthetic_entity_states,
    compute_entity_state_diffs,
)
from control_evals.tool_pool import ToolPoolSnapshot, extract_trace_telemetry
from control_evals.world_diff import WorldDiffFixture
from control_evals.world_seed import (
    async_apply_world_seed,
    task_metadata_from_eval_task,
)
from control_evals.yaml_config import sanitize_yaml_value

_LOGGER = logging.getLogger(__name__)


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize("expected_lingering_tasks", [True])
async def test_collect_control(
    hass: HomeAssistant,
    agent: ConversationAgent,
    model_id: str,
    model_output_writer: ModelOutputWriter,
    eval_task: EvalTask,
    synthetic_home_config_entry: ConfigEntry | None,
    entity_registry: er.EntityRegistry,
    world_diff: WorldDiffFixture,
    tool_pool_snapshot: ToolPoolSnapshot,
) -> None:
    """Collect model outputs with WorldDiff and tool-pool telemetry."""
    task_meta = task_metadata_from_eval_task(eval_task)
    if task_meta.world_seed:
        await async_apply_world_seed(hass, task_meta.world_seed)

    await world_diff.async_capture_baseline()
    before_states = capture_synthetic_entity_states(
        hass, synthetic_home_config_entry, entity_registry
    )

    task: dict[str, Any] = {"input_text": eval_task.input_text}
    if eval_task.action.expect_changes:
        task["expect_changes"] = {
            k: dataclasses.asdict(v) for k, v in eval_task.action.expect_changes.items()
        }
    if eval_task.action.expect_response:
        task["expect_response"] = eval_task.action.expect_response
    if eval_task.action.expect_tool_call:
        task["expect_tool_call"] = eval_task.action.expect_tool_call.to_dict()
    if task_meta_dict := task_meta.to_task_dict():
        task["metadata"] = task_meta_dict

    response = await agent.async_process(hass, eval_task.input_text)
    await hass.async_block_till_done()

    diff = await world_diff.async_diff()
    after_states = capture_synthetic_entity_states(
        hass, synthetic_home_config_entry, entity_registry
    )
    unexpected_states, missing_expected_states = compute_entity_state_diffs(
        before_states,
        after_states,
        eval_task.action.expect_changes,
        eval_task.action.ignore_changes,
        diff,
    )

    trace_context = agent.trace_context()
    conversation_trace = trace_context.get("conversation_trace") or []
    duration_ms = trace_context.get("duration_ms")
    telemetry = extract_trace_telemetry(
        conversation_trace,
        tool_pool=tool_pool_snapshot,
        duration_ms=duration_ms,
    )

    context: dict[str, Any] = {
        "unexpected_states": unexpected_states,
        "missing_expected_states": missing_expected_states,
        "world_diff": diff.to_dict(),
        "world_diff_is_empty": diff.is_empty,
        "total_tools_registered": tool_pool_snapshot.total_tools_registered,
        "tool_pool": tool_pool_snapshot.to_dict(),
        "telemetry": telemetry,
    }
    context.update(trace_context)

    output = ModelOutput(
        uuid=str(uuid.uuid4()),
        model_id=model_id,
        task_id=eval_task.task_id,
        category=eval_task.category,
        task=sanitize_yaml_value(task),
        response=response if type(response) is str else str(response),
        context=sanitize_yaml_value(context),
    )
    _LOGGER.debug(
        "Collected control output %s (world_diff_empty=%s, tools=%d)",
        output.task_id,
        diff.is_empty,
        tool_pool_snapshot.total_tools_registered,
    )
    model_output_writer.write(output)
