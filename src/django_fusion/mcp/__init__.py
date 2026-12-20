"""django-fusion MCP integration package.

Provides Django-native MCP router and prompt catalog utilities.
"""

from __future__ import annotations

from django_fusion.mcp.fusion_router import FusionMCPRouter, register_fusion_routes

__all__ = [
    "FusionMCPRouter",
    "register_fusion_routes",
    "list_prompt_metadata",
    "get_prompt",
]

# Lazy imports for optional prompt catalog
def __getattr__(name: str):
    if name == "list_prompt_metadata":
        from django_fusion.mcp.prompts import list_prompt_metadata

        return list_prompt_metadata
    if name == "get_prompt":
        from django_fusion.mcp.prompts import get_prompt

        return get_prompt
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
