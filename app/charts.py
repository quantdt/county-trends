"""Accessible SVG chart module.

WP-6 (Frontend engineer). Depends on WP-1.

Interface contract (frozen — Spec section 3.1):
    line_chart(series, title, description, x_label, y_label, width, height) -> str
    bar_chart(categories, title, description, x_label, y_label, width, height) -> str

Both functions are pure. They read no database and make no network call. This
module imports nothing from Flask, from the query layer, or from httpx
(WP-6 acceptance criteria), and only the standard library besides.

Chart accessibility rules (Spec section 8), and how each is met:

  Render SVG, never canvas          A canvas gives a screen reader nothing.
  role="img" on the root            Assistive technology treats it as one image.
  <title> then <desc> first         They give the accessible name and description.
  aria-labelledby references both   So the name and description are announced.
  Describe the trend in words       The caller supplies it; describe_trend() helps.
  Never encode by colour alone      One data colour only. Meaning is carried by
                                    position and by printed text.
  Contrast at least 3:1             Verified numerically in the WP-6 tests.
  Do not animate on load            Nothing here animates.

A data table accompanies every chart. That is WP-7's chart_with_table macro,
and it is what carries the exact value of every point.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence

# --- USWDS 3.x design tokens ----------------------------------------------
# Contrast against WHITE is asserted in the tests, not assumed here.
INK = "#1b1b1b"          # ink                 text
ACCENT = "#005ea2"       # blue-60v            the single data colour
AXIS = "#565c65"         # gray-cool-60        axis lines and tick labels
GRID = "#dfe6eb"         # gray-cool-20        gridlines, decorative only
WHITE = "#ffffff"

# Colours that carry information. Every one is checked for a 3:1 contrast
# ratio against WHITE. GRID is deliberately absent: a gridline is a visual
# convenience, and removing it loses no information, so WCAG 1.4.11 does not
# apply to it.
INFORMATIVE_COLOURS = (INK, ACCENT, AXIS)

DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 400

# Room for the axis labels and tick text.
PAD_TOP = 16
PAD_RIGHT = 24
PAD_BOTTOM = 56
PAD_LEFT = 72

Series = Sequence[tuple[str, float]]
Formatter = Callable[[float], str]


class ChartError(ValueError):
    """Raised when a chart cannot be drawn from the data given."""


def _escape(text: object) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _identifier(*parts: str) -> str:
    """A stable, unique id suffix.

    Two charts on one page must not share an element id, or aria-labelledby
    resolves to the wrong text. Deriving the suffix from the content keeps the
    functions pure while keeping the ids distinct.
    """
    digest = hashlib.sha1("␟".join(parts).encode("utf-8")).hexdigest()
    return digest[:10]


def default_format(value: float) -> str:
    """Thousands separated, and no trailing .0 on a whole number."""
    if value == int(value):
        return f"{int(value):,}"
    return f"{value:,.1f}"


def describe_trend(series: Series, *, unit: str = "", fmt: Formatter | None = None) -> str:
    """Return a sentence stating the trend, for the <desc> element.

    Specification section 8: a reader who cannot see the chart needs the
    finding, not the shape. Offered as a helper; the caller may pass its own
    description instead.
    """
    fmt = fmt or default_format
    gaps = [label for label, value in series if value is None]
    series = [(label, value) for label, value in series if value is not None]
    if not series:
        return "No data is available."

    suffix = f" {unit}" if unit else ""
    first_label, first_value = series[0]
    last_label, last_value = series[-1]

    if len(series) == 1:
        return f"One value: {fmt(first_value)}{suffix} at {first_label}."

    if last_value > first_value:
        direction = "rose"
    elif last_value < first_value:
        direction = "fell"
    else:
        direction = "was unchanged"

    lowest = min(series, key=lambda point: point[1])
    highest = max(series, key=lambda point: point[1])

    sentence = (
        f"From {first_label} to {last_label}, the value {direction} "
        f"from {fmt(first_value)}{suffix} to {fmt(last_value)}{suffix}."
    )
    if highest[1] != lowest[1]:
        sentence += (
            f" The highest value was {fmt(highest[1])}{suffix} at {highest[0]},"
            f" and the lowest value was {fmt(lowest[1])}{suffix} at {lowest[0]}."
        )
    if gaps:
        sentence += f" There is no value for {', '.join(gaps)}."
    return sentence


def _header(
    title: str, description: str, width: int, height: int, ids: tuple[str, str]
) -> list[str]:
    title_id, desc_id = ids
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" '
        f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'aria-labelledby="{title_id} {desc_id}">',
        # Title first, description second. Order matters to assistive technology.
        f'<title id="{title_id}">{_escape(title)}</title>',
        f'<desc id="{desc_id}">{_escape(description)}</desc>',
        f'<rect width="{width}" height="{height}" fill="{WHITE}"/>',
    ]


def _nice_bounds(values: Sequence[float]) -> tuple[float, float]:
    """A baseline and a top that make the plot readable."""
    low, high = min(values), max(values)
    if low == high:
        # A flat series still needs a band to draw in.
        return (low - 1, high + 1) if low else (0.0, 1.0)
    padding = (high - low) * 0.1
    return low - padding, high + padding


def line_chart(
    series: Series,
    title: str,
    description: str,
    x_label: str,
    y_label: str,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    *,
    value_format: Formatter | None = None,
) -> str:
    """Return an accessible SVG line chart as a string. Does not write a file.

    A value of None is a gap: a month with no published value. The line stops
    before the gap and starts again after it, so the chart does not draw a
    value that does not exist.
    """
    if not series or all(value is None for _, value in series):
        raise ChartError(
            "line_chart needs at least one point. A section with no data shows "
            "a plain message instead of an empty chart."
        )

    fmt = value_format or default_format
    ids = (
        f"chart-title-{_identifier(title, description)}",
        f"chart-desc-{_identifier(description, title)}",
    )
    parts = _header(title, description, width, height, ids)

    plot_width = width - PAD_LEFT - PAD_RIGHT
    plot_height = height - PAD_TOP - PAD_BOTTOM
    labels = [label for label, _ in series]
    values = [value for _, value in series]
    known = [(index, value) for index, value in enumerate(values) if value is not None]
    low, high = _nice_bounds([value for _, value in known])
    span = high - low

    def x_at(index: int) -> float:
        if len(series) == 1:
            return PAD_LEFT + plot_width / 2
        return PAD_LEFT + plot_width * index / (len(series) - 1)

    def y_at(value: float) -> float:
        return PAD_TOP + plot_height * (1 - (value - low) / span)

    # Gridlines and y-axis ticks.
    parts.append(f'<g stroke="{GRID}" stroke-width="1">')
    ticks = [low + span * n / 4 for n in range(5)]
    for tick in ticks:
        y = y_at(tick)
        parts.append(
            f'<line x1="{PAD_LEFT}" y1="{y:.1f}" '
            f'x2="{PAD_LEFT + plot_width}" y2="{y:.1f}"/>'
        )
    parts.append("</g>")

    parts.append(f'<g fill="{AXIS}" font-size="12" text-anchor="end">')
    for tick in ticks:
        parts.append(
            f'<text x="{PAD_LEFT - 8}" y="{y_at(tick) + 4:.1f}">{_escape(fmt(tick))}</text>'
        )
    parts.append("</g>")

    # Axis lines.
    parts.append(f'<g stroke="{AXIS}" stroke-width="1.5">')
    parts.append(
        f'<line x1="{PAD_LEFT}" y1="{PAD_TOP}" '
        f'x2="{PAD_LEFT}" y2="{PAD_TOP + plot_height}"/>'
    )
    parts.append(
        f'<line x1="{PAD_LEFT}" y1="{PAD_TOP + plot_height}" '
        f'x2="{PAD_LEFT + plot_width}" y2="{PAD_TOP + plot_height}"/>'
    )
    parts.append("</g>")

    # The series itself: one colour, so nothing is carried by hue. A gap
    # (None) ends one segment, and the next value starts a new one.
    segments: list[list[int]] = [[]]
    for index, value in enumerate(values):
        if value is None:
            if segments[-1]:
                segments.append([])
        else:
            segments[-1].append(index)
    for segment in segments:
        if len(segment) < 2:
            continue
        points = " ".join(f"{x_at(i):.1f},{y_at(values[i]):.1f}" for i in segment)
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{ACCENT}" '
            f'stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    # A marker per observation. The count of these is what the WP-6 acceptance
    # test asserts against the number of known values.
    parts.append(f'<g fill="{ACCENT}">')
    for index, value in known:
        parts.append(
            f'<circle class="chart-point" cx="{x_at(index):.1f}" '
            f'cy="{y_at(value):.1f}" r="3.5"/>'
        )
    parts.append("</g>")

    # Print the informative values. The accompanying data table carries every
    # value; labelling all of them here would overlap and become unreadable.
    lowest = min(known, key=lambda point: point[1])[0]
    highest = max(known, key=lambda point: point[1])[0]
    notable = {known[0][0], known[-1][0], lowest, highest}
    parts.append(f'<g fill="{INK}" font-size="12" font-weight="600" text-anchor="middle">')
    for index in sorted(notable):
        y = y_at(values[index])
        anchor = "start" if index == 0 else "end" if index == len(series) - 1 else "middle"
        parts.append(
            f'<text x="{x_at(index):.1f}" y="{y - 10:.1f}" text-anchor="{anchor}">'
            f"{_escape(fmt(values[index]))}</text>"
        )
    parts.append("</g>")

    # X tick labels, thinned so they never collide.
    step = max(1, len(series) // 6)
    parts.append(f'<g fill="{AXIS}" font-size="12" text-anchor="middle">')
    for index in range(0, len(series), step):
        parts.append(
            f'<text x="{x_at(index):.1f}" y="{PAD_TOP + plot_height + 20}">'
            f"{_escape(labels[index])}</text>"
        )
    parts.append("</g>")

    parts.extend(_axis_titles(x_label, y_label, width, height, plot_height))
    parts.append("</svg>")
    return "".join(parts)


def bar_chart(
    categories: Series,
    title: str,
    description: str,
    x_label: str,
    y_label: str,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    *,
    value_format: Formatter | None = None,
) -> str:
    """Return an accessible SVG bar chart as a string. Does not write a file.

    Bars run horizontally. Category names in this application are industry
    titles such as "Professional, scientific, and technical services", which
    are unreadable rotated under a vertical bar.
    """
    if not categories:
        raise ChartError(
            "bar_chart needs at least one category. A section with no data "
            "shows a plain message instead of an empty chart."
        )

    fmt = value_format or default_format
    ids = (
        f"chart-title-{_identifier(title, description)}",
        f"chart-desc-{_identifier(description, title)}",
    )

    # Height follows the number of bars, so nothing is squeezed.
    row = 34
    height = max(height, PAD_TOP + PAD_BOTTOM + row * len(categories))
    parts = _header(title, description, width, height, ids)

    label_width = 210
    value_width = 78
    plot_left = label_width + 12
    plot_width = width - plot_left - value_width - PAD_RIGHT
    largest = max(value for _, value in categories) or 1

    parts.append('<g font-size="12">')
    for index, (label, value) in enumerate(categories):
        y = PAD_TOP + index * row
        bar_length = max(1.0, plot_width * (value / largest))

        parts.append(
            f'<text x="{label_width}" y="{y + row / 2 + 4:.1f}" '
            f'text-anchor="end" fill="{INK}">{_escape(label)}</text>'
        )
        parts.append(
            f'<rect class="chart-bar" x="{plot_left}" y="{y + 6:.1f}" '
            f'width="{bar_length:.1f}" height="{row - 14}" fill="{ACCENT}"/>'
        )
        # Every bar prints its own value, so no meaning rests on length alone.
        parts.append(
            f'<text x="{plot_left + bar_length + 8:.1f}" y="{y + row / 2 + 4:.1f}" '
            f'fill="{INK}" font-weight="600">{_escape(fmt(value))}</text>'
        )
    parts.append("</g>")

    baseline_y = PAD_TOP + row * len(categories)
    parts.append(
        f'<line x1="{plot_left}" y1="{PAD_TOP}" x2="{plot_left}" '
        f'y2="{baseline_y:.1f}" stroke="{AXIS}" stroke-width="1.5"/>'
    )
    parts.extend(_axis_titles(x_label, y_label, width, height, baseline_y))
    parts.append("</svg>")
    return "".join(parts)


def _axis_titles(
    x_label: str, y_label: str, width: int, height: int, plot_bottom: float
) -> list[str]:
    parts = []
    if x_label:
        parts.append(
            f'<text x="{width / 2:.0f}" y="{height - 10}" text-anchor="middle" '
            f'fill="{AXIS}" font-size="12" font-weight="600">{_escape(x_label)}</text>'
        )
    if y_label:
        centre = PAD_TOP + (plot_bottom - PAD_TOP) / 2
        parts.append(
            f'<text x="14" y="{centre:.0f}" text-anchor="middle" fill="{AXIS}" '
            f'font-size="12" font-weight="600" '
            f'transform="rotate(-90 14 {centre:.0f})">{_escape(y_label)}</text>'
        )
    return parts
