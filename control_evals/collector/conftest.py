"""Pytest fixtures for collecting Home Assistant admin control & tool-search evals.

Reuses home-assistant-datasets' synthetic_home and scrape plugins while adding:
- Full realistic HA admin component loading (`ADMIN_COMPONENTS`, ~98 tools)
- Admin user `Context` injection composed cleanly with `patch_device_id`
- `WorldDiffFixture` before/after registry & admin-state diffing
- Tool-pool & Pareto trace telemetry capture
"""

from __future__ import annotations

import inspect
from collections.abc import Generator
from typing import Any
from unittest.mock import patch

import pytest
from home_assistant_datasets.datasets.dataset_card import DatasetCard
from home_assistant_datasets.models import ModelConfig
from homeassistant.components.conversation import agent_manager as _conv_agent_manager
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

# Capture the real signature at import time before any pytest fixture patches
# `async_converse` with a MagicMock (e.g. pytest_scrape's `patch_device_id`).
_ASYNC_CONVERSE_SIG = inspect.signature(_conv_agent_manager.async_converse)

from control_evals.tool_pool import (
    ToolPoolSnapshot,
    async_create_admin_context,
    async_setup_admin_components,
    async_snapshot_tool_pool,
)
from control_evals.world_diff import WorldDiffFixture

# Load pytest_synthetic_home before pytest_scrape so pytest_scrape's
# synthetic_home_yaml fixture overrides pytest_synthetic_home's default.
pytest_plugins = [
    "home_assistant_datasets.plugins.pytest_synthetic_home",
    "home_assistant_datasets.plugins.pytest_scrape",
]


@pytest.fixture(name="loaded_admin_components")
async def loaded_admin_components_fixture(hass: HomeAssistant) -> list[str]:
    """Load the full realistic Home Assistant admin component set."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    return await async_setup_admin_components(hass)


@pytest.fixture(name="configure_prerequisites")
async def configure_prerequisites_fixture(
    loaded_admin_components: list[str],
) -> None:
    """Override pytest_agent's prerequisites to load full admin components."""
    assert "homeassistant" in loaded_admin_components


@pytest.fixture(name="admin_context")
async def admin_context_fixture(
    hass: HomeAssistant,
    loaded_admin_components: list[str],
) -> Context:
    """Create an admin user Context authorized for LLM_API_HOME_ASSISTANT."""
    _, context = await async_create_admin_context(hass)
    return context


def _wrap_async_converse_with_admin_context(
    wrapped_async_converse: Any, admin_context: Context
) -> Any:
    """Wrap an async_converse callable so userless calls receive `admin_context`."""

    async def _async_converse_with_admin_context(*args: Any, **kwargs: Any) -> Any:
        bound = _ASYNC_CONVERSE_SIG.bind_partial(*args, **kwargs)
        ctx = bound.arguments.get("context")
        if ctx is None or getattr(ctx, "user_id", None) is None:
            bound.arguments["context"] = admin_context
        return await wrapped_async_converse(*bound.args, **bound.kwargs)

    return _async_converse_with_admin_context


@pytest.fixture(name="patch_admin_context", autouse=True)
def patch_admin_context_fixture(
    admin_context: Context,
    patch_device_id: None,
) -> Generator[None]:
    """Inject admin user Context into conversation.async_converse calls.

    Depends on `patch_device_id` so this wrapper always composes cleanly on top
    of pytest_scrape's device_id patch, and uses the module-level unpatched
    signature to bind positional/keyword `context` safely.
    """
    from homeassistant.components import conversation as conv_mod

    wrapper = _wrap_async_converse_with_admin_context(
        conv_mod.async_converse, admin_context
    )

    with (
        patch(
            "homeassistant.components.conversation.async_converse",
            side_effect=wrapper,
        ),
        patch(
            "homeassistant.components.conversation.services.async_converse",
            side_effect=wrapper,
            create=True,
        ),
        patch(
            "homeassistant.components.conversation.agent_manager.async_converse",
            side_effect=wrapper,
            create=True,
        ),
    ):
        yield


def _configured_api_ids(
    merged_model_config: ModelConfig, dataset_card: DatasetCard
) -> list[str]:
    """Determine which LLM API IDs are active for this model + dataset."""
    raw: Any = None
    for subentry in merged_model_config.subentries_data or []:
        if subentry.get("subentry_type") == "conversation":
            raw = (subentry.get("data") or {}).get("llm_hass_api")
            if raw:
                break
    if not raw and merged_model_config.config_entry_options:
        raw = merged_model_config.config_entry_options.get("llm_hass_api")
    if not raw and merged_model_config.config_entry_data:
        raw = merged_model_config.config_entry_data.get("llm_hass_api")
    if not raw and dataset_card.config_entry_options:
        raw = dataset_card.config_entry_options.get("llm_hass_api")
    if isinstance(raw, str):
        return [raw]
    if isinstance(raw, list) and raw:
        return [str(item) for item in raw]
    return [llm.LLM_API_HOME_ASSISTANT]


@pytest.fixture(name="tool_pool_snapshot")
async def tool_pool_snapshot_fixture(
    hass: HomeAssistant,
    loaded_admin_components: list[str],
    admin_context: Context,
    merged_model_config: ModelConfig,
    dataset_card: DatasetCard,
) -> ToolPoolSnapshot:
    """Capture a snapshot of the registered LLM tool pool for telemetry."""
    api_ids = _configured_api_ids(merged_model_config, dataset_card)
    return await async_snapshot_tool_pool(
        hass,
        api_ids,
        context=admin_context,
        loaded_components=loaded_admin_components,
    )


@pytest.fixture(name="world_diff")
def world_diff_fixture(hass: HomeAssistant) -> WorldDiffFixture:
    """Provide a WorldDiffFixture bound to the active Home Assistant instance."""
    return WorldDiffFixture(hass)
