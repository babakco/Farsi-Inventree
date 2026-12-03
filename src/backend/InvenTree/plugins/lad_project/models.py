"""Models for the project case plug-in.

A *project case* is the running balance sheet of one project:

* stock leaves the warehouse towards the project site  (orders with role ``out``)
* stock is consumed / installed on site                (orders with role ``consume``)
* unused stock comes back to the warehouse             (orders with role ``return``)

Any number of transfer orders may be attached to each role - a project is
normally served in several shipment waves, and material comes back in several
waves too. What matters is the **sum**, not which wave a returned item came from:

    balance = outgoing - consumed - returned

The balance must be zero, or explicitly approved by a project inspector, before
the case can be closed.
"""

from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, router, transaction
from django.utils import timezone
from django.utils.functional import cached_property

import InvenTree.models


#: Members of this group are allowed to approve a case balance.
INSPECTOR_GROUP = 'بازرس پروژه'

#: Warehouse roles allowed to create/edit case data and attach transfer orders.
PROJECT_EDITOR_GROUPS = ('مدیر انبار', 'انباردار و اپراتور انبار')

#: Only the warehouse manager may reopen a closed case.
PROJECT_MANAGER_GROUP = 'مدیر انبار'


def inspector_group():
    """Return (creating it if needed) the project inspector group."""
    group, _created = Group.objects.get_or_create(name=INSPECTOR_GROUP)
    return group


def is_inspector(user) -> bool:
    """Return True if the user may approve a project balance."""
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    return user.groups.filter(name=INSPECTOR_GROUP).exists()


def is_project_editor(user) -> bool:
    """Return True when the user may add/edit project-case data.

    Warehouse managers, warehouse keepers and warehouse operators are the
    operational roles that create cases, requirements, contractors and order
    links.  Back-office ``is_staff`` access is handled by the view layer so
    existing administrator accounts keep working.
    """
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    return user.groups.filter(name__in=PROJECT_EDITOR_GROUPS).exists()


def is_project_manager(user) -> bool:
    """Return True only for the warehouse manager (or a superuser)."""
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    return user.groups.filter(name=PROJECT_MANAGER_GROUP).exists()


class ProjectCaseStatus(models.TextChoices):
    """Lifecycle states for a project case."""

    OPEN = 'open', 'باز'
    IN_PROGRESS = 'in_progress', 'در جریان'
    AWAITING_APPROVAL = 'awaiting_approval', 'در انتظار تأیید بازرس'
    APPROVED = 'approved', 'تأییدشده — آمادهٔ بستن'
    CLOSED = 'closed', 'بسته‌شده'
    CANCELLED = 'cancelled', 'لغو‌شده'


class CaseOrderRole(models.TextChoices):
    """The role a transfer order plays inside a project case."""

    OUT = 'out', 'خروج به پروژه'
    CONSUME = 'consume', 'مصرف/نصب در پروژه'
    RETURN = 'return', 'برگشت به انبار'


def order_quantity(order) -> Decimal:
    """Sum the *actually transferred* quantity of a transfer order.

    Only the quantity which has physically moved counts: the planned line
    quantity is an intention, while ``transferred`` reflects what the stock
    ledger really moved.
    """
    if order is None:
        return Decimal(0)

    total = Decimal(0)

    for line in order.lines.all():
        total += Decimal(line.transferred or 0)

    return total


