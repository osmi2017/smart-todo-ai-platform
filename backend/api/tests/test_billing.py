import json
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import jwt
import pytest
from django.conf import settings
from django.utils import timezone

from api.models import Subscription


def _authenticated_client(api_client, user):
    """Use a real JWT so SubscriptionAccessMiddleware can authenticate too."""
    token = jwt.encode(
        {
            'user_id': user.id,
            'username': user.username,
            'role': user.role,
            'exp': datetime.utcnow() + timedelta(hours=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm='HS256',
    )
    api_client.credentials(HTTP_AUTHORIZATION='Bearer {}'.format(token))
    return api_client


@pytest.fixture
def fake_stripe(monkeypatch):
    """Return a fake StripeClient injected into the billing views."""
    client = MagicMock()
    client.v1.prices.list.return_value = {'data': [{'id': 'price_team_month'}]}
    client.v1.customers.create.return_value = {'id': 'cus_test_123'}
    client.v1.checkout.sessions.create.return_value = {
        'id': 'cs_test_123',
        'url': 'https://checkout.stripe.com/c/pay/cs_test_123',
    }
    client.v1.billing_portal.sessions.create.return_value = {
        'url': 'https://billing.stripe.com/p/session/test'
    }

    monkeypatch.setattr('api.views_billing.get_stripe_client', lambda: client)
    monkeypatch.setattr(settings, 'STRIPE_SECRET_KEY', 'sk_test_dummy', raising=False)
    return client


def test_regular_user_cannot_start_checkout(api_client, user):
    api_client.force_authenticate(user=user)
    response = api_client.post(
        '/api/billing/checkout/', {'price_lookup_key': 'smart_todo_team_month'}
    )
    assert response.status_code == 403


def test_checkout_creates_customer_and_session(api_client, admin_user, company, fake_stripe):
    api_client.force_authenticate(user=admin_user)
    response = api_client.post(
        '/api/billing/checkout/', {'price_lookup_key': 'smart_todo_team_month'}
    )

    assert response.status_code == 200
    assert response.data['url'].endswith('cs_test_123')

    params = fake_stripe.v1.checkout.sessions.create.call_args.kwargs['params']
    assert params['mode'] == 'subscription'
    assert params['line_items'] == [{'price': 'price_team_month', 'quantity': 1}]
    assert params['client_reference_id'] == str(company.id)
    assert params['subscription_data']['metadata']['plan'] == 'team'
    assert params['subscription_data']['metadata']['billing_cycle'] == 'month'
    assert 'session_id={CHECKOUT_SESSION_ID}' in params['success_url']

    subscription = Subscription.objects.get(company=company)
    assert subscription.stripe_customer_id == 'cus_test_123'
    assert subscription.status == 'incomplete'


def test_checkout_rejects_unknown_lookup_key(api_client, admin_user, fake_stripe):
    api_client.force_authenticate(user=admin_user)
    response = api_client.post(
        '/api/billing/checkout/', {'price_lookup_key': 'not_a_real_price'}
    )
    assert response.status_code == 400


def test_key_id_is_rejected_with_actionable_error(api_client, admin_user, monkeypatch):
    monkeypatch.setattr(settings, 'STRIPE_SECRET_KEY', 'mk_12345', raising=False)
    api_client.force_authenticate(user=admin_user)
    response = api_client.post(
        '/api/billing/checkout/', {'price_lookup_key': 'smart_todo_team_month'}
    )
    assert response.status_code == 503
    assert 'sk_test_' in response.data['detail']


def test_live_key_is_rejected_by_default(api_client, admin_user, monkeypatch):
    monkeypatch.setattr(settings, 'STRIPE_SECRET_KEY', 'rk_live_12345', raising=False)
    monkeypatch.setattr(settings, 'STRIPE_ALLOW_LIVE', False, raising=False)
    api_client.force_authenticate(user=admin_user)
    response = api_client.post(
        '/api/billing/checkout/', {'price_lookup_key': 'smart_todo_team_month'}
    )
    assert response.status_code == 503
    assert 'test-only' in response.data['detail']


def test_portal_requires_existing_customer(api_client, admin_user, fake_stripe):
    api_client.force_authenticate(user=admin_user)
    response = api_client.post('/api/billing/portal/')
    assert response.status_code == 400


def test_confirm_checkout_activates_subscription(api_client, admin_user, company, fake_stripe):
    fake_stripe.v1.checkout.sessions.retrieve.return_value = {
        'id': 'cs_test_123',
        'status': 'complete',
        'client_reference_id': str(company.id),
        'subscription': {
            'id': 'sub_test_123',
            'customer': 'cus_test_123',
            'status': 'active',
            'current_period_end': 4102444800,  # 2100-01-01
            'metadata': {
                'company_id': str(company.id),
                'plan': 'team',
                'billing_cycle': 'year',
            },
        },
    }

    api_client.force_authenticate(user=admin_user)
    response = api_client.post(
        '/api/billing/confirm/', {'session_id': 'cs_test_123'}
    )

    assert response.status_code == 200
    assert response.data['plan'] == 'team'
    assert response.data['status'] == 'active'
    assert response.data['storage_limit_bytes'] == 10 * 1024 ** 3

    subscription = Subscription.objects.get(company=company)
    assert subscription.stripe_subscription_id == 'sub_test_123'
    assert subscription.billing_cycle == 'year'


def test_confirm_checkout_rejects_other_company(api_client, admin_user, other_company, fake_stripe):
    fake_stripe.v1.checkout.sessions.retrieve.return_value = {
        'status': 'complete',
        'client_reference_id': str(other_company.id),
        'subscription': {'id': 'sub_other', 'status': 'active'},
    }

    api_client.force_authenticate(user=admin_user)
    response = api_client.post(
        '/api/billing/confirm/', {'session_id': 'cs_test_123'}
    )
    assert response.status_code == 403
    assert not Subscription.objects.filter(stripe_subscription_id='sub_other').exists()


def test_webhook_requires_signature(api_client, monkeypatch):
    monkeypatch.setattr(settings, 'STRIPE_WEBHOOK_SECRET', 'whsec_test', raising=False)
    response = api_client.post('/api/billing/webhook/', {}, content_type='application/json')
    assert response.status_code == 400


def test_webhook_subscription_created_event(api_client, monkeypatch, company):
    monkeypatch.setattr(settings, 'STRIPE_WEBHOOK_SECRET', 'whsec_test', raising=False)
    event = {
        'type': 'customer.subscription.created',
        'data': {
            'object': {
                'id': 'sub_webhook_123',
                'customer': 'cus_webhook_123',
                'status': 'active',
                'cancel_at_period_end': False,
                'current_period_end': 4102444800,
                'metadata': {
                    'company_id': str(company.id),
                    'plan': 'business',
                    'billing_cycle': 'month',
                },
                'items': {'data': []},
            }
        },
    }
    monkeypatch.setattr(
        'api.views_billing.stripe.Webhook.construct_event',
        lambda payload, signature, secret: event,
    )

    response = api_client.post(
        '/api/billing/webhook/',
        {},
        content_type='application/json',
        HTTP_STRIPE_SIGNATURE='t=1,v1=fake',
    )
    assert response.status_code == 200

    subscription = Subscription.objects.get(company=company)
    assert subscription.plan == 'business'
    assert subscription.status == 'active'
    assert subscription.stripe_subscription_id == 'sub_webhook_123'


def test_registration_starts_thirty_day_trial(api_client, db):
    response = api_client.post('/api/auth/register/', {
        'username': 'trialowner',
        'email': 'trialowner@example.com',
        'password': 'trialpass123',
        'password2': 'trialpass123',
        'company_name': 'Trial Company',
    })

    assert response.status_code == 201
    subscription = Subscription.objects.get(company__name='Trial Company')
    now = timezone.now()
    assert subscription.status == 'trialing'
    assert subscription.plan == settings.TRIAL_PLAN
    assert subscription.trial_start is not None
    assert subscription.trial_end > now + timedelta(days=29)
    assert subscription.trial_end < now + timedelta(days=31)


def test_active_trial_allows_workspace_access(api_client, admin_user, company):

    Subscription.objects.create(
        company=company,
        plan='team',
        status='trialing',
        trial_start=timezone.now(),
        trial_end=timezone.now() + timedelta(days=15),
    )
    _authenticated_client(api_client, admin_user)
    response = api_client.get('/api/projects/')
    assert response.status_code != 403


def test_expired_trial_blocks_workspace_access(api_client, admin_user, company):
    Subscription.objects.create(
        company=company,
        plan='team',
        status='trialing',
        trial_start=timezone.now() - timedelta(days=31),
        trial_end=timezone.now() - timedelta(days=1),
    )
    _authenticated_client(api_client, admin_user)
    response = api_client.get('/api/projects/')
    assert response.status_code == 403
    assert json.loads(response.content)['code'] == 'subscription_required'


def test_subscription_endpoint_exposes_trial_state(api_client, admin_user, company):
    subscription = Subscription.objects.create(
        company=company,
        plan='team',
        status='trialing',
        trial_start=timezone.now(),
        trial_end=timezone.now() + timedelta(days=10),
    )
    api_client.force_authenticate(user=admin_user)

    response = api_client.get('/api/billing/subscription/')
    assert response.status_code == 200
    assert response.data['is_trial'] is True
    assert response.data['trial_expired'] is False
    assert response.data['trial_days_remaining'] > 0
    assert response.data['trial_end'] is not None

    subscription.trial_end = timezone.now() - timedelta(minutes=1)
    subscription.save()
    response = api_client.get('/api/billing/subscription/')
    assert response.data['is_trial'] is False
    assert response.data['trial_expired'] is True
    assert response.data['trial_days_remaining'] == 0


def test_paid_subscription_webhook_clears_free_trial(api_client, monkeypatch, company):
    monkeypatch.setattr(settings, 'STRIPE_WEBHOOK_SECRET', 'whsec_test', raising=False)
    subscription = Subscription.objects.create(
        company=company,
        plan='team',
        status='trialing',
        trial_start=timezone.now(),
        trial_end=timezone.now() + timedelta(days=10),
    )
    event = {
        'type': 'customer.subscription.updated',
        'data': {
            'object': {
                'id': 'sub_paid_123',
                'customer': 'cus_paid_123',
                'status': 'active',
                'cancel_at_period_end': False,
                'current_period_end': 4102444800,
                'trial_end': None,
                'metadata': {
                    'company_id': str(company.id),
                    'plan': 'team',
                    'billing_cycle': 'month',
                },
                'items': {'data': []},
            }
        },
    }
    monkeypatch.setattr(
        'api.views_billing.stripe.Webhook.construct_event',
        lambda payload, signature, secret: event,
    )

    response = api_client.post(
        '/api/billing/webhook/',
        {},
        content_type='application/json',
        HTTP_STRIPE_SIGNATURE='t=1,v1=fake',
    )
    assert response.status_code == 200
    subscription.refresh_from_db()
    assert subscription.status == 'active'
    assert subscription.trial_end is None

