from django.conf import settings

from products.models import ProductCategory


def site_settings(request):
    nav_categories = ProductCategory.objects.filter(parent=None).prefetch_related(
        "children"
    )
    return {
        "SITE_NAME": settings.SITE_NAME,
        "CURRENCY_SYMBOL": settings.CURRENCY_SYMBOL,
        "INSTAGRAM_URL": settings.INSTAGRAM_URL,
        "FACEBOOK_URL": settings.FACEBOOK_URL,
        "PRICING_ENABLED": settings.PRICING_ENABLED,
        "LEGAL_PAGES_ENABLED": settings.LEGAL_PAGES_ENABLED,
        "nav_categories": nav_categories,
        # Layout for error pages and the legal pages. Visitors held by the
        # pre-launch gate on a path it lets through get the standalone shell,
        # so the unreleased site's navigation is not shown.
        "PAGE_BASE": (
            "errors/_standalone.html"
            if getattr(request, "coming_soon_gated", False)
            else "base.html"
        ),
    }
