"""Dataset validation tests for datasets/control_admin."""

from __future__ import annotations

import pathlib

from home_assistant_datasets.datasets.assist_data_loader import read_dataset_records
from home_assistant_datasets.datasets.assist_eval_task import (
    generate_assist_eval_tasks,
)
from home_assistant_datasets.datasets.dataset_card import read_dataset_card

from control_evals.world_seed import task_metadata_from_eval_task

DATASET_DIR = pathlib.Path("datasets/control_admin")


def test_control_admin_dataset_slice_balance() -> None:
    """Verify v0 control_admin dataset loads cleanly and matches target slice mix."""
    card = read_dataset_card(DATASET_DIR)
    assert card.name == "control_admin"
    assert card.config_entry_options == {"llm_hass_api": ["homeassistant"]}
    assert card.collect_path == "control_evals/collector"
    assert card.components is not None
    assert "config" in card.components
    assert "repairs" in card.components

    records = list(read_dataset_records(card))
    tasks = [
        task
        for record in records
        for task in generate_assist_eval_tasks(record, count=1)
    ]
    assert len(tasks) == 20

    slice_counts: dict[str, int] = {}
    for task in tasks:
        meta = task_metadata_from_eval_task(task)
        assert meta.task_slice is not None
        slice_counts[meta.task_slice] = slice_counts.get(meta.task_slice, 0) + 1

    assert slice_counts == {
        "direct_lexical": 4,
        "semantic_gap": 6,
        "confusable_neighbors": 4,
        "multi_tool_chains": 4,
        "restraint_noop": 2,
    }
