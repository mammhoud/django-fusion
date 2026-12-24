#!/usr/bin/env python3
"""Clean install matrix for django-fusion (PL-014).

Tests ``pip install`` for the following extras combinations:

* base
* base + httpx (rust-client)
* base + api
* base + tables
* base + rust-server
* base + all (api + tables + httpx)

For each combo the script:

1. Creates a fresh temporary virtualenv using `uv venv --seed`.
2. Installs django-fusion from the local source tree with the selected extras.
3. Verifies the package imports.
4. Verifies the extras-specific imports work.

Run with::

    python scripts/clean_install_matrix.py --all
    python scripts/clean_install_matrix.py --combo base
    python scripts/clean_install_matrix.py --combo all --keep-venv

Exits non-zero if any combo fails.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Extras combinations to test.
COMBOS = {
    "base": [],
    "httpx": ["rust-client"],
    "api": ["api"],
    "tables": ["tables"],
    "rust-server": ["rust-server"],
    "all": ["api", "tables", "rust-client"],
}


def _run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run a command, capturing output."""
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


def _venv_python(venv_dir: Path) -> str:
    """Return the python executable path inside a virtualenv."""
    if sys.platform == "win32":
        return str(venv_dir / "Scripts" / "python.exe")
    return str(venv_dir / "bin" / "python")


def _have_uv() -> bool:
    """Return True if `uv` is available on PATH."""
    return shutil.which("uv") is not None


def install_combo(combo: str, extras: list[str], keep_venv: bool) -> dict:
    """Install django-fusion with the given extras in a fresh venv.

    Returns a dict with the combo name, success flag, and any error output.
    """
    result: dict = {
        "combo": combo,
        "extras": extras,
        "success": False,
        "install_output": "",
        "import_check": "",
        "error": "",
    }

    venv_dir: Path | None = None
    try:
        venv_dir = Path(tempfile.mkdtemp(prefix="df-install-matrix-"))
        print(f"  Creating venv at {venv_dir} ...")

        # `uv venv --seed` seeds pip/setuptools/wheel into the venv so that
        # `<venv>/bin/python -m pip install` works without ensurepip.
        if _have_uv():
            create_result = _run(["uv", "venv", "--seed", str(venv_dir)], timeout=120)
            if create_result.returncode != 0:
                result["error"] = (
                    f"uv venv failed (exit {create_result.returncode}): {create_result.stderr}"
                )
                print(f"    FAILED: {result['error']}")
                return result
        else:
            import venv as _venv

            _venv.create(venv_dir, with_pip=True)

        python = _venv_python(venv_dir)

        # Build the install specifier.
        if extras:
            specifier = f".[{','.join(extras)}]"
        else:
            specifier = "."

        # Install django-fusion with the selected extras into the venv.
        # Always use `<venv>/bin/python -m pip install --no-cache-dir` so the
        # build happens against the venv's own interpreter.
        print(f"  Installing {specifier} ...")
        install_cmd = [python, "-m", "pip", "install", "--no-cache-dir", specifier]
        install_result = _run(install_cmd, cwd=str(REPO_ROOT), timeout=300)
        result["install_output"] = install_result.stdout + install_result.stderr

        if install_result.returncode != 0:
            result["error"] = f"pip install failed (exit {install_result.returncode})"
            print(f"    FAILED: {result['error']}")
            return result

        # Verify the package imports.
        import_cmd = [python, "-c", "import django_fusion; print('django_fusion OK')"]
        import_result = _run(import_cmd, timeout=30)
        result["import_check"] = import_result.stdout + import_result.stderr

        if import_result.returncode != 0:
            result["error"] = f"import failed (exit {import_result.returncode}): {import_result.stderr}"
            print(f"    FAILED: {result['error']}")
            return result

        # Verify extras-specific imports.
        for extra in extras:
            check = {
                "rust-client": "import httpx; print('httpx OK')",
                "api": "import jwt; print('PyJWT OK')",
                "tables": "import django_tables2; print('django-tables2 OK')",
                "rust-server": "print('rust-server extra installed (no import check needed)')",
            }.get(extra)
            if check:
                extra_result = _run([python, "-c", check], timeout=30)
                if extra_result.returncode != 0:
                    result["error"] = (
                        f"extra import failed for {extra} (exit {extra_result.returncode}): {extra_result.stderr}"
                    )
                    print(f"    FAILED: {result['error']}")
                    return result

        result["success"] = True
        print(f"    OK: {combo} ({', '.join(extras) or 'base'})")

    except Exception as exc:  # noqa: BLE001
        result["error"] = f"unexpected error: {exc}"
        print(f"    FAILED: {result['error']}")
    finally:
        if venv_dir is not None and not keep_venv:
            shutil.rmtree(venv_dir, ignore_errors=True)

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="django-fusion clean install matrix (PL-014)")
    parser.add_argument(
        "--combo",
        choices=list(COMBOS.keys()) + ["all"],
        default="all",
        help="Which combo(s) to test (default: all).",
    )
    parser.add_argument(
        "--keep-venv",
        action="store_true",
        help="Keep temporary venvs on failure for debugging.",
    )
    args = parser.parse_args()

    combos = list(COMBOS.keys()) if args.combo == "all" else [args.combo]

    results: list[dict] = []
    for combo in combos:
        extras = COMBOS[combo]
        print(f"\n=== Testing combo: {combo} (extras: {', '.join(extras) or 'base'}) ===")
        results.append(install_combo(combo, extras, args.keep_venv))

    # Summary.
    print("\n=== Install Matrix Summary ===")
    all_ok = True
    for r in results:
        status = "PASS" if r["success"] else "FAIL"
        if not r["success"]:
            all_ok = False
        print(f"  {status}: {r['combo']} (extras: {', '.join(r['extras']) or 'base'})")
        if r["error"]:
            print(f"         {r['error']}")

    # Emit JSON summary for CI consumption.
    print("\n=== JSON Summary ===")
    print(json.dumps({"results": results, "all_passed": all_ok}, indent=2))

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
