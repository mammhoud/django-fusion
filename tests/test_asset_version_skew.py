"""Tests for asset version skew detection and the API version header."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

from django.test import RequestFactory, override_settings

from django_fusion.core.assets.views import AssetsTopView, _get_asset_version_header
from django_fusion.management.commands.assets_check import Command as AssetsCheckCommand


def _write_manifest(path: Path, urls: list[str]) -> None:
    payload = {
        "version": 2,
        "generated_at": "2026-01-01T00:00:00Z",
        "env": "prod",
        "resolved": {
            "top": {"css": [{"url": url, "type": "css"} for url in urls]},
            "bottom": {"js": []},
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_version_header_hashes_manifest_content(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"version": 2, "env": "prod"}', encoding="utf-8")

    with override_settings(FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(manifest)}):
        header = _get_asset_version_header()

    expected = hashlib.sha256(manifest.read_bytes()).hexdigest()[:16]
    assert header == expected

    manifest.write_text('{"version": 2, "env": "dev"}', encoding="utf-8")
    with override_settings(FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(manifest)}):
        changed = _get_asset_version_header()
    assert changed != header


def test_version_header_falls_back_to_settings_signature(tmp_path):
    missing = tmp_path / "missing.json"
    with override_settings(
        FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(missing)},
        FUSION_ASSET_STACKS={"base": {"kind": "static"}},
        FUSION_DEFAULT_STACKS=["base"],
    ):
        first = _get_asset_version_header()
        second = _get_asset_version_header()
    assert first == second
    assert len(first) == 16

    with override_settings(
        FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(missing)},
        FUSION_ASSET_STACKS={"base": {"kind": "static"}, "other": {"kind": "static"}},
        FUSION_DEFAULT_STACKS=["base"],
    ):
        different = _get_asset_version_header()
    assert different != first


def test_assets_api_response_includes_version_header(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"version": 2, "env": "prod"}', encoding="utf-8")
    request = RequestFactory().get("/api/assets/top/")

    with override_settings(
        FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(manifest)},
        FUSION_ASSETS={},
    ):
        response = AssetsTopView.as_view()(request)
        expected = _get_asset_version_header()

    assert response.status_code == 200
    assert response["X-Fusion-Asset-Version"] == expected


def _run_skew_check(tmp_path, *, django_urls, frontend_entries):
    manifest = tmp_path / "static" / "assets" / "manifest.json"
    _write_manifest(manifest, django_urls)

    frontend = tmp_path / "frontend-build"
    frontend.mkdir()
    (frontend / "manifest.json").write_text(
        json.dumps({"entries": frontend_entries}), encoding="utf-8"
    )

    stdout = io.StringIO()
    command = AssetsCheckCommand(stdout=stdout)
    with override_settings(FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(manifest)}):
        errors, warnings = command._check_version_skew(str(frontend))
    return errors, warnings, stdout.getvalue()


def test_version_skew_check_passes_when_entry_names_match(tmp_path):
    errors, warnings, stdout = _run_skew_check(
        tmp_path,
        django_urls=["/static/css/app.css"],
        frontend_entries={"app": {"file": "/static/css/app.css"}},
    )
    assert errors == []
    assert warnings == []
    assert "entry names match" in stdout


def test_version_skew_check_warns_on_mismatched_entries(tmp_path):
    errors, warnings, _ = _run_skew_check(
        tmp_path,
        django_urls=["/static/css/app.old.css"],
        frontend_entries={"app": {"file": "/static/css/app.new.css"}},
    )
    assert errors == []
    assert any("Entries in Django manifest but not frontend" in w for w in warnings)
    assert any("Entries in frontend manifest but not Django" in w for w in warnings)


def test_version_skew_check_warns_when_frontend_build_missing(tmp_path):
    manifest = tmp_path / "static" / "assets" / "manifest.json"
    _write_manifest(manifest, ["/static/css/app.css"])
    stdout = io.StringIO()
    command = AssetsCheckCommand(stdout=stdout)
    with override_settings(
        FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(manifest)},
        BASE_DIR=str(tmp_path),
    ):
        errors, warnings = command._check_version_skew(str(tmp_path / "does-not-exist"))
    assert errors == []
    assert any("Frontend build directory not found" in w for w in warnings)


def test_version_skew_check_warns_when_django_manifest_missing(tmp_path):
    stdout = io.StringIO()
    command = AssetsCheckCommand(stdout=stdout)
    with override_settings(
        FUSION_ASSET_MANIFEST={"OUTPUT_PATH": str(tmp_path / "missing.json")},
    ):
        errors, warnings = command._check_version_skew(str(tmp_path))
    assert errors == []
    assert any("No Django manifest" in w for w in warnings)
