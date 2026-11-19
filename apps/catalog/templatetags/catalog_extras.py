"""Small template helpers for catalog pages."""

from django import template

register = template.Library()


@register.filter
def thousands(value):
    """2268 → "2,268" (the figures on the site overview)."""
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return value
