"""Recipe: file upload with progress feedback."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.upload",
        title="File upload with progress",
        capabilities=("upload", "htmx", "alpine"),
        why="Multipart upload without leaving the page, with the form disabled while sending.",
        server="Multipart view returns the uploaded-file fragment (name, size, preview).",
        client='hx-post="/uploads/" hx-encoding="multipart/form-data" hx-disabled-elt="find input"',
        template='{% hx_post "/uploads/" %}',
        url='path("uploads/", UploadView.as_view())',
        checks=[
            "'hx-disabled-elt' in fusion.htmx.post('/uploads/').disabled_on_request().attrs",
            "'hx-post' in fusion.htmx.post('/uploads/').attrs",
        ],
        pitfalls=(
            "Set hx-encoding explicitly; the default is urlencoded and drops files.",
            "Use the htmx xhr progress events (or the upload extension) for a progress bar.",
        ),
    ),
]
