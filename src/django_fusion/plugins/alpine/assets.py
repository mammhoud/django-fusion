"""Resolve the Alpine.js runtime asset (CDN or bundled manifest chunk)."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from django.utils.html import format_html
from django.utils.safestring import SafeString, mark_safe

from django_fusion.config.alpine import get_alpine_settings


def _filename(url: str) -> str:
    path = urlsplit(url).path if "://" in url else url.split("?", 1)[0].split("#", 1)[0]
    return Path(path).name


def _matches_entry(url: str, entry: str) -> bool:
    """Match an emitted chunk filename by the documented ``{entry}.`` prefix."""
    if not url or not entry:
        return False
    name = _filename(url)
    stem = entry
    if stem.endswith((".js", ".mjs")):
        stem = stem.rsplit(".", 1)[0]
    return name.startswith(f"{stem}.") or name == entry


def _iter_manifest_js() -> list[dict[str, Any]]:
    """Collect bottom JS entries from both legacy and v2 manifests."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(url: str, data: dict[str, Any] | None = None) -> None:
        if not url or url in seen:
            return
        seen.add(url)
        results.append({"url": url, **(data or {})})

    try:
        from django_fusion.core.assets.views import _get_assets_config

        config = _get_assets_config()
        bottom = config.get("bottom", {}) if isinstance(config, dict) else {}
        for item in bottom.get("js", []) or []:
            if isinstance(item, str):
                _add(item)
            elif isinstance(item, dict) and item.get("url"):
                _add(str(item["url"]), item)
    except Exception:  # noqa: BLE001 - best-effort manifest lookup
        pass

    try:
        from django_fusion.config.manifest import load_asset_manifest_v2

        manifest = load_asset_manifest_v2()
        if manifest is not None:
            entries = manifest.resolved.bottom.get("js", []) if manifest.resolved else []
            for entry in entries:
                if isinstance(entry, dict):
                    url = entry.get("url")
                    if url:
                        _add(str(url), entry)
                else:
                    url = getattr(entry, "url", None)
                    if url:
                        data: dict[str, Any] = {}
                        for field in ("integrity", "crossorigin", "defer"):
                            value = getattr(entry, field, None)
                            if value not in (None, ""):
                                data[field] = value
                        _add(str(url), data)
    except Exception:  # noqa: BLE001 - best-effort manifest lookup
        pass

    return results


def _resolve_bundle(settings, csp: bool) -> dict[str, Any] | None:
    explicit = settings.bundle_csp_url if csp and settings.bundle_csp_url else settings.bundle_url
    if explicit:
        return {
            "url": explicit,
            "integrity": settings.integrity or None,
            "crossorigin": settings.crossorigin or None,
            "defer": settings.defer,
        }

    entry = settings.bundle_entry
    chunks = _iter_manifest_js()
    for chunk in chunks:
        if _matches_entry(chunk["url"], entry):
            return {
                "url": chunk["url"],
                "integrity": chunk.get("integrity") or settings.integrity or None,
                "crossorigin": chunk.get("crossorigin") or settings.crossorigin or None,
                "defer": chunk.get("defer", settings.defer),
            }

    warnings.warn(
        f"Alpine bundle entry {entry!r} was not found in the asset manifest; "
        "no script tag was emitted. Check ALPINE_BUNDLE_ENTRY or build the "
        "optional alpine entry.",
        UserWarning,
        stacklevel=3,
    )
    return None


def resolve_alpine_assets(
    source: str | None = None,
    url: str | None = None,
    csp: bool | None = None,
) -> dict[str, Any]:
    """Resolve the runtime asset descriptor for the asset tag.

    Returns an empty dict when disabled, ``source="none"``, or when a bundle
    entry cannot be found (after emitting a warning).  An explicit ``url``
    bypasses settings resolution.
    """
    settings = get_alpine_settings()
    use_csp = settings.csp if csp is None else bool(csp)

    # The unified FUSION_INTERACTIVE.alpine config can host Alpine even when
    # the standalone REC-02 ALPINE_ENABLED flag is left at its default.
    interactive_alpine = None
    if not settings.enabled:
        try:
            from django_fusion.config.interactive import get_interactive_settings

            candidate = get_interactive_settings().alpine
            if candidate.enabled:
                interactive_alpine = candidate
        except Exception:  # noqa: BLE001
            interactive_alpine = None

    if interactive_alpine is not None:
        use_csp = interactive_alpine.csp if csp is None else bool(csp)
        if source is None:
            source = interactive_alpine.source
        if not url:
            resolved = (source or "cdn").strip().lower()
            if resolved == "none":
                return {}
            if resolved == "cdn":
                template = settings.cdn_csp if use_csp else settings.cdn
                try:
                    cdn = template.format(version=interactive_alpine.version)
                except (KeyError, ValueError):
                    cdn = template
                return {
                    "source": "cdn",
                    "url": cdn,
                    "integrity": settings.integrity or None,
                    "crossorigin": settings.crossorigin or None,
                    "defer": settings.defer,
                    "csp": use_csp,
                }
            # Bundle falls through to the manifest resolver below.
            bundle = _resolve_bundle(settings, use_csp)
            if not bundle:
                return {}
            return {"source": "bundle", **bundle, "csp": use_csp}

    if url:
        return {
            "source": "url",
            "url": url,
            "integrity": settings.integrity or None,
            "crossorigin": settings.crossorigin or None,
            "defer": settings.defer,
            "csp": use_csp,
        }

    resolved_source = settings.resolve_source(source=source, url=url)
    if resolved_source == "none":
        return {}

    if resolved_source == "cdn":
        return {
            "source": "cdn",
            "url": settings.cdn_url(csp=use_csp),
            "integrity": settings.integrity or None,
            "crossorigin": settings.crossorigin or None,
            "defer": settings.defer,
            "csp": use_csp,
        }

    bundle = _resolve_bundle(settings, use_csp)
    if not bundle:
        return {}
    return {"source": "bundle", **bundle, "csp": use_csp}


def render_alpine_script(asset: dict[str, Any]) -> SafeString:
    """Render a resolved asset descriptor as a single ``<script>`` tag."""
    url = asset.get("url")
    if not url:
        return mark_safe("")
    attrs = []
    if asset.get("defer"):
        attrs.append(mark_safe(" defer"))
    if asset.get("integrity"):
        attrs.append(format_html(' integrity="{}"', asset["integrity"]))
    if asset.get("crossorigin"):
        attrs.append(format_html(' crossorigin="{}"', asset["crossorigin"]))
    extra = mark_safe("".join(str(a) for a in attrs))
    return format_html('<script src="{}"{}></script>', url, extra)


def alpine_script_for(
    source: str | None = None,
    url: str | None = None,
    csp: bool | None = None,
) -> SafeString:
    """Convenience helper: resolve and render in one call."""
    asset = resolve_alpine_assets(source=source, url=url, csp=csp)
    if not asset:
        return mark_safe("")
    return render_alpine_script(asset)


__all__ = [
    "alpine_script_for",
    "render_alpine_script",
    "resolve_alpine_assets",
]
