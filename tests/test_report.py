"""Unit tests for the Pareto telemetry summary report builder."""

from __future__ import annotations

import pathlib

from home_assistant_datasets.scrape import ModelOutput, ModelOutputWriter

from control_evals.report import (
    build_pareto_report,
    build_reports_readme,
    format_markdown_table,
    load_model_outputs,
    main,
)


def _sample_outputs() -> list[ModelOutput]:
    return [
        ModelOutput(
            uuid="1",
            model_id="full-tools",
            task_id="t1",
            category="direct_lexical",
            task={
                "task_slice": "direct_lexical",
                "expect_tools": ["config__create_label"],
                "expect_world_diff": {
                    "labels": {"added": [{"name": {"$casefold": "Battery Low"}}]}
                },
            },
            response="Created label Battery Low.",
            context={
                "unexpected_states": {},
                "world_diff": {
                    "labels": {"added": {"battery_low": {"name": "Battery Low"}}}
                },
                "telemetry": {
                    "total_tools_registered": 98,
                    "tools_sent_per_turn": [98, 98],
                    "avg_tools_sent": 98.0,
                    "tool_call_count": 1,
                    "tools_called": ["config__create_label"],
                    "round_trips": 2,
                    "duration_ms": 500.0,
                    "token_stats": {
                        "input_tokens": 12000,
                        "cached_input_tokens": 6000,
                        "output_tokens": 80,
                    },
                },
            },
        ),
        ModelOutput(
            uuid="2",
            model_id="tool-search",
            task_id="t1",
            category="direct_lexical",
            task={
                "task_slice": "direct_lexical",
                "expect_tools": ["config__create_label"],
                "expect_world_diff": {
                    "labels": {"added": [{"name": {"$casefold": "Battery Low"}}]}
                },
            },
            response="Created label Battery Low.",
            context={
                "unexpected_states": {},
                "world_diff": {
                    "labels": {"added": {"battery_low": {"name": "Battery Low"}}}
                },
                "telemetry": {
                    "total_tools_registered": 98,
                    "tools_sent_per_turn": [1, 4],
                    "avg_tools_sent": 2.5,
                    "tool_call_count": 2,
                    "tools_called": ["tool_search", "config__create_label"],
                    "round_trips": 2,
                    "duration_ms": 620.0,
                    "token_stats": {
                        "input_tokens": 2500,
                        "cached_input_tokens": 2000,
                        "output_tokens": 110,
                    },
                },
            },
        ),
        ModelOutput(
            uuid="3",
            model_id="tool-search",
            task_id="t2",
            category="restraint_noop",
            task={
                "task_slice": "restraint_noop",
                "forbid_mutations": True,
            },
            response="Deleted it.",
            context={
                "unexpected_states": {},
                "world_diff": {"areas": {"removed": {"office": {"name": "Office"}}}},
                "telemetry": {
                    "total_tools_registered": 98,
                    "tools_sent_per_turn": [1, 3],
                    "avg_tools_sent": 2.0,
                    "tool_call_count": 2,
                    "tools_called": ["tool_search", "config__delete_area"],
                    "round_trips": 2,
                    "duration_ms": 480.0,
                    "token_stats": {
                        "input_tokens": 2100,
                        "cached_input_tokens": 1500,
                        "output_tokens": 70,
                    },
                },
            },
        ),
    ]


