"""Team and mission-chief selection during mission creation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from api.models import Mission, User


def mission_payload(**overrides):
    start = timezone.now().date() + timedelta(days=2)
    payload = {
        'title': 'Mission équipe',
        'destination_name': 'Paris',
        'start_date': str(start),
        'end_date': str(start + timedelta(days=2)),
        'currency': 'xof',
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_regular_user_can_list_company_users_and_cannot_manage_them(
    api_client, company, user, admin_user, other_user
):
    api_client.force_authenticate(user=user)

    response = api_client.get('/api/users/')
    assert response.status_code == 200
    ids = {item['id'] for item in response.data}
    assert user.id in ids
    assert admin_user.id in ids
    assert other_user.id not in ids

    response = api_client.post('/api/users/', {
        'username': 'new colleague',
        'email': 'colleague@example.com',
        'password': 'pass12345',
    })
    assert response.status_code == 403


@pytest.mark.django_db
def test_auth_users_endpoint_is_available_to_regular_users(
    api_client, user, admin_user, other_user
):
    api_client.force_authenticate(user=user)

    response = api_client.get('/api/auth/users/')
    assert response.status_code == 200
    ids = {item['id'] for item in response.data}
    assert admin_user.id in ids
    assert other_user.id not in ids


@pytest.mark.django_db
def test_regular_user_can_create_mission_with_members_and_chief(
    api_client, company, user, admin_user
):
    api_client.force_authenticate(user=user)

    response = api_client.post('/api/missions/', mission_payload(
        member_ids=[user.id, admin_user.id],
        leader_id=admin_user.id,
    ), format='json')

    assert response.status_code == 201, response.data
    mission = Mission.objects.get(pk=response.data['id'])
    assert mission.company == company
    assert mission.created_by == user
    assert mission.leader == admin_user
    assert set(mission.members.values_list('user_id', flat=True)) == {
        user.id, admin_user.id,
    }
    assert mission.members.get(user=admin_user).is_leader is True


@pytest.mark.django_db
def test_members_and_chief_must_belong_to_the_company(
    api_client, user, other_user
):
    api_client.force_authenticate(user=user)

    members_response = api_client.post('/api/missions/', mission_payload(
        title='Mission cross-company members',
        member_ids=[other_user.id],
    ), format='json')
    assert members_response.status_code == 400
    assert 'member_ids' in members_response.data

    leader_response = api_client.post('/api/missions/', mission_payload(
        title='Mission cross-company chief',
        leader_id=other_user.id,
    ), format='json')
    assert leader_response.status_code == 400
    assert 'leader_id' in leader_response.data

    assert not Mission.objects.filter(title__startswith='Mission cross-company').exists()


@pytest.mark.django_db
def test_pending_user_cannot_be_selected_as_member_or_chief(api_client, company, user):
    pending = User.objects.create_user(
        username='pending',
        email='pending@example.com',
        password='pass12345',
        company=company,
        approval_status='pending',
    )
    api_client.force_authenticate(user=user)

    members_response = api_client.post('/api/missions/', mission_payload(
        title='Mission pending member',
        member_ids=[pending.id],
    ), format='json')
    assert members_response.status_code == 400
    assert 'member_ids' in members_response.data

    leader_response = api_client.post('/api/missions/', mission_payload(
        title='Mission pending chief',
        leader_id=pending.id,
    ), format='json')
    assert leader_response.status_code == 400
    assert 'leader_id' in leader_response.data

    assert not Mission.objects.filter(title__startswith='Mission pending').exists()
