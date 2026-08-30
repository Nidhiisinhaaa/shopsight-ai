from django.conf import settings


def version(request):
    """Expose the app version to every template (rendered in the rail footer)."""
    return {"SHOPSIGHT_VERSION": settings.SHOPSIGHT_VERSION}
