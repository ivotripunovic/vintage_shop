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
