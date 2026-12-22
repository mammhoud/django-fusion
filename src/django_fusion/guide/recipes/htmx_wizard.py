"""Recipe: multi-step wizard with step fragments and push URL."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.wizard",
        title="Multi-step wizard with push/replace URL",
        capabilities=("wizard", "htmx"),
        why="Each step is a fragment with its own URL, so back/forward and refresh work.",
        server="Step views render one fragment each; server holds the wizard state (session or token).",
        client='hx-get="/wizard/2/" hx-push-url="/wizard/2/" hx-target="#wizard-body"',
        template='{% hx_get "/wizard/2/" push_url="/wizard/2/" target="#wizard-body" %}',
        url='path("wizard/<int:step>/", WizardStepView.as_view())',
        checks=["'hx-push-url' in fusion.htmx.get('/wizard/2/').push_url('/wizard/2/').attrs"],
        pitfalls=("Validate every step server-side; URL steps are user-navigable out of order.",),
    ),
]