class ProjectCase(InvenTree.models.MetadataMixin, InvenTree.models.InvenTreeModel):
    """The balance sheet of a single project."""

    class Meta:
        """Metaclass options."""

        verbose_name = 'پروندهٔ پروژه'
        verbose_name_plural = 'پرونده‌های پروژه'
        ordering = ['-pk']

    @staticmethod
    def get_api_url():
        """Return the API URL for project cases."""
        return '/plugin/lad-project/api/case/'

    reference = models.CharField(
        max_length=64,
        unique=True,
        blank=True,
        verbose_name='کد پرونده',
        help_text='اگر خالی بماند خودکار ساخته می‌شود',
    )

    project_code = models.OneToOneField(
        'common.ProjectCode',
        on_delete=models.PROTECT,
        related_name='project_case',
        verbose_name='پروژه',
        help_text='هر پروژه دقیقاً یک پروندهٔ تراز دارد',
    )

    location = models.ForeignKey(
        'stock.StockLocation',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='project_cases',
        verbose_name='محل پروژه',
        help_text='محل انبار کالای پروژه؛ مبدأ/مقصد حواله‌ها با این محل تطبیق داده می‌شود',
    )

    title = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='عنوان',
        help_text='اگر خالی بماند از نام پروژه پر می‌شود',
    )

    status = models.CharField(
        max_length=32,
        default=ProjectCaseStatus.OPEN.value,
        choices=ProjectCaseStatus.choices,
        verbose_name='وضعیت',
    )

    inspector = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='inspected_project_cases',
        verbose_name='بازرس پروژه',
        help_text='کاربری که تراز پروژه را تأیید می‌کند',
    )

    responsible = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='project_cases',
        verbose_name='مسئول پیگیری',
    )

    opened_date = models.DateField(
        null=True,
        blank=True,
        verbose_name='تاریخ افتتاح',
    )

    closed_date = models.DateField(
        null=True,
        blank=True,
        verbose_name='تاریخ بستن',
    )

    notes = models.TextField(blank=True, verbose_name='یادداشت')

    reopen_count = models.PositiveIntegerField(
        default=0, verbose_name='تعداد بازگشایی'
    )
    last_reopened_at = models.DateTimeField(
        null=True, blank=True, verbose_name='آخرین بازگشایی'
    )
    last_reopen_reason = models.TextField(
        blank=True, verbose_name='دلیل آخرین بازگشایی'
    )

    def __str__(self):
        """Return a short representation of the case."""
        return f'{self.reference} - {self.display_title}'

    @property
    def display_title(self) -> str:
        """Return the title, falling back to the project name."""
        if self.title:
            return self.title

        if self.project_code_id:
            return self.project_code.description or self.project_code.code

        return ''

    def save(self, *args, **kwargs):
        """Generate a reference and the opening date when missing.

        Two concurrent requests can compute the same ``PC-0001`` reference.
        The unique index rejects the loser; regenerate and retry instead of
        returning a 500 to the user.
        """
        generated = not self.reference

        if self.opened_date is None:
            self.opened_date = timezone.localdate()

        if self.status == ProjectCaseStatus.CLOSED.value and self.closed_date is None:
            self.closed_date = timezone.localdate()

        for attempt in range(5):
            if generated:
                self.reference = self.generate_reference()

            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                if not generated or attempt == 4:
                    raise

        return None

    @classmethod
    def generate_reference(cls) -> str:
        """Return the next available ``PC-0001`` style reference."""
        prefix = 'PC-'
        last = (
            cls.objects.filter(reference__startswith=prefix)
            .order_by('-reference')
            .values_list('reference', flat=True)
            .first()
        )

        number = 1

        if last:
            try:
                number = int(last[len(prefix) :]) + 1
            except (TypeError, ValueError):
                number = cls.objects.count() + 1

        while cls.objects.filter(reference=f'{prefix}{number:04d}').exists():
            number += 1

        return f'{prefix}{number:04d}'

    # --- Linked orders ----------------------------------------------------
    def orders_with_role(self, role):
        """Return the transfer orders attached to this case with ``role``."""
        return [
            link.order
            for link in self.order_links.filter(role=role).select_related('order')
        ]

    def role_quantity(self, role) -> Decimal:
        """Total transferred quantity for one role."""
        total = Decimal(0)

        for order in self.orders_with_role(role):
            total += order_quantity(order)

        return total

    # --- Balance ----------------------------------------------------------
    @cached_property
    def outgoing_quantity(self) -> Decimal:
        """Total quantity shipped to the project."""
        return self.role_quantity(CaseOrderRole.OUT.value)

    @cached_property
    def consumed_quantity(self) -> Decimal:
        """Total quantity consumed (installed) on site."""
        return self.role_quantity(CaseOrderRole.CONSUME.value)

    @cached_property
    def returned_quantity(self) -> Decimal:
        """Total quantity sent back to the warehouse."""
        return self.role_quantity(CaseOrderRole.RETURN.value)

    @cached_property
    def balance(self) -> Decimal:
        """Remaining quantity at the project: outgoing - consumed - returned."""
        return (
            self.outgoing_quantity - self.consumed_quantity - self.returned_quantity
        )

    @cached_property
    def is_balanced(self) -> bool:
        """Return True when nothing is left unaccounted at the project site."""
        return self.balance == 0

    @cached_property
    def has_orders(self) -> bool:
        """Return True when at least one transfer order is attached."""
        return self.order_links.exists()

    @cached_property
    def is_open(self) -> bool:
        """Return True while the case has not been closed or cancelled."""
        return self.status in {
            ProjectCaseStatus.OPEN.value,
            ProjectCaseStatus.IN_PROGRESS.value,
            ProjectCaseStatus.AWAITING_APPROVAL.value,
            ProjectCaseStatus.APPROVED.value,
        }

    @cached_property
    def incomplete_orders(self) -> list:
        """Return every attached order which has not been completed yet.

        A case must never be signed off or closed while one of its transfer
        orders is still pending, issued or on hold: the balance would look
        settled even though the stock has not moved yet. Cancelled orders are
        reported here as well, so the user has to detach them explicitly
        instead of silently ignoring their history.
        """
        from order.status_codes import TransferOrderStatus  # noqa: PLC0415

        return [
            link.order
            for link in self.order_links.select_related('order')
            if link.order.status != TransferOrderStatus.COMPLETE.value
        ]

    @cached_property
    def role_totals_by_part(self) -> dict:
        """Return ``{role: {part_id: quantity}}`` from the attached orders.

        The stored ``ProjectCaseLine`` rows are a cache which is refreshed by
        the asynchronous event worker.  Closure decisions must never depend on
        that cache being fresh, otherwise a delayed worker lets a case be
        approved against a stale balance.
        """
        totals = {role: {} for role, _label in CaseOrderRole.choices}

        for link in self.order_links.select_related('order'):
            role_totals = totals[link.role]

            for line in link.order.lines.all():
                quantity = Decimal(line.transferred or 0)

                if quantity == 0:
                    continue

                role_totals[line.part_id] = role_totals.get(
                    line.part_id, Decimal(0)
                ) + quantity

        return totals

    @cached_property
    def balance_by_part(self) -> dict:
        """Return ``{part_id: balance}`` computed straight from the orders."""
        totals = self.role_totals_by_part
        parts = set()

        for role_totals in totals.values():
            parts.update(role_totals.keys())

        return {
            part_id: totals[CaseOrderRole.OUT.value].get(part_id, Decimal(0))
            - totals[CaseOrderRole.CONSUME.value].get(part_id, Decimal(0))
            - totals[CaseOrderRole.RETURN.value].get(part_id, Decimal(0))
            for part_id in parts
        }

    @cached_property
    def has_contractors(self) -> bool:
        """Return True once at least one executor/contractor is assigned."""
        return self.contractors.exists()

    @cached_property
    def unassigned_order_links(self) -> list:
        """Return links which still have no executor/contractor."""
        if not self.has_contractors:
            return []

        return list(
            self.order_links.filter(contractor__isnull=True).select_related('order')
        )

    def contractor_ledger(self) -> dict:
        """Build the per-contractor, per-part sub-ledger of this case."""
        ledger: dict = {}

        def part_entry(contractor_id, part_id):
            bucket = ledger.setdefault(
                contractor_id,
                {
                    'parts': {},
                    'out': Decimal(0),
                    'consume': Decimal(0),
                    'return': Decimal(0),
                    'transfer_in': Decimal(0),
                    'transfer_out': Decimal(0),
                    'planned': Decimal(0),
                },
            )

            return bucket['parts'].setdefault(
                part_id,
                {
                    'out': Decimal(0),
                    'consume': Decimal(0),
                    'return': Decimal(0),
                    'transfer_in': Decimal(0),
                    'transfer_out': Decimal(0),
                    'planned': Decimal(0),
                },
            )

        for link in self.order_links.select_related('order').prefetch_related(
            'order__lines'
        ):
            for line in link.order.lines.all():
                quantity = Decimal(line.transferred or 0)

                if quantity == 0:
                    continue

                entry = part_entry(link.contractor_id, line.part_id)
                entry[link.role] += quantity

        for requirement in self.requirements.all():
            # Requirements without a contractor are the project-wide plan;
            # key 0 keeps them separate from legacy *actual* links (key None).
            entry = part_entry(requirement.contractor_id or 0, requirement.part_id)
            entry['planned'] += Decimal(requirement.planned_quantity or 0)

        for transfer in self.contractor_transfers.all():
            quantity = Decimal(transfer.quantity or 0)

            if quantity == 0:
                continue

            part_entry(transfer.from_contractor_id, transfer.part_id)[
                'transfer_out'
            ] += quantity
            part_entry(transfer.to_contractor_id, transfer.part_id)[
                'transfer_in'
            ] += quantity

        for bucket in ledger.values():
            for entry in bucket['parts'].values():
                entry['delivered'] = entry['out'] + entry['transfer_in']
                entry['returned'] = entry['return'] + entry['transfer_out']
                entry['balance'] = (
                    entry['delivered']
                    - entry['consume']
                    - entry['return']
                    - entry['transfer_out']
                )
                entry['remaining_plan'] = max(
                    entry['planned'] - entry['delivered'], Decimal(0)
                )

            for key in (
                'out',
                'consume',
                'return',
                'transfer_in',
                'transfer_out',
                'planned',
            ):
                bucket['total_' + key] = sum(
                    (entry[key] for entry in bucket['parts'].values()), Decimal(0)
                )

            bucket['total_delivered'] = (
                bucket['total_out'] + bucket['total_transfer_in']
            )
            bucket['total_returned'] = (
                bucket['total_return'] + bucket['total_transfer_out']
            )
            bucket['total_balance'] = (
                bucket['total_delivered']
                - bucket['total_consume']
                - bucket['total_return']
                - bucket['total_transfer_out']
            )
            bucket['total_remaining_plan'] = max(
                bucket['total_planned'] - bucket['total_delivered'], Decimal(0)
            )

        return ledger

    @cached_property
    def contractor_negative_balances(self) -> list:
        """Return per-contractor/part rows whose sub-ledger is below zero.

        A negative sub-ledger means consumption, return-to-warehouse or an
        outgoing inter-contractor transfer was booked against more material
        than that executor actually received. The project total may still look
        balanced (another executor can be positive by the same amount), so this
        has to be checked separately before approval/closing.
        """
        if not self.has_contractors:
            return []

        from part.models import Part  # noqa: PLC0415

        ledger = self.contractor_ledger()
        contractors = {
            item.pk: item for item in self.contractors.select_related('company')
        }
        part_ids = {
            part_id
            for contractor_id, bucket in ledger.items()
            if contractor_id in contractors
            for part_id, entry in bucket.get('parts', {}).items()
            if entry['balance'] < 0
        }
        parts = Part.objects.in_bulk(list(part_ids))
        rows = []

        for contractor_id, contractor in contractors.items():
            bucket = ledger.get(contractor_id, {})

            for part_id, entry in sorted(bucket.get('parts', {}).items()):
                if entry['balance'] >= 0:
                    continue

                part = parts.get(part_id)
                rows.append({
                    'contractor': contractor_id,
                    'contractor_name': contractor.display_name,
                    'part': part_id,
                    'part_name': part.full_name if part is not None else str(part_id),
                    'balance': entry['balance'],
                })

        return rows

    @cached_property
    def stock_by_part(self) -> dict:
        """Return the *physical* stock quantity of every case part on site."""
        if not self.location_id:
            return {}

        from django.db.models import Sum  # noqa: PLC0415
        from stock.models import StockItem  # noqa: PLC0415

        rows = (
            StockItem.objects.filter(
                location_id=self.location_id,
                part_id__in=list(self.balance_by_part.keys()),
            )
            .values('part_id')
            .annotate(total=Sum('quantity'))
        )

        return {
            row['part_id']: Decimal(row['total'] or 0).quantize(Decimal('0.001'))
            for row in rows
        }

    @cached_property
    def stock_mismatches(self) -> dict:
        """Return ``{part_id: (ledger, physical)}`` where they disagree."""
        if not self.location_id:
            return {}

        mismatches = {}

        for part_id in set(self.balance_by_part) | set(self.stock_by_part):
            ledger = Decimal(self.balance_by_part.get(part_id, 0)).quantize(
                Decimal('0.001')
            )
            physical = Decimal(self.stock_by_part.get(part_id, 0)).quantize(
                Decimal('0.001')
            )

            if ledger != physical:
                mismatches[part_id] = (ledger, physical)

        return mismatches

    @cached_property
    def mixed_units(self) -> bool:
        """Return True when the case mixes parts with different units."""
        from part.models import Part  # noqa: PLC0415

        parts = Part.objects.in_bulk(list(self.balance_by_part.keys()))

        # An empty unit is *not* compatible with a real unit: "10 pieces" and
        # "100 metres" must never be presented as one homogeneous balance.
        units = {(part.units or '').strip() for part in parts.values()}

        return len(units) > 1

    def balance_snapshot(self) -> dict:
        """Return a stable, JSON-safe snapshot of the per-part balance."""
        return {
            str(part_id): f'{Decimal(quantity):.3f}'
            for part_id, quantity in sorted(self.balance_by_part.items())
            if quantity != 0
        }

    def snapshot_valid(self, approval) -> bool:
        """Return True if *approval* still describes the current balance.

        New approvals store the per-part balance; old approvals only stored the
        aggregate, so they keep the legacy aggregate comparison.
        """
        stored = getattr(approval, 'lines_snapshot', None) or {}

        if stored:
            return {str(key): f'{Decimal(value):.3f}' for key, value in stored.items()} == self.balance_snapshot()

        return Decimal(approval.balance_at_approval) == self.balance

    @cached_property
    def has_cross_part_imbalance(self) -> bool:
        """Return True when part-level balances cancel each other out.

        The aggregate balance is only meaningful when the parts are
        interchangeable.  A case can show ``balance == 0`` while one part has
        +10 and another has -10 (for example because an outgoing order is
        missing while an unrelated consume order was attached).  Closing such a
        case would rubber-stamp a stock discrepancy, so it is blocked.
        """
        values = [value for value in self.balance_by_part.values() if value != 0]

        return any(value > 0 for value in values) and any(value < 0 for value in values)

    @cached_property
    def latest_approval(self):
        """Return the most recent inspector approval, if any."""
        return self.approvals.order_by('-pk').first()

    @cached_property
    def is_approval_valid(self) -> bool:
        """Return True when the balance has not changed since it was approved.

        An inspector signs off a *specific* figure. If another transfer order is
        completed afterwards the balance moves, and the earlier signature no
        longer describes reality - so it expires instead of silently covering the
        new figure. This is what makes the approval meaningful rather than a
        one-off rubber stamp.
        """
        approval = self.latest_approval

        if approval is None:
            return False

        if not self.snapshot_valid(approval):
            return False

        if self.stock_mismatches and not approval.accepted_mismatch:
            return False

        return True

    @property
    def derived_status(self) -> str:
        """Return the state implied by the attached orders and approvals.

        The stored status only wins for terminal states (closed / cancelled);
        everything else is derived so the UI never lags behind the stock ledger.
        """
        if self.status in {
            ProjectCaseStatus.CLOSED.value,
            ProjectCaseStatus.CANCELLED.value,
        }:
            return self.status

        if not self.has_orders:
            return ProjectCaseStatus.OPEN.value

        # Pending / issued / on-hold / cancelled orders mean the stock ledger is
        # still moving; the case cannot be presented as settled.
        if self.incomplete_orders:
            return ProjectCaseStatus.IN_PROGRESS.value

        if self.is_approval_valid:
            # Reopening a closed case means it is being worked on again. The
            # old signature remains usable for closing (the audit trail is not
            # thrown away), but the case must not present itself as approved
            # until the inspector signs the new balance.
            if (
                self.last_reopened_at
                and self.latest_approval
                and self.last_reopened_at > self.latest_approval.approved_at
            ):
                return ProjectCaseStatus.IN_PROGRESS.value

            return ProjectCaseStatus.APPROVED.value

        # Nothing is left at the project: the only thing missing is the
        # inspector's signature.  A part-level +N / -N cancellation is *not*
        # settled - it hides a missing or mis-linked order.
        if self.balance == 0 and not self.has_cross_part_imbalance:
            return ProjectCaseStatus.AWAITING_APPROVAL.value

        # Stock left the warehouse and/or came back, but the books do not
        # balance yet: the case is still running.
        return ProjectCaseStatus.IN_PROGRESS.value

    @cached_property
    def latest_final_approval(self):
        """Return the most recent administrator final approval, if any."""
        return self.final_approvals.order_by('-pk').first()

    @cached_property
    def is_final_approval_valid(self) -> bool:
        """Return True when the *final* balance approval still matches reality.

        An administrator signs off a specific figure. If anything changes
        afterwards (another order completes, stock moves), the signature is
        stale and closing must be re-signed.
        """
        approval = self.latest_final_approval

        if approval is None:
            return False

        return self.snapshot_valid(approval)

    @cached_property
    def can_close(self) -> bool:
        """Return True when the case may be closed.

        Closing requires *all* of:

        * a valid project-inspector approval of the current difference, and
        * the administrator's final sign-off on the final balance,

        so closing is a two-person audit, not a rubber stamp.
        """
        return (
            self.has_orders
            and self.location_id is not None
            and not self.incomplete_orders
            and not self.unassigned_order_links
            and not self.contractor_negative_balances
            and not self.has_cross_part_imbalance
            and self.is_approval_valid
            and self.is_final_approval_valid
        )

    @property
    def blockers(self) -> list:
        """Return the reasons why the case cannot be closed yet (Persian)."""
        reasons = []

        if not self.has_orders:
            reasons.append('هیچ حواله‌ای به پرونده متصل نشده است.')

        if self.location_id is None:
            reasons.append(
                'محل انبار پروژه تعیین نشده است؛ بدون آن، مبدأ/مقصد حواله‌ها و '
                'موجودی واقعی قابل تطبیق نیست.'
            )

        incomplete = self.incomplete_orders

        if incomplete:
            reasons.append(
                'این حواله‌ها هنوز تکمیل نشده‌اند: {}. تا زمانی که کالا واقعاً '
                'جابه‌جا نشود، تراز پرونده قابل تأیید و بستن نیست.'.format(
                    '، '.join(order.reference for order in incomplete)
                )
            )

        if self.unassigned_order_links:
            reasons.append(
                'برای این حواله‌ها مجری تعیین نشده است: {}. چون پرونده '
                'چند مجری دارد، هر حواله باید به یکی از آن‌ها نسبت داده شود.'.format(
                    '، '.join(
                        link.order.reference for link in self.unassigned_order_links
                    )
                )
            )

        negative_contractor_balances = self.contractor_negative_balances

        if negative_contractor_balances:
            detail = '، '.join(
                '{} / {}: {}'.format(
                    row['contractor_name'], row['part_name'], row['balance']
                )
                for row in negative_contractor_balances
            )
            reasons.append(
                'تراز حساب بعضی مجریان منفی است ({}). یعنی مصرف، برگشت یا '
                'انتقال خروجی بیش از کالای تحویل‌شده به آن مجری ثبت شده است؛ '
                'ابتدا حواله یا انتقال را اصلاح کنید.'.format(detail)
            )

        if self.has_cross_part_imbalance:
            from part.models import Part  # noqa: PLC0415

            parts = Part.objects.in_bulk(list(self.balance_by_part.keys()))
            detail = '، '.join(
                '{}: {}'.format(
                    parts[part_id].full_name if part_id in parts else part_id,
                    quantity,
                )
                for part_id, quantity in self.balance_by_part.items()
                if quantity != 0
            )
            reasons.append(
                'تراز اقلام با هم هم‌خوان نیست ({}): بعضی اقلام مثبت و بعضی '
                'منفی‌اند. این یعنی یک حوالهٔ خروج/برگشت به پرونده وصل نشده '
                'است؛ صفر شدن جمع کل نباید این مغایرت را پنهان کند.'.format(detail)
            )

        if self.stock_mismatches:
            approval = self.latest_approval

            if approval is None or not approval.accepted_mismatch:
                from part.models import Part  # noqa: PLC0415

                parts = Part.objects.in_bulk(list(self.stock_mismatches.keys()))
                detail = '، '.join(
                    '{}: تراز {} / موجودی {}'.format(
                        parts[part_id].full_name if part_id in parts else part_id,
                        ledger,
                        physical,
                    )
                    for part_id, (ledger, physical) in self.stock_mismatches.items()
                )
                reasons.append(
                    'موجودی واقعی محل پروژه با تراز پرونده نمی‌خواند ({}). '
                    'این مغایرت باید بررسی و توسط بازرس با «تأیید با باقی‌مانده» '
                    'پذیرفته شود.'.format(detail)
                )

        if not self.is_approval_valid:
            approval = self.latest_approval

            if approval is None:
                reasons.append('تراز پروژه هنوز توسط بازرس تأیید نشده است.')
            else:
                reasons.append(
                    'تأیید بازرس برای تراز {} ثبت شده بود، ولی تراز فعلی {} است؛ '
                    'تأیید باید تکرار شود.'.format(approval.balance_at_approval, self.balance)
                )

        final_blocker = self.final_approval_blocker

        if final_blocker:
            reasons.append(final_blocker)

        return reasons

    @property
    def final_approval_blocker(self) -> str | None:
        """Return the Persian blocker for the admin final approval, if any."""
        if self.is_final_approval_valid:
            return None

        approval = self.latest_final_approval

        if approval is None:
            return 'تراز نهایی توسط مدیر سیستم تأیید نشده است.'

        return (
            'تأیید نهایی مدیر برای تراز {} ثبت شده بود، ولی تراز فعلی {} است؛ '
            'مدیر باید دوباره تأیید کند.'.format(
                approval.balance_at_approval, self.balance
            )
        )


