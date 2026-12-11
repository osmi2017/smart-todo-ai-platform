"""End-to-end coverage for the mission workflow state machine.

The tests exercise the real services, views, events and migration helpers; no
production code is patched or replaced.  Helpers below build missions directly
through the ORM (bypassing the state machine only for fixture setup) and drive
state changes through ``perform_action`` or the ``api_client`` fixture.
"""

import importlib
from datetime import timedelta
from decimal import Decimal

import pytest
from django.apps import apps as django_apps
from django.utils import timezone

from api.event_handlers import handle_event
from api.events import EventTypes, event_envelope
from api.models import (
    CompanyMissionSettings,
    EventAuditLog,
    EventOutbox,
    File,
    Mission,
    MissionAdvance,
    MissionExpense,
    MissionHistory,
    MissionMember,
    MissionSettlement,
    Notification,
    PerDiemScale,
    User,
)
from api.services.mission_workflow import (
    EVENT_BY_ACTION,
    TRANSITIONS,
    WorkflowError,
    _validate_expense_payload,
    _validate_settlement,
    get_mission_settings,
    perform_action,
)

ALL_STATUSES = [value for value, _label in Mission.STATUS_CHOICES]
ALLOWED_PAIRS = [
    (status, action)
    for status in ALL_STATUSES
    for action in TRANSITIONS
    if status in TRANSITIONS[action][0]
]
FORBIDDEN_PAIRS = [
    (status, action)
    for status in ALL_STATUSES
    for action in TRANSITIONS
    if status not in TRANSITIONS[action][0]
]

REQUESTER_ACTIONS = {'submit', 'resubmit', 'submit_report', 'start'}
APPROVER_ACTIONS = {'approve', 'reject', 'justify_cap'}
FINANCE_ACTIONS = {'record_advance', 'justify_expense', 'settle'}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def today():
    return timezone.now().date()


def make_mission(company, created_by, status='draft', start_date=None, end_date=None, **overrides):
    """Create a mission with realistic defaults; status is only forced in setup."""
    start_date = start_date or today() + timedelta(days=2)
    if end_date is None:
        end_date = start_date + timedelta(days=2)
    fields = {
        'title': 'Mission test',
        'destination_name': 'Paris',
        'cost_per_diem': Decimal('10000.00'),
        'currency': 'xof',
    }
    fields.update(overrides)
    mission = Mission.objects.create(
        company=company,
        created_by=created_by,
        start_date=start_date,
        end_date=end_date,
        **fields,
    )
    if status != 'draft':
        Mission.objects.filter(pk=mission.pk).update(status=status)
    return mission


def add_member(mission, user, is_leader=False):
    return MissionMember.objects.create(mission=mission, user=user, is_leader=is_leader)


def configure_settings(company, **overrides):
    settings, _ = CompanyMissionSettings.objects.get_or_create(company=company)
    defaults = {
        'approval_levels': 1,
        'strict_segregation': False,
        'advance_cap_percent': Decimal('80.00'),
        'receipt_threshold': Decimal('50000.00'),
        'default_currency': 'xof',
        'supported_currencies': ['xof'],
        'budget_policy': 'off',
    }
    defaults.update(overrides)
    many_to_many = {
        key: defaults.pop(key) for key in ('approvers', 'finance_users') if key in defaults
    }
    for field, value in defaults.items():
        setattr(settings, field, value)
    settings.save()
    for field, users in many_to_many.items():
        getattr(settings, field).set(users)
    return settings


def create_expense(mission, amount=Decimal('1000.00'), **overrides):
    fields = {
        'mission': mission,
        'type': 'transport',
        'amount': Decimal(str(amount)),
        'date': today(),
        'currency': mission.currency,
        'justification': 'Dépense déclarée',
        'justified': False,
    }
    fields.update(overrides)
    return MissionExpense.objects.create(**fields)


def create_receipt(company, uploaded_by, name='recu.pdf'):
    return File.objects.create(
        name=name,
        file='receipts/' + name,
        mime_type='application/pdf',
        size_bytes=1024,
        company=company,
        uploaded_by=uploaded_by,
    )


def action_data(action, **overrides):
    data = {
        'submit': {},
        'justify_cap': {'justification': 'Demande exceptionnelle justifiée'},
        'approve': {},
        'reject': {'comment': 'Rejeté pour motif valable'},
        'resubmit': {},
        'start': {},
        'record_advance': {
            'amount': '1000.00',
            'date': str(today()),
            'method': 'bank_transfer',
        },
        'submit_report': {},
        'justify_expense': {'justification': 'Dépense validée'},
        'settle': {},
        'cancel': {'comment': 'Annulé'},
    }.get(action, {}).copy()
    data.update(overrides)
    return data


def mission_events(mission):
    return EventOutbox.objects.filter(
        aggregate_type='mission', aggregate_id=str(mission.id)
    )


def assert_workflow_error(exc, field, code, status_code=400):
    assert isinstance(exc.value, WorkflowError)
    assert exc.value.status == status_code
    assert exc.value.payload[field][0]['code'] == code


# ---------------------------------------------------------------------------
# 1. Transition table -- every allowed and forbidden (state, action) pair
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    'status,action', ALLOWED_PAIRS, ids=[f'{s}-{a}' for s, a in ALLOWED_PAIRS]
)
def test_allowed_transition(status, action, company, user, admin_user, superadmin_user):
    configure_settings(company)
    requester, approver, finance = user, admin_user, superadmin_user
    mission = make_mission(
        company, requester, status=status, mission_report='Rapport de mission'
    )
    add_member(mission, requester, is_leader=True)

    if action == 'approve' and status == 'approved':
        # Self-transition requires two approval levels and a distinct L1 actor.
        settings = get_mission_settings(company)
        settings.approval_levels = 2
        settings.save()
        MissionHistory.objects.create(
            mission=mission,
            actor=finance,
            action='approve',
            from_state='submitted',
            to_state='approved',
        )

    if action == 'justify_expense':
        expense = create_expense(mission)
        data = action_data(action, expense_id=expense.id)
    else:
        data = action_data(action)

    if action in REQUESTER_ACTIONS:
        actor = requester
    elif action in APPROVER_ACTIONS:
        actor = approver
    else:
        actor = finance

    perform_action(mission, action, actor, data)

    mission.refresh_from_db()
    target = TRANSITIONS[action][1]
    assert mission.status == (target if target is not None else status)
    history = mission.history.filter(action=action).order_by('-id').first()
    assert history is not None
    assert history.from_state == status
    assert history.to_state == mission.status
    assert history.actor_id == actor.id
    expected_events = 1 if EVENT_BY_ACTION[action] else 0
    assert mission_events(mission).count() == expected_events


