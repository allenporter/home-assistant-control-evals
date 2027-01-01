"""Custom evaluation tests for the control_smoke dataset."""

import pytest
from home_assistant_datasets.scrape import ModelOutput


@pytest.mark.eval_model_outputs
def test_expected_states(model_output: ModelOutput) -> None:
    """Assert no unexpected entity state changes occurred."""
    unexpected_states = model_output.context.get("unexpected_states")
    assert not unexpected_states, (
        f"Unexpected entity state changes: {unexpected_states}"
    )