def test_build_pareto_report_and_cli(tmp_path: pathlib.Path) -> None:
    """Pareto report summarizes pass rate, recall, unintended mutations, tools/turn, and tokens."""
    for output in _sample_outputs():
        model_dir = tmp_path / (output.model_id or "unknown")
        model_dir.mkdir(parents=True, exist_ok=True)
        ModelOutputWriter(model_dir / f"{output.task_id}.yaml").write(output)

    loaded = load_model_outputs(tmp_path)
    assert len(loaded) == 3

    overall, by_slice = build_pareto_report(loaded)
    by_id = {row.model_id: row for row in overall}

    full = by_id["full-tools"]
    assert full.passed == 1
    assert full.total == 1
    assert full.pass_rate == 1.0
    assert full.tool_recall == 1.0
    assert full.unintended_mutation_rate == 0.0
    assert full.total_tools_registered == 98
    assert full.avg_tools_sent == 98.0
    assert full.cache_ratio == 0.5

    ts = by_id["tool-search"]
    assert ts.passed == 1
    assert ts.total == 2
    assert ts.pass_rate == 0.5
    assert ts.unintended_mutations == 1
    assert ts.unintended_mutation_rate == 0.5
    assert ts.avg_tools_sent == 2.25
    assert ts.avg_input_tokens == 2300.0
    assert ts.cache_ratio == round(3500 / 4600, 3)

    assert len(by_slice) == 3
    md = format_markdown_table(overall, include_slice=False)
    assert "full-tools" in md
    assert "tool-search" in md
    assert "Out Tok" not in md
    assert "12.0k" in md
    assert "2.3k" in md
    assert "98/98" in md
    assert "2.2/98" in md

    rc = main(["--model-output-dir", str(tmp_path), "--write-yaml"])
    assert rc == 0
    assert (tmp_path / "pareto-report.yaml").exists()


def test_build_reports_readme(tmp_path: pathlib.Path) -> None:
    """build_reports_readme discovers dataset/version dirs, ranks models, and renders SVG."""
    import xml.etree.ElementTree as ET

    run_dir = tmp_path / "control_admin" / "2027.1.0b0"
    for output in _sample_outputs():
        model_dir = run_dir / (output.model_id or "unknown")
        model_dir.mkdir(parents=True, exist_ok=True)
        ModelOutputWriter(model_dir / f"{output.task_id}.yaml").write(output)

    readme = build_reports_readme(tmp_path, write_artifacts=True)
    assert "## `control_admin` (Home Assistant `2027.1.0b0`)" in readme
    assert (
        "![control_admin Pareto chart](control_admin/2027.1.0b0/pareto.svg)" in readme
    )
    assert "[full-tools](control_admin/2027.1.0b0/full-tools/)" in readme
    assert "[tool-search](control_admin/2027.1.0b0/tool-search/)" in readme
    assert readme.index("[full-tools]") < readme.index("[tool-search]")
    assert (run_dir / "pareto-report.yaml").exists()

    svg_path = run_dir / "pareto.svg"
    assert svg_path.exists()
    svg_text = svg_path.read_text()
    root = ET.fromstring(svg_text)
    assert root.tag.endswith("svg")
    assert "full-tools" in svg_text
    assert "tool-search" in svg_text

    assert main(["--validate-only", "--reports-dir", str(tmp_path)]) == 0
    assert main(["--build-readme", "--reports-dir", str(tmp_path)]) == 0
    assert (tmp_path / "README.md").exists()


def test_chart_label_placement_avoids_overlaps() -> None:
    """Clustered points near 100% pass rate should never produce overlapping label boxes."""
    from control_evals.chart import _boxes_overlap, _place_labels

    ox, oy, pw, ph = 540.0, 100.0, 370.0, 210.0
    # Mirrors our real latency panel where 2.5-flash and 3.5-flash-lite are ~1.5px apart in X
    screen_points = [
        ("gemini-2.5-flash", 2146.0, 100.0, ox + 99.2, oy, "#2563eb"),
        ("gemini-helium", 6500.0, 100.0, ox + 300.6, oy, "#ea580c"),
        ("gemini-3.5-flash-lite", 2177.0, 95.0, ox + 100.7, oy + 10.5, "#059669"),
        ("gemini-2.5-flash-lite", 1244.0, 60.0, ox + 57.5, oy + 84.0, "#9333ea"),
    ]
    placements = _place_labels(screen_points, ox=ox, oy=oy, pw=pw, ph=ph)
    boxes = [p[7] for p in placements]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            assert not _boxes_overlap(boxes[i], boxes[j]), (
                f"Labels {placements[i][0]} and {placements[j][0]} overlapped: "
                f"{boxes[i]} vs {boxes[j]}"
            )
        for _, _, _, px, py, _ in screen_points:
            dot_box = (px - 5.0, py - 5.0, px + 5.0, py + 5.0)
            assert not _boxes_overlap(boxes[i], dot_box), (
                f"Label {placements[i][0]} overlapped dot at ({px}, {py})"
            )
