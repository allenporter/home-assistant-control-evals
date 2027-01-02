"""Zero-dependency SVG Pareto chart generator for control & tool-search results."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

if TYPE_CHECKING:
    from control_evals.report import ParetoSummaryRow

__all__ = [
    "render_cost_pareto_svg",
    "render_pareto_svg",
]

# Semantic provider family colors (colorblind-friendly)
_FAMILIES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Gemini", ("gemini",), "#2563eb"),
    ("OpenAI", ("gpt", "o1", "o3", "o4", "openai"), "#059669"),
    ("Anthropic", ("claude", "anthropic"), "#d97706"),
)
_DEFAULT_FAMILY: tuple[str, str] = ("Other", "#7c3aed")

# Conservative character width (px) for 11px sans-serif font (incl. bold).
_CHAR_WIDTH = 6.6
_DOT_RADIUS = 5.0
_DOT_CLEARANCE = _DOT_RADIUS + 2.5

_LOG_BOUND_CANDIDATES: tuple[float, ...] = (
    50.0,
    100.0,
    200.0,
    300.0,
    500.0,
    750.0,
    1_000.0,
    1_500.0,
    2_000.0,
    3_000.0,
    5_000.0,
    7_000.0,
    10_000.0,
    12_000.0,
    15_000.0,
    20_000.0,
    30_000.0,
    50_000.0,
    100_000.0,
    200_000.0,
)
_LOG_TICK_CANDIDATES: tuple[float, ...] = (
    50.0,
    100.0,
    200.0,
    500.0,
    1_000.0,
    2_000.0,
    3_000.0,
    5_000.0,
    10_000.0,
    15_000.0,
    20_000.0,
    30_000.0,
    50_000.0,
    100_000.0,
    200_000.0,
)
_COST_BOUND_CANDIDATES: tuple[float, ...] = (
    0.05,
    0.1,
    0.2,
    0.3,
    0.5,
    0.7,
    1.0,
    1.5,
    2.0,
    3.0,
    5.0,
    7.0,
    10.0,
    15.0,
    20.0,
    30.0,
    50.0,
    75.0,
    100.0,
    200.0,
)
_COST_TICK_CANDIDATES: tuple[float, ...] = (
    0.05,
    0.1,
    0.2,
    0.5,
    1.0,
    2.0,
    5.0,
    10.0,
    20.0,
    50.0,
    100.0,
    200.0,
)

Box = tuple[float, float, float, float]
Point = tuple[float, float]


@dataclass(frozen=True)
class _ScreenPoint:
    label: str
    x_ms: float
    y_pct: float
    px: float
    py: float
    color: str
    is_pareto: bool


@dataclass(frozen=True)
class _LabelPlacement:
    label: str
    px: float
    py: float
    lx: float
    ly: float
    anchor: str
    color: str
    is_pareto: bool
    box: Box
    leader: tuple[Point, ...]


def _family_for(model_id: str) -> tuple[str, str]:
    low = model_id.lower()
    for name, prefixes, color in _FAMILIES:
        if any(low.startswith(prefix) for prefix in prefixes):
            return name, color
    return _DEFAULT_FAMILY


def _fmt_ms_axis(val: float) -> str:
    if val < 1_000:
        return f"{round(val)}ms"
    s = val / 1_000.0
    if abs(s - round(s)) < 1e-6:
        return f"{round(s)}s"
    return f"{s:.1f}s"


def _fmt_usd_axis(val: float) -> str:
    if val < 1.0:
        return f"${val:.2f}"
    if abs(val - round(val)) < 1e-6:
        return f"${round(val)}"
    return f"${val:.1f}"


def _log_x_scale(
    vals: list[float],
    ox: float,
    pw: float,
    *,
    bound_candidates: tuple[float, ...] = _LOG_BOUND_CANDIDATES,
    tick_candidates: tuple[float, ...] = _LOG_TICK_CANDIDATES,
    min_clamp: float = 50.0,
    default_bounds: tuple[float, float, list[float]] | None = None,
) -> tuple[float, float, list[float]]:
    """Compute clean log10 X bounds and human-readable ticks."""
    if not vals:
        if default_bounds is not None:
            return default_bounds
        return 1_000.0, 10_000.0, [1_000.0, 2_000.0, 3_000.0, 5_000.0, 10_000.0]

    clamped = [max(v, min_clamp) for v in vals]
    min_v = min(clamped)
    max_v = max(clamped)

    x_min = bound_candidates[0]
    for c in bound_candidates:
        if c <= min_v / 1.15:
            x_min = c
    x_max = bound_candidates[-1]
    for c in bound_candidates:
        if c >= max_v * 1.18:
            x_max = c
            break
    if x_max <= x_min:
        x_max = x_min * 10.0

    log_min = math.log10(x_min)
    log_max = math.log10(x_max)

    def to_x(v: float) -> float:
        return ox + (math.log10(v) - log_min) / (log_max - log_min) * pw

    ticks: list[float] = [x_min]
    for t in tick_candidates:
        if (
            x_min < t < x_max
            and to_x(t) - to_x(ticks[-1]) >= 52.0
            and to_x(x_max) - to_x(t) >= 48.0
        ):
            ticks.append(t)
    ticks.append(x_max)
    return x_min, x_max, ticks


def _pareto_ids(points: list[tuple[str, float, float]]) -> set[str]:
    """Return model IDs on the Pareto frontier (min latency, max pass rate)."""
    ordered = sorted(points, key=lambda p: (p[1], -p[2]))
    best_y = -1.0
    ids: set[str] = set()
    for label, _, y_pct in ordered:
        if y_pct > best_y + 1e-9:
            ids.add(label)
            best_y = y_pct
    return ids


def _boxes_overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _segment_intersects_box(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    box: Box,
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


def _ccw(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (cy - ay) * (bx - ax) - (by - ay) * (cx - ax)


def _segments_intersect(a0: Point, a1: Point, b0: Point, b1: Point) -> bool:
    """Return True if open segments a0-a1 and b0-b1 strictly cross."""
    d1 = _ccw(a0[0], a0[1], a1[0], a1[1], b0[0], b0[1])
    d2 = _ccw(a0[0], a0[1], a1[0], a1[1], b1[0], b1[1])
    d3 = _ccw(b0[0], b0[1], b1[0], b1[1], a0[0], a0[1])
    d4 = _ccw(b0[0], b0[1], b1[0], b1[1], a1[0], a1[1])
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    )


def _polyline_segments(pts: tuple[Point, ...]) -> list[tuple[Point, Point]]:
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def _label_box(
    lx: float,
    ly: float,
    anchor: str,
    text: str,
    *,
    pad_x: float = 3.0,
    pad_y: float = 2.5,
) -> Box:
    """Return conservative bounding box (x0, y0, x1, y1) for an SVG text element.

    `ly` is the SVG text baseline.
    """
    text_w = len(text) * _CHAR_WIDTH
    if anchor == "start":
        x0 = lx - pad_x
        x1 = lx + text_w + pad_x
    elif anchor == "end":
        x0 = lx - text_w - pad_x
        x1 = lx + pad_x
    else:  # middle
        half = text_w / 2.0
        x0 = lx - half - pad_x
        x1 = lx + half + pad_x
    return (x0, ly - 10.5 - pad_y, x1, ly + 2.5 + pad_y)


def _build_leader(
    px: float,
    py: float,
    lx: float,
    ly: float,
    anchor: str,
    box: Box,
) -> tuple[Point, ...]:
    """Build a crisp straight or elbow leader only if label is meaningfully displaced."""
    mid_y = ly - 3.5
    if anchor == "start":
        tx, ty = lx - 4.0, mid_y
    elif anchor == "end":
        tx, ty = lx + 4.0, mid_y
    else:
        tx = min(max(px, box[0]), box[2])
        ty = box[3] if mid_y < py else box[1]

    dist = math.hypot(tx - px, ty - py)
    if (abs(mid_y - py) <= 4.5 and dist <= 13.0) or dist <= 11.5:
        return ()

    dx = tx - px
    dy = ty - py
    if anchor in ("start", "end") and abs(dy) >= 8.0 and abs(dx) >= 14.0:
        elbow_x = tx - 8.0 if anchor == "start" else tx + 8.0
        if (anchor == "start" and elbow_x > px + 6.0) or (
            anchor == "end" and elbow_x < px - 6.0
        ):
            edx = elbow_x - px
            edy = ty - py
            ed = math.hypot(edx, edy) or 1.0
            sx = px + edx / ed * (_DOT_RADIUS + 2.2)
            sy = py + edy / ed * (_DOT_RADIUS + 2.2)
            return ((sx, sy), (elbow_x, ty), (tx, ty))

    ux = dx / dist
    uy = dy / dist
    sx = px + ux * (_DOT_RADIUS + 2.2)
    sy = py + uy * (_DOT_RADIUS + 2.2)
    return ((sx, sy), (tx, ty))


def _untrimmed_leader_segments(
    px: float, py: float, leader: tuple[Point, ...]
) -> list[tuple[Point, Point]]:
    """Return leader segments anchored at (px, py) so near-coincident crossings are caught."""
    if not leader:
        return []
    full = ((px, py), *leader[1:])
    return _polyline_segments(full)


def _place_labels(
    screen_points: list[_ScreenPoint],
    *,
    ox: float,
    oy: float,
    pw: float,
    ph: float,
    avoid_band: tuple[float, float] | None = None,
) -> list[_LabelPlacement]:
    """Place labels cleanly inside plot bounds without overlaps or crossing leaders."""
    n = len(screen_points)
    dot_boxes: list[Box] = [
        (
            pt.px - _DOT_CLEARANCE,
            pt.py - _DOT_CLEARANCE,
            pt.px + _DOT_CLEARANCE,
            pt.py + _DOT_CLEARANCE,
        )
        for pt in screen_points
    ]
    min_x = ox + 8.0
    max_x = ox + pw - 8.0
    min_y = oy + 4.0
    max_y = oy + ph - 4.0

    # Candidate offsets: direct inline first, then tidy elbow callout tiers
    candidates: tuple[tuple[float, float, str, float], ...] = (
        # Direct inline (no leader)
        (11.5, 3.5, "start", 0.0),
        (-11.5, 3.5, "end", 1.5),
        # Close direct above/below/diagonal
        (0.0, -12.0, "middle", 4.0),
        (0.0, 19.5, "middle", 5.0),
        (11.5, -10.0, "start", 6.0),
        (-11.5, -10.0, "end", 7.0),
        (11.5, 18.0, "start", 7.0),
        (-11.5, 18.0, "end", 8.0),
        # Crisp elbow callout tiers for clusters (both upward & downward)
        (18.0, -16.0, "start", 12.0),
        (-18.0, -16.0, "end", 13.0),
        (22.0, 20.0, "start", 14.0),
        (-22.0, 20.0, "end", 15.0),
        (22.0, -24.0, "start", 18.0),
        (-22.0, -24.0, "end", 19.0),
        (0.0, -24.0, "middle", 18.0),
        (22.0, 36.0, "start", 22.0),
        (-22.0, 36.0, "end", 23.0),
        (28.0, 3.5, "start", 20.0),
        (-28.0, 3.5, "end", 21.0),
        (24.0, 52.0, "start", 32.0),
        (-24.0, 52.0, "end", 33.0),
        (36.0, 22.0, "start", 28.0),
        (-36.0, 22.0, "end", 29.0),
        (36.0, 40.0, "start", 36.0),
        (-36.0, 40.0, "end", 37.0),
        (24.0, 68.0, "start", 44.0),
        (-24.0, 68.0, "end", 45.0),
        (46.0, 56.0, "start", 48.0),
        (-46.0, 56.0, "end", 49.0),
        (24.0, -34.0, "start", 34.0),
        (-24.0, -34.0, "end", 35.0),
        (16.0, 84.0, "start", 56.0),
        (-16.0, 84.0, "end", 57.0),
        (24.0, 100.0, "start", 66.0),
        (-24.0, 100.0, "end", 67.0),
        (24.0, 116.0, "start", 76.0),
        (-24.0, 116.0, "end", 77.0),
        (24.0, 132.0, "start", 86.0),
        (-24.0, 132.0, "end", 87.0),
        (24.0, 148.0, "start", 96.0),
        (-24.0, 148.0, "end", 97.0),
    )

    choice: list[tuple[float, float, str, Box, tuple[Point, ...]] | None] = [None] * n

    def score_candidate(
        i: int, dx: float, dy: float, anchor: str, bias: float
    ) -> tuple[float, float, float, str, Box, tuple[Point, ...]]:
        pt = screen_points[i]
        lx = pt.px + dx
        ly = pt.py + dy
        box = _label_box(lx, ly, anchor, pt.label)
        leader = _build_leader(pt.px, pt.py, lx, ly, anchor, box)
        l_segs = _polyline_segments(leader)
        l_full_segs = _untrimmed_leader_segments(pt.px, pt.py, leader)

        score = math.hypot(dx, dy) * 0.7 + bias

        # Hard plot boundary constraints (labels never cross axes)
        if box[0] < min_x:
            score += 400_000.0 + (min_x - box[0]) * 400.0
        if box[2] > max_x:
            score += 400_000.0 + (box[2] - max_x) * 400.0
        if box[1] < min_y:
            score += 400_000.0 + (min_y - box[1]) * 400.0
        if box[3] > max_y:
            score += 400_000.0 + (box[3] - max_y) * 400.0

        # Avoid covering the axis-break band
        if avoid_band is not None:
            by0, by1 = avoid_band
            if box[1] < by1 and box[3] > by0:
                score += 60_000.0

        # Avoid overlapping any dot or routing a leader through another dot
        for j, dbox in enumerate(dot_boxes):
            if _boxes_overlap(box, dbox):
                score += 100_000.0
            if j != i:
                for s0, s1 in l_segs:
                    if _segment_intersects_box(s0[0], s0[1], s1[0], s1[1], dbox):
                        score += 95_000.0

        # Avoid overlapping placed labels or crossing their leaders
        for j, prev in enumerate(choice):
            if j == i or prev is None:
                continue
            _, _, _, pbox, pleader = prev
            if _boxes_overlap(box, pbox):
                score += 100_000.0
            p_segs = _polyline_segments(pleader)
            for s0, s1 in p_segs:
                if _segment_intersects_box(s0[0], s0[1], s1[0], s1[1], box):
                    score += 30_000.0
            for s0, s1 in l_segs:
                if _segment_intersects_box(s0[0], s0[1], s1[0], s1[1], pbox):
                    score += 30_000.0
            p_full_segs = _untrimmed_leader_segments(
                screen_points[j].px, screen_points[j].py, pleader
            )
            for s0, s1 in l_full_segs:
                for ps0, ps1 in p_full_segs:
                    if _segments_intersect(s0, s1, ps0, ps1):
                        score += 45_000.0

        # Penalize leaderless labels sitting closer to a different dot than their own
        if not leader:
            own_edge_d = math.hypot(
                pt.px - min(max(pt.px, box[0]), box[2]),
                pt.py - min(max(pt.py, box[1]), box[3]),
            )
            for j, other in enumerate(screen_points):
                if j == i:
                    continue
                other_edge_d = math.hypot(
                    other.px - min(max(other.px, box[0]), box[2]),
                    other.py - min(max(other.py, box[1]), box[3]),
                )
                if other_edge_d < own_edge_d + 4.0 and other_edge_d < 18.0:
                    score += 15_000.0

        return (score, lx, ly, anchor, box, leader)

    order = sorted(
        range(n),
        key=lambda i: (
            not screen_points[i].is_pareto,
            screen_points[i].py,
            screen_points[i].px,
        ),
    )
    for i in order:
        best = min(
            (
                score_candidate(i, dx, dy, anchor, bias)
                for dx, dy, anchor, bias in candidates
            ),
            key=lambda t: t[0],
        )
        choice[i] = best[1:]

    # Refinement passes: single moves + close-pair side swaps to untangle crossings
    for _ in range(3):
        changed = False
        for i in order:
            best = min(
                (
                    score_candidate(i, dx, dy, anchor, bias)
                    for dx, dy, anchor, bias in candidates
                ),
                key=lambda t: t[0],
            )
            if choice[i] != best[1:]:
                choice[i] = best[1:]
                changed = True

        for i in range(n):
            for j in range(i + 1, n):
                ci, cj = choice[i], choice[j]
                assert ci is not None and cj is not None
                li_full = _untrimmed_leader_segments(
                    screen_points[i].px, screen_points[i].py, ci[4]
                )
                lj_full = _untrimmed_leader_segments(
                    screen_points[j].px, screen_points[j].py, cj[4]
                )
                if not any(
                    _segments_intersect(a0, a1, b0, b1)
                    for a0, a1 in li_full
                    for b0, b1 in lj_full
                ):
                    continue
                # Re-solve pair (i, j) jointly to find the lowest-cost non-crossing pair
                choice[i] = None
                choice[j] = None
                cands_i = sorted(
                    (
                        score_candidate(i, dx, dy, anchor, bias)
                        for dx, dy, anchor, bias in candidates
                    ),
                    key=lambda t: t[0],
                )[:12]
                best_pair: (
                    tuple[
                        float,
                        tuple[float, float, str, Box, tuple[Point, ...]],
                        tuple[float, float, str, Box, tuple[Point, ...]],
                    ]
                    | None
                ) = None
                for cand_i in cands_i:
                    choice[i] = cand_i[1:]
                    cand_j = min(
                        (
                            score_candidate(j, dx, dy, anchor, bias)
                            for dx, dy, anchor, bias in candidates
                        ),
                        key=lambda t: t[0],
                    )
                    total = cand_i[0] + cand_j[0]
                    if best_pair is None or total < best_pair[0]:
                        best_pair = (total, cand_i[1:], cand_j[1:])
                if best_pair is not None:
                    choice[i], choice[j] = best_pair[1], best_pair[2]
                    if (choice[i], choice[j]) != (ci, cj):
                        changed = True
                else:
                    choice[i], choice[j] = ci, cj
        if not changed:
            break

    results: list[_LabelPlacement] = []
    for i, pt in enumerate(screen_points):
        chosen = choice[i]
        assert chosen is not None
        lx, ly, anchor, box, leader = chosen
        results.append(
            _LabelPlacement(
                label=pt.label,
                px=pt.px,
                py=pt.py,
                lx=lx,
                ly=ly,
                anchor=anchor,
                color=pt.color,
                is_pareto=pt.is_pareto,
                box=box,
                leader=leader,
            )
        )
    return results


def _render_pareto_scatter_svg(
    valid_points: list[tuple[str, float, float]],
    *,
    legend_model_ids: list[str],
    title: str,
    title_suffix: str,
    subtitle: str,
    x_axis_label: str,
    fmt_x: Callable[[float], str],
    bound_candidates: tuple[float, ...],
    tick_candidates: tuple[float, ...],
    min_clamp: float,
    default_bounds: tuple[float, float, list[float]],
) -> str:
    """Render a Pareto scatter SVG with log X-axis, adaptive broken Y, and smart labels."""
    width = 800
    ox = 70.0
    oy = 82.0
    pw = 696.0
    ph = 326.0
    height = int(oy + ph + 54)
    top_pad = 16.0
    bot_pad = 12.0

    pareto_set = _pareto_ids(valid_points)

    x_min, x_max, x_ticks = _log_x_scale(
        [p[1] for p in valid_points],
        ox,
        pw,
        bound_candidates=bound_candidates,
        tick_candidates=tick_candidates,
        min_clamp=min_clamp,
        default_bounds=default_bounds,
    )
    log_min = math.log10(x_min)
    log_max = math.log10(x_max)

    def to_x(val: float) -> float:
        clamped = min(max(val, x_min), x_max)
        return ox + (math.log10(clamped) - log_min) / (log_max - log_min) * pw

    pcts = sorted(p[2] for p in valid_points)

    use_break = False
    break_y_top = 0.0
    break_y_bot = 0.0
    upper_min = 0.0
    lower_min = 0.0
    lower_max = 0.0
    y_ticks_upper: list[int] = []
    y_ticks_lower: list[int] = []

    if len(pcts) >= 4:
        best_gap = 0.0
        best_idx = -1
        for i in range(len(pcts) - 1):
            gap = pcts[i + 1] - pcts[i]
            upper_frac = (len(pcts) - 1 - i) / len(pcts)
            if gap > best_gap and upper_frac >= 0.7:
                best_gap = gap
                best_idx = i
        if best_gap >= 20.0 and best_idx >= 0:
            upper_cluster_min = pcts[best_idx + 1]
            lower_cluster_max = pcts[best_idx]
            lower_cluster_min = pcts[0]
            span_u = 100.0 - upper_cluster_min
            step_u = 5 if span_u <= 22.0 else 10
            upper_min = max(
                0.0, math.floor((upper_cluster_min - 1.5) / step_u) * step_u
            )
            if upper_min >= 100.0:
                upper_min = 90.0
            lower_min = max(0.0, math.floor((lower_cluster_min - 8.0) / 10.0) * 10.0)
            lower_max = min(
                upper_min - 10.0,
                math.ceil((lower_cluster_max + 8.0) / 10.0) * 10.0,
            )
            if lower_max <= lower_min:
                lower_max = min(upper_min - 10.0, lower_min + 20.0)
            if upper_min > lower_max + 5.0 and lower_max > lower_min:
                use_break = True
                y_ticks_upper = list(range(int(upper_min), 101, step_u))
                y_ticks_lower = [int(lower_min), int(lower_max)]

                break_gap_px = 16.0
                lower_h = 54.0
                upper_h = ph - top_pad - bot_pad - break_gap_px - lower_h
                break_y_top = oy + top_pad + upper_h
                break_y_bot = break_y_top + break_gap_px

                def to_y(pct: float) -> float:
                    if pct >= upper_min:
                        frac = (pct - upper_min) / (100.0 - upper_min)
                        return oy + top_pad + (1.0 - frac) * upper_h
                    frac = (pct - lower_min) / (lower_max - lower_min)
                    frac = min(max(frac, 0.0), 1.0)
                    return break_y_bot + (1.0 - frac) * lower_h

    if not use_break:
        if pcts:
            y_floor = max(0, int(math.floor((pcts[0] - 5.0) / 10.0) * 10))
            if y_floor >= 100:
                y_floor = 90
            span = 100 - y_floor
            step = 10 if span <= 50 else 20
            if y_floor % step != 0:
                y_floor = (y_floor // step) * step
        else:
            y_floor = 0
            step = 25
        y_ticks_upper = list(range(y_floor, 101, step))
        usable_h = ph - top_pad - bot_pad

        def to_y(pct: float) -> float:
            frac = (pct - y_floor) / (100.0 - y_floor)
            frac = min(max(frac, 0.0), 1.0)
            return oy + top_pad + (1.0 - frac) * usable_h

    seen_families: dict[str, str] = {}
    for model_id in legend_model_ids:
        fname, fcol = _family_for(model_id)
        seen_families.setdefault(fname, fcol)

    svg: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">'
        ),
        "<style>text { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }</style>",
        f'<rect width="{width}" height="{height}" rx="8" fill="#ffffff" stroke="#e5e7eb"/>',
        (
            f'<text x="{width / 2:.1f}" y="27" text-anchor="middle" '
            f'font-size="15" font-weight="700" fill="#111827">'
            f"{escape(title)} — {escape(title_suffix)}</text>"
        ),
        (
            f'<text x="{width / 2:.1f}" y="45" text-anchor="middle" '
            f'font-size="11" fill="#6b7280">{escape(subtitle)}</text>'
        ),
    ]

    # Single-line semantic family legend
    if seen_families:
        legend_items = list(seen_families.items())
        item_gap = 24.0
        item_ws = [15.0 + len(name) * 6.4 for name, _ in legend_items]
        total_lw = sum(item_ws) + item_gap * max(len(legend_items) - 1, 0)
        cx_leg = max(24.0, (width - total_lw) / 2.0)
        for (fname, fcol), iw in zip(legend_items, item_ws, strict=True):
            svg.append(
                f'<circle cx="{cx_leg + 4.5:.1f}" cy="63.5" r="4.5" fill="{fcol}"/>'
            )
            svg.append(
                f'<text x="{cx_leg + 13.0:.1f}" y="67.0" font-size="11" '
                f'font-weight="500" fill="#374151">{escape(fname)}</text>'
            )
            cx_leg += iw + item_gap

    # Plot background
    svg.append(
        f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#fafafa"/>'
    )

    # Vertical log gridlines
    for idx, tick in enumerate(x_ticks):
        x = to_x(tick)
        stroke = "#374151" if idx == 0 else "#e5e7eb"
        svg.append(
            f'<line x1="{x:.1f}" y1="{oy:.1f}" x2="{x:.1f}" y2="{oy + ph:.1f}" '
            f'stroke="{stroke}" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:.1f}" y="{oy + ph + 17:.1f}" text-anchor="middle" '
            f'font-size="10.5" fill="#4b5563">{escape(fmt_x(tick))}</text>'
        )

    # Horizontal gridlines (upper band)
    for pct in y_ticks_upper:
        y = to_y(float(pct))
        svg.append(
            f'<line x1="{ox:.1f}" y1="{y:.1f}" x2="{ox + pw:.1f}" y2="{y:.1f}" '
            f'stroke="#e5e7eb" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{ox - 10:.1f}" y="{y + 3.5:.1f}" text-anchor="end" '
            f'font-size="10.5" fill="#4b5563">{pct}%</text>'
        )

    # Adaptive broken-axis separator and lower outlier strip
    avoid_band: tuple[float, float] | None = None
    if use_break:
        avoid_band = (break_y_top - 2.0, break_y_bot + 2.0)
        svg.append(
            f'<rect x="{ox + 0.5:.1f}" y="{break_y_top:.1f}" width="{pw - 0.5:.1f}" '
            f'height="{break_y_bot - break_y_top:.1f}" fill="#ffffff"/>'
        )
        svg.append(
            f'<line x1="{ox:.1f}" y1="{break_y_top:.1f}" x2="{ox + pw:.1f}" y2="{break_y_top:.1f}" '
            f'stroke="#d1d5db" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        svg.append(
            f'<line x1="{ox:.1f}" y1="{break_y_bot:.1f}" x2="{ox + pw:.1f}" y2="{break_y_bot:.1f}" '
            f'stroke="#d1d5db" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        mid_b = (break_y_top + break_y_bot) / 2.0
        svg.append(
            f'<line x1="{ox:.1f}" y1="{break_y_top:.1f}" x2="{ox:.1f}" y2="{break_y_bot:.1f}" '
            f'stroke="#ffffff" stroke-width="2.5"/>'
        )
        svg.append(
            f'<path d="M {ox - 5:.1f} {mid_b - 2:.1f} L {ox + 5:.1f} {mid_b - 6:.1f} '
            f'M {ox - 5:.1f} {mid_b + 5:.1f} L {ox + 5:.1f} {mid_b + 1:.1f}" '
            f'stroke="#374151" stroke-width="1.2" fill="none"/>'
        )
        svg.append(
            f'<text x="{ox + pw - 8:.1f}" y="{mid_b + 3.5:.1f}" text-anchor="end" '
            f'font-size="9.5" font-style="italic" fill="#9ca3af">axis break (low outliers below)</text>'
        )
        for pct in y_ticks_lower:
            y = to_y(float(pct))
            svg.append(
                f'<line x1="{ox:.1f}" y1="{y:.1f}" x2="{ox + pw:.1f}" y2="{y:.1f}" '
                f'stroke="#e5e7eb" stroke-width="1"/>'
            )
            svg.append(
                f'<text x="{ox - 10:.1f}" y="{y + 3.5:.1f}" text-anchor="end" '
                f'font-size="10.5" fill="#4b5563">{pct}%</text>'
            )

    # Bottom axis spine and subtle top border
    svg.append(
        f'<line x1="{ox:.1f}" y1="{oy + ph:.1f}" x2="{ox + pw:.1f}" y2="{oy + ph:.1f}" '
        f'stroke="#374151" stroke-width="1"/>'
    )
    svg.append(
        f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox + pw:.1f}" y2="{oy:.1f}" '
        f'stroke="#e5e7eb" stroke-width="1"/>'
    )

    # Axis titles
    svg.append(
        f'<text x="{ox + pw / 2:.1f}" y="{oy + ph + 38:.1f}" text-anchor="middle" '
        f'font-size="11.5" font-weight="500" fill="#374151">{escape(x_axis_label)}</text>'
    )
    svg.append(
        f'<text x="19" y="{oy + ph / 2:.1f}" text-anchor="middle" '
        f'font-size="11.5" font-weight="500" fill="#374151" '
        f'transform="rotate(-90 19 {oy + ph / 2:.1f})">Pass Rate</text>'
    )

    screen_points = [
        _ScreenPoint(
            label=label,
            x_ms=x_val,
            y_pct=y_pct,
            px=to_x(x_val),
            py=to_y(y_pct),
            color=_family_for(label)[1],
            is_pareto=label in pareto_set,
        )
        for label, x_val, y_pct in valid_points
    ]

    # Pareto frontier dashed polyline
    frontier = [
        (pt.px, pt.py)
        for pt in sorted(screen_points, key=lambda p: (p.x_ms, -p.y_pct))
        if pt.is_pareto
    ]
    if len(frontier) >= 2:
        pts_attr = " ".join(f"{x:.1f},{y:.1f}" for x, y in frontier)
        svg.append(
            f'<polyline points="{pts_attr}" fill="none" stroke="#9ca3af" '
            f'stroke-width="1.5" stroke-dasharray="5,4"/>'
        )

    placements = _place_labels(
        screen_points, ox=ox, oy=oy, pw=pw, ph=ph, avoid_band=avoid_band
    )

    # Leader lines behind dots and labels
    for pl in placements:
        if len(pl.leader) >= 2:
            pts_attr = " ".join(f"{x:.1f},{y:.1f}" for x, y in pl.leader)
            opacity = "0.65" if pl.is_pareto else "0.45"
            svg.append(
                f'<polyline points="{pts_attr}" fill="none" stroke="{pl.color}" '
                f'stroke-opacity="{opacity}" stroke-width="1.1"/>'
            )

    # Dots (dominated first, Pareto on top with subtle halo ring)
    for pt in sorted(screen_points, key=lambda p: p.is_pareto):
        title_txt = f"{escape(pt.label)}: {pt.y_pct:.1f}%, {escape(fmt_x(pt.x_ms))}"
        if pt.is_pareto:
            svg.append(
                f'<circle cx="{pt.px:.1f}" cy="{pt.py:.1f}" r="{_DOT_RADIUS + 3.0:.1f}" '
                f'fill="{pt.color}" fill-opacity="0.16"/>'
            )
            svg.append(
                f'<circle cx="{pt.px:.1f}" cy="{pt.py:.1f}" r="{_DOT_RADIUS + 0.5:.1f}" '
                f'fill="{pt.color}" stroke="#ffffff" stroke-width="1.6">'
                f"<title>{title_txt}</title></circle>"
            )
        else:
            svg.append(
                f'<circle cx="{pt.px:.1f}" cy="{pt.py:.1f}" r="{_DOT_RADIUS - 0.5:.1f}" '
                f'fill="{pt.color}" fill-opacity="0.82" stroke="#ffffff" stroke-width="1.4">'
                f"<title>{title_txt}</title></circle>"
            )

    # Labels on top with white halo
    for pl in placements:
        weight = "600" if pl.is_pareto else "400"
        fill = "#111827" if pl.is_pareto else "#4b5563"
        svg.append(
            f'<text x="{pl.lx:.1f}" y="{pl.ly:.1f}" text-anchor="{pl.anchor}" '
            f'font-size="11" font-weight="{weight}" fill="{fill}" '
            f'stroke="#ffffff" stroke-width="3.2" paint-order="stroke">'
            f"{escape(pl.label)}</text>"
        )

    svg.append("</svg>\n")
    return "\n".join(svg)


def render_pareto_svg(
    rows: list[ParetoSummaryRow],
    *,
    title: str = "Control Admin Pareto Frontier",
) -> str:
    """Render a Pass Rate vs. Avg Latency Pareto SVG."""
    valid_points = [
        (row.model_id, float(row.avg_duration_ms), row.pass_rate * 100.0)
        for row in rows
        if row.avg_duration_ms is not None
    ]
    return _render_pareto_scatter_svg(
        valid_points,
        legend_model_ids=[row.model_id for row in rows],
        title=title,
        title_suffix="Pass Rate vs. Avg Latency",
        subtitle="↖ top-left is better · log latency scale · dashed line & bold = Pareto frontier",
        x_axis_label="Avg Latency / Task (log scale)",
        fmt_x=_fmt_ms_axis,
        bound_candidates=_LOG_BOUND_CANDIDATES,
        tick_candidates=_LOG_TICK_CANDIDATES,
        min_clamp=50.0,
        default_bounds=(
            1_000.0,
            10_000.0,
            [1_000.0, 2_000.0, 3_000.0, 5_000.0, 10_000.0],
        ),
    )


def render_cost_pareto_svg(
    rows: list[ParetoSummaryRow],
    *,
    title: str = "Control Admin Pareto Frontier",
) -> str:
    """Render a Pass Rate vs. Est. Cost per 100 Tasks Pareto SVG."""
    valid_points = [
        (row.model_id, float(row.avg_cost_per_100_usd), row.pass_rate * 100.0)
        for row in rows
        if row.avg_cost_per_100_usd is not None and row.avg_cost_per_100_usd > 0
    ]
    return _render_pareto_scatter_svg(
        valid_points,
        legend_model_ids=[p[0] for p in valid_points],
        title=title,
        title_suffix="Pass Rate vs. Est. Cost / 100 Tasks",
        subtitle="↖ top-left is better · log cost (cache-adjusted where logged; excl. unlogged thinking) · dashed line & bold = Pareto frontier",
        x_axis_label="Est. Cost / 100 Tasks (USD, log scale)",
        fmt_x=_fmt_usd_axis,
        bound_candidates=_COST_BOUND_CANDIDATES,
        tick_candidates=_COST_TICK_CANDIDATES,
        min_clamp=0.05,
        default_bounds=(0.1, 10.0, [0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0]),
    )
