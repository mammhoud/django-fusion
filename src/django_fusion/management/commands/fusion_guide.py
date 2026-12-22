"""List, inspect, check, or render the executable guide recipes."""

from __future__ import annotations

import argparse
import json
from typing import Any

from django_fusion.guide import GuideIndex
from django_fusion.management.commands.base import BaseCommand


class Command(BaseCommand):
    help = "List, inspect, check, or render executable guide recipes"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("recipe_id", nargs="?", help="Recipe id (e.g. htmx.search)")
        parser.add_argument("--list", dest="list_capability", default=None, help="List recipes for a capability")
        parser.add_argument("--check", action="store_true", help="Run every recipe check")
        parser.add_argument("--format", dest="format", choices=["text", "html", "json"], default="text")
        parser.add_argument("--json", action="store_true", dest="json_output", help="Machine-readable output")

    def handle(self, *args: Any, **options: Any) -> None:
        index = GuideIndex()
        recipe_id = options["recipe_id"]
        list_capability = options["list_capability"]

        if options["check"]:
            report = index.check()
            if options["json_output"]:
                self.stdout.write(json.dumps(report))
            if not report["ok"]:
                for failure in report["failures"]:
                    self.stderr.write(f"check failed: {failure}")
                raise SystemExit(1)
            self.stdout.write(self.style.SUCCESS(f"all {len(index.all())} recipe checks passed"))
            return

        recipes = index.all()
        if list_capability is not None:
            recipes = index.for_capability(list_capability)
        elif recipe_id is not None:
            recipe = index.get(recipe_id)
            if recipe is None:
                self.stderr.write(self.style.ERROR(f"unknown recipe: {recipe_id}"))
                raise SystemExit(1)
            recipes = [recipe]

        if options["json_output"] or options["format"] == "json":
            payload = {"recipes": [recipe.as_dict() for recipe in recipes]}
            self.stdout.write(json.dumps(payload))
            return

        for recipe in recipes:
            self.stdout.write(self.style.SUCCESS(f"{recipe.id}: {recipe.title}"))
            if options["format"] == "html":
                self.stdout.write(self.style.WARNING(f"  {recipe.why}"))
            elif not (options["format"] == "text" and recipe_id is not None):
                self.stdout.write(f"  capabilities: {', '.join(recipe.capabilities)}")
                self.stdout.write(f"  why: {recipe.why}")
                for check in recipe.checks:
                    self.stdout.write(f"  check: {check}")
                for pitfall in recipe.pitfalls:
                    self.stdout.write(f"  pitfall: {pitfall}")

        if not recipes:
            self.stdout.write(self.style.NOTICE("no recipes matched"))
