"""Recipe: live counter updates over SSE."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="sse.live",
        title="Live counter updates over SSE",
        capabilities=("sse", "htmx"),
        why="A number that changes on the server should update without a reload.",
        server="Emit a counter event on every state change; clients apply sse-swap to the counter node.",
        client='sse-swap="#visitor-count" on the element; hx-ext="sse" on the connect element.',
        template='<span id="visitor-count" sse-swap="#visitor-count">0</span>',
        checks=["True"],
        pitfalls=("Throttle server-side emits; one event per keystroke floods every connected client.",),
    ),
]
