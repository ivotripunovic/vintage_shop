import datetime

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.signing import BadSignature
from django.db import connection
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from sellers.models import INVOICE_DUE_DAYS, all_tier_settings

from .emails import (
    read_confirm_token,
    read_unsubscribe_token,
    send_waitlist_confirmation,
)
from .forms import WaitlistSubscribeForm
from .models import WaitlistSubscriber

RATE_LIMIT_WINDOW = datetime.timedelta(hours=24)
RATE_LIMIT_MAX_PER_IP = 5
# Every POST counts here, including invalid, duplicate and bot submissions
ATTEMPT_LIMIT_WINDOW_SECONDS = 60 * 60
ATTEMPT_LIMIT_MAX_PER_IP = 20
CONFIRMATION_RESEND_COOLDOWN = datetime.timedelta(minutes=10)

SUCCESS_MESSAGE = "Hvala! Proverite inbox i potvrdite email adresu."
TOO_MANY_MESSAGE = "Previše pokušaja. Pokušajte ponovo kasnije."


def _client_ip(request):
    """
    Nginx overwrites X-Real-IP with the connecting address. X-Forwarded-For is
    never trusted: nginx appends to it, so its first value is client-controlled.
    """
    return request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR")


def _too_many_attempts(ip_address):
    """Count this attempt and return True if the IP is over its hourly limit."""
    key = f"waitlist:attempts:{ip_address}"
    cache.add(key, 0, ATTEMPT_LIMIT_WINDOW_SECONDS)
    try:
        attempts = cache.incr(key)
    except ValueError:
        # Key expired between add() and incr()
        cache.set(key, 1, ATTEMPT_LIMIT_WINDOW_SECONDS)
        attempts = 1
    return attempts > ATTEMPT_LIMIT_MAX_PER_IP


@require_POST
def waitlist_subscribe(request):
    """Add an email to the launch mailing list from the coming-soon page."""
    ip_address = _client_ip(request)
    if ip_address and _too_many_attempts(ip_address):
        messages.error(request, TOO_MANY_MESSAGE)
        return redirect("home")

    form = WaitlistSubscribeForm(request.POST)

    if form.is_bot():
        # Pretend success so automated submissions don't learn the check failed.
        messages.success(request, SUCCESS_MESSAGE)
        return redirect("home")

    if not form.is_valid():
        email_errors = form.errors.get("email")
        messages.error(
            request,
            email_errors[0] if email_errors else "Unesite ispravnu email adresu.",
        )
        return redirect("home")

    email = form.cleaned_data["email"]
    subscriber = WaitlistSubscriber.objects.filter(email=email).first()

    if subscriber is None:
        if ip_address:
            recent_count = WaitlistSubscriber.objects.filter(
                ip_address=ip_address,
                created_at__gte=timezone.now() - RATE_LIMIT_WINDOW,
            ).count()
            if recent_count >= RATE_LIMIT_MAX_PER_IP:
                messages.error(request, TOO_MANY_MESSAGE)
                return redirect("home")

        subscriber, created = WaitlistSubscriber.objects.get_or_create(
            email=email,
            defaults={"ip_address": ip_address, "confirmation_sent_at": timezone.now()},
        )
        if created:
            send_waitlist_confirmation(email)
        messages.success(request, SUCCESS_MESSAGE)
        return redirect("home")

    if subscriber.is_confirmed:
        messages.info(request, "Već ste na listi — javićemo vam se!")
        return redirect("home")

    # Unconfirmed: resend the link, but not more often than the cooldown
    now = timezone.now()
    if (
        subscriber.confirmation_sent_at is None
        or now - subscriber.confirmation_sent_at >= CONFIRMATION_RESEND_COOLDOWN
    ):
        subscriber.confirmation_sent_at = now
        subscriber.save(update_fields=["confirmation_sent_at", "updated_at"])
        send_waitlist_confirmation(email)
    messages.success(request, SUCCESS_MESSAGE)
    return redirect("home")


