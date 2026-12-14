"""django_fusion.fragments.skeleton — skeleton-variant resolution."""

from django_fusion.fragments.skeleton.resolver import SkeletonEntry, SkeletonResolver
from django_fusion.fragments.skeleton.metrics import SkeletonMetrics, SkeletonMetricsCollector, collect_skeleton_metrics
from django_fusion.fragments.skeleton.middleware import (
    SkeletonMetricsMiddleware,
    SkeletonCacheWarmupMiddleware,
    warm_skeleton_cache_on_startup,
)

__all__ = [
    "SkeletonEntry",
    "SkeletonResolver",
    "SkeletonMetrics",
    "SkeletonMetricsCollector",
    "collect_skeleton_metrics",
    "SkeletonMetricsMiddleware",
    "SkeletonCacheWarmupMiddleware",
    "warm_skeleton_cache_on_startup",
]