@pytest.mark.django_db
@pytest.mark.parametrize(
    'status,action', FORBIDDEN_PAIRS, ids=[f'{s}-{a}' for s, a in FORBIDDEN_PAIRS]
)
def test_forbidden_transition(status, action, company, user):
    configure_settings(company)
    mission = make_mission(
        company, user, status=status, mission_report='Rapport de mission'
    )
    expected_code = 'already_approved' if (status, action) == ('approved', 'approve') else 'invalid_transition'
    expected_status = 409

    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, action, user, action_data(action))
    assert_workflow_error(exc, 'status', expected_code, expected_status)

    assert not MissionHistory.objects.filter(mission=mission).exists()
    assert mission_events(mission).count() == 0
    mission.refresh_from_db()
    assert mission.status == status


@pytest.mark.django_db
def test_second_approval_level_requires_different_approver(company, user, admin_user, superadmin_user):
    settings = configure_settings(company, approval_levels=2)
    mission = make_mission(company, user, status='submitted')
    perform_action(mission, 'approve', admin_user)
    mission.refresh_from_db()
    assert mission.status == 'approved'

    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'approve', admin_user)
    assert_workflow_error(exc, 'status', 'self_approval', 403)

    perform_action(mission, 'approve', superadmin_user)
    mission.refresh_from_db()
    assert mission.status == 'approved'
    assert MissionHistory.objects.filter(mission=mission, action='approve').count() == 2


@pytest.mark.django_db
def test_resubmit_is_allowed_from_approved_and_rejected(company, user, admin_user):
    configure_settings(company)
    for index, status in enumerate(('approved', 'rejected')):
        mission = make_mission(
            company, user, status=status,
            start_date=today() + timedelta(days=10 + index * 5),
        )
        perform_action(mission, 'resubmit', user, {'cost_per_diem': '12345.00'})
        mission.refresh_from_db()
        assert mission.status == 'submitted'
        assert mission.approved_at is None
        assert mission.submitted_at is not None
        assert mission.cost_per_diem == Decimal('12345.00')


# ---------------------------------------------------------------------------
# 2. Validation rules and boundary values
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    'start_offset,end_offset,error_field,error_code',
    [
        (2, 2, None, None),       # end == start is valid
        (2, 1, 'end_date', 'invalid_date_range'),
        (0, 2, None, None),       # starting today is valid
        (-1, 1, 'start_date', 'start_date_in_past'),
    ],
    ids=['end_equals_start', 'end_before_start', 'start_today', 'start_yesterday'],
)
def test_date_boundaries(start_offset, end_offset, error_field, error_code, company, user):
    configure_settings(company)
    mission = make_mission(
        company,
        user,
        start_date=today() + timedelta(days=start_offset),
        end_date=today() + timedelta(days=end_offset),
    )
    if error_code:
        with pytest.raises(WorkflowError) as exc:
            perform_action(mission, 'submit', user)
        assert_workflow_error(exc, error_field, error_code)
        mission.refresh_from_db()
        assert mission.status == 'draft'
    else:
        perform_action(mission, 'submit', user)
        mission.refresh_from_db()
        assert mission.status == 'submitted'


@pytest.mark.django_db
def test_overlapping_active_mission_is_rejected(company, user):
    configure_settings(company)
    make_mission(
        company,
        user,
        status='submitted',
        title='Mission déjà active',
        start_date=today() + timedelta(days=2),
        end_date=today() + timedelta(days=4),
    )
    candidate = make_mission(
        company,
        user,
        title='Nouvelle mission',
        start_date=today() + timedelta(days=4),
        end_date=today() + timedelta(days=6),
    )
    with pytest.raises(WorkflowError) as exc:
        perform_action(candidate, 'submit', user)
    assert_workflow_error(exc, 'start_date', 'overlapping_mission')

    # The day after the active mission ends is not an overlap.
    Mission.objects.filter(pk=candidate.pk).update(start_date=today() + timedelta(days=5))
    candidate.refresh_from_db()
    perform_action(candidate, 'submit', user)
    candidate.refresh_from_db()
    assert candidate.status == 'submitted'


@pytest.mark.django_db
def test_per_diem_cap_exact_and_one_unit_over_with_justification(company, user, admin_user):
    configure_settings(company)
    PerDiemScale.objects.create(
        company=company, zone_name='Paris', daily_rate=Decimal('10000.00')
    )
    exact = make_mission(
        company, user, cost_per_diem=Decimal('30000.00'),
        start_date=today() + timedelta(days=2), end_date=today() + timedelta(days=4),
    )
    perform_action(exact, 'submit', user)
    exact.refresh_from_db()
    assert exact.status == 'submitted'

    over = make_mission(
        company, user, cost_per_diem=Decimal('30000.01'),
        start_date=today() + timedelta(days=10), end_date=today() + timedelta(days=12),
    )
    with pytest.raises(WorkflowError) as exc:
        perform_action(over, 'submit', user)
    assert_workflow_error(exc, 'cost_per_diem', 'per_diem_cap_exceeded')

    perform_action(over, 'justify_cap', admin_user, {'justification': 'Zone dangereuse'})
    over.refresh_from_db()
    assert over.per_diem_justification == 'Zone dangereuse'
    assert over.per_diem_justification_by_id == admin_user.id
    assert over.per_diem_justified_at is not None

    perform_action(over, 'submit', user)
    over.refresh_from_db()
    assert over.status == 'submitted'


