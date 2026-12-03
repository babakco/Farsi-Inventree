"""Project case workflow plug-in.

Turns the "ship material to a project -> consume it on site -> send the rest
back" cycle into an enforced, auditable process on top of InvenTree transfer
orders, without touching core code.

Key rules
---------
* A case holds **any number** of transfer orders, each in one of three roles
  (outgoing / consumed / returned). The balance is the sum over all of them.
* Completing a *consume* order requires an approving inspector report.
* Closing a case requires an explicit approval from a project inspector.
"""

from django.apps import apps as django_apps
from django.urls import path

from generic.states import TransitionMethod
from order.models import TransferOrder
from order.status_codes import TransferOrderStatus
from plugin import InvenTreePlugin
from plugin.mixins import (
    AppMixin,
    EventMixin,
    SettingsMixin,
    TransitionMixin,
    UrlsMixin,
    UserInterfaceMixin,
)

import logging

logger = logging.getLogger('inventree')

PLUGIN_SLUG = 'lad-project'

#: Guard so the Django options cache is only cleared once per process.
_META_CACHE_CLEARED = False


def _models():
    """Return the plug-in models module via its canonical import path.

    Never import ``.models`` (relative) here: during discovery InvenTree imports
    this module as ``lad_project.core``, while the Django app is registered as
    ``plugins.lad_project``. Importing the relative path would create a second
    module object and register every model twice, which Django rejects with
    "doesn't declare an explicit app_label". Always resolve the canonical path.
    """
    from plugins.lad_project import models

    return models


def _setting(key: str, default=True) -> bool:
    """Read a plug-in setting, falling back to ``default`` on any failure.

    The transition guard is a plain object (not a bound plug-in instance), so the
    setting is read back through the registry. A failure must never silently
    disable the enforcement, hence the strict default.
    """
    try:
        from plugin import registry

        plugin = registry.get_plugin(PLUGIN_SLUG)

        if plugin is None:
            return default

        return bool(plugin.get_setting(key, default))
    except Exception:  # pragma: no cover - registry not ready during discovery
        return default


class ConsumeOrderGuard(TransitionMethod):
    """Block completing a consume order until an inspector approved the work."""

    def transition(self, current_state, target_state, instance, default_action, **kwargs):
        """Veto the transition when the linked case has no approving report."""
        if not isinstance(instance, TransferOrder):
            return False

        if target_state != TransferOrderStatus.COMPLETE.value:
            return False

        if not _setting('REQUIRE_REPORT_TO_COMPLETE'):
            # The organisation explicitly opted out of the enforcement.
            return False

        models = _models()
        CaseOrderRole = models.CaseOrderRole
        CaseReport = models.CaseReport

        # Only orders attached to a case *as a consume order* are guarded: a
        # plain transfer order keeps working exactly as core expects.
        link = (
            models.ProjectCaseOrder.objects.filter(
                order=instance, role=CaseOrderRole.CONSUME.value
            )
            .select_related('case')
            .first()
        )

        if link is None:
            return False

        case = link.case

        # New reports name the exact consume order they cover. When such a
        # report exists it is authoritative; only legacy reports (no order)
        # fall back to the date heuristic.
        if case.reports.filter(order=instance).exists():
            reports = case.reports.filter(order=instance)
        else:
            reports = case.reports.filter(order__isnull=True)

        reports = reports.filter(
            result__in=[
                CaseReport.Result.APPROVED.value,
                CaseReport.Result.PARTIAL.value,
            ]
        ).exclude(
            # A "partial" report that verified nothing (everything rejected)
            # is not an approval and must not unlock consumption.
            result=CaseReport.Result.PARTIAL.value,
            verified_quantity__lte=0,
        )

        # A legacy report only covers the consume wave it was written for. An
        # old approval must not silently unlock every future consumption of
        # the same case: require the report to be dated on/after the order was
        # issued.
        cutoff = instance.issue_date or instance.creation_date

        if cutoff is not None:
            reports = reports.filter(report_date__gte=cutoff)

        if reports.exists():
            return False

        from django.core.exceptions import ValidationError

        raise ValidationError(
            'حوالهٔ {ref} کالای پروندهٔ پروژه {case} را مصرف می‌کند. پیش از تکمیل '
            'این حواله، گزارش بازرس با نتیجهٔ «تأیید کامل» یا «تأیید جزئی» ثبت '
            'کنید.'.format(ref=instance.reference, case=case.reference)
        )