class ProjectContractor(InvenTree.models.InvenTreeModel):
    """A project executor (company or team) assigned to one project case.

    The historical model name is retained so existing migrations and foreign
    keys stay intact; user-facing semantics are "executor" (مجری).
    """

    class Meta:
        """Metaclass options."""

        verbose_name = 'مجری پرونده'
        verbose_name_plural = 'مجریان پرونده'
        ordering = ['-is_primary', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['case', 'company', 'name'],
                name='lad_project_unique_contractor',
            ),
            models.UniqueConstraint(
                fields=['case'],
                condition=models.Q(is_primary=True),
                name='lad_project_single_primary_contractor',
            ),
        ]

    @staticmethod
    def get_api_url():
        """Return the API URL for project contractors."""
        return '/plugin/lad-project/api/contractor/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='contractors',
        verbose_name='پرونده',
    )
    company = models.ForeignKey(
        'company.Company',
        on_delete=models.PROTECT,
        related_name='project_contractor_assignments',
        verbose_name='مجری',
        help_text='شرکت طرف قرارداد؛ چند تیم از یک شرکت می‌توانند ثبت شوند',
    )
    name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='مجری / تیم',
        help_text='اگر خالی بماند نام شرکت مجری استفاده می‌شود',
    )
    contact_name = models.CharField(
        max_length=150, blank=True, verbose_name='نام رابط'
    )
    phone = models.CharField(max_length=64, blank=True, verbose_name='تلفن')
    notes = models.TextField(blank=True, verbose_name='یادداشت')
    is_primary = models.BooleanField(
        default=False,
        verbose_name='مجری اصلی',
        help_text='مجری اصلی پروژه؛ فقط یکی از مجریان می‌تواند اصلی باشد',
    )
    active = models.BooleanField(default=True, verbose_name='فعال')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    def __str__(self):
        """Return a short representation of the assignment."""
        return f'{self.case.reference} - {self.display_name}'

    @property
    def display_name(self) -> str:
        """Return the executor name, falling back to the company name."""
        return self.name or (self.company.name if self.company_id else '')

    def save(self, *args, **kwargs):
        """Normalise the name and keep exactly one primary contractor."""
        if not self.name and self.company_id:
            self.name = self.company.name

        if self.is_primary:
            with transaction.atomic():
                type(self).objects.filter(case_id=self.case_id).exclude(
                    pk=self.pk
                ).update(is_primary=False)
                super().save(*args, **kwargs)
            return

        super().save(*args, **kwargs)

    def clean(self):
        """Validate the assignment before it is written."""
        super().clean()

        if not self.company_id:
            raise ValidationError({'company': 'انتخاب شرکت مجری الزامی است.'})

        if self.is_primary and not self.active:
            raise ValidationError(
                {'is_primary': 'مجری غیرفعال نمی‌تواند مجری اصلی پرونده باشد.'}
            )

        if self.case_id and self.company_id and not self.name:
            self.name = self.company.name

    def validate_constraints(self, exclude=None):
        """Validate constraints, except the single-primary partial guard.

        ``save()`` demotes the previous primary inside the same transaction, so
        the in-memory row legitimately conflicts with the partial unique
        constraint before it is written.  Validating that constraint here would
        make promoting an existing contractor impossible (the UI's «اصلی»
        action would fail); the database constraint remains the final guard.
        """
        constraints = self.get_constraints()
        using = router.db_for_write(type(self), instance=self)
        errors = {}

        for model_class, model_constraints in constraints:
            for constraint in model_constraints:
                if constraint.name == 'lad_project_single_primary_contractor':
                    continue

                try:
                    constraint.validate(
                        model_class, self, exclude=exclude, using=using
                    )
                except ValidationError as exc:
                    if getattr(exc, 'code', None) == 'unique' and len(
                        constraint.fields
                    ) == 1:
                        errors.setdefault(constraint.fields[0], []).append(exc)
                    else:
                        errors = exc.update_error_dict(errors)

        if errors:
            raise ValidationError(errors)


