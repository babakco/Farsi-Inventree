# Generated manually for the multi-contractor project workflow.

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('lad_project', '0003_project_location_audit'),
        ('company', '0001_initial'),
        ('part', '0155_move_pricing_models'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ProjectContractor',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(blank=True, help_text='اگر خالی بماند نام شرکت مجری استفاده می‌شود', max_length=150, verbose_name='مجری / تیم')),
                ('contact_name', models.CharField(blank=True, max_length=150, verbose_name='نام رابط')),
                ('phone', models.CharField(blank=True, max_length=64, verbose_name='تلفن')),
                ('notes', models.TextField(blank=True, verbose_name='یادداشت')),
                ('is_primary', models.BooleanField(default=False, help_text='مجری اصلی پروژه؛ فقط یکی از مجریان می‌تواند اصلی باشد', verbose_name='مجری اصلی')),
                ('active', models.BooleanField(default=True, verbose_name='فعال')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')),
                ('case', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='contractors', to='lad_project.projectcase', verbose_name='پرونده')),
                ('company', models.ForeignKey(help_text='شرکت طرف قرارداد؛ چند تیم از یک شرکت می‌توانند ثبت شوند', on_delete=django.db.models.deletion.PROTECT, related_name='project_contractor_assignments', to='company.company', verbose_name='مجری')),
            ],
            options={
                'verbose_name': 'مجری پرونده',
                'verbose_name_plural': 'مجریان پرونده',
                'ordering': ['-is_primary', 'pk'],
                'constraints': [
                    models.UniqueConstraint(fields=('case', 'company', 'name'), name='lad_project_unique_contractor'),
                    models.UniqueConstraint(condition=models.Q(('is_primary', True)), fields=('case',), name='lad_project_single_primary_contractor'),
                ],
            },
        ),
        migrations.CreateModel(
            name='ProjectCaseRequirement',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('planned_quantity', models.DecimalField(decimal_places=3, default=0, max_digits=15, verbose_name='مقدار برنامه‌ریزی‌شده')),
                ('note', models.TextField(blank=True, verbose_name='یادداشت')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')),
                ('case', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='requirements', to='lad_project.projectcase', verbose_name='پرونده')),
                ('contractor', models.ForeignKey(blank=True, help_text='اگر خالی بماند، برنامه در سطح کل پروژه است', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='requirements', to='lad_project.projectcontractor', verbose_name='مجری')),
                ('part', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='project_case_requirements', to='part.part', verbose_name='قطعه')),
            ],
            options={
                'verbose_name': 'قلم برنامهٔ تحویل پروژه',
                'verbose_name_plural': 'اقلام برنامهٔ تحویل پروژه',
                'ordering': ['pk'],
                'constraints': [
                    models.UniqueConstraint(fields=('case', 'contractor', 'part'), name='lad_project_unique_requirement'),
                ],
            },
        ),
        migrations.CreateModel(
            name='ProjectContractorTransfer',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantity', models.DecimalField(decimal_places=3, default=0, max_digits=15, verbose_name='مقدار')),
                ('transfer_date', models.DateField(default=django.utils.timezone.localdate, verbose_name='تاریخ انتقال')),
                ('reference', models.CharField(blank=True, max_length=100, verbose_name='شمارهٔ سند/صورت‌جلسه')),
                ('note', models.TextField(blank=True, verbose_name='توضیح')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')),
                ('case', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='contractor_transfers', to='lad_project.projectcase', verbose_name='پرونده')),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='project_contractor_transfers', to=settings.AUTH_USER_MODEL, verbose_name='ثبت‌کننده')),
                ('from_contractor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='transfers_out', to='lad_project.projectcontractor', verbose_name='از مجری')),
                ('part', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='project_contractor_transfers', to='part.part', verbose_name='قطعه')),
                ('to_contractor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='transfers_in', to='lad_project.projectcontractor', verbose_name='به مجری')),
            ],
            options={
                'verbose_name': 'انتقال بین مجریان پروژه',
                'verbose_name_plural': 'انتقال‌های بین مجریان پروژه',
                'ordering': ['-pk'],
            },
        ),
        migrations.AddField(
            model_name='projectcaseorder',
            name='contractor',
            field=models.ForeignKey(blank=True, help_text='تحویل‌گیرنده یا برگشت‌دهندهٔ این حواله در پروژه', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='order_links', to='lad_project.projectcontractor', verbose_name='مجری'),
        ),
    ]
