"""Recipe: autosave a draft with debounce and a dirty flag."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.autosave",
        title="Autosave draft with debounce",
        capabilities=("autosave", "forms", "alpine"),
        why="Persist work-in-progress so a crash or navigation never loses the draft.",
        server="Draft endpoint accepts partial payloads and returns a saved-at fragment.",
        client='hx-post="/drafts/1/" hx-trigger="keyup changed delay:800ms" hx-include="[name]"',
        template='{% hx_post "/drafts/1/" trigger="keyup changed delay:800ms" %}',
        url='path("drafts/<uuid:pk>/", DraftAutosaveView.as_view())',
        checks=[
            "'hx-trigger' in fusion.htmx.post('/drafts/1/').trigger('keyup changed delay:800ms').attrs",
            "'hx-post' in fusion.htmx.post('/drafts/1/').attrs",
        ],
        pitfalls=(
            "Track a dirty flag in Alpine; do not autosave pristine forms.",
            "Server must tolerate partial payloads — never run full-form validation on autosave.",
        ),
    ),
]
