# Evidence Directory

Store source evidence manifests, repository inventories, compatibility reports and verification summaries here.

## Rules

- Capture the exact branch, base commit and dirty state in the implementation checkout.
- Snapshot only relevant source/test/docs files with Intel Planning's evidence tooling.
- Exclude credentials, secrets, local environment files, generated caches and unrelated content.
- Record the path, symbol, reason for inspection, source hash and confidence for every material finding.
- Regenerate or verify the manifest before reusing analysis after source changes.
- A matching hash proves byte identity only. It does not prove runtime behavior, correctness or test success.
- Keep benchmark results separate from estimates and include environment/command details.
