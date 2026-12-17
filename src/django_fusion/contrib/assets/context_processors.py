"""Context processor that injects Fusion asset stacks into every template context.

Usage::

    TEMPLATES[0]["OPTIONS"]["context_processors"].append(
        "django_fusion.contrib.assets.context_processors.fusion_assets_context"
    )

Then in templates (base.html)::

    <head>
        {% asset_stack_top %}
    </head>
    <body>
        ...
        {% asset_stack_bottom %}
    </body>

This requires ``FUSION_ASSETS_AUTO_INJECT = True`` (default) and
``FUSION_DEFAULT_STACKS`` to be configured.
"""

from django_fusion.config.assets import get_assets_auto_inject_setting, get_default_stacks_setting


def fusion_assets_context(request):
    """Return a ``fusion_assets`` dict for template use.

    Injects the default stacks when ``FUSION_ASSETS_AUTO_INJECT`` is True.
    The template tags `{% asset_stack_top %}` and `{% asset_stack_bottom %}`
    will automatically use these stacks if no explicit `{% asset_stack %}` tag
    was used in the template.

    Returns:
        Dict with 'default_stacks' key containing list of stack names,
        or empty dict if auto-inject is disabled.
    """
    if not get_assets_auto_inject_setting():
        return {}

    default_stacks = get_default_stacks_setting()
    if not default_stacks:
        return {}

    return {
        "fusion_assets": {
            "default_stacks": default_stacks,
        }
    }