# Component template tags package
# Defines a shared Library so that {% load components %} exposes all
# component-related tags (table, pagination, search, form, modal,
# breadcrumbs, navigation, menu, etc.) while each submodule remains
# individually importable.
from __future__ import annotations

from django import template

# Shared Library instance for all component tags.
register = template.Library()

# Import submodules for side-effect registration.  The shared ``register``
# is imported by each submodule so all tags end up in one library.
from django_fusion.comp.tags.tags import asset, block, prop, slot, var
from django_fusion.comp.tags import components as _components  # noqa: F401, E402
from django_fusion.comp.tags.components.breadcrumbs import breadcrumbs  # noqa: F401
from django_fusion.comp.tags.components.form import form  # noqa: F401
from django_fusion.comp.tags.components.modal import generate_modal, modal_link  # noqa: F401
from django_fusion.comp.tags.components.pagination import fragment_pagination, pagination  # noqa: F401
from django_fusion.comp.tags.components.search import search  # noqa: F401
from django_fusion.comp.tags.components.hints import fusion_hints  # noqa: F401
from django_fusion.comp.tags.components.htmx import (  # noqa: F401
    action, htmx_assets, htmx_config, htmx_csrf, hx_confirm, hx_delete, hx_disabled,
    hx_get, hx_headers, hx_include, hx_indicator, hx_on, hx_post, hx_prompt, hx_put,
    hx_swap, hx_target, hx_trigger, hx_vals,
)
from django_fusion.comp.tags.components.interactive import (  # noqa: F401
    htmx_url, interactive, interactive_assets, interactive_config, json_attr,
)
from django_fusion.comp.tags.components.table import generate_table, generate_table_rows, table  # noqa: F401

__all__ = [
    "register",
    # Core comp tags (kept here for backwards compatibility)
    "asset",
    "block",
    "prop",
    "slot",
    "var",
    # Component inclusion tags / filters exposed under {% load components %}
    "breadcrumbs",
    "form",
    "fragment_pagination",
    "generate_modal",
    "generate_table",
    "generate_table_rows",
    "modal_link",
    "pagination",
    "search",
    "table",
]

# Core comp tags are defined in the tags/ subpackage with their own
# Library instances.  Re-register their raw handlers here so
# {% load components %} exposes them too.
register.tag(asset.AssetTag.CSS.value, asset.do_asset)
register.tag(asset.AssetTag.JS.value, asset.do_asset)
register.tag(block.TAG, block.do_block)
register.tag(prop.TAG, prop.do_prop)
register.tag(slot.TAG, slot.do_slot)
register.tag(var.TAG, var.do_var)
register.tag(var.END_TAG, var.do_end_var)