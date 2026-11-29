"""Stripe subscription helpers shared by the billing API views.

The Stripe secret key can be provided either directly through
``STRIPE_SECRET_KEY`` or through a file whose path is given by
``STRIPE_SECRET_KEY_FILE`` (useful for local development with a test key).
"""

import logging
import math
import os
from datetime import datetime
from datetime import timedelta
from datetime import timezone as dt_timezone

import stripe
from django.conf import settings
from django.utils import timezone

from .models import Company, Subscription

logger = logging.getLogger(__name__)

GIGABYTE = 1024 * 1024 * 1024

PLAN_LIMITS = {
    'starter': {'storage_limit_bytes': 1 * GIGABYTE, 'ai_minutes_quota': 0},
    'team': {'storage_limit_bytes': 10 * GIGABYTE, 'ai_minutes_quota': 300},
    'business': {'storage_limit_bytes': 100 * GIGABYTE, 'ai_minutes_quota': 1500},
}

# Lookup keys expected on the Stripe Prices of the test account. Each key maps
# to the plan stored in the database and its billing cycle.
LOOKUP_KEYS = {
    'smart_todo_starter_month': ('starter', 'month'),
    'smart_todo_starter_year': ('starter', 'year'),
    'smart_todo_team_month': ('team', 'month'),
    'smart_todo_team_year': ('team', 'year'),
    'smart_todo_business_month': ('business', 'month'),
    'smart_todo_business_year': ('business', 'year'),
}

# Optional overrides when Stripe Price IDs are preferred over lookup keys.
PRICE_ID_ENV_VARS = {
    lookup_key: 'STRIPE_PRICE_{}_{}'.format(plan.upper(), cycle.upper())
    for lookup_key, (plan, cycle) in LOOKUP_KEYS.items()
}

STRIPE_STATUS_MAP = {
    'active': 'active',
    'trialing': 'trialing',
    'past_due': 'past_due',
    'canceled': 'canceled',
    'incomplete': 'incomplete',
    'incomplete_expired': 'incomplete',
    'unpaid': 'unpaid',
    'paused': 'canceled',
}

# SuperAdmins gèrent la plateforme entière : aucun abonnement ne doit limiter
# leur accès, même lorsqu'ils n'ont pas d'entreprise associée.
SUPERADMIN_SUBSCRIPTION = {
    'plan': 'unlimited',
    'status': 'active',
    'current_period_end': None,
    'storage_used': 0,
    'storage_limit_bytes': None,
    'ai_minutes_used': 0,
    'ai_minutes_quota': None,
    'full_access': True,
    'is_trial': False,
    'trial_end': None,
    'trial_days_remaining': 0,
    'trial_expired': False,
}


class BillingError(Exception):
    """Base class for expected billing errors reported to API clients."""


class BillingNotConfigured(BillingError):
    """Raised when Stripe credentials or configuration are missing."""


def _get(obj, key, default=None):
    """Read a field from a StripeObject (v17 no longer inherits from dict)."""
    if obj is None:
        return default
    try:
        return obj[key]
    except (KeyError, TypeError, IndexError):
        return getattr(obj, key, default)


def _metadata(obj):
    value = _get(obj, 'metadata', None)
    return value if hasattr(value, 'get') else {}


def get_stripe_client():
    """Build a Stripe client from settings or from the configured key file."""
    api_key = getattr(settings, 'STRIPE_SECRET_KEY', '') or ''
    api_key = str(api_key).strip()

    if not api_key:
        raise BillingNotConfigured(
            'Stripe is not configured. Set STRIPE_SECRET_KEY (sk_test_...) or '
            'STRIPE_SECRET_KEY_FILE in the environment.'
        )

    if not api_key.startswith(('sk_', 'rk_')):
        # The file used to contain an API key ID (mk_...), which Stripe cannot
        # authenticate with. Fail early with an actionable message.
        raise BillingNotConfigured(
            'STRIPE_SECRET_KEY must be a Stripe secret key (sk_test_...), not a '
            'key ID (mk_...). Copy the secret value from the Stripe Dashboard.'
        )

    if api_key.startswith(('sk_live_', 'rk_live_')) and not getattr(
        settings, 'STRIPE_ALLOW_LIVE', False
    ):
        raise BillingNotConfigured(
            'A live Stripe key is configured but this environment is test-only. '
            'Use a sk_test_... key or set STRIPE_ALLOW_LIVE=True explicitly.'
        )

    return stripe.StripeClient(api_key)


