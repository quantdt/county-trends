"""Report pinned versions that have fallen behind, and runtimes near end of life.

WP-9 support tool.

    python tools/check_versions.py

Specification section 4.3 requires every version to be pinned. A pinned version
is a decision that ages: it stays correct only until the next release, and a
federal work sample that ships a runtime past its end-of-life date is a finding
waiting to happen.

This tool separates two things that look alike:

  Behind          A newer release exists and nothing stops us taking it.
  Held back       A newer release exists and we are deliberately not taking it.

A held-back pin carries its reason here, so a reviewer can tell an informed
decision from neglect. The only environment constraint on this project is that
the development machine runs Windows 10.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx
import truststore

truststore.inject_into_ssl()

ROOT = Path(__file__).resolve().parent.parent

# Pins we are deliberately not moving, and why. Anything not listed here that
# is behind is simply behind.
HELD_BACK = {
    "postgresql": (
        "Specification section 4.4. EDB tests the PostgreSQL 17 Windows "
        "installer on Windows Server 2019, the same generation as Windows 10. "
        "PostgreSQL 18 is tested only on Windows Server 2022 and 2025."
    ),
    "chromedriver": (
        "Pinned to the major version of the Chromium that Puppeteer downloads "
        "for pa11y. A mismatched driver and browser refuse to start a session."
    ),
}

# Runtimes worth checking for end of life, and the version this project uses.
RUNTIMES = {"nodejs": "24", "python": "3.13", "postgresql": "17"}


@dataclass
class Pin:
    name: str
    pinned: str
    latest: str | None = None
    note: str = ""

    @property
    def held_back(self) -> bool:
        return self.name.lower() in HELD_BACK

    @property
    def status(self) -> str:
        if self.latest is None:
            return "unknown"
        if self.pinned == self.latest:
            return "current"
        if _major(self.pinned) != _major(self.latest):
            return "held back" if self.held_back else "MAJOR BEHIND"
        return "held back" if self.held_back else "behind"


def _major(version: str) -> str:
    return re.split(r"[.\-]", version)[0]


def read_python_pins() -> list[Pin]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = list(data["project"]["dependencies"])
    for extra in data["project"].get("optional-dependencies", {}).values():
        requirements.extend(extra)

    pins = []
    for requirement in requirements:
        match = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==(.+)$", requirement)
        if match:
            pins.append(Pin(match.group(1), match.group(2)))
        elif "<" in requirement:
            name = re.split(r"[<>=]", requirement)[0]
            pins.append(Pin(name, requirement.split(name)[1].strip(), note="range"))
    return pins


def read_node_pins() -> list[Pin]:
    data = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    return [
        Pin(name, version.lstrip("^~"))
        for name, version in sorted(data.get("devDependencies", {}).items())
    ]


def latest_pypi(client: httpx.Client, name: str) -> str | None:
    try:
        response = client.get(f"https://pypi.org/pypi/{name}/json", timeout=20)
        response.raise_for_status()
        return response.json()["info"]["version"]
    except Exception:
        return None


def latest_npm(client: httpx.Client, name: str) -> str | None:
    try:
        response = client.get(f"https://registry.npmjs.org/{name}/latest", timeout=20)
        response.raise_for_status()
        return response.json()["version"]
    except Exception:
        return None


def runtime_support(client: httpx.Client, product: str, cycle: str) -> dict | None:
    """End-of-life data from endoflife.date."""
    try:
        response = client.get(f"https://endoflife.date/api/{product}.json", timeout=20)
        response.raise_for_status()
        for entry in response.json():
            if str(entry.get("cycle")) == cycle:
                return entry
    except Exception:
        return None
    return None


def _report(title: str, pins: list[Pin]) -> int:
    print(f"\n=== {title} ===")
    width = max(len(p.name) for p in pins)
    findings = 0
    for pin in sorted(pins, key=lambda p: (p.status != "MAJOR BEHIND", p.name)):
        latest = pin.latest or "?"
        flag = "" if pin.status in {"current", "unknown"} else "  <--"
        print(f"  {pin.name:<{width}}  {pin.pinned:<12} latest {latest:<12} {pin.status}{flag}")
        if pin.status in {"behind", "MAJOR BEHIND"}:
            findings += 1
        if pin.held_back and pin.status == "held back":
            print(f"  {'':<{width}}  reason: {HELD_BACK[pin.name.lower()]}")
    return findings


def main() -> int:
    print(f"Version currency check — {date.today():%d %B %Y}")
    print("Environment constraint: the development machine runs Windows 10.")

    with httpx.Client(follow_redirects=True) as client:
        python_pins = read_python_pins()
        for pin in python_pins:
            pin.latest = latest_pypi(client, pin.name)

        node_pins = read_node_pins()
        for pin in node_pins:
            pin.latest = latest_npm(client, pin.name)

        findings = _report("Python dependencies", python_pins)
        findings += _report("Node dependencies", node_pins)

        print("\n=== Runtime support ===")
        today = date.today().isoformat()
        for product, cycle in RUNTIMES.items():
            entry = runtime_support(client, product, cycle)
            if entry is None:
                print(f"  {product:<12} {cycle:<6} support data unavailable")
                continue
            eol = str(entry.get("eol"))
            latest = entry.get("latest", "?")
            past = eol not in {"True", "False", "None"} and eol < today
            state = "END OF LIFE" if past or eol == "True" else f"supported to {eol}"
            flag = "  <--" if past or eol == "True" else ""
            print(f"  {product:<12} {cycle:<6} latest {latest:<12} {state}{flag}")
            if past or eol == "True":
                findings += 1

    print(f"\n{findings} item(s) worth a decision.")
    print("A held-back pin is a decision already taken. Everything else is drift.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
