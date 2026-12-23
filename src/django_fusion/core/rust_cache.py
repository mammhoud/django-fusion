"""Python wrapper for Rust response cache control (PL-011).

Provides a high-level interface to the Rust server's bounded short-circuit
response cache. All operations delegate to the PyO3 bindings in
`django_fusion_rust_server`.
"""

from __future__ import annotations

from typing import Any

from django_fusion.core.asgi_server import get_rust_server_metrics, is_rust_server_available


class RustCacheUnavailableError(RuntimeError):
    """Raised when the Rust server or cache functions are not available."""


def _load_rust_module():
    if not is_rust_server_available():
        raise RustCacheUnavailableError(
            "Rust cache requires the compiled 'django_fusion_rust_server' "
            "extension (install the django-fusion[rust-server] extra and build "
            "the wheel)."
        )
    try:
        import django_fusion_rust_server as rust
        return rust
    except ImportError as exc:
        raise RustCacheUnavailableError(str(exc)) from exc


def _get_active_state() -> Any:
    """Get the active Rust ServerState from the most recent launch."""
    metrics = get_rust_server_metrics()
    if metrics is None:
        raise RustCacheUnavailableError(
            "No active Rust server state. Launch the Rust server first with "
            "`launch(use_rust=True)`."
        )
    from django_fusion.core.asgi_server import _ACTIVE_RUST_STATE
    return _ACTIVE_RUST_STATE


def set_cache_ttl(seconds: int) -> None:
    """Set the default TTL for cached responses (in seconds).

    This recreates the cache with the new TTL, clearing existing entries.
    """
    rust = _load_rust_module()
    state = _get_active_state()
    rust.cache_set_ttl(state, seconds)


def set_cache_max_entries(max_entries: int) -> None:
    """Set the maximum number of cache entries.

    If the new limit is lower than current entries, LRU eviction occurs.
    """
    rust = _load_rust_module()
    state = _get_active_state()
    rust.cache_set_max_entries(state, max_entries)


def invalidate_cache(pattern: str) -> int:
    """Invalidate cache entries matching a pattern (substring match on key).

    Args:
        pattern: Substring to match against cache keys (format: "METHOD|path|query_hash")

    Returns:
        Number of entries removed.
    """
    rust = _load_rust_module()
    state = _get_active_state()
    return rust.cache_invalidate(state, pattern)


def invalidate_path(path: str) -> int:
    """Invalidate all cache entries for a specific path (any method/query)."""
    # Keys are formatted as "METHOD|path|query_hash"
    return invalidate_cache(f"|{path}|")


def get_cache_stats() -> dict[str, Any]:
    """Get cache statistics: entries, hits, misses, evictions."""
    rust = _load_rust_module()
    state = _get_active_state()
    stats_obj = rust.cache_stats(state)
    return {
        "entries": stats_obj.get("entries", 0),
        "hits": stats_obj.get("hits", 0),
        "misses": stats_obj.get("misses", 0),
        "evictions": stats_obj.get("evictions", 0),
    }


def is_cache_healthy() -> bool:
    """Check if the Rust cache is responsive (not evicting excessively)."""
    stats = get_cache_stats()
    # Healthy if miss rate is reasonable and evictions aren't too frequent
    total = stats["hits"] + stats["misses"]
    if total == 0:
        return True
    miss_rate = stats["misses"] / total
    eviction_rate = stats["evictions"] / max(stats["entries"], 1)
    return miss_rate < 0.9 and eviction_rate < 0.5


__all__ = [
    "RustCacheUnavailableError",
    "set_cache_ttl",
    "set_cache_max_entries",
    "invalidate_cache",
    "invalidate_path",
    "get_cache_stats",
    "is_cache_healthy",
]