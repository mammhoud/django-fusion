"""Dev-only ``{% fusion_hints %}`` template tag.

Renders nothing unless ``DEBUG`` is on and ``FUSION_DEV_HINTS=True``.
"""

from __future__ import annotations

from django import template
from django.conf import settings
from django.utils.safestring import SafeString

from django_fusion.comp.tags.components import register

register = register


@register.simple_tag
def fusion_hints(context: template.Context) -> SafeString:
    """Emit a dev-only collapsible block listing guide recipes."""
    debug = bool(getattr(settings, "DEBUG", False))
    dev_hints = bool(getattr(settings, "FUSION_DEV_HINTS", False))
    if not debug or not dev_hints:
        from django.utils.safestring import mark_safe

        return mark_safe("")

    try:
        from django_fusion.guide import GuideIndex

        index = GuideIndex()
        ids = [recipe.id for recipe in index.all()]
    except Exception:  # noqa: BLE001
        ids = []
    body = "".join(f"<li>{id}</li>" for id in ids)
    return mark_safe(
        f'<details id="fusion-hints"><summary>fusion guide hints</summary><ul>{body}</ul></details>'
    )
