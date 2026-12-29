"""Static site tests: the freezer, the month gap and the refresh command.

Added on 28 December 2026, when the demo moved from a Flask server to static
pages on GitHub Pages (spec amendments C.18 to C.27). No test makes a network
call.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, time, timedelta

import httpx
import pytest
import sqlalchemy as sa

import app.db as db
from app.charts import describe_trend, line_chart
from app.db import acs_measure, county, laus_observation, metadata, qcew_industry, refresh_log

FAIRFAX = "51059"
VINTAGE = date.today() - timedelta(days=1)
FAKE_ENV = {
    "QDT_BLS_API_KEY": "0" * 32,
    "QDT_CENSUS_API_KEY": "0" * 40,
    "POSTGRES_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/unused",
    "FLASK_ENV": "production",
    "CACHE_MAX_AGE_HOURS": "1080",
    "QDT_INGEST_STATES": "51",
}


def _make_engine(monkeypatch):
    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(sa.insert(county), [
            {"fips": FAIRFAX, "name": "Fairfax County", "state_fips": "51", "state_name": "Virginia"},
            {"fips": "11001", "name": "District of Columbia", "state_fips": "11",
             "state_name": "District of Columbia"},
        ])
        # September and November 2025, but no October: the gap of the lapse in
        # appropriations.
        conn.execute(sa.insert(laus_observation), [
            {"fips": FAIRFAX, "period_year": 2025, "period_month": month, "measure_code": measure,
             "value": value, "vintage_date": VINTAGE}
            for month in (8, 9, 11, 12)
            for measure, value in (("03", 3.3), ("06", 640000))
        ])
        conn.execute(sa.insert(qcew_industry), [
            {"fips": FAIRFAX, "year": 2026, "quarter": 2, "naics_code": "54",
             "industry_title": "Professional, scientific, and technical services",
             "establishments": 9000, "avg_employment": 147450, "avg_weekly_wage": 3391,
             "vintage_date": VINTAGE},
        ])
        conn.execute(sa.insert(acs_measure), [
            {"fips": FAIRFAX, "year": 2024, "variable_id": "B01003_001E", "label": "Total population",
             "value": 1147837, "margin_of_error": None, "vintage_date": VINTAGE},
        ])
        conn.execute(sa.insert(refresh_log), [
            {"source": source, "started_at": datetime.combine(VINTAGE, time(9)),
             "finished_at": datetime.combine(VINTAGE, time(9, 5)), "status": "success",
             "rows_written": 1, "message": None}
            for source in ("laus", "qcew", "acs")
        ])
    monkeypatch.setattr(db, "_engine", engine)
    return engine


@pytest.fixture
def engine(monkeypatch):
    engine = _make_engine(monkeypatch)
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """Freeze one time for the module: a freeze takes some seconds."""
    from tools.freeze import build

    destination = tmp_path_factory.mktemp("static") / "_site"
    with pytest.MonkeyPatch.context() as monkeypatch:
        engine = _make_engine(monkeypatch)
        build(destination, "https://example.test/county-trends/")
        engine.dispose()
    return destination


# --- The freezer ----------------------------------------------------------


def test_the_freezer_writes_each_page(site):
    for path in ("index.html", f"county/{FAIRFAX}/index.html", "404.html", "health.json", ".nojekyll"):
        assert (site / path).is_file(), path


def test_only_counties_with_data_get_a_page(site):
    assert not (site / "county" / "11001").exists()


def test_no_file_lacks_a_type(site):
    """GitHub Pages sends a file with no extension as a download, not a page."""
    for path in site.rglob("*"):
        if path.is_file() and path.name != ".nojekyll":
            assert path.suffix, f"{path.relative_to(site)} has no file extension"


def test_every_link_starts_with_the_base_path(site):
    for name in ("index.html", f"county/{FAIRFAX}/index.html", "404.html"):
        page = (site / name).read_text(encoding="utf-8")
        for link in re.findall(r'(?:href|src)="(/[^"]*)"', page):
            assert link.startswith("/county-trends/"), f"{name}: {link}"


def test_each_page_carries_the_security_policy(site):
    page = (site / "index.html").read_text(encoding="utf-8")
    match = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)
    assert match, "no policy meta element"
    policy = html.unescape(match.group(1))
    assert "default-src 'self'" in policy and "script-src 'self'" in policy
    # Browsers ignore frame-ancestors in a meta element.
    assert "frame-ancestors" not in policy


def test_health_json_lists_each_source(site):
    body = json.loads((site / "health.json").read_text(encoding="utf-8"))
    assert set(body["sources"]) == {"laus", "qcew", "acs"}
    assert all(not source["stale"] for source in body["sources"].values())


def test_the_selector_works_without_a_server(site):
    page = (site / "index.html").read_text(encoding="utf-8")
    assert 'data-profile-base="/county-trends/county/"' in page
    assert "/county-trends/assets/selector.js" in page
    assert (site / "assets" / "selector.js").is_file()
    # Without JavaScript, the list of all counties gives the same links.
    assert f'href="/county-trends/county/{FAIRFAX}/"' in page


def test_fairfax_is_the_default_county(site):
    page = (site / "index.html").read_text(encoding="utf-8")
    assert re.search(rf'<option value="{FAIRFAX}"\s+selected>', page)


def test_the_site_is_not_presented_as_a_government_site(site):
    page = " ".join((site / "index.html").read_text(encoding="utf-8").split())
    assert "usa-banner" not in page
    assert "An official website of the United States government" not in page
    assert "Not affiliated with or endorsed by" in page
    assert "This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau." in page
    assert "BLS.gov cannot vouch for the data" in page


# --- The October 2025 gap ---------------------------------------------------


def test_the_profile_shows_the_october_2025_gap(site):
    page = " ".join((site / "county" / FAIRFAX / "index.html").read_text(encoding="utf-8").split())
    assert "2025-10</th> <td>Not available" in page
    assert "There is no value for October 2025." in page
    assert "There is no value for 2025-10." in page


def test_the_line_stops_at_a_gap():
    series = [("2025-08", 3.0), ("2025-09", 3.3), ("2025-10", None), ("2025-11", 3.8), ("2025-12", 3.6)]
    svg = line_chart(series, "Unemployment rate", describe_trend(series, unit="percent"), "Month", "Rate")
    assert svg.count("<polyline") == 2
    assert svg.count('class="chart-point"') == 4


def test_the_description_names_the_gap_and_ignores_it_in_the_range():
    series = [("2025-09", 3.3), ("2025-10", None), ("2025-11", 3.8)]
    text = describe_trend(series, unit="percent")
    assert "There is no value for 2025-10." in text
    assert "rose from 3.3 percent to 3.8 percent" in text


# --- The refresh command ----------------------------------------------------


def test_quarters_go_back_across_a_year():
    from ingest.refresh import _quarters_back

    assert list(_quarters_back(date(2026, 2, 1), 3)) == [(2026, 1), (2025, 4), (2025, 3)]


def test_the_newest_qcew_quarter_is_the_first_file_that_exists():
    from ingest.refresh import newest_qcew_quarter

    def handler(request: httpx.Request) -> httpx.Response:
        if "/2026/2/" in request.url.path:
            return httpx.Response(200, text="area_fips,own_code\n")
        return httpx.Response(404, text="")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert newest_qcew_quarter(client, FAIRFAX, date(2026, 12, 28)) == (2026, 2)


def test_one_failed_source_does_not_stop_the_others(engine, monkeypatch):
    from ingest import refresh

    calls = []
    monkeypatch.setattr(refresh.seed_counties, "seed", lambda engine=None: 0)

    def fail(*args, **kwargs):
        raise RuntimeError("BLS is down")

    monkeypatch.setattr(refresh.laus, "run", fail)
    monkeypatch.setattr(refresh, "newest_qcew_quarter", lambda client, fips, today: (2026, 2))
    monkeypatch.setattr(refresh.qcew, "run", lambda *a, **k: calls.append("qcew") or 5)
    monkeypatch.setattr(refresh, "newest_acs_year", lambda *a, **k: 2024)
    monkeypatch.setattr(refresh.acs, "run", lambda *a, **k: calls.append("acs") or 3)

    outcomes = refresh.refresh(["laus", "qcew", "acs"], today=date(2026, 12, 28), engine=engine)

    assert outcomes["laus"].startswith("RuntimeError")
    assert outcomes["qcew"] == "ok" and outcomes["acs"] == "ok"
    assert calls == ["qcew", "acs"]


def test_the_refresh_keeps_the_http_logs_quiet(engine, monkeypatch):
    """httpx logs each URL at INFO, and the Census key travels in the URL."""
    import logging

    from ingest import refresh

    monkeypatch.setattr(refresh, "refresh", lambda sources: {"counties": "ok"})
    assert refresh.main(["--sources", "laus"]) == 0
    assert logging.getLogger("httpx").level >= logging.WARNING


# --- SSL in production ---------------------------------------------------------


def test_an_sslmode_in_the_url_has_priority(monkeypatch):
    """The workflow database has no SSL, and its URL says so (data refresh of
    28 December 2026: production mode forced sslmode=require and the export
    could not connect)."""
    from app import db as db_module

    seen = {}

    def fake_create_engine(url, connect_args=None, **kwargs):
        seen["url"], seen["connect_args"] = url, connect_args
        return "engine"

    monkeypatch.setattr(db_module.sa, "create_engine", fake_create_engine)

    db_module.build_engine("postgresql+psycopg://u:p@localhost/x?sslmode=disable", require_ssl=True)
    assert seen["connect_args"] == {}

    db_module.build_engine("postgresql+psycopg://u:p@db.example.test/x", require_ssl=True)
    assert seen["connect_args"] == {"sslmode": "require"}

    db_module.build_engine("postgresql+psycopg://u:p@localhost/x", require_ssl=False)
    assert seen["connect_args"] == {}


# --- Dashboard (28 December 2026) ---------------------------------------------


def _rows(values: dict[tuple[int, int], float]) -> list[dict]:
    return [{"year": y, "month": m, "value": v} for (y, m), v in sorted(values.items())]


def test_a_change_compares_with_12_months_before():
    from app.routes import _delta, _latest_change

    change = _latest_change(_rows({(2025, 10): 3.0, (2026, 9): 3.1, (2026, 10): 3.4}))
    delta = _delta(change, up_is_good=False, percent=False)
    assert delta["text"] == "Up 0.4 percentage points since October 2025"
    assert delta["tone"] == "bad" and delta["direction"] == "up"


def test_a_change_skips_a_month_with_no_value_and_names_the_month_it_uses():
    from app.routes import _delta, _latest_change

    # October 2025 has no value (the lapse in appropriations).
    change = _latest_change(_rows({(2025, 9): 640000, (2026, 10): 627200}))
    delta = _delta(change, up_is_good=True, percent=True)
    assert delta["text"] == "Down 2.0 percent since September 2025"
    assert delta["tone"] == "bad"


def test_no_earlier_value_gives_no_change():
    from app.routes import _delta, _latest_change

    assert _delta(_latest_change(_rows({(2026, 10): 3.4})), up_is_good=False, percent=False) is None


def test_the_profile_shows_the_key_figures(site):
    page = " ".join((site / "county" / FAIRFAX / "index.html").read_text(encoding="utf-8").split())
    for label in ("Unemployment rate", "Labor force", "Population", "Largest private industry"):
        assert f"</svg> {label} </p>" in page, label
    assert "1,147,837" in page and "147,450 jobs" in page


def test_the_axis_uses_round_compact_ticks():
    from app.charts import _nice_ticks, tick_format

    ticks = _nice_ticks([624403, 652481])
    assert ticks == [620000, 630000, 640000, 650000, 660000]
    assert tick_format(ticks)(640000) == "640K"
    assert _nice_ticks([2.7, 3.9]) == [2.5, 3.0, 3.5, 4.0]


def test_the_ranking_uses_the_month_that_most_counties_have(monkeypatch):
    from app import routes

    data = {
        "11001": {(2026, 11): 4.7, (2026, 10): 4.6},
        "51059": {(2026, 10): 3.4},
        "51013": {(2026, 10): 2.9},
    }
    monkeypatch.setattr(routes, "get_laus_series", lambda fips, code, months: _rows(data[fips]))
    counties = [{"fips": f, "name": n, "state_name": "Virginia"} for f, n in
                (("11001", "District of Columbia"), ("51059", "Fairfax County"), ("51013", "Arlington County"))]
    result = routes._rankings(counties, size=2)
    assert result["period"] == "October 2026" and result["count"] == 3
    assert [item["name"] for item in result["highest"]] == ["District of Columbia", "Fairfax County"]
    assert [item["value"] for item in result["lowest"]] == ["2.9%", "3.4%"]


def test_each_marker_carries_the_readout_values():
    series = [("2026-09", 3.3), ("2026-10", 3.4)]
    svg = line_chart(series, "Rate", describe_trend(series, unit="percent"), "Month", "Rate", unit="percent")
    assert 'data-label="2026-10" data-value="3.4 percent"' in svg
    assert 'class="chart-crosshair"' in svg and 'visibility="hidden"' in svg


def test_each_page_with_the_selector_loads_its_script(site):
    """A profile page has the county switcher too. Without selector.js, its
    button sent the reader back to the selector page (bug of 28 December 2026)."""
    for name in ("index.html", f"county/{FAIRFAX}/index.html"):
        page = (site / name).read_text(encoding="utf-8")
        assert 'id="county-form"' in page, name
        assert 'data-profile-base="/county-trends/county/"' in page, name
        assert "/county-trends/assets/selector.js" in page, name


def test_no_page_links_to_the_source_code(site):
    """The live demo shows no link to the source repository (NG, 28 December
    2026). The repository can become private."""
    for path in site.rglob("*.html"):
        page = path.read_text(encoding="utf-8")
        assert "github.com" not in page, path.relative_to(site)
        assert "Source code" not in page, path.relative_to(site)
