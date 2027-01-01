"""Zero-dependency SVG Pareto chart generator for control & tool-search results."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

if TYPE_CHECKING:
    from control_evals.report import ParetoSummaryRow

__all__ = [
    "render_pareto_svg",
]

# Accessible colorblind-friendly palette (Okabe-Ito inspired)
_PALETTE: tuple[str, ...] = (
    "#2563eb",  # blue
    "#ea580c",  # orange
    "#059669",  # emerald
    "#9333ea",  # purple
    "#dc2626",  # red
    "#0891b2",  # cyan
    "#ca8a04",  # amber
    "#4f46e5",  # indigo
)


def _nice_max(max_val: float, default: float) -> float:
    if max_val <= 0:
        return default
    magnitude = 10 ** math.floor(math.log10(max_val))
    scaled = max_val / magnitude
    for step in (1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if scaled <= step:
            return step * magnitude
    return 10.0 * magnitude


def _fmt_tok_axis(val: float) -> str:
    if val == 0:
        return "0"
    if val >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if val >= 1_000:
        k = val / 1_000
        return f"{int(k)}k" if k.is_integer() else f"{k:.1f}k"
    return str(int(val))


def _fmt_ms_axis(val: float) -> str:
    if val == 0:
        return "0s"
    if val >= 1_000:
        s = val / 1_000
        return f"{int(s)}s" if s.is_integer() else f"{s:.1f}s"
    return f"{int(val)}ms"


def _render_panel(
    *,
    ox: float,
    oy: float,
    pw: float,
    ph: float,
    title: str,
    x_label: str,
    points: list[tuple[str, float, float, str]],
    x_fmt: object,
    default_x_max: float,
) -> list[str]:
    """Render one scatter panel (`Pass Rate %` on Y, metric on X)."""
    fmt_fn = x_fmt if callable(x_fmt) else str
    x_max = _nice_max(max((p[1] for p in points), default=0.0) * 1.12, default_x_max)
    lines: list[str] = []

    # Panel title and subtle "better" corner cue
    lines.append(
        f'<text x="{ox + pw / 2:.1f}" y="{oy - 14:.1f}" text-anchor="middle" '
        f'font-size="13" font-weight="600" fill="#111827">{escape(title)}</text>'
    )
    lines.append(
        f'<text x="{ox + 6:.1f}" y="{oy + 14:.1f}" font-size="10" fill="#6b7280">'
        "↖ better (higher pass, lower cost)</text>"
    )

    # Horizontal gridlines (0%, 25%, 50%, 75%, 100%)
    for pct in (0, 25, 50, 75, 100):
        y = oy + ph - (pct / 100.0) * ph
        stroke = "#d1d5db" if pct > 0 else "#374151"
        lines.append(
            f'<line x1="{ox:.1f}" y1="{y:.1f}" x2="{ox + pw:.1f}" y2="{y:.1f}" '
            f'stroke="{stroke}" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{ox - 8:.1f}" y="{y + 3.5:.1f}" text-anchor="end" '
            f'font-size="10" fill="#4b5563">{pct}%</text>'
        )

    # Vertical gridlines (5 ticks)
    for idx in range(5):
        frac = idx / 4.0
        x = ox + frac * pw
        val = frac * x_max
        stroke = "#e5e7eb" if idx > 0 else "#374151"
        lines.append(
            f'<line x1="{x:.1f}" y1="{oy:.1f}" x2="{x:.1f}" y2="{oy + ph:.1f}" '
            f'stroke="{stroke}" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{x:.1f}" y="{oy + ph + 16:.1f}" text-anchor="middle" '
            f'font-size="10" fill="#4b5563">{escape(str(fmt_fn(val)))}</text>'
        )

    # X axis label
    lines.append(
        f'<text x="{ox + pw / 2:.1f}" y="{oy + ph + 34:.1f}" text-anchor="middle" '
        f'font-size="11" fill="#374151">{escape(x_label)}</text>'
    )

    # Points + non-overlapping labels (flip label left if near right edge,
    # nudge down if near top edge, stagger vertically if two labels collide).
    placed_labels: list[tuple[float, float]] = []
    for label, x_val, y_pct, color in points:
        px = ox + min(max(x_val / x_max, 0.0), 1.0) * pw
        py = oy + ph - min(max(y_pct / 100.0, 0.0), 1.0) * ph
        lines.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="{color}" '
            f'stroke="#ffffff" stroke-width="1.5">'
            f"<title>{escape(label)}: {y_pct:.1f}%, {escape(str(fmt_fn(x_val)))}</title>"
            "</circle>"
        )

        near_right = px > ox + pw * 0.68
        anchor = "end" if near_right else "start"
        lx = px - 9 if near_right else px + 9
        ly = py + 15 if py < oy + 22 else py - 7

        # Simple vertical stagger if another label is close
        for prev_x, prev_y in placed_labels:
            if abs(lx - prev_x) < 95 and abs(ly - prev_y) < 13:
                ly = prev_y + 14 if ly < oy + ph - 20 else prev_y - 14
        placed_labels.append((lx, ly))

        lines.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
            f'font-size="10.5" font-weight="500" fill="#111827">{escape(label)}</text>'
        )

    return lines


def render_pareto_svg(
    rows: list[ParetoSummaryRow],
    *,
    title: str = "Control Admin Pareto Frontier",
) -> str:
    """Render a dual-panel SVG comparing Pass Rate vs Input Tokens and Latency."""
    width = 900
    height = 360
    panel_w = 355
    panel_h = 210
    top_y = 66

    colors = {
        row.model_id: _PALETTE[idx % len(_PALETTE)] for idx, row in enumerate(rows)
    }

    tok_points = [
        (
            row.model_id,
            float(row.avg_input_tokens),
            row.pass_rate * 100.0,
            colors[row.model_id],
        )
        for row in rows
        if row.avg_input_tokens is not None
    ]
    lat_points = [
        (
            row.model_id,
            float(row.avg_duration_ms),
            row.pass_rate * 100.0,
            colors[row.model_id],
        )
        for row in rows
        if row.avg_duration_ms is not None
    ]

    svg: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">'
        ),
        "<style>text { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }</style>",
        f'<rect width="{width}" height="{height}" rx="8" fill="#ffffff" stroke="#e5e7eb"/>',
        (
            f'<text x="{width / 2:.1f}" y="26" text-anchor="middle" '
            f'font-size="15" font-weight="700" fill="#111827">{escape(title)}</text>'
        ),
    ]

    svg.extend(
        _render_panel(
            ox=58,
            oy=top_y,
            pw=panel_w,
            ph=panel_h,
            title="Pass Rate vs. Avg Input Tokens",
            x_label="Avg Input Tokens / Task",
            points=tok_points,
            x_fmt=_fmt_tok_axis,
            default_x_max=100_000.0,
        )
    )
    svg.extend(
        _render_panel(
            ox=505,
            oy=top_y,
            pw=panel_w,
            ph=panel_h,
            title="Pass Rate vs. Avg Latency",
            x_label="Avg Latency / Task",
            points=lat_points,
            x_fmt=_fmt_ms_axis,
            default_x_max=10_000.0,
        )
    )

    # Bottom legend
    legend_y = height - 22
    step = min(195, max(120, int((width - 80) / max(len(rows), 1))))
    start_x = max(40.0, (width - step * len(rows)) / 2.0)
    for idx, row in enumerate(rows):
        lx = start_x + idx * step
        c = colors[row.model_id]
        svg.append(
            f'<circle cx="{lx:.1f}" cy="{legend_y - 3.5:.1f}" r="4.5" fill="{c}"/>'
        )
        svg.append(
            f'<text x="{lx + 10:.1f}" y="{legend_y:.1f}" font-size="11" fill="#374151">'
            f"{escape(row.model_id)}</text>"
        )

    svg.append("</svg>\n")
    return "\n".join(svg)
