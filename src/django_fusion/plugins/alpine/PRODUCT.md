---
id: plugin.alpine
title: Alpine.js Runtime
summary: Opt-in Alpine.js runtime selector (CDN or bundled), x-* attribute helpers, and HTMX-swap lifecycle re-initialization.
capabilities: [alpine, reactive-ui, client-state]
signals: []
requires: []
provides: [alpine, attribute-helpers, htmx-alpine-bridge]
surface: first-party
owner: django-fusion core team
evidence:
  - path: libs/django-fusion/src/django_fusion/config/alpine.py
    what: ALPINE_* settings resolution and source selection (cdn, bundle, none).
  - path: libs/django-fusion/src/django_fusion/plugins/alpine/core.py
    what: Alpine attribute name normalization and x-* Python helpers.
  - path: libs/django-fusion/src/django_fusion/plugins/alpine/assets.py
    what: Runtime asset resolution and script-tag rendering.
  - path: libs/django-fusion/src/django_fusion/plugins/alpine/README.md
    what: Public usage reference for settings, tags, and helpers.
limits:
  - "No request signal: Alpine sends no headers, so detection is N/A."
  - "The runtime is optional and opt-in; ALPINE_ENABLED defaults to False."
  - "No state management beyond Alpine's own; stores are serializable initial state."
---
# Alpine.js Runtime

Provides attribute helpers, optional CDN/bundled runtime selection, and the
client-side bridge helpers that keep Alpine state alive across HTMX swaps.
