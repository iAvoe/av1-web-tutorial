"""Render htmldata.txt as per-video, per-metric FPS/Score graphs.

Speed is taken directly from the table in fps.
Each metric uses one representative score column from the table.
"""

from __future__ import annotations

import os, re, matplotlib, numpy as np, matplotlib.pyplot as plt
from collections import OrderedDict
from dataclasses import dataclass
from html.parser import HTMLParser

matplotlib.use("Agg")

from matplotlib.lines import Line2D
from matplotlib.patches import Polygon
from matplotlib import scale as mscale
from matplotlib.ticker import FuncFormatter


BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "htmldata-3vs3.1.txt")
OUT_DIR = os.path.join(BASE, "time_score_graphs")

TIME_COL = 2
BITRATE_COL = TIME_COL + 1
FPS_X_LIMITS = (0, 50)

# The current htmldata.txt layout has no 编码器/encoder column.
DEFAULT_ENCODER = "SVTAV1"

# ---------------------------------------------------------------------------
# XPSNR perceptual score: pct(dB) = C - K * 10^(-dB/10)
# Anchors: 30 dB -> 0%, 42 dB -> 91%.  (Linear in normalized error energy.)
# ---------------------------------------------------------------------------
XPSNR_PCT_K = 91.0 / (10.0 ** -3 - 10.0 ** -4.2)
XPSNR_PCT_C = XPSNR_PCT_K * 10.0 ** -3
# 修改原有函数
XPSNR_COMPRESSION = 1.1 # 越小压缩越弱，越大约类似线性

def xpsnr_dB_to_score(values):
    """Forward: XPSNR dB -> score percent with adjustable compression."""
    # 原始线性映射
    linear_score = XPSNR_PCT_C - XPSNR_PCT_K * np.power(10.0, -np.asarray(values) / 10.0)
    # 归一化到 0-1 再应用幂变换
    normalized = linear_score / 100
    normalized = np.clip(normalized, 0, 1)
    return np.power(normalized, XPSNR_COMPRESSION) * 100

def xpsnr_score_to_dB(values):
    """Inverse: score percent -> XPSNR dB."""
    values = np.asarray(values, dtype=float)
    normalized = np.clip(values / 100, 0, 1)
    # 逆幂变换
    linear_normalized = np.power(normalized, 1 / XPSNR_COMPRESSION)
    linear_score = linear_normalized * 100
    ratio = np.clip((XPSNR_PCT_C - linear_score) / XPSNR_PCT_K, 1e-12, None)
    return -10.0 * np.log10(ratio)

class XPSNRScale(mscale.FuncScale):
    """Y-axis scale that places XPSNR dB at its perceptual score position."""

    name = "xpsnr"

    def __init__(self, axis, **kwargs):
        super().__init__(axis, (xpsnr_dB_to_score, xpsnr_score_to_dB))


mscale.register_scale(XPSNRScale)

METRICS = [
    {"key": "xpsnr", "title": "XPSNR", "score_col": 4, "score_label": "Y dB"},
    {"key": "vmaf_061", "title": "VMAF 0.6.1", "score_col": 7, "score_label": "4k"},
    {"key": "ssimulacra_21", "title": "SSIMULACRA 2.1", "score_col": 9, "score_label": "mean"},
]

METRIC_Y_LIMITS = {
    "xpsnr": (30, 48),
    "vmaf_061": (50, 103),
    "ssimulacra_21": (50, 103),
}

SECTION_COLORS = [
    "#60A5FA",  # blue-400
    "#34D399",  # emerald-400
    "#F472B6",  # pink-400
    "#FBBF24",  # amber-400
    "#38BDF8",  # sky-400
    "#A78BFA",  # violet-400
    "#FB7185",  # rose-400
]

ENCODER_STYLE = {
    "x265": {"marker": "$X$", "size": 115},
    "SVTAV1v3.1": {"marker": "$A$", "size": 120},
    "SVTAV1v3.0": {"marker": "$a$", "size": 90},
}

