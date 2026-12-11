"""Mission workflow state machine and server-side validation.

All mission status changes go through ``perform_action``. Views only parse
input and serialize output; they never write ``Mission.status`` directly.
"""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from api.events import EventTypes, emit_event
from api.models import (
    ActivityLog,
    CompanyMissionSettings,
    File,
    Mission,
    MissionAdvance,
    MissionExpense,
    MissionHistory,
    MissionSettlement,
    Notification,
    PerDiemScale,
    User,
)
from api.services.notifications import create_notification

ACTIVE_STATUSES = ('submitted', 'approved', 'in_progress', 'report_submitted')
COST_FIELDS = ('cost_per_diem', 'cost_accommodation', 'cost_transport', 'cost_other')

# action -> (allowed source states, target state or None for a non-state event)
TRANSITIONS = {
    'submit': (('draft', 'rejected'), 'submitted'),
    'justify_cap': (('draft', 'submitted', 'approved'), None),
    'approve': (('submitted', 'approved'), 'approved'),
    'reject': (('submitted',), 'rejected'),
    'resubmit': (('approved', 'rejected'), 'submitted'),
    'start': (('approved',), 'in_progress'),
    'record_advance': (('approved',), None),
    'submit_report': (('in_progress',), 'report_submitted'),
    'justify_expense': (('approved', 'in_progress', 'report_submitted'), None),
    'settle': (('report_submitted',), 'settled'),
    'cancel': (('draft', 'submitted', 'approved'), 'cancelled'),
}

EVENT_BY_ACTION = {
    'submit': EventTypes.MISSION_SUBMITTED,
    'justify_cap': None,
    'approve': EventTypes.MISSION_APPROVED,
    'reject': EventTypes.MISSION_REJECTED,
    'resubmit': EventTypes.MISSION_RESUBMITTED,
    'start': EventTypes.MISSION_STARTED,
    'record_advance': EventTypes.MISSION_ADVANCE_RECORDED,
    'submit_report': EventTypes.MISSION_REPORT_SUBMITTED,
    'justify_expense': EventTypes.MISSION_EXPENSE_JUSTIFIED,
    'settle': EventTypes.MISSION_SETTLED,
    'cancel': EventTypes.MISSION_CANCELLED,
}

NOTIFICATION_TYPE_BY_ACTION = {
    'submit': 'mission_submitted',
    'approve': 'mission_approved',
    'reject': 'mission_rejected',
    'resubmit': 'mission_resubmitted',
    'start': 'mission_started',
    'record_advance': 'mission_advance_recorded',
    'submit_report': 'mission_report_submitted',
    'justify_expense': 'mission_expense_justified',
    'settle': 'mission_settled',
    'cancel': 'mission_cancelled',
}

ACTION_LABELS = {
    'submit': 'soumission',
    'justify_cap': 'justification du plafond',
    'approve': 'approbation',
    'reject': 'rejet',
    'resubmit': 'resoumission',
    'start': 'démarrage',
    'record_advance': 'avance enregistrée',
    'submit_report': 'rapport soumis',
    'justify_expense': 'dépense justifiée',
    'settle': 'règlement',
    'cancel': 'annulation',
}


class WorkflowError(Exception):
    """Structured, field-level workflow error."""

    def __init__(self, field, code, message, status=400):
        super().__init__(message)
        self.status = status
        if field:
            self.payload = {field: [{'detail': message, 'code': code}]}
        else:
            self.payload = {'detail': message, 'code': code}


def get_mission_settings(company):
    """Return stored settings or an unsaved instance carrying safe defaults."""
    if company is None:
        return CompanyMissionSettings(
            company_id=None,
            approval_levels=1,
            strict_segregation=False,
            advance_cap_percent=Decimal('80.00'),
            receipt_threshold=Decimal('50000.00'),
            default_currency='xof',
            supported_currencies=[],
            budget_policy='off',
        )
    settings, _ = CompanyMissionSettings.objects.get_or_create(company=company)
    return settings


def _decimal(value, field):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise WorkflowError(field, 'invalid_decimal', 'Montant invalide.')


def _date(value, field):
    parsed = parse_date(str(value)) if value else None
    if parsed is None:
        raise WorkflowError(field, 'invalid_date', 'Date invalide.')
    return parsed


