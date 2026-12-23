# Follow-ups

These are planned leaf follow-ups derived from repository findings. They are not marked complete.

| ID | Source task | Follow-up | Trigger / acceptance | State |
|---|---|---|---|---|
| FU-001 | PL-277 | Build an external-consumer discovery checklist for public APIs and plugin entry points | Maintainer review; no fabricated adoption numbers | Open |
| FU-002 | PL-278 | Add a django-bolt removal regression guard to dependency/import checks | No runtime import, extra or module returns | Open |
| FU-003 | PL-284 | Create runnable examples for currently underused capabilities | Clean example project passes tests | Open |
| FU-004 | PL-287 | Decide whether `django-block` entry-point group needs a versioned migration path | Evidence of real external consumers and explicit maintainer approval | Blocked |
| FU-005 | PL-287 | Decide Wagtail dependency packaging strategy | Usage inventory and Wagtail CI matrix available | Blocked |
| FU-006 | PL-287 | Review asset API v1 adoption before any sunset proposal | Consumer inventory and migration plan available | Blocked |
| FU-007 | PL-307 | Recheck Inertia adapter compatibility at each supported Django release | Version metadata and CI proof available | Open |
| FU-008 | PL-310 | Evaluate database-native union/pagination strategy for multi-model BuilderPage listing | Stable ordering and measured performance | Open |
| FU-009 | PL-311 | Standardize request/correlation IDs across API and builder error responses | Logging and middleware contract approved | Open |
| FU-010 | PL-314 | Add a scheduled support-matrix drift check against CI workflow configuration | False-positive review and CI coverage | Open |
| FU-011 | PL-315 | Add a compatibility smoke project covering Django-only install without optional extras | Clean install and import tests pass | Open |
| FU-012 | PL-320 | Re-run deprecation scan after every major release | Updated evidence and lifecycle review | Open |

## Follow-up policy

Every leaf task must either create a concrete follow-up, record why none is needed, or remain blocked with a named decision and review trigger. A due date is not invented when no owner or release commitment exists.
