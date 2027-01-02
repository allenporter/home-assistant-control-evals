"""Pytest fixtures for collecting Home Assistant admin control & tool-search evals.

Reuses home-assistant-datasets' `pytest_scrape` plugin (which loads
`pytest_synthetic_home` and `pytest_agent` — including `DatasetCard.components`
setup and automatic admin user `Context` provisioning for `LLM_API_HOME_ASSISTANT`)
while adding:
- `WorldDiffFixture` before/after registry & admin-state diffing
- `ToolPoolSnapshot` telemetry capture
"""

from __future__ import annotations

import pathlib
from typing import Any

import pytest
from home_assistant_datasets.datasets.dataset_card import DatasetCard
from home_assistant_datasets.models import ModelConfig
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm

from control_evals.tool_pool import ToolPoolSnapshot, async_snapshot_tool_pool
from control_evals.world_diff import WorldDiffFixture
from control_evals.yaml_config import init_isolated_config_dir

# Load pytest_synthetic_home first so that the synthetic_home_yaml fixture of
# pytest_scrape overrides its default.
pytest_plugins = [
    "home_assistant_datasets.plugins.pytest_synthetic_home",
    "home_assistant_datasets.plugins.pytest_scrape",
]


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
    configure_prerequisites: Any,
    conversation_context: Context | None,
    conversation_agent_id: str,
    merged_model_config: ModelConfig,
    dataset_card: DatasetCard,
) -> ToolPoolSnapshot:
    """Capture a snapshot of the registered LLM tool pool for telemetry."""
    api_ids = _configured_api_ids(merged_model_config, dataset_card)
    loaded_components = (
        sorted({"homeassistant", *dataset_card.components})
        if dataset_card.components
        else None
    )
    return await async_snapshot_tool_pool(
        hass,
        api_ids,
        context=conversation_context,
        loaded_components=loaded_components,
        agent_id=conversation_agent_id,
    )


@pytest.fixture(name="hass_config_dir")
def hass_config_dir_fixture(hass_tmp_config_dir: str) -> str:
    """Provide an isolated per-test config directory wired for YAML reloads."""
    init_isolated_config_dir(pathlib.Path(hass_tmp_config_dir))
    return hass_tmp_config_dir


@pytest.fixture(name="world_diff")
def world_diff_fixture(hass: HomeAssistant) -> WorldDiffFixture:
    """Provide a WorldDiffFixture bound to the active Home Assistant instance."""
    return WorldDiffFixture(hass)
