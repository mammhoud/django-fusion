"""Recipe: SSE push of HTML fragments."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="sse.feed",
        title="SSE push of HTML fragments",
        capabilities=("sse", "htmx"),
        why="Server pushes rendered fragments to every connected client — no polling, no websocket.",
        server="SSE view yields {'type': 'fragment', 'target': '#feed', 'html': ...} events.",
        client='hx-ext="sse" sse-connect="/events/" — the sse extension swaps each event into its target.',
        template='{% hx_get "/events/" %}',
        checks=["True"],
        pitfalls=(
            "Set Content-Type: text/event-stream and flush per event.",
            "Exit the generator cleanly on client disconnect or the worker leaks.",
        ),
    ),
]
