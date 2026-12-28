"""Generate the Software Bill of Materials from the build.

WP-10, document 7 of the specification section 11 set.

    python tools/generate_sbom.py

Specification section 11 requires the SBOM to be generated from the build and
never written by hand. Two generators do the work, one per ecosystem, and this
script merges their output into a single CycloneDX 1.6 document.

What the SBOM describes
-----------------------
An SBOM answers "what is in the thing you delivered". This project has two
kinds of component, and conflating them would overstate what ships:

  ships      Present in the deployed application. Every Python runtime
             dependency, and USWDS, whose compiled CSS and JavaScript are
             copied into app/static by the build.
  build      Used to produce or check the application, and not deployed.
             The test runner, the accessibility scanners, the browser and
             driver they drive, and the USWDS compiler.

Each component carries a qdt:scope property recording which it is, so a reader
can tell the delivered surface from the workshop around it.

The Python side is scanned from a throwaway virtual environment holding only
the runtime dependencies, so development tools cannot leak into the delivered
list by accident.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import venv
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SBOM_JSON = ROOT / "docs" / "sbom.json"
SBOM_MD = ROOT / "docs" / "sbom.md"
SCAN_VENV = ROOT / ".sbom-venv"

# Node packages whose output is copied into the deployed application. Every
# other Node package is build or test tooling.
NODE_SHIPS = {"@uswds/uswds"}

SUPPLIER = "Quantitative Data Technologies, LLC"


def _run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run a command and capture its output as UTF-8.

    The encoding is stated rather than left to the locale. On a Windows
    machine whose locale codec is cp1252, decoding a package description
    containing any character outside that set kills the reader thread: the
    call still returns exit code 0, but stdout comes back as None. An SBOM
    that silently loses its content while reporting success is worse than one
    that fails, so the encoding is pinned here.
    """
    return subprocess.run(
        command,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )


def build_runtime_environment() -> Path:
    """A clean environment holding only what the application needs to run."""
    if SCAN_VENV.exists():
        shutil.rmtree(SCAN_VENV)
    print(f"  creating {SCAN_VENV.name} with runtime dependencies only")
    venv.create(SCAN_VENV, with_pip=True)

    python = SCAN_VENV / ("Scripts" if sys.platform == "win32" else "bin") / "python.exe"
    if not python.exists():
        python = python.with_suffix("")

    result = _run([str(python), "-m", "pip", "install", "--quiet", str(ROOT)])
    if result.returncode != 0:
        raise SystemExit(f"could not install the project: {result.stderr[-2000:]}")
    return python


def python_components() -> list[dict]:
    build_runtime_environment()
    print("  scanning the runtime environment")
    result = _run(
        [
            sys.executable, "-m", "cyclonedx_py", "environment", str(SCAN_VENV),
            "--sv", "1.6", "--of", "JSON", "-o", "-",
        ]
    )
    if result.returncode != 0:
        raise SystemExit(f"cyclonedx-py failed: {result.stderr[-2000:]}")

    document = json.loads(result.stdout)
    components = []
    for component in document.get("components", []):
        name = component.get("name", "")
        # pip, setuptools and wheel belong to the environment, not the product.
        if name in {"pip", "setuptools", "wheel", "county-trends"}:
            continue
        component["properties"] = [{"name": "qdt:scope", "value": "ships"}]
        components.append(component)
    return components


def node_components() -> list[dict]:
    print("  scanning the Node dependency tree")
    # Invoked through node against the CLI entry point rather than the .bin
    # shim: the Windows shim needs a shell, and a shell turns the argument
    # list into a quoting problem for no benefit.
    cli = ROOT / "node_modules" / "@cyclonedx" / "cyclonedx-npm" / "bin" / "cyclonedx-npm-cli.js"
    if not cli.exists():
        print("    skipped: run npm install first")
        return []

    result = _run(
        ["node", str(cli), "--spec-version", "1.6", "--output-format", "JSON",
         "--output-file", "-", "--flatten-components"],
        cwd=str(ROOT),
    )
    if result.returncode != 0:
        raise SystemExit(f"cyclonedx-npm failed: {result.stderr[-2000:]}")

    document = json.loads(result.stdout)
    components = []
    for component in document.get("components", []):
        # CycloneDX splits a scoped package into group and name, so
        # "@uswds/uswds" arrives as group "@uswds" and name "uswds".
        group = component.get("group", "")
        name = component.get("name", "")
        full = f"{group}/{name}" if group else name
        if name == "county-trends":
            continue
        component["name"] = full
        scope = "ships" if full in NODE_SHIPS else "build"
        component["properties"] = [{"name": "qdt:scope", "value": scope}]
        components.append(component)
    return components


