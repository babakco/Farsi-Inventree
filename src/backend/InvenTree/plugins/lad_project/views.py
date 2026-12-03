"""JSON views for the project case plug-in.

Served under ``/plugin/lad-project/`` and consumed by the React side of the
plug-in (dashboard page + transfer order panel).

Notes
-----
InvenTree imports plug-in modules twice: once while *discovering* plug-ins
(as bare ``lad_project.*`` modules, before any Django app is registered) and
later as ``plugins.lad_project.*`` once the app is installed. To avoid
registering the models twice, every model import in this module is performed
lazily through :func:`models_module`, which always resolves the canonical
``plugins.lad_project.models`` path.
"""

import json
import logging
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

logger = logging.getLogger('inventree')


def models_module():
    """Return the canonical models module for this plug-in."""
    from plugins.lad_project import models  # noqa: PLC0415

    return models


def _decimal(value, default='0'):
    """Convert a JSON value into a Decimal, tolerating empty input."""
    if value in (None, ''):
        return Decimal(default)

    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError(f'عدد نامعتبر: {value}') from exc

    if not number.is_finite():
        raise ValidationError(f'عدد نامعتبر: {value}')

    return number


def _can_edit(user) -> bool:
    """Return True if the user may modify project cases.

    Besides back-office staff, the operational warehouse roles (manager,
    keeper and operator) may create cases and attach transfer orders.  The
    inspector-only actions are checked separately so they stay restricted.
    """
    if not user.is_authenticated:
        return False

    if user.is_staff or user.is_superuser:
        return True

    return models_module().is_project_editor(user)


def _can_close(user) -> bool:
    """Return True if the user may close an approved project case."""
    if not user.is_authenticated:
        return False

    models = models_module()

    return bool(models.is_project_manager(user) or models.is_inspector(user))


def _can_reopen(user) -> bool:
    """Return True if the user may reopen a closed project case."""
    if not user.is_authenticated:
        return False

    return models_module().is_project_manager(user)


def _can_delete(user) -> bool:
    """Return True if the user may delete a whole project case."""
    if not user.is_authenticated:
        return False

    return models_module().is_project_manager(user)


def _require_approval_default() -> bool:
    """Return the live value of the ``REQUIRE_APPROVAL_TO_CLOSE`` setting."""
    try:
        from plugin import registry  # noqa: PLC0415

        plugin = registry.get_plugin('lad-project')

        if plugin is None:
            return True

        return bool(plugin.get_setting('REQUIRE_APPROVAL_TO_CLOSE', True))
    except Exception:  # pragma: no cover - registry not ready during discovery
        return True


def _parse_pk(value):
    """Parse an optional foreign-key id from a JSON payload.

    Returns None for an empty value and raises ValidationError for anything
    that is not an integer, so callers can answer with a clean 400 instead of
    letting Django raise ValueError deep inside a queryset.
    """
    if value is None or value == '':
        return None

    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError('شناسهٔ انتخاب‌شده معتبر نیست.') from exc


def _body(request) -> dict:
    """Parse the JSON request body."""
    if not request.body:
        return {}

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError as exc:
        raise ValidationError('بدنهٔ JSON نامعتبر است') from exc

    if not isinstance(data, dict):
        raise ValidationError('بدنهٔ JSON باید یک شیء باشد.')

    return data


def _error(message, status: int = 400):
    """Return a JSON error response."""
    return JsonResponse({'success': False, 'error': str(message)}, status=status)


def _status_label(status: str) -> str:
    """Return the human readable label for a case status value."""
    choices = dict(models_module().ProjectCaseStatus.choices)

    return str(choices.get(status, status))


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def validate_role_compatibility(order, role) -> None:
    """Validate that a transfer order is physically fit for the given role.

    The balance identity (``outgoing - consumed - returned``) only means
    something when each order really moves stock the way its role claims:

    * ``consume`` orders must have ``consume=True``, otherwise the goods are
      moved somewhere while the books say they were installed - stock silently
      disappears from the balance but not from the warehouse,
    * ``out`` and ``return`` orders must **not** consume stock, otherwise the
      same units are subtracted twice.
    """
    models = models_module()
    CaseOrderRole = models.CaseOrderRole

    if role == CaseOrderRole.CONSUME.value:
        if not order.consume:
            raise ValidationError(
                'حوالهٔ {} برای نقش «مصرف/نصب» باید تیک «مصرف موجودی» داشته '
                'باشد، وگرنه موجودی از انبار کسر نمی‌شود.'.format(order.reference)
            )

        return

    if order.consume:
        raise ValidationError(
            'حوالهٔ {} تیک «مصرف موجودی» دارد و نمی‌تواند نقش «{}» داشته باشد؛ '
            'برای مصرف، نقش «مصرف/نصب» را انتخاب کنید.'.format(
                order.reference, dict(CaseOrderRole.choices)[role]
            )
        )


def validate_order_location(order, role, case) -> None:
    """Ensure the order physically touches the case's stock location.

    Role labels alone are not enough: without this check any warehouse
    transfer could be counted as a project out/consume/return movement. The
    project location is the anchor that ties the ledger to real stock.
    """
    models = models_module()

    if not case.location_id:
        raise ValidationError(
            'محل انبار پروژه تعیین نشده است؛ ابتدا در تنظیمات پرونده محل را '
            'انتخاب کنید.'
        )

    if role == models.CaseOrderRole.OUT.value:
        actual_id = order.destination_id
        label = 'مقصد'
    else:
        actual_id = order.take_from_id
        label = 'مبدأ'

    if actual_id != case.location_id:
        expected = case.location.name if case.location_id else '—'
        actual = '—'

        if actual_id:
            actual = order.destination.name if role == models.CaseOrderRole.OUT.value else order.take_from.name

        raise ValidationError(
            '{} حوالهٔ {} با محل پروژه («{}») یکسان نیست ({} فعلی: «{}»). '
            'برای نقش «{}» باید {} همان محل پروژه باشد.'.format(
                label,
                order.reference,
                expected,
                label,
                actual,
                dict(models.CaseOrderRole.choices)[role],
                label,
            )
        )


def sync_case_lines(case) -> int:
    """(Re)build the per-part balance lines from every attached order.

    The math is done in a single pass over the attached orders: each order's
    lines are fetched once and the transferred quantity is folded into the
    running sum for its role. Only lines whose value actually changed are
    written back - in production this is a steady-state update on every
    transfer-order event, so avoiding no-op ``UPDATE`` statements matters.
    """
    models = models_module()
    ProjectCaseLine = models.ProjectCaseLine
    CaseOrderRole = models.CaseOrderRole

    out_totals: dict = {}
    consume_totals: dict = {}
    return_totals: dict = {}
    parts = set()

    for link in case.order_links.select_related('order'):
        for line in link.order.lines.all():
            if line.part_id is None:
                continue

            parts.add(line.part_id)
            moved = Decimal(line.transferred or 0)

            if link.role == CaseOrderRole.OUT.value:
                totals = out_totals
            elif link.role == CaseOrderRole.CONSUME.value:
                totals = consume_totals
            else:
                totals = return_totals

            totals[line.part_id] = totals.get(line.part_id, Decimal(0)) + moved

    created = 0

    for part_id in parts:
        _obj, was_created = ProjectCaseLine.objects.get_or_create(
            case=case, part_id=part_id
        )

        if was_created:
            created += 1

    zero = Decimal(0)

    for line in case.lines.all():
        outgoing = out_totals.get(line.part_id, zero)
        consumed = consume_totals.get(line.part_id, zero)
        returned = return_totals.get(line.part_id, zero)

        if (
            line.outgoing != outgoing
            or line.consumed != consumed
            or line.returned != returned
        ):
            line.outgoing = outgoing
            line.consumed = consumed
            line.returned = returned
            line.save()

    # Drop lines whose part no longer appears in any attached order (only when
    # the case is still editable - a closed case is an audit record).
    if case.is_open:
        case.lines.exclude(part_id__in=parts).delete()

    return created


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _serialize_case_lines(case) -> list:
    """Serialize the live, per-part balance of a case (cache independent)."""
    from part.models import Part  # noqa: PLC0415

    totals = case.role_totals_by_part
    balance = case.balance_by_part
    stock = case.stock_by_part
    mismatches = case.stock_mismatches
    part_ids = set(balance) | set(stock)

    for role_totals in totals.values():
        part_ids.update(role_totals.keys())

    parts = Part.objects.in_bulk(list(part_ids))
    zero = Decimal(0)
    rows = []

    for part_id in sorted(part_ids):
        part = parts.get(part_id)
        # A missing stock record at the project site means zero on hand.
        # Reporting null here made the UI show a mismatch with no actual figure.
        actual = stock.get(part_id, zero) if case.location_id else None
        mismatch = part_id in mismatches

        rows.append({
            'pk': part_id,
            'part': part_id,
            'part_name': part.full_name if part is not None else str(part_id),
            'unit': (part.units or '') if part is not None else '',
            'outgoing': float(totals['out'].get(part_id, zero)),
            'consumed': float(totals['consume'].get(part_id, zero)),
            'returned': float(totals['return'].get(part_id, zero)),
            'balance': float(balance.get(part_id, zero)),
            'stock_actual': float(actual) if actual is not None else None,
            'mismatch': mismatch,
        })

    return rows


def _contractor_name(contractor) -> str:
    """Return the executor name, with an explicit fallback for old links."""
    if contractor is None:
        return 'بدون مجری'

    return contractor.display_name or 'بدون مجری'


def _contractor_company_name(contractor) -> str:
    """Return the executor company name, if one is assigned."""
    if contractor is None or not contractor.company_id:
        return ''

    return contractor.company.name


def order_party(order):
    """Return the contractor/recipient record typed on an order, if any.

    The reverse one-to-one raises ``RelatedObjectDoesNotExist`` (an
    ``AttributeError`` subclass) when no names were recorded yet, so ``getattr``
    with a default is the safe read.
    """
    if order is None:
        return None

    return getattr(order, 'project_party', None)


def _party_contractor_name(order) -> str:
    """Return the contractor name typed on the order, or an empty string."""
    party = order_party(order)

    return party.contractor_name.strip() if party is not None else ''


def _party_recipient_name(order) -> str:
    """Return the recipient name typed on the order, or an empty string."""
    party = order_party(order)

    return party.recipient_name.strip() if party is not None else ''


def _order_contractor_label(order, link=None) -> str:
    """Return the contractor of an order.

    Priority: the name typed on the order, then the contractor whose workshop
    the order physically points at (destination for an outgoing order, origin
    for consume/return), and finally the executor assigned inside the case.
    """
    name = _party_contractor_name(order)

    if name:
        return name

    site_name = _order_site_contractor_name(
        order, link.role if link is not None else None
    )

    if site_name:
        return site_name

    contractor = link.contractor if link is not None and link.contractor_id else None

    return _contractor_name(contractor)


def _set_order_party(order, user=None, contractor_name=None, recipient_name=None):
    """Write (or create) the contractor/recipient names of one order.

    Only the names that are given are touched, so the caller can fill the
    contractor name from a case executor without wiping the recipient and vice
    versa. Returns the party record, or None when there was nothing to write.
    """
    models = models_module()

    updates = {}

    if contractor_name is not None:
        updates['contractor_name'] = str(contractor_name).strip()

    if recipient_name is not None:
        updates['recipient_name'] = str(recipient_name).strip()

    if not updates:
        return order_party(order)

    for field, value in updates.items():
        if len(value) > models.ProjectOrderParty._meta.get_field(field).max_length:
            raise ValidationError(
                {
                    field: 'حداکثر {} نویسه مجاز است.'.format(
                        models.ProjectOrderParty._meta.get_field(field).max_length
                    )
                }
            )

    party, _created = models.ProjectOrderParty.objects.get_or_create(order=order)

    for field, value in updates.items():
        setattr(party, field, value)

    if user is not None and getattr(user, 'is_authenticated', False):
        party.updated_by = user

    party.save()

    return party


def _counterpart_location(order, role=None):
    """Return the location that names the order's counterpart contractor.

    An outgoing order hands goods to the *destination*; a consume or return
    order takes them back from the *origin* - that is the side that belongs to
    the contractor workshop.
    """
    models = models_module()

    if role is None:
        role = (
            models.CaseOrderRole.CONSUME.value
            if order.consume
            else models.CaseOrderRole.OUT.value
        )

    location = (
        order.destination
        if role == models.CaseOrderRole.OUT.value
        else order.take_from
    )

    return location


def _contractor_site_for_order(order, role=None):
    """Return the contractor workshop the order physically points at."""
    if order is None:
        return None

    location = _counterpart_location(order, role)

    if location is None:
        return None

    return models_module().contractor_site_for_location(location)


def _order_site_contractor_name(order, role=None) -> str:
    """Return the contractor company name resolved from the order location."""
    site = _contractor_site_for_order(order, role)

    if site is None or not site.company_id:
        return ''

    return site.company.name


def _order_contractor_names(order, role=None) -> dict:
    """Return every contractor name an order carries, for reports and UI."""
    site = _contractor_site_for_order(order, role)

    return {
        'site_company': site.company.name if site is not None and site.company_id else '',
        'site_company_id': site.company_id if site is not None else None,
        'site_name': site.display_name if site is not None else '',
        'site_location': site.location.name if site is not None else '',
    }


def _serialize_contractor_site(site) -> dict:
    """Serialize one contractor workshop binding."""
    return {
        'pk': site.pk,
        'company': site.company_id,
        'company_name': site.company.name if site.company_id else '',
        'location': site.location_id,
        'location_name': site.location.name if site.location_id else '',
        'location_path': site.location.pathstring if site.location_id else '',
        'name': site.name,
        'display_name': site.display_name,
        'active': site.active,
        'notes': site.notes,
    }


def _case_recipient_names(case) -> list:
    """Return the distinct recipient names typed on the orders of a case."""
    names = []

    for link in case.order_links.all():
        name = _party_recipient_name(link.order)

        if name and name not in names:
            names.append(name)

    return names


