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
        "![control_admin Pass Rate vs. Latency](control_admin/2027.1.0b0/pareto.svg)"
        in readme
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


def test_build_reports_readme_orders_assist_admin_first(
    tmp_path: pathlib.Path,
) -> None:
    """build_reports_readme orders control_assist_admin ahead of control_admin."""
    for dataset in ("control_admin", "control_assist_admin"):
        run_dir = tmp_path / dataset / "2027.1.0b0"
        for output in _sample_outputs():
            model_dir = run_dir / (output.model_id or "unknown")
            model_dir.mkdir(parents=True, exist_ok=True)
            ModelOutputWriter(model_dir / f"{output.task_id}.yaml").write(output)

    readme = build_reports_readme(tmp_path, write_artifacts=False)
    assert readme.index("## `control_assist_admin`") < readme.index(
        "## `control_admin`"
    )


def test_chart_label_placement_avoids_overlaps_and_crossings() -> None:
    """Clustered and 100%-tied points stay inside bounds with no overlaps or crossings."""
    from control_evals.chart import (
        _boxes_overlap,
        _place_labels,
        _ScreenPoint,
        _segments_intersect,
        _untrimmed_leader_segments,
    )

    ox, oy, pw, ph = 70.0, 82.0, 696.0, 326.0
    # Mirrors control_admin where three models sit within ~115ms at 100% pass rate
    screen_points = [
        _ScreenPoint(
            "gemini-2.5-flash", 2146.0, 100.0, ox + 213.9, oy + 16.0, "#2563eb", True
        ),
        _ScreenPoint(
            "gemini-3.5-flash-lite-low",
            2240.0,
            100.0,
            ox + 225.7,
            oy + 16.0,
            "#2563eb",
            False,
        ),
        _ScreenPoint(
            "gemini-3.5-flash-lite-minimal",
            2261.0,
            100.0,
            ox + 228.3,
            oy + 16.0,
            "#2563eb",
            False,
        ),
        _ScreenPoint(
            "gemini-3.5-flash-lite",
            2177.0,
            95.0,
            ox + 217.8,
            oy + 140.0,
            "#2563eb",
            False,
        ),
        _ScreenPoint(
            "gemini-helium-minimal",
            4414.0,
            100.0,
            ox + 416.0,
            oy + 16.0,
            "#2563eb",
            False,
        ),
        _ScreenPoint(
            "gemini-2.5-flash-lite",
            1244.0,
            60.0,
            ox + 60.1,
            oy + 287.0,
            "#2563eb",
            True,
        ),
    ]
    placements = _place_labels(screen_points, ox=ox, oy=oy, pw=pw, ph=ph)

    for i, pl_i in enumerate(placements):
        assert pl_i.box[0] >= ox + 4.0, f"{pl_i.label} crossed left axis: {pl_i.box}"
        assert pl_i.box[2] <= ox + pw - 4.0, (
            f"{pl_i.label} crossed right edge: {pl_i.box}"
        )
        for j in range(i + 1, len(placements)):
            pl_j = placements[j]
            assert not _boxes_overlap(pl_i.box, pl_j.box), (
                f"Labels {pl_i.label} and {pl_j.label} overlapped: {pl_i.box} vs {pl_j.box}"
            )
            segs_i = _untrimmed_leader_segments(pl_i.px, pl_i.py, pl_i.leader)
            segs_j = _untrimmed_leader_segments(pl_j.px, pl_j.py, pl_j.leader)
            assert not any(
                _segments_intersect(a0, a1, b0, b1)
                for a0, a1 in segs_i
                for b0, b1 in segs_j
            ), f"Leaders for {pl_i.label} and {pl_j.label} crossed"
        for pt in screen_points:
            dot_box = (pt.px - 5.0, pt.py - 5.0, pt.px + 5.0, pt.py + 5.0)
            assert not _boxes_overlap(pl_i.box, dot_box), (
                f"Label {pl_i.label} overlapped dot {pt.label}"
            )