def _licence_of(component: dict) -> str:
    entries = component.get("licenses", [])
    names = []
    for entry in entries:
        licence = entry.get("license", {})
        names.append(licence.get("id") or licence.get("name") or entry.get("expression", ""))
    return ", ".join(n for n in names if n) or "not declared"


def write_documents(components: list[dict]) -> None:
    generated = datetime.now(timezone.utc)

    document = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "timestamp": generated.isoformat(timespec="seconds"),
            "tools": {
                "components": [
                    {"type": "application", "name": "cyclonedx-bom", "version": "7.3.1"},
                    {"type": "application", "name": "@cyclonedx/cyclonedx-npm", "version": "6.0.1"},
                    {"type": "application", "name": "tools/generate_sbom.py",
                     "version": "1.0", "supplier": {"name": SUPPLIER}},
                ]
            },
            "component": {
                "type": "application",
                "name": "county-trends",
                "version": "0.1.0",
                "description": "County Profile (Demo A1)",
                "supplier": {"name": SUPPLIER},
            },
            "supplier": {"name": SUPPLIER},
        },
        "components": sorted(components, key=lambda c: (c.get("name") or "").lower()),
    }
    SBOM_JSON.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")

    ships = [c for c in components if c["properties"][0]["value"] == "ships"]
    build = [c for c in components if c["properties"][0]["value"] == "build"]

    def table(rows: list[dict]) -> str:
        lines = ["| Component | Version | License | Ecosystem |", "| --- | --- | --- | --- |"]
        for c in sorted(rows, key=lambda c: (c.get("name") or "").lower()):
            purl = c.get("purl", "")
            ecosystem = "npm" if purl.startswith("pkg:npm") else "PyPI"
            lines.append(
                f"| `{c.get('name')}` | {c.get('version', '?')} | {_licence_of(c)} | {ecosystem} |"
            )
        return "\n".join(lines)

    SBOM_MD.write_text(
        f"""# Software Bill of Materials — County Profile

Document 7 of the documentation set (Specification section 11).

Version 2.0 · {generated:%d %B %Y} · Owner: Application engineer · {SUPPLIER}

## How a tool makes this file

**A tool makes this document. Do not change it by hand.**

```
python tools/generate_sbom.py
```

Specification section 11 tells the team to make the SBOM from the build. Two generators do the work, one for each ecosystem. The CycloneDX 1.6 output for machines is [`sbom.json`](sbom.json). This file has the same content in a form that a person can read.

| Generator | Version | Ecosystem |
| --- | --- | --- |
| `cyclonedx-bom` | 7.3.1 | Python |
| `@cyclonedx/cyclonedx-npm` | 6.0.1 | Node.js |

The **SBOM** workflow also makes a CycloneDX SBOM of the repository at each push to `main`.

## What "ships" means

An SBOM tells what is in the delivered product. A list that put the build tools together with the delivered components would show more than the deployed site has. For this reason, each component has a mark:

- **Ships:** The component is in the deployed site. This is each Python runtime dependency, and USWDS. The build copies the compiled CSS and JavaScript of USWDS into `app/static`.
- **Build:** The team uses the component to make or check the application. It is not deployed. Examples are the test runner and the USWDS compiler.

The tool scans the Python components in a temporary environment that holds only the runtime dependencies. For this reason, a development tool cannot get into the list of delivered components by accident.

## Components that ship ({len(ships)})

{table(ships)}

## Components only for the build and the tests ({len(build)})

These components are in the repository, but they are not in the deployed site.

{table(build)}

## Notes

- QDT removed `pandas` on 16 August 2026, because no code imported it. The only CSV source is read with `csv.DictReader` from the standard library. The removal took `pandas`, `numpy` and three transitive packages, approximately 95 MB, out of this list.
- `truststore` is a runtime dependency. Without it, a developer computer with antivirus software that examines TLS traffic cannot connect to the federal APIs.
- QDT removed `pa11y-ci`, `@axe-core/cli` and `chromedriver` on 28 December 2026. The reusable workflow of the template installs pa11y-ci for each check, so these packages are not in the repository now.
- `Frozen-Flask` ships since 28 December 2026. It writes the static site.

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 16 August 2026 | First issue (WP-10) |
| 2.0 | {generated:%d %B %Y} | Static site, the scanners removed, written in STE |
""",
        encoding="utf-8",
    )

    shutil.rmtree(SCAN_VENV, ignore_errors=True)
    print(f"\n  {len(ships)} components ship, {len(build)} are build or test only")
    print(f"  wrote {SBOM_JSON.relative_to(ROOT)} and {SBOM_MD.relative_to(ROOT)}")


def main() -> int:
    print("Generating the Software Bill of Materials")
    components = python_components() + node_components()
    write_documents(components)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
