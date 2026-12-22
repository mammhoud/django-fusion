"""Recipe: accessibility announce for dynamic updates."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.a11y",
        title="Accessibility announce",
        capabilities=("a11y", "alpine", "htmx"),
        why="Screen readers must hear dynamic updates, not just see them.",
        server="Fragments that replace live regions should carry aria-live containers.",
        client="The bridge's $notify sets aria-live=polite on the toast region.",
        template='<div aria-live="polite" id="announcer"></div>',
        checks=["True"],
        pitfalls=("Prefer aria-live=polite over assertive; assertive interrupts the user mid-sentence.",),
    ),
]
