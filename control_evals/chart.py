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

# Conservative character width (px) for 10.5px sans-serif font-weight=500.
_CHAR_WIDTH = 6.3
_LABEL_HEIGHT = 12.0
_LABEL_PAD_X = 2.0
_LABEL_PAD_Y = 2.0
_DOT_RADIUS = 5.0
_DOT_CLEARANCE = _DOT_RADIUS + 2.5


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


def _boxes_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _segment_intersects_box(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    box: tuple[float, float, float, float],
) -> bool:
    """Liang-Barsky test: whether segment (x0,y0)-(x1,y1) intersects axis-aligned box."""
    bx0, by0, bx1, by1 = box
    dx = x1 - x0
    dy = y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - bx0),
        (dx, bx1 - x0),
        (-dy, y0 - by0),
        (dy, by1 - y0),
    ):
        if p == 0.0:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                t0 = max(t0, r)
            else:
                if r < t0:
                    return False
                t1 = min(t1, r)
    return t0 <= t1


def _label_box(
    lx: float,
    ly: float,
    anchor: str,
    text: str,
) -> tuple[float, float, float, float]:
    """Return conservative bounding box (x0, y0, x1, y1) for an SVG text element.

    `ly` is the SVG text baseline.
    """
    text_w = len(text) * _CHAR_WIDTH
    if anchor == "start":
        x0 = lx - _LABEL_PAD_X
        x1 = lx + text_w + _LABEL_PAD_X
    elif anchor == "end":
        x0 = lx - text_w - _LABEL_PAD_X
        x1 = lx + _LABEL_PAD_X
    else:  # middle
        half = text_w / 2.0
        x0 = lx - half - _LABEL_PAD_X
        x1 = lx + half + _LABEL_PAD_X
    y0 = ly - _LABEL_HEIGHT + 1.5 - _LABEL_PAD_Y
    y1 = ly + 2.5 + _LABEL_PAD_Y
    return (x0, y0, x1, y1)


def _pareto_frontier(
    screen_points: list[tuple[str, float, float, float, float, str]],
) -> list[tuple[float, float]]:
    """Return screen (px, py) coordinates on the Pareto frontier (min x, max y)."""
    ordered = sorted(screen_points, key=lambda p: (p[1], -p[2]))
    frontier: list[tuple[float, float]] = []
    best_y = -1.0
    for _, _, y_pct, px, py, _ in ordered:
        if y_pct > best_y:
            frontier.append((px, py))
            best_y = y_pct
    return frontier


def _leader_endpoint(
    px: float,
    py: float,
    box: tuple[float, float, float, float],
) -> tuple[float, float]:
    """Return the point on the label box perimeter closest to (px, py)."""
    cx = min(max(px, box[0]), box[2])
    cy = min(max(py, box[1]), box[3])
    return (cx, cy)