ENCODER_NAME_MAP = {
    "x265 4.0": "x265",
    "SVTAV1 3.1": "SVTAV1v3.1",
    "SVTAV1 3.0": "SVTAV1v3.0",
}

# ---------------------------------------------------------------------------
# Per-video dark themes. The first theme keeps the previous slate palette.
# ---------------------------------------------------------------------------

VIDEO_THEMES = [
    {
        "name": "slate",
        "fig_bg": "#0B1220",
        "ax_bg": "#0F172A",
        "grid": "#1E293B",
        "spine": "#334155",
        "text_primary": "#E2E8F0",
        "text_secondary": "#94A3B8",
        "annotation_bg": "#1E293B",
        "annotation_edge": "#3B4A61",
        "annotation_text": "#CBD5E1",
        "accent": SECTION_COLORS[0],
        "marker_edge": "#0B1220",
    },
    {
        "name": "graphite",
        "fig_bg": "#090A0F",
        "ax_bg": "#111318",
        "grid": "#242832",
        "spine": "#3A4050",
        "text_primary": "#E7EAF0",
        "text_secondary": "#A0A7B4",
        "annotation_bg": "#1B1F28",
        "annotation_edge": "#444B5C",
        "annotation_text": "#D7DBE4",
        "accent": SECTION_COLORS[1],
        "marker_edge": "#090A0F",
    },
    {
        "name": "forest",
        "fig_bg": "#06120E",
        "ax_bg": "#0B1D16",
        "grid": "#173429",
        "spine": "#2C5848",
        "text_primary": "#DDF3EA",
        "text_secondary": "#8EB8A8",
        "annotation_bg": "#10291F",
        "annotation_edge": "#2E6752",
        "annotation_text": "#C7E6DA",
        "accent": SECTION_COLORS[2],
        "marker_edge": "#06120E",
    },
    {
        "name": "plum",
        "fig_bg": "#120B18",
        "ax_bg": "#1A1024",
        "grid": "#302044",
        "spine": "#50346A",
        "text_primary": "#EFE5F7",
        "text_secondary": "#B8A0C9",
        "annotation_bg": "#251735",
        "annotation_edge": "#5B3C78",
        "annotation_text": "#E2D3EC",
        "accent": SECTION_COLORS[3],
        "marker_edge": "#120B18",
    },
    {
        "name": "deep_teal",
        "fig_bg": "#061316",
        "ax_bg": "#0A2025",
        "grid": "#153840",
        "spine": "#2B5D66",
        "text_primary": "#DDF3F5",
        "text_secondary": "#8CB9BF",
        "annotation_bg": "#102A30",
        "annotation_edge": "#326976",
        "annotation_text": "#C9E7EA",
        "accent": SECTION_COLORS[4],
        "marker_edge": "#061316",
    },
    {
        "name": "wine",
        "fig_bg": "#160B11",
        "ax_bg": "#211019",
        "grid": "#3A1E2B",
        "spine": "#65364A",
        "text_primary": "#F4E3EA",
        "text_secondary": "#C09AA9",
        "annotation_bg": "#2D1622",
        "annotation_edge": "#6F3C54",
        "annotation_text": "#E9CAD6",
        "accent": SECTION_COLORS[5],
        "marker_edge": "#160B11",
    },
    {
        "name": "midnight_gold",
        "fig_bg": "#11100A",
        "ax_bg": "#1A1810",
        "grid": "#302C1D",
        "spine": "#5A5133",
        "text_primary": "#EFEAD8",
        "text_secondary": "#B8AD83",
        "annotation_bg": "#242012",
        "annotation_edge": "#665A36",
        "annotation_text": "#E4DAB7",
        "accent": SECTION_COLORS[6],
        "marker_edge": "#11100A",
    },
]

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
})


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self._table = None
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self._table = []
            self.tables.append(self._table)
        elif tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            class_attr = attrs.get("class") or ""
            self._cell = {
                "text": [],
                "colspan": int(attrs.get("colspan", 1) or 1),
                "header": tag == "th",
                "classes": class_attr.split(),
            }

    def handle_data(self, data):
        if self._cell is not None:
            self._cell["text"].append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            if self._row is not None and self._cell is not None:
                self._cell["text"] = "".join(self._cell["text"]).strip()
                self._row.append(self._cell)
            self._cell = None
        elif tag == "tr":
            if self._table is not None and self._row is not None:
                self._table.append(self._row)
            self._row = None


