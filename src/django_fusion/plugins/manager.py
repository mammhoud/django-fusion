from __future__ import annotations

import importlib
import logging
from contextlib import suppress

import pluggy

from . import hookspecs
from .catalog import CORE_PLUGINS

logger = logging.getLogger(__name__)

#: Entry-point group for **third-party / separately distributed** plugins — the
#: third attach surface (entry-point plugins).
#:
#: A distribution opts in by declaring, in its own ``pyproject.toml``::
#:
#:     [project.entry-points."django-block"]
#:     my_plugin = "my_package.plugin"
#:
#: ``load_setuptools_entrypoints`` below then imports and registers it under that
#: name. The group name is a **historical mismatch** with ``django_fusion``
#: (inherited from django-block): renaming it would break every published plugin,
#: so it is recorded here rather than quietly swapped. django-fusion itself ships
#: no members — the group exists for external distributions, and the framework's
#: own plugins attach through :data:`CORE_PLUGINS` instead.
ENTRYPOINT_GROUP = "django-block"

pm = pluggy.PluginManager("django_fusion.comp")
pm.add_hookspecs(hookspecs)

pm.load_setuptools_entrypoints(ENTRYPOINT_GROUP)

#: Plugins registered at import. Derived from the catalog so the list cannot
#: drift from ``PluginSpec.core`` (see :data:`CORE_PLUGINS`).
DEFAULT_PLUGINS: list[str] = list(CORE_PLUGINS)

for plugin in CORE_PLUGINS:
    try:
        with suppress(ModuleNotFoundError):
            mod = importlib.import_module(plugin)
            pm.register(mod, plugin)
    except ImportError as e:
        logger.error("Failed to load plugin '%s': %s — %s", plugin, type(e).__name__, e)
    except Exception as e:
        logger.error("Unexpected error loading plugin '%s': %s — %s", plugin, type(e).__name__, e)



def normalize_hook_error(exc: BaseException, *, hook_name: str = "") -> RuntimeError:
    """Normalize a plugin hook failure into a consistent error type/message."""
    message = str(exc) or exc.__class__.__name__
    if hook_name:
        message = f"hook {hook_name!r} failed: {message}"
    return RuntimeError(message)


def call_normalized_hook(pm_obj, hook_name: str, **kwargs):
    """Call a pluggy hook with normalized error handling."""
    try:
        hook = getattr(pm_obj.hook, hook_name)
        return hook(**kwargs)
    except Exception as exc:  # noqa: BLE001
        raise normalize_hook_error(exc, hook_name=hook_name) from exc
