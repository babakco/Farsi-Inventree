# Generated manually: contractor workshops (transfer-order destination).

import InvenTree.models
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('lad_project', '0005_project_order_party'),
        # The workshop is a stock location and belongs to a company; both
        # tables must exist before this binding is created.
        ('company', '__latest__'),
        ('stock', '__latest__'),
    ]

    operations = [
        migrations.CreateModel(
            name='ContractorSite',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(blank=True, help_text='اگر خالی بماند نام شرکت استفاده می‌شود', max_length=150, verbose_name='نام کارگاه')),
                ('active', models.BooleanField(default=True, verbose_name='فعال')),
                ('notes', models.TextField(blank=True, verbose_name='یادداشت')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')),
                ('company', models.ForeignKey(help_text='شرکتی که کالا را در این کارگاه تحویل می‌گیرد', on_delete=django.db.models.deletion.PROTECT, related_name='contractor_sites', to='company.company', verbose_name='پیمانکار (شرکت)')),
                ('location', models.OneToOneField(help_text='همان محلی که در «مقصد» حوالهٔ انتقال انتخاب می‌شود', on_delete=django.db.models.deletion.PROTECT, related_name='contractor_site', to='stock.stocklocation', verbose_name='محل کارگاه')),
            ],
            options={
                'verbose_name': 'کارگاه پیمانکار (مقصد حواله)',
                'verbose_name_plural': 'کارگاه‌های پیمانکاران',
                'ordering': ['company__name', 'pk'],
                'constraints': [
                    models.UniqueConstraint(fields=('location',), name='lad_project_unique_contractor_site'),
                ],
            },
            bases=(InvenTree.models.ContentTypeMixin, InvenTree.models.PluginValidationMixin, models.Model),
        ),
    ]