@dataclass
class Record:
    section: str
    encoder: str
    option: str
    fps: float
    bitrate_kbps: float
    scores: dict[str, float]


def row_kind(row, ncols):
    if not row:
        return None
    classes = set(row[0]["classes"])
    if (
        row[0]["colspan"] == ncols
        and not row[0]["header"]
        and {"align-items-center", "t-light-gray"}.issubset(classes)
    ):
        return "section"
    return "header" if row[0]["header"] else "data"


def parse_float(text):
    return float(text.replace(",", "").strip())


def encoder_style(encoder, theme):
    style = dict(ENCODER_STYLE.get(encoder, {"marker": "o", "size": 70}))
    style["edge"] = theme["marker_edge"]
    return style


def theme_for_index(index):
    return VIDEO_THEMES[index % len(VIDEO_THEMES)]


def load_records():
    parser = TableParser()
    with open(SRC, encoding="utf-8") as f:
        parser.feed(f.read())

    if not parser.tables:
        raise RuntimeError("htmldata.txt does not contain the expected benchmark table")

    # htmldata.txt contains a single benchmark table; use the last one found.
    main = parser.tables[-1]
    ncols = 13
    section = ""
    records = []

    for row in main:
        kind = row_kind(row, ncols)
        if kind == "section":
            section = row[0]["text"]
            continue
        if kind != "data" or len(row) < 13:
            continue
        try:
            fps = parse_float(row[TIME_COL]["text"])
            bitrate_kbps = parse_float(row[BITRATE_COL]["text"])
            scores = {
                metric["key"]: parse_float(row[metric["score_col"]]["text"])
                for metric in METRICS
            }
        except Exception:
            continue
        records.append(
            Record(
                section=section,
                encoder=ENCODER_NAME_MAP.get(row[0]["text"], row[0]["text"]),
                option=row[1]["text"],
                fps=fps,
                bitrate_kbps=bitrate_kbps,
                scores=scores,
            )
        )

    return records


def section_order(records):
    seen = OrderedDict()
    for r in records:
        if r.section not in seen:
            seen[r.section] = None
    return list(seen.keys())


def safe_slug(text):
    text = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")
    return text or "graph"


def rank_labels(rows, metric_key):
    ordered = sorted(rows, key=lambda r: (-r.scores[metric_key], r.fps, r.option))
    return {id(rec): f"#{i + 1}" for i, rec in enumerate(ordered)}