def resolve_price_id(client, lookup_key):
    """Resolve a frontend lookup key to a Stripe Price ID."""
    if lookup_key not in LOOKUP_KEYS:
        raise BillingError('Unknown price lookup key: {}'.format(lookup_key))

    env_var = PRICE_ID_ENV_VARS[lookup_key]
    configured_price_id = os.getenv(env_var, '').strip()
    if configured_price_id:
        return configured_price_id

    prices = client.v1.prices.list(
        params={'lookup_keys': [lookup_key], 'active': True, 'limit': 1}
    )
    data = _get(prices, 'data', []) or []
    if not data:
        raise BillingError(
            'No active Stripe price found for lookup key "{}". Create it in '
            'Stripe or set {}.'.format(lookup_key, env_var)
        )
    return _get(data[0], 'id')


def get_or_create_customer(client, company, user):
    """Return a Stripe customer ID, creating the customer if necessary."""
    subscription = Subscription.objects.filter(company=company).first()
    if subscription and subscription.stripe_customer_id:
        return subscription.stripe_customer_id

    customer_params = {
        'name': company.name,
        'metadata': {
            'company_id': str(company.id),
            'user_id': str(user.id),
        },
    }
    email = getattr(user, 'email', '') or ''
    if email:
        customer_params['email'] = email

    customer = client.v1.customers.create(params=customer_params)
    customer_id = _get(customer, 'id')

    if subscription:
        subscription.stripe_customer_id = customer_id
        subscription.save()
    else:
        # Placeholder row: incomplete status keeps workspace access locked
        # until the first successful checkout.
        Subscription.objects.create(
            company=company,
            plan='starter',
            billing_cycle='month',
            status='incomplete',
            stripe_customer_id=customer_id,
        )

    return customer_id


def start_free_trial(company):
    """Grant a brand-new company a local free trial, without calling Stripe.

    The trial grants workspace access for ``TRIAL_DAYS`` days. Once it expires
    the subscription gate locks the workspace until an admin checks out a paid
    plan; no charge is ever created for the trial itself.
    """
    now = timezone.now()
    trial_plan = getattr(settings, 'TRIAL_PLAN', 'team')
    trial_days = int(getattr(settings, 'TRIAL_DAYS', 30))

    subscription, _ = Subscription.objects.get_or_create(
        company=company,
        defaults={
            'plan': trial_plan,
            'billing_cycle': 'month',
            'status': 'trialing',
        },
    )
    subscription.plan = trial_plan
    subscription.status = 'trialing'
    subscription.trial_start = now
    subscription.trial_end = now + timedelta(days=trial_days)
    subscription.save()
    return subscription


def _datetime_from_timestamp(value):
    """Convert a Stripe Unix timestamp to an aware datetime."""
    if not value:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=dt_timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _company_from_reference(client_reference_id, metadata=None):
    metadata = metadata or {}
    raw_id = client_reference_id or metadata.get('company_id')
    if not raw_id:
        return None
    try:
        return Company.objects.filter(id=int(raw_id)).first()
    except (TypeError, ValueError):
        return None


def resolve_plan_from_subscription(stripe_subscription):
    """Extract (plan, cycle) from Stripe metadata or price lookup keys."""
    metadata = _metadata(stripe_subscription)

    plan = metadata.get('plan')
    cycle = metadata.get('billing_cycle')
    if (plan, cycle) in {(p, c) for p, c in LOOKUP_KEYS.values()}:
        return plan, cycle

    lookup_key = metadata.get('price_lookup_key')
    if lookup_key in LOOKUP_KEYS:
        return LOOKUP_KEYS[lookup_key]

    items = _get(stripe_subscription, 'items', None)
    for item in _get(items, 'data', []) or []:
        price = _get(item, 'price', None)
        price_lookup_key = _get(price, 'lookup_key')
        if price_lookup_key in LOOKUP_KEYS:
            return LOOKUP_KEYS[price_lookup_key]

        price_id = _get(price, 'id')
        if price_id:
            for key, env_var in PRICE_ID_ENV_VARS.items():
                if os.getenv(env_var, '').strip() == price_id:
                    return LOOKUP_KEYS[key]

    return None, None