@pytest.mark.django_db
def test_currency_support_and_expense_payload_validation(company, user):
    settings = configure_settings(
        company, supported_currencies=['xof', 'eur'], default_currency='xof'
    )
    mission = make_mission(company, user, currency='usd')
    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'submit', user)
    assert_workflow_error(exc, 'currency', 'unsupported_currency')

    mission.currency = 'eur'
    mission.save(update_fields=['currency'])
    perform_action(mission, 'submit', user)
    mission.refresh_from_db()
    assert mission.currency == 'eur'

    settings = get_mission_settings(company)
    payload = {'amount': '10.00', 'type': 'transport', 'date': str(today())}
    with pytest.raises(WorkflowError) as exc:
        _validate_expense_payload(mission, dict(payload, currency='xof'), settings)
    assert_workflow_error(exc, 'currency', 'currency_mismatch')
    # An unsupported currency is only reported once it matches the mission
    # currency (mismatch is checked first by the validator).
    mission.currency = 'usd'
    with pytest.raises(WorkflowError) as exc:
        _validate_expense_payload(mission, dict(payload, currency='usd'), settings)
    assert_workflow_error(exc, 'currency', 'unsupported_currency')
    mission.currency = 'eur'
    amount, currency, receipt, expense_date = _validate_expense_payload(
        mission, dict(payload, currency='eur'), settings
    )
    assert amount == Decimal('10.00')
    assert currency == 'eur'
    assert receipt is None
    assert expense_date == today()


@pytest.mark.django_db
def test_advance_cap_exact_and_one_unit_over(company, user, admin_user):
    configure_settings(company, advance_cap_percent=Decimal('80.00'))
    exact = make_mission(company, user, status='approved')
    perform_action(
        exact, 'record_advance', admin_user,
        {'amount': '24000.00', 'date': str(today()), 'method': 'cash'},
    )
    assert MissionAdvance.objects.get(mission=exact).amount == Decimal('24000.00')

    over = make_mission(company, user, status='approved')
    with pytest.raises(WorkflowError) as exc:
        perform_action(
            over, 'record_advance', admin_user,
            {'amount': '24000.01', 'date': str(today()), 'method': 'cash'},
        )
    assert_workflow_error(exc, 'amount', 'advance_cap_exceeded')
    assert not MissionAdvance.objects.filter(mission=over).exists()


@pytest.mark.django_db
def test_receipt_threshold_exact_and_one_unit_over(company, user):
    configure_settings(company, receipt_threshold=Decimal('50000.00'))
    exact = make_mission(
        company, user, status='in_progress', mission_report='Rapport'
    )
    create_expense(exact, Decimal('50000.00'))
    perform_action(exact, 'submit_report', user)
    exact.refresh_from_db()
    assert exact.status == 'report_submitted'

    over = make_mission(company, user, status='in_progress', mission_report='Rapport')
    expense = create_expense(over, Decimal('50000.01'))
    with pytest.raises(WorkflowError) as exc:
        perform_action(over, 'submit_report', user)
    assert_workflow_error(exc, 'expenses', 'receipt_required')

    expense.receipt = create_receipt(company, user)
    expense.save(update_fields=['receipt'])
    perform_action(over, 'submit_report', user)
    over.refresh_from_db()
    assert over.status == 'report_submitted'


@pytest.mark.django_db
def test_report_is_required_to_submit_report(company, user):
    configure_settings(company)
    mission = make_mission(company, user, status='in_progress', mission_report='  ')
    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'submit_report', user)
    assert_workflow_error(exc, 'mission_report', 'report_required')

    mission.mission_report = 'Rapport complet'
    mission.save(update_fields=['mission_report'])
    perform_action(mission, 'submit_report', user)
    mission.refresh_from_db()
    assert mission.status == 'report_submitted'


@pytest.mark.django_db
def test_settlement_requires_all_expenses_justified(company, user, admin_user):
    configure_settings(company)
    mission = make_mission(company, user, status='report_submitted')
    create_expense(mission, Decimal('1000.00'), justified=True)
    unjustified = create_expense(mission, Decimal('500.00'), justified=False)

    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'settle', admin_user)
    assert_workflow_error(exc, 'expenses', 'expenses_not_justified')
    assert not MissionSettlement.objects.filter(mission=mission).exists()

    perform_action(
        mission, 'justify_expense', admin_user,
        {'expense_id': unjustified.id, 'justification': 'Justifié a posteriori'},
    )
    unjustified.refresh_from_db()
    assert unjustified.justified is True
    assert unjustified.justified_by_id == admin_user.id

    perform_action(mission, 'settle', admin_user)
    settlement = MissionSettlement.objects.get(mission=mission)
    assert settlement.amount == Decimal('1500.00')
    assert settlement.direction == 'company_owes'


@pytest.mark.django_db
@pytest.mark.parametrize(
    'expense_amount,advance_amount,expected_amount,expected_direction',
    [
        (Decimal('1000.00'), None, Decimal('1000.00'), 'company_owes'),
        (Decimal('1000.00'), Decimal('1500.00'), Decimal('-500.00'), 'traveller_refunds'),
        (Decimal('1000.00'), Decimal('1000.00'), Decimal('0.00'), 'none'),
    ],
    ids=['company_owes', 'traveller_refunds', 'zero'],
)
def test_settlement_signed_amounts(
    expense_amount, advance_amount, expected_amount, expected_direction,
    company, user, admin_user,
):
    configure_settings(company)
    mission = make_mission(company, user, status='report_submitted')
    create_expense(mission, expense_amount, justified=True)
    if advance_amount is not None:
        MissionAdvance.objects.create(
            mission=mission, amount=advance_amount, date=today(),
            method='cash', recorded_by=admin_user,
        )

    amount, direction, total = _validate_settlement(mission)
    assert (amount, direction, total) == (
        expected_amount, expected_direction, expense_amount
    )

    perform_action(mission, 'settle', admin_user)
    settlement = MissionSettlement.objects.get(mission=mission)
    assert settlement.amount == expected_amount
    assert settlement.direction == expected_direction
    event = mission_events(mission).get(event_type=EventTypes.MISSION_SETTLED)
    assert Decimal(str(event.payload['amount'])) == expected_amount
    assert event.payload['direction'] == expected_direction
    assert Decimal(str(event.payload['total_approved_expenses'])) == expense_amount


