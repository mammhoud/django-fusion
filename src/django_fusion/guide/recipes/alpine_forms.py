"""Recipe: form state via x-data with server validation."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.forms",
        title="Form state via x-data",
        capabilities=("forms", "alpine"),
        why="Keep per-field UI state (touched, errors, submitting) on the client; truth stays server-side.",
        server="Form posts normally; validation errors come back as field fragments.",
        client='x-data="{email: \'\', errors: {}}" with x-model bindings.',
        template='{% x_data email="" %}<input {% x_model "email" %}>',
        checks=["'x-data' in fusion.alpine.data({'email': '', 'errors': {}}).attrs"],
        pitfalls=("Never duplicate server truth in Alpine state — mirror only for UX.",),
    ),
]