class ProjectCaseRequirement(InvenTree.models.InvenTreeModel):
    """Planned quantity of a part for a project case and executor."""

    class Meta:
        """Metaclass options."""

        verbose_name = 'قلم برنامهٔ تحویل پروژه'
        verbose_name_plural = 'اقلام برنامهٔ تحویل پروژه'
        ordering = ['pk']
        constraints = [
            models.UniqueConstraint(
                fields=['case', 'contractor', 'part'],
                name='lad_project_unique_requirement',
            )
        ]

    @staticmethod
    def get_api_url():
        """Return the API URL for project requirements."""
        return '/plugin/lad-project/api/requirement/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='requirements',
        verbose_name='پرونده',
    )
    contractor = models.ForeignKey(
        ProjectContractor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='requirements',
        verbose_name='مجری',
        help_text='اگر خالی بماند، برنامه در سطح کل پروژه است',
    )
    part = models.ForeignKey(
        'part.Part',
        on_delete=models.PROTECT,
        related_name='project_case_requirements',
        verbose_name='قطعه',
    )
    planned_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=0,
        verbose_name='مقدار برنامه‌ریزی‌شده',
    )
    note = models.TextField(blank=True, verbose_name='یادداشت')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    def __str__(self):
        """Return a short representation of the requirement."""
        return f'{self.case.reference} - {self.part} ({self.planned_quantity})'

    def clean(self):
        """Validate quantities and the contractor/case relationship."""
        super().clean()

        if self.planned_quantity is None or self.planned_quantity <= 0:
            raise ValidationError(
                {'planned_quantity': 'مقدار برنامه‌ریزی‌شده باید بزرگ‌تر از صفر باشد.'}
            )

        if self.contractor_id and self.case_id:
            if self.contractor.case_id != self.case_id:
                raise ValidationError(
                    {'contractor': 'مجری انتخاب‌شده به این پرونده تعلق ندارد.'}
                )


