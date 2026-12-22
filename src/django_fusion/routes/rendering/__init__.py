"""Rendering helpers for django-fusion routes.

Canonical Fusion Approach resolution (:mod:`approach`), the legacy render-mode
shim (:mod:`render_mode`), response builders (:mod:`renderers`), the
session/codec helpers (:mod:`session`), template resolution (:mod:`template_resolver`),
the function-view dual-mode decorator (:mod:`decorators`), and the data-approach
pipeline (:mod:`data`).
"""

from __future__ import annotations

from django_fusion.routes.rendering.approach import (
    APPROACH_DATA,
    APPROACH_MIXED,
    APPROACH_RENDER,
    coerce_approach,
    header_approach,
    negotiate_mixed,
    resolve_approach,
    resolve_approach_setting,
    route_approach,
    session_approach,
)
from django_fusion.routes.rendering.data import (
    DataLoader,
    DataPayload,
    default_loader,
)
from django_fusion.routes.rendering.decorators import dual_mode, fusion_view
from django_fusion.routes.rendering.render_mode import (
    header_render_first,
    resolve_render_first,
    session_render_first,
    header_render_mode,
    session_render_mode,
    route_render_mode,
    resolve_render_mode,
    resolve_render_mode_setting,
    resolve_render_first_setting,
)
from django_fusion.routes.rendering.renderers import (
    FusionJSONEncoder,
    FusionJSONRenderer,
    fusion_json_response,
)
from django_fusion.routes.rendering.session import (
    CODEC_VERSION,
    FusionCodec,
    SESSION_KEY,
)

__all__ = [
    "APPROACH_DATA",
    "APPROACH_MIXED",
    "APPROACH_RENDER",
    "CODEC_VERSION",
    "DataLoader",
    "DataPayload",
    "FusionCodec",
    "FusionJSONEncoder",
    "FusionJSONRenderer",
    "SESSION_KEY",
    "coerce_approach",
    "default_loader",
    "dual_mode",
    "fusion_json_response",
    "fusion_view",
    "header_approach",
    "header_render_first",
    "header_render_mode",
    "negotiate_mixed",
    "resolve_approach",
    "resolve_approach_setting",
    "resolve_render_first",
    "resolve_render_mode",
    "resolve_render_mode_setting",
    "resolve_render_first_setting",
    "route_approach",
    "session_approach",
    "session_render_first",
    "session_render_mode",
]