def _setting_user_ids(mission_settings, attribute):
    """M2M ids, safely empty for the unsaved default-settings instance."""
    if mission_settings.pk is None:
        return set()
    return set(getattr(mission_settings, attribute).values_list('id', flat=True))


def _is_requester(mission, user):
    if not user or not user.is_authenticated:
        return False
    return (
        mission.created_by_id == user.id
        or mission.members.filter(user_id=user.id).exists()
    )


def _is_approver(mission, user, mission_settings):
    if not user or not user.is_authenticated:
        return False
    if mission.company_id and user.company_id != mission.company_id and user.role != 'superadmin':
        return False
    designated = user.id in _setting_user_ids(mission_settings, 'approvers')
    company_admin = user.role in ('admin', 'superadmin')
    return designated or company_admin


def _is_finance(mission, user, mission_settings):
    if not user or not user.is_authenticated:
        return False
    if mission.company_id and user.company_id != mission.company_id and user.role != 'superadmin':
        return False
    designated = user.id in _setting_user_ids(mission_settings, 'finance_users')
    if designated:
        return True
    if mission_settings.strict_segregation:
        return False
    return user.role in ('admin', 'superadmin')


def _approver_ids(mission):
    """All users who approved this mission, at any level."""
    return set(
        MissionHistory.objects.filter(
            mission=mission, action='approve', actor_id__isnull=False
        ).values_list('actor_id', flat=True)
    )


def _fully_approved(mission, mission_settings):
    """In a two-level chain, only the second approval makes the mission final."""
    if mission_settings.approval_levels != 2:
        return True
    return len(_approver_ids(mission)) >= 2


def _approvers_to_notify(mission, mission_settings):
    users = list(mission_settings.approvers.all()) if mission_settings.pk else []
    if mission.company_id:
        users += list(User.objects.filter(company=mission.company, role='admin'))
    seen, result = set(), []
    for user in users:
        if user.id not in seen:
            seen.add(user.id)
            result.append(user)
    return result


def _finance_to_notify(mission, mission_settings):
    users = list(mission_settings.finance_users.all()) if mission_settings.pk else []
    if not users and not mission_settings.strict_segregation and mission.company_id:
        users = list(User.objects.filter(company=mission.company, role='admin'))
    return users


def _check_transition(mission, action, user, mission_settings):
    if action not in TRANSITIONS:
        raise WorkflowError(None, 'unknown_action', 'Action inconnue.', 400)
    allowed, target = TRANSITIONS[action]
    if mission.status not in allowed:
        raise WorkflowError(
            'status',
            'invalid_transition',
            "Transition '{}' impossible depuis l'état '{}'.".format(action, mission.status),
            409,
        )
    if action == 'approve' and mission.status == 'approved':
        l1 = MissionHistory.objects.filter(
            mission=mission, action='approve', from_state='submitted'
        ).first()
        if mission_settings.approval_levels != 2 or not l1:
            raise WorkflowError(
                'status', 'already_approved', 'Cette mission est déjà approuvée.', 409
            )
        if l1.actor_id == user.id:
            raise WorkflowError(
                'status', 'self_approval', 'Le même approbateur ne peut pas valider les deux niveaux.', 403
            )
        if not _is_finance(mission, user, mission_settings):
            raise WorkflowError(
                'actor', 'finance_required',
                'Le deuxième niveau d\'approbation doit être un utilisateur finance.', 403
            )
    if action in ('approve', 'reject', 'justify_cap'):
        if _is_requester(mission, user):
            raise WorkflowError(
                'actor', 'self_approval', "Le demandeur ne peut pas approuver sa propre mission.", 403
            )
        # Level 2 is a finance approval, not necessarily a designated approver.
        is_level_two = action == 'approve' and mission.status == 'approved'
        if not is_level_two and not _is_approver(mission, user, mission_settings):
            raise WorkflowError(
                'actor', 'approver_required', 'Rôle d\'approbateur requis.', 403
            )
    elif action in ('record_advance', 'justify_expense', 'settle'):
        if action in ('record_advance', 'settle') and not _fully_approved(mission, mission_settings):
            raise WorkflowError(
                'status', 'approval_incomplete',
                'La chaîne d\'approbation doit être terminée avant cette action.', 409,
            )
        if not _is_finance(mission, user, mission_settings):
            raise WorkflowError(
                'actor', 'finance_required', 'Rôle finance requis.', 403
            )
        if mission_settings.strict_segregation and action in ('record_advance', 'settle'):
            # The finance actor must be distinct from every approver, including
            # the level-2 finance approver in a two-level chain.
            if user.id in _approver_ids(mission):
                raise WorkflowError(
                    'actor', 'segregation_of_duties',
                    'L\'approbateur ne peut pas enregistrer l\'avance ou régler la mission.', 403
                )
    elif action == 'start':
        if not _fully_approved(mission, mission_settings):
            raise WorkflowError(
                'status', 'approval_incomplete',
                'La chaîne d\'approbation doit être terminée avant de démarrer la mission.', 409,
            )
        leader = mission.leader
        if (leader is None or leader.id != user.id) and not _is_requester(mission, user):
            raise WorkflowError(
                'actor', 'leader_required', 'Seul le chef de mission peut démarrer la mission.', 403
            )
    elif action in ('submit', 'resubmit', 'submit_report'):
        if not _is_requester(mission, user):
            raise WorkflowError(
                'actor', 'requester_required', 'Seul le demandateur peut effectuer cette action.', 403
            )
    elif action == 'cancel':
        allowed_cancel = (
            _is_requester(mission, user)
            or _is_approver(mission, user, mission_settings)
            or user.role == 'superadmin'
        )
        if not allowed_cancel:
            raise WorkflowError(
                'actor', 'cancel_forbidden', 'Annulation non autorisée.', 403
            )


