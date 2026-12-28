"""Routes, county selector, and page assembly.

WP-8 (Application engineer). Depends on WP-2, WP-6, WP-7.

Interface contract (frozen — Spec section 3.1, amended for the static site):
    GET /               -> county selector page
    GET /county/<fips>/ -> profile page; HTTP 404 when the FIPS code is unknown
    GET /health         -> HTTP 200, JSON with the last refresh date per source
    GET /health.json    -> the same JSON, under a name a static host can serve
    GET /404.html       -> the not-found page, so that it can be frozen

The static site (tools/freeze.py) writes each page to a file. GitHub Pages
serves county/<fips>/index.html for /county/<fips>/, which is why the profile
address ends in a slash. Flask redirects the old address without the slash.

No route calls a federal API (WP-8 acceptance criteria). Every number on a
page comes from the database, which is what keeps a page render independent of
BLS and Census availability (Spec section 4.1).

Required section heading
------------------------
The industry section must be headed "Private sector industry employment and
wages", not "Industry employment and wages".

qcew_industry holds private ownership only. A QCEW county file has no
all-ownership NAICS breakdown, and keeping every ownership collides with the
table's primary key. The lead decided on 16 August 2026 not to add own_code to
the shared data model, so the omission is real and must be visible to a reader:

    District of Columbia   512,631 private, 171,626 federal excluded (70.6% shown)
    Fairfax County, VA     546,103 private,  86,312 government excluded (86.4% shown)

Labelling the section accurately is what makes the scope honest rather than
misleading. See docs/data-dictionary.md, table qcew_industry.

Axis labels must name the measure, not the unit
-----------------------------------------------
"Percent" tells a reader nothing about what is being measured. An axis label
names the quantity and gives the unit in support of it:

    no    Percent
    yes   Unemployment rate (percent of labor force)

    no    Employment
    yes   Average monthly employment (people)

    no    Dollars
    yes   Average weekly wage (US dollars)

The chart module takes x_label and y_label as parameters and does not invent
them, so this is WP-8's responsibility at every call site.
"""

from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template
from flask import request, url_for

from app.charts import ChartError, bar_chart, describe_trend, line_chart
from app.db import SOURCES
from app.queries import (
    get_acs_measures,
    get_county,
    get_last_refresh,
    get_laus_series,
    get_qcew_top_industries,
    list_counties,
)

# app/assets holds the files this project writes by hand, for example the
# selector script. app/static is USWDS build output and is not in git.
bp = Blueprint("main", __name__, static_folder="assets", static_url_path="/assets")

# Spec section 2.1: the selector starts at Fairfax County, Virginia.
DEFAULT_COUNTY = "51059"

# Spec section 5.2 measure codes.
UNEMPLOYMENT_RATE = "03"
LABOR_FORCE = "06"

MONTHS_SHOWN = 18
INDUSTRIES_SHOWN = 8

SOURCE_TITLES = {
    "laus": "Bureau of Labor Statistics, Local Area Unemployment Statistics",
    "qcew": "Bureau of Labor Statistics, Quarterly Census of Employment and Wages",
    "acs": "Census Bureau, American Community Survey 5-Year",
}


def _period(row: dict) -> str:
    return f"{row['year']}-{row['month']:02d}"


def _is_stale(refreshed_on: date | None) -> bool:
    """True when the data is older than CACHE_MAX_AGE_HOURS (Spec section 10.1)."""
    if refreshed_on is None:
        return True
    config = current_app.config["APP_CONFIG"]
    cutoff = datetime.now().date() - timedelta(hours=config.cache_max_age_hours)
    return refreshed_on < cutoff


def _vintages() -> dict[str, dict]:
    return {
        source: {
            "title": SOURCE_TITLES[source],
            "refreshed_on": (refreshed := get_last_refresh(source)),
            "stale": _is_stale(refreshed),
        }
        for source in SOURCES
    }


def _join_names(names: list[str]) -> str:
    """'A', 'B' and 'C' as "A, B and C". The District of Columbia takes "the"."""
    names = [f"the {name}" if name == "District of Columbia" else name for name in names]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


# BLS did not collect the household survey for October 2025, because of the
# lapse in appropriations, and will not collect it later. The API sends "-",
# and the LAUS loader stores no row. QDT Showcase Portfolio Plan, Data rules.
GAP_NOTES = {
    (2025, 10): (
        "There is no value for October 2025. BLS did not collect the household "
        "survey data for that month, because of the lapse in appropriations."
    ),
}
DEFAULT_GAP_NOTE = "There is no value for {period}. BLS did not publish a value for that month."


