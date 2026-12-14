"""Tests for SkeletonResolver, fusion_page_skeleton tag, and FUSION_SKELETON."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parent.parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


# ── SkeletonEntry ──────────────────────────────────────────────────────


class TestSkeletonEntry:
    def test_defaults(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonEntry

        e = SkeletonEntry(variant="card", component_path="blocks/card.html")
        assert e.variant == "card"
        assert e.component_path == "blocks/card.html"
        assert e.props == {}
        assert e.skeleton_config == {}
        assert e.order == 0

    def test_custom_values(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonEntry

        e = SkeletonEntry(
            variant="hero-section",
            component_path="blocks/hero.html",
            props={"key": "val"},
            order=3,
        )
        assert e.order == 3
        assert e.props == {"key": "val"}


# ── SkeletonResolver ───────────────────────────────────────────────────


class TestSkeletonResolver:
    def test_constructor_without_django(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        r = SkeletonResolver()
        assert r is not None
        # Without Django settings, defaults to disabled
        assert r._cfg["ENABLED"] is False

    def test_disabled_returns_empty_list(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        r = SkeletonResolver()
        result = r.resolve_page_skeleton("pages/home.html")
        assert result == []

    def test_component_variant_resolution(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        r = SkeletonResolver()
        # Should resolve hero → hero-section via naming convention
        variant = r.resolve_component_variant("blocks/hero.html")
        assert variant == "hero-section"

    def test_unknown_component_defaults_to_line(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        r = SkeletonResolver()
        variant = r.resolve_component_variant("blocks/mystery.html")
        assert variant == "line"

    def test_to_json_serialises_entries(self):
        from django_fusion.fragments.skeleton.resolver import (
            SkeletonEntry,
            SkeletonResolver,
        )
        r = SkeletonResolver()
        entries = [
            SkeletonEntry(variant="hero-section", component_path="blocks/hero.html", order=0),
            SkeletonEntry(variant="card", component_path="components/card.html", order=1),
        ]
        payload = r.to_json(entries)
        assert "skeletons" in payload
        assert len(payload["skeletons"]) == 2
        assert payload["skeletons"][0]["variant"] == "hero-section"
        assert payload["skeletons"][0]["order"] == 0

    def test_normalise_path_adds_html(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        assert SkeletonResolver._normalise_path("pages/home") == "pages/home.html"

    def test_normalise_path_strips_leading_slash(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        assert SkeletonResolver._normalise_path("/pages/home.html") == "pages/home.html"


# ── FUSION_SKELETON settings ───────────────────────────────────────────


class TestSkeletonOptions:
    def test_defaults(self):
        from django_fusion.config.skeleton import SkeletonOptions
        opts = SkeletonOptions()
        assert opts.enabled is False
        assert opts.first_paint_skeleton is True
        assert opts.htmx_skeleton is True
        assert opts.allowed_skeleton_variants == []
        assert opts.reduced_motion_mode == "prefers"
        assert opts.animation_duration == "1.4s"
        assert opts.skeleton_css_path is None

    def test_frozen(self):
        from django_fusion.config.skeleton import SkeletonOptions
        opts = SkeletonOptions()
        with pytest.raises(Exception):  # noqa: B017
            opts.enabled = True  # type: ignore[misc]


# ── Template tag (import check) ────────────────────────────────────────


class TestFusionSkeletonTag:
    def test_tag_importable(self):
        from django_fusion.comp.tags.fusion_skeleton import fusion_page_skeleton
        assert callable(fusion_page_skeleton)

    def test_empty_template_path_returns_empty(self):
        from django_fusion.comp.tags.fusion_skeleton import fusion_page_skeleton
        result = fusion_page_skeleton(template_path="")
        assert result == ""


# ── Skeleton package exports ───────────────────────────────────────────


class TestSkeletonPackageExports:
    def test_skeleton_entry_exported(self):
        from django_fusion.fragments.skeleton import SkeletonEntry, SkeletonResolver
        assert SkeletonEntry is not None
        assert SkeletonResolver is not None


# ── Cache warming (Phase 6.2) ───────────────────────────────────────────


class TestSkeletonResolverCache:
    def test_cache_disabled_by_default(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        r = SkeletonResolver()
        # Cache backend should be Django (default) but ENABLED=False so no caching happens
        assert r._cache is not None

    def test_warm_cache_returns_counts(self):
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        r = SkeletonResolver()
        result = r.warm_cache([])
        assert result == {"warmed": 0, "skipped": 0}
        # Should work even without Django configured


# ── Metrics (Phase 6.1) ─────────────────────────────────────────────────


class TestSkeletonMetrics:
    def test_metrics_defaults(self):
        from django_fusion.fragments.skeleton.metrics import SkeletonMetrics
        m = SkeletonMetrics(
            page_path="pages/home.html",
            skeleton_count=5,
            skeleton_render_ms=12.5,
            first_contentful_skeleton_ms=1.2,
        )
        assert m.page_path == "pages/home.html"
        assert m.skeleton_count == 5
        assert m.skeleton_render_ms == 12.5
        assert m.first_contentful_skeleton_ms == 1.2
        assert m.cache_hit is False

    def test_metrics_to_dict(self):
        from django_fusion.fragments.skeleton.metrics import SkeletonMetrics
        m = SkeletonMetrics(
            page_path="pages/home.html",
            skeleton_count=3,
            skeleton_render_ms=10.0,
            first_contentful_skeleton_ms=0.5,
            cache_hit=True,
        )
        d = m.to_dict()
        assert d["page_path"] == "pages/home.html"
        assert d["skeleton_count"] == 3
        assert d["skeleton_render_ms"] == 10.0
        assert d["first_contentful_skeleton_ms"] == 0.5
        assert d["cache_hit"] is True
        assert "timestamp" in d

    def test_collector_basic(self):
        from django_fusion.fragments.skeleton.metrics import SkeletonMetricsCollector
        collector = SkeletonMetricsCollector()
        metrics = collector.collect(
            page_path="pages/test.html",
            skeleton_entries=[{}, {}],
            render_start_ns=0,
        )
        assert metrics.skeleton_count == 2
        assert metrics.skeleton_render_ms >= 0


# ── Middleware exports ──────────────────────────────────────────────────


class TestSkeletonMiddlewareExports:
    def test_metrics_middleware_importable(self):
        from django_fusion.fragments.skeleton.middleware import SkeletonMetricsMiddleware
        assert callable(SkeletonMetricsMiddleware)

    def test_warmup_middleware_importable(self):
        from django_fusion.fragments.skeleton.middleware import SkeletonCacheWarmupMiddleware
        assert callable(SkeletonCacheWarmupMiddleware)

    def test_warm_on_startup_importable(self):
        from django_fusion.fragments.skeleton.middleware import warm_skeleton_cache_on_startup
        assert callable(warm_skeleton_cache_on_startup)
