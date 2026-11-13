import logging

from django.contrib.auth.decorators import login_not_required
from django.db import DatabaseError, connection
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

logger = logging.getLogger(__name__)


def database_ok() -> bool:
    """Run a trivial query; any database error means the database is unavailable."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Health check: database unavailable")
        return False
    return True


@login_not_required
@never_cache
@require_safe
def health(request):
    """Public status page: answers 200 when the database responds, 503 when it does not."""
    db_ok = database_ok()
    return render(
        request,
        "core/health.html",
        {"db_ok": db_ok},
        status=200 if db_ok else 503,
    )


@require_safe
def home(request):
    """Landing page after sign-in, until the site overview arrives (S05)."""
    return render(request, "core/home.html")