@pytest.mark.django_db
def test_settlement_caps_per_diem_expense_at_scale(company, user, admin_user):
    configure_settings(company)
    PerDiemScale.objects.create(
        company=company, zone_name='Paris', daily_rate=Decimal('10000.00')
    )
    mission = make_mission(
        company, user, status='report_submitted',
        start_date=today() + timedelta(days=2), end_date=today() + timedelta(days=4),
    )
    create_expense(
        mission, Decimal('50000.00'), type='per_diem', justified=True,
        approved_amount=Decimal('50000.00'),
    )
    amount, direction, total = _validate_settlement(mission)
    assert (amount, direction, total) == (
        Decimal('30000.00'), 'company_owes', Decimal('30000.00')
    )


# ---------------------------------------------------------------------------
# 3. Permissions and segregation of duties
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_requester_cannot_approve_own_mission_even_as_admin(api_client, company, admin_user):
    configure_settings(company)
    mission = make_mission(company, admin_user, status='submitted')

    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'approve', admin_user)
    assert_workflow_error(exc, 'actor', 'self_approval', 403)

    api_client.force_authenticate(user=admin_user)
    response = api_client.post(f'/api/missions/{mission.id}/approve/', {}, format='json')
    assert response.status_code == 403
    assert response.data['actor'][0]['code'] == 'self_approval'
    mission.refresh_from_db()
    assert mission.status == 'submitted'
    assert not MissionHistory.objects.filter(mission=mission).exists()
    assert mission_events(mission).count() == 0


@pytest.mark.django_db
def test_cross_company_access_is_denied_via_api(api_client, company, user, other_user):
    configure_settings(company)
    mission = make_mission(
        company, user, status='approved', mission_report='Rapport'
    )
    api_client.force_authenticate(user=other_user)

    assert api_client.get(f'/api/missions/{mission.id}/').status_code == 404
    assert api_client.get(f'/api/missions/{mission.id}/history/').status_code == 404
    response = api_client.post(
        f'/api/missions/{mission.id}/start/', {}, format='json'
    )
    assert response.status_code == 404

    response = api_client.post(
        '/api/mission-expenses/',
        {
            'mission': mission.id,
            'type': 'transport',
            'amount': '100.00',
            'date': str(today()),
            'currency': 'xof',
        },
        format='json',
    )
    assert response.status_code == 403
    assert response.data['code'] == 'cross_company_denied'
    mission.refresh_from_db()
    assert mission.status == 'approved'


@pytest.mark.django_db
def test_strict_segregation_blocks_l1_approver_from_finance_actions(
    company, user, admin_user
):
    approver = User.objects.create_user(
        username='approver', email='approver@example.com', password='pass12345',
        role='user', company=company,
    )
    settings = configure_settings(
        company, strict_segregation=True,
        approvers=[approver], finance_users=[approver, admin_user],
    )
    assert settings.strict_segregation is True

    mission = make_mission(company, user, status='submitted')
    perform_action(mission, 'approve', approver)
    mission.refresh_from_db()
    assert mission.status == 'approved'

    with pytest.raises(WorkflowError) as exc:
        perform_action(
            mission, 'record_advance', approver,
            {'amount': '1000.00', 'date': str(today()), 'method': 'cash'},
        )
    assert_workflow_error(exc, 'actor', 'segregation_of_duties', 403)

    Mission.objects.filter(pk=mission.pk).update(status='report_submitted')
    mission.refresh_from_db()
    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'settle', approver)
    assert_workflow_error(exc, 'actor', 'segregation_of_duties', 403)

    # A different finance user can perform both actions.
    Mission.objects.filter(pk=mission.pk).update(status='approved')
    mission.refresh_from_db()
    perform_action(
        mission, 'record_advance', admin_user,
        {'amount': '1000.00', 'date': str(today()), 'method': 'cash'},
    )
    Mission.objects.filter(pk=mission.pk).update(status='report_submitted')
    mission.refresh_from_db()
    perform_action(mission, 'settle', admin_user)
    assert MissionSettlement.objects.filter(mission=mission).exists()


@pytest.mark.django_db
def test_strict_mode_requires_explicit_finance_designation(company, user, admin_user):
    other_admin = User.objects.create_user(
        username='otheradmin', email='otheradmin@example.com', password='pass12345',
        role='admin', company=company,
    )
    configure_settings(company, strict_segregation=True, approvers=[admin_user])
    mission = make_mission(company, user, status='approved')

    with pytest.raises(WorkflowError) as exc:
        perform_action(
            mission, 'record_advance', other_admin,
            {'amount': '1000.00', 'date': str(today()), 'method': 'cash'},
        )
    assert_workflow_error(exc, 'actor', 'finance_required', 403)


@pytest.mark.django_db
def test_finance_role_required_for_advance_and_settlement(company, user, admin_user):
    configure_settings(company)
    approved = make_mission(company, user, status='approved')
    with pytest.raises(WorkflowError) as exc:
        perform_action(
            approved, 'record_advance', user,
            {'amount': '1000.00', 'date': str(today()), 'method': 'cash'},
        )
    assert_workflow_error(exc, 'actor', 'finance_required', 403)

    report = make_mission(company, user, status='report_submitted')
    with pytest.raises(WorkflowError) as exc:
        perform_action(report, 'settle', user)
    assert_workflow_error(exc, 'actor', 'finance_required', 403)

    perform_action(
        approved, 'record_advance', admin_user,
        {'amount': '1000.00', 'date': str(today()), 'method': 'cash'},
    )
    perform_action(report, 'settle', admin_user)
    assert MissionAdvance.objects.filter(mission=approved).exists()
    assert MissionSettlement.objects.filter(mission=report).exists()