def waitlist_confirm(request, token):
    """Mark the subscriber confirmed via the link in the confirmation email."""
    try:
        email = read_confirm_token(token)
    except BadSignature:
        messages.error(request, "Link za potvrdu je neispravan ili je istekao.")
        return redirect("home")

    updated = WaitlistSubscriber.objects.filter(
        email=email, confirmed_at__isnull=True
    ).update(confirmed_at=timezone.now(), updated_at=timezone.now())
    if updated or WaitlistSubscriber.objects.filter(email=email).exists():
        messages.success(request, "Email potvrđen! Javićemo vam se čim krenemo.")
    else:
        messages.error(request, "Ova adresa više nije na listi. Prijavite se ponovo.")
    return redirect("home")


def waitlist_unsubscribe(request, token):
    """Remove the subscriber via the link in the launch email."""
    try:
        email = read_unsubscribe_token(token)
    except BadSignature:
        messages.error(request, "Link za odjavu je neispravan.")
        return redirect("home")

    WaitlistSubscriber.objects.filter(email=email).delete()
    messages.success(request, "Odjavljeni ste i nećete više dobijati poruke.")
    return redirect("home")


@require_safe
def robots(request):
    """De-index the whole site while it's gated, then unlock it at launch."""
    if settings.COMING_SOON:
        content = "User-agent: *\nDisallow: /\n"
    else:
        content = (
            "User-agent: *\n"
            "Disallow: /admin/\n"
            "Disallow: /auth/\n"
            "Disallow: /chat/\n"
            "Disallow: /waitlist/\n"
            "Allow: /\n"
        )
    return HttpResponse(content, content_type="text/plain")


@never_cache
@require_safe
def health(request):
    """
    For uptime monitors: 200 "ok" when Django and PostgreSQL both answer,
    503 when the database doesn't (gunicorn being down shows up as a 502).
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return HttpResponse(
            "database unavailable", status=503, content_type="text/plain"
        )
    return HttpResponse("ok", content_type="text/plain")


@require_safe
def manifest(request):
    """Web app manifest, so phones can add the site to the home screen."""
    icons = [
        ("icons/icon-192.png", "192x192", "any"),
        ("icons/icon-512.png", "512x512", "any"),
        ("icons/icon-maskable-512.png", "512x512", "maskable"),
    ]
    data = {
        "name": settings.SITE_NAME,
        "short_name": settings.SITE_NAME,
        "lang": "sr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#ffffff",
        "icons": [
            {
                "src": static(path),
                "sizes": sizes,
                "type": "image/png",
                "purpose": purpose,
            }
            for path, sizes, purpose in icons
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


@require_safe
def pricing(request):
    """Seller plans (#98); archived, so 404, unless PRICING_ENABLED (#103)."""
    if not settings.PRICING_ENABLED:
        raise Http404("The pricing page is archived.")
    return render(request, "core/pricing.html", {"tiers": all_tier_settings()})


@require_safe
def contact(request):
    """How to reach the site (#98)."""
    return render(
        request, "core/contact.html", {"CONTACT_EMAIL": settings.CONTACT_EMAIL}
    )


def _legal_context():
    """
    Who runs the site and how to reach them, for the legal pages.
    404 while those pages are archived (#105).
    """
    if not settings.LEGAL_PAGES_ENABLED:
        raise Http404("The legal pages are archived.")
    return {
        "CONTACT_EMAIL": settings.CONTACT_EMAIL,
        "LEGAL_NAME": settings.LEGAL_NAME,
        "LEGAL_ADDRESS": settings.LEGAL_ADDRESS,
        "LEGAL_ID": settings.LEGAL_ID,
    }


@require_safe
def privacy(request):
    """Privacy policy, a draft until it is legally reviewed (#100)."""
    return render(request, "core/privacy.html", _legal_context())


@require_safe
def terms(request):
    """Terms of use, a draft until it is legally reviewed (#100)."""
    context = _legal_context()
    context["invoice_due_days"] = INVOICE_DUE_DAYS
    return render(request, "core/terms.html", context)


@require_safe
def install_app(request):
    """How to add the site to a phone's home screen."""
    return render(request, "core/install_app.html")
