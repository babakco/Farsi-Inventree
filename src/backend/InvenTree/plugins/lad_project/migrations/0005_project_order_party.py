# Generated manually: contractor / recipient names recorded on a transfer order.

import InvenTree.models
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('lad_project', '0004_multi_contractor'),
        # The names live on the order itself, so the order table must exist
        # before this foreign key is created (fresh installs included).
        ('order', '__latest__'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ProjectOrderParty',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('contractor_name', models.CharField(blank=True, help_text='پیمانکار یا مجری‌ای که این حواله برای او صادر می‌شود', max_length=200, verbose_name='نام پیمانکار (مجری)')),
                ('recipient_name', models.CharField(blank=True, help_text='شخص یا تیمی که کالا را در پروژه تحویل می‌گیرد', max_length=200, verbose_name='نام تحویل گیرنده')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='زمان ویرایش')),
                ('order', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='project_party', to='order.transferorder', verbose_name='حواله')),
                ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='project_order_parties', to=settings.AUTH_USER_MODEL, verbose_name='ثبت‌کننده')),
            ],
            options={
                'verbose_name': 'پیمانکار و تحویل گیرندهٔ حواله',
                'verbose_name_plural': 'پیمانکاران و تحویل گیرندگان حواله',
                'ordering': ['pk'],
            },
            bases=(InvenTree.models.ContentTypeMixin, InvenTree.models.PluginValidationMixin, models.Model),
        ),
    ]
