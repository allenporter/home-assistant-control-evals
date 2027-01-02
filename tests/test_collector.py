"""Tests for the collector with the built-in Assist agent, which needs no API key."""

from __future__ import annotations

import pathlib
import subprocess

import yaml


def test_collect_loads_synthetic_home(tmp_path: pathlib.Path) -> None:
    """Verify the devices of the dataset fixture exist during collection."""
    result = subprocess.run(
        [
            "script/collect",
            "--models=assistant",
            "--models-dir=models",
            "--dataset=datasets/control_assist_admin",
            "--categories=assist_direct",
            "--count=1",
            f"--model-output-dir={tmp_path}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    (output_file,) = (tmp_path / "assistant").glob("admin_home_assist_direct-*.yaml")
    output = yaml.safe_load(output_file.read_text())
    assert output["context"]["missing_expected_states"] == {}
    assert output["response"] == "Turned on the light"
