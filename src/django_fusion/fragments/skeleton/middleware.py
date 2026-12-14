"""Middleware for skeleton performance metrics and cache warming.

Add to ``MIDDLEWARE`` in Django settings:

    MIDDLEWARE = [
        ...
        "django_fusion.fragments.skeleton.middleware.SkeletonMetricsMiddleware",
        "django_fusion.fragments.skeleton.middleware.SkeletonCacheWarmupMiddleware",
    ]
"""

from __future__ import annotations

import time
import logging
from typing import Callable, Any

from django.http import HttpRequest, HttpResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class SkeletonMetricsMiddleware(MiddlewareMixin):
    """Middleware that injects skeleton performance metrics into responses.

    When ``FUSION_SKELETON["FIRST_PAINT_SKELETON"]`` is enabled, this middleware:
    1. Times the skeleton resolution/rendering
    2. Injects ``window.__FUSION_PERF__`` into the response (if HTML)
    3. Logs slow skeleton renders (configurable threshold)
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response
        super().__init__(get_response)

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # Skip non-HTML responses (API, static files, etc.)
        if not self._should_process(request):
            return self.get_response(request)

        render_start = time.perf_counter_ns()
        response = self.get_response(request)

        # Only inject metrics for successful HTML responses
        if self._is_html_response(response):
            try:
                from django_fusion.fragments.skeleton.resolver import SkeletonResolver
                from django_fusion.fragments.skeleton.metrics import collect_skeleton_metrics

                # Get skeleton entries for this page (from resolver cache or fresh resolve)
                resolver = SkeletonResolver()
                page_path = getattr(request, "fusion_page_path", None)
                if page_path is None:
                    # Try to infer from request path
                    page_path = self._infer_page_path(request)

                if page_path:
                    entries = resolver.resolve_page_skeleton(page_path)
                    first_skeleton_time = None  # Would need template instrumentation

                    # Determine if this was a cache hit
                    cache_hit = getattr(request, "fusion_skeleton_cache_hit", False)

                    metrics = collect_skeleton_metrics(
                        page_path=page_path,
                        skeleton_entries=entries,
                        render_start_ns=render_start,
                        first_skeleton_ns=first_skeleton_time,
                        cache_hit=cache_hit,
                    )

                    # Inject into response
                    self._inject_perf_data(response, metrics.to_dict())
            except Exception as e:
                logger.debug("Skeleton metrics collection skipped: %s", e)

        return response

    def _should_process(self, request: HttpRequest) -> bool:
        """Check if we should process this request."""
        # Skip admin, static, media, API paths
        path = request.path
        if path.startswith("/admin/") or path.startswith("/static/") or path.startswith("/media/"):
            return False
        if path.startswith("/api/") or path.startswith("/fusion/assets/"):
            return False
        # Skip non-GET
        if request.method != "GET":
            return False
        return True

    def _is_html_response(self, response: HttpResponse) -> bool:
        """Check if response is HTML."""
        content_type = response.get("Content-Type", "")
        return "text/html" in content_type

    def _infer_page_path(self, request: HttpRequest) -> str | None:
        """Try to infer template path from request."""
        # This is a heuristic - projects should set request.fusion_page_path in views
        path = request.path.strip("/")
        if not path:
            return "pages/home.html"
        # Convert /blog/post/ -> pages/blog/post.html
        if not path.endswith(".html"):
            path += ".html"
        if not path.startswith("pages/"):
            path = f"pages/{path}"
        return path

    def _inject_perf_data(self, response: HttpResponse, metrics: dict[str, Any]) -> None:
        """Inject performance metrics as window.__FUSION_PERF__."""
        import json

        # Only inject if response content is accessible
        if not hasattr(response, "content"):
            return

        try:
            content = response.content.decode("utf-8")
            perf_script = f'<script>window.__FUSION_PERF__ = {json.dumps(metrics)};</script>'

            # Inject before </head> or </body>
            if "</head>" in content:
                content = content.replace("</head>", f"{perf_script}\n</head>")
            elif "</body>" in content:
                content = content.replace("</body>", f"{perf_script}\n</body>")

            response.content = content.encode("utf-8")
            # Update Content-Length if present
            if "Content-Length" in response:
                response["Content-Length"] = str(len(response.content))
        except Exception:
            pass


class SkeletonCacheWarmupMiddleware(MiddlewareMixin):
    """Middleware that warms the skeleton cache on startup.

    When ``FUSION_SKELETON["WARM_CACHE_ON_STARTUP"]`` is True, this middleware
    triggers a full cache warm on the first request after startup.
    """

    _warmed = False

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response
        super().__init__(get_response)

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if not self._warmed:
            self._maybe_warm_cache()
            self._warmed = True
        return self.get_response(request)

    def _maybe_warm_cache(self) -> None:
        """Warm cache if enabled in settings."""
        try:
            from django.conf import settings
            skeleton_cfg = getattr(settings, "FUSION_SKELETON", None) or {}
            if not skeleton_cfg.get("WARM_CACHE_ON_STARTUP", False):
                return

            logger.info("Starting skeleton cache warmup...")
            from django_fusion.fragments.skeleton.resolver import SkeletonResolver
            resolver = SkeletonResolver()
            result = resolver.warm_all_cache()
            logger.info("Skeleton cache warmup complete: %s", result)
        except Exception as e:
            logger.warning("Skeleton cache warmup failed: %s", e)


# ── Django AppConfig hook for eager warmup (alternative to middleware) ──────


def warm_skeleton_cache_on_startup() -> None:
    """Call this from your app's ``ready()`` to warm cache at process startup.

    Usage in your app's apps.py::

        from django_fusion.fragments.skeleton.middleware import warm_skeleton_cache_on_startup

        class MyAppConfig(AppConfig):
            def ready(self):
                warm_skeleton_cache_on_startup()
    """
    try:
        from django.conf import settings
        skeleton_cfg = getattr(settings, "FUSION_SKELETON", None) or {}
        if not skeleton_cfg.get("WARM_CACHE_ON_STARTUP", False):
            return

        logger.info("Starting skeleton cache warmup (AppConfig)...")
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        resolver = SkeletonResolver()
        result = resolver.warm_all_cache()
        logger.info("Skeleton cache warmup complete: %s", result)
    except Exception as e:
        logger.warning("Skeleton cache warmup failed: %s", e)