def _validate_dates(mission, action, today):
    if mission.end_date and mission.end_date < mission.start_date:
        raise WorkflowError(
            'end_date', 'invalid_date_range', 'La date de fin précède la date de début.'
        )
    if action in ('submit', 'resubmit') and mission.start_date < today:
        raise WorkflowError(
            'start_date', 'start_date_in_past', 'La date de début ne peut pas être dans le passé.'
        )


def _validate_overlap(mission):
    ids = set(mission.members.values_list('user_id', flat=True))
    if mission.created_by_id:
        ids.add(mission.created_by_id)
    if not ids:
        return
    overlap = (
        Mission.objects.filter(company=mission.company, status__in=ACTIVE_STATUSES)
        .exclude(pk=mission.pk)
        .filter(
            Q(members__user_id__in=ids) | Q(created_by_id__in=ids),
            start_date__lte=mission.end_date or mission.start_date,
        )
        .filter(Q(end_date__gte=mission.start_date) | Q(end_date__isnull=True))
        .distinct()
        .first()
    )
    if overlap:
        raise WorkflowError(
            'start_date', 'overlapping_mission',
            "Un membre est déjà engagé sur la mission '{}' sur cette période.".format(overlap.title),
        )


def _per_diem_rate(mission):
    scale = PerDiemScale.objects.filter(
        company=mission.company, zone_name__iexact=mission.destination_name
    ).first()
    if not scale:
        scale = PerDiemScale.objects.filter(
            company=mission.company, zone_name__iexact='default'
        ).first()
    return scale


def _validate_per_diem_cap(mission):
    scale = _per_diem_rate(mission)
    if not scale:
        return
    if str(scale.currency).lower() != str(mission.currency or '').lower():
        raise WorkflowError(
            'cost_per_diem', 'scale_currency_mismatch',
            'Le barème utilise une devise différente de celle de la mission.',
        )
    days = (mission.end_date - mission.start_date).days + 1 if mission.end_date else 1
    cap = scale.daily_rate * Decimal(days)
    if mission.cost_per_diem <= cap:
        return
    if not mission.per_diem_justification or not mission.per_diem_justification_by_id:
        raise WorkflowError(
            'cost_per_diem', 'per_diem_cap_exceeded',
            'L\'indemnité dépasse le barème ({} × {} jours). '
            'Une justification d\'approbateur est requise.'.format(scale.daily_rate, days),
        )


def _validate_budget(mission, mission_settings):
    # Rule 3 cannot be enforced: Project has no budget/remaining-budget field.
    # budget_policy is persisted for future use; no field is invented here.
    return None


