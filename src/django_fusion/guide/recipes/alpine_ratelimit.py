"""Recipe: countdown state for rate-limited actions."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.ratelimit",
        title="Countdown state",
        capabilities=("ratelimit", "alpine"),
        why="Show the user when they can retry instead of letting them hammer a 429.",
        server="Return 429 with Retry-After; the countdown is driven from that header.",
        client='x-data="{remaining: 0}" ticked down by a timer set from Retry-After.',
        template='{% x_data remaining="0" %}<button x-disabled="remaining > 0">Retry in <span x-text="remaining"></span>s</button>',
        checks=["'x-data' in fusion.alpine.data({'remaining': 0}).attrs"],
        pitfalls=("Trust the server's Retry-After, not a client-side guess of the limit.",),
    ),
]
