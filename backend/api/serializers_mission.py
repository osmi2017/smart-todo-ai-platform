import json
from decimal import Decimal, ROUND_HALF_UP

from rest_framework import serializers

from .models import (
    CompanyMissionSettings,
    File,
    Mission,
    MissionAdvance,
    MissionExpense,
    MissionHistory,
    MissionMember,
    MissionSettlement,
    MissionTransport,
    PerDiemScale,
    Project,
    Task,
    Milestone,
    User,
    Vehicle,
)


class MissionTransportSerializer(serializers.ModelSerializer):
    vehicule_detail = serializers.SerializerMethodField()
    mode_label = serializers.SerializerMethodField()

    class Meta:
        model = MissionTransport
        fields = ['id', 'mode', 'mode_label', 'description', 'vehicule', 'vehicule_detail', 'cout']
        extra_kwargs = {'vehicule': {'required': False, 'allow_null': True}}

    def get_vehicule_detail(self, obj):
        if obj.vehicule:
            return {
                'id': obj.vehicule.id,
                'immatriculation': obj.vehicule.immatriculation,
                'marque': obj.vehicule.marque,
                'modele': obj.vehicule.modele,
            }
        return None

    def get_mode_label(self, obj):
        return dict(MissionTransport.MODE_CHOICES).get(obj.mode, obj.mode)


class MissionMemberSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source='user.username', read_only=True)
    user_email = serializers.EmailField(source='user.email', read_only=True)

    class Meta:
        model = MissionMember
        fields = ['id', 'user', 'user_name', 'user_email', 'is_leader', 'joined_at']
        read_only_fields = ['id', 'joined_at']


class MissionProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ['id', 'name', 'status', 'color', 'progress']


class MissionTaskSerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.CharField(source='assigned_to.username', read_only=True, default='')

    class Meta:
        model = Task
        fields = ['id', 'title', 'status', 'priority', 'assigned_to_name']


class MissionMilestoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Milestone
        fields = ['id', 'name', 'status', 'due_date', 'progress']


class MissionHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source='actor.username', read_only=True, default='')

    class Meta:
        model = MissionHistory
        fields = [
            'id', 'action', 'from_state', 'to_state', 'comment',
            'actor', 'actor_name', 'created_at',
        ]
        read_only_fields = fields


class MissionExpenseSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source='get_type_display', read_only=True)
    receipt_name = serializers.CharField(source='receipt.name', read_only=True, default='')

    class Meta:
        model = MissionExpense
        fields = [
            'id', 'mission', 'type', 'type_label', 'amount', 'date', 'currency',
            'receipt', 'receipt_name', 'justification', 'approved_amount',
            'justified', 'justified_by', 'justified_at', 'created_by',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'created_by', 'approved_amount', 'justified', 'justified_by',
            'justified_at', 'created_at', 'updated_at',
        ]


class MissionAdvanceSerializer(serializers.ModelSerializer):
    method_label = serializers.CharField(source='get_method_display', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.username', read_only=True, default='')

    class Meta:
        model = MissionAdvance
        fields = [
            'id', 'mission', 'amount', 'date', 'method', 'method_label',
            'recorded_by', 'recorded_by_name', 'created_at',
        ]
        read_only_fields = fields


class MissionSettlementSerializer(serializers.ModelSerializer):
    direction_label = serializers.CharField(source='get_direction_display', read_only=True)

    class Meta:
        model = MissionSettlement
        fields = [
            'id', 'mission', 'amount', 'direction', 'direction_label',
            'recorded_by', 'recorded_at', 'snapshot',
        ]
        read_only_fields = fields


class CompanyMissionSettingsSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source='company.name', read_only=True)

    def validate_supported_currencies(self, value):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except (TypeError, ValueError):
                raise serializers.ValidationError('Liste de devises invalide.')
        if not isinstance(value, list):
            raise serializers.ValidationError('Liste de devises invalide.')
        cleaned = []
        for item in value:
            code = str(item).strip().lower()
            if not code or len(code) > 10:
                raise serializers.ValidationError('Code de devise invalide.')
            if code not in cleaned:
                cleaned.append(code)
        return cleaned

    def validate(self, attrs):
        default = attrs.get('default_currency')
        if default is None and self.instance is not None:
            default = self.instance.default_currency
        default = str(default or 'xof').strip().lower()
        if not default or len(default) > 10:
            raise serializers.ValidationError({'default_currency': 'Code de devise invalide.'})

        supported = attrs.get('supported_currencies')
        if supported is None and self.instance is not None:
            supported = list(self.instance.supported_currencies or [])
        supported = [str(code).strip().lower() for code in (supported or []) if str(code).strip()]
        supported = [code for code in supported if code != default]
        supported.insert(0, default)
        attrs['default_currency'] = default
        attrs['supported_currencies'] = supported
        return attrs

    class Meta:
        model = CompanyMissionSettings
        fields = [
            'id', 'company', 'company_name', 'approval_levels', 'strict_segregation',
            'advance_cap_percent', 'receipt_threshold', 'default_currency',
            'supported_currencies', 'budget_policy', 'approvers', 'finance_users',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'company', 'company_name', 'created_at', 'updated_at']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        if not request or not getattr(request.user, 'is_authenticated', False):
            return
        if request.user.role == 'superadmin':
            users = User.objects.all()
        elif request.user.company:
            users = User.objects.filter(company=request.user.company)
        else:
            users = User.objects.none()
        for name in ('approvers', 'finance_users'):
            if name in self.fields:
                self.fields[name].queryset = users


class PerDiemScaleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PerDiemScale
        fields = ['id', 'company', 'zone_name', 'daily_rate', 'currency', 'created_at', 'updated_at']
        read_only_fields = ['id', 'company', 'created_at', 'updated_at']


class RoundedDistanceField(serializers.DecimalField):
    """Accepts extra decimals in the payload but stores at most two."""

    def validate_precision(self, value):
        # Precision is enforced by quantize(), using half-up rounding.
        return value

    def quantize(self, value):
        return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class MissionSerializer(serializers.ModelSerializer):
    distance_km = RoundedDistanceField(
        max_digits=20, decimal_places=2, required=False, allow_null=True
    )
    members = MissionMemberSerializer(many=True, read_only=True)
    expenses = MissionExpenseSerializer(many=True, read_only=True)
    advance = MissionAdvanceSerializer(read_only=True)
    settlement = MissionSettlementSerializer(read_only=True)
    history = MissionHistorySerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        many=True, queryset=User.objects.none(), write_only=True,
        source='members_data', required=False
    )
    leader_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.none(), write_only=True,
        source='leader_data', required=False, allow_null=True
    )
    transports = MissionTransportSerializer(many=True, read_only=True)
    transports_data = MissionTransportSerializer(many=True, write_only=True, required=False)
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    total_cost = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    frais_de_mission = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    duration_days = serializers.SerializerMethodField()

    project_detail = MissionProjectSerializer(source='project', read_only=True)
    tasks_detail = MissionTaskSerializer(source='tasks', many=True, read_only=True)
    milestones_detail = MissionMilestoneSerializer(source='milestones', many=True, read_only=True)

    class Meta:
        model = Mission
        fields = [
            'id', 'title', 'description', 'status',
            'destination_name', 'destination_lat', 'destination_lng', 'distance_km',
            'start_date', 'end_date',
            'cost_per_diem', 'cost_accommodation', 'cost_transport', 'cost_other',
            'currency', 'total_cost', 'frais_de_mission', 'created_by', 'created_by_name',
            'expense_report', 'mission_report',
            'submitted_at', 'approved_at', 'settled_at',
            'per_diem_justification', 'per_diem_justification_by', 'per_diem_justified_at',
            'members', 'member_ids', 'leader_id',
            'transports', 'transports_data',
            'expenses', 'advance', 'settlement', 'history',
            'project', 'project_detail',
            'tasks', 'tasks_detail',
            'milestones', 'milestones_detail',
            'duration_days', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'status', 'created_by', 'created_at', 'updated_at',
            'total_cost', 'frais_de_mission', 'submitted_at', 'approved_at',
            'settled_at', 'per_diem_justification', 'per_diem_justification_by',
            'per_diem_justified_at', 'expenses', 'advance', 'settlement', 'history',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        if not request or not getattr(request.user, 'is_authenticated', False):
            return
        company = request.user.company
        selectable_users = User.objects.filter(
            is_active=True, approval_status='approved'
        )
        if request.user.role == 'superadmin':
            # Superadmins keep broad read visibility, but mission members must
            # still belong to the same company as the mission they edit.
            users = selectable_users.filter(company=company) if company else User.objects.none()
            projects = Project.objects.all()
            tasks = Task.objects.all()
            milestones = Milestone.objects.all()
        elif company:
            users = selectable_users.filter(company=company)
            projects = Project.objects.filter(company=company)
            tasks = Task.objects.filter(project__company=company)
            milestones = Milestone.objects.filter(project__company=company)
        else:
            users = User.objects.none()
            projects = Project.objects.none()
            tasks = Task.objects.none()
            milestones = Milestone.objects.none()
        for name in ('member_ids', 'leader_id'):
            if name in self.fields:
                field = self.fields[name]
                # ManyRelatedField delegates lookups to its child relation.
                relation = getattr(field, 'child_relation', field)
                relation.queryset = users
        for name, queryset in (
            ('project', projects), ('tasks', tasks), ('milestones', milestones)
        ):
            if name in self.fields:
                self.fields[name].queryset = queryset

    def get_duration_days(self, obj):
        if obj.start_date and obj.end_date:
            return (obj.end_date - obj.start_date).days + 1
        return None

    def _apply_transports(self, mission, transports_data):
        """Remplace les transports et recalcule le coût de transport total."""
        mission.transports.all().delete()
        total = 0
        for t in transports_data or []:
            # Pour un véhicule du parc, le cout saisi = carburant
            cost = Decimal(str(t.get('cout', 0) or 0))
            MissionTransport.objects.create(
                mission=mission,
                company=mission.company,
                mode=t.get('mode', 'taxi'),
                description=t.get('description', ''),
                vehicule=t.get('vehicule'),
                cout=cost,
            )
            total += cost
        mission.cost_transport = total
        mission.save(update_fields=['cost_transport', 'updated_at'])

    def validate(self, attrs):
        if self.initial_data and 'status' in self.initial_data:
            raise serializers.ValidationError({
                'status': [{
                    'detail': 'Le statut ne peut être modifié que via une action de workflow.',
                    'code': 'status_read_only',
                }]
            })
        instance = getattr(self, 'instance', None)
        editable_before_approval = {
            'title', 'description', 'destination_name', 'destination_lat',
            'destination_lng', 'distance_km', 'start_date', 'end_date',
            'cost_per_diem', 'cost_accommodation', 'cost_transport', 'cost_other',
            'currency', 'project', 'tasks', 'milestones', 'member_ids', 'leader_id',
            'transports_data',
        }
        if instance and instance.status == 'settled' and attrs:
            raise serializers.ValidationError({
                'status': [{'detail': 'Une mission réglée n\'est plus modifiable.', 'code': 'settled_immutable'}]
            })
        if instance and instance.status not in ('draft', 'rejected'):
            for field in editable_before_approval & set(attrs):
                raise serializers.ValidationError({
                    field: [{
                        'detail': 'Ce champ n\'est modifiable qu\'avant approbation ou via une resoumission.',
                        'code': 'mission_locked',
                    }]
                })

        request = self.context.get('request')
        company = getattr(getattr(request, 'user', None), 'company', None)
        transports = attrs.get('transports_data') or []
        for t in transports:
            vehicule = t.get('vehicule')
            if vehicule is not None:
                if vehicule.company_id != (company.id if company else vehicule.company_id):
                    raise serializers.ValidationError(
                        {'transports_data': 'Le véhicule sélectionné n\'appartient pas à votre entreprise.'}
                    )
                # Le véhicule du parc ne peut être choisi que dans le mode vehicule_parc
                if t.get('mode') != 'vehicule_parc':
                    raise serializers.ValidationError(
                        {'transports_data': 'Un véhicule du parc ne peut être lié qu\'au mode "Véhicule du parc".'}
                    )
        return attrs

    def create(self, validated_data):
        members_data = validated_data.pop('members_data', [])
        leader_data = validated_data.pop('leader_data', None)
        task_ids = validated_data.pop('tasks', [])
        milestone_ids = validated_data.pop('milestones', [])
        transports_data = validated_data.pop('transports_data', [])

        mission = Mission.objects.create(**validated_data)

        if task_ids:
            mission.tasks.set(task_ids)
        if milestone_ids:
            mission.milestones.set(milestone_ids)

        if leader_data:
            MissionMember.objects.create(
                mission=mission, user=leader_data, is_leader=True
            )
            if leader_data not in members_data:
                members_data.append(leader_data)

        for user in members_data:
            if not mission.members.filter(user=user).exists():
                is_leader = bool(leader_data and user.id == leader_data.id)
                MissionMember.objects.create(
                    mission=mission, user=user, is_leader=is_leader
                )

        self._apply_transports(mission, transports_data)

        return mission

    def update(self, instance, validated_data):
        members_data = validated_data.pop('members_data', None)
        leader_data = validated_data.pop('leader_data', None)
        task_ids = validated_data.pop('tasks', None)
        milestone_ids = validated_data.pop('milestones', None)
        transports_data = validated_data.pop('transports_data', None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if task_ids is not None:
            instance.tasks.set(task_ids)
        if milestone_ids is not None:
            instance.milestones.set(milestone_ids)

        if leader_data:
            instance.members.update(is_leader=False)
            member, _ = instance.members.get_or_create(
                mission=instance, user=leader_data
            )
            member.is_leader = True
            member.save()

        if members_data is not None:
            existing = {m.user_id: m for m in instance.members.all()}
            new_ids = [u.id for u in members_data]
            for uid, member in existing.items():
                if uid not in new_ids:
                    member.delete()
            for user in members_data:
                if user.id not in existing:
                    is_leader = bool(leader_data and user.id == leader_data.id)
                    MissionMember.objects.create(
                        mission=instance, user=user, is_leader=is_leader
                    )

        if transports_data is not None:
            self._apply_transports(instance, transports_data)
        else:
            # Si les transports ne sont pas fournis, garder cost_transport cohérent
            instance.save()

        return instance


class MissionDetailSerializer(MissionSerializer):
    members = MissionMemberSerializer(many=True, read_only=True)
