"""Pareto summary report builder for collected Home Assistant control evaluations."""

from __future__ import annotations

import argparse
import pathlib
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, TypeGuard

import yaml
from home_assistant_datasets.metrics.scrape_reader import (
    model_output_files,
    read_model_output,
)
from home_assistant_datasets.scrape import ModelOutput
from home_assistant_datasets.yaml_loaders import yaml_dump

from control_evals.chart import render_cost_pareto_svg, render_pareto_svg
from control_evals.grader import grade_model_output
from control_evals.tool_pool import extract_trace_telemetry

__all__ = [
    "ModelCostRates",
    "ParetoSummaryRow",
    "build_pareto_report",
    "build_reports_readme",
    "format_markdown_table",
    "load_model_costs",
    "load_model_outputs",
    "main",
]


@dataclass(frozen=True)
class ModelCostRates:
    """Per-1M-token USD pricing rates for a model card."""

    input_per_1m: float
    cached_input_per_1m: float
    output_per_1m: float


@dataclass(frozen=True)
class ParetoSummaryRow:
    """Aggregated Pareto metrics for one model (overall or per slice)."""

    model_id: str
    slice: str
    passed: int
    total: int
    pass_rate: float
    tool_recall: float | None
    unintended_mutations: int
    unintended_mutation_rate: float
    total_tools_registered: int | None
    avg_tools_sent: float | None
    avg_round_trips: float | None
    avg_tool_calls: float | None
    avg_input_tokens: float | None
    cache_ratio: float | None
    avg_output_tokens: float | None
    avg_duration_ms: float | None
    avg_cost_per_100_usd: float | None = None


class _SecretIgnoringLoader(yaml.SafeLoader):
    """YAML loader that resolves `!secret` tags as placeholders without secrets.yaml."""


_SecretIgnoringLoader.add_constructor(
    "!secret",
    lambda loader, node: f"<secret:{loader.construct_scalar(node)}>",
)


def load_model_costs(models_dir: pathlib.Path) -> dict[str, ModelCostRates]:
    """Return `{model_id: ModelCostRates}` from model cards."""
    if not models_dir.is_dir():
        return {}
    costs: dict[str, ModelCostRates] = {}
    for card_path in sorted(models_dir.glob("**/*.yaml")):
        if "archive" in card_path.relative_to(models_dir).parts:
            continue
        data = yaml.load(card_path.read_text(), Loader=_SecretIgnoringLoader)
        if not isinstance(data, dict):
            continue
        model_id = data.get("model_id")
        cost = data.get("cost")
        if not isinstance(model_id, str) or not isinstance(cost, dict):
            continue
        in_rate = cost.get("input_tokens")
        out_rate = cost.get("output_tokens")
        cached_rate = cost.get("cached_input_tokens")
        if _is_number(in_rate) and _is_number(out_rate):
            eff_cached = (
                float(cached_rate) if _is_number(cached_rate) else float(in_rate)
            )
            costs[model_id] = ModelCostRates(
                input_per_1m=float(in_rate),
                cached_input_per_1m=eff_cached,
                output_per_1m=float(out_rate),
            )
    return costs


def load_model_outputs(output_dir: pathlib.Path) -> list[ModelOutput]:
    """Load all scraped `ModelOutput` YAML files under `output_dir`."""
    return [read_model_output(path) for path in model_output_files(output_dir)]


def _is_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _resolve_telemetry(ctx: dict[str, Any]) -> dict[str, Any]:
    """Derive deduplicated telemetry from `conversation_trace` when present."""
    stored: dict[str, Any] = ctx.get("telemetry") or {}
    trace = ctx.get("conversation_trace")
    if isinstance(trace, list) and trace:
        duration_ms = stored.get("duration_ms")
        if duration_ms is None:
            duration_ms = ctx.get("duration_ms")
        derived = extract_trace_telemetry(
            trace,
            duration_ms=float(duration_ms) if _is_number(duration_ms) else None,
        )
        reg = ctx.get("total_tools_registered")
        if reg is None:
            reg = stored.get("total_tools_registered")
        if reg is None:
            reg = (ctx.get("tool_pool") or {}).get("total_tools_registered")
        derived["total_tools_registered"] = reg
        return derived
    return stored