@pytest.mark.django_db
def test_superadmin_gets_no_silent_approval_bypass(
    api_client, company, user, superadmin_user
):
    configure_settings(company, strict_segregation=True)
    own_mission = make_mission(company, superadmin_user, status='submitted')

    with pytest.raises(WorkflowError) as exc:
        perform_action(own_mission, 'approve', superadmin_user)
    assert_workflow_error(exc, 'actor', 'self_approval', 403)

    api_client.force_authenticate(user=superadmin_user)
    response = api_client.post(
        f'/api/missions/{own_mission.id}/approve/', {}, format='json'
    )
    assert response.status_code == 403
    assert response.data['actor'][0]['code'] == 'self_approval'

    other_mission = make_mission(company, user, status='approved')
    with pytest.raises(WorkflowError) as exc:
        perform_action(
            other_mission, 'record_advance', superadmin_user,
            {'amount': '1000.00', 'date': str(today()), 'method': 'cash'},
        )
    assert_workflow_error(exc, 'actor', 'finance_required', 403)

    settings = get_mission_settings(company)
    settings.approvers.add(superadmin_user)
    settings.finance_users.add(superadmin_user)
    l1_mission = make_mission(company, user, status='submitted')
    perform_action(l1_mission, 'approve', superadmin_user)
    Mission.objects.filter(pk=l1_mission.pk).update(status='report_submitted')
    l1_mission.refresh_from_db()
    with pytest.raises(WorkflowError) as exc:
        perform_action(l1_mission, 'settle', superadmin_user)
    assert_workflow_error(exc, 'actor', 'segregation_of_duties', 403)


# ---------------------------------------------------------------------------
# 4. Events
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_full_workflow_emits_exactly_one_event_per_transition(
    api_client, company, user, admin_user
):
    configure_settings(company)
    mission = make_mission(company, user)
    add_member(mission, user, is_leader=True)
    EventOutbox.objects.all().delete()

    api_client.force_authenticate(user=user)
    assert api_client.post(
        f'/api/missions/{mission.id}/submit/', {}, format='json'
    ).status_code == 200
    assert mission_events(mission).count() == 1

    api_client.force_authenticate(user=admin_user)
    assert api_client.post(
        f'/api/missions/{mission.id}/approve/', {}, format='json'
    ).status_code == 200
    assert mission_events(mission).count() == 2

    duplicate = api_client.post(
        f'/api/missions/{mission.id}/approve/', {}, format='json'
    )
    assert duplicate.status_code == 409
    assert duplicate.data['status'][0]['code'] == 'already_approved'
    assert mission_events(mission).count() == 2

    api_client.force_authenticate(user=user)
    assert api_client.post(
        f'/api/missions/{mission.id}/start/', {}, format='json'
    ).status_code == 200
    assert api_client.patch(
        f'/api/missions/{mission.id}/update_reports/',
        {'mission_report': 'Rapport complet'}, format='json',
    ).status_code == 200
    assert api_client.post(
        f'/api/missions/{mission.id}/submit_report/', {}, format='json'
    ).status_code == 200
    assert mission_events(mission).count() == 4

    api_client.force_authenticate(user=admin_user)
    assert api_client.post(
        f'/api/missions/{mission.id}/settle/', {}, format='json'
    ).status_code == 200

    assert mission_events(mission).count() == 5
    assert sorted(mission_events(mission).values_list('event_type', flat=True)) == sorted([
        EventTypes.MISSION_SUBMITTED,
        EventTypes.MISSION_APPROVED,
        EventTypes.MISSION_STARTED,
        EventTypes.MISSION_REPORT_SUBMITTED,
        EventTypes.MISSION_SETTLED,
    ])


@pytest.mark.django_db
def test_failed_transition_and_failed_validation_emit_no_events(company, user):
    configure_settings(company)
    invalid = make_mission(company, user, status='draft', start_date=today() - timedelta(days=1))
    with pytest.raises(WorkflowError):
        perform_action(invalid, 'submit', user)
    assert mission_events(invalid).count() == 0

    approved = make_mission(company, user, status='approved')
    with pytest.raises(WorkflowError):
        perform_action(approved, 'submit', user)
    assert mission_events(approved).count() == 0
    assert not MissionHistory.objects.filter(mission__in=[invalid, approved]).exists()


@pytest.mark.django_db
def test_audit_consumer_records_mission_event_without_code_changes(company, user):
    configure_settings(company)
    mission = make_mission(company, user)
    perform_action(mission, 'submit', user)
    event = mission_events(mission).get(event_type=EventTypes.MISSION_SUBMITTED)

    envelope = event_envelope(event)
    assert handle_event('audit', envelope) is True
    log = EventAuditLog.objects.get(event_id=event.event_id)
    assert log.event_type == EventTypes.MISSION_SUBMITTED
    assert log.aggregate_type == 'mission'
    assert log.aggregate_id == str(mission.id)
    assert log.company_id == company.id
    assert log.actor_id == user.id
    assert log.payload['mission_id'] == mission.id
    assert log.payload['status'] == 'submitted'

    assert handle_event('audit', envelope) is False
    assert EventAuditLog.objects.filter(event_id=event.event_id).count() == 1


# ---------------------------------------------------------------------------
# 5. Data migration mapping
# ---------------------------------------------------------------------------


class _RealApps:
    """Minimal ``apps`` shim so a migration helper can run on real models."""

    def get_model(self, app_label, model_name):
        assert app_label == 'api'
        return django_apps.get_model(app_label, model_name)


