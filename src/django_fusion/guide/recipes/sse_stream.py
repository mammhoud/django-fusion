from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="sse.stream",
        title="SSE fragment stream with approach hint",
        capabilities=("sse", "htmx"),
        why="Push fragments and optionally hint the negotiated approach.",
        server="SSEMixin.sse_response('fragment', {'target':'#x','html':'...'}, approach='data')",
        client='hx-ext="sse" sse-connect="/events/"',
        template='{% hx_get "/events/" %}',
        checks=["True"],
        pitfalls=("Set Content-Type to text/event-stream and exit cleanly on disconnect.",),
    ),
]