def _validate_currency(mission, mission_settings):
    currency = (mission.currency or mission_settings.default_currency or 'xof').lower()
    mission.currency = currency
    if currency not in mission_settings.currencies():
        raise WorkflowError(
            'currency', 'unsupported_currency',
            'Devise non prise en charge par l\'entreprise.',
        )


def _validate_advance(mission, data, mission_settings):
    if MissionAdvance.objects.filter(mission=mission).exists():
        raise WorkflowError('amount', 'advance_exists', 'Une avance existe déjà sur cette mission.')
    amount = _decimal(data.get('amount'), 'amount')
    if amount <= 0:
        raise WorkflowError('amount', 'invalid_amount', 'Le montant doit être positif.')
    cap = mission.frais_de_mission * mission_settings.advance_cap_percent / Decimal('100')
    if amount > cap:
        raise WorkflowError(
            'amount', 'advance_cap_exceeded',
            'L\'avance ne peut pas dépasser {}% du coût estimé ({}).'.format(
                mission_settings.advance_cap_percent, cap
            ),
        )
    advance_date = _date(data.get('date'), 'date')
    if data.get('method') not in dict(MissionAdvance.METHOD_CHOICES):
        raise WorkflowError('method', 'invalid_method', 'Méthode de paiement invalide.')
    return amount, advance_date


def _validate_expense_payload(mission, data, mission_settings):
    amount = _decimal(data.get('amount'), 'amount')
    if amount <= 0:
        raise WorkflowError('amount', 'invalid_amount', 'Le montant doit être positif.')
    if data.get('type') not in dict(MissionExpense.TYPE_CHOICES):
        raise WorkflowError('type', 'invalid_expense_type', 'Type de dépense invalide.')
    expense_date = _date(data.get('date'), 'date')
    currency = str(data.get('currency') or mission.currency).lower()
    if currency != mission.currency:
        raise WorkflowError('currency', 'currency_mismatch', 'Toutes les dépenses utilisent la même devise.')
    if currency not in mission_settings.currencies():
        raise WorkflowError('currency', 'unsupported_currency', 'Devise non prise en charge.')
    receipt = None
    receipt_id = data.get('receipt')
    if receipt_id:
        try:
            receipt = File.objects.get(pk=receipt_id)
        except (File.DoesNotExist, ValueError, TypeError):
            raise WorkflowError('receipt', 'receipt_not_found', 'Justificatif introuvable.')
        if receipt.company_id != mission.company_id:
            raise WorkflowError('receipt', 'receipt_wrong_company', 'Le justificatif appartient à une autre entreprise.')
        if receipt.mission_id and receipt.mission_id != mission.id:
            raise WorkflowError('receipt', 'receipt_wrong_mission', 'Le justificatif est lié à une autre mission.')
    return amount, currency, receipt, expense_date


def _validate_submit_report(mission, mission_settings):
    if not (mission.mission_report or '').strip():
        raise WorkflowError(
            'mission_report', 'report_required', 'Un rapport de mission est requis.'
        )
    for expense in mission.expenses.all():
        if expense.currency.lower() != mission.currency:
            raise WorkflowError(
                'expenses', 'currency_mismatch', 'Toutes les dépenses utilisent la même devise.'
            )
        if expense.amount > mission_settings.receipt_threshold and not expense.receipt_id:
            raise WorkflowError(
                'expenses', 'receipt_required',
                'Un justificatif est requis pour les dépenses au-delà du seuil configuré.',
            )


def _validate_settlement(mission):
    if mission.expenses.filter(justified=False).exists():
        raise WorkflowError(
            'expenses', 'expenses_not_justified',
            'Toutes les dépenses doivent être justifiées avant le règlement.',
        )
    scale = _per_diem_rate(mission)
    if scale and str(scale.currency).lower() != str(mission.currency or '').lower():
        raise WorkflowError(
            'currency', 'scale_currency_mismatch',
            'Le barème utilise une devise différente de celle de la mission.',
        )
    total = Decimal('0')
    for expense in mission.expenses.all():
        approved = expense.approved_amount
        if approved is None:
            approved = expense.amount
        if expense.type == 'per_diem' and scale:
            days = (mission.end_date - mission.start_date).days + 1 if mission.end_date else 1
            approved = min(approved, scale.daily_rate * Decimal(days))
        total += approved
    advance = getattr(mission, 'advance', None)
    amount = total - (advance.amount if advance else Decimal('0'))
    direction = (
        'company_owes' if amount > 0 else 'traveller_refunds' if amount < 0 else 'none'
    )
    return amount.quantize(Decimal('0.01')), direction, total