@pytest.mark.django_db
def test_migration_status_maps_and_creates_legacy_settlement(company, user):
    migration = importlib.import_module('api.migrations.0028_mission_workflow_data')
    assert migration.FORWARD_STATUS == {
        'planned': 'draft',
        'in_progress': 'in_progress',
        'completed': 'settled',
        'cancelled': 'cancelled',
    }
    assert migration.BACKWARD_STATUS == {
        'draft': 'planned',
        'submitted': 'planned',
        'approved': 'planned',
        'rejected': 'planned',
        'in_progress': 'in_progress',
        'report_submitted': 'completed',
        'settled': 'completed',
        'cancelled': 'cancelled',
    }

    legacy = {
        status: make_mission(company, user, status=status, title=f'Legacy {status}')
        for status in ('planned', 'in_progress', 'completed', 'cancelled')
    }
    untouched = make_mission(company, user, status='draft', title='Already current')

    migration.migrate_statuses(
        _RealApps(), migration.FORWARD_STATUS, create_legacy_settlement=True
    )
    for mission in list(legacy.values()) + [untouched]:
        mission.refresh_from_db()
    assert legacy['planned'].status == 'draft'
    assert legacy['in_progress'].status == 'in_progress'
    assert legacy['completed'].status == 'settled'
    assert legacy['cancelled'].status == 'cancelled'
    assert untouched.status == 'draft'

    settlement = MissionSettlement.objects.get(mission=legacy['completed'])
    assert settlement.amount == Decimal('0.00')
    assert settlement.direction == 'none'
    assert settlement.recorded_by_id == user.id
    assert settlement.snapshot['legacy'] is True
    assert settlement.snapshot['previous_status'] == 'completed'
    assert MissionSettlement.objects.count() == 1

    migration.migrate_statuses(_RealApps(), migration.BACKWARD_STATUS)
    for mission in list(legacy.values()) + [untouched]:
        mission.refresh_from_db()
    assert legacy['planned'].status == 'planned'
    assert legacy['in_progress'].status == 'in_progress'
    assert legacy['completed'].status == 'completed'
    assert legacy['cancelled'].status == 'cancelled'
    assert untouched.status == 'planned'
    assert not MissionSettlement.objects.filter(snapshot__legacy=True).exists()


# ---------------------------------------------------------------------------
# 6. Immutability
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    'status',
    ['draft', 'submitted', 'approved', 'in_progress', 'report_submitted', 'cancelled'],
)
def test_generic_patch_cannot_change_status(api_client, company, user, status):
    mission = make_mission(company, user, status=status)
    api_client.force_authenticate(user=user)
    response = api_client.patch(
        f'/api/missions/{mission.id}/', {'status': 'settled'}, format='json'
    )
    assert response.status_code == 400
    assert response.data['status'][0]['code'] == 'status_read_only'
    mission.refresh_from_db()
    assert mission.status == status
    assert not MissionHistory.objects.filter(mission=mission).exists()
    assert mission_events(mission).count() == 0


@pytest.mark.django_db
def test_cost_fields_locked_after_approval(api_client, company, user):
    mission = make_mission(company, user, status='approved', cost_per_diem=Decimal('10000.00'))
    api_client.force_authenticate(user=user)

    generic = api_client.patch(
        f'/api/missions/{mission.id}/', {'cost_per_diem': '20000.00'}, format='json'
    )
    assert generic.status_code == 400
    assert generic.data['cost_per_diem'][0]['code'] == 'mission_locked'

    dedicated = api_client.patch(
        f'/api/missions/{mission.id}/update_costs/',
        {'cost_per_diem': '20000.00'}, format='json',
    )
    assert dedicated.status_code == 409
    assert dedicated.data['cost_per_diem'][0]['code'] == 'mission_locked'

    mission.refresh_from_db()
    assert mission.cost_per_diem == Decimal('10000.00')


@pytest.mark.django_db
def test_resubmit_allows_cost_edit_and_clears_approval(api_client, company, user):
    mission = make_mission(company, user, status='rejected', cost_per_diem=Decimal('10000.00'))
    Mission.objects.filter(pk=mission.pk).update(approved_at=timezone.now())
    MissionAdvance.objects.create(
        mission=mission, amount=Decimal('100.00'), date=today(),
        method='cash', recorded_by=user,
    )
    api_client.force_authenticate(user=user)

    response = api_client.post(
        f'/api/missions/{mission.id}/resubmit/',
        {'cost_per_diem': '12000.00'}, format='json',
    )
    assert response.status_code == 200
    assert response.data['status'] == 'submitted'
    assert Decimal(response.data['cost_per_diem']) == Decimal('12000.00')

    mission.refresh_from_db()
    assert mission.status == 'submitted'
    assert mission.cost_per_diem == Decimal('12000.00')
    assert mission.approved_at is None
    assert mission.submitted_at is not None
    assert not MissionAdvance.objects.filter(mission=mission).exists()
    history = MissionHistory.objects.get(mission=mission)
    assert (history.action, history.from_state, history.to_state) == (
        'resubmit', 'rejected', 'submitted'
    )


@pytest.mark.django_db
def test_settled_mission_rejects_all_edits(api_client, company, user):
    mission = make_mission(
        company, user, status='settled', cost_per_diem=Decimal('10000.00'),
        mission_report='Rapport initial', title='Mission réglée',
    )
    expense = create_expense(mission, Decimal('100.00'))
    api_client.force_authenticate(user=user)

    generic = api_client.patch(
        f'/api/missions/{mission.id}/', {'title': 'Mission modifiée'}, format='json'
    )
    assert generic.status_code == 400
    assert generic.data['status'][0]['code'] == 'settled_immutable'

    reports = api_client.patch(
        f'/api/missions/{mission.id}/update_reports/',
        {'mission_report': 'Nouveau rapport'}, format='json',
    )
    assert reports.status_code == 409
    assert reports.data['code'] == 'settled_immutable'

    costs = api_client.patch(
        f'/api/missions/{mission.id}/update_costs/',
        {'cost_per_diem': '1.00'}, format='json',
    )
    assert costs.status_code == 409
    assert costs.data['cost_per_diem'][0]['code'] == 'mission_locked'

    updated = api_client.patch(
        f'/api/mission-expenses/{expense.id}/', {'amount': '999.00'}, format='json'
    )
    assert updated.status_code == 403
    assert updated.data['code'] == 'settled_immutable'

    deleted = api_client.delete(f'/api/mission-expenses/{expense.id}/')
    assert deleted.status_code == 403
    assert deleted.data['code'] == 'settled_immutable'

    created = api_client.post(
        '/api/mission-expenses/',
        {
            'mission': mission.id,
            'type': 'transport',
            'amount': '100.00',
            'date': str(today()),
            'currency': 'xof',
        },
        format='json',
    )
    assert created.status_code == 409
    assert created.data['mission'][0]['code'] == 'expenses_not_open'

    mission.refresh_from_db()
    expense.refresh_from_db()
    assert mission.title == 'Mission réglée'
    assert mission.cost_per_diem == Decimal('10000.00')
    assert mission.mission_report == 'Rapport initial'
    assert MissionExpense.objects.filter(mission=mission).count() == 1


