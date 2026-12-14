"""Skeleton performance metrics collection for RUM.

Collects skeleton render timing and exposes via ``window.__FUSION_PERF__``
for Real User Monitoring.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SkeletonMetrics:
    """Per-page skeleton performance metrics.

    Collected by middleware for every page render.
    """

    page_path: str
    skeleton_count: int
    skeleton_render_ms: float
    first_contentful_skeleton_ms: float
    cache_hit: bool = False
    timestamp: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "page_path": self.page_path,
            "skeleton_count": self.skeleton_count,
            "skeleton_render_ms": round(self.skeleton_render_ms, 2),
            "first_contentful_skeleton_ms": round(self.first_contentful_skeleton_ms, 2),
            "cache_hit": self.cache_hit,
            "timestamp": self.timestamp,
        }


class SkeletonMetricsCollector:
    """Collects and aggregates skeleton performance metrics.

    Usage in middleware:
        collector = SkeletonMetricsCollector()
        metrics = collector.collect(request.path, entries, render_start_time)
        request.fusion_skeleton_metrics = metrics
    """

    def __init__(self):
        self._enabled = True

    def collect(
        self,
        page_path: str,
        skeleton_entries: list[Any],
        render_start_ns: int,
        first_skeleton_ns: int | None = None,
        cache_hit: bool = False,
    ) -> SkeletonMetrics:
        """Collect metrics for a page render."""
        if not self._enabled:
            return SkeletonMetrics(
                page_path=page_path,
                skeleton_count=0,
                skeleton_render_ms=0,
                first_contentful_skeleton_ms=0,
                cache_hit=cache_hit,
            )

        render_end_ns = time.perf_counter_ns()
        skeleton_render_ms = (render_end_ns - render_start_ns) / 1_000_000

        first_skeleton_ms = 0.0
        if first_skeleton_ns:
            first_skeleton_ms = (first_skeleton_ns - render_start_ns) / 1_000_000
        elif skeleton_entries:
            # Fallback: assume first skeleton at ~5% of render time
            first_skeleton_ms = skeleton_render_ms * 0.05

        return SkeletonMetrics(
            page_path=page_path,
            skeleton_count=len(skeleton_entries),
            skeleton_render_ms=skeleton_render_ms,
            first_contentful_skeleton_ms=first_skeleton_ms,
            cache_hit=cache_hit,
        )

    def enable(self):
        self._enabled = True

    def disable(self):
        self._enabled = False


# Global collector instance
_collector: SkeletonMetricsCollector | None = None


def get_metrics_collector() -> SkeletonMetricsCollector:
    """Return the global metrics collector (singleton)."""
    global _collector
    if _collector is None:
        _collector = SkeletonMetricsCollector()
    return _collector


def collect_skeleton_metrics(
    page_path: str,
    skeleton_entries: list[Any],
    render_start_ns: int,
    first_skeleton_ns: int | None = None,
    cache_hit: bool = False,
) -> SkeletonMetrics:
    """Convenience function to collect metrics via global collector."""
    return get_metrics_collector().collect(
        page_path, skeleton_entries, render_start_ns, first_skeleton_ns, cache_hit
    )