"""Company information access for company admins and superadmins."""

import pytest

from api.models import Company


@pytest.mark.django_db
def test_company_admin_sees_only_own_company(
    api_client, admin_user, company, other_company
):
    api_client.force_authenticate(user=admin_user)

    response = api_client.get('/api/companies/')
    assert response.status_code == 200
    assert {item['id'] for item in response.data} == {company.id}
    assert api_client.get(f'/api/companies/{other_company.id}/').status_code == 404


@pytest.mark.django_db
def test_company_admin_can_update_own_company_information(
    api_client, admin_user, company
):
    api_client.force_authenticate(user=admin_user)

    response = api_client.patch(
        f'/api/companies/{company.id}/',
        {'name': 'Nouveau nom', 'description': 'Nouvelle description'},
        format='json',
    )
    assert response.status_code == 200, response.data
    company.refresh_from_db()
    assert company.name == 'Nouveau nom'
    assert company.description == 'Nouvelle description'


@pytest.mark.django_db
def test_company_admin_cannot_update_billing_or_status_fields(
    api_client, admin_user, company
):
    api_client.force_authenticate(user=admin_user)

    response = api_client.patch(
        f'/api/companies/{company.id}/', {'storage_tier': '10GB'}, format='json'
    )
    assert response.status_code == 403

    response = api_client.patch(
        f'/api/companies/{company.id}/', {'is_active': False}, format='json'
    )
    assert response.status_code == 403

    company.refresh_from_db()
    assert company.is_active is True


@pytest.mark.django_db
def test_company_admin_cannot_create_or_delete_companies(
    api_client, admin_user, company
):
    api_client.force_authenticate(user=admin_user)

    response = api_client.post(
        '/api/companies/',
        {'name': 'Autre entreprise', 'slug': 'autre-entreprise'},
        format='json',
    )
    assert response.status_code == 403
    assert api_client.delete(f'/api/companies/{company.id}/').status_code == 403


@pytest.mark.django_db
def test_superadmin_keeps_full_company_access(
    api_client, superadmin_user, company, other_company
):
    api_client.force_authenticate(user=superadmin_user)

    response = api_client.get('/api/companies/')
    assert response.status_code == 200
    assert {item['id'] for item in response.data} == {company.id, other_company.id}

    response = api_client.patch(
        f'/api/companies/{company.id}/', {'storage_tier': '10GB'}, format='json'
    )
    assert response.status_code == 200, response.data

    response = api_client.post(
        '/api/companies/',
        {'name': 'Troisième entreprise', 'slug': 'troisieme-entreprise'},
        format='json',
    )
    assert response.status_code == 201, response.data
    assert Company.objects.filter(slug='troisieme-entreprise').exists()
