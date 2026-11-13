from django.conf import settings


def app_info(request):
    """Values every page can show: the app name and the running version."""
    return {"APP_NAME": "DC Catalog", "APP_VERSION": settings.APP_VERSION}
