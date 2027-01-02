"""Validate all model cards in models/ load cleanly without requiring secrets.yaml."""

from __future__ import annotations

import pathlib
from unittest.mock import patch

from home_assistant_datasets.models import read_models


def test_all_model_cards_load_cleanly() -> None:
    """Every YAML card under models/ decodes into a valid ModelConfig."""
    models_dir = pathlib.Path("models")
    read_models.cache_clear()
    try:
        with patch(
            "home_assistant_datasets.secrets.get_secret",
            side_effect=lambda name: f"test-{name}",
        ):
            models = read_models(models_dir)
    finally:
        read_models.cache_clear()

    ids = [m.model_id for m in models.models]
    assert len(ids) == len(set(ids)), f"Duplicate model_ids: {ids}"
    assert {
        "assistant",
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite-minimal",
        "gemini-3.5-flash-lite-low",
        "gemini-3.8-flash",
        "gemini-3.8-flash-low",
        "gemini-helium",
        "gemini-helium-minimal",
        "gemini-helium-low",
        "gpt-6-luna",
        "gpt-6-luna-none",
        "gpt-5.4-mini",
        "gpt-6.1-terra",
        "gpt-6.2-sol",
        "claude-haiku-5-5",
        "claude-sonnet-5-6",
        "claude-sonnet-5-6-tool-search",
        "claude-opus-5-6-tool-search",
    }.issubset(set(ids))
    for model in models.models:
        if "cloud" in model.categories:
            assert model.cost is not None, f"Cloud model {model.model_id} missing cost"
