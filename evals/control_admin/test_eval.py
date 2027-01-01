"""Offline evaluation tests for the control_admin dataset.

Grades collected ModelOutputs deterministically using `WorldDiff`,
`unexpected_states`, response matchers, and Pareto tool-pool telemetry
without re-calling any LLM.
"""

from __future__ import annotations

import pytest
from home_assistant_datasets.scrape import ModelOutput

from control_evals.grader import grade_model_output


@pytest.mark.eval_model_outputs
def test_control_admin_outcome(model_output: ModelOutput) -> None:
    """Assert expected admin world mutations, response content, and zero side effects."""
    result = grade_model_output(model_output)
    assert result.passed, "; ".join(result.failures)