def _apply_pre_state_edits(mission, action, data):
    """Cost edits are allowed only during resubmission (rule 9)."""
    if action != 'resubmit':
        return
    for field in COST_FIELDS:
        if field in data:
            setattr(mission, field, _decimal(data[field], field))
    # Validation runs after this hook: a stale justification must never
    # authorize another over-cap resubmission.
    mission.per_diem_justification = ''
    mission.per_diem_justification_by = None
    mission.per_diem_justified_at = None


def _notify(mission, action, actor, mission_settings, from_state=None):
    notification_type = NOTIFICATION_TYPE_BY_ACTION.get(action)
    if not notification_type:
        return
    recipients = []
    if action == 'submit':
        recipients = [u for u in _approvers_to_notify(mission, mission_settings) if u.id != actor.id]
    elif action == 'submit_report':
        recipients = [u for u in _finance_to_notify(mission, mission_settings) if u.id != actor.id]
    elif (
        action == 'approve'
        and from_state == 'submitted'
        and mission_settings.approval_levels == 2
    ):
        # Level 1 is done: hand over to the finance approver for level 2.
        recipients = [u for u in _finance_to_notify(mission, mission_settings) if u.id != actor.id]
    else:
        recipients = [
            u for u in (mission.created_by, mission.leader)
            if u and u.id != actor.id
        ]
        seen = set()
        recipients = [u for u in recipients if not (u.id in seen or seen.add(u.id))]
    title = ACTION_LABELS.get(action, action)
    for recipient in recipients:
        create_notification(
            recipient=recipient,
            notification_type=notification_type,
            title='Mission — {}'.format(title),
            message='{}: {} ({})'.format(mission.title, title, mission.get_status_display()),
            data={'mission_id': mission.id, 'action': action, 'status': mission.status},
        )