def _months_between(first: tuple[int, int], last: tuple[int, int]) -> list[tuple[int, int]]:
    year, month = first
    months = []
    while (year, month) <= last:
        months.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def _line_section(rows: list[dict], title: str, unit: str, y_label: str) -> dict:
    """Build one charted section, or a plain message when there is no data.

    A month inside the range that has no row is a gap. The chart breaks the
    line there, the table says "Not available", and a note gives the reason.
    """
    empty = {"svg": None, "headers": [], "rows": [], "notes": []}
    if not rows:
        return empty

    by_month = {(row["year"], row["month"]): row["value"] for row in rows}
    months = _months_between(min(by_month), max(by_month))
    series = [(f"{year}-{month:02d}", by_month.get((year, month))) for year, month in months]
    gaps = [(year, month) for year, month in months if by_month.get((year, month)) is None]

    try:
        svg = line_chart(
            series,
            title,
            describe_trend(series, unit=unit),
            "Month",
            y_label,
            width=560,
            height=240,
            unit=unit,
        )
    except ChartError:
        return empty

    return {
        "svg": svg,
        "headers": ["Month", y_label],
        "rows": [
            [label, "Not available" if value is None else f"{value:,.1f}"]
            for label, value in series
        ],
        "notes": [
            GAP_NOTES.get(gap) or DEFAULT_GAP_NOTE.format(period=f"{gap[0]}-{gap[1]:02d}")
            for gap in gaps
        ],
    }


# --- Key figures (28 December 2026) -----------------------------------------
#
# The top of each profile shows the latest value of each measure, so a reader
# sees the result without a scroll. Each value is also in a chart table or in
# the population table below it.


def _month_name(period: tuple[int, int]) -> str:
    year, month = period
    return f"{calendar.month_name[month]} {year}"


def _latest_change(rows: list[dict]) -> dict | None:
    """The latest value, and the value 12 months before it.

    If that month has no value (for example October 2025), the comparison uses
    the nearest earlier month that has one, and the text names that month.
    """
    if not rows:
        return None
    by_month = {(row["year"], row["month"]): float(row["value"]) for row in rows if row["value"] is not None}
    if not by_month:
        return None
    latest = max(by_month)
    target = (latest[0] - 1, latest[1])
    prior_period = target if target in by_month else max((k for k in by_month if k < target), default=None)
    return {
        "value": by_month[latest],
        "period": latest,
        "prior": by_month.get(prior_period) if prior_period else None,
        "prior_period": prior_period,
    }


def _delta(change: dict, *, up_is_good: bool, percent: bool) -> dict | None:
    if change is None or change["prior"] is None:
        return None
    since = _month_name(change["prior_period"])
    if percent:
        amount = (change["value"] - change["prior"]) / change["prior"] * 100 if change["prior"] else 0.0
        unit = "percent"
    else:
        amount = change["value"] - change["prior"]
        unit = "percentage points"
    amount = round(amount, 1)
    if amount == 0:
        return {"text": f"No change since {since}", "tone": "neutral", "direction": None}
    direction = "up" if amount > 0 else "down"
    good = (direction == "up") == up_is_good
    return {
        "text": f"{'Up' if amount > 0 else 'Down'} {abs(amount):.1f} {unit} since {since}",
        "tone": "good" if good else "bad",
        "direction": direction,
    }


def _profile_stats(unemployment, labor_force, industries, measures) -> list[dict]:
    stats: list[dict] = []
    rate = _latest_change(unemployment)
    if rate:
        stats.append({
            "label": "Unemployment rate", "icon": "trending_up",
            "value": f"{rate['value']:.1f}%", "note": _month_name(rate["period"]),
            "delta": _delta(rate, up_is_good=False, percent=False),
        })
    force = _latest_change(labor_force)
    if force:
        stats.append({
            "label": "Labor force", "icon": "groups",
            "value": f"{force['value']:,.0f}", "note": _month_name(force["period"]),
            "delta": _delta(force, up_is_good=True, percent=True),
        })
    by_variable = {m["variable_id"]: m for m in measures}
    years = f"ACS 5-Year, {measures[0]['year'] - 4}–{measures[0]['year']}" if measures else ""
    population = by_variable.get("B01003_001E")
    if population and population["value"] is not None:
        stats.append({
            "label": "Population", "icon": "location_on",
            "value": f"{float(population['value']):,.0f}", "note": years, "delta": None,
        })
    income = by_variable.get("B19013_001E")
    if income and income["value"] is not None:
        moe = income["margin_of_error"]
        note = f"Plus or minus ${float(moe):,.0f}. {years}" if moe is not None else years
        stats.append({
            "label": "Median household income", "icon": "attach_money",
            "value": f"${float(income['value']):,.0f}", "note": note, "delta": None,
        })
    if industries and industries[0]["avg_employment"] is not None:
        top = industries[0]
        stats.append({
            "label": "Largest private industry", "icon": "work",
            "value": f"{top['avg_employment']:,} jobs",
            "note": f"{top['industry_title'] or top['naics_code']}, {top['year']} Q{top['quarter']}",
            "delta": None,
        })
    return stats