def _contractor_side(role: str) -> str:
    """Describe the executor's side of the goods movement."""
    if role == 'return':
        return 'تحویل‌دهنده'

    if role == 'consume':
        return 'تحویل‌گیرنده (مصرف‌کننده)'

    return 'تحویل‌گیرنده'


def _contractor_part_label(contractor_row: dict, part_row: dict) -> str:
    """Label one part row with the executor and their movement side."""
    sides = []

    if part_row.get('outgoing'):
        sides.append('تحویل‌گیرنده')

    if part_row.get('consumed'):
        sides.append('تحویل‌گیرنده (مصرف‌کننده)')

    if part_row.get('returned'):
        sides.append('تحویل‌دهنده')

    if not sides and (part_row.get('transfer_in') or part_row.get('transfer_out')):
        sides.append('طرف انتقال')

    name = contractor_row.get('display_name') or 'بدون مجری'

    return f'{name} ({" / ".join(sides)})' if sides else name


def _report_contractor_link(report):
    """Return the case-order link (and executor) for an inspector report."""
    if not report.order_id:
        return None

    for link in report.order.project_case_links.all():
        if link.case_id == report.case_id:
            return link

    return None


def _serialize_link(link) -> dict:
    """Serialize one order-to-case link."""
    contractor = link.contractor if link.contractor_id else None
    side = _contractor_side(link.role)
    order = link.order if link.order_id else None

    return {
        'pk': link.pk,
        'order': link.order_id,
        'reference': link.order.reference if link.order_id else '',
        'role': link.role,
        'role_label': str(link.get_role_display()),
        'contractor': link.contractor_id,
        'contractor_name': _contractor_name(contractor),
        'contractor_side': side,
        'contractor_company': link.contractor.company_id
        if link.contractor_id
        else None,
        'contractor_company_name': _contractor_company_name(contractor),
        # Names typed on the order form itself (see ProjectOrderParty): the
        # contractor written by the clerk and the person receiving the goods.
        'order_contractor_name': _party_contractor_name(order),
        'recipient_name': _party_recipient_name(order),
        **_order_contractor_names(order, link.role),
        'status': link.order.status if link.order_id else None,
        'status_label': str(link.order.get_status_display()) if link.order_id else '',
        'consume': link.order.consume if link.order_id else False,
        'quantity': float(
            sum(
                (Decimal(item.transferred or 0) for item in link.order.lines.all()),
                Decimal(0),
            )
        )
        if link.order_id
        else 0.0,
    }


def _serialize_report(report) -> dict:
    """Serialize an inspector report, including the executor it covers."""
    link = _report_contractor_link(report)
    contractor = link.contractor if link is not None else None

    return {
        'pk': report.pk,
        'report_number': report.report_number,
        'report_date': report.report_date.isoformat() if report.report_date else None,
        'inspector': report.inspector_id,
        'inspector_name': report.reporter_name,
        'result': report.result,
        'result_label': str(report.get_result_display()),
        'verified_quantity': float(report.verified_quantity),
        'rejected_quantity': float(report.rejected_quantity),
        'order': report.order_id,
        'order_reference': report.order.reference if report.order_id else '',
        'contractor': contractor.pk if contractor is not None else None,
        'contractor_name': _contractor_name(contractor),
        'contractor_company_name': _contractor_company_name(contractor),
        'order_contractor_name': _party_contractor_name(report.order)
        if report.order_id
        else '',
        'recipient_name': _party_recipient_name(report.order)
        if report.order_id
        else '',
        'contractor_side': (
            _contractor_side(link.role)
            if link is not None and contractor is not None
            else ''
        ),
        'comment': report.comment,
    }


def _serialize_approval(approval) -> dict:
    """Serialize an inspector balance approval."""
    return {
        'pk': approval.pk,
        'approved_by': approval.approved_by_id,
        'approved_by_name': approval.approved_by.get_full_name()
        or approval.approved_by.username
        if approval.approved_by_id
        else '',
        'approved_at': approval.approved_at.isoformat()
        if approval.approved_at
        else None,
        'balance_at_approval': float(approval.balance_at_approval),
        'lines_snapshot': getattr(approval, 'lines_snapshot', {}) or {},
        'accepted_mismatch': getattr(approval, 'accepted_mismatch', False),
        'note': approval.note,
    }


def _bucket_totals(bucket: dict, key: str) -> float:
    """Return a ledger total as a JSON-safe float."""
    return float(Decimal(bucket.get('total_' + key, 0) or 0))


def _serialize_contractor_part(part_id, entry: dict, part) -> dict:
    """Serialize one part row of a contractor sub-ledger."""
    return {
        'part': part_id,
        'part_name': part.full_name if part is not None else str(part_id),
        'unit': (part.units or '') if part is not None else '',
        'planned': float(entry.get('planned', 0)),
        'outgoing': float(entry.get('out', 0)),
        'consumed': float(entry.get('consume', 0)),
        'returned': float(entry.get('return', 0)),
        'transfer_in': float(entry.get('transfer_in', 0)),
        'transfer_out': float(entry.get('transfer_out', 0)),
        'delivered': float(entry.get('delivered', 0)),
        'total_returned': float(entry.get('returned', 0)),
        'balance': float(entry.get('balance', 0)),
        'remaining_plan': float(entry.get('remaining_plan', 0)),
    }


def _serialize_contractor(contractor, bucket: dict, parts: dict, order_count=0) -> dict:
    """Serialize a contractor assignment with its live sub-ledger totals."""
    if contractor is None:
        return {
            'pk': None,
            'case': None,
            'company': None,
            'company_name': '',
            'name': 'بدون مجری',
            'display_name': 'بدون مجری (حواله‌های قدیمی)',
            'contact_name': '',
            'phone': '',
            'notes': 'این حواله‌ها به هیچ مجری نسبت داده نشده‌اند.',
            'is_primary': False,
            'active': False,
            'order_count': order_count,
            'part_count': len(bucket.get('parts', {})),
            'outgoing': _bucket_totals(bucket, 'out'),
            'consumed': _bucket_totals(bucket, 'consume'),
            'returned': _bucket_totals(bucket, 'return'),
            'transfer_in': _bucket_totals(bucket, 'transfer_in'),
            'transfer_out': _bucket_totals(bucket, 'transfer_out'),
            'delivered': _bucket_totals(bucket, 'delivered'),
            'total_returned': _bucket_totals(bucket, 'returned'),
            'balance': _bucket_totals(bucket, 'balance'),
            'planned': _bucket_totals(bucket, 'planned'),
            'remaining_plan': _bucket_totals(bucket, 'remaining_plan'),
            'parts': [
                _serialize_contractor_part(part_id, entry, parts.get(part_id))
                for part_id, entry in sorted(bucket.get('parts', {}).items())
            ],
        }

    return {
        'pk': contractor.pk,
        'case': contractor.case_id,
        'company': contractor.company_id,
        'company_name': contractor.company.name if contractor.company_id else '',
        'name': contractor.name,
        'display_name': contractor.display_name,
        'contact_name': contractor.contact_name,
        'phone': contractor.phone,
        'notes': contractor.notes,
        'is_primary': contractor.is_primary,
        'active': contractor.active,
        'order_count': order_count,
        'part_count': len(bucket.get('parts', {})),
        'outgoing': _bucket_totals(bucket, 'out'),
        'consumed': _bucket_totals(bucket, 'consume'),
        'returned': _bucket_totals(bucket, 'return'),
        'transfer_in': _bucket_totals(bucket, 'transfer_in'),
        'transfer_out': _bucket_totals(bucket, 'transfer_out'),
        'delivered': _bucket_totals(bucket, 'delivered'),
        'total_returned': _bucket_totals(bucket, 'returned'),
        'balance': _bucket_totals(bucket, 'balance'),
        'planned': _bucket_totals(bucket, 'planned'),
        'remaining_plan': _bucket_totals(bucket, 'remaining_plan'),
        'parts': [
            _serialize_contractor_part(part_id, entry, parts.get(part_id))
            for part_id, entry in sorted(bucket.get('parts', {}).items())
        ],
    }


def _contractor_rows(case) -> dict:
    """Return contractor rows, the project-wide plan row and company totals."""
    from collections import Counter  # noqa: PLC0415

    from part.models import Part  # noqa: PLC0415

    ledger = case.contractor_ledger()
    part_ids = set()

    for bucket in ledger.values():
        part_ids.update(bucket.get('parts', {}).keys())

    parts = Part.objects.in_bulk(list(part_ids))
    counts = Counter(
        case.order_links.values_list('contractor_id', flat=True)
    )
    rows = []

    for contractor in case.contractors.select_related('company'):
        rows.append(
            _serialize_contractor(
                contractor,
                ledger.get(contractor.pk, {}),
                parts,
                counts.get(contractor.pk, 0),
            )
        )

    if None in ledger:
        rows.append(_serialize_contractor(None, ledger[None], parts, counts.get(None, 0)))

    project_plan = None

    if 0 in ledger:
        project_plan = _serialize_contractor(None, ledger[0], parts, 0)
        project_plan.update({
            'name': 'برنامهٔ کل پروژه',
            'display_name': 'برنامهٔ کل پروژه (بدون مجری مشخص)',
            'notes': 'این اقلام در سطح کل پروژه برنامه‌ریزی شده‌اند.',
        })

    companies: dict = {}

    for row in rows:
        company_id = row['company']

        if not company_id:
            continue

        summary = companies.setdefault(
            company_id,
            {
                'company': company_id,
                'company_name': row['company_name'],
                'contractor_count': 0,
                'contractors': [],
                'outgoing': 0.0,
                'consumed': 0.0,
                'returned': 0.0,
                'transfer_in': 0.0,
                'transfer_out': 0.0,
                'delivered': 0.0,
                'total_returned': 0.0,
                'balance': 0.0,
                'planned': 0.0,
                'remaining_plan': 0.0,
            },
        )
        summary['contractor_count'] += 1
        summary['contractors'].append(row['pk'])

        for key in (
            'outgoing',
            'consumed',
            'returned',
            'transfer_in',
            'transfer_out',
            'delivered',
            'total_returned',
            'balance',
            'planned',
            'remaining_plan',
        ):
            summary[key] += row[key]

    return {
        'contractors': rows,
        'companies': sorted(
            companies.values(), key=lambda item: item['company_name']
        ),
        'project_plan': project_plan,
    }


def _serialize_requirement(requirement) -> dict:
    """Serialize a planned material row."""
    return {
        'pk': requirement.pk,
        'case': requirement.case_id,
        'contractor': requirement.contractor_id,
        'contractor_name': requirement.contractor.display_name
        if requirement.contractor_id
        else '',
        'part': requirement.part_id,
        'part_name': requirement.part.full_name,
        'unit': requirement.part.units or '',
        'planned_quantity': float(requirement.planned_quantity),
        'note': requirement.note,
        'created_at': requirement.created_at.isoformat()
        if requirement.created_at
        else None,
    }


def _serialize_transfer(transfer) -> dict:
    """Serialize an inter-contractor transfer ledger row."""
    return {
        'pk': transfer.pk,
        'case': transfer.case_id,
        'from_contractor': transfer.from_contractor_id,
        'from_name': transfer.from_contractor.display_name,
        'from_company': transfer.from_contractor.company.name,
        'to_contractor': transfer.to_contractor_id,
        'to_name': transfer.to_contractor.display_name,
        'to_company': transfer.to_contractor.company.name,
        'part': transfer.part_id,
        'part_name': transfer.part.full_name,
        'unit': transfer.part.units or '',
        'quantity': float(transfer.quantity),
        'transfer_date': transfer.transfer_date.isoformat()
        if transfer.transfer_date
        else None,
        'reference': transfer.reference,
        'note': transfer.note,
        'created_by': transfer.created_by_id,
        'created_by_name': (
            transfer.created_by.get_full_name() or transfer.created_by.username
            if transfer.created_by_id
            else ''
        ),
        'created_at': transfer.created_at.isoformat()
        if transfer.created_at
        else None,
    }


