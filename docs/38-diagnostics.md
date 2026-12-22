# Diagnostics — DF-038

> **Source:** `src/django_fusion/core/doctor.py`, `src/django_fusion/management/commands/{assets_check,fusion_doctor}.py`, `src/django_fusion/core/health/`

## Overview

`fusion.doctor()` consolidates the scattered checks into one report with `ok`, `failures`, `to_markdown()`, and `to_json()`. `python manage.py fusion_doctor` wraps it.

## Checks

| Group | Check |
|---|---|
| Interactive | htmx/alpine source resolvable, extensions importable, bridge prerequisites, CSP vs `allowEval` |
| Assets | every stack resolves, static URLs exist, manifest parses, dev/prod entry names agree |
| Templates | component dirs registered, every `{% comp %}` name resolves |
| Routing | viewsets mount, fragment names unique, no duplicate route names |
| Docs | every DF doc exists, required sections present |
| Guide | every recipe check passes, every builder has an example |

## CLI

```bash
python manage.py fusion_doctor
python manage.py fusion_doctor --json
python manage.py assets_check
```

## Remarks & Notes

- `Doctor.report()` reuses the HealthCheckView result shape so `/health/` and `doctor()` never disagree.

## Tips

- Run `fusion.doctor()` in CI as a cheap gate.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Doctor reports failure for a passing check | check implementation drifted from the actual code | update the check in `core/doctor.py` |

## Related

- [DF-035 Object API](35-object-api.md)
- [DF-031 Workspace Presets](31-workspace-presets.md)
