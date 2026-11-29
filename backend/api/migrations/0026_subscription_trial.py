from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone


TRIAL_DAYS = 30


def grant_initial_trials(apps, schema_editor):
    """Give companies without a paid subscription the 30-day trial."""
    Company = apps.get_model('api', 'Company')
    Subscription = apps.get_model('api', 'Subscription')
    now = timezone.now()
    trial_end = now + timedelta(days=TRIAL_DAYS)

    subscribed_ids = Subscription.objects.filter(
        status__in=('active', 'trialing')
    ).values_list('company_id', flat=True)

    for company in Company.objects.exclude(id__in=subscribed_ids):
        subscription = Subscription.objects.filter(company=company).first()
        if subscription:
            subscription.plan = 'team'
            subscription.status = 'trialing'
            subscription.trial_start = now
            subscription.trial_end = trial_end
            subscription.save(update_fields=[
                'plan', 'status', 'trial_start', 'trial_end', 'updated_at'
            ])
        else:
            Subscription.objects.create(
                company=company,
                plan='team',
                billing_cycle='month',
                status='trialing',
                trial_start=now,
                trial_end=trial_end,
            )


class Migration(migrations.Migration):
    dependencies = [
        ('api', '0025_user_approval'),
    ]

    operations = [
        migrations.AddField(
            model_name='subscription',
            name='trial_start',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='subscription',
            name='trial_end',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(grant_initial_trials, migrations.RunPython.noop),
    ]