def _serialize_case(case, detail: bool = False) -> dict:
    """Serialize a project case."""
    status = case.derived_status
    contractors = list(case.contractors.all())

    data = {
        'pk': case.pk,
        'reference': case.reference,
        'title': case.display_title,
        'status': status,
        'status_label': _status_label(status),
        'is_open': case.is_open,
        'project_code': case.project_code_id,
        'project_code_label': case.project_code.code if case.project_code_id else '',
        'project_description': case.project_code.description
        if case.project_code_id
        else '',
        'location': case.location_id,
        'location_name': case.location.name if case.location_id else '',
        'location_path': case.location.pathstring if case.location_id else '',
        'mixed_units': case.mixed_units,
        'stock_mismatches': {
            str(part_id): {'ledger': float(values[0]), 'stock': float(values[1])}
            for part_id, values in case.stock_mismatches.items()
        },
        'inspector': case.inspector_id,
        'inspector_name': (
            (case.inspector.get_full_name() or case.inspector.username)
            if case.inspector_id
            else ''
        ),
        'responsible': case.responsible_id,
        'responsible_name': (
            (case.responsible.get_full_name() or case.responsible.username)
            if case.responsible_id
            else ''
        ),
        'opened_date': case.opened_date.isoformat() if case.opened_date else None,
        'closed_date': case.closed_date.isoformat() if case.closed_date else None,
        'notes': case.notes,
        'outgoing': float(case.outgoing_quantity),
        'consumed': float(case.consumed_quantity),
        'returned': float(case.returned_quantity),
        'balance': float(case.balance),
        'is_balanced': case.is_balanced,
        'is_approval_valid': case.is_approval_valid,
        'is_final_approval_valid': case.is_final_approval_valid,
        'final_approval': (
            _serialize_approval(case.latest_final_approval)
            if case.latest_final_approval is not None
            else None
        ),
        'can_close': case.can_close,
        'blockers': case.blockers,
        'order_count': case.order_links.count(),
        'report_count': case.reports.count(),
        'contractor_count': len(contractors),
        'has_contractors': bool(contractors),
        'contractor_names': [item.display_name for item in contractors],
        'contractor_options': [
            {'pk': item.pk, 'name': item.display_name, 'company': item.company_id}
            for item in contractors
            if item.active
        ],
        'primary_contractor_name': next(
            (item.display_name for item in contractors if item.is_primary),
            contractors[0].display_name if contractors else '',
        ),
        'approval': (
            _serialize_approval(case.latest_approval)
            if case.latest_approval is not None
            else None
        ),
        'reopen_count': case.reopen_count,
        'last_reopened_at': case.last_reopened_at.isoformat()
        if case.last_reopened_at
        else None,
        'last_reopen_reason': case.last_reopen_reason,
    }

    if detail:
        data['lines'] = _serialize_case_lines(case)
        data['links'] = [
            _serialize_link(link)
            for link in case.order_links.select_related(
                'order__project_party', 'order', 'contractor__company'
            ).order_by('pk')
        ]
        data['reports'] = [
            _serialize_report(item)
            for item in case.reports.select_related(
                'order__project_party'
            ).prefetch_related('order__project_case_links__contractor__company')
        ]
        data['approvals'] = [
            _serialize_approval(item) for item in case.approvals.select_related(
                'approved_by'
            )
        ]

        contractor_data = _contractor_rows(case)
        data['contractors'] = contractor_data['contractors']
        data['contractor_companies'] = contractor_data['companies']
        data['project_plan'] = contractor_data['project_plan']

        contractors_by_part: dict = {}
        for contractor_row in contractor_data['contractors']:
            for part_row in contractor_row['parts']:
                names = contractors_by_part.setdefault(part_row['part'], [])
                label = _contractor_part_label(contractor_row, part_row)
                if label not in names:
                    names.append(label)

        for row in data['lines']:
            row['contractor_names'] = contractors_by_part.get(row['pk'], [])

        data['requirements'] = [
            _serialize_requirement(item)
            for item in case.requirements.select_related(
                'part', 'contractor__company'
            ).order_by('part__name', 'pk')
        ]
        data['transfers'] = [
            _serialize_transfer(item)
            for item in case.contractor_transfers.select_related(
                'part', 'from_contractor__company', 'to_contractor__company',
                'created_by'
            ).order_by('-pk')
        ]

    return data


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------


@login_required
@require_http_methods(['GET'])
def api_lookup(request):
    """Provide lookup lists for the create form."""
    from common.models import ProjectCode  # noqa: PLC0415
    from company.models import Company  # noqa: PLC0415
    from django.contrib.auth.models import User  # noqa: PLC0415
    from order.models import TransferOrder  # noqa: PLC0415
    from part.models import Part  # noqa: PLC0415
    from stock.models import StockLocation  # noqa: PLC0415

    models = models_module()

    inspectors = (
        User.objects.filter(groups__name=models.INSPECTOR_GROUP, is_active=True)
        .distinct()
        .order_by('username')
    )

    # Every open transfer order can be attached; the role is chosen per order.
    # Users recognise the reference (TO-0007), not the internal pk.
    orders = (
        TransferOrder.objects.filter(
            status__in=[10, 20, 25, 30],  # pending / issued / on hold / complete
        )
        .select_related('destination', 'take_from', 'project_party')
        .order_by('-pk')[:200]
    )

    return JsonResponse({
        'success': True,
        'projects': [
            {
                'pk': project.pk,
                'code': project.code,
                'description': project.description,
            }
            for project in ProjectCode.objects.all().order_by('code')
        ],
        'inspectors': [
            {
                'pk': user.pk,
                'name': user.get_full_name() or user.username,
                'username': user.username,
            }
            for user in inspectors
        ],
        'users': [
            {
                'pk': user.pk,
                'name': user.get_full_name() or user.username,
                'username': user.username,
            }
            for user in User.objects.filter(is_active=True).order_by('username')[:300]
        ],
        'orders': [
            {
                'pk': order.pk,
                'reference': order.reference,
                'consume': order.consume,
                'status': order.status,
                'destination': order.destination.name if order.destination_id else '',
                'take_from': order.take_from.name if order.take_from_id else '',
                'contractor_name': _party_contractor_name(order),
                'recipient_name': _party_recipient_name(order),
            }
            for order in orders
        ],
        'locations': [
            {
                'pk': location.pk,
                'name': location.name,
                'path': location.pathstring,
                'structural': location.structural,
            }
            for location in StockLocation.objects.order_by('pathstring')[:2000]
        ],
        'contractor_sites': [
            _serialize_contractor_site(site)
            for site in models.ContractorSite.objects.select_related(
                'company', 'location'
            ).order_by('company__name', 'pk')
        ],
        'companies': [
            {
                'pk': company.pk,
                'name': company.name,
                'is_supplier': company.is_supplier,
                'is_manufacturer': company.is_manufacturer,
                'is_customer': company.is_customer,
            }
            for company in Company.objects.filter(active=True).order_by('name')[:1000]
        ],
        'parts': [
            {
                'pk': part.pk,
                'name': part.full_name,
                'units': part.units or '',
            }
            for part in Part.objects.filter(active=True).order_by('name')[:3000]
        ],
        'roles': [
            {'value': value, 'label': str(label)}
            for value, label in models.CaseOrderRole.choices
        ],
        'can_edit': _can_edit(request.user),
        'can_close_case': _can_close(request.user),
        'can_reopen': _can_reopen(request.user),
        'is_inspector': models.is_inspector(request.user),
        'is_superuser': request.user.is_superuser,
        'inspector_group': models.INSPECTOR_GROUP,
        'editor_groups': list(models.PROJECT_EDITOR_GROUPS),
        'manager_group': models.PROJECT_MANAGER_GROUP,
    })


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------


