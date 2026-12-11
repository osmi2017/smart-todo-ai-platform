import json
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import (
    Company,
    CompanyMissionSettings,
    Mission,
    MissionAdvance,
    MissionExpense,
    MissionHistory,
    MissionSettlement,
    PerDiemScale,
)
from .permissions import IsCompanyAdmin
from .serializers_mission import (
    CompanyMissionSettingsSerializer,
    MissionAdvanceSerializer,
    MissionDetailSerializer,
    MissionExpenseSerializer,
    MissionHistorySerializer,
    MissionSerializer,
    MissionSettlementSerializer,
    PerDiemScaleSerializer,
)
from .services.mission_workflow import (
    WorkflowError,
    _validate_expense_payload,
    available_actions,
    get_mission_settings,
    perform_action,
)
from .views_currency import get_currency_catalog


def _get_redis():
    try:
        import redis as redis_lib
        redis_url = getattr(settings, 'CELERY_BROKER_URL', None) or getattr(settings, 'REDIS_URL', None)
        if not redis_url:
            redis_url = 'redis://redis:6379/0'
        return redis_lib.from_url(redis_url, decode_responses=True)
    except Exception:
        return None


MISSION_DETAIL_TTL = 300  # 5 minutes
MISSION_LIST_TTL = 120    # 2 minutes


def _workflow_error(exc):
    return Response(exc.payload, status=exc.status)


def _scoped_missions(user):
    if user.role == 'superadmin':
        return Mission.objects.all()
    if user.company:
        company_missions = Mission.objects.filter(company=user.company)
        if user.role == 'admin':
            return company_missions
        # Designated approvers/finance users must be able to reach missions
        # they are not members of, while staying inside their own company.
        designated = CompanyMissionSettings.objects.filter(
            company=user.company
        ).filter(Q(approvers=user) | Q(finance_users=user)).exists()
        if designated:
            return company_missions
        return company_missions.filter(
            Q(members__user=user) | Q(created_by=user)
        ).distinct()
    return Mission.objects.none()


def _decimal_or_error(value, field):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise WorkflowError(field, 'invalid_decimal', 'Montant invalide.')