class ProjectContractorTransfer(InvenTree.models.InvenTreeModel):
    """Book transfer of material from one project executor to another."""

    class Meta:
        """Metaclass options."""

        verbose_name = 'انتقال بین مجریان پروژه'
        verbose_name_plural = 'انتقال‌های بین مجریان پروژه'
        ordering = ['-pk']

    @staticmethod
    def get_api_url():
        """Return the API URL for inter-contractor transfers."""
        return '/plugin/lad-project/api/contractor-transfer/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='contractor_transfers',
        verbose_name='پرونده',
    )
    from_contractor = models.ForeignKey(
        ProjectContractor,
        on_delete=models.PROTECT,
        related_name='transfers_out',
        verbose_name='از مجری',
    )
    to_contractor = models.ForeignKey(
        ProjectContractor,
        on_delete=models.PROTECT,
        related_name='transfers_in',
        verbose_name='به مجری',
    )
    part = models.ForeignKey(
        'part.Part',
        on_delete=models.PROTECT,
        related_name='project_contractor_transfers',
        verbose_name='قطعه',
    )
    quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=0,
        verbose_name='مقدار',
    )
    transfer_date = models.DateField(
        default=timezone.localdate,
        verbose_name='تاریخ انتقال',
    )
    reference = models.CharField(
        max_length=100, blank=True, verbose_name='شمارهٔ سند/صورت‌جلسه'
    )
    note = models.TextField(blank=True, verbose_name='توضیح')
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='project_contractor_transfers',
        verbose_name='ثبت‌کننده',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    def __str__(self):
        """Return a short representation of the transfer."""
        return (
            f'{self.case.reference} - {self.from_contractor} → '
            f'{self.to_contractor} ({self.quantity})'
        )

    def clean(self):
        """Validate the two sides of the transfer."""
        super().clean()

        if not self.quantity or self.quantity <= 0:
            raise ValidationError({'quantity': 'مقدار انتقال باید بزرگ‌تر از صفر باشد.'})

        if self.from_contractor_id == self.to_contractor_id:
            raise ValidationError(
                {'to_contractor': 'مجری مبدأ و مقصد باید متفاوت باشند.'}
            )

        for field, label in (
            ('from_contractor', 'مبدأ'),
            ('to_contractor', 'مقصد'),
        ):
            contractor = getattr(self, field, None)

            if contractor is not None and contractor.case_id != self.case_id:
                raise ValidationError(
                    {field: f'مجری {label} به این پرونده تعلق ندارد.'}
                )