def annotate_points(ax, points, metric_key, labels, theme):
    coords = np.array([
        (rec.fps, rec.scores[metric_key])
        for rec in points
    ])

    center_x, center_y = np.median(coords[:, 0]), np.median(coords[:, 1])

    x_range = ax.get_xlim()[1] - ax.get_xlim()[0] or 1.0
    y_range = ax.get_ylim()[1] - ax.get_ylim()[0] or 1.0

    fig = ax.get_figure()

    # ------------------------------------------------------------------
    # Initial placement
    # ------------------------------------------------------------------

    annotations = []

    for i, rec in enumerate(points):
        x, y = rec.fps, rec.scores[metric_key]
        rank_num = int(labels[id(rec)][1:])

        dx_norm = (x - center_x) / x_range
        dy_norm = (y - center_y) / y_range
        angle = np.arctan2(dy_norm, dx_norm)

        dists = np.hypot(
            (coords[:, 0] - x) / x_range,
            (coords[:, 1] - y) / y_range,
        )
        neighbor_count = np.sum(dists < 0.08)

        base_dist = 30 + neighbor_count * 10 + (rank_num % 3) * 6

        dx = base_dist * np.cos(angle)
        dy = base_dist * np.sin(angle)

        annotations.append({
            "rec": rec,
            "x": x,
            "y": y,
            "dx": dx,
            "dy": dy,
        })

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def apply_offsets():
        for item in annotations:
            ann = item["ann"]
            ann.set_position((item["dx"], item["dy"]))

    def clamp_to_axes():
        """
        Keep the actual text bbox inside the axes bbox.
        All coordinates here are display pixels.
        """
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        axes_bbox = ax.get_window_extent(renderer)

        for item in annotations:
            ann = item["ann"]
            bbox = ann.get_window_extent(renderer)

            shift_x = 0.0
            shift_y = 0.0

            margin = 3.0

            if bbox.x0 < axes_bbox.x0 + margin:
                shift_x += axes_bbox.x0 + margin - bbox.x0

            if bbox.x1 > axes_bbox.x1 - margin:
                shift_x -= bbox.x1 - (axes_bbox.x1 - margin)

            if bbox.y0 < axes_bbox.y0 + margin:
                shift_y += axes_bbox.y0 + margin - bbox.y0

            if bbox.y1 > axes_bbox.y1 - margin:
                shift_y -= bbox.y1 - (axes_bbox.y1 - margin)

            # display pixels -> points
            item["dx"] += shift_x * 72 / fig.dpi
            item["dy"] += shift_y * 72 / fig.dpi

    def resolve_overlaps():
        """
        Resolve only significant annotation overlaps.

        Small overlaps are intentionally allowed to keep labels
        close to their data points and avoid excessive displacement.
        """
        max_iterations = 6

        # Overlap must exceed these fractions of the smaller bbox.
        min_overlap_x = 0.30
        min_overlap_y = 0.20

        # Maximum movement per iteration, in pixels.
        max_shift = 9.0

        for _ in range(max_iterations):
            apply_offsets()
            fig.canvas.draw()

            renderer = fig.canvas.get_renderer()

            boxes = [
                item["ann"].get_window_extent(renderer)
                for item in annotations
            ]

            moved = False

            for i in range(len(annotations)):
                for j in range(i + 1, len(annotations)):
                    a = boxes[i]
                    b = boxes[j]

                    overlap_x = min(a.x1, b.x1) - max(a.x0, b.x0)
                    overlap_y = min(a.y1, b.y1) - max(a.y0, b.y0)

                    if overlap_x <= 0 or overlap_y <= 0:
                        continue

                    width_a = a.width
                    width_b = b.width
                    height_a = a.height
                    height_b = b.height

                    # Ignore small / acceptable overlaps.
                    if overlap_x < min(width_a, width_b) * min_overlap_x:
                        continue

                    if overlap_y < min(height_a, height_b) * min_overlap_y:
                        continue

                    moved = True

                    # Move along the axis with the smaller required movement.
                    if overlap_x / min(width_a, width_b) < \
                    overlap_y / min(height_a, height_b):

                        shift = min(overlap_x, max_shift)

                        if a.x0 < b.x0:
                            move_a = -shift / 2
                            move_b = shift / 2
                        else:
                            move_a = shift / 2
                            move_b = -shift / 2

                        annotations[i]["dx"] += move_a * 72 / fig.dpi
                        annotations[j]["dx"] += move_b * 72 / fig.dpi

                    else:
                        shift = min(overlap_y, max_shift)

                        if a.y0 < b.y0:
                            move_a = -shift / 2
                            move_b = shift / 2
                        else:
                            move_a = shift / 2
                            move_b = -shift / 2

                        annotations[i]["dy"] += move_a * 72 / fig.dpi
                        annotations[j]["dy"] += move_b * 72 / fig.dpi

            if not moved:
                break

            # Prevent the small adjustments from pushing labels outside.
            clamp_to_axes()

    def resolve_edge_vertical_overlaps():
        """
        Re-pack labels that get squeezed against the top or bottom edge.

        The normal overlap resolver can separate labels in open space, but once
        a label is clamped to the axes border, further movement tends to stack
        labels vertically. This pass keeps that edge stack readable by
        redistributing only the y offsets.
        """
        max_iterations = 5
        edge_band = 50.0  # pixels from the axes edge to consider "edge-bound".
        min_gap = 4.0     # pixels between stacked edge labels.

        for edge in ("top", "bottom"):
            for _ in range(max_iterations):
                apply_offsets()
                fig.canvas.draw()

                renderer = fig.canvas.get_renderer()
                axes_bbox = ax.get_window_extent(renderer)

                items = []
                for item in annotations:
                    bbox = item["ann"].get_window_extent(renderer)

                    if edge == "top":
                        if bbox.y1 < axes_bbox.y1 - edge_band:
                            continue
                    else:
                        if bbox.y0 > axes_bbox.y0 + edge_band:
                            continue

                    items.append((item, bbox))

                if len(items) < 2:
                    break

                moved = False

                if edge == "top":
                    items.sort(key=lambda pair: pair[1].y1, reverse=True)
                    cursor = axes_bbox.y1 - 3.0

                    for item, bbox in items:
                        target_y1 = min(bbox.y1, cursor)
                        if target_y1 < bbox.y1:
                            shift_y = target_y1 - bbox.y1
                            item["dy"] += shift_y * 72 / fig.dpi
                            moved = True

                        # Stack the next label below this one.
                        cursor = min(target_y1, bbox.y1) - bbox.height - min_gap

                else:
                    items.sort(key=lambda pair: pair[1].y0)
                    cursor = axes_bbox.y0 + 3.0

                    for item, bbox in items:
                        target_y0 = max(bbox.y0, cursor)
                        if target_y0 > bbox.y0:
                            shift_y = target_y0 - bbox.y0
                            item["dy"] += shift_y * 72 / fig.dpi
                            moved = True

                        # Stack the next label above this one.
                        cursor = max(target_y0, bbox.y0) + bbox.height + min_gap

                if not moved:
                    break

                # Keep the repacked labels inside the axes after each pass.
                clamp_to_axes()

    # ------------------------------------------------------------------
    # Create annotations
    # ------------------------------------------------------------------
    for item in annotations:
        rec = item["rec"]
        dx = item["dx"]
        dy = item["dy"]

        label = f"{rec.option}\n{labels[id(rec)]} · {rec.bitrate_kbps / 1000:.2f} Mbps"

        ann = ax.annotate(
            label,
            (item["x"], item["y"]),
            xytext=(dx, dy),
            textcoords="offset points",
            ha="center",
            va="center",
            multialignment="center",
            fontsize=6,
            color=theme["annotation_text"],
            bbox={
                "boxstyle": "round,pad=0.2",
                "fc": theme["annotation_bg"],
                "ec": theme["annotation_edge"],
                "lw": 0.5,
                "alpha": 0.8,
            },
            arrowprops=dict(
                arrowstyle="-",
                color=theme["text_secondary"],
                alpha=0.55,
                lw=0.5,
                shrinkA=2,
                shrinkB=4,
                relpos=(0.5, 0.5),
            ),
            zorder=7,
        )

        item["ann"] = ann

    # ------------------------------------------------------------------
    # Layout pass
    # ------------------------------------------------------------------

    # First make sure labels are inside the axes.
    clamp_to_axes()

    # Then resolve text-text collisions.
    resolve_overlaps()

    # Re-pack labels that are forced to the top or bottom edge.
    resolve_edge_vertical_overlaps()

    # Final boundary correction.
    clamp_to_axes()

    # Update alignment after possible movement.
    for item in annotations:
        ann = item["ann"]
        dx = item["dx"]
        dy = item["dy"]

        ann.set_ha("left" if dx >= 0 else "right")
        ann.set_va("bottom" if dy >= 0 else "top")

        # Arrow connection point follows the final direction.
        ann.arrow_patch.set_connectionstyle("arc3")

    fig.canvas.draw()

