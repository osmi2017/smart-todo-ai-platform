import threading

from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed

from .authentication import JWTAuthentication
from .models import Subscription

_thread_local = threading.local()


def get_current_company():
    """Retrieve the current company from thread-local storage."""
    return getattr(_thread_local, 'company', None)


def get_current_user():
    """Retrieve the current user from thread-local storage."""
    return getattr(_thread_local, 'user', None)


class TenantMiddleware:
    """
    Middleware that stores the authenticated user's company in thread-local
    storage so that managers and querysets can filter by tenant automatically.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_local.company = None
        _thread_local.user = None

        if hasattr(request, 'user') and request.user.is_authenticated:
            _thread_local.company = request.user.company
            _thread_local.user = request.user

        response = self.get_response(request)

        _thread_local.company = None
        _thread_local.user = None

        return response


class SubscriptionAccessMiddleware:
    """
    Block workspace APIs for users whose company has no active subscription.

    A ``trialing`` subscription only grants access until its ``trial_end``;
    an expired free trial is treated like no subscription. Auth and billing
    endpoints stay reachable so a user can sign in and choose a plan.
    SuperAdmins are never gated by subscription.
    """

    ALLOWED_PATH_PREFIXES = (
        '/api/auth/',
        '/api/billing/',
        '/api/docs/',
        '/api/redoc/',
    )

    def __init__(self, get_response):
        self.get_response = get_response
        self.jwt_auth = JWTAuthentication()

    def __call__(self, request):
        if (
            request.method == 'OPTIONS'
            or not request.path.startswith('/api/')
            or any(request.path.startswith(prefix) for prefix in self.ALLOWED_PATH_PREFIXES)
        ):
            return self.get_response(request)

        user = self._get_authenticated_user(request)
        if user is None or not getattr(user, 'is_authenticated', False):
            # Let DRF handle missing/invalid credentials as usual.
            return self.get_response(request)

        if getattr(user, 'role', None) == 'superadmin':
            return self.get_response(request)

        company = getattr(user, 'company', None)
        now = timezone.now()
        has_subscription = bool(
            company
            and Subscription.objects.filter(
                Q(company=company, status='active')
                | Q(
                    company=company,
                    status='trialing',
                    trial_end__gt=now,
                )
                | Q(
                    company=company,
                    status='trialing',
                    trial_end__isnull=True,
                )
            ).exists()
        )

        if not has_subscription:
            return JsonResponse(
                {
                    'detail': 'An active subscription is required to access this resource.',
                    'code': 'subscription_required',
                },
                status=403,
            )

        return self.get_response(request)

    def _get_authenticated_user(self, request):
        try:
            result = self.jwt_auth.authenticate(request)
        except (AuthenticationFailed, KeyError, TypeError, ValueError):
            result = None

        if result:
            return result[0]

        user = getattr(request, 'user', None)
        if user is not None and getattr(user, 'is_authenticated', False):
            return user

        return None