class ContractorSite(InvenTree.models.InvenTreeModel):
    """The stock location where one contractor receives goods.

    A transfer order can only point at a ``StockLocation``, so the contractor
    becomes a *destination* by binding their workshop location to the company:

        destination of the transfer order  →  ContractorSite  →  company

    The binding is global (one workshop belongs to one contractor company) and
    is what lets a project case answer "which contractor did this order go to?"
    straight from the order, without a manual choice.
    """

    class Meta:
        """Metaclass options."""

        verbose_name = 'کارگاه پیمانکار (مقصد حواله)'
        verbose_name_plural = 'کارگاه‌های پیمانکاران'
        ordering = ['company__name', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['location'], name='lad_project_unique_contractor_site'
            )
        ]

    @staticmethod
    def get_api_url():
        """Return the API URL for contractor sites."""
        return '/plugin/lad-project/api/contractor-site/'

    company = models.ForeignKey(
        'company.Company',
        on_delete=models.PROTECT,
        related_name='contractor_sites',
        verbose_name='پیمانکار (شرکت)',
        help_text='شرکتی که کالا را در این کارگاه تحویل می‌گیرد',
    )

    location = models.OneToOneField(
        'stock.StockLocation',
        on_delete=models.PROTECT,
        related_name='contractor_site',
        verbose_name='محل کارگاه',
        help_text='همان محلی که در «مقصد» حوالهٔ انتقال انتخاب می‌شود',
    )

    name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='نام کارگاه',
        help_text='اگر خالی بماند نام شرکت استفاده می‌شود',
    )

    active = models.BooleanField(default=True, verbose_name='فعال')

    notes = models.TextField(blank=True, verbose_name='یادداشت')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    def __str__(self):
        """Return a short representation of the workshop."""
        return f'{self.display_name} ({self.location.name})'

    @property
    def display_name(self) -> str:
        """Return the workshop name, falling back to the company name."""
        return self.name or (self.company.name if self.company_id else '')

    def save(self, *args, **kwargs):
        """Default the workshop name to the contractor company name."""
        if not self.name and self.company_id:
            self.name = self.company.name

        super().save(*args, **kwargs)