class MissionViewSet(viewsets.ModelViewSet):
    queryset = Mission.objects.all()
    serializer_class = MissionSerializer
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return MissionDetailSerializer
        return MissionSerializer

    def get_queryset(self):
        return _scoped_missions(self.request.user)

    def list(self, request, *args, **kwargs):
        redis_client = _get_redis()
        cache_key = f'mission_list:{request.user.id}'
        if redis_client:
            cached = redis_client.get(cache_key)
            if cached:
                return Response(json.loads(cached))
        response = super().list(request, *args, **kwargs)
        if redis_client and response.status_code == 200:
            redis_client.setex(cache_key, MISSION_LIST_TTL, json.dumps(response.data))
        return response

    def retrieve(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        redis_client = _get_redis()
        cache_key = f'mission_detail:{request.user.id}:{pk}'
        if redis_client:
            cached = redis_client.get(cache_key)
            if cached:
                return Response(json.loads(cached))
        response = super().retrieve(request, *args, **kwargs)
        if redis_client and response.status_code == 200:
            redis_client.setex(cache_key, MISSION_DETAIL_TTL, json.dumps(response.data))
        return response

    def perform_create(self, serializer):
        if not self.request.user.company:
            raise ValidationError({
                'company': [{
                    'detail': 'Un compte avec entreprise est requis pour créer une mission.',
                    'code': 'company_required',
                }]
            })
        if not serializer.validated_data.get('currency'):
            serializer.validated_data['currency'] = get_mission_settings(
                self.request.user.company
            ).default_currency
        serializer.save(created_by=self.request.user, company=self.request.user.company)
        self._invalidate_list_cache()

    def perform_update(self, serializer):
        self._invalidate_list_cache()
        self._invalidate_detail_cache(serializer.instance.id)
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status not in ('draft', 'cancelled'):
            raise PermissionDenied({
                'detail': 'Seules les missions en brouillon ou annulées peuvent être supprimées.',
                'code': 'mission_not_deletable',
            })
        self._invalidate_list_cache()
        self._invalidate_detail_cache(instance.id)
        instance.delete()

    def _invalidate_list_cache(self):
        redis_client = _get_redis()
        if redis_client:
            for key in redis_client.scan_iter('mission_list:*'):
                redis_client.delete(key)

    def _invalidate_detail_cache(self, mission_id):
        redis_client = _get_redis()
        if redis_client:
            for key in redis_client.scan_iter(f'mission_detail:*:{mission_id}'):
                redis_client.delete(key)

    def _run_action(self, request, action_name, pk=None):
        mission = self.get_object()
        try:
            mission = perform_action(mission, action_name, request.user, request.data)
        except WorkflowError as exc:
            return _workflow_error(exc)
        self._invalidate_list_cache()
        self._invalidate_detail_cache(mission.id)
        return Response(MissionSerializer(mission, context={'request': request}).data)

    # --- explicit workflow transitions -------------------------------------
    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        return self._run_action(request, 'submit', pk)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        return self._run_action(request, 'approve', pk)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        return self._run_action(request, 'reject', pk)

    @action(detail=True, methods=['post'])
    def resubmit(self, request, pk=None):
        return self._run_action(request, 'resubmit', pk)

    @action(detail=True, methods=['post'])
    def start(self, request, pk=None):
        return self._run_action(request, 'start', pk)

    @action(detail=True, methods=['post'])
    def submit_report(self, request, pk=None):
        return self._run_action(request, 'submit_report', pk)

    @action(detail=True, methods=['post'])
    def settle(self, request, pk=None):
        return self._run_action(request, 'settle', pk)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        return self._run_action(request, 'cancel', pk)

    @action(detail=True, methods=['post'])
    def justify_cap(self, request, pk=None):
        return self._run_action(request, 'justify_cap', pk)

    @action(detail=True, methods=['post'])
    def record_advance(self, request, pk=None):
        return self._run_action(request, 'record_advance', pk)

    @action(detail=True, methods=['post'])
    def justify_expense(self, request, pk=None):
        return self._run_action(request, 'justify_expense', pk)

    # --- backwards-compatible aliases used by the existing UI ---------------
    @action(detail=True, methods=['post'], url_path='start_mission')
    def start_mission(self, request, pk=None):
        return self._run_action(request, 'start', pk)

    @action(detail=True, methods=['post'], url_path='end_mission')
    def end_mission(self, request, pk=None):
        return self._run_action(request, 'submit_report', pk)

    @action(detail=True, methods=['post'], url_path='cancel_mission')
    def cancel_mission(self, request, pk=None):
        return self._run_action(request, 'cancel', pk)

    # --- read endpoints ------------------------------------------------------
    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        mission = self.get_object()
        queryset = mission.history.select_related('actor').all()
        return Response(MissionHistorySerializer(queryset, many=True).data)

    @action(detail=True, methods=['get'])
    def timeline(self, request, pk=None):
        return self.history(request, pk=pk)

    @action(detail=True, methods=['get'], url_path='available-actions')
    def available_actions_for_user(self, request, pk=None):
        """Actions the current user may perform, as decided by the workflow."""
        mission = self.get_object()
        return Response(available_actions(mission, request.user))

    @action(detail=True, methods=['put', 'patch'], url_path='update_costs')
    def update_costs(self, request, pk=None):
        mission = self.get_object()
        if mission.status not in ('draft', 'rejected'):
            return Response(
                {
                    'cost_per_diem': [{
                        'detail': 'Le calcul des coûts est verrouillé ; utilisez resubmit pour modifier les coûts.',
                        'code': 'mission_locked',
                    }]
                },
                status=status.HTTP_409_CONFLICT,
            )
        fields = ('cost_per_diem', 'cost_accommodation', 'cost_transport', 'cost_other')
        try:
            for field in fields:
                if field in request.data:
                    setattr(mission, field, _decimal_or_error(request.data[field], field))
            mission.save(update_fields=fields + ('updated_at',))
        except WorkflowError as exc:
            return _workflow_error(exc)
        self._invalidate_list_cache()
        self._invalidate_detail_cache(mission.id)
        return Response(MissionSerializer(mission, context={'request': request}).data)

    @action(detail=True, methods=['put', 'patch'], url_path='update_reports')
    def update_reports(self, request, pk=None):
        mission = self.get_object()
        if mission.status == 'settled':
            return Response(
                {'detail': 'Une mission réglée n\'est plus modifiable.', 'code': 'settled_immutable'},
                status=status.HTTP_409_CONFLICT,
            )
        if (
            mission.leader != request.user
            and request.user.role not in ('superadmin', 'admin')
            and mission.created_by_id != request.user.id
        ):
            return Response(
                {'detail': 'Seul le chef de mission peut modifier les rapports.', 'code': 'leader_required'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if 'expense_report' in request.data:
            mission.expense_report = request.data['expense_report']
        if 'mission_report' in request.data:
            mission.mission_report = request.data['mission_report']
        mission.save()
        self._invalidate_list_cache()
        self._invalidate_detail_cache(mission.id)
        return Response(MissionSerializer(mission, context={'request': request}).data)


class MissionExpenseViewSet(viewsets.ModelViewSet):
    queryset = MissionExpense.objects.all()
    serializer_class = MissionExpenseSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = MissionExpense.objects.filter(
            mission__in=_scoped_missions(self.request.user)
        ).select_related('mission', 'receipt', 'created_by')
        mission_id = self.request.query_params.get('mission')
        if mission_id:
            queryset = queryset.filter(mission_id=mission_id)
        return queryset

    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except WorkflowError as exc:
            return _workflow_error(exc)

    def perform_create(self, serializer):
        mission = serializer.validated_data['mission']
        if mission not in _scoped_missions(self.request.user):
            raise PermissionDenied({
                'detail': 'Mission non accessible.', 'code': 'cross_company_denied'
            })
        if mission.status not in ('in_progress', 'report_submitted'):
            raise WorkflowError(
                'mission', 'expenses_not_open',
                'Les dépenses ne peuvent être ajoutées qu\'après le démarrage de la mission.',
                409,
            )
        amount, currency, receipt, expense_date = _validate_expense_payload(
            mission, self.request.data, get_mission_settings(mission.company)
        )
        serializer.save(
            created_by=self.request.user, amount=amount, currency=currency,
            receipt=receipt, date=expense_date,
        )

    def update(self, request, *args, **kwargs):
        try:
            return super().update(request, *args, **kwargs)
        except WorkflowError as exc:
            return _workflow_error(exc)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except WorkflowError as exc:
            return _workflow_error(exc)

    def perform_update(self, serializer):
        instance = serializer.instance
        if instance.mission.status == 'settled':
            raise PermissionDenied({
                'detail': 'Une mission réglée n\'est plus modifiable.',
                'code': 'settled_immutable',
            })
        target_mission = serializer.validated_data.get('mission', instance.mission)
        if target_mission not in _scoped_missions(self.request.user):
            raise PermissionDenied({
                'detail': 'Mission non accessible.', 'code': 'cross_company_denied'
            })
        if target_mission.status not in ('in_progress', 'report_submitted'):
            raise WorkflowError(
                'mission', 'expenses_not_open',
                'Les dépenses ne peuvent être modifiées qu\'après le démarrage de la mission.',
                409,
            )
        validated = serializer.validated_data
        existing_receipt = validated.get('receipt', instance.receipt)
        payload = {
            'amount': validated.get('amount', instance.amount),
            'type': validated.get('type', instance.type),
            'date': validated.get('date', instance.date),
            'currency': validated.get('currency', instance.currency),
            'receipt': existing_receipt.id if existing_receipt else None,
        }
        amount, currency, receipt, expense_date = _validate_expense_payload(
            target_mission, payload, get_mission_settings(target_mission.company)
        )
        serializer.save(
            created_by=instance.created_by, amount=amount, currency=currency,
            receipt=receipt, date=expense_date,
        )

    def perform_destroy(self, instance):
        if instance.mission.status == 'settled':
            raise PermissionDenied({
                'detail': 'Une mission réglée n\'est plus modifiable.', 'code': 'settled_immutable'
            })
        if instance.mission.status not in ('in_progress', 'report_submitted'):
            raise WorkflowError(
                'mission', 'expenses_not_open',
                'Les dépenses ne peuvent être supprimées qu\'après le démarrage de la mission.',
                409,
            )
        instance.delete()


class MissionAdvanceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MissionAdvance.objects.all()
    serializer_class = MissionAdvanceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return MissionAdvance.objects.filter(
            mission__in=_scoped_missions(self.request.user)
        ).select_related('mission', 'recorded_by')


class MissionSettlementViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MissionSettlement.objects.all()
    serializer_class = MissionSettlementSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return MissionSettlement.objects.filter(
            mission__in=_scoped_missions(self.request.user)
        ).select_related('mission', 'recorded_by')


class MissionHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MissionHistory.objects.all()
    serializer_class = MissionHistorySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return MissionHistory.objects.filter(
            mission__in=_scoped_missions(self.request.user)
        ).select_related('mission', 'actor')


class CompanyMissionSettingsViewSet(viewsets.ModelViewSet):
    queryset = CompanyMissionSettings.objects.all()
    serializer_class = CompanyMissionSettingsSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAuthenticated(), IsCompanyAdmin()]
        return [IsAuthenticated()]

    def _target_company(self, user):
        if user.role == 'superadmin':
            company_id = self.request.query_params.get('company_id') or self.request.data.get('company_id')
            if company_id:
                try:
                    return Company.objects.get(pk=company_id)
                except (Company.DoesNotExist, ValueError, TypeError):
                    raise ValidationError({'company_id': 'Entreprise introuvable.'})
            if user.company:
                return user.company
            return None
        return user.company

    def get_queryset(self):
        user = self.request.user
        if user.role == 'superadmin':
            queryset = CompanyMissionSettings.objects.all()
            company_id = self.request.query_params.get('company_id')
            if company_id:
                queryset = queryset.filter(company_id=company_id)
            return queryset
        if user.company:
            return CompanyMissionSettings.objects.filter(company=user.company)
        return CompanyMissionSettings.objects.none()

    def perform_create(self, serializer):
        company = self._target_company(self.request.user)
        if not company:
            raise ValidationError({
                'company': [{
                    'detail': 'Un compte avec entreprise est requis.',
                    'code': 'company_required',
                }]
            })
        if CompanyMissionSettings.objects.filter(company=company).exists():
            raise ValidationError({
                'company': [{
                    'detail': 'Des paramètres existent déjà pour cette entreprise.',
                    'code': 'settings_exist',
                }]
            })
        serializer.save(company=company)

    @action(detail=False, methods=['get'], url_path='currency-choices')
    def currency_choices(self, request):
        """Ordered currency options for the caller's (or selected) company."""
        user = request.user
        if user.role == 'superadmin':
            company = self._target_company(user)
        else:
            company = user.company

        settings = get_mission_settings(company)
        supported = settings.currencies()
        default = str(settings.default_currency or 'xof').strip().lower()

        catalog, error = get_currency_catalog()
        names = catalog or {}

        return Response({
            'default_currency': default,
            'supported_currencies': supported,
            'currencies': [
                {
                    'value': code,
                    'label': '{} — {}'.format(code.upper(), names.get(code, code.upper())),
                }
                for code in supported
            ],
            'catalog_unavailable': bool(error),
        })


class PerDiemScaleViewSet(viewsets.ModelViewSet):
    queryset = PerDiemScale.objects.all()
    serializer_class = PerDiemScaleSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return [IsAuthenticated(), IsCompanyAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'superadmin':
            return PerDiemScale.objects.all()
        if user.company:
            return PerDiemScale.objects.filter(company=user.company)
        return PerDiemScale.objects.none()

    def perform_create(self, serializer):
        if not self.request.user.company:
            raise ValidationError({
                'company': [{
                    'detail': 'Un compte avec entreprise est requis.',
                    'code': 'company_required',
                }]
            })
        serializer.save(company=self.request.user.company)