def _place_labels(
    screen_points: list[tuple[str, float, float, float, float, str]],
    *,
    ox: float,
    oy: float,
    pw: float,
    ph: float,
) -> list[
    tuple[
        str,
        float,
        float,
        float,
        float,
        str,
        str,
        tuple[float, float, float, float],
    ]
]:
    """Greedily place labels without overlapping dots, other labels, or leader lines.

    Returns tuples of:
    (label, px, py, lx, ly, anchor, color, box)
    """
    dot_obstacles = [
        (
            px - _DOT_CLEARANCE,
            py - _DOT_CLEARANCE,
            px + _DOT_CLEARANCE,
            py + _DOT_CLEARANCE,
        )
        for _, _, _, px, py, _ in screen_points
    ]
    # Safe bounds for label boxes (allow headroom above 100% line and slight right overhang,
    # keep strictly inside left Y-axis and bottom X-axis).
    min_x = ox + 3.0
    max_x = ox + pw + 34.0
    min_y = oy - 24.0
    max_y = oy + ph - 3.0

    # Candidate offsets (dx, dy_baseline, anchor) ordered from closest/cleanest to callouts
    candidates_spec: list[tuple[float, float, str]] = [
        # Close direct placements (no leader line needed)
        (10.0, 3.5, "start"),
        (-10.0, 3.5, "end"),
        (0.0, -11.5, "middle"),
        (9.0, -10.5, "start"),
        (-9.0, -10.5, "end"),
        (9.0, 17.5, "start"),
        (-9.0, 17.5, "end"),
        (0.0, 19.5, "middle"),
        # Medium callout offsets (leader line drawn)
        (16.0, -14.0, "start"),
        (-16.0, -14.0, "end"),
        (16.0, 23.0, "start"),
        (-16.0, 23.0, "end"),
        (24.0, 3.5, "start"),
        (-24.0, 3.5, "end"),
        (14.0, 34.0, "start"),
        (-14.0, 34.0, "end"),
        # Farther callout offsets for dense clusters
        (22.0, 46.0, "start"),
        (-22.0, 46.0, "end"),
        (28.0, 58.0, "start"),
        (-28.0, 58.0, "end"),
        (36.0, 26.0, "start"),
        (-36.0, 26.0, "end"),
        (36.0, -16.0, "start"),
        (-36.0, -16.0, "end"),
    ]

    placed_boxes: list[tuple[float, float, float, float]] = []
    placed_leaders: list[tuple[float, float, float, float]] = []
    results: list[
        tuple[
            str,
            float,
            float,
            float,
            float,
            str,
            str,
            tuple[float, float, float, float],
        ]
    ] = []

    # Place topmost points first so 100% points claim top headroom cleanly
    for label, _, _, px, py, color in sorted(screen_points, key=lambda p: (p[4], p[3])):
        best_score = float("inf")
        best_choice: (
            tuple[float, float, str, tuple[float, float, float, float]] | None
        ) = None

        for idx, (dx, dy, anchor) in enumerate(candidates_spec):
            lx = px + dx
            ly = py + dy
            box = _label_box(lx, ly, anchor, label)

            score = math.hypot(dx, dy) + idx * 0.4
            # Slight preference for staying strictly inside the plot box width
            if box[2] > ox + pw:
                score += (box[2] - (ox + pw)) * 0.5

            # Penalize out-of-bounds
            if box[0] < min_x:
                score += 5_000.0 + (min_x - box[0]) * 50.0
            if box[2] > max_x:
                score += 5_000.0 + (box[2] - max_x) * 50.0
            if box[1] < min_y:
                score += 5_000.0 + (min_y - box[1]) * 50.0
            if box[3] > max_y:
                score += 5_000.0 + (box[3] - max_y) * 50.0

            # Penalize overlapping any dot
            for obs in dot_obstacles:
                if _boxes_overlap(box, obs):
                    score += 10_000.0

            # Penalize overlapping any already-placed label
            for prev_box in placed_boxes:
                if _boxes_overlap(box, prev_box):
                    score += 10_000.0

            # Penalize existing leader lines crossing this candidate label
            for l_x0, l_y0, l_x1, l_y1 in placed_leaders:
                if _segment_intersects_box(l_x0, l_y0, l_x1, l_y1, box):
                    score += 4_000.0

            # Penalize this candidate's leader line crossing any placed label or other dot
            ex, ey = _leader_endpoint(px, py, box)
            dist = math.hypot(ex - px, ey - py)
            if dist > _DOT_RADIUS + 4.5:
                ux = (ex - px) / dist
                uy = (ey - py) / dist
                sx = px + ux * (_DOT_RADIUS + 1.5)
                sy = py + uy * (_DOT_RADIUS + 1.5)
                for prev_box in placed_boxes:
                    if _segment_intersects_box(sx, sy, ex, ey, prev_box):
                        score += 4_000.0
                for obs in dot_obstacles:
                    if not (
                        obs[0] <= px <= obs[2] and obs[1] <= py <= obs[3]
                    ) and _segment_intersects_box(sx, sy, ex, ey, obs):
                        score += 4_000.0

            if score < best_score:
                best_score = score
                best_choice = (lx, ly, anchor, box)

        assert best_choice is not None
        lx, ly, anchor, box = best_choice
        placed_boxes.append(box)
        ex, ey = _leader_endpoint(px, py, box)
        dist = math.hypot(ex - px, ey - py)
        if dist > _DOT_RADIUS + 4.5:
            ux = (ex - px) / dist
            uy = (ey - py) / dist
            placed_leaders.append(
                (px + ux * (_DOT_RADIUS + 1.5), py + uy * (_DOT_RADIUS + 1.5), ex, ey)
            )
        results.append((label, px, py, lx, ly, anchor, color, box))

    return results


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
    x_max = _nice_max(max((p[1] for p in points), default=0.0) * 1.18, default_x_max)
    lines: list[str] = []

    # Panel title (placed cleanly above label headroom)
    lines.append(
        f'<text x="{ox + pw / 2:.1f}" y="{oy - 32:.1f}" text-anchor="middle" '
        f'font-size="13" font-weight="600" fill="#111827">{escape(title)}</text>'
    )

    # Subtle plot frame background
    lines.append(
        f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{pw:.1f}" height="{ph:.1f}" '
        f'fill="#fafafa"/>'
    )

    # Horizontal gridlines (0%, 25%, 50%, 75%, 100%)
    for pct in (0, 25, 50, 75, 100):
        y = oy + ph - (pct / 100.0) * ph
        stroke = "#e5e7eb" if pct > 0 else "#374151"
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

    # Precompute screen coordinates
    screen_points: list[tuple[str, float, float, float, float, str]] = []
    for label, x_val, y_pct, color in points:
        px = ox + min(max(x_val / x_max, 0.0), 1.0) * pw
        py = oy + ph - min(max(y_pct / 100.0, 0.0), 1.0) * ph
        screen_points.append((label, x_val, y_pct, px, py, color))

    # Pareto frontier dashed line
    frontier = _pareto_frontier(screen_points)
    if len(frontier) >= 2:
        pts_attr = " ".join(f"{x:.1f},{y:.1f}" for x, y in frontier)
        lines.append(
            f'<polyline points="{pts_attr}" fill="none" stroke="#9ca3af" '
            f'stroke-width="1.25" stroke-dasharray="4,3"/>'
        )

    # Place labels cleanly with leader lines when offset
    placements = _place_labels(screen_points, ox=ox, oy=oy, pw=pw, ph=ph)

    # Draw leader lines underneath circles and text
    for _, px, py, _, _, _, color, box in placements:
        ex, ey = _leader_endpoint(px, py, box)
        dist = math.hypot(ex - px, ey - py)
        if dist > _DOT_RADIUS + 4.5:
            ux = (ex - px) / dist
            uy = (ey - py) / dist
            sx = px + ux * (_DOT_RADIUS + 1.5)
            sy = py + uy * (_DOT_RADIUS + 1.5)
            lines.append(
                f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
                f'stroke="{color}" stroke-opacity="0.55" stroke-width="1"/>'
            )

    # Draw circles
    for label, x_val, y_pct, px, py, color in screen_points:
        lines.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{_DOT_RADIUS:.1f}" fill="{color}" '
            f'stroke="#ffffff" stroke-width="1.5">'
            f"<title>{escape(label)}: {y_pct:.1f}%, {escape(str(fmt_fn(x_val)))}</title>"
            "</circle>"
        )

    # Draw labels on top with crisp white halo so gridlines never cut through text
    for label, _, _, lx, ly, anchor, _, _ in placements:
        lines.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
            f'font-size="10.5" font-weight="500" fill="#111827" '
            f'stroke="#ffffff" stroke-width="3" paint-order="stroke">'
            f"{escape(label)}</text>"
        )

    return lines