def contractor_site_for_location(location):
    """Return the contractor workshop a stock location belongs to.

    Walks up the location tree, so goods parked in a sub-shelf of the workshop
    (``کارگاه پیمانکار / پیمانکار الف / قفسه ۲``) still resolve to the
    contractor. Returns ``None`` when the location is not a contractor workshop.
    """
    node = location
    depth = 0

    # A location tree is shallow; the guard only protects against a cycle in
    # hand-edited data.
    while node is not None and depth < 32:
        site = getattr(node, 'contractor_site', None)

        if site is not None and site.active:
            return site

        node = node.parent
        depth += 1

    return None


class ProjectOrderParty(InvenTree.models.InvenTreeModel):
    """Contractor (executor) and recipient typed on a transfer order itself.

    The names belong to the *order*, not to the case link: they are entered
    while the order is created, before (or without) attaching it to a project
    case, and they are what the project-case Excel report prints in the
    «پیمانکار (مجری)» and «تحویل گیرنده» columns.

    ``ProjectCaseOrder.contractor`` stays the accounting assignment inside a
    case; ``contractor_name`` here is the human-readable contractor that the
    warehouse clerk writes on the order.
    """

    class Meta:
        """Metaclass options."""

        verbose_name = 'پیمانکار و تحویل گیرندهٔ حواله'
        verbose_name_plural = 'پیمانکاران و تحویل گیرندگان حواله'
        ordering = ['pk']

    @staticmethod
    def get_api_url():
        """Return the API URL for order party records."""
        return '/plugin/lad-project/api/order-party/'

    order = models.OneToOneField(
        'order.TransferOrder',
        on_delete=models.CASCADE,
        related_name='project_party',
        verbose_name='حواله',
    )

    contractor_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='نام پیمانکار (مجری)',
        help_text='پیمانکار یا مجری‌ای که این حواله برای او صادر می‌شود',
    )

    recipient_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='نام تحویل گیرنده',
        help_text='شخص یا تیمی که کالا را در پروژه تحویل می‌گیرد',
    )

    updated_at = models.DateTimeField(auto_now=True, verbose_name='زمان ویرایش')

    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='project_order_parties',
        verbose_name='ثبت‌کننده',
    )

    def __str__(self):
        """Return a short representation of the party record."""
        return (
            f'{self.order.reference}: {self.contractor_name or "بدون مجری"} → '
            f'{self.recipient_name or "بدون تحویل گیرنده"}'
        )


class ProjectCaseOrder(InvenTree.models.InvenTreeModel):
    """Links a transfer order to a project case, in one of three roles."""

    class Meta:
        """Metaclass options."""

        verbose_name = 'حوالهٔ پروندهٔ پروژه'
        verbose_name_plural = 'حواله‌های پروندهٔ پروژه'
        ordering = ['pk']
        constraints = [
            models.UniqueConstraint(
                fields=['order'], name='lad_project_unique_order_per_case'
            )
        ]

    @staticmethod
    def get_api_url():
        """Return the API URL for case order links."""
        return '/plugin/lad-project/api/order-link/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='order_links',
        verbose_name='پرونده',
    )

    order = models.ForeignKey(
        'order.TransferOrder',
        on_delete=models.CASCADE,
        related_name='project_case_links',
        verbose_name='حواله',
    )

    role = models.CharField(
        max_length=16,
        choices=CaseOrderRole.choices,
        verbose_name='نقش',
        help_text='این حواله خروج است، مصرف، یا برگشت',
    )

    contractor = models.ForeignKey(
        ProjectContractor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_links',
        verbose_name='مجری',
        help_text='تحویل‌گیرنده یا برگشت‌دهندهٔ این حواله در پروژه',
    )

    def clean(self):
        """Keep the link and its contractor inside the same case."""
        super().clean()

        if self.contractor_id and self.case_id:
            if self.contractor.case_id != self.case_id:
                raise ValidationError(
                    {'contractor': 'مجری انتخاب‌شده به این پرونده تعلق ندارد.'}
                )

    def __str__(self):
        """Return a short representation of the link."""
        return f'{self.case.reference} - {self.order.reference} ({self.get_role_display()})'


class ProjectCaseLine(InvenTree.models.InvenTreeModel):
    """Per-part balance of a project case."""

    class Meta:
        """Metaclass options."""

        verbose_name = 'ردیف پروندهٔ پروژه'
        verbose_name_plural = 'ردیف‌های پروندهٔ پروژه'
        ordering = ['pk']
        unique_together = [('case', 'part')]

    @staticmethod
    def get_api_url():
        """Return the API URL for case lines."""
        return '/plugin/lad-project/api/line/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='lines',
        verbose_name='پرونده',
    )

    part = models.ForeignKey(
        'part.Part',
        on_delete=models.PROTECT,
        related_name='project_case_lines',
        verbose_name='قطعه',
    )

    outgoing = models.DecimalField(
        max_digits=15, decimal_places=3, default=0, verbose_name='خروج'
    )

    consumed = models.DecimalField(
        max_digits=15, decimal_places=3, default=0, verbose_name='مصرف'
    )

    returned = models.DecimalField(
        max_digits=15, decimal_places=3, default=0, verbose_name='برگشت'
    )

    def __str__(self):
        """Return a short representation of the line."""
        return f'{self.case.reference} - {self.part}'

    @property
    def balance(self):
        """Remaining quantity of this part at the project."""
        return self.outgoing - self.consumed - self.returned


