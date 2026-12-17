"""SkeletonResolver — resolves skeleton placeholders for page components.

Consumes the analyzer's scanner/parser/variant-resolution pipeline and
produces ordered :class:`SkeletonEntry` lists ready for serialisation
to the frontend.

Usage from views / template tags::

    from django_fusion.fragments.skeleton.resolver import SkeletonResolver

    resolver = SkeletonResolver()
    entries = resolver.resolve_page_skeleton("pages/home.html")
    json_payload = resolver.to_json(entries)
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django_fusion.fragments.analyzer.parser import parse_template
from django_fusion.fragments.analyzer.scanner import scan
from django_fusion.fragments.analyzer.schemas import Component
from django_fusion.fragments.analyzer.skeleton_view import (
    _resolve_skeleton_variant,
    _get_analyzer_options,
)

logger = logging.getLogger(__name__)


@dataclass
class SkeletonEntry:
    """One skeleton placeholder for a single component on a page."""

    variant: str
    component_path: str
    props: dict[str, Any] = field(default_factory=dict)
    skeleton_config: dict[str, Any] = field(default_factory=dict)
    order: int = 0


class SkeletonResolver:
    """Resolves which skeleton variant to show for each component on a page.

    Configuration is read from ``FUSION_ANALYZER`` (the same settings
    used by :class:`~django_fusion.fragments.analyzer.skeleton_view.SkeletonManifestView`).
    Supports optional Redis/django/filesystem caching via ``FUSION_SKELETON`` settings.
    """

    def __init__(self):
        self._cfg = _get_analyzer_options()
        self._skeleton_opts = self._get_skeleton_options()
        self._cache = self._get_cache_backend()

    # ── public API ──────────────────────────────────────────────

    def resolve_page_skeleton(self, page_path: str) -> list[SkeletonEntry]:
        """Return ordered skeleton entries for *page_path*.

        *page_path* is a Django template path (e.g. ``"pages/home.html"``).
        The resolver scans ``TEMPLATES_DIRS``, parses the matching
        template, and resolves a skeleton variant for every ``{% comp %}``
        it contains.

        Uses cache when ``FUSION_SKELETON.CACHE_BACKEND`` is configured.
        """
        if not self._cfg["ENABLED"]:
            return []

        normalised = self._normalise_path(page_path)

        # Try cache first
        cache_key = self._make_cache_key(normalised)
        cached = self._cache_get(cache_key)
        if cached is not None:
            logger.debug("Skeleton cache hit: %s", normalised)
            return [SkeletonEntry(**e) for e in cached]

        matched = self._find_template(normalised)
        if matched is None:
            return []

        parsed = parse_template(matched.content)

        auto_detect = bool(self._cfg["SKELETON_AUTO_DETECT"])
        default_variant = str(self._cfg["SKELETON_DEFAULT_VARIANT"])

        entries: list[SkeletonEntry] = []
        seen: set[str] = set()

        for idx, usage in enumerate(parsed.comps):
            if usage.path in seen:
                continue
            seen.add(usage.path)

            comp = Component(
                name=usage.path,
                path=usage.path,
                skeleton=usage.skeleton,
                skeleton_config=usage.skeleton_config,
            )
            variant = _resolve_skeleton_variant(
                comp,
                auto_detect=auto_detect,
                default_variant=default_variant,
            )
            entries.append(
                SkeletonEntry(
                    variant=variant,
                    component_path=usage.path,
                    props=usage.kwargs or {},
                    skeleton_config=usage.skeleton_config or {},
                    order=idx,
                )
            )

        # Cache the result
        self._cache_set(cache_key, [e.__dict__ for e in entries])
        logger.debug("Skeleton cached: %s", normalised)

        return entries

    def to_json(self, entries: list[SkeletonEntry]) -> dict[str, Any]:
        """Serialise skeleton entries for embedding as a ``<script>`` block."""
        return {
            "skeletons": [
                {
                    "variant": e.variant,
                    "component": e.component_path,
                    "order": e.order,
                    "props": e.props,
                    "skeleton_config": e.skeleton_config,
                }
                for e in entries
            ]
        }

    def resolve_component_variant(self, component_path: str) -> str:
        """Resolve the skeleton variant for a single component by its path."""
        comp = Component(name=component_path, path=component_path)
        return _resolve_skeleton_variant(
            comp,
            auto_detect=bool(self._cfg["SKELETON_AUTO_DETECT"]),
            default_variant=str(self._cfg["SKELETON_DEFAULT_VARIANT"]),
        )

    # ── Cache warming (Phase 6.2) ────────────────────────────────

    def warm_cache(self, page_paths: list[str]) -> dict[str, int]:
        """Pre-compute and cache skeleton manifests for multiple pages.

        Args:
            page_paths: List of template paths to warm.

        Returns:
            Dict with 'warmed' and 'skipped' counts.
        """
        if not self._cache:
            return {"warmed": 0, "skipped": 0, "reason": "no_cache_backend"}

        warmed = 0
        skipped = 0
        for path in page_paths:
            normalised = self._normalise_path(path)
            cache_key = self._make_cache_key(normalised)
            if self._cache_get(cache_key) is not None:
                skipped += 1
                continue
            self.resolve_page_skeleton(normalised)
            warmed += 1

        logger.info("Skeleton cache warmed: %d pages, %d skipped", warmed, skipped)
        return {"warmed": warmed, "skipped": skipped}

    def warm_all_cache(self) -> dict[str, int]:
        """Warm cache for all discoverable templates."""
        scanned = scan(depth=3, filters={})
        page_paths = [sf.relative_path for sf in scanned]
        return self.warm_cache(page_paths)

    # ── internal ────────────────────────────────────────────────

    @staticmethod
    def _normalise_path(page_path: str) -> str:
        p = page_path.lstrip("/")
        if not p.endswith(".html"):
            p += ".html" if "." not in p else ""
        return p

    @staticmethod
    def _find_template(normalised: str):
        """Find a template using Django's template loaders (respects APP_DIRS)."""
        try:
            from django.template import engines
            from django.template.exceptions import TemplateDoesNotExist

            engine = engines["django"]
            template = engine.get_template(normalised)
            # Read the template source from the origin file
            origin_name = template.origin.name
            with open(origin_name, encoding="utf-8", errors="ignore") as f:
                content = f.read()
            from django_fusion.fragments.analyzer.scanner import ScannedFile
            return ScannedFile(
                path=Path(origin_name),
                relative_path=normalised,
                content=content,
            )
        except TemplateDoesNotExist:
            pass
        except Exception:
            # Fall back to scanner-based lookup if template loaders fail
            pass

        # Fallback: scanner-based lookup (TEMPLATES_DIRS only)
        scanned = scan(depth=3, filters={})
        for sf in scanned:
            if sf.relative_path == normalised:
                return sf

        # Stem fallback — only when exactly one match
        target_stem = Path(normalised).stem.lower()
        stem_matches = [sf for sf in scanned if sf.path.stem.lower() == target_stem]
        if len(stem_matches) == 1:
            return stem_matches[0]

        return None

    def _get_skeleton_options(self) -> dict[str, Any]:
        """Get FUSION_SKELETON settings with defaults."""
        defaults: dict[str, Any] = {
            "CACHE_BACKEND": "django",
            "CACHE_KEY_PREFIX": "fusion:skeleton:",
            "CACHE_TTL": 3600,
            "WARM_CACHE_ON_STARTUP": False,
        }
        try:
            from django.conf import settings
            raw = getattr(settings, "FUSION_SKELETON", None) or {}
            return {**defaults, **{k: v for k, v in raw.items() if k in defaults}}
        except Exception:
            return defaults

    def _get_cache_backend(self):
        """Return a cache backend instance based on settings."""
        backend = self._skeleton_opts.get("CACHE_BACKEND", "django")
        prefix = self._skeleton_opts.get("CACHE_KEY_PREFIX", "fusion:skeleton:")
        ttl = self._skeleton_opts.get("CACHE_TTL", 3600)

        if backend == "redis":
            return _RedisCache(prefix, ttl)
        elif backend == "filesystem":
            return _FilesystemCache(prefix, ttl)
        else:
            return _DjangoCache(prefix, ttl)

    def _make_cache_key(self, normalised_path: str) -> str:
        """Generate a stable cache key for a page path."""
        # Include analyzer config in key so changes invalidate cache
        config_hash = hashlib.md5(
            json.dumps({
                "auto_detect": self._cfg.get("SKELETON_AUTO_DETECT"),
                "default_variant": self._cfg.get("SKELETON_DEFAULT_VARIANT"),
            }, sort_keys=True).encode()
        ).hexdigest()[:8]
        return f"{self._skeleton_opts.get('CACHE_KEY_PREFIX', 'fusion:skeleton:')}{config_hash}:{normalised_path}"

    def _cache_get(self, key: str) -> list[dict[str, Any]] | None:
        if not self._cache:
            return None
        try:
            return self._cache.get(key)
        except Exception as e:
            logger.warning("Skeleton cache get failed: %s", e)
            return None

    def _cache_set(self, key: str, value: list[dict[str, Any]]) -> None:
        if not self._cache:
            return
        try:
            self._cache.set(key, value)
        except Exception as e:
            logger.warning("Skeleton cache set failed: %s", e)