def perform_action(mission, action, actor, data=None):
    """Execute one workflow action atomically; return the updated mission."""
    data = data or {}
    with transaction.atomic():
        mission = Mission.objects.select_for_update().get(pk=mission.pk)
        mission_settings = get_mission_settings(mission.company)
        _check_transition(mission, action, actor, mission_settings)
        _apply_pre_state_edits(mission, action, data)

        today = timezone.now().date()
        if hasattr(mission.start_date, 'year'):
            _validate_dates(mission, action, today)
        _validate_currency(mission, mission_settings)
        _validate_budget(mission, mission_settings)

        if action in ('submit', 'resubmit'):
            _validate_overlap(mission)
            _validate_per_diem_cap(mission)

        advance = None
        expense = None
        settlement_data = None

        if action == 'justify_cap':
            justification = str(data.get('justification') or '').strip()
            if not justification:
                raise WorkflowError(
                    'justification', 'justification_required', 'Une justification est requise.'
                )
            mission.per_diem_justification = justification
            mission.per_diem_justification_by = actor
            mission.per_diem_justified_at = timezone.now()

        elif action == 'record_advance':
            advance_amount, advance_date = _validate_advance(mission, data, mission_settings)
            advance = MissionAdvance.objects.create(
                mission=mission,
                amount=advance_amount,
                date=advance_date,
                method=data['method'],
                recorded_by=actor,
            )

        elif action == 'justify_expense':
            expense_id = data.get('expense_id')
            try:
                expense = MissionExpense.objects.get(pk=expense_id, mission=mission)
            except (MissionExpense.DoesNotExist, ValueError, TypeError):
                raise WorkflowError('expense_id', 'expense_not_found', 'Dépense introuvable.')
            if not _is_finance(mission, actor, mission_settings):
                raise WorkflowError('actor', 'finance_required', 'Rôle finance requis.', 403)
            approved_amount = (
                _decimal(data['approved_amount'], 'approved_amount')
                if data.get('approved_amount') not in (None, '')
                else expense.amount
            )
            if approved_amount < 0 or approved_amount > expense.amount:
                raise WorkflowError(
                    'approved_amount', 'invalid_approved_amount',
                    'Le montant approuvé doit être compris entre 0 et le montant réclamé.',
                )
            justification = str(data.get('justification') or expense.justification).strip()
            if not justification:
                raise WorkflowError(
                    'justification', 'justification_required', 'Une justification est requise.'
                )
            expense.approved_amount = approved_amount
            expense.justification = justification
            expense.justified = True
            expense.justified_by = actor
            expense.justified_at = timezone.now()
            expense.save()

        elif action == 'submit_report':
            _validate_submit_report(mission, mission_settings)

        elif action == 'settle':
            amount, direction, total = _validate_settlement(mission)
            # EventOutbox.payload is a plain JSONField: keep amounts decimal in
            # the database but emit JSON-safe strings in the domain event.
            settlement_data = {
                'amount': str(amount),
                'direction': direction,
                'total_approved_expenses': str(total),
            }
            MissionSettlement.objects.create(
                mission=mission,
                amount=amount,
                direction=direction,
                recorded_by=actor,
                snapshot={
                    'expenses': [
                        {
                            'id': e.id, 'type': e.type, 'amount': str(e.amount),
                            'approved_amount': str(
                                e.approved_amount if e.approved_amount is not None else e.amount
                            ),
                        }
                        for e in mission.expenses.all()
                    ],
                    'advance': str(mission.advance.amount) if hasattr(mission, 'advance') else '0.00',
                    'currency': mission.currency,
                    'status': mission.status,
                    'total_approved_expenses': str(total),
                },
            )

        from_state = mission.status
        target = TRANSITIONS[action][1]
        if target is not None:
            mission.status = target
        if action == 'submit':
            mission.submitted_at = timezone.now()
        elif action == 'approve':
            mission.approved_at = timezone.now()
        elif action == 'settle':
            mission.settled_at = timezone.now()
        elif action == 'resubmit':
            mission.approved_at = None
            mission.submitted_at = timezone.now()
            if hasattr(mission, 'advance'):
                mission.advance.delete()

        comment = str(data.get('comment') or '')
        if action in ('reject', 'cancel') and not comment.strip():
            raise WorkflowError(
                'comment', 'comment_required', 'Un commentaire est obligatoire.'
            )
        mission.save()

        MissionHistory.objects.create(
            mission=mission,
            actor=actor,
            action=action,
            from_state=from_state,
            to_state=mission.status,
            comment=comment,
        )

        event_type = EVENT_BY_ACTION.get(action)
        payload = {
            'mission_id': mission.id,
            'title': mission.title,
            'company_id': mission.company_id,
            'actor_id': actor.id if actor else None,
            'from_status': from_state,
            'status': mission.status,
            'action': action,
        }
        if settlement_data:
            payload.update(settlement_data)
        if advance:
            payload['advance_id'] = advance.id
        if expense:
            payload['expense_id'] = expense.id
        if action == 'approve' and from_state == 'approved':
            payload['approval_level'] = 2
        if event_type:
            emit_event(
                event_type, 'mission', mission.id, payload,
                actor=actor, company=mission.company,
            )

        ActivityLog.objects.create(
            user=actor,
            action=action[:20],
            entity_type='mission',
            entity_id=mission.id,
            metadata={'from_status': from_state, 'status': mission.status, 'action': action},
        )
        _notify(mission, action, actor, mission_settings, from_state)

    return mission


def available_actions(mission, actor):
    """Actions the given user may perform on this mission, according to the
    same permission checks used by ``perform_action``.

    The UI uses this to hide actions the server would reject; it is not a
    substitute for the server-side checks.
    """
    mission_settings = get_mission_settings(mission.company)
    result = {}
    for action in TRANSITIONS:
        try:
            _check_transition(mission, action, actor, mission_settings)
        except WorkflowError:
            result[action] = False
        else:
            result[action] = True
    result['record_advance'] = (
        result['record_advance'] and not hasattr(mission, 'advance')
    )
    result['justify_expense'] = (
        result['justify_expense']
        and mission.expenses.filter(justified=False).exists()
    )
    return result
