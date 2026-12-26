from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def site_domain_uses_https(app_configs, **kwargs):
    """SITE_DOMAIN builds the links in verification, reset and chat emails."""
    if settings.DEBUG or settings.SITE_DOMAIN.startswith("https://"):
        return []
    return [
        Warning(
            f"SITE_DOMAIN is {settings.SITE_DOMAIN!r}; emailed links will not use "
            "HTTPS.",
            hint="Set SITE_DOMAIN=https://www.<domain> in the server .env.",
            id="core.W001",
        )
    ]


@register(deploy=True)
def contact_email_set(app_configs, **kwargs):
    """The pricing page sends sellers to /kontakt/ to move to a paid plan."""
    if settings.DEBUG or settings.CONTACT_EMAIL:
        return []
    return [
        Warning(
            "CONTACT_EMAIL is empty; the contact page shows no address.",
            hint="Set CONTACT_EMAIL=<address> in the server .env.",
            id="core.W002",
        )
    ]


@register(deploy=True)
def legal_details_set(app_configs, **kwargs):
    """The privacy and terms pages name who runs the site."""
    missing = [
        name
        for name in ("LEGAL_NAME", "LEGAL_ADDRESS", "LEGAL_ID")
        if not getattr(settings, name)
    ]
    if settings.DEBUG or not settings.LEGAL_PAGES_ENABLED or not missing:
        return []
    return [
        Warning(
            f"{', '.join(missing)} empty; /privatnost/ and /uslovi/ don't say "
            "who runs the site.",
            hint="Set them in the server .env.",
            id="core.W003",
        )
    ]
