from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.action",
        title="Custom action with attrs/args metadata",
        capabilities=("action", "htmx", "sse"),
        why="Carry action/attrs/args/sse_target through the data envelope for the bridge.",
        server="Return DataPayload(data=..., meta={'action':'refresh','attrs':{...},'args':{...}}).",
        client='data-fusion-action="refresh" data-fusion-args="..."',
        template='{% action "post" "/items/1/refresh" target="#row-1" action="refresh" args={"id": 1} %}',
        checks=["\"'hx-post' in fusion.htmx.post('/items/1/refresh').attrs\""],
        pitfalls=("Validate action names server-side.",),
    ),
]
