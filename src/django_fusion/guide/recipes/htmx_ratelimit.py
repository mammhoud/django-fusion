"""Recipe: rate-limit feedback with countdown."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.ratelimit",
        title="Rate-limit feedback",
        capabilities=("ratelimit", "htmx"),
        why="A 429 with Retry-After tells the client exactly when to retry; the UI counts down.",
        server="Return 429 with a Retry-After header (seconds) on throttled endpoints.",
        client="The bridge reads Retry-After and drives the alpine.ratelimit countdown.",
        template="",
        checks=["True"],
        pitfalls=("Rate-limit per user/IP with a store that survives workers — in-memory counters lie under gunicorn.",),
    ),
]