def add_diagonal_direction_indicator(ax, theme):
    """
    Draw a subtle diagonal direction indicator in the background.
    Uses multiple faint parallel lines to create a gradient-like texture
    from bottom-left to top-right, plus a text label.
    """
    # Get the aspect ratio of the axes in display space
    bbox = ax.get_position()
    fig = ax.get_figure()
    fig_width, fig_height = fig.get_size_inches()

    # Axes dimensions in inches
    ax_width = bbox.width * fig_width
    ax_height = bbox.height * fig_height

    # Calculate the visual angle of the diagonal in display space
    # In axes coordinates, the diagonal goes from (0,0) to (1,1)
    # But visually, it's stretched by the aspect ratio
    # The angle is: arctan2(height, width) - this is the angle of the diagonal line
    angle_deg = np.degrees(np.arctan2(ax_height, ax_width))

    # For the diagonal from bottom-left to top-right, the direction vector in axes coords
    # is (1, 1), but we want to draw lines parallel to this diagonal
    # The perpendicular offset direction in axes coords is (-1, 1) normalized
    # Wait, we need to account for aspect ratio when drawing parallel lines

    # Instead of using normalized axes coords for offset, use display coords
    # The diagonal in axes coords: from (0.06, 0.06) to (0.94, 0.94)
    x0, y0 = 0.06, 0.06
    x1, y1 = 0.94, 0.94

    # Direction in axes coords
    dx_ax = x1 - x0
    dy_ax = y1 - y0

    # Convert to display coords for accurate perpendicular calculation
    trans = ax.transAxes.transform

    # Start and end points in display coords
    disp_start = trans((x0, y0))
    disp_end = trans((x1, y1))

    # Direction in display coords
    dx_disp = disp_end[0] - disp_start[0]
    dy_disp = disp_end[1] - disp_start[1]
    length_disp = np.hypot(dx_disp, dy_disp)

    # Normalized direction in display coords
    ux_disp = dx_disp / length_disp
    uy_disp = dy_disp / length_disp

    # Perpendicular direction in display coords
    px_disp = -uy_disp
    py_disp = ux_disp

    # Convert perpendicular vector back to axes coords
    # We need to scale by the inverse of the display transform
    # Simpler: use a fixed offset in axes coords and scale by aspect ratio
    # Actually, let's just use axes coords with aspect ratio consideration

    # For the parallel lines, we want them in axes coords but offset perpendicular
    # to the visual diagonal. The visual diagonal direction in axes coords
    # is not (1,1) when scaled by aspect ratio.

    # Simple approach: just draw lines parallel to the diagonal in axes coords
    # Offset them by a small amount in axes coords, scaling by aspect ratio
    # to make them visually evenly spaced

    # Diagonal line in axes coords
    x0, y0 = 0.06, 0.06
    x1, y1 = 0.94, 0.94

    # Direction vector in axes coords (normalized)
    dx_ax = x1 - x0
    dy_ax = y1 - y0
    length_ax = np.hypot(dx_ax, dy_ax)
    ux_ax = dx_ax / length_ax
    uy_ax = dy_ax / length_ax

    # Perpendicular in axes coords (not visually perpendicular, but we'll adjust)
    px_ax = -uy_ax
    py_ax = ux_ax

    # Now we need to adjust offset so that lines are visually evenly spaced
    # The visual spacing depends on the aspect ratio
    # We'll use a scaling factor for the perpendicular offset
    # The visual perpendicular direction should be perpendicular to the visual diagonal
    # In axes coords, this means scaling the y-component by the aspect ratio
    # A visually perpendicular vector in axes coords: (-dy_ax * ax_width, dx_ax * ax_height)
    # Normalize it

    # Calculate the visually perpendicular vector in axes coords
    perp_x_ax = -dy_ax * ax_width
    perp_y_ax = dx_ax * ax_height
    perp_length = np.hypot(perp_x_ax, perp_y_ax)
    perp_x_ax /= perp_length
    perp_y_ax /= perp_length

    # Now use this for offsetting
    n_lines = 20
    line_spacing = 0.025  # In axes coords along the perpendicular direction

    for i in range(n_lines):
        # Offset from the main diagonal
        offset = (i - n_lines/2) * line_spacing

        # Offset in axes coords using the visually perpendicular direction
        offset_x = offset * perp_x_ax
        offset_y = offset * perp_y_ax

        # Start and end points for this line
        # Extend beyond the axes to ensure full coverage
        extend = 0.15
        start_x = x0 + offset_x - extend * ux_ax
        start_y = y0 + offset_y - extend * uy_ax
        end_x = x1 + offset_x + extend * ux_ax
        end_y = y1 + offset_y + extend * uy_ax

        # Clip to axes boundaries to avoid artifacts
        # But since we're drawing in axes coords, we can just let it go beyond
        # and it will be clipped by the axes

        # Alpha increases towards the center line
        dist_from_center = abs(i - n_lines/2) / (n_lines/2)
        alpha = 0.01 + 0.05 * (1 - dist_from_center)  # 0.01 to 0.06

        ax.plot(
            [start_x, end_x],
            [start_y, end_y],
            transform=ax.transAxes,
            color=theme["text_secondary"],
            alpha=alpha,
            linewidth=0.7,
            solid_capstyle="butt",
            zorder=0.3,  # Behind everything
            clip_on=True,
        )