def _aggregate_group(
    model_id: str,
    slice_name: str,
    items: list[ModelOutput],
    *,
    model_cost: ModelCostRates | None = None,
) -> ParetoSummaryRow:
    passed = 0
    unintended = 0
    recalls: list[float] = []
    pool_sizes: list[int] = []
    avg_tools_sent_vals: list[float] = []
    round_trips_vals: list[float] = []
    tool_calls_vals: list[float] = []
    input_tokens_vals: list[float] = []
    cached_tokens_vals: list[float] = []
    output_tokens_vals: list[float] = []
    duration_vals: list[float] = []

    for output in items:
        grade = grade_model_output(output)
        if grade.passed:
            passed += 1
        if grade.unintended_mutation:
            unintended += 1
        if grade.tool_recall is not None:
            recalls.append(grade.tool_recall)

        ctx = output.context or {}
        telemetry = _resolve_telemetry(ctx)
        tool_pool: dict[str, Any] = ctx.get("tool_pool") or {}

        reg_count = ctx.get("total_tools_registered")
        if reg_count is None:
            reg_count = telemetry.get("total_tools_registered")
        if reg_count is None:
            reg_count = tool_pool.get("total_tools_registered")
        if _is_int(reg_count):
            pool_sizes.append(reg_count)

        tools_per_turn = telemetry.get("tools_sent_per_turn")
        if isinstance(tools_per_turn, list) and tools_per_turn:
            avg_sent = telemetry.get("avg_tools_sent")
            if _is_number(avg_sent):
                avg_tools_sent_vals.append(float(avg_sent))
            else:
                avg_tools_sent_vals.append(sum(tools_per_turn) / len(tools_per_turn))

        if _is_number(rt := telemetry.get("round_trips")):
            round_trips_vals.append(float(rt))
        if _is_number(tc := telemetry.get("tool_call_count")):
            tool_calls_vals.append(float(tc))

        duration_ms = telemetry.get("duration_ms")
        if duration_ms is None:
            duration_ms = ctx.get("duration_ms")
        if _is_number(duration_ms):
            duration_vals.append(float(duration_ms))

        token_stats = telemetry.get("token_stats") or {}
        if _is_number(in_tok := token_stats.get("input_tokens")):
            input_tokens_vals.append(float(in_tok))
            cached_tokens_vals.append(
                float(token_stats.get("cached_input_tokens") or 0)
            )
            output_tokens_vals.append(float(token_stats.get("output_tokens") or 0))

    total = len(items)
    total_input = sum(input_tokens_vals)
    cache_ratio = (
        round(sum(cached_tokens_vals) / total_input, 3) if total_input > 0 else None
    )

    avg_in = _mean(input_tokens_vals)
    avg_cached_in = _mean(cached_tokens_vals) or 0.0
    avg_out = _mean(output_tokens_vals)
    avg_cost_per_100: float | None = None
    if model_cost is not None and avg_in is not None:
        cached_in = min(avg_cached_in, avg_in)
        uncached_in = max(0.0, avg_in - cached_in)
        # Cache-adjusted USD per 100 tasks: (100 * tokens) / 1_000_000 * rate_per_1M
        avg_cost_per_100 = round(
            (
                uncached_in * model_cost.input_per_1m
                + cached_in * model_cost.cached_input_per_1m
                + (avg_out or 0.0) * model_cost.output_per_1m
            )
            / 10_000.0,
            3,
        )

    return ParetoSummaryRow(
        model_id=model_id,
        slice=slice_name,
        passed=passed,
        total=total,
        pass_rate=round(passed / total, 3) if total else 0.0,
        tool_recall=round(sum(recalls) / len(recalls), 3) if recalls else None,
        unintended_mutations=unintended,
        unintended_mutation_rate=round(unintended / total, 3) if total else 0.0,
        total_tools_registered=max(pool_sizes) if pool_sizes else None,
        avg_tools_sent=_mean(avg_tools_sent_vals),
        avg_round_trips=_mean(round_trips_vals),
        avg_tool_calls=_mean(tool_calls_vals),
        avg_input_tokens=avg_in,
        cache_ratio=cache_ratio,
        avg_output_tokens=avg_out,
        avg_duration_ms=_mean(duration_vals),
        avg_cost_per_100_usd=avg_cost_per_100,
    )