@login_required
@require_http_methods(['GET', 'POST'])
def api_case_list(request):
    """List cases (GET) or create a new one (POST)."""
    models = models_module()
    ProjectCase = models.ProjectCase

    if request.method == 'GET':
        cases = ProjectCase.objects.select_related(
            'project_code', 'inspector', 'responsible', 'location'
        ).prefetch_related(
            'order_links__order__lines', 'approvals', 'reports', 'contractors__company'
        )

        search = request.GET.get('search')

        if search:
            from django.db.models import Q  # noqa: PLC0415

            cases = cases.filter(
                Q(title__icontains=search)
                | Q(project_code__code__icontains=search)
                | Q(project_code__description__icontains=search)
                | Q(contractors__name__icontains=search)
                | Q(contractors__company__name__icontains=search)
            )

        contractor_filter = request.GET.get('contractor')

        if contractor_filter:
            try:
                contractor_filter = int(contractor_filter)
            except (TypeError, ValueError):
                return _error('شناسهٔ مجری معتبر نیست.')

            cases = cases.filter(contractors__pk=contractor_filter)

        company_filter = request.GET.get('company')

        if company_filter:
            try:
                company_filter = int(company_filter)
            except (TypeError, ValueError):
                return _error('شناسهٔ مجری معتبر نیست.')

            cases = cases.filter(contractors__company_id=company_filter)

        # The status shown to the user is derived from the orders, so filtering
        # has to happen after serialization.
        data = [_serialize_case(case) for case in cases.distinct()]

        status = request.GET.get('status')

        if status:
            data = [item for item in data if item['status'] == status]

        return JsonResponse({
            'success': True,
            'cases': data,
            'can_edit': _can_edit(request.user),
            'can_reopen': _can_reopen(request.user),
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    try:
        project_code_id = _parse_pk(payload.get('project_code'))
        location_id = _parse_pk(payload.get('location'))
        inspector_id = _parse_pk(payload.get('inspector'))
        responsible_id = _parse_pk(payload.get('responsible'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if not project_code_id:
        return _error('انتخاب پروژه الزامی است.')

    # The project must exist in the system (ProjectCode is the source of truth).
    from common.models import ProjectCode  # noqa: PLC0415

    if not ProjectCode.objects.filter(pk=project_code_id).exists():
        return _error('پروژه یافت نشد.')

    if not location_id:
        return _error(
            'انتخاب محل انبار پروژه الزامی است؛ بدون آن مبدأ/مقصد حواله‌ها '
            'قابل تطبیق نیست.'
        )

    from stock.models import StockLocation  # noqa: PLC0415

    if not StockLocation.objects.filter(pk=location_id).exists():
        return _error('محل انبار انتخاب‌شده یافت نشد.')

    if not inspector_id:
        return _error('انتخاب بازرس پروژه الزامی است.')

    from django.contrib.auth.models import User  # noqa: PLC0415

    inspector = User.objects.filter(pk=inspector_id, is_active=True).first()

    if inspector is None:
        return _error('بازرس پروژه فعال نیست.')

    if not models.is_inspector(inspector):
        return _error(
            'کاربر انتخاب‌شده عضو گروه «{}» نیست و نمی‌تواند پرونده را تأیید '
            'کند.'.format(models.INSPECTOR_GROUP)
        )

    if responsible_id and not User.objects.filter(
        pk=responsible_id, is_active=True
    ).exists():
        return _error('کاربر مسئول پیگیری فعال نیست.')

    if ProjectCase.objects.filter(project_code_id=project_code_id).exists():
        existing = ProjectCase.objects.filter(project_code_id=project_code_id).first()
        return _error(
            'برای این پروژه قبلاً پروندهٔ {} ساخته شده است. هر پروژه یک پروندهٔ '
            'تراز دارد.'.format(existing.reference)
        )

    try:
        case = ProjectCase(
            project_code_id=project_code_id,
            location_id=location_id,
            title=(payload.get('title') or '').strip(),
            inspector_id=inspector_id,
            responsible_id=responsible_id,
            notes=(payload.get('notes') or '').strip(),
        )

        case.full_clean()
        case.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['GET', 'PATCH', 'DELETE'])
def api_case_detail(request, pk: int):
    """Retrieve, update or delete a single case."""
    models = models_module()
    ProjectCase = models.ProjectCase

    case = ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'case': _serialize_case(case, detail=True),
        })

    if request.method == 'DELETE':
        if not _can_delete(request.user):
            return _error(
                'حذف پرونده فقط برای مدیر انبار مجاز است.',
                403,
            )
    elif not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if request.method == 'DELETE':
        if case.status == models.ProjectCaseStatus.CLOSED.value:
            return _error(
                'پروندهٔ بسته‌شده حذف نمی‌شود؛ برای اصلاح، ابتدا آن را بازگشایی کنید.'
            )

        from order.status_codes import TransferOrderStatus  # noqa: PLC0415

        if any(
            link.order.status == TransferOrderStatus.COMPLETE.value
            for link in case.order_links.select_related('order')
        ):
            return _error(
                'پرونده دارای حوالهٔ تکمیل‌شده است و حذف نمی‌شود؛ با حذف پرونده، '
                'سابقهٔ جابه‌جایی کالا از بین می‌رود. ابتدا حواله‌های برگشت/مصرف '
                'را ثبت کنید.'
            )

        if case.reports.exists() or case.approvals.exists() or case.final_approvals.exists():
            return _error(
                'پرونده دارای گزارش بازرس یا تأیید امضا شده است و حذف نمی‌شود؛ '
                'این سوابق بخشی از ردّ حسابرسی هستند. برای اصلاح، پرونده را '
                'بازگشایی کنید.'
            )

        case.delete()
        return JsonResponse({'success': True})

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    # ``status`` is deliberately NOT editable here: it is derived from the
    # orders and approvals. Letting a client set it would bypass the lock.
    for field in ('title', 'notes'):
        if field in payload:
            setattr(case, field, (payload[field] or '').strip())

    from django.contrib.auth.models import User  # noqa: PLC0415

    try:
        parsed = {
            field: _parse_pk(payload[field])
            for field in ('inspector', 'responsible', 'project_code', 'location')
            if field in payload
        }
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if 'inspector' in payload:
        inspector_id = parsed['inspector']

        if not inspector_id:
            return _error('انتخاب بازرس پروژه الزامی است.')

        inspector = User.objects.filter(
            pk=inspector_id, is_active=True
        ).first()

        if inspector is None:
            return _error('بازرس پروژه فعال نیست.')

        if not models.is_inspector(inspector):
            return _error(
                'کاربر انتخاب‌شده عضو گروه «{}» نیست و نمی‌تواند پرونده را تأیید '
                'کند.'.format(models.INSPECTOR_GROUP)
            )

    if 'responsible' in payload and parsed['responsible']:
        if not User.objects.filter(pk=parsed['responsible'], is_active=True).exists():
            return _error('کاربر فعال نیست.')

    for field in ('inspector', 'responsible'):
        if field in payload:
            setattr(case, f'{field}_id', parsed[field])

    from common.models import ProjectCode  # noqa: PLC0415

    if 'project_code' in payload:
        project_id = parsed['project_code']

        if not project_id:
            return _error('انتخاب پروژه الزامی است.')

        if not ProjectCode.objects.filter(pk=project_id).exists():
            return _error('پروژه یافت نشد.')

        # A project code can back exactly one case (OneToOne). Exclude *this*
        # case - not this case's old project code - when looking for a clash.
        if models.ProjectCase.objects.filter(
            project_code_id=project_id
        ).exclude(pk=case.pk).exists():
            return _error('این پروژه قبلاً به پروندهٔ دیگری متصل است.')

        case.project_code_id = project_id

    if 'location' in payload:
        location_id = parsed['location']

        if not location_id:
            return _error('محل انبار پروژه الزامی است.')

        from stock.models import StockLocation  # noqa: PLC0415

        if not StockLocation.objects.filter(pk=location_id).exists():
            return _error('محل انبار انتخاب‌شده یافت نشد.')

        if case.order_links.exists() and case.location_id != location_id:
            return _error(
                'پس از اتصال حواله‌ها، محل پروژه قابل تغییر نیست؛ ابتدا '
                'حواله‌ها را جدا کنید.'
            )

        case.location_id = location_id

    try:
        case.full_clean()
        case.save()
        sync_case_lines(case)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)
    except IntegrityError as exc:
        return _error('این پروژه قبلاً به پروندهٔ دیگری متصل است.')

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def api_case_contractors(request, pk: int):
    """List or add the executors/contractors assigned to a project case."""
    models = models_module()
    case = models.ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if request.method == 'GET':
        data = _contractor_rows(case)
        return JsonResponse({
            'success': True,
            'contractors': data['contractors'],
            'companies': data['companies'],
            'project_plan': data['project_plan'],
            'can_edit': _can_edit(request.user),
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if not case.is_open:
        return _error('پروندهٔ بسته‌شده قابل تغییر نیست.')

    try:
        payload = _body(request)
        company_id = _parse_pk(payload.get('company'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if not company_id:
        return _error('انتخاب شرکت مجری الزامی است.')

    from company.models import Company  # noqa: PLC0415

    company = Company.objects.filter(pk=company_id, active=True).first()

    if company is None:
        return _error('مجری انتخاب‌شده فعال نیست یا یافت نشد.')

    name = str(payload.get('name') or '').strip()
    contact_name = str(payload.get('contact_name') or '').strip()
    phone = str(payload.get('phone') or '').strip()
    notes = str(payload.get('notes') or '').strip()
    active = bool(payload.get('active', True))
    is_primary = bool(payload.get('is_primary', False))

    if is_primary and not active:
        return _error('مجری غیرفعال نمی‌تواند مجری اصلی پرونده باشد.')

    if (
        active
        and 'is_primary' not in payload
        and not case.contractors.filter(is_primary=True, active=True).exists()
    ):
        is_primary = True

    if not name:
        name = company.name

    # Check the (case, company, name) uniqueness here: Django's generated
    # constraint message is unreadable ("... با این پرونده،مجری و مجری / تیم
    # وجود دارد"), and this is the message the clerk actually sees.
    if case.contractors.filter(company=company, name=name).exists():
        return _error(
            'مجری «{}» از این شرکت قبلاً در همین پرونده ثبت شده است.'.format(name)
        )

    try:
        with transaction.atomic():
            if is_primary:
                # full_clean() also validates the partial unique constraint;
                # demote the old primary first so the new row is valid.  The
                # whole block rolls back if any validation below fails.
                case.contractors.filter(is_primary=True).update(is_primary=False)

            contractor = models.ProjectContractor(
                case=case,
                company=company,
                name=name,
                contact_name=contact_name,
                phone=phone,
                notes=notes,
                active=active,
                is_primary=is_primary,
            )
            contractor.full_clean()
            contractor.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)
    except IntegrityError:
        return _error('این مجری قبلاً در همین پرونده ثبت شده است.')

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
        'contractor': _serialize_contractor(
            contractor,
            case.contractor_ledger().get(contractor.pk, {}),
            {},
            0,
        ),
    })


@login_required
@require_http_methods(['GET', 'PATCH', 'DELETE'])
def api_contractor_detail(request, pk: int):
    """Read, edit or remove one project contractor assignment."""
    models = models_module()
    contractor = (
        models.ProjectContractor.objects.select_related('case', 'company')
        .filter(pk=pk)
        .first()
    )

    if contractor is None:
        return _error('مجری یافت نشد.', 404)

    case = contractor.case

    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'contractor': _serialize_contractor(
                contractor,
                case.contractor_ledger().get(contractor.pk, {}),
                {},
                0,
            ),
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if not case.is_open:
        return _error('پروندهٔ بسته‌شده قابل تغییر نیست.')

    if request.method == 'DELETE':
        if contractor.order_links.exists():
            return _error(
                'این مجری حوالهٔ ثبت‌شده دارد؛ به‌جای حذف، آن را غیرفعال کنید.'
            )

        if contractor.requirements.exists():
            return _error(
                'برای این مجری برنامهٔ تحویل ثبت شده است؛ ابتدا اقلام برنامه را '
                'حذف یا منتقل کنید.'
            )

        if contractor.transfers_out.exists() or contractor.transfers_in.exists():
            return _error(
                'برای این مجری سابقهٔ انتقال بین مجریان وجود دارد و حذف آن '
                'حساب‌ها را مخدوش می‌کند؛ آن را غیرفعال کنید.'
            )

        if (
            case.contractors.count() == 1
            and case.order_links.filter(contractor__isnull=True).exists()
        ):
            return _error(
                'این تنها مجری پرونده است، ولی حواله‌های بدون مجری هم وجود دارد؛ '
                'حذف او پرونده را به حالت «بدون مجری» برمی‌گرداند و مسئولیت '
                'حواله‌ها را پنهان می‌کند. ابتدا مجری حواله‌ها را تعیین کنید.'
            )

        was_primary = contractor.is_primary
        contractor.delete()

        if was_primary:
            replacement = case.contractors.filter(active=True).order_by('pk').first()

            if replacement is not None:
                replacement.is_primary = True
                replacement.save(update_fields=['is_primary'])

        return JsonResponse({'success': True, 'case': _serialize_case(case, detail=True)})

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if 'company' in payload:
        try:
            company_id = _parse_pk(payload.get('company'))
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        from company.models import Company  # noqa: PLC0415

        company = Company.objects.filter(pk=company_id).first()

        if company is None:
            return _error('مجری انتخاب‌شده یافت نشد.')

        if not company.active and company_id != contractor.company_id:
            return _error('مجری انتخاب‌شده فعال نیست.')

        contractor.company = company

    for field in ('name', 'contact_name', 'phone', 'notes'):
        if field in payload:
            setattr(contractor, field, str(payload.get(field) or '').strip())

    if not contractor.name:
        contractor.name = contractor.company.name

    # Renaming must not collide with another crew of the same company; report it
    # in words instead of letting full_clean() emit Django's constraint text.
    clash = (
        case.contractors.filter(company=contractor.company, name=contractor.name)
        .exclude(pk=contractor.pk)
        .exists()
    )

    if clash:
        return _error(
            'مجری «{}» از این شرکت قبلاً در همین پرونده ثبت شده است.'.format(
                contractor.name
            )
        )

    was_primary = contractor.is_primary
    requested_active = bool(payload.get('active', contractor.active))
    requested_primary = bool(payload.get('is_primary', contractor.is_primary))

    if 'is_primary' in payload and requested_primary and not requested_active:
        return _error('مجری غیرفعال نمی‌تواند مجری اصلی پرونده باشد.')

    # Deactivating the current primary demotes it and promotes the oldest
    # remaining active contractor, so the case never keeps a disabled primary.
    promote_replacement = was_primary and not requested_active

    if promote_replacement:
        requested_primary = False

    contractor.active = requested_active
    contractor.is_primary = requested_primary

    try:
        with transaction.atomic():
            if contractor.is_primary:
                # full_clean() validates the partial unique constraint against
                # the rows already in the database; demote the old primary in
                # this transaction first, and roll back if validation fails.
                case.contractors.exclude(pk=contractor.pk).filter(
                    is_primary=True
                ).update(is_primary=False)

            contractor.full_clean()
            contractor.save()

            if promote_replacement:
                replacement = (
                    case.contractors.filter(active=True)
                    .exclude(pk=contractor.pk)
                    .order_by('pk')
                    .first()
                )

                if replacement is not None:
                    replacement.is_primary = True
                    replacement.save(update_fields=['is_primary'])
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)
    except IntegrityError:
        return _error('ترکیب این شرکت و نام مجری قبلاً ثبت شده است.')

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def api_case_requirements(request, pk: int):
    """List or add planned material rows for a project case."""
    models = models_module()
    case = models.ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'requirements': [
                _serialize_requirement(item)
                for item in case.requirements.select_related(
                    'part', 'contractor__company'
                ).order_by('part__name', 'pk')
            ],
            'can_edit': _can_edit(request.user),
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if not case.is_open:
        return _error('پروندهٔ بسته‌شده قابل تغییر نیست.')

    try:
        payload = _body(request)
        part_id = _parse_pk(payload.get('part'))
        contractor_id = _parse_pk(payload.get('contractor'))
        quantity = _decimal(payload.get('planned_quantity'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if not part_id:
        return _error('انتخاب قطعه الزامی است.')

    if quantity <= 0:
        return _error('مقدار برنامه‌ریزی‌شده باید بزرگ‌تر از صفر باشد.')

    from part.models import Part  # noqa: PLC0415

    part = Part.objects.filter(pk=part_id).first()

    if part is None:
        return _error('قطعه یافت نشد.')

    contractor = None

    if contractor_id:
        contractor = case.contractors.filter(pk=contractor_id).first()

        if contractor is None:
            return _error('مجری انتخاب‌شده به این پرونده تعلق ندارد.')

    duplicate = models.ProjectCaseRequirement.objects.filter(case=case, part=part)

    if contractor is None:
        duplicate = duplicate.filter(contractor__isnull=True)
    else:
        duplicate = duplicate.filter(contractor=contractor)

    if duplicate.exists():
        return _error('برای این قطعه و مجری قبلاً برنامهٔ تحویل ثبت شده است.')

    try:
        requirement = models.ProjectCaseRequirement(
            case=case,
            contractor=contractor,
            part=part,
            planned_quantity=quantity,
            note=str(payload.get('note') or '').strip(),
        )
        requirement.full_clean()
        requirement.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)
    except IntegrityError:
        return _error('برای این قطعه و مجری قبلاً برنامهٔ تحویل ثبت شده است.')

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['PATCH', 'DELETE'])
def api_requirement_detail(request, pk: int):
    """Edit or delete one planned material row."""
    models = models_module()
    requirement = (
        models.ProjectCaseRequirement.objects.select_related(
            'case', 'part', 'contractor'
        )
        .filter(pk=pk)
        .first()
    )

    if requirement is None:
        return _error('قلم برنامهٔ تحویل یافت نشد.', 404)

    case = requirement.case

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if not case.is_open:
        return _error('پروندهٔ بسته‌شده قابل تغییر نیست.')

    if request.method == 'DELETE':
        requirement.delete()
        return JsonResponse({'success': True, 'case': _serialize_case(case, detail=True)})

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if 'part' in payload:
        try:
            part_id = _parse_pk(payload.get('part'))
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        from part.models import Part  # noqa: PLC0415

        part = Part.objects.filter(pk=part_id).first()

        if part is None:
            return _error('قطعه یافت نشد.')

        requirement.part = part

    if 'contractor' in payload:
        try:
            contractor_id = _parse_pk(payload.get('contractor'))
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        if contractor_id:
            contractor = case.contractors.filter(pk=contractor_id).first()

            if contractor is None:
                return _error('مجری انتخاب‌شده به این پرونده تعلق ندارد.')

            requirement.contractor = contractor
        else:
            requirement.contractor = None

    if 'planned_quantity' in payload:
        try:
            quantity = _decimal(payload.get('planned_quantity'))
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        if quantity <= 0:
            return _error('مقدار برنامه‌ریزی‌شده باید بزرگ‌تر از صفر باشد.')

        requirement.planned_quantity = quantity

    if 'note' in payload:
        requirement.note = str(payload.get('note') or '').strip()

    duplicate = models.ProjectCaseRequirement.objects.filter(
        case=case, part=requirement.part
    ).exclude(pk=requirement.pk)

    if requirement.contractor_id:
        duplicate = duplicate.filter(contractor_id=requirement.contractor_id)
    else:
        duplicate = duplicate.filter(contractor__isnull=True)

    if duplicate.exists():
        return _error('برای این قطعه و مجری قبلاً برنامهٔ تحویل ثبت شده است.')

    try:
        requirement.full_clean()
        requirement.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)
    except IntegrityError:
        return _error('برای این قطعه و مجری قبلاً برنامهٔ تحویل ثبت شده است.')

    return JsonResponse({'success': True, 'case': _serialize_case(case, detail=True)})


@login_required
@require_http_methods(['GET', 'POST'])
def api_case_transfers(request, pk: int):
    """List or record a material transfer between two project executors."""
    models = models_module()
    case = models.ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'transfers': [
                _serialize_transfer(item)
                for item in case.contractor_transfers.select_related(
                    'part', 'from_contractor__company', 'to_contractor__company',
                    'created_by'
                ).order_by('-pk')
            ],
            'can_edit': _can_edit(request.user),
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if not case.is_open:
        return _error('پروندهٔ بسته‌شده قابل تغییر نیست.')

    try:
        payload = _body(request)
        from_id = _parse_pk(payload.get('from_contractor'))
        to_id = _parse_pk(payload.get('to_contractor'))
        part_id = _parse_pk(payload.get('part'))
        quantity = _decimal(payload.get('quantity'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if not from_id or not to_id:
        return _error('مجری مبدأ و مقصد الزامی است.')

    if from_id == to_id:
        return _error('مجری مبدأ و مقصد باید متفاوت باشند.')

    if not part_id:
        return _error('انتخاب قطعه الزامی است.')

    if quantity <= 0:
        return _error('مقدار انتقال باید بزرگ‌تر از صفر باشد.')

    from_contractor = case.contractors.filter(pk=from_id, active=True).first()
    to_contractor = case.contractors.filter(pk=to_id, active=True).first()

    if from_contractor is None or to_contractor is None:
        return _error('مجری مبدأ یا مقصد در این پرونده فعال نیست.')

    from part.models import Part  # noqa: PLC0415

    part = Part.objects.filter(pk=part_id).first()

    if part is None:
        return _error('قطعه یافت نشد.')

    raw_date = payload.get('transfer_date')

    if raw_date:
        try:
            transfer_date = date.fromisoformat(str(raw_date))
        except (TypeError, ValueError):
            return _error('تاریخ انتقال معتبر نیست (YYYY-MM-DD).')
    else:
        transfer_date = date.today()

    try:
        with transaction.atomic():
            locked = models.ProjectCase.objects.select_for_update().get(pk=case.pk)

            if not locked.is_open:
                return _error('پرونده بسته شده و قابل تغییر نیست.')

            if locked.is_approval_valid or locked.is_final_approval_valid:
                return _error(
                    'تراز این پرونده تأیید شده است؛ انتقال بین مجریان پس از '
                    'تأیید، سهم مجریان را بدون باطل‌شدن امضا تغییر می‌دهد. '
                    'ابتدا تأیید را باطل/تکرار کنید.'
                )

            ledger = locked.contractor_ledger()
            entry = (
                ledger.get(from_id, {})
                .get('parts', {})
                .get(part_id, {})
            )
            available = Decimal(entry.get('balance', 0) or 0)

            if quantity > available:
                return _error(
                    'موجودی قابل انتقال مجری «{}» از قطعهٔ «{}» فقط {} است؛ '
                    'نمی‌توان {} واحد منتقل کرد.'.format(
                        from_contractor.display_name,
                        part.full_name,
                        available,
                        quantity,
                    )
                )

            transfer = models.ProjectContractorTransfer(
                case=case,
                from_contractor=from_contractor,
                to_contractor=to_contractor,
                part=part,
                quantity=quantity,
                transfer_date=transfer_date,
                reference=str(payload.get('reference') or '').strip(),
                note=str(payload.get('note') or '').strip(),
                created_by=request.user,
            )
            transfer.full_clean()
            transfer.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
        'transfer': _serialize_transfer(transfer),
    })


