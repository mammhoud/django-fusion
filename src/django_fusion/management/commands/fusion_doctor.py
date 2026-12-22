"""Run the fusion.doctor() diagnostics."""

from __future__ import annotations

import argparse
import json
from typing import Any

from django_fusion.core.doctor import Doctor
from django_fusion.management.commands.base import BaseCommand


class Command(BaseCommand):
    help = "Run fusion.doctor() diagnostics"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--json", action="store_true", dest="json_output")

    def handle(self, *args: Any, **options: Any) -> None:
        doctor = Doctor()
        report = doctor.report()
        if options["json_output"]:
            self.stdout.write(json.dumps(report.to_dict()))
            return
        self.stdout.write(report.to_markdown())
