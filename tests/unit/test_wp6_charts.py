"""WP-6 contract and unit tests.

Interface under test (frozen — Spec section 7):
    app.charts.line_chart(series, title, description, x_label, y_label, width, height)
    app.charts.bar_chart(categories, title, description, x_label, y_label, width, height)

The contrast checks compute the WCAG relative luminance ratio rather than
trusting the token names, because "we used USWDS colours" is not evidence that
a pair passes 1.4.11.

No test makes a network call, and none touches a database.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from app.charts import (
    ACCENT,
    AXIS,
    GRID,
    INFORMATIVE_COLOURS,
    INK,
    WHITE,
    ChartError,
    bar_chart,
    default_format,
    describe_trend,
    line_chart,
)

SVG_NS = "{http://www.w3.org/2000/svg}"

SERIES = [
    ("2026-01", 3.1),
    ("2026-02", 3.4),
    ("2026-03", 3.0),
    ("2026-04", 3.8),
    ("2026-05", 4.2),
    ("2026-06", 3.6),
]

INDUSTRIES = [
    ("Professional, scientific, and technical services", 149739),
    ("Health care and social assistance", 76894),
    ("Retail trade", 50592),
    ("Accommodation and food services", 43483),
]

TITLE = "Unemployment rate, Fairfax County, Virginia"
DESC = "The rate rose from 3.1 percent in January to 3.6 percent in June."


def _svg(markup: str) -> ET.Element:
    """Parse the output. A chart that is not well-formed XML is not a chart."""
    return ET.fromstring(markup)


# --- WCAG contrast, computed not assumed -----------------------------------


def _channel(value: float) -> float:
    value /= 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def _luminance(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = _luminance(a), _luminance(b)
    lighter, darker = max(la, lb), min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


def test_the_contrast_helper_agrees_with_known_values():
    """Guard the guard: black on white is 21:1."""
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=0.01)
    assert contrast_ratio("#ffffff", "#ffffff") == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("colour", INFORMATIVE_COLOURS)
def test_every_informative_colour_meets_three_to_one(colour):
    """Spec section 8 and WCAG 1.4.11: 3:1 for graphics."""
    ratio = contrast_ratio(colour, WHITE)

    assert ratio >= 3.0, f"{colour} on white is only {ratio:.2f}:1"


def test_text_colours_meet_the_stricter_text_threshold():
    """Printed values are text, so 1.4.3 applies at 4.5:1, not 3:1."""
    assert contrast_ratio(INK, WHITE) >= 4.5
    assert contrast_ratio(AXIS, WHITE) >= 4.5


def test_gridlines_are_excluded_from_the_informative_set():
    """A gridline is decorative. Removing it loses no information.

    It would fail 3:1, so it must not be used to carry meaning.
    """
    assert GRID not in INFORMATIVE_COLOURS
    assert contrast_ratio(GRID, WHITE) < 3.0


# --- Acceptance criterion 4: readable in greyscale -------------------------


def test_only_one_data_colour_is_used_so_greyscale_loses_nothing():
    markup = line_chart(SERIES, TITLE, DESC, "Month", "Percent")
    bars = bar_chart(INDUSTRIES, "Top industries", "Four industries.", "Employment", "")

    for chart in (markup, bars):
        fills = set(re.findall(r'fill="(#[0-9a-fA-F]{6})"', chart))
        strokes = set(re.findall(r'stroke="(#[0-9a-fA-F]{6})"', chart))
        data_colours = (fills | strokes) - {WHITE, INK, AXIS, GRID}
        assert data_colours == {ACCENT}, (
            f"more than one data colour would carry meaning by hue: {data_colours}"
        )


# --- Section 8 structural rules --------------------------------------------


@pytest.mark.parametrize(
    "markup",
    [
        line_chart(SERIES, TITLE, DESC, "Month", "Percent"),
        bar_chart(INDUSTRIES, "Top industries", "Four industries.", "Employment", ""),
    ],
    ids=["line", "bar"],
)
def test_chart_meets_the_section_8_structure(markup):
    root = _svg(markup)

    assert root.tag == f"{SVG_NS}svg"
    assert root.get("role") == "img"

    children = list(root)
    assert children[0].tag == f"{SVG_NS}title", "title must be the first child"
    assert children[1].tag == f"{SVG_NS}desc", "desc must be the second child"

    labelled_by = (root.get("aria-labelledby") or "").split()
    assert labelled_by == [children[0].get("id"), children[1].get("id")]
    assert all(labelled_by), "aria-labelledby points at an element with no id"


@pytest.mark.parametrize(
    "markup",
    [
        line_chart(SERIES, TITLE, DESC, "Month", "Percent"),
        bar_chart(INDUSTRIES, "Top industries", "Four industries.", "Employment", ""),
    ],
    ids=["line", "bar"],
)
def test_nothing_animates(markup):
    for forbidden in ("<animate", "animateTransform", "@keyframes", "transition:"):
        assert forbidden not in markup, f"{forbidden} can trigger vestibular reactions"


def test_no_canvas_is_produced():
    markup = line_chart(SERIES, TITLE, DESC, "Month", "Percent")

    assert "<canvas" not in markup
    assert markup.lstrip().startswith("<svg")


def test_two_charts_on_one_page_do_not_share_element_ids():
    first = _svg(line_chart(SERIES, "First chart", "Description one.", "x", "y"))
    second = _svg(line_chart(SERIES, "Second chart", "Description two.", "x", "y"))

    ids = lambda root: {e.get("id") for e in root if e.get("id")}
    assert ids(first).isdisjoint(ids(second)), (
        "duplicate ids would make aria-labelledby resolve to the wrong text"
    )


# --- Acceptance criterion 1: title, description and point count ------------


def test_the_output_carries_the_title_and_description():
    root = _svg(line_chart(SERIES, TITLE, DESC, "Month", "Percent"))

    assert root.find(f"{SVG_NS}title").text == TITLE
    assert root.find(f"{SVG_NS}desc").text == DESC


def test_the_point_count_matches_the_series_length():
    markup = line_chart(SERIES, TITLE, DESC, "Month", "Percent")

    points = markup.count('class="chart-point"')
    assert points == len(SERIES)


def test_the_bar_count_matches_the_category_count():
    markup = bar_chart(INDUSTRIES, "Top industries", "Four.", "Employment", "")

    assert markup.count('class="chart-bar"') == len(INDUSTRIES)


def test_every_bar_prints_its_own_value():
    """Section 8: encode by position and by text label, never colour alone."""
    markup = bar_chart(INDUSTRIES, "Top industries", "Four.", "Employment", "")

    for _, value in INDUSTRIES:
        assert default_format(value) in markup


def test_the_line_chart_prints_its_first_last_lowest_and_highest():
    markup = line_chart(SERIES, TITLE, DESC, "Month", "Percent")
    values = [v for _, v in SERIES]

    for value in (values[0], values[-1], min(values), max(values)):
        assert default_format(value) in markup


# --- Escaping and edge cases -----------------------------------------------


def test_markup_in_a_title_is_escaped_not_injected():
    markup = line_chart(SERIES, "A & B <script>x</script>", DESC, "x", "y")

    assert "<script>" not in markup
    assert "&amp;" in markup
    assert _svg(markup).find(f"{SVG_NS}title").text == "A & B <script>x</script>"


def test_a_flat_series_still_draws():
    flat = [("Jan", 5.0), ("Feb", 5.0), ("Mar", 5.0)]

    markup = line_chart(flat, "Flat", "No change.", "Month", "Percent")

    assert markup.count('class="chart-point"') == 3


def test_a_single_point_still_draws():
    markup = line_chart([("Jan", 5.0)], "One", "One value.", "Month", "Percent")

    assert markup.count('class="chart-point"') == 1


def test_an_empty_series_is_refused_rather_than_drawn_empty():
    """WP-8 shows a plain message instead. An empty chart tells a reader nothing."""
    with pytest.raises(ChartError):
        line_chart([], TITLE, DESC, "Month", "Percent")
    with pytest.raises(ChartError):
        bar_chart([], "Empty", "None.", "x", "y")


def test_a_zero_valued_bar_is_still_visible():
    markup = bar_chart([("Nothing", 0.0), ("Something", 10.0)], "T", "D", "x", "y")

    widths = [float(w) for w in re.findall(r'class="chart-bar" x="\d+" y="[\d.]+" width="([\d.]+)"', markup)]
    assert len(widths) == 2
    assert all(w > 0 for w in widths), "a zero bar must still be perceivable"


# --- describe_trend --------------------------------------------------------


def test_describe_trend_states_the_direction_and_the_extremes():
    sentence = describe_trend(SERIES, unit="percent")

    assert "rose" in sentence
    assert "3.1 percent" in sentence and "3.6 percent" in sentence
    assert "highest" in sentence and "lowest" in sentence


def test_describe_trend_handles_a_fall_and_a_flat_series():
    assert "fell" in describe_trend([("a", 5.0), ("b", 1.0)])
    assert "unchanged" in describe_trend([("a", 5.0), ("b", 5.0)])


def test_describe_trend_handles_empty_and_single_values():
    assert describe_trend([]) == "No data is available."
    assert "One value" in describe_trend([("Jan", 4.0)])


# --- Acceptance criterion 2: the module stays pure -------------------------


def test_the_module_imports_nothing_from_flask_the_database_or_httpx():
    source = Path(__file__).resolve().parents[2] / "app" / "charts.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))

    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])

    for forbidden in ("flask", "httpx", "sqlalchemy", "psycopg"):
        assert forbidden not in imported, f"charts.py imports {forbidden}"
    assert "app" not in imported, "charts.py reaches into the application layer"


def test_the_functions_are_pure():
    """The same input gives the same output, every time."""
    first = line_chart(SERIES, TITLE, DESC, "Month", "Percent")
    second = line_chart(SERIES, TITLE, DESC, "Month", "Percent")

    assert first == second
