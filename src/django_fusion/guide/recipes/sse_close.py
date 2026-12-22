"""Recipe: close and reconnect SSE streams."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="sse.close",
        title="Close and reconnect SSE streams",
        capabilities=("sse",),
        why="Streams die (network, deploy, timeout); clients must reconnect without user action.",
        server="Send an explicit close event when a stream is done; keep heartbeats alive otherwise.",
        client="The bridge reconnects with backoff; cap retries and surface a manual retry affordance.",
        template="",
        checks=["True"],
        pitfalls=("Never reconnect in a tight loop — exponential backoff with jitter is mandatory.",),
    ),
]
