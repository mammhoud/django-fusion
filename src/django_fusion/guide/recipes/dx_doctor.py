"""Recipe: diagnostics with fusion.doctor()."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="dx.doctor",
        title="Diagnostics with fusion.doctor()",
        capabilities=("dx", "doctor", "diagnostics"),
        why="One call reports whether the interactive runtime is configured and the recipe corpus is healthy.",
        server="fusion.doctor.doctor() returns {'ok', 'checks', 'failures'}; DoctorReport renders JSON/markdown.",
        client="Run from a shell or the fusion_doctor management command during deploy checks.",
        template="",
        checks=[
            "fusion.doctor.doctor.__class__.__name__ == 'Doctor'",
            "__import__('django_fusion.core.doctor', fromlist=['DoctorReport']).DoctorReport({'ok': True}).ok is True",
        ],
        pitfalls=("Doctor runs the guide corpus check — a broken recipe shows up here first.",),
    ),
]
