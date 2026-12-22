"""Recipe: upload preview state."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.upload",
        title="Upload preview state",
        capabilities=("upload", "alpine"),
        why="Preview the chosen file locally before the upload request leaves the browser.",
        server="Accepts the multipart upload (see htmx.upload) and returns the stored-file fragment.",
        client='x-data="{files: []}" updated on x-on:change with URL.createObjectURL previews.',
        template='{% x_data files="" %}<input type="file" {% x_on "change" "files = $event.target.files" %}>',
        checks=["'x-on:change' in fusion.alpine.data({'files': []}).on('change', 'files = $event.target.files').attrs"],
        pitfalls=("Revoke object URLs on remove/unmount or the page leaks memory.",),
    ),
]