# ── Cache backend implementations ────────────────────────────────


class _DjangoCache:
    """Django cache framework backend."""

    def __init__(self, prefix: str, ttl: int):
        self.prefix = prefix
        self.ttl = ttl

    def get(self, key: str) -> list[dict[str, Any]] | None:
        from django.core.cache import cache
        return cache.get(key)

    def set(self, key: str, value: list[dict[str, Any]]) -> None:
        from django.core.cache import cache
        cache.set(key, value, self.ttl)


class _RedisCache:
    """Direct Redis backend (requires redis-py)."""

    def __init__(self, prefix: str, ttl: int):
        self.prefix = prefix
        self.ttl = ttl
        self._client = None

    def _get_client(self):
        if self._client is None:
            import redis
            from django.conf import settings
            url = getattr(settings, "REDIS_URL", "redis://localhost:6379/1")
            self._client = redis.from_url(url, decode_responses=True)
        return self._client

    def get(self, key: str) -> list[dict[str, Any]] | None:
        try:
            client = self._get_client()
            data = client.get(key)
            if data:
                return json.loads(data)
        except Exception:
            pass
        return None

    def set(self, key: str, value: list[dict[str, Any]]) -> None:
        try:
            client = self._get_client()
            client.setex(key, self.ttl, json.dumps(value, default=str))
        except Exception:
            pass


class _FilesystemCache:
    """Filesystem-based cache (no external deps)."""

    def __init__(self, prefix: str, ttl: int):
        self.prefix = prefix
        self.ttl = ttl
        from django.conf import settings
        self.cache_dir = Path(getattr(settings, "BASE_DIR", ".")) / ".fusion_skeleton_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_file(self, key: str) -> Path:
        # Sanitize key for filesystem
        safe_key = key.replace(":", "_").replace("/", "_")
        return self.cache_dir / f"{safe_key}.json"

    def get(self, key: str) -> list[dict[str, Any]] | None:
        import time
        path = self._cache_file(key)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text())
            # Check TTL
            if time.time() - data.get("_cached_at", 0) > self.ttl:
                path.unlink(missing_ok=True)
                return None
            return data.get("value")
        except Exception:
            return None

    def set(self, key: str, value: list[dict[str, Any]]) -> None:
        import time
        path = self._cache_file(key)
        try:
            path.write_text(json.dumps({"value": value, "_cached_at": time.time()}))
        except Exception:
            pass
