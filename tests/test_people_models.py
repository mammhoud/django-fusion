"""Tests for the REC-07 people/workspace model surfaces."""

from __future__ import annotations

from django_fusion.models.people import (
    AbstractOrganization,
    AbstractPerson,
    AbstractTeam,
    AbstractTeamMembership,
    Organization,
    Person,
    Team,
    TeamMembership,
)


def test_abstract_bases_are_abstract():
    for model in (AbstractPerson, AbstractOrganization, AbstractTeamMembership, AbstractTeam):
        assert model._meta.abstract is True, model


def test_concrete_defaults():
    for model in (Person, Organization, Team, TeamMembership):
        assert model._meta.abstract is False, model
        assert model._meta.app_label == "django_fusion", model


def test_person_roles_relation():
    roles = Person._meta.get_field("roles")
    assert roles.related_model is not None


def test_teammembership_uses_personalkey_to_team():
    team_field = TeamMembership._meta.get_field("team")
    assert "Team" in str(team_field)
