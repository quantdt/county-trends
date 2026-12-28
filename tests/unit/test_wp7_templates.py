"""WP-7 contract and unit tests.

Interface contract (frozen — Spec section 3.1):
    chart_with_table(svg, headers, rows, caption)
    base.html defines the blocks: title, main, data_vintage

The base template is rendered through a plain Jinja environment rather than a
Flask test client, because WP-8 has not registered the routes yet. url_for is
stubbed so the template's structure can be checked now instead of after
Stage 3.

No test makes a network call.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from jinja2 import ChoiceLoader, DictLoader, Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "app" / "templates"
STATIC = ROOT / "app" / "static"

# A child page, so the base template can be exercised the way WP-8 will use it.
CHILD = """
{% extends "base.html" %}
{% from "_macros.html" import chart_with_table, no_data, vintage %}
{% block title %}Fairfax County, Virginia — County Trends{% endblock %}
{% block main %}
  <h1>Fairfax County, Virginia</h1>
  <h2>Unemployment</h2>
  {{ chart_with_table(
       svg,
       ["Month", "Unemployment rate (percent of labor force)"],
       [["2026-05", "4.3"], ["2026-06", "3.6"]],
       "Unemployment rate by month, Fairfax County, Virginia") }}
  <h3>About this measure</h3>
  <p>Rate of the labor force without work.</p>
  <h2>Private sector industry employment and wages</h2>
  {{ no_data("No industry data is held for this county.") }}
{% endblock %}
{% block data_vintage %}
  {{ vintage("Bureau of Labor Statistics", None) }}
{% endblock %}
"""

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="t1 d1">'
    '<title id="t1">Unemployment rate</title><desc id="d1">It fell.</desc></svg>'
)


@pytest.fixture(scope="module")
def env() -> Environment:
    environment = Environment(
        loader=ChoiceLoader(
            [DictLoader({"child.html": CHILD}), FileSystemLoader(str(TEMPLATES))]
        ),
        autoescape=True,
    )
    # WP-8 registers the real endpoints. Only the call shape matters here.
    environment.globals["url_for"] = lambda endpoint, **values: (
        "/static/" + values["filename"] if endpoint == "static" else "/"
    )
    return environment


@pytest.fixture(scope="module")
def page(env) -> str:
    return env.get_template("child.html").render(svg=SVG)


# --- Acceptance criteria 1 and 2: headings ---------------------------------


def test_the_page_has_exactly_one_h1(page):
    assert len(re.findall(r"<h1[\s>]", page)) == 1


def test_the_heading_order_skips_no_level(page):
    levels = [int(m) for m in re.findall(r"<h([1-6])[\s>]", page)]

    assert levels, "no headings rendered"
    assert levels[0] == 1, "the first heading is not the h1"
    for previous, current in zip(levels, levels[1:]):
        assert current <= previous + 1, f"jumped from h{previous} to h{current}"


# --- Structure required by WP-7 --------------------------------------------


def test_the_html_element_declares_english(page):
    assert re.search(r'<html[^>]*\slang="en"', page)


def test_the_skip_link_is_the_first_focusable_element(page):
    body = page[page.index("<body"):]
    first = re.search(r"<(?:a|button|input|select|textarea)\b[^>]*>", body)

    assert first, "no focusable element found"
    assert 'href="#main-content"' in first.group(0), (
        f"the first focusable element is not the skip link: {first.group(0)}"
    )


def test_the_skip_link_target_exists(page):
    assert 'id="main-content"' in page


def test_there_is_exactly_one_main_landmark(page):
    assert len(re.findall(r"<main[\s>]", page)) == 1


def test_the_page_sets_its_own_title(page):
    title = re.search(r"<title>(.*?)</title>", page, re.DOTALL)

    assert title
    assert title.group(1).strip() == "Fairfax County, Virginia — County Trends"


def test_the_base_template_defines_the_contract_blocks():
    source = (TEMPLATES / "base.html").read_text(encoding="utf-8")

    for block in ("title", "main", "data_vintage"):
        assert re.search(rf"{{%-?\s*block\s+{block}\b", source), f"no {block} block"


# --- Acceptance criterion 4: works with JavaScript disabled ----------------


def test_no_inline_event_handlers_or_javascript_urls(page):
    assert not re.search(r'\son[a-z]+\s*=', page), "an inline event handler is present"
    assert "javascript:" not in page


def test_the_uswds_script_is_deferred(page):
    script = re.search(r"<script\b[^>]*>", page)

    assert script, "no script tag found"
    assert "defer" in script.group(0), "a blocking script delays first paint"


def test_the_content_is_in_the_html_not_injected_by_script(page):
    """Everything a reader needs is present before any script runs."""
    assert "Fairfax County, Virginia" in page
    assert "<table" in page
    assert "not a website of the United States government" in " ".join(page.split())


def test_the_banner_does_not_claim_to_be_an_official_government_site(page):
    """Section 2.2 excludes DAP because this is not a federal website.

    The USWDS banner text asserts exactly that claim, so it must not appear.
    """
    assert "An official website of the United States government" not in page
    assert "Quantitative Data Technologies" in page


# --- The chart_with_table macro --------------------------------------------


def test_the_macro_renders_the_svg_unescaped(page):
    assert '<svg xmlns="http://www.w3.org/2000/svg"' in page
    assert "&lt;svg" not in page, "the SVG was escaped and will not render"


def test_the_table_has_a_caption(page):
    assert (
        "<caption>Unemployment rate by month, Fairfax County, Virginia</caption>"
        in page
    )


def test_the_table_has_column_headers(page):
    assert page.count('<th scope="col">') == 2
    assert "Unemployment rate (percent of labor force)" in page


def test_the_table_has_row_headers(page):
    assert page.count('<th scope="row">') == 2
    assert '<th scope="row">2026-05</th>' in page


def test_the_table_holds_the_same_values_as_the_chart(page):
    for value in ("4.3", "3.6"):
        assert f"<td>{value}</td>" in page


def test_wide_content_scrolls_inside_its_own_container(page):
    """The page body must never scroll sideways on a narrow viewport."""
    assert page.count("overflow-x-auto") >= 2


def test_a_section_with_no_data_shows_a_message_not_an_empty_chart(page):
    assert "No industry data is held for this county." in page


def test_the_vintage_macro_handles_a_never_refreshed_source(page):
    assert "no update yet" in page


# --- Build output -----------------------------------------------------------


def test_the_uswds_css_was_built():
    css = STATIC / "css" / "styles.css"
    if not css.is_file():
        pytest.skip("run `npm install && npx gulp compile` to build app/static")

    assert css.stat().st_size > 100_000, "the compiled stylesheet looks truncated"
    assert ".usa-skipnav" in css.read_text(encoding="utf-8", errors="ignore")


@pytest.mark.parametrize(
    "folder", ["css", "fonts", "img", "js"], ids=["css", "fonts", "img", "js"]
)
def test_the_build_copied_each_asset_group(folder):
    path = STATIC / folder
    if not (STATIC / "css").is_dir():
        pytest.skip("run `npm install && npx gulp compile` to build app/static")

    assert path.is_dir(), f"app/static/{folder} is missing"
    assert any(path.rglob("*")), f"app/static/{folder} is empty"


def test_the_build_output_is_not_committed():
    """Spec section 4.2 marks app/static as build output."""
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")

    assert "app/static/" in gitignore
    assert "node_modules/" in gitignore


# --- The data table disclosure (native details, no JavaScript) -------------


def test_the_table_sits_inside_a_native_details_element(page):
    """Progressive disclosure without JavaScript.

    A script-driven toggle would leave the data unreachable when JavaScript is
    disabled, which Spec section 12.6 forbids. <details> needs no script.
    """
    assert "<details" in page
    assert "<summary>" in page

    details = page[page.index("<details") : page.index("</details>")]
    assert "<table" in details, "the table is not inside the disclosure"


def test_the_disclosure_is_closed_by_default_for_a_chart_table(page):
    opening = page[page.index("<details") : page.index("<summary>")]

    assert " open" not in opening, "the chart table should start collapsed"


def test_the_disclosure_can_be_opened_by_default(env):
    """A short table reads better inline, so the macro takes collapsed=false."""
    template = env.from_string(
        '{% from "_macros.html" import chart_with_table %}'
        '{{ chart_with_table("<svg></svg>", ["A"], [["1"]], "cap", collapsed=false) }}'
    )
    rendered = template.render()

    assert "<details" in rendered
    opening = rendered[rendered.index("<details") : rendered.index("<summary>")]
    assert " open" in opening


def test_the_summary_names_what_it_holds_not_an_action(page):
    """The label must read correctly whether open or closed.

    "Show data table" is wrong once the table is showing. The browser
    announces the expanded state, so the label does not need to carry it.
    """
    summary = page[page.index("<summary>") : page.index("</summary>")]

    assert "Data table" in summary
    assert "Show" not in summary and "Hide" not in summary


def test_the_summary_states_the_row_count(page):
    summary = page[page.index("<summary>") : page.index("</summary>")]

    assert "2 rows" in summary, "a reader should know the size before expanding"


def test_the_disclosure_needs_no_script(page):
    """No handler, no aria-expanded of our own: the browser owns the state."""
    details = page[page.index("<details") : page.index("</details>")]

    assert "onclick" not in details
    assert "aria-expanded" not in details, (
        "aria-expanded on <details> duplicates state the browser already exposes"
    )