# ---------------------------------------------------------------------------
# 7. History timeline and append-only behaviour
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_history_timeline_endpoint_is_append_only(api_client, company, user, admin_user):
    configure_settings(company)
    mission = make_mission(company, user)
    api_client.force_authenticate(user=user)
    assert api_client.post(
        f'/api/missions/{mission.id}/submit/', {}, format='json'
    ).status_code == 200

    api_client.force_authenticate(user=admin_user)
    assert api_client.post(
        f'/api/missions/{mission.id}/reject/', {'comment': 'Pièce manquante'}, format='json'
    ).status_code == 200

    api_client.force_authenticate(user=user)
    assert api_client.post(
        f'/api/missions/{mission.id}/resubmit/', {}, format='json'
    ).status_code == 200

    history = api_client.get(f'/api/missions/{mission.id}/history/')
    timeline = api_client.get(f'/api/missions/{mission.id}/timeline/')
    assert history.status_code == 200
    assert timeline.status_code == 200
    assert history.data == timeline.data
    assert len(history.data) == 3
    assert [entry['action'] for entry in history.data] == ['submit', 'reject', 'resubmit']
    assert [entry['from_state'] for entry in history.data] == [
        'draft', 'submitted', 'rejected'
    ]
    assert [entry['to_state'] for entry in history.data] == [
        'submitted', 'rejected', 'submitted'
    ]
    assert history.data[1]['comment'] == 'Pièce manquante'
    assert history.data[0]['actor_name'] == user.username
    assert history.data[1]['actor_name'] == admin_user.username
    assert set(history.data[0]) == {
        'id', 'action', 'from_state', 'to_state', 'comment',
        'actor', 'actor_name', 'created_at',
    }

    history_id = history.data[0]['id']
    assert api_client.post(
        '/api/mission-history/', {'mission': mission.id}, format='json'
    ).status_code == 405
    assert api_client.patch(
        f'/api/mission-history/{history_id}/', {'comment': 'Modifié'}, format='json'
    ).status_code == 405
    assert api_client.delete(
        f'/api/mission-history/{history_id}/'
    ).status_code == 405

    stored = MissionHistory.objects.get(pk=history_id)
    assert stored.comment == ''
    assert MissionHistory.objects.filter(mission=mission).count() == 3


# ---------------------------------------------------------------------------
# 8. Fixes found during the implementation audit
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_transport_cost_stays_decimal(api_client, company, user):
    api_client.force_authenticate(user=user)
    response = api_client.post('/api/missions/', {
        'title': 'Mission transport',
        'destination_name': 'Paris',
        'start_date': str(today() + timedelta(days=2)),
        'end_date': str(today() + timedelta(days=3)),
        'cost_transport': '0.00',
        'transports_data': [{'mode': 'taxi', 'description': 'Taxi', 'cout': '12.34'}],
    }, format='json')
    assert response.status_code == 201, response.data
    mission = Mission.objects.get(pk=response.data['id'])
    assert isinstance(mission.cost_transport, Decimal)
    assert mission.cost_transport == Decimal('12.34')


@pytest.mark.django_db
def test_distance_km_is_rounded_to_two_decimals(api_client, user):
    api_client.force_authenticate(user=user)
    response = api_client.post('/api/missions/', {
        'title': 'Mission distance',
        'destination_name': 'Paris',
        'start_date': str(today() + timedelta(days=2)),
        'end_date': str(today() + timedelta(days=3)),
        'distance_km': 12.345,
    }, format='json')
    assert response.status_code == 201, response.data
    mission = Mission.objects.get(pk=response.data['id'])
    assert mission.distance_km == Decimal('12.35')


@pytest.mark.django_db
def test_resubmit_clears_stale_cap_justification(company, user, admin_user):
    configure_settings(company)
    PerDiemScale.objects.create(
        company=company, zone_name='Paris', daily_rate=Decimal('1000.00'), currency='xof'
    )
    stale_fields = {
        'per_diem_justification': 'Ancienne justification',
        'per_diem_justification_by': admin_user,
        'per_diem_justified_at': timezone.now(),
    }

    # A stale justification must not authorize an over-cap resubmission.
    blocked = make_mission(
        company, user, status='rejected', cost_per_diem=Decimal('5000.00')
    )
    Mission.objects.filter(pk=blocked.pk).update(**stale_fields)
    blocked.refresh_from_db()
    with pytest.raises(WorkflowError) as exc:
        perform_action(blocked, 'resubmit', user)
    assert_workflow_error(exc, 'cost_per_diem', 'per_diem_cap_exceeded')

    # A valid resubmission clears the old justification and approval.
    approved = make_mission(
        company, user, status='approved', cost_per_diem=Decimal('5000.00')
    )
    Mission.objects.filter(pk=approved.pk).update(**stale_fields)
    approved.refresh_from_db()
    perform_action(
        approved, 'resubmit', user, {'cost_per_diem': '2000.00'}
    )
    approved.refresh_from_db()
    assert approved.status == 'submitted'
    assert approved.cost_per_diem == Decimal('2000.00')
    assert approved.per_diem_justification == ''
    assert approved.per_diem_justification_by_id is None
    assert approved.per_diem_justified_at is None
    assert approved.approved_at is None


