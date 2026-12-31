"""WP-9 security header tests.

Specification WP-9 asks for HTTPS with HSTS set to one year, and a
Content-Security-Policy header.

No test makes a network call.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import sqlalchemy as sa
import yaml

import app.db as db
from app.db import metadata
from app.security import HSTS_MAX_AGE_SECONDS, strict_transport_security

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"

FAKE_ENV = {
    "QDT_BLS_API_KEY": "0" * 32,
    "QDT_CENSUS_API_KEY": "0" * 40,
    "POSTGRES_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/unused",
    "FLASK_ENV": "development",
    "CACHE_MAX_AGE_HOURS": "720",
    "QDT_INGEST_STATES": "",
}


@pytest.fixture
def client(monkeypatch):
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(db, "_engine", engine)

    from app import create_app

    application = create_app()
    application.config.update(TESTING=True)
    with application.test_client() as test_client:
        yield test_client
    engine.dispose()


# --- Content-Security-Policy ------------------------------------------------


def test_a_content_security_policy_is_sent(client):
    policy = client.get("/").headers.get("Content-Security-Policy")

    assert policy, "no Content-Security-Policy header"


@pytest.mark.parametrize(
    "directive",
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "frame-ancestors 'none'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ],
)
def test_the_policy_carries_each_directive(client, directive):
    policy = client.get("/").headers["Content-Security-Policy"]

    assert directive in policy


def test_the_policy_allows_no_unsafe_source(client):
    """The application has no inline script or style, so it needs no exception."""
    policy = client.get("/").headers["Content-Security-Policy"]

    for unsafe in ("unsafe-inline", "unsafe-eval", "*"):
        assert unsafe not in policy, f"the policy permits {unsafe}"


def test_the_pages_contain_nothing_the_policy_would_block(client):
    """A policy that the page violates is worse than none: it hides breakage."""
    page = client.get("/").get_data(as_text=True)

    assert not re.search(r"<script(?![^>]*\ssrc=)[^>]*>", page), "inline script"
    assert not re.search(r'\sstyle="', page), "inline style attribute"
    assert "<style" not in page, "inline style block"
    assert not re.search(r'src="https?://', page), "third-party script or image"


# --- Strict-Transport-Security ---------------------------------------------


def test_hsts_lasts_one_year():
    """WP-9: a one-year duration."""
    assert HSTS_MAX_AGE_SECONDS == 31_536_000
    assert "max-age=31536000" in strict_transport_security()
    assert "includeSubDomains" in strict_transport_security()


def test_hsts_is_sent_over_https(client):
    header = client.get(
        "/", base_url="https://demo.example.gov"
    ).headers.get("Strict-Transport-Security")

    assert header == strict_transport_security()


def test_hsts_is_not_sent_over_plain_http(client):
    """Sending HSTS over HTTP is ignored by browsers, and pinning localhost
    to HTTPS would break every other project sharing that host."""
    assert "Strict-Transport-Security" not in client.get("/").headers


# --- The rest of the header set --------------------------------------------


@pytest.mark.parametrize(
    "header,value",
    [
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "no-referrer"),
    ],
)
def test_the_supporting_headers_are_sent(client, header, value):
    assert client.get("/").headers.get(header) == value


def test_the_headers_are_on_every_response_including_errors(client):
    """A 404 is still a page, and still needs the policy."""
    response = client.get("/county/99999/")

    assert response.status_code == 404
    assert response.headers.get("Content-Security-Policy")
    assert response.headers.get("X-Content-Type-Options") == "nosniff"


def test_the_health_endpoint_carries_the_headers(client):
    assert client.get("/health").headers.get("Content-Security-Policy")


# --- The CI workflow --------------------------------------------------------


def _load(name: str) -> dict:
    path = WORKFLOWS / name
    assert path.is_file(), f"{name} is a WP-9 deliverable"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    # PyYAML reads the bare key `on` as the boolean True.
    return workflow.get("on") or workflow.get(True)


@pytest.fixture(scope="module")
def tests_workflow() -> dict:
    return _load("tests.yml")


@pytest.fixture(scope="module")
def site_workflow() -> dict:
    return _load("site.yml")


@pytest.fixture(scope="module")
def refresh_workflow() -> dict:
    return _load("data-refresh.yml")


def test_a_push_to_main_runs_the_suite(tests_workflow):
    """Interface contract: a push to the main branch runs the full test suite."""
    triggers = _triggers(tests_workflow)
    assert "push" in triggers and "pull_request" in triggers
    commands = " ".join(step.get("run", "") for step in tests_workflow["jobs"]["pytest"]["steps"])
    assert "pytest" in commands


def test_the_site_is_checked_before_the_deploy(site_workflow):
    """The reusable workflow runs pa11y-ci (axe and HTML_CodeSniffer) and a
    secret scan before it deploys. Amendment C.20 replaces @axe-core/cli."""
    pages = site_workflow["jobs"]["pages"]
    assert pages["uses"].startswith("quantdt/showcase-template/.github/workflows/reusable-pages.yml@")
    assert pages["needs"] == "freeze"
    assert pages["with"]["base-path"] == "/county-trends/"
    assert "320x800" in pages["with"]["a11y-viewports"]
    assert int(pages["with"]["a11y-max-pages"]) > 0


def test_only_main_deploys(site_workflow):
    deploy = site_workflow["jobs"]["pages"]["with"]["deploy"]
    assert "pull_request" in deploy and "refs/heads/main" in deploy


def test_the_site_builds_each_monday(site_workflow):
    """Each showcase has its own day for weekly jobs. County Trends has Monday
    (NG, 31 December 2026). The secret scan and Dependabot use the same day."""
    assert _triggers(site_workflow)["schedule"] == [{"cron": "23 7 * * 1"}]
    assert _triggers(_load("secret-scan.yml"))["schedule"] == [{"cron": "41 6 * * 1"}]
    dependabot = yaml.safe_load((WORKFLOWS.parent / "dependabot.yml").read_text(encoding="utf-8"))
    assert [u["schedule"] for u in dependabot["updates"]] == [{"interval": "weekly", "day": "monday"}] * 3


def test_a_published_snapshot_starts_the_site_build(site_workflow, refresh_workflow):
    """The site builds only each Monday, so the data refresh starts it. A
    release that GITHUB_TOKEN makes starts no workflow, but workflow_dispatch
    does."""
    assert "workflow_dispatch" in _triggers(site_workflow)
    publish = refresh_workflow["jobs"]["publish-data"]
    assert publish["permissions"]["actions"] == "write"
    commands = [step.get("run", "") for step in publish["steps"]]
    release = next(i for i, run in enumerate(commands) if "gh release upload" in run)
    start = next(i for i, run in enumerate(commands) if "gh workflow run site.yml" in run)
    assert release < start


def test_the_site_build_gets_no_keys(site_workflow):
    text = yaml.safe_dump(site_workflow)
    assert "secrets." not in text


def test_only_the_load_job_gets_keys(refresh_workflow):
    jobs = refresh_workflow["jobs"]
    for name, job in jobs.items():
        text = yaml.safe_dump(job)
        if name == "load-data":
            assert job["environment"] == "data"
            assert "secrets.BLS_API_KEY" in text
        else:
            assert "secrets." not in text, f"{name} must not get keys"


def test_the_load_job_never_runs_on_a_pull_request(refresh_workflow):
    assert "pull_request" not in _triggers(refresh_workflow)
    assert refresh_workflow["jobs"]["load-data"]["if"] == "github.ref == 'refs/heads/main'"


def test_the_snapshot_is_leak_checked_before_upload(refresh_workflow):
    steps = refresh_workflow["jobs"]["load-data"]["steps"]
    names = [step.get("uses", "") or step.get("name", "") for step in steps]
    check = next(i for i, n in enumerate(names) if "leak-check" in n)
    upload = next(i for i, n in enumerate(names) if "upload-artifact" in n)
    assert check < upload


def test_every_action_is_pinned_to_a_commit():
    """A tag can move. A full commit ID cannot (README, Keep the API keys private)."""
    for path in WORKFLOWS.glob("*.yml"):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.search(r"uses:\s*([^\s#]+)", line)
            if not match or match.group(1).startswith(("./", "quantdt/")):
                continue
            assert re.search(r"@[0-9a-f]{40}$", match.group(1)), f"{path.name}: {line.strip()}"