def add_higher_is_better_indicator(ax, theme):
    fig = ax.get_figure()

    # 强制更新当前画布布局，确保 subplots_adjust 的几何参数已生效
    fig.canvas.draw()

    # 直接获取 Axes 在画布上的实际像素宽高
    bbox = ax.get_window_extent()
    ax_width = bbox.width
    ax_height = bbox.height

    # 实际渲染时的斜线角度（Axes 归一化坐标下斜率为 1.0）
    angle_deg = np.degrees(np.arctan2(ax_height, ax_width))

    # 方向向量与偏移量计算保持不变...
    x0, y0 = 0.06, 0.06
    x1, y1 = 0.94, 0.94
    dx_ax = x1 - x0
    dy_ax = y1 - y0

    perp_x_ax = -dy_ax * ax_width
    perp_y_ax = dx_ax * ax_height
    perp_length = np.hypot(perp_x_ax, perp_y_ax)
    perp_x_ax /= perp_length
    perp_y_ax /= perp_length

    # 绘制背景平行线...
    # (中间绘制线条的代码保持原样)

    # 绘制文本，使用最新计算的 angle_deg
    t_pos = 0.50
    mid_x = x0 + (x1 - x0) * t_pos
    mid_y = y0 + (y1 - y0) * t_pos

    text_offset = 0.05
    text_x = mid_x + 0.05 + text_offset * perp_x_ax
    text_y = mid_y + 0.01 + text_offset * perp_y_ax

    ax.text(
        text_x,
        text_y,
        "Higher is better  |  越高越好  →",
        transform=ax.transAxes,
        color=theme["text_secondary"],
        alpha=0.10,
        fontsize=32,
        ha="center",
        va="center",
        rotation=angle_deg,
        zorder=0.4,
        weight="normal",
    )