@pytest.mark.django_db
def test_per_diem_scale_currency_must_match_mission(company, user):
    configure_settings(company, supported_currencies=['xof', 'eur'])
    PerDiemScale.objects.create(
        company=company, zone_name='Paris', daily_rate=Decimal('1000.00'), currency='eur'
    )
    mission = make_mission(company, user, currency='xof')
    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'submit', user)
    assert_workflow_error(exc, 'cost_per_diem', 'scale_currency_mismatch')


@pytest.mark.django_db
def test_expense_update_revalidates_currency_and_receipt(
    api_client, company, user, other_company, other_user
):
    mission = make_mission(company, user, status='in_progress')
    expense = create_expense(mission)
    foreign_receipt = create_receipt(other_company, other_user, name='foreign.pdf')
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        f'/api/mission-expenses/{expense.id}/', {'currency': 'eur'}, format='json'
    )
    assert response.status_code == 400
    assert response.data['currency'][0]['code'] == 'currency_mismatch'

    response = api_client.patch(
        f'/api/mission-expenses/{expense.id}/', {'receipt': foreign_receipt.id}, format='json'
    )
    assert response.status_code == 400
    assert response.data['receipt'][0]['code'] == 'receipt_wrong_company'

    draft = make_mission(company, user, status='draft', title='Draft mission')
    draft_expense = create_expense(draft)
    response = api_client.patch(
        f'/api/mission-expenses/{draft_expense.id}/', {'amount': '2000.00'}, format='json'
    )
    assert response.status_code == 409
    assert response.data['mission'][0]['code'] == 'expenses_not_open'


@pytest.mark.django_db
def test_designated_nonmember_can_use_api_without_leaving_company(
    api_client, company, user, other_company, other_user
):
    manager = User.objects.create_user(
        username='designated', email='designated@example.com', password='pass12345',
        role='user', company=company,
    )
    configure_settings(company, approvers=[manager])
    mission = make_mission(company, user, status='submitted')

    api_client.force_authenticate(user=manager)
    assert api_client.get(f'/api/missions/{mission.id}/').status_code == 200
    assert api_client.post(
        f'/api/missions/{mission.id}/approve/', {}, format='json'
    ).status_code == 200
    mission.refresh_from_db()
    assert mission.status == 'approved'

    foreign_mission = make_mission(other_company, other_user)
    assert api_client.get(f'/api/missions/{foreign_mission.id}/').status_code == 404


@pytest.mark.django_db
def test_two_level_approval_notifies_finance_and_blocks_early_advance(
    company, user, admin_user
):
    finance = User.objects.create_user(
        username='finance', email='finance@example.com', password='pass12345',
        role='user', company=company,
    )
    configure_settings(
        company, approval_levels=2, approvers=[admin_user], finance_users=[finance]
    )
    mission = make_mission(company, user, status='submitted')

    perform_action(mission, 'approve', admin_user)
    assert Notification.objects.filter(
        recipient=finance, type='mission_approved', data__mission_id=mission.id
    ).exists()
    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'record_advance', finance, action_data('record_advance'))
    assert_workflow_error(exc, 'status', 'approval_incomplete', 409)

    perform_action(mission, 'approve', finance)
    mission.refresh_from_db()
    assert MissionHistory.objects.filter(mission=mission, action='approve').count() == 2
    perform_action(mission, 'record_advance', finance, action_data('record_advance'))
    assert MissionAdvance.objects.filter(mission=mission).count() == 1


@pytest.mark.django_db
def test_strict_mode_blocks_level_two_finance_from_settlement(company, user, admin_user):
    finance = User.objects.create_user(
        username='finance-l2', email='finance-l2@example.com', password='pass12345',
        role='user', company=company,
    )
    accountant = User.objects.create_user(
        username='accountant', email='accountant@example.com', password='pass12345',
        role='user', company=company,
    )
    configure_settings(
        company,
        approval_levels=2,
        strict_segregation=True,
        approvers=[admin_user],
        finance_users=[finance, accountant],
    )
    mission = make_mission(company, user, status='submitted')

    perform_action(mission, 'approve', admin_user)
    perform_action(mission, 'approve', finance)
    with pytest.raises(WorkflowError) as exc:
        perform_action(mission, 'record_advance', finance, action_data('record_advance'))
    assert_workflow_error(exc, 'actor', 'segregation_of_duties', 403)

    perform_action(mission, 'record_advance', accountant, action_data('record_advance'))
    assert MissionAdvance.objects.filter(mission=mission, recorded_by=accountant).exists()


@pytest.mark.django_db
def test_available_actions_endpoint_reflects_server_permissions(
    api_client, company, user, admin_user
):
    configure_settings(company, approvers=[admin_user])
    mission = make_mission(company, user, status='submitted')

    api_client.force_authenticate(user=admin_user)
    data = api_client.get(f'/api/missions/{mission.id}/available-actions/').data
    assert data['approve'] is True
    assert data['reject'] is True
    assert data['submit'] is False
    assert data['settle'] is False

    api_client.force_authenticate(user=user)
    data = api_client.get(f'/api/missions/{mission.id}/available-actions/').data
    assert data['approve'] is False
    assert data['submit'] is False


@pytest.mark.django_db
def test_history_and_settlement_are_immutable_in_orm(company, user):
    mission = make_mission(company, user)
    history = MissionHistory.objects.create(
        mission=mission, actor=user, action='submit',
        from_state='draft', to_state='submitted',
    )
    settlement = MissionSettlement.objects.create(
        mission=mission, amount=Decimal('0.00'), direction='none', recorded_by=user
    )

    for record in (history, settlement):
        with pytest.raises(ValueError):
            record.save()
        with pytest.raises(ValueError):
            record.delete()
