from django.conf import settings


def app_info(request):
    """Values every page can show: the app name, the running version and the main site."""
    return {
        "APP_NAME": "DC Catalog",
        "APP_VERSION": settings.APP_VERSION,
        "CATALOG_SITE": settings.CATALOG_SITE,
    }
