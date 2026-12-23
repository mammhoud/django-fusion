# Learning Log

## 2026-12-23 — Initial repository inspection

- The current repository already contains a Django-native API router, API viewsets, ModelViewset CRUD, component/fragment systems, HTMX/Unpoly adapters, asset stacks and a Wagtail Builder.
- The Page Engine should orchestrate existing features rather than reimplement them.
- Component and fragment registries have distinct semantics; a common descriptor protocol is safer than a registry merge.
- django-bolt is documented as removed from runtime/package metadata; remaining references are historical migration context.
- The manager's `django-block` entry-point name is a documented compatibility mismatch, not proof of a deprecation decision.
- Wagtail and Python 3.13 support claims need stronger CI evidence before being advertised.
- Builder API eager materialization and public exception text are concrete optimization/security follow-ups to verify.
- No source implementation or tests were changed during this planning update.

## Open learning questions

- Which page-composition capabilities are actually used by downstream applications?
- Which renderer contracts can share an adapter without changing existing response semantics?
- What is the real compatibility envelope of the current Inertia adapter ecosystem?
- What is the smallest stable public API that covers real use cases without exposing compiler internals?