def build_pareto_report(
    outputs: list[ModelOutput],
    *,
    model_costs: Mapping[str, ModelCostRates] | None = None,
) -> tuple[list[ParetoSummaryRow], list[ParetoSummaryRow]]:
    """Return `(overall_rows, by_slice_rows)` sorted by model_id and slice."""
    by_model: dict[str, list[ModelOutput]] = {}
    by_model_slice: dict[tuple[str, str], list[ModelOutput]] = {}

    for output in outputs:
        model_id = output.model_id or "unknown"
        by_model.setdefault(model_id, []).append(output)
        first_category = next((c for c in output.categories if c), None)
        raw_task = output.task or {}
        raw_meta = raw_task.get("metadata")
        task_meta = raw_meta if isinstance(raw_meta, dict) else {}
        slice_name = str(
            raw_task.get("task_slice")
            or task_meta.get("task_slice")
            or first_category
            or "default"
        )
        by_model_slice.setdefault((model_id, slice_name), []).append(output)

    costs = model_costs or {}
    overall_rows = [
        _aggregate_group(model_id, "all", items, model_cost=costs.get(model_id))
        for model_id, items in sorted(by_model.items())
    ]
    slice_rows = [
        _aggregate_group(model_id, slice_name, items, model_cost=costs.get(model_id))
        for (model_id, slice_name), items in sorted(by_model_slice.items())
    ]
    return overall_rows, slice_rows


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "-"
    pct = round(val * 100, 1)
    return f"{int(pct)}%" if pct.is_integer() else f"{pct:.1f}%"


def _fmt_compact_num(val: float | None) -> str:
    if val is None:
        return "-"
    if isinstance(val, int) or float(val).is_integer():
        return str(int(val))
    return f"{val:.1f}"


def _fmt_tokens(val: float | None) -> str:
    if val is None:
        return "-"
    if val >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if val >= 1_000:
        return f"{val / 1_000:.1f}k"
    return str(round(val))


def _fmt_latency(ms: float | None) -> str:
    if ms is None:
        return "-"
    if ms >= 1_000:
        return f"{ms / 1_000:.1f}s"
    return f"{round(ms)}ms"


def _fmt_usd_per_100(val: float | None) -> str:
    if val is None:
        return "-"
    if val < 10.0:
        return f"${val:.2f}"
    return f"${val:.1f}"


def _fmt_tools(sent: float | None, pool: int | None) -> str:
    if sent is None and pool is None:
        return "-"
    sent_str = _fmt_compact_num(sent)
    if pool is None:
        return sent_str
    return f"{sent_str}/{pool}"