class CaseApproval(InvenTree.models.InvenTreeModel):
    """A project inspector's approval of the case balance.

    Closing a case requires one of these. The balance at the moment of approval
    is stored, so an audit later shows exactly what the inspector signed off -
    including a non-zero remainder, if that is what was agreed.
    """

    class Meta:
        """Metaclass options."""

        verbose_name = 'تأیید بازرس پروژه'
        verbose_name_plural = 'تأییدهای بازرس پروژه'
        ordering = ['-pk']

    @staticmethod
    def get_api_url():
        """Return the API URL for case approvals."""
        return '/plugin/lad-project/api/approval/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='approvals',
        verbose_name='پرونده',
    )

    approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='project_case_approvals',
        verbose_name='تأییدکننده',
    )

    approved_at = models.DateTimeField(default=timezone.now, verbose_name='زمان تأیید')

    balance_at_approval = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=0,
        verbose_name='تراز در زمان تأیید',
        help_text='مقدار باقی‌مانده‌ای که بازرس تأیید کرده است',
    )

    note = models.TextField(blank=True, verbose_name='توضیح بازرس')

    #: Per-part balance at the moment of approval. ``{part_id: "12.000"}``
    lines_snapshot = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='تراز اقلام در زمان تأیید',
    )

    #: True when the inspector explicitly accepted a stock/ledger difference
    accepted_mismatch = models.BooleanField(
        default=False,
        verbose_name='پذیرش مغایرت موجودی',
    )

    def __str__(self):
        """Return a short representation of the approval."""
        return f'{self.case.reference} - {self.approved_by} ({self.balance_at_approval})'


class FinalBalanceApproval(InvenTree.models.InvenTreeModel):
    """The system administrator's final sign-off on the case balance.

    The project inspector confirms the *difference* at the site (possibly with
    a non-zero remainder).  The administrator then signs off the *final*
    balance - whether it ends up positive (unreturned material), negative
    (shortage), or zero - and that is the last gate before the case closes.
    """

    class Meta:
        """Metaclass options."""

        verbose_name = 'تأیید نهایی بستن پروژه'
        verbose_name_plural = 'تأییدهای نهایی بستن پروژه'
        ordering = ['-pk']

    @staticmethod
    def get_api_url():
        """Return the API URL for final approvals."""
        return '/plugin/lad-project/api/final-approval/'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='final_approvals',
        verbose_name='پرونده',
    )

    approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='final_case_approvals',
        verbose_name='تأییدکننده',
        help_text='تأییدکننده باید مدیر سیستم باشد',
    )

    balance_at_approval = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=0,
        verbose_name='تراز نهایی در زمان تأیید',
        help_text='تراز نهایی (مثبت یا منفی) که مدیر سیستم تأیید کرده است',
    )

    approved_at = models.DateTimeField(
        default=timezone.now, verbose_name='زمان تأیید'
    )

    note = models.TextField(blank=True, verbose_name='توضیح مدیر')

    lines_snapshot = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='تراز اقلام در زمان تأیید نهایی',
    )

    def __str__(self):
        """Return a short representation of the approval."""
        return f'{self.case.reference} - {self.approved_by} ({self.balance_at_approval})'


class CaseReport(InvenTree.models.MetadataMixin, InvenTree.models.InvenTreeModel):
    """A project inspector's inspection report for a case."""

    class Meta:
        """Metaclass options."""

        verbose_name = 'گزارش بازرس'
        verbose_name_plural = 'گزارش‌های بازرس'
        ordering = ['-report_date', '-pk']

    @staticmethod
    def get_api_url():
        """Return the API URL for inspection reports."""
        return '/plugin/lad-project/api/report/'

    class Result(models.TextChoices):
        """Overall outcome of the inspection."""

        APPROVED = 'approved', 'تأیید کامل'
        PARTIAL = 'partial', 'تأیید جزئی'
        REJECTED = 'rejected', 'رد شده'

    case = models.ForeignKey(
        ProjectCase,
        on_delete=models.CASCADE,
        related_name='reports',
        verbose_name='پرونده',
    )

    order = models.ForeignKey(
        'order.TransferOrder',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='case_reports',
        verbose_name='حوالهٔ مصرف',
        help_text='اگر ثبت شود، این گزارش فقط همان حوالهٔ مصرف را پوشش می‌دهد',
    )

    report_number = models.CharField(
        max_length=64, blank=True, verbose_name='شمارهٔ گزارش'
    )

    report_date = models.DateField(verbose_name='تاریخ بازدید')

    inspector = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='project_case_reports',
        verbose_name='بازرس',
        help_text='اگر خالی بماند بازرس پرونده ثبت می‌شود',
    )

    inspector_name = models.CharField(
        max_length=150, blank=True, verbose_name='نام بازرس'
    )

    result = models.CharField(
        max_length=16,
        default=Result.APPROVED.value,
        choices=Result.choices,
        verbose_name='نتیجه',
    )

    verified_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=0,
        verbose_name='مقدار تأییدشده',
    )

    rejected_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=0,
        verbose_name='مقدار ردشده',
    )

    comment = models.TextField(blank=True, verbose_name='توضیحات')

    def __str__(self):
        """Return a short representation of the report."""
        return f'{self.case.reference} - {self.report_date} ({self.reporter_name})'

    @property
    def reporter_name(self) -> str:
        """Return the display name of whoever filed the report."""
        if self.inspector_name:
            return self.inspector_name

        if self.inspector_id:
            return self.inspector.get_full_name() or self.inspector.username

        return '—'

    @classmethod
    def generate_report_number(cls, case, exclude_pk=None) -> str:
        """Return the next ``IR-0001`` style number for this case."""
        siblings = cls.objects.filter(case=case)

        if exclude_pk:
            siblings = siblings.exclude(pk=exclude_pk)

        count = siblings.count() + 1

        while siblings.filter(report_number=f'IR-{count:04d}').exists():
            count += 1

        return f'IR-{count:04d}'

    def save(self, *args, **kwargs):
        """Assign a report number and date when they were not supplied."""
        if not self.report_date:
            self.report_date = timezone.localdate()

        if not self.report_number:
            self.report_number = self.generate_report_number(
                self.case, exclude_pk=self.pk
            )

        return super().save(*args, **kwargs)