def _period_end(stripe_subscription):
    timestamp = _get(stripe_subscription, 'current_period_end')
    if not timestamp:
        items = _get(stripe_subscription, 'items', None)
        for item in _get(items, 'data', []) or []:
            timestamp = _get(item, 'current_period_end')
            if timestamp:
                break
    return _datetime_from_timestamp(timestamp)


def _find_subscription(stripe_subscription, company=None):
    subscription_id = _get(stripe_subscription, 'id')
    customer = _get(stripe_subscription, 'customer')
    if hasattr(customer, 'get'):
        customer = customer.get('id')
    customer_id = customer if isinstance(customer, str) else None

    metadata = _metadata(stripe_subscription)
    company_id = metadata.get('company_id')
    queryset = Subscription.objects.select_related('company')

    if subscription_id:
        found = queryset.filter(stripe_subscription_id=subscription_id).first()
        if found:
            return found

    if company is None and company_id:
        company = _company_from_reference(None, metadata)

    if company:
        found = queryset.filter(company=company).first()
        if found:
            return found

    if customer_id:
        found = queryset.filter(stripe_customer_id=customer_id).first()
        if found:
            return found

    if company:
        return Subscription(
            company=company,
            plan='starter',
            billing_cycle='month',
            status='incomplete',
        )

    return None


def sync_subscription_from_stripe(stripe_subscription, company=None):
    """Persist a Stripe subscription (or checkout session) in the database."""
    if stripe_subscription is None:
        return None

    subscription = _find_subscription(stripe_subscription, company=company)
    if subscription is None:
        logger.warning(
            'Ignoring Stripe subscription %s: no matching company',
            _get(stripe_subscription, 'id'),
        )
        return None

    plan, cycle = resolve_plan_from_subscription(stripe_subscription)
    if plan:
        subscription.plan = plan
    if cycle:
        subscription.billing_cycle = cycle

    stripe_status = _get(stripe_subscription, 'status')
    if stripe_status:
        subscription.status = STRIPE_STATUS_MAP.get(stripe_status, 'incomplete')

    customer = _get(stripe_subscription, 'customer')
    if hasattr(customer, 'get'):
        customer = customer.get('id')
    if isinstance(customer, str):
        subscription.stripe_customer_id = customer

    subscription_id = _get(stripe_subscription, 'id')
    if subscription_id:
        subscription.stripe_subscription_id = subscription_id

    period_end = _period_end(stripe_subscription)
    if period_end:
        subscription.current_period_end = period_end

    stripe_trial_start = _datetime_from_timestamp(
        _get(stripe_subscription, 'trial_start')
    )
    stripe_trial_end = _datetime_from_timestamp(_get(stripe_subscription, 'trial_end'))
    if stripe_trial_start:
        subscription.trial_start = stripe_trial_start
    if stripe_trial_end:
        subscription.trial_end = stripe_trial_end
    elif stripe_status and stripe_status != 'trialing':
        # A paid subscription replaces the local free trial.
        subscription.trial_end = None

    subscription.cancel_at_period_end = bool(
        _get(stripe_subscription, 'cancel_at_period_end', False)
    )
    subscription.save()
    return subscription


def serialize_subscription(subscription, company=None):
    """Build the JSON payload returned to the frontend."""
    company = company or subscription.company
    limits = PLAN_LIMITS.get(subscription.plan, {})
    now = timezone.now()
    trial_end = getattr(subscription, 'trial_end', None)
    is_trial = (
        subscription.status == 'trialing'
        and trial_end is not None
        and trial_end > now
    )
    trial_expired = (
        subscription.status == 'trialing'
        and trial_end is not None
        and trial_end <= now
    )
    days_remaining = 0
    if is_trial:
        days_remaining = max(1, math.ceil((trial_end - now).total_seconds() / 86400))

    return {
        'plan': subscription.plan,
        'status': subscription.status,
        'current_period_end': subscription.current_period_end,
        'storage_used': company.storage_used,
        'storage_limit_bytes': limits.get('storage_limit_bytes'),
        'ai_minutes_used': 0,
        'ai_minutes_quota': limits.get('ai_minutes_quota'),
        'is_trial': is_trial,
        'trial_end': trial_end,
        'trial_days_remaining': days_remaining,
        'trial_expired': trial_expired,
    }


def retrieve_subscription(client, value):
    """Accept either an expanded subscription object or a Stripe ID."""
    if value is None:
        return None
    if isinstance(value, str):
        return client.v1.subscriptions.retrieve(value)
    return value
