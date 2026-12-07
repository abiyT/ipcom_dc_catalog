"""The configured site (CATALOG_SITE) and the page shown while it isn't built yet (S20)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import render

from .models import Site


class SiteNotBuilt(Http404):
    """The configured site does not exist yet: answered with the "not built yet" page."""

    def __init__(self, code: str):
        super().__init__(f"Site {code} is not built yet.")
        self.code = code


def configured_site() -> Site:
    """The site the app shows (DC01); raises SiteNotBuilt on an empty installation."""
    code = settings.CATALOG_SITE
    site = Site.objects.filter(code=code).first()
    if site is None:
        raise SiteNotBuilt(code)
    return site


def default_reason() -> str:
    return f"Initial {settings.CATALOG_SITE} build"


def not_built_page(request, *, status: int = 404, reason: str | None = None, error: str = ""):
    """The friendly page with the build form for administrators and a note for viewers."""
    return render(
        request,
        "catalog/site_not_built.html",
        {
            "code": settings.CATALOG_SITE,
            "reason": default_reason() if reason is None else reason,
            "error": error,
        },
        status=status,
    )


class SiteNotBuiltMiddleware:
    """Pages that need the configured site answer the friendly page while it is missing."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request) -> HttpResponse:
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, SiteNotBuilt):
            return not_built_page(request)
        return None
