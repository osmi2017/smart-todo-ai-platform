from decimal import Decimal

from django.db import migrations


FORWARD_STATUS = {
    'planned': 'draft',
    'in_progress': 'in_progress',
    'completed': 'settled',
    'cancelled': 'cancelled',
}

BACKWARD_STATUS = {
    'draft': 'planned',
    'submitted': 'planned',
    'approved': 'planned',
    'rejected': 'planned',
    'in_progress': 'in_progress',
    'report_submitted': 'completed',
    'settled': 'completed',
    'cancelled': 'cancelled',
}


def migrate_statuses(apps, mapping, create_legacy_settlement=False):
    Mission = apps.get_model('api', 'Mission')
    Settlement = apps.get_model('api', 'MissionSettlement')
    for mission in Mission.objects.all().iterator():
        new_status = mapping.get(mission.status)
        if not new_status or new_status == mission.status:
            continue
        if create_legacy_settlement and new_status == 'settled':
            Settlement.objects.get_or_create(
                mission_id=mission.id,
                defaults={
                    'amount': Decimal('0.00'),
                    'direction': 'none',
                    'recorded_by_id': mission.created_by_id,
                    'snapshot': {
                        'legacy': True,
                        'previous_status': mission.status,
                        'note': 'Migrated from legacy completed mission',
                    },
                },
            )
        mission.status = new_status
        mission.save(update_fields=['status'])
    if not create_legacy_settlement:
        Settlement.objects.filter(snapshot__legacy=True).delete()


class Migration(migrations.Migration):
    dependencies = [('api', '0027_mission_workflow')]

    operations = [
        migrations.RunPython(
            lambda apps, schema_editor: migrate_statuses(
                apps, FORWARD_STATUS, create_legacy_settlement=True
            ),
            lambda apps, schema_editor: migrate_statuses(apps, BACKWARD_STATUS),
        ),
    ]