def render_pareto_svg(
    rows: list[ParetoSummaryRow],
    *,
    title: str = "Control Admin Pareto Frontier",
) -> str:
    """Render a dual-panel SVG comparing Pass Rate vs Input Tokens and Latency."""
    width = 960
    panel_w = 370
    panel_h = 210
    top_y = 100

    # Wrap legend cleanly (max 4 items per row)
    legend_rows = max(1, math.ceil(len(rows) / 4))
    height = top_y + panel_h + 62 + legend_rows * 20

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
        (
            f'<text x="{width / 2:.1f}" y="44" text-anchor="middle" '
            f'font-size="11" fill="#6b7280">'
            "↖ top-left is better (higher pass rate, lower cost) · dashed line = Pareto frontier</text>"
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
            ox=540,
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

    # Bottom legend centered accurately by measured item widths
    legend_base_y = top_y + panel_h + 62
    item_gap = 28.0
    for row_idx in range(legend_rows):
        chunk = rows[row_idx * 4 : (row_idx + 1) * 4]
        item_widths = [16.0 + len(r.model_id) * 6.6 for r in chunk]
        total_w = sum(item_widths) + item_gap * max(len(chunk) - 1, 0)
        cursor_x = max(24.0, (width - total_w) / 2.0)
        ly = legend_base_y + row_idx * 20
        for row, item_w in zip(chunk, item_widths, strict=True):
            c = colors[row.model_id]
            svg.append(
                f'<circle cx="{cursor_x + 4.5:.1f}" cy="{ly - 3.5:.1f}" r="4.5" fill="{c}"/>'
            )
            svg.append(
                f'<text x="{cursor_x + 14.0:.1f}" y="{ly:.1f}" font-size="11" fill="#374151">'
                f"{escape(row.model_id)}</text>"
            )
            cursor_x += item_w + item_gap

    svg.append("</svg>\n")
    return "\n".join(svg)
