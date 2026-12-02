# Generated manually for the project-case hardening migration.

import django.db.models.deletion
from django.db import migrations, models


def infer_case_locations(apps, schema_editor):
    """Attach existing cases to the physical location their orders used."""
    ProjectCase = apps.get_model('lad_project', 'ProjectCase')
    ProjectCaseOrder = apps.get_model('lad_project', 'ProjectCaseOrder')

    for case in ProjectCase.objects.filter(location__isnull=True):
        link = (
            ProjectCaseOrder.objects.filter(case=case)
            .select_related('order')
            .order_by('pk')
            .first()
        )

        if link is None or link.order is None:
            continue

        location_id = (
            link.order.destination_id
            if link.role == 'out'
            else link.order.take_from_id
        )

        if location_id:
            case.location_id = location_id
            case.save(update_fields=['location'])


class Migration(migrations.Migration):

    dependencies = [
        ('lad_project', '0002_finalbalanceapproval'),
        ('stock', '0130_delete_stockitemtracking'),
    ]

    operations = [
        migrations.AddField(
            model_name='projectcase',
            name='location',
            field=models.ForeignKey(
                blank=True,
                help_text='محل انبار کالای پروژه؛ مبدأ/مقصد حواله‌ها با این محل تطبیق داده می‌شود',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='project_cases',
                to='stock.stocklocation',
                verbose_name='محل پروژه',
            ),
        ),
        migrations.AddField(
            model_name='projectcase',
            name='reopen_count',
            field=models.PositiveIntegerField(default=0, verbose_name='تعداد بازگشایی'),
        ),
        migrations.AddField(
            model_name='projectcase',
            name='last_reopened_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='آخرین بازگشایی'),
        ),
        migrations.AddField(
            model_name='projectcase',
            name='last_reopen_reason',
            field=models.TextField(blank=True, verbose_name='دلیل آخرین بازگشایی'),
        ),
        migrations.AddField(
            model_name='caseapproval',
            name='lines_snapshot',
            field=models.JSONField(blank=True, default=dict, verbose_name='تراز اقلام در زمان تأیید'),
        ),
        migrations.AddField(
            model_name='caseapproval',
            name='accepted_mismatch',
            field=models.BooleanField(default=False, verbose_name='پذیرش مغایرت موجودی'),
        ),
        migrations.AddField(
            model_name='finalbalanceapproval',
            name='lines_snapshot',
            field=models.JSONField(blank=True, default=dict, verbose_name='تراز اقلام در زمان تأیید نهایی'),
        ),
        migrations.AddField(
            model_name='casereport',
            name='order',
            field=models.ForeignKey(
                blank=True,
                help_text='اگر ثبت شود، این گزارش فقط همان حوالهٔ مصرف را پوشش می‌دهد',
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='case_reports',
                to='order.transferorder',
                verbose_name='حوالهٔ مصرف',
            ),
        ),
        migrations.RunPython(infer_case_locations, migrations.RunPython.noop),
    ]