def format_markdown_table(
    rows: list[ParetoSummaryRow],
    *,
    include_slice: bool = True,
    include_cost: bool = False,
    model_link_prefix: str | None = None,
) -> str:
    """Format ParetoSummaryRows as a compact, readable Markdown table."""
    show_cost = include_cost and any(r.avg_cost_per_100_usd is not None for r in rows)
    headers = ["Model"]
    if include_slice:
        headers.append("Slice")
    headers.extend(
        [
            "Pass",
            "Recall",
            "Unint.",
            "Tools",
            "Calls",
            "Turns",
            "In Tok",
            "Cache",
        ]
    )
    if show_cost:
        headers.append("$/100")
    headers.append("Latency")
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        model_cell = (
            f"[{row.model_id}]({model_link_prefix}/{row.model_id}/)"
            if model_link_prefix
            else row.model_id
        )
        cols = [model_cell]
        if include_slice:
            cols.append(row.slice)
        cols.extend(
            [
                f"{row.passed}/{row.total} ({_fmt_pct(row.pass_rate)})",
                _fmt_pct(row.tool_recall),
                _fmt_pct(row.unintended_mutation_rate),
                _fmt_tools(row.avg_tools_sent, row.total_tools_registered),
                _fmt_compact_num(row.avg_tool_calls),
                _fmt_compact_num(row.avg_round_trips),
                _fmt_tokens(row.avg_input_tokens),
                _fmt_pct(row.cache_ratio),
            ]
        )
        if show_cost:
            cols.append(_fmt_usd_per_100(row.avg_cost_per_100_usd))
        cols.append(_fmt_latency(row.avg_duration_ms))
        lines.append("| " + " | ".join(cols) + " |")
    return "\n".join(lines)


_DATASET_PRIORITY: dict[str, int] = {
    "control_assist_admin": 0,
    "control_admin": 1,
}


def _discover_report_dirs(reports_root: pathlib.Path) -> list[pathlib.Path]:
    """Find `<dataset>/<version>` report directories containing model outputs."""
    if not reports_root.is_dir():
        return []
    found: list[pathlib.Path] = []
    dataset_dirs = sorted(
        (
            d
            for d in reports_root.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ),
        key=lambda d: (_DATASET_PRIORITY.get(d.name, 99), d.name),
    )
    for dataset_dir in dataset_dirs:
        for version_dir in sorted(dataset_dir.iterdir(), reverse=True):
            if not version_dir.is_dir() or version_dir.name.startswith("."):
                continue
            if model_output_files(version_dir):
                found.append(version_dir)
    return found