class ClosedCaseGuard(TransitionMethod):
    """Prevent stock from moving on an order whose case is already closed."""

    def transition(self, current_state, target_state, instance, default_action, **kwargs):
        """Veto completion when the linked case has been closed."""
        if not isinstance(instance, TransferOrder):
            return False

        if target_state != TransferOrderStatus.COMPLETE.value:
            return False

        models = _models()
        links = models.ProjectCaseOrder.objects.filter(order=instance).select_related(
            'case'
        )

        for link in links:
            if link.case.status == models.ProjectCaseStatus.CLOSED.value:
                from django.core.exceptions import ValidationError  # noqa: PLC0415

                raise ValidationError(
                    'حوالهٔ {} به پروندهٔ بسته‌شدهٔ {} متصل است. برای تغییر تراز، '
                    'ابتدا پرونده را بازگشایی کنید.'.format(
                        instance.reference, link.case.reference
                    )
                )

        return False


class LadProjectPlugin(
    AppMixin,
    SettingsMixin,
    UrlsMixin,
    UserInterfaceMixin,
    TransitionMixin,
    EventMixin,
    InvenTreePlugin,
):
    """Project material balance (out / consume / return) workflow."""

    NAME = 'LadProject'
    SLUG = PLUGIN_SLUG
    TITLE = 'پرونده‌های پروژه'
    DESCRIPTION = (
        'تراز کالای هر پروژه: خروج کالا به پروژه، مصرف/نصب در محل، برگشت '
        'مابقی به انبار، و تأیید تراز توسط بازرس پروژه.'
    )
    VERSION = '2.1.1'
    AUTHOR = 'Lad Telecom'
    WEBSITE = 'https://ladtelecom.com'

    SETTINGS = {
        'REQUIRE_REPORT_TO_COMPLETE': {
            'name': 'الزام گزارش بازرس برای مصرف',
            'description': (
                'تا زمانی که گزارش تأییدشدهٔ بازرس ثبت نشود، تکمیل حوالهٔ '
                'مصرف/نصب مسدود می‌شود.'
            ),
            'default': True,
            'validator': bool,
        },
        'REQUIRE_APPROVAL_TO_CLOSE': {
            'name': 'الزام تأیید بازرس برای بستن پرونده',
            'description': (
                'بدون تأیید صریح بازرس پروژه، پرونده بسته نمی‌شود - حتی اگر '
                'تراز صفر باشد.'
            ),
            'default': True,
            'validator': bool,
        },
        'SHOW_PANEL_ON_TRANSFER_ORDER': {
            'name': 'نمایش پنل در صفحهٔ حواله',
            'description': 'پنل پروندهٔ پروژه را در صفحهٔ حواله‌های انتقال نشان بده.',
            'default': True,
            'validator': bool,
        },
    }

    TRANSITION_HANDLERS = [ConsumeOrderGuard(), ClosedCaseGuard()]

    def __init__(self, *args, **kwargs):
        """Clear Django's options cache once the plug-in models are loaded.

        InvenTree imports plug-in models *after* Django's app registry has been
        populated, so any ``Options`` cache built earlier does not know about
        the reverse relations these models add (``TransferOrder.project_party``,
        ``StockLocation.contractor_site``, ...). Without this, a valid query
        such as ``select_related('order__project_party')`` raises
        ``FieldError: Invalid field name(s) given in select_related`` in a fresh
        worker or management command.

        The cache is rebuilt lazily, so clearing it here costs one startup pass
        and nothing afterwards.
        """
        super().__init__(*args, **kwargs)

        global _META_CACHE_CLEARED

        if not _META_CACHE_CLEARED:
            django_apps.clear_cache()
            _META_CACHE_CLEARED = True

    # --- URLs -------------------------------------------------------------
    def setup_urls(self):
        """Return the JSON URL patterns exposed by this plug-in."""
        from . import views

        return [
            path('api/lookup/', views.api_lookup, name='api-lookup'),
            path('api/case/', views.api_case_list, name='api-case-list'),
            path('api/case/<int:pk>/', views.api_case_detail, name='api-case-detail'),
            path('api/case/<int:pk>/sync/', views.api_case_sync, name='api-case-sync'),
            path(
                'api/case/<int:pk>/final-approve/',
                views.api_case_final_approve,
                name='api-case-final-approve',
            ),
            path(
                'api/case/<int:pk>/orders/',
                views.api_case_orders,
                name='api-case-orders',
            ),
            path(
                'api/case/<int:pk>/approve/',
                views.api_case_approve,
                name='api-case-approve',
            ),
            path('api/case/<int:pk>/close/', views.api_case_close, name='api-case-close'),
            path(
                'api/case/<int:pk>/reopen/',
                views.api_case_reopen,
                name='api-case-reopen',
            ),
            path(
                'api/case/<int:pk>/report/',
                views.api_report_create,
                name='api-report-create',
            ),
            path(
                'api/case/<int:pk>/contractors/',
                views.api_case_contractors,
                name='api-case-contractors',
            ),
            path(
                'api/contractor/<int:pk>/',
                views.api_contractor_detail,
                name='api-contractor-detail',
            ),
            path(
                'api/case/<int:pk>/requirements/',
                views.api_case_requirements,
                name='api-case-requirements',
            ),
            path(
                'api/requirement/<int:pk>/',
                views.api_requirement_detail,
                name='api-requirement-detail',
            ),
            path(
                'api/case/<int:pk>/transfers/',
                views.api_case_transfers,
                name='api-case-transfers',
            ),
            path(
                'api/report/contractors/',
                views.api_contractor_report,
                name='api-contractor-report',
            ),
            path(
                'api/order-link/<int:pk>/',
                views.api_order_link_delete,
                name='api-order-link-delete',
            ),
            path('api/order/<int:pk>/', views.api_order_detail, name='api-order'),
            path(
                'api/order/<int:pk>/party/',
                views.api_order_party,
                name='api-order-party',
            ),
            path('api/order/<int:pk>/case/', views.api_order_case, name='api-order-case'),
            path(
                'api/contractor-sites/',
                views.api_contractor_sites,
                name='api-contractor-sites',
            ),
            path(
                'api/contractor-site/<int:pk>/',
                views.api_contractor_site_detail,
                name='api-contractor-site-detail',
            ),
            path(
                'api/case/<int:pk>/export/',
                views.api_case_export,
                name='api-case-export',
            ),
            path('api/export/', views.api_export_cases, name='api-export-cases'),
        ]

    # --- UI ---------------------------------------------------------------
    def get_ui_panels(self, request, context, **kwargs):
        """Inject the project case panel into transfer order pages."""
        context = context or {}

        if context.get('target_model') != 'transferorder':
            return []

        if not context.get('target_id'):
            return []

        if not self.get_setting('SHOW_PANEL_ON_TRANSFER_ORDER'):
            return []

        return [
            {
                'key': 'lad-project-panel',
                'title': 'پروندهٔ پروژه',
                'description': 'تراز کالای پروژه و تأیید بازرس',
                'icon': 'ti:briefcase:outline',
                'source': self.plugin_static_file('project_panel.js'),
            }
        ]

    def get_ui_navigation_items(self, request, context, **kwargs):
        """Add a 'Project Cases' entry to the top navigation bar."""
        return [
            {
                'key': 'lad-project-nav',
                'title': 'پرونده‌های پروژه',
                'icon': 'ti:briefcase',
                'options': {'url': f'plugin/{self.slug}/cases'},
            }
        ]

    def get_ui_routes(self, request, context, **kwargs):
        """Register the full page route for the project dashboard."""
        return [
            {
                'key': 'lad-project-cases',
                'title': 'پرونده‌های پروژه',
                'source': self.plugin_static_file('project_page.js:getFeature'),
                'options': {'path': 'cases'},
            }
        ]

    # --- Events -----------------------------------------------------------
    def wants_process_event(self, event: str) -> bool:
        """Subscribe to transfer order completion / cancellation events."""
        return event in {'transferorder.completed', 'transferorder.cancelled'}

    def process_event(self, event: str, *args, **kwargs):
        """Keep the case lines in sync with the stock ledger."""
        order_id = kwargs.get('id')

        if not order_id:
            return

        models = _models()

        links = models.ProjectCaseOrder.objects.filter(order_id=order_id).select_related(
            'case'
        )

        for link in links:
            try:
                from plugins.lad_project.views import sync_case_lines

                sync_case_lines(link.case)

                # Cancelling one order must not silently cancel the whole case:
                # other completed orders may already have moved stock. The case
                # stays open and `blockers` shows the incomplete/cancelled order
                # until somebody detaches it explicitly.
            except Exception:  # pragma: no cover - never break the worker
                logger.exception('Failed to sync project case %s', link.case_id)
