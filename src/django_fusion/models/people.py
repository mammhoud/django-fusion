"""Shared people/organization models (abstract bases + concrete defaults).

The abstract bases are the extension point: a product subclasses
``AbstractPerson`` / ``AbstractOrganization`` / ``AbstractTeamMembership``
and overrides only what differs. The concrete models ship in the
``django_fusion`` app label as defaults.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel
from wagtail.search import index

from django_fusion.models.base import BaseModel


class AbstractTeam(ClusterableModel):
    """Abstract team shared by memberships."""

    name = models.CharField(max_length=100, verbose_name=_("Team Name"))
    slug = models.SlugField(max_length=100, unique=True, verbose_name=_("Slug"))
    description = models.TextField(blank=True, verbose_name=_("Description"))

    class Meta:
        abstract = True


class AbstractPerson(BaseModel, ClusterableModel, index.Indexed):
    """Abstract person base with profile fields and roles."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_person",
        verbose_name=_("Linked user account"),
    )
    first_name = models.CharField(max_length=100, blank=True, null=True, verbose_name=_("First Name"))
    last_name = models.CharField(max_length=100, blank=True, null=True, verbose_name=_("Last Name"))
    display_name = models.CharField(max_length=200, blank=True, null=True, verbose_name=_("Display Name"))
    email = models.EmailField(blank=True, null=True, verbose_name=_("Email"))
    phone = models.CharField(max_length=30, blank=True, null=True, verbose_name=_("Phone"))
    birth_date = models.DateField(null=True, blank=True, verbose_name=_("Date of Birth"))
    gender = models.CharField(max_length=20, blank=True, null=True, verbose_name=_("Gender"))
    roles = models.ManyToManyField(
        "django_fusion.Role",
        blank=True,
        related_name="%(app_label)s_roles",
        verbose_name=_("Roles"),
    )

    search_fields = ("first_name", "last_name", "display_name", "email")

    class Meta:
        abstract = True


class AbstractOrganization(BaseModel, ClusterableModel, index.Indexed):
    """Abstract organization base."""

    name = models.CharField(max_length=200, verbose_name=_("Name"))
    legal_name = models.CharField(max_length=200, blank=True, verbose_name=_("Legal Name"))
    slug = models.SlugField(max_length=200, unique=True, verbose_name=_("Slug"))
    website = models.URLField(blank=True, verbose_name=_("Website"))
    email = models.EmailField(blank=True, verbose_name=_("Email"))
    phone = models.CharField(max_length=30, blank=True, verbose_name=_("Phone"))
    address = models.TextField(blank=True, verbose_name=_("Address"))
    country = models.CharField(max_length=100, blank=True, verbose_name=_("Country"))
    is_active = models.BooleanField(default=True, verbose_name=_("Active"))

    search_fields = ("name", "legal_name", "slug", "country")

    class Meta:
        abstract = True


class AbstractTeamMembership(BaseModel, ClusterableModel, index.Indexed):
    """Abstract team membership through model."""

    person = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="fusion_team_memberships",
        verbose_name=_("Person"),
    )
    team = ParentalKey(
        "django_fusion.Team",
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name=_("Team"),
    )
    status = models.CharField(max_length=20, default="active", verbose_name=_("Status"))
    is_primary_team = models.BooleanField(default=False, verbose_name=_("Primary Team"))

    search_fields = ("status", "is_primary_team")

    class Meta:
        abstract = True


class Team(AbstractTeam):
    """Concrete team default."""

    class Meta:
        app_label = "django_fusion"
        ordering = ["name"]


class Person(AbstractPerson):
    """Concrete person default."""

    class Meta:
        app_label = "django_fusion"
        ordering = ["-created_at"]


class Organization(AbstractOrganization):
    """Concrete organization default."""

    class Meta:
        app_label = "django_fusion"
        ordering = ["name"]


class TeamMembership(AbstractTeamMembership):
    """Concrete team membership default."""

    class Meta:
        app_label = "django_fusion"
        ordering = ["team", "-is_primary_team"]
