"""One diagnostic entry point: ``fusion.doctor()``."""

from __future__ import annotations

from typing import Any


class Check:
    def __init__(self, name: str, ok: bool, message: str = "") -> None:
        self.name = name
        self.ok = ok
        self.message = message

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "message": self.message}


class Doctor:
    """Runs a fixed set of cheap checks over the interactive config."""

    def check(self) -> list[Check]:
        from django_fusion.config.interactive import get_interactive_settings

        settings = get_interactive_settings()
        checks: list[Check] = [
            Check("interactive.settings_resolved", True),
            Check("htmx.source_resolvable", settings.htmx.source in ("cdn", "bundle", "none")),
            Check("alpine.source_resolvable", settings.alpine.source in ("cdn", "bundle", "none")),
        ]
        try:
            from django_fusion.guide import GuideIndex

            report = GuideIndex().check()
            checks.append(Check("guide.recipes_check", bool(report.get("ok")), "" if report.get("ok") else str(report.get("failures"))))
        except Exception as exc:  # noqa: BLE001
            checks.append(Check("guide.recipes_check", False, str(exc)))
        return checks

    def __call__(self) -> dict[str, Any]:
        checks = self.check()
        return {
            "ok": all(check.ok for check in checks),
            "failures": [check.to_dict() for check in checks if not check.ok],
            "checks": [check.to_dict() for check in checks],
        }

    def report(self) -> "DoctorReport":
        from django_fusion.core.doctor import DoctorReport

        return DoctorReport(self())


class DoctorReport:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    @property
    def ok(self) -> bool:
        return bool(self.payload.get("ok"))

    @property
    def failures(self) -> list[dict[str, Any]]:
        return list(self.payload.get("failures", []))

    def to_dict(self) -> dict[str, Any]:
        return self.payload

    def to_json(self) -> str:
        import json

        return json.dumps(self.payload)

    def to_markdown(self) -> str:
        lines = ["# fusion.doctor() report", ""]
        for failure in self.failures:
            lines.append(f"- {failure.get('name')}: {failure.get('message', 'failed')}")
        if not self.failures:
            lines.append("- all checks passed")
        return "\n".join(lines)
