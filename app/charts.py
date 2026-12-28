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
import math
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

# Room for the axis labels and tick text. The y-axis title sits above the
# plot, not rotated beside it, so a chart in a narrow card keeps its width.
PAD_TOP = 34
PAD_RIGHT = 20
PAD_BOTTOM = 46
PAD_LEFT = 56
FONT_SIZE = 13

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


def _nice_ticks(values: Sequence[float], count: int = 4) -> list[float]:
    """Round tick values (steps of 1, 2, 2.5 or 5 times a power of ten) that
    contain all values. A reader can read a round tick quickly."""
    low, high = min(values), max(values)
    if low == high:
        low, high = (low - 1, high + 1) if low else (0.0, 1.0)
    raw = (high - low) / count
    magnitude = 10 ** math.floor(math.log10(raw))
    step = next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)
    first = math.floor(low / step) * step
    last = math.ceil(high / step) * step
    ticks = []
    value = first
    while value <= last + step / 1000:
        ticks.append(round(value, 10))
        value += step
    return ticks


def tick_format(ticks: Sequence[float]) -> Formatter:
    """Compact labels on an axis that reaches 10,000 (625K), full otherwise."""
    largest = max(abs(t) for t in ticks)
    step = ticks[1] - ticks[0] if len(ticks) > 1 else 1
    if largest >= 10_000:
        decimals = 0 if step >= 1000 else 1
        return lambda v: f"{v / 1000:,.{decimals}f}K"
    decimals = 0 if step >= 1 else (1 if step * 10 == int(step * 10) else 2)
    return lambda v: f"{v:,.{decimals}f}"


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
    unit: str = "",
) -> str:
    """Return an accessible SVG line chart as a string. Does not write a file.

    A value of None is a gap: a month with no published value. The line stops
    before the gap and starts again after it, so the chart does not draw a
    value that does not exist.

    Each marker carries data-label and data-value, which app/assets/charts.js
    reads for the hover and keyboard readout. The data table has the same
    values, so the chart needs no script.
    """
    if not series or all(value is None for _, value in series):
        raise ChartError(
            "line_chart needs at least one point. A section with no data shows "
            "a plain message instead of an empty chart."
        )

    fmt = value_format or default_format
    suffix = f" {unit}" if unit else ""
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
    ticks = _nice_ticks([value for _, value in known])
    low, high = ticks[0], ticks[-1]
    span = high - low
    tick_fmt = tick_format(ticks)

    def x_at(index: int) -> float:
        if len(series) == 1:
            return PAD_LEFT + plot_width / 2
        return PAD_LEFT + plot_width * index / (len(series) - 1)

    def y_at(value: float) -> float:
        return PAD_TOP + plot_height * (1 - (value - low) / span)

    # Gridlines: solid hairlines, one step off the surface, recessive.
    parts.append(f'<g stroke="{GRID}" stroke-width="1">')
    for tick in ticks:
        y = y_at(tick)
        parts.append(
            f'<line x1="{PAD_LEFT}" y1="{y:.1f}" '
            f'x2="{PAD_LEFT + plot_width}" y2="{y:.1f}"/>'
        )
    parts.append("</g>")

    parts.append(f'<g fill="{AXIS}" font-size="{FONT_SIZE}" text-anchor="end">')
    for tick in ticks:
        parts.append(
            f'<text x="{PAD_LEFT - 8}" y="{y_at(tick) + 4:.1f}">{_escape(tick_fmt(tick))}</text>'
        )
    parts.append("</g>")

    # The baseline only. A frame around the plot is ink that is not data.
    parts.append(
        f'<line x1="{PAD_LEFT}" y1="{PAD_TOP + plot_height}" '
        f'x2="{PAD_LEFT + plot_width}" y2="{PAD_TOP + plot_height}" '
        f'stroke="{AXIS}" stroke-width="1"/>'
    )

    # The crosshair of the hover readout. Hidden until charts.js shows it.
    parts.append(
        f'<line class="chart-crosshair" x1="{PAD_LEFT}" y1="{PAD_TOP}" '
        f'x2="{PAD_LEFT}" y2="{PAD_TOP + plot_height}" stroke="{AXIS}" '
        f'stroke-width="1" visibility="hidden"/>'
    )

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
            f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    # A marker for each observation, with a ring in the surface colour so it
    # stays clear where it crosses the line. The count of these is what the
    # WP-6 acceptance test asserts against the number of known values.
    parts.append(f'<g fill="{ACCENT}" stroke="{WHITE}" stroke-width="2">')
    for index, value in known:
        parts.append(
            f'<circle class="chart-point" cx="{x_at(index):.1f}" '
            f'cy="{y_at(value):.1f}" r="4" '
            f'data-label="{_escape(labels[index])}" '
            f'data-value="{_escape(fmt(value) + suffix)}"/>'
        )
    parts.append("</g>")

    # Label the latest value and the highest value only. The table and the
    # readout carry every value; a number on each point would not be read,
    # and a label under a low point would collide with the axis labels.
    highest = max(known, key=lambda point: point[1])[0]
    notable = {known[-1][0], highest}
    parts.append(f'<g fill="{INK}" font-size="{FONT_SIZE}" font-weight="600">')
    for index in sorted(notable):
        y = y_at(values[index])
        anchor = "end" if index == len(series) - 1 else "start" if index == 0 else "middle"
        parts.append(
            f'<text x="{x_at(index):.1f}" y="{y - 10:.1f}" '
            f'text-anchor="{anchor}">{_escape(fmt(values[index]))}</text>'
        )
    parts.append("</g>")

    # X tick labels, thinned so they never collide.
    step = max(1, (len(series) + 4) // 5)
    parts.append(f'<g fill="{AXIS}" font-size="{FONT_SIZE}" text-anchor="middle">')
    for index in range(0, len(series), step):
        anchor = ' text-anchor="start"' if index == 0 else ""
        parts.append(
            f'<text x="{x_at(index):.1f}" y="{PAD_TOP + plot_height + 20}"{anchor}>'
            f"{_escape(labels[index])}</text>"
        )
    parts.append("</g>")

    parts.extend(_axis_titles(x_label, y_label, width, height, PAD_TOP + plot_height))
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
    unit: str = "",
) -> str:
    """Return an accessible SVG bar chart as a string. Does not write a file.

    Bars run horizontally, and each category name sits above its bar. Names
    in this application are industry titles such as "Professional,
    scientific, and technical services", which do not fit beside a bar in a
    narrow card, and are unreadable rotated under a vertical bar.
    """
    if not categories:
        raise ChartError(
            "bar_chart needs at least one category. A section with no data "
            "shows a plain message instead of an empty chart."
        )

    fmt = value_format or default_format
    suffix = f" {unit}" if unit else ""
    ids = (
        f"chart-title-{_identifier(title, description)}",
        f"chart-desc-{_identifier(description, title)}",
    )

    # Height follows the number of bars, so nothing is squeezed.
    row = 42
    thickness = 16
    top = 8
    bottom = 30 if x_label else 8
    height = top + row * len(categories) + bottom
    parts = _header(title, description, width, height, ids)

    plot_left = 8
    value_width = 76
    plot_width = width - plot_left - value_width - PAD_RIGHT
    largest = max(value for _, value in categories) or 1

    parts.append(f'<g font-size="{FONT_SIZE}">')
    for index, (label, value) in enumerate(categories):
        y = top + index * row
        bar_y = y + 18
        bar_length = max(1.0, plot_width * (value / largest))

        parts.append(
            f'<text x="{plot_left}" y="{y + 13:.1f}" fill="{INK}">{_escape(label)}</text>'
        )
        # A 4px round at the data end. A second rect squares the end at the
        # baseline, where the bar grows from.
        parts.append(
            f'<rect class="chart-bar" x="{plot_left}" y="{bar_y:.1f}" '
            f'width="{bar_length:.1f}" height="{thickness}" rx="4" fill="{ACCENT}" '
            f'data-label="{_escape(label)}" data-value="{_escape(fmt(value) + suffix)}"/>'
        )
        parts.append(
            f'<rect x="{plot_left}" y="{bar_y:.1f}" width="{min(4.0, bar_length):.1f}" '
            f'height="{thickness}" fill="{ACCENT}"/>'
        )
        # Every bar prints its own value, so no meaning rests on length alone.
        parts.append(
            f'<text x="{plot_left + bar_length + 8:.1f}" y="{bar_y + 12.5:.1f}" '
            f'fill="{INK}" font-weight="600">{_escape(fmt(value))}</text>'
        )
    parts.append("</g>")

    baseline_y = top + row * len(categories)
    parts.append(
        f'<line x1="{plot_left}" y1="{top + 16}" x2="{plot_left}" '
        f'y2="{baseline_y - 6:.1f}" stroke="{AXIS}" stroke-width="1"/>'
    )
    if x_label:
        parts.append(
            f'<text x="{plot_left}" y="{height - 8}" fill="{AXIS}" '
            f'font-size="{FONT_SIZE}" font-weight="600">{_escape(x_label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _axis_titles(
    x_label: str, y_label: str, width: int, height: int, plot_bottom: float
) -> list[str]:
    """The axis titles. The y-axis title sits above the plot, horizontal."""
    parts = []
    if x_label:
        parts.append(
            f'<text x="{PAD_LEFT + (width - PAD_LEFT - PAD_RIGHT) / 2:.0f}" y="{height - 6}" '
            f'text-anchor="middle" fill="{AXIS}" font-size="{FONT_SIZE}" '
            f'font-weight="600">{_escape(x_label)}</text>'
        )
    if y_label:
        parts.append(
            f'<text x="0" y="14" fill="{AXIS}" font-size="{FONT_SIZE}" '
            f'font-weight="600">{_escape(y_label)}</text>'
        )
    return parts