def _rankings(counties: list[dict], size: int = 5) -> dict | None:
    """The counties with the highest and lowest unemployment rate in one month.

    The month is the newest month that most counties have. BLS publishes the
    District of Columbia, a state-level area, before the other counties, so
    the newest month of all would compare only one area.
    """
    by_county: dict[str, dict[tuple[int, int], float]] = {}
    for county in counties:
        rows = get_laus_series(county["fips"], UNEMPLOYMENT_RATE, 3)
        values = {(r["year"], r["month"]): float(r["value"]) for r in rows if r["value"] is not None}
        if values:
            by_county[county["fips"]] = values
    if not by_county:
        return None
    newest = Counter(max(values) for values in by_county.values())
    period = max(newest, key=lambda p: (newest[p], p))
    current = sorted(
        ((values[period], county) for county in counties
         if period in (values := by_county.get(county["fips"], {}))),
        key=lambda item: (item[0], item[1]["name"]),
    )

    def entry(item):
        value, county = item
        return {"fips": county["fips"], "name": county["name"],
                "state_name": county["state_name"], "value": f"{value:.1f}%"}

    return {
        "period": _month_name(period),
        "count": len(current),
        "highest": [entry(item) for item in reversed(current[-size:])],
        "lowest": [entry(item) for item in current[:size]],
    }

@bp.route("/")
def index():
    """The county selector.

    A submitted selection arrives as ?fips=..., and is redirected to the
    profile page so every profile has one canonical address.
    """
    chosen = (request.args.get("fips") or "").strip()
    if chosen:
        if get_county(chosen) is None:
            abort(404)
        return redirect(url_for("main.county_profile", fips=chosen))

    counties = list_counties(with_data=True)
    return render_template(
        "index.html",
        counties=counties,
        states_text=_join_names(sorted({county["state_name"] for county in counties})),
        profile_base=url_for("main.index") + "county/",
        default_fips=DEFAULT_COUNTY,
        rankings=_rankings(counties),
        vintages=_vintages(),
    )


@bp.route("/county/<fips>/")
def county_profile(fips: str):
    """The profile page for one county."""
    county = get_county(fips)
    if county is None:
        abort(404)

    unemployment = get_laus_series(fips, UNEMPLOYMENT_RATE, MONTHS_SHOWN)
    labor_force = get_laus_series(fips, LABOR_FORCE, MONTHS_SHOWN)
    industries = get_qcew_top_industries(fips, INDUSTRIES_SHOWN)
    measures = get_acs_measures(fips)

    industry_section: dict = {"svg": None, "headers": [], "rows": [], "notes": []}
    if industries:
        pairs = [
            (row["industry_title"] or row["naics_code"], float(row["avg_employment"] or 0))
            for row in industries
        ]
        largest = pairs[0]
        industry_section = {
            "svg": bar_chart(
                pairs,
                f"Largest private sector industries, {county['name']}",
                (
                    f"{largest[0]} is the largest private sector industry. "
                    f"It employs {largest[1]:,.0f} people."
                ),
                "Average monthly employment (people)",
                "",
                width=560,
                unit="people",
            ),
            "headers": [
                "Industry",
                "Average monthly employment (people)",
                "Average weekly wage (US dollars)",
            ],
            "rows": [
                [
                    row["industry_title"] or row["naics_code"],
                    f"{row['avg_employment']:,}" if row["avg_employment"] is not None else "Not available",
                    f"{row['avg_weekly_wage']:,.0f}" if row["avg_weekly_wage"] is not None else "Not available",
                ]
                for row in industries
            ],
        }

    return render_template(
        "profile.html",
        county=county,
        stats=_profile_stats(unemployment, labor_force, industries, measures),
        counties=list_counties(with_data=True),
        profile_base=url_for("main.index") + "county/",
        default_fips=fips,
        unemployment=_line_section(
            unemployment,
            f"Unemployment rate, {county['name']}",
            "percent",
            "Unemployment rate (percent of labor force)",
        ),
        labor_force=_line_section(
            labor_force,
            f"Labor force size, {county['name']}",
            "people",
            "Labor force (people)",
        ),
        industry=industry_section,
        measures=measures,
        acs_year=measures[0]["year"] if measures else None,
        quarter=(
            f"{industries[0]['year']} Q{industries[0]['quarter']}" if industries else None
        ),
        vintages=_vintages(),
    )


@bp.route("/health")
@bp.route("/health.json")
def health():
    """Last successful refresh for each source, as JSON."""
    refreshes = {source: get_last_refresh(source) for source in SOURCES}
    return jsonify(
        {
            "status": "ok",
            "sources": {
                source: {
                    "last_successful_refresh": (
                        refreshed.isoformat() if refreshed else None
                    ),
                    "stale": _is_stale(refreshed),
                }
                for source, refreshed in refreshes.items()
            },
        }
    )


@bp.app_errorhandler(404)
def not_found(error):
    """A helpful page, not a bare status code (WP-8 acceptance criteria)."""
    return render_template("404.html"), 404


@bp.route("/404.html")
def not_found_page():
    """The same page with HTTP 200, so that the freezer writes 404.html.

    GitHub Pages serves 404.html, with status 404, for every unknown address.
    """
    return render_template("404.html")
