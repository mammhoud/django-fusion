"""Recipe: toast notifications via SSE client events."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.toasts",
        title="Toasts via trigger_client_event",
        capabilities=("toasts", "sse", "alpine"),
        why="Push ephemeral notifications to the client without a websocket channel.",
        server='trigger_client_event(response, "notify", {"message": "...", "level": "info"})',
        client='hx-trigger="notify from:body" — the bridge renders the toast ($notify).',
        template="",
        checks=["True"],
        pitfalls=(
            "Toasts are ephemeral UI — never the only record; persist to the notification model when it matters.",
            "Announce via aria-live so screen readers hear them (see htmx.a11y).",
        ),
    ),
]