def output_path(section, metric):
    return os.path.join(OUT_DIR, f"{safe_slug(section)}__{safe_slug(metric['title'])}.png")


def plot_graph(section, rows, metric, theme):
    metric_key = metric["key"]
    color = theme["accent"]

    fig, (ax, legax) = plt.subplots(
        1,
        2,
        figsize=(14.4, 8.2),
        dpi=200,
        gridspec_kw={"width_ratios": [9.0, 1.0]},
    )
    fig.patch.set_facecolor(theme["fig_bg"])
    ax.set_facecolor(theme["ax_bg"])
    legax.set_axis_off()

    # ------------------------------------------------------------------
    # Then draw data points on top (higher zorder)
    # ------------------------------------------------------------------
    # Plot only the encoders actually present in this section's rows.
    encoders = [e for e in ENCODER_STYLE if any(r.encoder == e for r in rows)]
    encoders += sorted({r.encoder for r in rows} - set(encoders))

    for encoder in encoders:
        subset = [r for r in rows if r.encoder == encoder]
        if not subset:
            continue
        style = encoder_style(encoder, theme)
        ax.scatter(
            [r.fps for r in subset],
            [r.scores[metric_key] for r in subset],
            s=style["size"],
            marker=style["marker"],
            c=color,
            edgecolors=style["edge"],
            linewidths=0.6,
            alpha=0.97,
            zorder=3,
        )

    ax.set_xlim(*FPS_X_LIMITS)
    ax.set_ylim(*METRIC_Y_LIMITS[metric_key])

    if metric_key == "xpsnr":
        # Data stays in dB; the axis is scaled so 42 dB sits at ~91%.
        ax.set_yscale("xpsnr")
        ax.set_yticks([30, 32, 34, 36, 38, 40, 42, 44, 46, 48])
        ax.yaxis.set_major_formatter(
            FuncFormatter(lambda v, pos: f"{v:g} dB")
        )

    labels = rank_labels(rows, metric_key)
    annotate_points(ax, rows, metric_key, labels, theme)

    add_diagonal_direction_indicator(ax, theme)

    ax.set_xlabel("Speed (fps)", fontsize=13, color=theme["text_primary"])
    ax.set_ylabel(f"{metric['title']} ({metric['score_label']})", fontsize=13, color=theme["text_primary"])
    ax.set_title(f"{section} · {metric['title']}", fontsize=19, pad=16, color=theme["text_primary"], weight="medium")
    fig.text(0.012, 0.012, f"Score axis: {metric['title']}", fontsize=9.5, color=theme["text_secondary"])

    ax.grid(True, color=theme["grid"], linewidth=0.8, alpha=0.9)

    ax.set_axisbelow(True)
    ax.tick_params(colors=theme["text_secondary"], labelsize=10.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(theme["spine"])
    ax.spines["bottom"].set_color(theme["spine"])

    encoder_handles = [
        Line2D(
            [0],
            [0],
            marker=encoder_style(encoder, theme)["marker"],
            color="none",
            markerfacecolor=color,
            markeredgecolor=theme["marker_edge"],
            markeredgewidth=0.1,
            markersize=encoder_style(encoder, theme)["size"] ** 0.5 * 0.75,
            label=encoder,
        )
        for encoder in encoders
    ]

    legend = legax.legend(
        handles=encoder_handles,
        title="Encoder",
        loc="upper left",
        frameon=True,
        facecolor=theme["annotation_bg"],
        edgecolor=theme["annotation_edge"],
        framealpha=0.9,
        fontsize=10,
        title_fontsize=11,
        labelcolor=theme["text_primary"],
        borderpad=0.8,
        labelspacing=0.8,
    )
    legend.get_title().set_color(theme["text_primary"])

    fig.subplots_adjust(left=0.055, right=0.985, top=0.915, bottom=0.075, wspace=0.015)

    # ------------------------------------------------------------------
    # Draw background direction indicator
    # ------------------------------------------------------------------
    add_higher_is_better_indicator(ax, theme)

    out = output_path(section, metric)
    fig.savefig(out, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out


def plot_graphs(records):
    sections = section_order(records)
    sec_themes = {sec: theme_for_index(i) for i, sec in enumerate(sections)}
    outputs = []

    os.makedirs(OUT_DIR, exist_ok=True)

    for sec in sections:
        sec_rows = [r for r in records if r.section == sec]
        theme = sec_themes[sec]
        for metric in METRICS:
            outputs.append(plot_graph(sec, sec_rows, metric, theme))

    print(f"已保存 {len(outputs)} 张图到：{OUT_DIR}")


def main():
    records = load_records()
    if not records:
        raise RuntimeError("No benchmark rows found")
    plot_graphs(records)


if __name__ == "__main__":
    main()
