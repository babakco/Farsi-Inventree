"""Django app configuration for the project case plug-in."""

from django.apps import AppConfig


class LadProjectConfig(AppConfig):
    """AppConfig which registers the plug-in models with Django."""

    name = 'plugins.lad_project'
    label = 'lad_project'
    default_auto_field = 'django.db.models.AutoField'
    verbose_name = 'پرونده‌های پروژه'
