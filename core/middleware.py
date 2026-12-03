from asgiref.sync import iscoroutinefunction, markcoroutinefunction
from django.conf import settings
from django.shortcuts import render

from .forms import WaitlistSubscribeForm

BYPASS_COOKIE = "vs_preview"
WAITLIST_PREFIX = "/waitlist/"
HEALTH_PATH = "/health/"
MANIFEST_PATH = "/manifest.webmanifest"
ROBOTS_PATH = "/robots.txt"
# The waitlist collects emails, so its visitors can read how they are handled
LEGAL_PATHS = ("/privatnost/", "/uslovi/")


class ComingSoonMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, "COMING_SOON", False):
            return self.get_response(request)

        # Staff and superusers pass through
        if request.user.is_authenticated and (
            request.user.is_staff or request.user.is_superuser
        ):
            return self.get_response(request)

        # Secret preview param sets a bypass cookie
        secret = getattr(settings, "COMING_SOON_SECRET", "")
        if secret and request.GET.get("preview") == secret:
            response = self.get_response(request)
            # The cookie's value is the secret itself, so never send it over
            # plain HTTP (secure is on in production, see SESSION_COOKIE_SECURE)
            response.set_cookie(
                BYPASS_COOKIE,
                secret,
                max_age=60 * 60 * 24 * 7,
                httponly=True,
                secure=settings.SESSION_COOKIE_SECURE,
                samesite="Lax",
            )
            return response

        # Bypass cookie grants access
        if secret and request.COOKIES.get(BYPASS_COOKIE) == secret:
            return self.get_response(request)

        # Admin, static/media assets, the favicon, the web app manifest, the
        # uptime monitor's health check, the waitlist endpoints (so
        # visitors can join the mailing list) and the privacy and terms pages
        # pass through for everyone.
        # The visitor is still gated, so pages on these paths must not show
        # the site navigation (PAGE_BASE in core.context_processors).
        if request.path.startswith(
            ("/admin/", "/static/", "/media/", WAITLIST_PREFIX)
        ) or request.path in (
            HEALTH_PATH,
            "/favicon.ico",
            MANIFEST_PATH,
            ROBOTS_PATH,
            *LEGAL_PATHS,
        ):
            request.coming_soon_gated = True
            return self.get_response(request)

        return render(
            request,
            "core/coming_soon.html",
            {"waitlist_timestamp": WaitlistSubscribeForm.generate_timestamp()},
            status=200,
        )


async def _no_content():
    return
    yield  # an async generator that yields nothing


class HeadResponseMiddleware:
    """
    Send HEAD responses without a body, as RFC 9110 requires.

    Django leaves this to the server under WSGI; gunicorn 26 drops the body
    but logs a warning each time (UptimeRobot's HEAD /health/ every 5
    minutes). Content-Length keeps the GET's value, as HEAD should report.
    Outermost in MIDDLEWARE, so it sees the final response. Works in both
    sync (WSGI) and async (ASGI) stacks, so it never forces Django to adapt
    the chain between the two.
    """

    sync_capable = True
    async_capable = True

    def __init__(self, get_response):
        self.get_response = get_response
        if iscoroutinefunction(self.get_response):
            markcoroutinefunction(self)

    def __call__(self, request):
        if iscoroutinefunction(self):
            return self.__acall__(request)
        return self.strip_body(request, self.get_response(request))

    async def __acall__(self, request):
        return self.strip_body(request, await self.get_response(request))

    @staticmethod
    def strip_body(request, response):
        if request.method != "HEAD":
            return response
        status = response.status_code
        if status < 200 or status in (204, 304):
            # No body to begin with, and Content-Length: 0 would be wrong on
            # a 304 (it must match the full 200 response)
            return response
        if response.streaming:
            # Not read; a file behind it is still closed when the server
            # closes the response. An async response stays async, so ASGI
            # doesn't warn about a sync iterator.
            response.streaming_content = _no_content() if response.is_async else []
        else:
            # Keep a length set earlier (CommonMiddleware, or a view that
            # answers HEAD itself); count it only when missing
            response.headers.setdefault("Content-Length", str(len(response.content)))
            response.content = b""
        return response
