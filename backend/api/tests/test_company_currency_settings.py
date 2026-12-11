"""Per-company supported currencies and default-first ordering."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from api.models import CompanyMissionSettings, Mission

CATALOG = {
    'xof': 'CFA franc BCEAO',
    'eur': 'Euro',
    'usd': 'US Dollar',
}


def configure(company, **overrides):
    values = {
        'approval_levels': 1,
        'default_currency': 'xof',
        'supported_currencies': ['xof'],
    }
    values.update(overrides)
    return CompanyMissionSettings.objects.create(company=company, **values)


@pytest.mark.django_db
def test_model_always_returns_default_first():
    settings = CompanyMissionSettings(
        default_currency='eur',
        supported_currencies=['usd', 'eur', 'xof'],
    )
    assert settings.currencies() == ['eur', 'usd', 'xof']


@pytest.mark.django_db
def test_admin_can_configure_supported_currencies_and_default(api_client, admin_user, company):
    api_client.force_authenticate(user=admin_user)

    response = api_client.post('/api/mission-settings/', {
        'default_currency': 'EUR',
        'supported_currencies': ['USD', 'eur'],
    }, format='json')

    assert response.status_code == 201, response.data
    settings = CompanyMissionSettings.objects.get(company=company)
    assert settings.default_currency == 'eur'
    assert settings.supported_currencies == ['eur', 'usd']

    response = api_client.patch(f'/api/mission-settings/{settings.id}/', {
        'default_currency': 'usd',
        'supported_currencies': ['eur'],
    }, format='json')
    assert response.status_code == 200, response.data
    settings.refresh_from_db()
    assert settings.default_currency == 'usd'
    assert settings.supported_currencies == ['usd', 'eur']


@pytest.mark.django_db
def test_regular_user_cannot_change_currency_settings(api_client, user, company):
    settings = configure(company)
    api_client.force_authenticate(user=user)

    response = api_client.patch(f'/api/mission-settings/{settings.id}/', {
        'default_currency': 'usd',
    }, format='json')
    assert response.status_code in (403, 404)


@pytest.mark.django_db
def test_company_admin_is_scoped_to_own_company(
    api_client, admin_user, company, other_company
):
    configure(company)
    configure(other_company, default_currency='usd', supported_currencies=['usd'])
    api_client.force_authenticate(user=admin_user)

    response = api_client.get('/api/mission-settings/')
    assert response.status_code == 200
    assert {item['company'] for item in response.data} == {company.id}


@pytest.mark.django_db
def test_superadmin_can_configure_another_company(
    api_client, superadmin_user, company, other_company
):
    api_client.force_authenticate(user=superadmin_user)

    response = api_client.post(
        f'/api/mission-settings/?company_id={other_company.id}',
        {'default_currency': 'usd', 'supported_currencies': ['eur', 'usd']},
        format='json',
    )
    assert response.status_code == 201, response.data
    settings = CompanyMissionSettings.objects.get(company=other_company)
    assert settings.default_currency == 'usd'
    assert settings.supported_currencies == ['usd', 'eur']
    assert not CompanyMissionSettings.objects.filter(company=company).exists()

    response = api_client.get(f'/api/mission-settings/?company_id={other_company.id}')
    assert response.status_code == 200
    assert [item['company'] for item in response.data] == [other_company.id]


@pytest.mark.django_db
def test_currency_choices_are_supported_only_with_default_first(
    api_client, admin_user, company
):
    configure(company, supported_currencies=['eur', 'xof', 'usd'])
    api_client.force_authenticate(user=admin_user)

    with patch('api.views_mission.get_currency_catalog', return_value=(CATALOG, None)):
        response = api_client.get('/api/mission-settings/currency-choices/')

    assert response.status_code == 200, response.data
    assert response.data['default_currency'] == 'xof'
    assert [item['value'] for item in response.data['currencies']] == ['xof', 'eur', 'usd']
    assert response.data['currencies'][0]['label'].startswith('XOF')
    assert response.data['catalog_unavailable'] is False


@pytest.mark.django_db
def test_currency_choices_fall_back_to_default_when_no_settings(
    api_client, user, company
):
    api_client.force_authenticate(user=user)

    with patch('api.views_mission.get_currency_catalog', return_value=(CATALOG, None)):
        response = api_client.get('/api/mission-settings/currency-choices/')

    assert response.status_code == 200, response.data
    assert response.data['supported_currencies'] == ['xof']
    assert [item['value'] for item in response.data['currencies']] == ['xof']


@pytest.mark.django_db
def test_new_mission_uses_company_default_currency(api_client, user, company):
    configure(company, default_currency='eur', supported_currencies=['eur', 'xof'])
    api_client.force_authenticate(user=user)

    response = api_client.post('/api/missions/', {
        'title': 'Mission devise',
        'destination_name': 'Paris',
        'start_date': str(timezone.now().date() + timedelta(days=2)),
    }, format='json')

    assert response.status_code == 201, response.data
    assert Mission.objects.get(pk=response.data['id']).currency == 'eur'