def test_render_pareto_svg_broken_y_and_family_legend() -> None:
    """Broken Y-axis activates for low outliers and renders provider family legends."""
    import xml.etree.ElementTree as ET

    from control_evals.chart import render_pareto_svg
    from control_evals.report import ParetoSummaryRow

    def _row(model_id: str, pass_rate: float, duration_ms: float) -> ParetoSummaryRow:
        return ParetoSummaryRow(
            model_id=model_id,
            slice="all",
            passed=round(pass_rate * 100),
            total=100,
            pass_rate=pass_rate,
            tool_recall=1.0,
            unintended_mutations=0,
            unintended_mutation_rate=0.0,
            total_tools_registered=106,
            avg_tools_sent=106.0,
            avg_round_trips=3.0,
            avg_tool_calls=2.5,
            avg_input_tokens=50_000.0,
            cache_ratio=0.5,
            avg_output_tokens=100.0,
            avg_duration_ms=duration_ms,
        )

    rows = [
        _row("gemini-3.5-flash-lite-low", 0.98, 2500.0),
        _row("claude-sonnet-4-6", 0.96, 4200.0),
        _row("gpt-6.1-terra", 0.95, 3700.0),
        _row("gpt-5.4-mini", 0.90, 2450.0),
        _row("gemini-2.5-flash-lite", 0.38, 1400.0),
    ]
    svg_broken = render_pareto_svg(rows, title="Multi-Provider Test")
    assert ET.fromstring(svg_broken).tag.endswith("svg")
    assert "axis break (low outliers below)" in svg_broken
    assert "Gemini" in svg_broken
    assert "OpenAI" in svg_broken
    assert "Anthropic" in svg_broken

    # Without a large outlier gap, no axis break should be rendered
    svg_linear = render_pareto_svg(rows[:-1], title="No Outlier Test")
    assert ET.fromstring(svg_linear).tag.endswith("svg")
    assert "axis break" not in svg_linear

    # Empty / zero-duration rows should still render valid SVG
    svg_empty = render_pareto_svg([], title="Empty Test")
    assert ET.fromstring(svg_empty).tag.endswith("svg")


def test_render_cost_pareto_svg_and_load_model_costs(tmp_path: pathlib.Path) -> None:
    """load_model_costs parses model cards without secrets.yaml and renders cache-adjusted cost SVG."""
    import xml.etree.ElementTree as ET

    from control_evals.chart import render_cost_pareto_svg
    from control_evals.report import ModelCostRates, load_model_costs

    costs = load_model_costs(pathlib.Path("models"))
    assert costs["gemini-3.5-flash-lite-low"] == ModelCostRates(0.30, 0.03, 2.50)
    assert costs["gemini-helium"] == ModelCostRates(1.50, 0.075, 7.50)
    assert costs["gpt-6.2-sol"] == ModelCostRates(2.00, 0.10, 10.00)
    assert costs["claude-opus-5-6-tool-search"] == ModelCostRates(4.00, 0.20, 20.00)

    rates = ModelCostRates(1.0, 0.1, 5.0)
    overall, _ = build_pareto_report(
        _sample_outputs(),
        model_costs={"full-tools": rates, "tool-search": rates},
    )
    by_id = {row.model_id: row for row in overall}
    # full-tools: (6000 * 1.0 + 6000 * 0.1 + 80 * 5.0) / 10_000 = 0.70
    assert by_id["full-tools"].avg_cost_per_100_usd == 0.7
    # tool-search: avg in=2300, avg cached=1750, uncached=550, avg out=90
    # (550 * 1.0 + 1750 * 0.1 + 90 * 5.0) / 10_000 = 0.1175
    assert by_id["tool-search"].avg_cost_per_100_usd == 0.117

    svg_cost = render_cost_pareto_svg(overall, title="Cost Test")
    assert ET.fromstring(svg_cost).tag.endswith("svg")
    assert "Pass Rate vs. Est. Cost / 100 Tasks" in svg_cost
    assert "full-tools" in svg_cost
    assert "tool-search" in svg_cost
    assert "$" in svg_cost

    # Verify build_reports_readme writes pareto-cost.svg when model costs exist
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    for mid in ("full-tools", "tool-search"):
        (models_dir / f"{mid}.yaml").write_text(
            f"model_id: {mid}\ncost:\n  input_tokens: 1.0\n  cached_input_tokens: 0.1\n  output_tokens: 5.0\n"
        )
    run_dir = tmp_path / "reports" / "control_assist_admin" / "2027.1.0b0"
    for output in _sample_outputs():
        model_dir = run_dir / (output.model_id or "unknown")
        model_dir.mkdir(parents=True, exist_ok=True)
        ModelOutputWriter(model_dir / f"{output.task_id}.yaml").write(output)

    # Default build_reports_readme omits pareto-cost.svg and $/100 until HA exposes full cost telemetry
    readme_default = build_reports_readme(
        tmp_path / "reports", write_artifacts=True, models_dir=models_dir
    )
    assert not (run_dir / "pareto-cost.svg").exists()
    assert "pareto-cost.svg" not in readme_default
    assert "$/100" not in readme_default

    # Opt-in include_cost_chart=True renders pareto-cost.svg and $/100 column
    readme_cost = build_reports_readme(
        tmp_path / "reports",
        write_artifacts=True,
        models_dir=models_dir,
        include_cost_chart=True,
    )
    assert (run_dir / "pareto-cost.svg").exists()
    assert "pareto-cost.svg" in readme_cost
    assert "$/100" in readme_cost
