from collections.abc import Sequence
from typing import Any
from urllib.parse import quote as urlquote

from django.contrib import messages
from django.contrib.admin.utils import unquote
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.forms import Form, Widget
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.views import generic

from functools import cached_property as viewprop
from django_fusion.contrib import has_object_perm

from django_fusion.fragments.forms.mixins import ModelFormLifecycleMixin
from django_fusion.fragments.generic.base import FormLayoutMixin


@method_decorator(login_required, name="dispatch")
class UpdateModelView(ModelFormLifecycleMixin, FormLayoutMixin, generic.UpdateView):
	"""
	View for updating an existing model instance.

	Provides a form for editing an existing model instance with components design styling.
	Includes permission checks and success message handling.
	"""

	viewset: Any | None = None
	layout: Any | None = None
	form_widgets: dict[str, type[Widget]] | None = None
	model: type[models.Model]
	fields: str | list[str] = "__all__"
	form_class: type[Form] | None = None
	object: models.Model
	page_actions: Sequence[dict[str, Any]] | None = None

	template_name_suffix = "_update"

	def has_change_permission(self, request: HttpRequest, obj: models.Model | None = None) -> bool:
		"""
		Check if the user has permission to change this model instance.
		"""
		if self.viewset is not None and hasattr(self.viewset, "has_change_permission"):
			return self.viewset.has_change_permission(request.user, obj=obj)
		else:
			return has_object_perm(request.user, "change", self.model, obj=obj)

	def get_object_url(self, obj: models.Model) -> str | None:
		"""
		Get the URL for viewing the object.
		"""
		if self.viewset is not None and hasattr(self.viewset, "get_object_url"):
			return self.viewset.get_object_url(self.request, obj)
		elif hasattr(obj, "get_absolute_url") and self.has_change_permission(self.request, obj):
			return obj.get_absolute_url()
		return None

	def get_page_actions(self, *actions: Any) -> Sequence[dict[str, Any]]:
		"""
		Get actions to display on the page.
		"""
		result = list(actions)
		if self.viewset and hasattr(self.viewset, "get_update_page_actions"):
			result = self.viewset.get_update_page_actions(self.request, self.object) + result
		if self.page_actions:
			result = list(self.page_actions) + result
		return result

	def message_user(self) -> None:
		"""
		Add a success message after updating an object.
		"""
		url = self.get_object_url(self.object)
		link = ""
		if url:
			link = format_html('<a href="{}">{}</a>', urlquote(url), _("View"))

		message = format_html(
			_("The {obj} was changed successfully. {link}"), obj=str(self.object), link=link
		)
		messages.add_message(self.request, messages.SUCCESS, message, fail_silently=True)

	@viewprop
	def queryset(self) -> models.QuerySet[Any] | None:
		"""
		Get the queryset for this view.
		"""
		if self.viewset is not None and hasattr(self.viewset, "get_queryset"):
			return self.viewset.get_queryset(self.request)
		return None

	def get_form_widgets(self) -> dict[str, type[Widget]] | None:
		"""
		Get form widgets for the form.
		"""
		return self.resolve_form_widgets(self.request)

	def get_form_class(self) -> type[Form]:
		"""
		Get the form class for this view.
		"""
		return self.resolve_form_class(self.request, fallback_fields=self.fields, widgets=self.get_form_widgets())

	def get_object(self) -> models.Model:
		"""
		Get the object to be updated.
		"""
		pk = self.kwargs.get(self.pk_url_kwarg)
		if pk is not None:
			pk = unquote(pk)
			try:
				self.kwargs[self.pk_url_kwarg] = self.model._meta.pk.to_python(pk)
			except (ValidationError, ValueError):
				raise Http404 from None
		obj = super().get_object()

		if not self.has_change_permission(self.request, obj):
			raise PermissionDenied

		return obj

	def get_template_names(self) -> list[str]:
		"""
		List of templates for the view.
		"""
		return self.resolve_template_names()

	def form_valid(self, form: Form) -> HttpResponseRedirect:
		"""
		Process a valid form submission.
		"""
		response = super().form_valid(form)
		self.message_user()
		return response

	def get_success_url(self) -> str:
		"""
		Get the URL to redirect to after successful form submission.
		"""
		return self.resolve_success_url(self.request, obj=self.object)

	def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
		"""
		Main entry point for handling requests.
		"""
		# Object permission check is done in get_object
		return super().dispatch(request, *args, **kwargs)
