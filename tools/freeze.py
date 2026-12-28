"""Write the static site: one HTML file for each page.

    python -m tools.freeze [--base-url URL] [--destination DIR]

The site workflow runs this after it imports the data snapshot into a new
PostgreSQL database. Frozen-Flask asks the Flask app for each page, the same
way a browser does, and writes the answer to a file:

    index.html                  the county selector
    county/<fips>/index.html    one profile for each county with data
    health.json                 the last refresh of each source
    404.html                    the page GitHub Pages shows for an unknown address
    static/, assets/            the USWDS build and the selector script

The base URL sets the path in front of every link. The default is the GitHub
Pages address of this repository, so every link starts with /county-trends/.
"""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

from flask_frozen import Freezer, MissingURLGeneratorWarning

from app import create_app
from app.queries import list_counties

DEFAULT_BASE_URL = "https://quantdt.github.io/county-trends/"


def build(destination: Path, base_url: str) -> int:
    app = create_app()
    app.config.update(
        STATIC_SITE=True,
        FREEZER_DESTINATION=str(destination.resolve()),
        FREEZER_BASE_URL=base_url,
        FREEZER_RELATIVE_URLS=False,
        FREEZER_REMOVE_EXTRA_FILES=True,
        # Pages that return 404 must stop the build, not hide in it.
        FREEZER_IGNORE_404_NOT_FOUND=False,
    )
    freezer = Freezer(app, with_no_argument_rules=False, log_url_for=True)

    @freezer.register_generator
    def pages():
        yield "main.index", {}
        for county in list_counties(with_data=True):
            yield "main.county_profile", {"fips": county["fips"]}
        yield "/health.json"
        yield "main.not_found_page", {}

    # /health and /health.json are one endpoint. Only health.json is frozen,
    # because a file without an extension downloads instead of showing.
    warnings.filterwarnings(
        "ignore", message=r".*endpoints main\.health\.", category=MissingURLGeneratorWarning
    )
    with app.app_context():
        urls = list(freezer.freeze_yield())
    # GitHub Pages deploys an Actions artifact without Jekyll, but say so
    # explicitly in case the site is ever published from a branch.
    (destination / ".nojekyll").write_text("", encoding="utf-8")
    return len(urls)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the static site.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--destination", type=Path, default=Path("_site"))
    args = parser.parse_args(argv)
    count = build(args.destination, args.base_url)
    print(f"freeze: wrote {count} pages and files to {args.destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