def build_reports_readme(
    reports_root: pathlib.Path,
    *,
    write_artifacts: bool = True,
    models_dir: pathlib.Path | None = None,
    include_cost_chart: bool = False,
) -> str:
    """Build Markdown leaderboard content and SVG charts for all datasets."""
    resolved_models_dir = (
        models_dir if models_dir is not None else pathlib.Path("models")
    )
    model_costs = load_model_costs(resolved_models_dir)
    sections = [
        "# Home Assistant Control Evals — Results",
        "",
        "Auto-generated Pareto evaluation summary across Home Assistant admin control",
        "and tool-search benchmarks. Regenerate with `./script/build_leaderboard`.",
        "",
        (
            "_Note: `Tools` shows `avg tools sent per turn / total registered pool`. "
            "Output tokens and estimated cost are tracked in `pareto-report.yaml` but "
            "omitted here until HA exposes Gemini thinking tokens and OpenAI cached tokens._"
        ),
        "",
    ]
    report_dirs = _discover_report_dirs(reports_root)
    if not report_dirs:
        sections.append("_No evaluation reports found yet._\n")
        return "\n".join(sections)

    for report_dir in report_dirs:
        rel_dir = report_dir.relative_to(reports_root).as_posix()
        dataset_name = report_dir.parent.name
        ha_version = report_dir.name
        outputs = load_model_outputs(report_dir)
        overall_rows, slice_rows = build_pareto_report(outputs, model_costs=model_costs)

        overall_rows.sort(
            key=lambda r: (
                -r.pass_rate,
                r.unintended_mutation_rate,
                r.avg_input_tokens if r.avg_input_tokens is not None else float("inf"),
                r.model_id,
            )
        )

        has_cost_chart = (
            include_cost_chart
            and sum(
                1
                for r in overall_rows
                if r.avg_cost_per_100_usd is not None and r.avg_cost_per_100_usd > 0
            )
            >= 2
        )

        if write_artifacts:
            (report_dir / "pareto-report.yaml").write_text(
                yaml_dump(
                    {
                        "overall": [asdict(r) for r in overall_rows],
                        "by_slice": [asdict(r) for r in slice_rows],
                    }
                )
            )
            chart_title = f"{dataset_name} (Home Assistant {ha_version})"
            (report_dir / "pareto.svg").write_text(
                render_pareto_svg(overall_rows, title=chart_title)
            )
            if has_cost_chart:
                (report_dir / "pareto-cost.svg").write_text(
                    render_cost_pareto_svg(overall_rows, title=chart_title)
                )

        sections.extend(
            [
                f"## `{dataset_name}` (Home Assistant `{ha_version}`)",
                "",
                f"![{dataset_name} Pass Rate vs. Latency]({rel_dir}/pareto.svg)",
                "",
            ]
        )
        if has_cost_chart:
            sections.extend(
                [
                    f"![{dataset_name} Pass Rate vs. Cost]({rel_dir}/pareto-cost.svg)",
                    "",
                ]
            )
        sections.extend(
            [
                f"Raw summary: [`pareto-report.yaml`]({rel_dir}/pareto-report.yaml)",
                "",
                "### Overall",
                "",
                format_markdown_table(
                    overall_rows,
                    include_slice=False,
                    include_cost=include_cost_chart,
                    model_link_prefix=rel_dir,
                ),
                "",
                "<details>",
                "<summary>By Slice Breakdown</summary>",
                "",
                format_markdown_table(
                    slice_rows,
                    include_slice=True,
                    include_cost=include_cost_chart,
                ),
                "",
                "</details>",
                "",
            ]
        )

    return "\n".join(sections)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for generating or validating Pareto telemetry reports."""
    parser = argparse.ArgumentParser(
        description="Summarize Pareto control & tool-search metrics from ModelOutput YAML files."
    )
    parser.add_argument(
        "--model-output-dir",
        "--model_output_dir",
        dest="model_output_dir",
        default=None,
        help="Directory containing collected ModelOutput YAML files.",
    )
    parser.add_argument(
        "--write-yaml",
        action="store_true",
        help="Also write pareto-report.yaml inside --model-output-dir.",
    )
    parser.add_argument(
        "--build-readme",
        action="store_true",
        help="Rebuild reports/README.md, pareto.svg, and pareto-report.yaml across --reports-dir.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate all ModelOutput YAML files under --reports-dir without writing files.",
    )
    parser.add_argument(
        "--reports-dir",
        default="reports",
        help="Root reports directory used with --build-readme/--validate-only (default: reports).",
    )
    args = parser.parse_args(argv)

    if args.validate_only:
        reports_root = pathlib.Path(args.reports_dir)
        report_dirs = _discover_report_dirs(reports_root)
        build_reports_readme(reports_root, write_artifacts=False)
        print(
            f"Validated {len(report_dirs)} report director(y/ies) under {reports_root}"
        )
        return 0

    if args.build_readme:
        reports_root = pathlib.Path(args.reports_dir)
        reports_root.mkdir(parents=True, exist_ok=True)
        readme_path = reports_root / "README.md"
        readme_path.write_text(build_reports_readme(reports_root, write_artifacts=True))
        print(f"Wrote {readme_path}")
        return 0

    if not args.model_output_dir:
        parser.error(
            "--model-output-dir is required unless --build-readme or --validate-only is passed"
        )

    output_dir = pathlib.Path(args.model_output_dir)
    outputs = load_model_outputs(output_dir)
    if not outputs:
        print(f"No ModelOutput YAML files found in {output_dir}")
        return 1

    overall_rows, slice_rows = build_pareto_report(outputs)
    print("## Overall\n")
    print(format_markdown_table(overall_rows, include_slice=False))
    print("\n## By Slice\n")
    print(format_markdown_table(slice_rows, include_slice=True))

    if args.write_yaml:
        report_path = output_dir / "pareto-report.yaml"
        payload = {
            "overall": [asdict(r) for r in overall_rows],
            "by_slice": [asdict(r) for r in slice_rows],
        }
        report_path.write_text(yaml_dump(payload))
        print(f"\nWrote {report_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