@login_required
@require_http_methods(['POST'])
def api_case_sync(request, pk: int):
    """Rebuild the per-part lines from the attached orders."""
    models = models_module()

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    case = models.ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    sync_case_lines(case)

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


# ---------------------------------------------------------------------------
# Order links
# ---------------------------------------------------------------------------


@login_required
@require_http_methods(['GET', 'POST'])
def api_case_orders(request, pk: int):
    """List (GET) or attach (POST) transfer orders of a case."""
    models = models_module()

    case = models.ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'links': [
                _serialize_link(link)
                for link in case.order_links.select_related(
                    'order__project_party', 'order', 'contractor__company'
                ).order_by('pk')
            ],
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if not case.is_open:
        return _error('پرونده بسته شده و قابل تغییر نیست.')

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    from order.models import TransferOrder  # noqa: PLC0415

    order_id = payload.get('order')
    role = (payload.get('role') or '').strip()

    if not order_id:
        return _error('انتخاب حواله الزامی است.')

    valid_roles = dict(models.CaseOrderRole.choices)

    if role not in valid_roles:
        return _error('نقش حواله نامعتبر است.')

    try:
        order = TransferOrder.objects.filter(pk=order_id).first()
    except (TypeError, ValueError):
        return _error('انتخاب حواله نامعتبر است.')

    if order is None:
        return _error('حواله یافت نشد.', 404)

    from order.status_codes import TransferOrderStatus  # noqa: PLC0415

    if order.status == TransferOrderStatus.CANCELLED.value:
        return _error(
            'حوالهٔ {} لغو شده است و به پرونده متصل نمی‌شود.'.format(order.reference)
        )

    try:
        contractor_id = _parse_pk(payload.get('contractor'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    # The workshop on the destination (out) or origin (consume/return) side of
    # the order names its contractor. When the caller did not choose one, the
    # order itself decides - that is what makes the transfer order a delivery
    # request addressed to a contractor.
    site = _contractor_site_for_order(order, role)

    if not contractor_id and site is not None and site.company_id:
        matched = case.contractors.filter(
            company_id=site.company_id, active=True
        ).first()

        if matched is not None:
            contractor_id = matched.pk

    contractor = None

    if contractor_id:
        contractor = case.contractors.filter(pk=contractor_id, active=True).first()

        if contractor is None:
            return _error('مجری انتخاب‌شده در این پرونده فعال نیست.')
    elif case.contractors.exists():
        return _error(
            'این پرونده مجری دارد؛ برای هر حواله باید مجری تحویل‌گیرنده '
            'یا برگشت‌دهنده را انتخاب کنید.'
        )

    warning = ''

    if (
        site is not None
        and site.company_id
        and contractor is not None
        and contractor.company_id != site.company_id
    ):
        warning = (
            'توجه: کارگاه این حواله به «{}» تعلق دارد اما حواله به مجری «{}» '
            'حساب شد. اگر این عمدی نیست، مقصد حواله یا مجری آن را اصلاح کنید.'
        ).format(site.company.name, contractor.display_name)

    # An order belongs to at most one case: otherwise its quantities would be
    # counted in two balances at once.
    existing = models.ProjectCaseOrder.objects.filter(order=order).first()

    if existing is not None:
        if existing.case_id == case.pk:
            return _error(
                'این حواله قبلاً به همین پرونده متصل شده است ({}).'.format(
                    existing.get_role_display()
                )
            )

        return _error(
            'این حواله به پروندهٔ {} متصل است و نمی‌تواند در پروندهٔ دیگری '
            'استفاده شود.'.format(existing.case.reference)
        )

    try:
        validate_role_compatibility(order, role)
        validate_order_location(order, role, case)

        link = models.ProjectCaseOrder(
            case=case, order=order, role=role, contractor=contractor
        )
        link.full_clean()
        link.save()

        # Only what the clerk typed is stored. The case executor is *not*
        # copied in: reporting falls back to it at read time, so changing the
        # executor later can never leave a stale name on the order.
        _set_order_party(
            order,
            request.user,
            contractor_name=(payload.get('contractor_name') or '').strip() or None,
            recipient_name=(payload.get('recipient_name') or '').strip() or None,
        )

        sync_case_lines(case)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    response = {
        'success': True,
        'case': _serialize_case(case, detail=True),
    }

    if warning:
        response['warning'] = warning

    return JsonResponse(response)


@login_required
@require_http_methods(['PATCH', 'DELETE'])
def api_order_link_delete(request, pk: int):
    """Re-assign (PATCH) or detach (DELETE) one transfer order link."""
    models = models_module()

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    link = (
        models.ProjectCaseOrder.objects.filter(pk=pk)
        .select_related('case', 'order', 'contractor')
        .first()
    )

    if link is None:
        return _error('اتصال یافت نشد.', 404)

    case = link.case

    if not case.is_open:
        return _error('پرونده بسته شده و قابل تغییر نیست.')

    if request.method == 'PATCH':
        try:
            payload = _body(request)

            if 'contractor' not in payload:
                return _error('انتخاب مجری الزامی است.')

            contractor_id = _parse_pk(payload.get('contractor'))
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        contractor = None

        if contractor_id:
            contractor = case.contractors.filter(
                pk=contractor_id, active=True
            ).first()

            if contractor is None:
                return _error('مجری انتخاب‌شده در این پرونده فعال نیست.')
        elif case.contractors.exists():
            return _error(
                'این پرونده مجری دارد؛ حواله نمی‌تواند بدون مجری بماند. '
                'یک مجری انتخاب کنید.'
            )

        if (
            contractor_id != link.contractor_id
            and (case.is_approval_valid or case.is_final_approval_valid)
        ):
            return _error(
                'تراز این پرونده تأیید شده است؛ تغییر مجری حواله پس از تأیید، '
                'سهم مجریان را بدون باطل‌شدن امضا تغییر می‌دهد. ابتدا تأیید را '
                'باطل/تکرار کنید.'
            )

        link.contractor = contractor

        try:
            link.full_clean()
            link.save(update_fields=['contractor'])
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        return JsonResponse({
            'success': True,
            'case': _serialize_case(case, detail=True),
        })

    from order.status_codes import TransferOrderStatus  # noqa: PLC0415

    if link.order.status == TransferOrderStatus.COMPLETE.value:
        return _error(
            'حوالهٔ تکمیل‌شدهٔ {} قابل جدا کردن نیست؛ تاریخچهٔ انبار را '
            'بازنویسی می‌کند. برای اصلاح، حوالهٔ برگشت/مصرف ثبت کنید.'.format(
                link.order.reference
            )
        )

    # Removing an order after stock has moved would leave that stock
    # unaccounted; require an explicit balance re-approval instead of silently
    # rewriting history.
    if case.is_approval_valid or case.is_final_approval_valid:
        return _error(
            'پس از تأیید بازرس/مدیر نمی‌توان حواله را جدا کرد. ابتدا پرونده را '
            'بازگشایی یا تراز را دوباره تأیید کنید.'
        )

    link.delete()
    sync_case_lines(case)

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


# ---------------------------------------------------------------------------
# Reports / approvals / closing
# ---------------------------------------------------------------------------


@login_required
@require_http_methods(['POST'])
def api_report_create(request, pk: int):
    """Record an inspector report against a case."""
    models = models_module()

    # Filing an inspector report is an inspector-only action.  Warehouse
    # editors may attach orders and maintain the case, but they must not sign
    # an inspection report on the inspector's behalf.
    if not models.is_inspector(request.user):
        return _error(
            'ثبت گزارش بازرس فقط برای اعضای گروه «{}» مجاز است.'.format(
                models.INSPECTOR_GROUP
            ),
            403,
        )

    case = models.ProjectCase.objects.filter(pk=pk).first()

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if not case.is_open:
        return _error('پرونده بسته شده و قابل ثبت گزارش نیست.')

    try:
        payload = _body(request)

        # An inspector signs their own report; only a superuser may file it on
        # behalf of somebody else. This prevents an arbitrary staff user from
        # attaching an inspector's name to a report they never made.
        if request.user.is_superuser:
            inspector_id = payload.get('inspector') or case.inspector_id
        else:
            inspector_id = request.user.pk

        inspector = None

        if inspector_id:
            from django.contrib.auth.models import User  # noqa: PLC0415

            inspector = User.objects.filter(pk=inspector_id, is_active=True).first()

            if inspector is None:
                return _error('بازرس انتخاب‌شده فعال نیست.')

            if not models.is_inspector(inspector):
                return _error(
                    'کاربر انتخاب‌شده عضو گروه «{}» نیست.'.format(
                        models.INSPECTOR_GROUP
                    )
                )

        report_order_id = payload.get('order') or None
        report_order = None

        if report_order_id:
            link = models.ProjectCaseOrder.objects.filter(
                case=case, order_id=report_order_id
            ).select_related('order').first()

            if link is None:
                return _error('حوالهٔ انتخاب‌شده به این پرونده متصل نیست.')

            if link.role != models.CaseOrderRole.CONSUME.value:
                return _error(
                    'گزارش فقط به حوالهٔ «مصرف/نصب» قابل اتصال است.'
                )

            report_order = link.order
        else:
            consume_links = list(
                case.order_links.filter(
                    role=models.CaseOrderRole.CONSUME.value
                ).select_related('order')
            )

            if len(consume_links) == 1:
                report_order = consume_links[0].order

        verified = _decimal(payload.get('verified_quantity'))
        rejected = _decimal(payload.get('rejected_quantity'))

        if verified < 0 or rejected < 0:
            return _error('مقدار تأییدشده/ردشده نمی‌تواند منفی باشد.')

        if report_order is not None:
            planned = sum(
                (Decimal(line.quantity or 0) for line in report_order.lines.all()),
                Decimal(0),
            )

            if verified + rejected > planned:
                return _error(
                    'مجموع مقدار تأییدشده و ردشده ({}) از مقدار حوالهٔ {} ({}) '
                    'بیشتر است.'.format(
                        verified + rejected, report_order.reference, planned
                    )
                )

        report_number = (payload.get('report_number') or '').strip()

        if (
            report_number
            and models.CaseReport.objects.filter(
                case=case, report_number=report_number
            ).exists()
        ):
            return _error(
                'شمارهٔ گزارش «{}» قبلاً برای این پرونده ثبت شده است.'.format(
                    report_number
                )
            )

        report = models.CaseReport(
            case=case,
            order=report_order,
            report_number=report_number,
            report_date=payload.get('report_date') or timezone.localdate().isoformat(),
            inspector=inspector,
            inspector_name='' if inspector_id else (payload.get('inspector_name') or '').strip(),
            result=payload.get('result') or models.CaseReport.Result.APPROVED.value,
            verified_quantity=verified,
            rejected_quantity=rejected,
            comment=(payload.get('comment') or '').strip(),
        )

        if not report.inspector_name and report.inspector_id is None:
            return _error('نام بازرس الزامی است.')

        report.full_clean()
        report.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    return JsonResponse({
        'success': True,
        'report': _serialize_report(report),
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['POST'])
@transaction.atomic
def api_case_approve(request, pk: int):
    """Record the project inspector's approval of the current balance."""
    models = models_module()

    case = (
        models.ProjectCase.objects.select_for_update()
        .filter(pk=pk)
        .first()
    )

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if not case.is_open:
        return _error('پرونده بسته شده و قابل تأیید نیست.')

    if not models.is_inspector(request.user):
        return _error(
            'فقط اعضای گروه «{}» می‌توانند تراز پروژه را تأیید کنند.'.format(
                models.INSPECTOR_GROUP
            ),
            403,
        )

    if not case.has_orders:
        return _error('پرونده هیچ حواله‌ای ندارد؛ چیزی برای تأیید نیست.')

    try:
        payload = _body(request)
    except ValidationError:
        payload = {}

    # Refresh before signing so the stored figure is the *real* current balance
    # and not a stale one from the last page load.
    sync_case_lines(case)

    if case.incomplete_orders:
        return _error(
            'این حواله‌ها هنوز تکمیل نشده‌اند و تراز واقعی نیست: {}. ابتدا '
            'حواله را تکمیل یا از پرونده جدا کنید.'.format(
                '، '.join(order.reference for order in case.incomplete_orders)
            )
        )

    negative_contractor_balances = case.contractor_negative_balances

    if negative_contractor_balances:
        detail = '، '.join(
            '{} / {}: {}'.format(
                row['contractor_name'], row['part_name'], row['balance']
            )
            for row in negative_contractor_balances
        )
        return _error(
            'تراز حساب بعضی مجریان منفی است ({}). یعنی مصرف یا برگشت بیش از '
            'کالای تحویل‌شده ثبت شده است؛ ابتدا حواله یا مجری آن را اصلاح '
            'کنید.'.format(detail)
        )

    if case.has_cross_part_imbalance:
        return _error(
            'تراز اقلام با هم هم‌خوان نیست (بعضی مثبت و بعضی منفی)؛ پیش از '
            'تأیید، حوالهٔ خروج/برگشتِ جاافتاده را به پرونده وصل کنید.'
        )

    balance = case.balance
    accept = bool(payload.get('accept_balance'))

    if balance != 0 and not accept:
        return _error(
            'تراز پروژه صفر نیست ({} واحد باقی مانده است). اگر بازرس این '
            'باقی‌مانده را می‌پذیرد، گزینهٔ «تأیید با باقی‌مانده» را انتخاب '
            'کنید.'.format(balance)
        )

    if case.stock_mismatches and not accept:
        detail = '، '.join(
            'قلم {}: تراز {} / موجودی {}'.format(part_id, ledger, physical)
            for part_id, (ledger, physical) in case.stock_mismatches.items()
        )
        return _error(
            'موجودی واقعی محل پروژه با تراز نمی‌خواند ({}). اگر این مغایرت '
            'بررسی و پذیرفته شده است، گزینهٔ «تأیید با باقی‌مانده» را انتخاب '
            'کنید.'.format(detail)
        )

    approval = models.CaseApproval(
        case=case,
        approved_by=request.user,
        balance_at_approval=balance,
        lines_snapshot=case.balance_snapshot(),
        accepted_mismatch=accept and bool(case.stock_mismatches),
        note=(payload.get('note') or '').strip(),
    )

    approval.save()

    return JsonResponse({
        'success': True,
        'approval': _serialize_approval(approval),
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['POST'])
@transaction.atomic
def api_case_final_approve(request, pk: int):
    """Close a case: the administrator's final sign-off on the final balance.

    The project inspector has already approved the difference at the site.
    Only a superuser (system administrator) may perform this final sign-off,
    and it must cover the live balance.  The case is closed immediately after
    the administrator signs off on the final figure.
    """
    models = models_module()

    if not request.user.is_superuser:
        return _error(
            'فقط مدیر سیستم می‌تواند تراز نهایی را تأیید کرده و پرونده را ببندد.',
            403,
        )

    case = (
        models.ProjectCase.objects.select_for_update()
        .filter(pk=pk)
        .first()
    )

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if not case.is_open:
        return _error('پرونده از قبل بسته شده است.')

    if not case.has_orders:
        return _error('پرونده هیچ حواله‌ای ندارد.')

    # Refresh first: the balance may have moved since the page was loaded.
    sync_case_lines(case)

    # The *final* blocker is not an obstacle - it is the very thing the
    # administrator is signing off. Other blockers (unbalanced material,
    # unapproved difference, etc.) still block the sign-off.
    final_blocker = case.final_approval_blocker
    other_blockers = [b for b in case.blockers if b != final_blocker]

    if other_blockers:
        return _error(' '.join(other_blockers))

    note = ''

    try:
        payload = _body(request)
        note = (payload.get('note') or '').strip()
    except ValidationError:
        payload = {}

    approval = models.FinalBalanceApproval.objects.create(
        case=case,
        approved_by=request.user,
        balance_at_approval=case.balance,
        lines_snapshot=case.balance_snapshot(),
        note=note,
    )

    case.status = models.ProjectCaseStatus.CLOSED.value
    case.closed_date = timezone.localdate()
    case.save()

    # Re-read: the serialized case must reflect the new status, the new final
    # approval and the closed flag rather than values cached before the save.
    case = models.ProjectCase.objects.get(pk=case.pk)

    return JsonResponse({
        'success': True,
        'approval': _serialize_approval(approval),
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['POST'])
@transaction.atomic
def api_case_close(request, pk: int):
    """Close a case once its balance has been approved by an inspector."""
    models = models_module()

    if not _can_close(request.user):
        return _error(
            'بستن پرونده فقط برای مدیر انبار یا بازرس پروژه مجاز است.',
            403,
        )

    case = (
        models.ProjectCase.objects.select_for_update()
        .filter(pk=pk)
        .first()
    )

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if not case.is_open:
        return _error('پرونده از قبل بسته شده است.')

    # Refresh first: the balance may have moved since the page was loaded.
    sync_case_lines(case)

    if _require_approval_default():
        # Approval is mandatory: a valid inspector signature whose stored
        # balance still matches the live balance.
        closable = case.can_close
    else:
        # The organisation disabled the enforcement: closing a case whose
        # orders all balanced out is allowed without an inspector signature,
        # but contractor responsibility still has to be complete.
        closable = (
            case.has_orders
            and case.balance == 0
            and not case.unassigned_order_links
            and not case.contractor_negative_balances
        )

    if not closable:
        return _error(' '.join(case.blockers) or 'شرایط بستن پرونده فراهم نیست.')

    case.status = models.ProjectCaseStatus.CLOSED.value
    case.closed_date = timezone.localdate()
    case.save()

    # Re-read: cached properties such as is_open were computed before the
    # status changed and would otherwise be serialized as stale values.
    case = models.ProjectCase.objects.get(pk=case.pk)

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


@login_required
@require_http_methods(['POST'])
@transaction.atomic
def api_case_reopen(request, pk: int):
    """Reopen a closed case (warehouse manager only)."""
    models = models_module()

    if not _can_reopen(request.user):
        return _error(
            'بازگشایی پرونده فقط برای مدیر انبار مجاز است.',
            403,
        )

    case = (
        models.ProjectCase.objects.select_for_update()
        .filter(pk=pk)
        .first()
    )

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    if case.status != models.ProjectCaseStatus.CLOSED.value:
        return _error('فقط پروندهٔ بسته‌شده قابل بازگشایی است.')

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    reason = (payload.get('reason') or '').strip()

    if not reason:
        return _error('دلیل بازگشایی الزامی است تا ردّ حسابرسی ثبت شود.')

    case.status = models.ProjectCaseStatus.IN_PROGRESS.value
    case.closed_date = None
    case.reopen_count += 1
    case.last_reopened_at = timezone.now()
    case.last_reopen_reason = reason
    case.save(
        update_fields=[
            'status',
            'closed_date',
            'reopen_count',
            'last_reopened_at',
            'last_reopen_reason',
        ]
    )

    return JsonResponse({
        'success': True,
        'case': _serialize_case(case, detail=True),
    })


# ---------------------------------------------------------------------------
# Transfer order helpers (used by the injected panel)
# ---------------------------------------------------------------------------


def _serialize_order(order) -> dict:
    """Serialize a transfer order for the panel header."""
    from decimal import Decimal as _Decimal

    moved = sum(
        (_Decimal(item.transferred or 0) for item in order.lines.all()),
        _Decimal(0),
    )

    return {
        'pk': order.pk,
        'reference': order.reference,
        'status': order.status,
        'status_label': str(order.get_status_display()),
        'consume': order.consume,
        'destination': order.destination.name if order.destination_id else '',
        'take_from': order.take_from.name if order.take_from_id else '',
        'line_count': order.lines.count(),
        'moved': float(moved),
        'contractor_name': _party_contractor_name(order),
        'recipient_name': _party_recipient_name(order),
        **_order_contractor_names(order),
    }


@login_required
@require_http_methods(['GET'])
def api_order_detail(request, pk: int):
    """Return a compact representation of a transfer order."""
    from order.models import TransferOrder  # noqa: PLC0415

    order = (
        TransferOrder.objects.select_related('destination', 'take_from')
        .filter(pk=pk)
        .first()
    )

    if order is None:
        return _error('حواله یافت نشد.', 404)

    return JsonResponse({'success': True, 'order': _serialize_order(order)})


@login_required
@require_http_methods(['GET', 'POST'])
def api_order_party(request, pk: int):
    """Read (GET) or write (POST) the contractor/recipient of one order.

    These are the two fields the warehouse clerk fills while entering the
    transfer order: «نام پیمانکار (مجری)» and «نام تحویل گیرنده». They are
    stored on the order, so an order that is not attached to a case yet keeps
    its names and the project-case Excel report can print them.
    """
    from order.models import TransferOrder  # noqa: PLC0415

    order = TransferOrder.objects.filter(pk=pk).first()

    if order is None:
        return _error('حواله یافت نشد.', 404)

    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'party': _serialize_party(order_party(order)),
            'can_edit': _can_edit(request.user),
        })

    if not _can_edit(request.user):
        return _error(
            'برای ثبت نام پیمانکار و تحویل گیرنده، باید عضو گروه «مدیر انبار» یا '
            '«انباردار و اپراتور انبار» باشید.',
            403,
        )

    try:
        payload = _body(request)
        party = _set_order_party(
            order,
            request.user,
            contractor_name=payload.get('contractor_name'),
            recipient_name=payload.get('recipient_name'),
        )
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    return JsonResponse({'success': True, 'party': _serialize_party(party)})


def _serialize_party(party) -> dict:
    """Serialize the contractor/recipient names of one order."""
    if party is None:
        return {
            'contractor_name': '',
            'recipient_name': '',
            'updated_at': None,
            'updated_by': '',
        }

    updated_by = ''

    if party.updated_by_id:
        updated_by = party.updated_by.get_full_name() or party.updated_by.username

    return {
        'contractor_name': party.contractor_name,
        'recipient_name': party.recipient_name,
        'updated_at': party.updated_at.isoformat() if party.updated_at else None,
        'updated_by': updated_by,
    }


@login_required
@require_http_methods(['GET'])
def api_order_case(request, pk: int):
    """Return the project case linked to a transfer order (if any)."""
    models = models_module()

    link = (
        models.ProjectCaseOrder.objects.filter(order_id=pk)
        .select_related('case', 'order__project_party', 'order', 'contractor__company')
        .first()
    )

    if link is None:
        return JsonResponse({'success': True, 'case': None, 'link': None})

    return JsonResponse({
        'success': True,
        'case': _serialize_case(link.case, detail=True),
        'link': _serialize_link(link),
    })


# ----------
# Contractor workshops (مقصد حواله = کارگاه پیمانکار)
# ----------

#: Top-level location that groups every contractor workshop. Created on demand
#: so a contractor can be added as a destination without leaving the plug-in.
WORKSHOP_PARENT_NAME = 'کارگاه‌های پیمانکاران'


def _ensure_workshop_parent():
    """Return (creating it if needed) the parent location of the workshops."""
    from stock.models import StockLocation  # noqa: PLC0415

    parent = StockLocation.objects.filter(
        parent__isnull=True, name=WORKSHOP_PARENT_NAME
    ).first()

    if parent is not None:
        return parent

    return StockLocation.objects.create(
        name=WORKSHOP_PARENT_NAME,
        description='محل تحویل کالا به پیمانکاران؛ مقصد حواله‌های انتقال پروژه',
        structural=False,
    )


@login_required
@require_http_methods(['GET', 'POST'])
def api_contractor_sites(request):
    """List (GET) or bind (POST) the workshop location of a contractor.

    A transfer order can only point at a stock location, so this binding is
    what turns "destination" into "contractor". The POST either binds an
    existing location or creates the workshop location on the fly, which makes
    the contractor selectable as a destination in the core transfer-order form.
    """
    models = models_module()
    ContractorSite = models.ContractorSite

    if request.method == 'GET':
        sites = (
            ContractorSite.objects.select_related('company', 'location')
            .order_by('company__name', 'pk')
        )

        return JsonResponse({
            'success': True,
            'sites': [_serialize_contractor_site(site) for site in sites],
            'can_edit': _can_edit(request.user),
            'workshop_parent': WORKSHOP_PARENT_NAME,
        })

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    try:
        payload = _body(request)
        company_id = _parse_pk(payload.get('company'))
        location_id = _parse_pk(payload.get('location'))
        parent_id = _parse_pk(payload.get('parent'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    from company.models import Company  # noqa: PLC0415
    from stock.models import StockLocation  # noqa: PLC0415

    if not company_id:
        return _error('انتخاب شرکت پیمانکار الزامی است.')

    company = Company.objects.filter(pk=company_id).first()

    if company is None:
        return _error('شرکت پیمانکار یافت نشد.', 404)

    if location_id:
        location = StockLocation.objects.filter(pk=location_id).first()

        if location is None:
            return _error('محل کارگاه یافت نشد.', 404)
    else:
        if not payload.get('create_location'):
            return _error(
                'یک محل کارگاه انتخاب کنید یا با create_location کارگاه جدید بسازید.'
            )

        # No location chosen: create the workshop location so the contractor
        # immediately appears in the destination list of a transfer order.
        parent = (
            StockLocation.objects.filter(pk=parent_id).first()
            if parent_id
            else _ensure_workshop_parent()
        )

        if parent is None:
            return _error('محل والد کارگاه‌ها یافت نشد.', 404)

        location = StockLocation.objects.create(
            name=(payload.get('location_name') or company.name).strip(),
            description='کارگاه پیمانکار: {}'.format(company.name),
            parent=parent,
            structural=False,
        )

    existing = ContractorSite.objects.filter(location=location).first()

    if existing is not None and existing.company_id != company.pk:
        return _error(
            'این محل قبلاً به پیمانکار «{}» وصل شده است.'.format(
                existing.company.name
            )
        )

    if existing is None:
        existing = ContractorSite(location=location, company=company)

    existing.company = company
    existing.name = (payload.get('name') or '').strip() or company.name
    existing.notes = payload.get('notes') or ''
    existing.active = bool(payload.get('active', True))

    try:
        existing.full_clean()
        existing.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    return JsonResponse({
        'success': True,
        'site': _serialize_contractor_site(existing),
        'sites': [
            _serialize_contractor_site(item)
            for item in ContractorSite.objects.select_related(
                'company', 'location'
            ).order_by('company__name', 'pk')
        ],
    })


@login_required
@require_http_methods(['PATCH', 'DELETE'])
def api_contractor_site_detail(request, pk: int):
    """Edit (PATCH) or unbind (DELETE) one contractor workshop.

    Unbinding never deletes the stock location: stock may still sit there, and
    the location is a core record the warehouse owns.
    """
    models = models_module()
    site = (
        models.ContractorSite.objects.filter(pk=pk)
        .select_related('company', 'location')
        .first()
    )

    if site is None:
        return _error('کارگاه پیمانکار یافت نشد.', 404)

    if not _can_edit(request.user):
        return _error('دسترسی مجاز نیست.', 403)

    if request.method == 'DELETE':
        site.delete()
        return JsonResponse({'success': True})

    try:
        payload = _body(request)
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    if 'name' in payload:
        site.name = (payload.get('name') or '').strip() or site.company.name

    if 'notes' in payload:
        site.notes = payload.get('notes') or ''

    if 'active' in payload:
        site.active = bool(payload.get('active'))

    if 'company' in payload:
        from company.models import Company  # noqa: PLC0415

        try:
            company_id = _parse_pk(payload.get('company'))
        except ValidationError as exc:
            return _error(exc.messages[0] if exc.messages else exc)

        company = Company.objects.filter(pk=company_id).first() if company_id else None

        if company is None:
            return _error('شرکت پیمانکار یافت نشد.', 404)

        site.company = company

    try:
        site.full_clean()
        site.save()
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    return JsonResponse({
        'success': True,
        'site': _serialize_contractor_site(site),
    })


# ----------
# Excel export (خروجی اکسل) - حواله‌های ورود و خروج + تمام داده‌های مرتبط
# ----------

_EXCEL_CONTENT_TYPE = (
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
)

_TX_HEADERS = [
    'ردیف',
    'پرونده',
    'پیمانکار (مجری)',
    'تحویل گیرنده',
    'مجری پرونده',
    'شرکت مجری',
    'سمت مجری',
    'نقش',
    'شماره حواله',
    'وضعیت حواله',
    'مصرف موجودی',
    'تاریخ صدور',
    'تاریخ ایجاد',
    'مبدأ',
    'مقصد',
    'کالا',
    'واحد',
    'مقدار برنامه‌ریزی‌شده',
    'مقدار منتقل‌شده',
    'توضیح حواله',
]


def _location_label(location) -> str:
    """Return a readable label for a stock location."""
    if location is None:
        return ''

    return getattr(location, 'pathstring', None) or location.name


def _part_label(part) -> str:
    """Return a readable label for a part."""
    if part is None:
        return ''

    return getattr(part, 'full_name', None) or part.name


def _order_dates(order) -> tuple:
    """Return (issue_date, creation_date) as ISO strings."""
    issue = getattr(order, 'issue_date', None)
    creation = getattr(order, 'creation_date', None)

    issue_str = issue.isoformat() if issue else ''
    creation_str = creation.isoformat() if creation else ''

    return issue_str, creation_str


def _is_excel_available() -> bool:
    """Return True when openpyxl is importable in the InvenTree env."""
    try:
        import openpyxl  # noqa: F401, PLC0415

        return True
    except ImportError:
        return False


def _style_sheet(worksheet, widths: list) -> None:
    """Apply RTL, widths, header styling and freeze panes to a sheet."""
    from openpyxl.styles import Alignment, Font, PatternFill  # noqa: PLC0415

    worksheet.sheet_view.rightToLeft = True

    for index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[worksheet.cell(row=1, column=index).column_letter].width = width

    header_fill = PatternFill('solid', fgColor='203764')
    header_font = Font(bold=True, color='FFFFFF', name='Vazirmatn')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment

    worksheet.freeze_panes = 'A2'
    worksheet.auto_filter.ref = worksheet.dimensions


def _write_headers(worksheet, headers: list) -> None:
    """Write a header row."""
    for index, header in enumerate(headers, start=1):
        worksheet.cell(row=1, column=index, value=header)


def _write_transactions(worksheet, cases: list) -> None:
    """Write all transfer-order transactions (one row per line) for cases.

    ``cases`` must have ``order_links__order__lines__part`` prefetched.
    """
    _write_headers(worksheet, _TX_HEADERS)

    row = 2

    for case in cases:
        for link in case.order_links.all():
            order = link.order
            issue_str, creation_str = _order_dates(order)

            try:
                status_label = str(order.get_status_display())
            except Exception:  # pragma: no cover - never break an export
                status_label = str(getattr(order, 'status', ''))

            contractor = link.contractor if link.contractor_id else None

            common = [
                _order_contractor_label(order, link),
                _party_recipient_name(order),
                _contractor_name(contractor) if contractor is not None else '',
                _contractor_company_name(contractor),
                _contractor_side(link.role),
                link.get_role_display(),
                order.reference,
                status_label,
                'بله' if order.consume else 'خیر',
                issue_str,
                creation_str,
                _location_label(order.take_from),
                _location_label(order.destination),
            ]

            lines = list(order.lines.all())

            if not lines:
                values = [row - 1, case.reference] + common + [
                    '— بدون خط —', '', '', '',
                    getattr(order, 'description', '') or '',
                ]
                for index, value in enumerate(values, start=1):
                    worksheet.cell(row=row, column=index, value=value)
                row += 1
                continue

            for line in lines:
                part = getattr(line, 'part', None)
                values = [row - 1, case.reference] + common + [
                    _part_label(part),
                    getattr(part, 'units', '') or '',
                    float(line.quantity) if line.quantity is not None else '',
                    float(line.transferred)
                    if line.transferred is not None
                    else '',
                    getattr(order, 'description', '') or '',
                ]
                for index, value in enumerate(values, start=1):
                    worksheet.cell(row=row, column=index, value=value)
                row += 1

    _style_sheet(
        worksheet,
        [
            6, 12, 26, 26, 24, 24, 14, 20,
            14, 14, 12, 12, 12, 26, 26, 40, 10, 18, 16, 30,
        ],
    )


def _write_case_summary(worksheet, cases: list, exported_by: str) -> None:
    """Write one summary row per case."""
    from django.utils import timezone as _timezone  # noqa: PLC0415

    _write_headers(
        worksheet,
        [
            'ردیف',
            'کد پرونده',
            'پروژه',
            'عنوان',
            'وضعیت',
            'محل انبار پروژه',
            'بازرس پروژه',
            'مسئول پیگیری',
            'مجریان پرونده',
            'تحویل‌گیرندگان حواله‌ها',
            'تعداد مجری',
            'تاریخ افتتاح',
            'تاریخ بستن',
            'خروج به پروژه',
            'مصرف/نصب',
            'برگشت به انبار',
            'تراز باقی‌مانده',
            'تعداد حواله',
            'تعداد گزارش',
            'یادداشت',
            'خروجی در تاریخ',
            'خروجی گرفته‌شده توسط',
        ],
    )

    exported_at = _timezone.localtime().isoformat() if hasattr(_timezone, 'localtime') else str(_timezone.now())

    for index, case in enumerate(cases, start=1):
        contractors = list(case.contractors.all())

        values = [
            index,
            case.reference,
            case.project_code.code if case.project_code_id else '',
            case.display_title,
            _status_label(case.derived_status),
            _location_label(case.location),
            case.inspector.get_full_name() or case.inspector.username
            if case.inspector_id
            else '',
            case.responsible.get_full_name() or case.responsible.username
            if case.responsible_id
            else '',
            '، '.join(item.display_name for item in contractors) or 'بدون مجری',
            '، '.join(_case_recipient_names(case)) or '—',
            len(contractors),
            case.opened_date.isoformat() if case.opened_date else '',
            case.closed_date.isoformat() if case.closed_date else '',
            float(case.outgoing_quantity),
            float(case.consumed_quantity),
            float(case.returned_quantity),
            float(case.balance),
            case.order_links.count(),
            case.reports.count(),
            case.notes or '',
            exported_at,
            exported_by,
        ]
        for column, value in enumerate(values, start=1):
            worksheet.cell(row=index + 1, column=column, value=value)

    _style_sheet(
        worksheet,
        [
            6, 12, 12, 30, 16, 26, 18, 18, 34, 30, 10, 12, 12, 14, 14, 14, 14, 12, 12, 30, 20, 18,
        ],
    )


def _write_balance_sheet(worksheet, case) -> None:
    """Write the per-part balance of one case, naming the executors."""
    _write_headers(
        worksheet,
        [
            'ردیف',
            'کالا',
            'مجریان (طرف تحویل)',
            'تحویل‌گیرندگان',
            'واحد',
            'خروج به پروژه',
            'مصرف/نصب',
            'برگشت به انبار',
            'تراز باقی‌مانده',
            'موجودی واقعی در محل پروژه',
            'مغایرت',
        ],
    )

    contractors_by_part: dict = {}
    for contractor_row in _contractor_rows(case)['contractors']:
        for part_row in contractor_row['parts']:
            labels = contractors_by_part.setdefault(part_row['part'], [])
            label = _contractor_part_label(contractor_row, part_row)
            if label not in labels:
                labels.append(label)

    recipients_by_part: dict = {}
    for link in case.order_links.all():
        recipient = _party_recipient_name(link.order)

        if not recipient:
            continue

        for line in link.order.lines.all():
            names = recipients_by_part.setdefault(line.part_id, [])

            if recipient not in names:
                names.append(recipient)

    for index, line in enumerate(_serialize_case_lines(case), start=1):
        values = [
            index,
            line['part_name'],
            '، '.join(contractors_by_part.get(line['pk'], [])) or 'بدون مجری',
            '، '.join(recipients_by_part.get(line['pk'], [])) or '—',
            line['unit'],
            line['outgoing'],
            line['consumed'],
            line['returned'],
            line['balance'],
            line['stock_actual'] if line['stock_actual'] is not None else '',
            'بله' if line['mismatch'] else 'خیر',
        ]
        for column, value in enumerate(values, start=1):
            worksheet.cell(row=index + 1, column=column, value=value)

    _style_sheet(worksheet, [6, 44, 42, 30, 10, 16, 16, 16, 16, 22, 10])


def _write_reports_sheet(worksheet, cases: list) -> None:
    """Write all inspector reports of the given cases."""
    _write_headers(
        worksheet,
        [
            'ردیف',
            'کد پرونده',
            'مجری',
            'شرکت مجری',
            'سمت مجری',
            'تحویل گیرنده',
            'شماره گزارش',
            'تاریخ بازدید',
            'بازرس',
            'نتیجه',
            'مقدار تأییدشده',
            'مقدار ردشده',
            'حوالهٔ مصرف',
            'توضیحات',
        ],
    )

    row = 2

    for case in cases:
        for report in case.reports.all():
            if report.order_id:
                link = _report_contractor_link(report)
                contractor = link.contractor if link is not None else None
                contractor_label = _order_contractor_label(report.order, link)
                company_label = _contractor_company_name(contractor)
                side_label = (
                    _contractor_side(link.role)
                    if link is not None and contractor is not None
                    else ''
                )
                recipient_label = _party_recipient_name(report.order)
            else:
                contractor_label = 'کل پرونده'
                company_label = ''
                side_label = ''
                recipient_label = ''

            values = [
                row - 1,
                case.reference,
                contractor_label,
                company_label,
                side_label,
                recipient_label,
                report.report_number,
                report.report_date.isoformat() if report.report_date else '',
                report.reporter_name,
                str(report.get_result_display()),
                float(report.verified_quantity),
                float(report.rejected_quantity),
                report.order.reference if report.order_id else '',
                report.comment or '',
            ]
            for column, value in enumerate(values, start=1):
                worksheet.cell(row=row, column=column, value=value)
            row += 1

    _style_sheet(worksheet, [6, 12, 24, 24, 14, 24, 14, 12, 20, 14, 16, 16, 14, 40])


def _write_approvals_sheet(worksheet, case) -> None:
    """Write the inspector and final approvals of one case."""
    _write_headers(
        worksheet,
        [
            'ردیف',
            'نوع تأیید',
            'مجریان پرونده',
            'تأییدکننده',
            'زمان تأیید',
            'تراز در زمان تأیید',
            'پذیرش مغایرت موجودی',
            'توضیح',
        ],
    )

    row = 2
    contractors_label = (
        '، '.join(item.display_name for item in case.contractors.all())
        or 'بدون مجری'
    )

    for approval in case.approvals.select_related('approved_by'):
        values = [
            row - 1,
            'تأیید بازرس',
            contractors_label,
            approval.approved_by.get_full_name() or approval.approved_by.username
            if approval.approved_by_id
            else '',
            approval.approved_at.isoformat() if approval.approved_at else '',
            float(approval.balance_at_approval),
            'بله' if getattr(approval, 'accepted_mismatch', False) else 'خیر',
            approval.note or '',
        ]
        for column, value in enumerate(values, start=1):
            worksheet.cell(row=row, column=column, value=value)
        row += 1

    for approval in case.final_approvals.select_related('approved_by'):
        values = [
            row - 1,
            'تأیید نهایی مدیر سیستم',
            contractors_label,
            approval.approved_by.get_full_name() or approval.approved_by.username
            if approval.approved_by_id
            else '',
            approval.approved_at.isoformat() if approval.approved_at else '',
            float(approval.balance_at_approval),
            '—',
            approval.note or '',
        ]
        for column, value in enumerate(values, start=1):
            worksheet.cell(row=row, column=column, value=value)
        row += 1

    _style_sheet(worksheet, [6, 24, 34, 22, 20, 18, 18, 40])


def _prefetch_export_cases(queryset):
    """Prefetch every relation the export touches (one query per table)."""
    return queryset.select_related(
        'project_code',
        'inspector',
        'responsible',
        'location',
    ).prefetch_related(
        'order_links__order__lines__part',
        'order_links__order__take_from',
        'order_links__order__destination',
        'order_links__order__project_party',
        'order_links__contractor__company',
        'contractors__company',
        'requirements__part',
        'requirements__contractor__company',
        'contractor_transfers__part',
        'contractor_transfers__from_contractor__company',
        'contractor_transfers__to_contractor__company',
        'contractor_transfers__created_by',
        'reports__order__project_case_links__contractor__company',
        'reports__order__project_party',
        'approvals__approved_by',
        'final_approvals__approved_by',
    )


def _excel_response(workbook, filename: str):
    """Serialize the workbook and return it as a file download."""
    import io  # noqa: PLC0415

    from django.http import FileResponse  # noqa: PLC0415

    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)

    response = FileResponse(
        buffer,
        content_type=_EXCEL_CONTENT_TYPE,
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response


def _contractor_report_rows(cases, contractor_filter=None, company_filter=None) -> list:
    """Build report rows for the given cases and optional filters."""
    rows = []

    for case in cases:
        data = _contractor_rows(case)

        for row in data['contractors']:
            if contractor_filter and row['pk'] != contractor_filter:
                continue

            if company_filter and row['company'] != company_filter:
                continue

            row = dict(row)
            row.update({
                'case': case.pk,
                'case_reference': case.reference,
                'case_title': case.display_title,
                'project_code': case.project_code.code
                if case.project_code_id
                else '',
                'project_description': case.project_code.description
                if case.project_code_id
                else '',
                'location_name': case.location.name if case.location_id else '',
            })
            rows.append(row)

    return rows


def _contractor_report_totals(rows) -> dict:
    """Aggregate all report rows into one summary."""
    total_keys = (
        'outgoing',
        'consumed',
        'returned',
        'transfer_in',
        'transfer_out',
        'delivered',
        'total_returned',
        'balance',
        'planned',
        'remaining_plan',
    )
    totals = {key: sum((row[key] for row in rows), 0.0) for key in total_keys}
    totals['row_count'] = len(rows)
    totals['case_count'] = len({row['case'] for row in rows})
    totals['company_count'] = len({row['company'] for row in rows if row['company']})
    return totals


@login_required
@require_http_methods(['GET'])
def api_contractor_report(request):
    """Return the per-contractor/project report used by the dashboard."""
    models = models_module()

    try:
        case_filter = _parse_pk(request.GET.get('case'))
        contractor_filter = _parse_pk(request.GET.get('contractor'))
        company_filter = _parse_pk(request.GET.get('company'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    cases = models.ProjectCase.objects.select_related('project_code', 'location')

    if case_filter:
        cases = cases.filter(pk=case_filter)

    if contractor_filter:
        contractor = models.ProjectContractor.objects.filter(
            pk=contractor_filter
        ).first()

        if contractor is None:
            return _error('مجری یافت نشد.', 404)

        cases = cases.filter(pk=contractor.case_id)

    if company_filter:
        from company.models import Company  # noqa: PLC0415

        if not Company.objects.filter(pk=company_filter).exists():
            return _error('شرکت مجری یافت نشد.', 404)

        cases = cases.filter(contractors__company_id=company_filter)

    cases = cases.prefetch_related(
        'contractors__company',
        'order_links__order__lines',
        'contractor_transfers__part',
        'requirements__part',
        'requirements__contractor__company',
    ).distinct().order_by('reference')

    rows = _contractor_report_rows(cases, contractor_filter, company_filter)

    # Keep the filter dropdowns stable: they are built from every contractor in
    # the selected cases, not only from the rows that survived the filters.
    option_cases = models.ProjectCase.objects.all()

    if case_filter:
        option_cases = option_cases.filter(pk=case_filter)

    from company.models import Company  # noqa: PLC0415

    contractor_options = [
        {
            'pk': item.pk,
            'name': item.display_name,
            'company': item.company_id,
            'company_name': item.company.name,
        }
        for item in models.ProjectContractor.objects.filter(
            case__in=option_cases, active=True
        )
        .select_related('company')
        .order_by('company__name', 'name')
    ]
    return JsonResponse({
        'success': True,
        'rows': rows,
        'contractor_options': contractor_options,
        'totals': _contractor_report_totals(rows),
        'can_edit': _can_edit(request.user),
    })


@login_required
@require_http_methods(['GET'])
def api_case_export(request, pk: int):
    """Download the Excel export of one case (all transfers + related data)."""
    if not _is_excel_available():
        return _error(
            'کتابخانهٔ خروجی اکسل (openpyxl) در محیط InvenTree نصب نیست. '
            'مدیر سیستم باید آن را در محیط مجازی InvenTree نصب کند.',
            503,
        )

    models = models_module()

    case = (
        _prefetch_export_cases(models.ProjectCase.objects.filter(pk=pk))
        .first()
    )

    if case is None:
        return _error('پرونده یافت نشد.', 404)

    workbook = _build_export_workbook(
        [case], request.user.get_full_name() or request.user.username
    )

    filename = f'project-case-{case.reference}.xlsx'

    return _excel_response(workbook, filename)


def _write_contractor_summary(worksheet, cases, contractor_filter=None, company_filter=None):
    """Write one row per contractor assignment (and the project-wide plan)."""
    headers = [
        'ردیف', 'کد پرونده', 'پروژه', 'مجری', 'اصلی', 'وضعیت',
        'تعداد حواله', 'برنامه', 'خروج', 'انتقال ورودی', 'تحویل کل', 'مصرف',
        'برگشت به انبار', 'انتقال خروجی', 'بازگشت کل', 'تراز', 'باقی برنامه',
    ]
    _write_headers(worksheet, headers)
    row = 2

    for case in cases:
        data = _contractor_rows(case)

        for item in data['contractors']:
            if contractor_filter and item['pk'] != contractor_filter:
                continue

            if company_filter and item['company'] != company_filter:
                continue

            values = [
                row - 1,
                case.reference,
                case.project_code.code if case.project_code_id else '',
                item['display_name'],
                'بله' if item['is_primary'] else 'خیر',
                'فعال' if item['active'] else 'غیرفعال',
                item['order_count'],
                item['planned'],
                item['outgoing'],
                item['transfer_in'],
                item['delivered'],
                item['consumed'],
                item['returned'],
                item['transfer_out'],
                item['total_returned'],
                item['balance'],
                item['remaining_plan'],
            ]

            for index, value in enumerate(values, start=1):
                worksheet.cell(row=row, column=index, value=value)

            row += 1

        if data['project_plan'] and not contractor_filter and not company_filter:
            item = data['project_plan']
            values = [
                row - 1,
                case.reference,
                case.project_code.code if case.project_code_id else '',
                item['display_name'],
                'خیر',
                'برنامه',
                0,
                item['planned'],
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                item['remaining_plan'],
            ]

            for index, value in enumerate(values, start=1):
                worksheet.cell(row=row, column=index, value=value)

            row += 1

    _style_sheet(
        worksheet,
        [6, 12, 16, 26, 8, 10, 10, 14, 12, 12, 12, 12, 14, 14, 14, 12, 14],
    )


def _write_contractor_detail(worksheet, cases, contractor_filter=None, company_filter=None):
    """Write one row per contractor and part."""
    headers = [
        'ردیف', 'کد پرونده', 'پروژه', 'مجری', 'قطعه', 'واحد',
        'برنامه', 'خروج', 'انتقال ورودی', 'تحویل کل', 'مصرف', 'برگشت به انبار',
        'انتقال خروجی', 'بازگشت کل', 'تراز', 'باقی برنامه',
    ]
    _write_headers(worksheet, headers)
    row = 2

    for case in cases:
        for item in _contractor_rows(case)['contractors']:
            if contractor_filter and item['pk'] != contractor_filter:
                continue

            if company_filter and item['company'] != company_filter:
                continue

            for part in item['parts']:
                values = [
                    row - 1,
                    case.reference,
                    case.project_code.code if case.project_code_id else '',
                    item['display_name'],
                    part['part_name'],
                    part['unit'],
                    part['planned'],
                    part['outgoing'],
                    part['transfer_in'],
                    part['delivered'],
                    part['consumed'],
                    part['returned'],
                    part['transfer_out'],
                    part['total_returned'],
                    part['balance'],
                    part['remaining_plan'],
                ]

                for index, value in enumerate(values, start=1):
                    worksheet.cell(row=row, column=index, value=value)

                row += 1

    _style_sheet(
        worksheet,
        [6, 12, 16, 24, 32, 10, 12, 12, 12, 12, 12, 14, 14, 14, 12, 14],
    )


def _write_contractor_transfers(worksheet, cases, contractor_filter=None, company_filter=None):
    """Write the append-only inter-contractor transfer ledger."""
    headers = [
        'ردیف', 'کد پرونده', 'پروژه', 'تاریخ', 'از مجری',
        'به مجری', 'قطعه', 'واحد', 'مقدار', 'سند', 'توضیح',
        'ثبت‌کننده', 'زمان ثبت',
    ]
    _write_headers(worksheet, headers)
    row = 2

    for case in cases:
        for item in case.contractor_transfers.all():
            if contractor_filter and contractor_filter not in (
                item.from_contractor_id,
                item.to_contractor_id,
            ):
                continue

            if company_filter and company_filter not in (
                item.from_contractor.company_id,
                item.to_contractor.company_id,
            ):
                continue

            values = [
                row - 1,
                case.reference,
                case.project_code.code if case.project_code_id else '',
                item.transfer_date.isoformat() if item.transfer_date else '',
                item.from_contractor.display_name,
                item.to_contractor.display_name,
                item.part.full_name,
                item.part.units or '',
                float(item.quantity),
                item.reference,
                item.note,
                (
                    item.created_by.get_full_name() or item.created_by.username
                    if item.created_by_id
                    else ''
                ),
                item.created_at.isoformat() if item.created_at else '',
            ]

            for index, value in enumerate(values, start=1):
                worksheet.cell(row=row, column=index, value=value)

            row += 1

    _style_sheet(
        worksheet,
        [6, 12, 16, 14, 24, 24, 24, 10, 12, 18, 34, 20, 20],
    )


def _build_export_workbook(
    cases: list,
    exported_by: str,
    contractor_filter=None,
    company_filter=None,
):
    """Build the export workbook for the selected cases.

    A single case gets the full detail (summary, transactions, per-part balance,
    reports, approvals). Two or more cases share one summary sheet and one
    transactions sheet, with the «پرونده» column identifying each row. When
    contractor data exists, three extra report sheets are added.
    """
    from openpyxl import Workbook  # noqa: PLC0415

    workbook = Workbook()
    single = len(cases) == 1

    info = workbook.active
    info.title = 'مشخصات پرونده' if single else 'پرونده‌های انتخاب‌شده'
    _write_case_summary(info, cases, exported_by)

    transfers = workbook.create_sheet('تراکنش‌ها')
    _write_transactions(transfers, cases)

    has_contractor_data = any(
        case.contractors.exists()
        or case.requirements.exists()
        or case.contractor_transfers.exists()
        for case in cases
    )

    if has_contractor_data:
        contractor_summary = workbook.create_sheet('مجریان')
        _write_contractor_summary(
            contractor_summary, cases, contractor_filter, company_filter
        )

        contractor_detail = workbook.create_sheet('ریز مجریان')
        _write_contractor_detail(
            contractor_detail, cases, contractor_filter, company_filter
        )

        contractor_ledger = workbook.create_sheet('انتقال بین مجریان')
        _write_contractor_transfers(
            contractor_ledger, cases, contractor_filter, company_filter
        )

    if single:
        balance = workbook.create_sheet('جمع‌بندی کالا')
        _write_balance_sheet(balance, cases[0])

    reports = workbook.create_sheet('گزارش‌های بازرس')
    _write_reports_sheet(reports, cases)

    if single:
        approvals = workbook.create_sheet('تأییدها')
        _write_approvals_sheet(approvals, cases[0])

    return workbook


@login_required
@require_http_methods(['GET'])
def api_export_cases(request):
    """Download the Excel export of the cases selected by the user.

    The list page sends 'cases=1,2,3'; repeated 'case=1&case=2' is also
    accepted. Exporting every case without an explicit selection is not
    offered: the user picks the case(s) they need.
    """
    if not _is_excel_available():
        return _error(
            'کتابخانهٔ خروجی اکسل (openpyxl) در محیط InvenTree نصب نیست. '
            'مدیر سیستم باید آن را در محیط مجازی InvenTree نصب کند.',
            503,
        )

    models = models_module()

    raw_values = list(request.GET.getlist('case'))
    raw_values.extend((request.GET.get('cases') or '').split(','))

    pks = set()
    for value in raw_values:
        value = (value or '').strip()
        if not value:
            continue
        try:
            pks.add(int(value))
        except (TypeError, ValueError):
            return _error('شناسهٔ پروندهٔ انتخاب‌شده معتبر نیست.', 400)

    if not pks:
        return _error('ابتدا حداقل یک پرونده را برای خروجی انتخاب کنید.', 400)

    try:
        contractor_filter = _parse_pk(request.GET.get('contractor'))
        company_filter = _parse_pk(request.GET.get('company'))
    except ValidationError as exc:
        return _error(exc.messages[0] if exc.messages else exc)

    queryset = models.ProjectCase.objects.filter(pk__in=pks)

    if contractor_filter:
        if not models.ProjectContractor.objects.filter(pk=contractor_filter).exists():
            return _error('مجری یافت نشد.', 404)

        queryset = queryset.filter(contractors__pk=contractor_filter)

    if company_filter:
        from company.models import Company  # noqa: PLC0415

        if not Company.objects.filter(pk=company_filter).exists():
            return _error('شرکت مجری یافت نشد.', 404)

        queryset = queryset.filter(contractors__company_id=company_filter)

    cases = list(_prefetch_export_cases(queryset).order_by('reference'))

    if not cases:
        if contractor_filter or company_filter:
            return _error(
                'برای این مجری در پرونده‌های انتخاب‌شده داده‌ای یافت نشد.',
                404,
            )

        return _error('پروندهٔ انتخاب‌شده یافت نشد.', 404)

    workbook = _build_export_workbook(
        cases,
        request.user.get_full_name() or request.user.username,
        contractor_filter,
        company_filter,
    )

    filename = (
        f'project-case-{cases[0].reference}.xlsx'
        if len(cases) == 1
        else 'project-cases-export.xlsx'
    )

    return _excel_response(workbook, filename)
