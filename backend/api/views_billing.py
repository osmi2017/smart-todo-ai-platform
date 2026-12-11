from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
import stripe

from .billing import (
    BillingError,
    BillingNotConfigured,
    LOOKUP_KEYS,
    SUPERADMIN_SUBSCRIPTION,
    _company_from_reference,
    _get,
    _metadata,
    get_or_create_customer,
    get_stripe_client,
    resolve_price_id,
    retrieve_subscription,
    serialize_subscription,
    sync_subscription_from_stripe,
)
from .models import Subscription


def _billing_error_response(exc):
    if isinstance(exc, BillingNotConfigured):
        return Response({'detail': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def _stripe_error_response(exc):
    message = getattr(exc, 'user_message', None) or str(exc)
    return Response(
        {'detail': 'Stripe request failed: {}'.format(message)},
        status=status.HTTP_502_BAD_GATEWAY,
    )


def _company_for_user(user):
    if user.role == 'superadmin':
        return None
    return getattr(user, 'company', None)


def _can_manage_billing(user):
    return user.role in ('admin', 'superadmin')


class SubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if request.user.role == 'superadmin':
            return Response(SUPERADMIN_SUBSCRIPTION)

        company = _company_for_user(request.user)
        if not company:
            return Response(
                {'detail': 'No company is associated with this account.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        subscription = Subscription.objects.filter(company=company).first()
        if not subscription:
            return Response(
                {'detail': 'No subscription found for this company.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(serialize_subscription(subscription, company))


class CheckoutSessionView(APIView):
    """Create a Stripe Checkout Session for a plan chosen in the UI."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        if user.role == 'superadmin':
            return Response(
                {'detail': 'SuperAdmins have full access and do not need a subscription.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not _can_manage_billing(user):
            return Response(
                {'detail': 'Only company administrators can manage billing.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        company = _company_for_user(user)
        if not company:
            return Response(
                {'detail': 'No company is associated with this account.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        lookup_key = request.data.get('price_lookup_key')
        if lookup_key not in LOOKUP_KEYS:
            return Response(
                {'detail': 'Unknown price lookup key.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        plan, billing_cycle = LOOKUP_KEYS[lookup_key]
        metadata = {
            'company_id': str(company.id),
            'user_id': str(user.id),
            'plan': plan,
            'billing_cycle': billing_cycle,
            'price_lookup_key': lookup_key,
        }

        try:
            client = get_stripe_client()
            price_id = resolve_price_id(client, lookup_key)
            customer_id = get_or_create_customer(client, company, user)

            session = client.v1.checkout.sessions.create(
                params={
                    'mode': 'subscription',
                    'line_items': [{'price': price_id, 'quantity': 1}],
                    'customer': customer_id,
                    'client_reference_id': str(company.id),
                    'success_url': '{}?session_id={{CHECKOUT_SESSION_ID}}'.format(
                        settings.STRIPE_SUCCESS_URL
                    ),
                    'cancel_url': settings.STRIPE_CANCEL_URL,
                    'metadata': metadata,
                    'subscription_data': {'metadata': metadata},
                    'allow_promotion_codes': True,
                }
            )
        except BillingError as exc:
            return _billing_error_response(exc)
        except stripe.error.StripeError as exc:
            return _stripe_error_response(exc)

        return Response({'url': _get(session, 'url'), 'session_id': _get(session, 'id')})


class BillingPortalView(APIView):
    """Redirect an administrator to the Stripe Billing Portal."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        if not _can_manage_billing(user):
            return Response(
                {'detail': 'Only company administrators can manage billing.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        company = _company_for_user(user)
        subscription = (
            Subscription.objects.filter(company=company).first() if company else None
        )
        if not subscription or not subscription.stripe_customer_id:
            return Response(
                {'detail': 'No Stripe customer exists for this company yet.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            client = get_stripe_client()
            session = client.v1.billing_portal.sessions.create(
                params={
                    'customer': subscription.stripe_customer_id,
                    'return_url': settings.STRIPE_PORTAL_RETURN_URL,
                }
            )
        except BillingError as exc:
            return _billing_error_response(exc)
        except stripe.error.StripeError as exc:
            return _stripe_error_response(exc)

        return Response({'url': _get(session, 'url')})


class ConfirmCheckoutView(APIView):
    """Confirm a Checkout Session after the browser returns from Stripe.

    Webhooks remain the source of truth for renewals and cancellations; this
    endpoint makes the first subscription visible immediately in the UI.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        session_id = request.data.get('session_id')
        if not session_id:
            return Response(
                {'detail': 'session_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        company = _company_for_user(request.user)
        if not company:
            return Response(
                {'detail': 'No company is associated with this account.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            client = get_stripe_client()
            checkout_session = client.v1.checkout.sessions.retrieve(
                session_id,
                params={'expand': ['subscription', 'subscription.items.data.price']},
            )

            if _get(checkout_session, 'status') != 'complete':
                return Response(
                    {'detail': 'This Checkout Session is not complete.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            session_company = _company_from_reference(
                _get(checkout_session, 'client_reference_id'),
                _metadata(checkout_session),
            )
            if not session_company or session_company.id != company.id:
                return Response(
                    {'detail': 'This Checkout Session belongs to another company.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            stripe_subscription = retrieve_subscription(
                client, _get(checkout_session, 'subscription')
            )
            subscription = sync_subscription_from_stripe(
                stripe_subscription, company=company
            )
            if not subscription:
                return Response(
                    {'detail': 'No subscription was found in this Checkout Session.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except BillingError as exc:
            return _billing_error_response(exc)
        except stripe.error.StripeError as exc:
            return _stripe_error_response(exc)

        return Response(serialize_subscription(subscription, company))


@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhookView(APIView):
    """Apply Stripe subscription lifecycle events to the local database."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        webhook_secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '') or ''
        if not webhook_secret:
            return Response(
                {'detail': 'Stripe webhook secret is not configured.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        signature = request.META.get('HTTP_STRIPE_SIGNATURE')
        if not signature:
            return Response(
                {'detail': 'Missing Stripe-Signature header.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            event = stripe.Webhook.construct_event(
                request.body, signature, webhook_secret
            )
        except ValueError:
            return Response(
                {'detail': 'Invalid webhook payload.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except stripe.error.SignatureVerificationError:
            return Response(
                {'detail': 'Invalid webhook signature.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        event_type = _get(event, 'type')
        obj = _get(_get(event, 'data', {}), 'object', {})

        if event_type == 'checkout.session.completed' and _get(obj, 'mode') == 'subscription':
            company = _company_from_reference(
                _get(obj, 'client_reference_id'), _metadata(obj)
            )
            try:
                client = get_stripe_client()
                stripe_subscription = retrieve_subscription(
                    client, _get(obj, 'subscription')
                )
                sync_subscription_from_stripe(stripe_subscription, company=company)
            except BillingError as exc:
                return _billing_error_response(exc)
            except stripe.error.StripeError as exc:
                return _stripe_error_response(exc)

        elif event_type and event_type.startswith('customer.subscription.'):
            sync_subscription_from_stripe(obj)

        elif event_type == 'invoice.payment_failed':
            invoice_subscription = _get(obj, 'subscription')
            if isinstance(invoice_subscription, str):
                local = Subscription.objects.filter(
                    stripe_subscription_id=invoice_subscription
                ).first()
                if local:
                    local.status = 'past_due'
                    local.save()

        return Response({'received': True})
