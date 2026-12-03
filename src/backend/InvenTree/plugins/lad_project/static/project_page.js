/**
 * Project Cases dashboard page.
 *
 * Registered as a plug-in `route` UI feature, so it is mounted at
 * `/plugin/lad-project/cases` inside the InvenTree single page app.
 *
 * The export is a React component which receives the standard plug-in context
 * (api client, navigate, user, ...).
 *
 * Colour rules: never hard-code a colour. Everything is expressed through
 * Mantine CSS variables so the page follows the light/dark scheme of the host.
 */

const SLUG = 'lad-project';
const BASE = `/plugin/${SLUG}/api`;

const STATUS_COLORS = {
  open: 'var(--mantine-color-dimmed)',
  in_progress: 'var(--mantine-color-orange-6)',
  awaiting_approval: 'var(--mantine-color-yellow-6)',
  approved: 'var(--mantine-color-teal-6)',
  closed: 'var(--mantine-color-green-6)',
  cancelled: 'var(--mantine-color-red-6)'
};

const STATUS_OPTIONS = [
  ['', 'همه'],
  ['open', 'باز'],
  ['in_progress', 'در جریان'],
  ['awaiting_approval', 'در انتظار تأیید بازرس'],
  ['approved', 'تأییدشده — آمادهٔ بستن'],
  ['closed', 'بسته'],
  ['cancelled', 'لغو شده']
];

const RESULT_OPTIONS = [
  ['approved', 'تأیید کامل'],
  ['partial', 'تأیید جزئی'],
  ['rejected', 'رد شده']
];

function fa(value) {
  if (value === null || value === undefined || value === '') return '—';
  return String(value);
}

/**
 * Format an ISO date (YYYY-MM-DD) as a Jalali (Persian) date.
 *
 * The whole system runs with the `fa` locale, so Persian users expect
 * ۱۴۰۵/۰۸/۲۹ rather than 2026-11-20.
 */
function faDate(value) {
  if (!value) return '—';

  try {
    return new Date(`${value}T00:00:00`).toLocaleDateString('fa-IR');
  } catch (err) {
    return String(value);
  }
}

/** Format a quantity with Persian digits and no trailing zeros. */
function qty(value) {
  if (value === null || value === undefined) return '—';

  const number = Number(value);

  if (Number.isNaN(number)) return String(value);

  return number.toLocaleString('fa-IR', { maximumFractionDigits: 3 });
}

/**
 * Download an Excel export from a plug-in endpoint.
 * Uses a credentialed fetch so the InvenTree session cookie is used and the
 * browser downloads the file without navigating away from the SPA.
 */
async function downloadExcel(url, fallbackName) {
  const response = await fetch(url, { credentials: 'include' });

  if (!response.ok) {
    let detail = '';
    try {
      const data = await response.json();
      detail = data?.error ? ` — ${data.error}` : '';
    } catch (err) {
      /* non-JSON error body */
    }
    throw new Error(`خروجی اکسل ناموفق بود (${response.status})${detail}`);
  }

  const disposition = response.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match ? match[1].trim() : fallbackName;
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 4000);
}

export function getFeature(context) {
  // The plug-in loader calls this function inline (not as a React component),
  // so every hook must live inside a real component. Return one.
  return React.createElement(CasesPage, { context });
}

function CasesPage({ context }) {
  const h = React.createElement;
  const { useState, useEffect, useCallback, useMemo } = React;

  const api = context.api;

  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState('');
  const [search, setSearch] = useState('');
  const [selectedPk, setSelectedPk] = useState(null);
  const [selectedPks, setSelectedPks] = useState([]);
  const [lookup, setLookup] = useState({
    projects: [],
    inspectors: [],
    users: [],
    orders: [],
    roles: [],
    companies: [],
    parts: [],
    can_edit: false,
    can_close_case: false,
    can_reopen: false,
    is_inspector: false
  });
  const [creating, setCreating] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [message, setMessage] = useState(null);

  const notify = (text, kind) => {
    setMessage({ text, kind: kind || 'info' });
    window.setTimeout(() => setMessage(null), 6000);
  };

  const loadCases = useCallback(async () => {
    setLoading(true);

    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      if (search) params.search = search;

      const response = await api.get(`${BASE}/case/`, { params });
      const items = response.data.cases || [];

      setCases(items);
      // Drop selections that are no longer visible after filtering.
      setSelectedPks((prev) =>
        prev.filter((pk) => items.some((item) => item.pk === pk))
      );
      setLookup((prev) => ({ ...prev, can_edit: response.data.can_edit }));
      setError(null);
    } catch (err) {
      setError(err?.message || String(err));
    } finally {
      setLoading(false);
    }
  }, [api, statusFilter, search]);

  const loadLookup = useCallback(async () => {
    try {
      const response = await api.get(`${BASE}/lookup/`);
      setLookup(response.data);
    } catch (err) {
      /* lookup is optional */
    }
  }, [api]);

  useEffect(() => {
    loadLookup();
  }, [loadLookup]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  const totals = useMemo(() => {
    let open = 0;
    let unbalanced = 0;

    for (const item of cases) {
      if (item.is_open) open += 1;
      if (item.balance !== 0) unbalanced += 1;
    }

    return { open, unbalanced, total: cases.length };
  }, [cases]);

  const visiblePks = cases.map((item) => item.pk);
  const allVisibleSelected =
    visiblePks.length > 0 && visiblePks.every((pk) => selectedPks.includes(pk));

  const toggleSelected = (pk) => {
    setSelectedPks((prev) =>
      prev.includes(pk) ? prev.filter((value) => value !== pk) : [...prev, pk]
    );
  };

  const toggleSelectAll = () => {
    setSelectedPks(allVisibleSelected ? [] : visiblePks.slice());
  };

  const exportSelected = () => {
    if (selectedPks.length === 0) {
      notify('ابتدا حداقل یک پرونده را انتخاب کنید.', 'error');
      return;
    }

    const query = selectedPks.map((pk) => `case=${pk}`).join('&');
    const fallback =
      selectedPks.length === 1 ? 'project-case.xlsx' : 'project-cases-export.xlsx';

    downloadExcel(`${BASE}/export/?${query}`, fallback)
      .then(() => notify('خروجی اکسل پرونده‌های انتخاب‌شده دانلود شد'))
      .catch((err) => notify(err?.message || 'خطا در خروجی اکسل', 'error'));
  };

  if (selectedPk) {
    return h(CaseDetail, {
      key: `case-${selectedPk}`,
      context,
      pk: selectedPk,
      lookup,
      onBack: () => {
        setSelectedPk(null);
        loadCases();
        loadLookup();
      },
      notify
    });
  }

  return h(
    'div',
    { style: pageStyle, dir: 'rtl' },
    h(
      'div',
      { style: headerStyle },
      h(
        'div',
        null,
        h('h2', { style: { margin: 0 } }, 'پرونده‌های پروژه'),
        h(
          'div',
          { style: { color: 'var(--mantine-color-dimmed)', fontSize: 13, marginTop: 4 } },
          `${qty(totals.total)} پرونده • ${qty(totals.open)} باز • ${qty(
            totals.unbalanced
          )} با تراز باز`
        )
      ),
      h(
        'div',
        { style: { display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' } },
        h(
          'a',
          {
            href: '/rahnama/project-cases/',
            target: '_blank',
            rel: 'noopener',
            style: { ...secondaryButton, textDecoration: 'none' }
          },
          '📖 راهنمای این بخش'
        ),
        h(
          'button',
          {
            type: 'button',
            style: secondaryButton,
            title: 'گزارش تحویل، مصرف، برگشت و انتقال بین مجریان',
            onClick: () => setReportOpen(true)
          },
          '📈 گزارش مجریان'
        ),
        h(
          'button',
          {
            type: 'button',
            style: {
              ...secondaryButton,
              opacity: selectedPks.length ? 1 : 0.55,
              cursor: selectedPks.length ? 'pointer' : 'not-allowed'
            },
            disabled: selectedPks.length === 0,
            title: 'پرونده‌ها را از جدول انتخاب کنید، سپس خروجی بگیرید',
            onClick: exportSelected
          },
          `📊 خروجی اکسل انتخاب‌شده‌ها${
            selectedPks.length ? ` (${selectedPks.length})` : ''
          }`
        ),
        lookup.can_edit
          ? h(
              'button',
              {
                type: 'button',
                style: primaryButton,
                onClick: () => setCreating(true)
              },
              '+ پروندهٔ جدید'
            )
          : null
      )
    ),

    message
      ? h(
          'div',
          {
            style: {
              padding: '8px 12px',
              marginBottom: 12,
              borderRadius: 6,
              background:
                message.kind === 'error'
                  ? 'var(--mantine-color-red-light)'
                  : 'var(--mantine-color-green-light)',
              color:
                message.kind === 'error'
                  ? 'var(--mantine-color-red-light-color)'
                  : 'var(--mantine-color-green-light-color)',
              border: `1px solid ${
                message.kind === 'error'
                  ? 'var(--mantine-color-red-light-color)'
                  : 'var(--mantine-color-green-light-color)'
              }`
            }
          },
          message.text
        )
      : null,

    h(
      'div',
      { style: { display: 'flex', gap: 8, marginBottom: 12, flexWrap: 'wrap' } },
      h(
        'select',
        {
          value: statusFilter,
          onChange: (event) => setStatusFilter(event.target.value),
          style: inputStyle
        },
        STATUS_OPTIONS.map(([value, label]) => h('option', { key: value, value }, label))
      ),
      h('input', {
        type: 'search',
        placeholder: 'جست‌وجوی عنوان یا کد پروژه…',
        value: search,
        onChange: (event) => setSearch(event.target.value),
        style: { ...inputStyle, minWidth: 240 }
      }),
      h('button', { type: 'button', style: secondaryButton, onClick: loadCases }, 'به‌روزرسانی')
    ),

    error
      ? h(
          'div',
          { style: { padding: 12, color: 'var(--mantine-color-red-light-color)' } },
          `خطا: ${error}`
        )
      : null,

    loading
      ? h(
          'div',
          { style: { padding: 24, color: 'var(--mantine-color-dimmed)' } },
          'در حال بارگذاری…'
        )
      : h(
          'table',
          { style: tableStyle },
          h(
            'thead',
            null,
            h(
              'tr',
              null,
              h(
                'th',
                { style: { ...thStyle, width: 36 } },
                h('input', {
                  type: 'checkbox',
                  checked: allVisibleSelected,
                  onChange: toggleSelectAll,
                  title: 'انتخاب همهٔ پرونده‌های نمایش‌داده‌شده',
                  'aria-label': 'انتخاب همه'
                })
              ),
              [
                'کد',
                'پروژه',
                'مجریان',
                'بازرس',
                'وضعیت',
                'خروج',
                'مصرف',
                'برگشت',
                'تراز',
                'حواله',
                'گزارش'
              ].map((title) => h('th', { key: title, style: thStyle }, title))
            )
          ),
          h(
            'tbody',
            null,
            cases.map((item) =>
              h(
                'tr',
                {
                  key: item.pk,
                  style: {
                    cursor: 'pointer',
                    background: selectedPks.includes(item.pk)
                      ? 'var(--mantine-color-default-hover)'
                      : undefined
                  },
                  onClick: () => setSelectedPk(item.pk)
                },
                h(
                  'td',
                  {
                    style: { ...tdStyle, width: 36 },
                    onClick: (event) => event.stopPropagation()
                  },
                  h('input', {
                    type: 'checkbox',
                    checked: selectedPks.includes(item.pk),
                    onChange: () => toggleSelected(item.pk),
                    'aria-label': `انتخاب ${item.reference}`
                  })
                ),
                h('td', { style: tdStyle }, item.reference),
                h(
                  'td',
                  { style: tdStyle },
                  h('div', { style: { fontWeight: 600 } }, item.project_code_label || '—'),
                  h(
                    'div',
                    { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)' } },
                    item.title
                  )
                ),
                h(
                  'td',
                  { style: { ...tdStyle, maxWidth: 220, whiteSpace: 'normal' } },
                  (item.contractor_names || []).length
                    ? (item.contractor_names || []).join('، ')
                    : '—'
                ),
                h('td', { style: tdStyle }, fa(item.inspector_name)),
                h(
                  'td',
                  { style: tdStyle },
                  h(
                    'span',
                    {
                      style: {
                        ...pillStyle,
                        background:
                          STATUS_COLORS[item.status] || 'var(--mantine-color-dimmed)'
                      }
                    },
                    item.status_label
                  )
                ),
                h('td', { style: tdStyle }, qty(item.outgoing)),
                h('td', { style: tdStyle }, qty(item.consumed)),
                h('td', { style: tdStyle }, qty(item.returned)),
                h(
                  'td',
                  {
                    style: {
                      ...tdStyle,
                      fontWeight: 700,
                      color:
                        item.balance === 0
                          ? 'var(--mantine-color-green-6)'
                          : 'var(--mantine-color-orange-6)'
                    }
                  },
                  qty(item.balance)
                ),
                h('td', { style: tdStyle }, qty(item.order_count)),
                h('td', { style: tdStyle }, qty(item.report_count))
              )
            )
          )
        ),

    !loading && cases.length === 0
      ? h(
          'div',
          {
            style: {
              padding: 24,
              color: 'var(--mantine-color-dimmed)',
              textAlign: 'center'
            }
          },
          'هیچ پرونده‌ای ثبت نشده است.'
        )
      : null,

    creating
      ? h(CreateCaseForm, {
          context,
          lookup,
          onClose: () => setCreating(false),
          onCreated: (item) => {
            setCreating(false);
            loadCases();
            setSelectedPk(item.pk);
          },
          notify
        })
      : null,

    reportOpen
      ? h(ContractorReportModal, {
          context,
          lookup,
          cases,
          notify,
          onClose: () => setReportOpen(false)
        })
      : null
  );
}

function ModalBox({ title, onClose, children, width = 760 }) {
  const h = React.createElement;

  return h(
    'div',
    { style: overlayStyle, onClick: onClose },
    h(
      'div',
      {
        style: { ...modalStyle, width, maxWidth: '94vw' },
        onClick: (event) => event.stopPropagation()
      },
      h(
        'div',
        {
          style: {
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 8,
            marginBottom: 12
          }
        },
        h('h3', { style: { margin: 0 } }, title),
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'بستن')
      ),
      children
    )
  );
}

function ContractorReportModal({ context, lookup, cases, notify, onClose }) {
  const h = React.createElement;
  const api = context.api;
  const { useEffect, useMemo, useState } = React;
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [contractor, setContractor] = useState('');
  const [casePk, setCasePk] = useState('');

  const load = async () => {
    setLoading(true);
    const params = new URLSearchParams();

    if (contractor) params.set('contractor', contractor);
    if (casePk) params.set('case', casePk);

    try {
      const response = await api.get(
        BASE + '/report/contractors/?' + params.toString()
      );
      setData(response.data);
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در گزارش مجریان', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [contractor, casePk]);

  const rows = data?.rows || [];
  const contractorOptions = useMemo(() => {
    const map = new Map();
    rows.forEach((row) => {
      if (row.pk) map.set(row.pk, row.display_name);
    });
    return Array.from(map.entries()).map(([pk, name]) => ({ pk, name }));
  }, [rows]);
  const totals = data?.totals || {};
  const contractorChoices = data?.contractor_options?.length
    ? data.contractor_options
    : contractorOptions;

  const exportReport = () => {
    if (!rows.length) {
      notify('داده‌ای برای خروجی وجود ندارد', 'error');
      return;
    }

    const caseIds = Array.from(new Set(rows.map((row) => row.case)));
    const params = new URLSearchParams();
    caseIds.forEach((pk) => params.append('case', pk));
    if (contractor) params.set('contractor', contractor);

    downloadExcel(BASE + '/export/?' + params.toString(), 'executor-report.xlsx')
      .then(() => notify('خروجی گزارش مجریان دانلود شد'))
      .catch((err) => notify(err?.message || 'خطا در خروجی اکسل', 'error'));
  };

  return h(
    ModalBox,
    { title: 'گزارش مجریان', onClose, width: 1100 },
    h(
      'div',
      {
        style: {
          display: 'flex',
          gap: 8,
          flexWrap: 'wrap',
          alignItems: 'end',
          marginBottom: 12
        }
      },
      h(
        'label',
        { style: { fontSize: 12 } },
        'مجری',
        h(
          'select',
          {
            style: { ...inputStyle, display: 'block', minWidth: 180, marginTop: 4 },
            value: contractor,
            onChange: (event) => setContractor(event.target.value)
          },
          h('option', { value: '' }, 'همهٔ مجریان'),
          contractorChoices.map((item) =>
            h('option', { key: item.pk, value: item.pk }, item.name)
          )
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'پرونده',
        h(
          'select',
          {
            style: { ...inputStyle, display: 'block', minWidth: 220, marginTop: 4 },
            value: casePk,
            onChange: (event) => setCasePk(event.target.value)
          },
          h('option', { value: '' }, 'همهٔ پرونده‌ها'),
          (cases || []).map((item) =>
            h('option', { key: item.pk, value: item.pk }, item.reference + ' — ' + item.title)
          )
        )
      ),
      h(
        'button',
        { type: 'button', style: secondaryButton, onClick: load },
        'به‌روزرسانی'
      ),
      h(
        'button',
        { type: 'button', style: primaryButton, onClick: exportReport },
        '📊 خروجی اکسل گزارش'
      )
    ),
    loading
      ? h('div', { style: hintStyle }, 'در حال بارگذاری…')
      : h(
          'div',
          null,
          h(
            'div',
            {
              style: {
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))',
                gap: 6,
                marginBottom: 12
              }
            },
            info('تعداد ردیف', qty(totals.row_count)),
            info('پرونده‌ها', qty(totals.case_count)),
            info('تحویل کل', qty(totals.delivered)),
            info('مصرف', qty(totals.consumed)),
            info('برگشت به انبار', qty(totals.returned)),
            info('انتقال خروجی', qty(totals.transfer_out)),
            info('تراز', qty(totals.balance))
          ),
          h(
            'div',
            { style: { ...tableStyle, maxHeight: 320, overflow: 'auto', marginBottom: 14 } },
            h(
              'table',
              { style: { width: '100%', borderCollapse: 'collapse' } },
              h(
                'thead',
                null,
                h(
                  'tr',
                  null,
                  ['پرونده', 'مجری', 'تحویل کل', 'مصرف', 'برگشت به انبار', 'انتقال خروجی', 'تراز', 'برنامه'].map(
                    (label) => h('th', { key: label, style: thStyle }, label)
                  )
                )
              ),
              h(
                'tbody',
                null,
                rows.map((row) =>
                  h(
                    'tr',
                    { key: row.case + '-' + (row.pk || 'none') },
                    h('td', { style: tdStyle }, row.case_reference),
                    h('td', { style: tdStyle }, row.display_name),
                    h('td', { style: tdStyle }, qty(row.delivered)),
                    h('td', { style: tdStyle }, qty(row.consumed)),
                    h('td', { style: tdStyle }, qty(row.returned)),
                    h('td', { style: tdStyle }, qty(row.transfer_out)),
                    h(
                      'td',
                      {
                        style: {
                          ...tdStyle,
                          fontWeight: 700,
                          color:
                            row.balance === 0
                              ? 'var(--mantine-color-green-6)'
                              : 'var(--mantine-color-orange-6)'
                        }
                      },
                      qty(row.balance)
                    ),
                    h('td', { style: tdStyle }, qty(row.remaining_plan))
                  )
                )
              )
            )
          ),
        )
  );
}

function ContractorForm({ casePk, contractor, companies, defaultPrimary, onClose, onSaved, notify, context }) {
  const h = React.createElement;
  const api = context.api;
  const { useState } = React;
  const editing = Boolean(contractor);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    company: contractor?.company || '',
    name: contractor?.name || '',
    contact_name: contractor?.contact_name || '',
    phone: contractor?.phone || '',
    notes: contractor?.notes || '',
    is_primary: contractor
      ? Boolean(contractor.is_primary && contractor.active)
      : Boolean(defaultPrimary),
    active: contractor ? Boolean(contractor.active) : true
  });

  const companyOptions = (companies || []).slice();

  if (
    editing &&
    contractor.company &&
    !companyOptions.some((item) => String(item.pk) === String(contractor.company))
  ) {
    companyOptions.unshift({
      pk: contractor.company,
      name: (contractor.company_name || 'شرکت مجری') + ' (غیرفعال)'
    });
  }

  const change = (field) => (event) => {
    const value =
      event.target.type === 'checkbox' ? event.target.checked : event.target.value;
    setForm((current) => ({ ...current, [field]: value }));
  };

  const submit = async (event) => {
    event.preventDefault();

    if (!form.company) {
      notify('انتخاب شرکت مجری الزامی است', 'error');
      return;
    }

    if (form.is_primary && !form.active) {
      notify('مجری غیرفعال نمی‌تواند اصلی باشد', 'error');
      return;
    }

    setBusy(true);

    try {
      const payload = {
        ...form,
        company: Number(form.company)
      };
      const response = editing
        ? await api.patch(BASE + '/contractor/' + contractor.pk + '/', payload)
        : await api.post(BASE + '/case/' + casePk + '/contractors/', payload);
      onSaved(response.data);
      notify(editing ? 'مجری به‌روزرسانی شد' : 'مجری به پرونده افزوده شد');
      onClose();
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت مجری', 'error');
    } finally {
      setBusy(false);
    }
  };

  return h(
    ModalBox,
    {
      title: editing ? 'ویرایش مجری' : 'افزودن مجری',
      onClose,
      width: 620
    },
    h(
      'form',
      { onSubmit: submit, style: { display: 'grid', gap: 10 } },
      h(
        'label',
        { style: { fontSize: 12 } },
        'شرکت مجری *',
        h(
          'select',
          {
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.company,
            onChange: change('company')
          },
          h('option', { value: '' }, '— انتخاب کنید —'),
          companyOptions.map((item) =>
            h('option', { key: item.pk, value: item.pk }, item.name)
          )
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'نام مجری / تیم (اختیاری)',
        h('input', {
          style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
          value: form.name,
          onChange: change('name'),
          placeholder: 'مثلاً تیم اجرایی شمال'
        })
      ),
      h(
        'div',
        { style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 } },
        h(
          'label',
          { style: { fontSize: 12 } },
          'نام رابط',
          h('input', {
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.contact_name,
            onChange: change('contact_name')
          })
        ),
        h(
          'label',
          { style: { fontSize: 12 } },
          'تلفن',
          h('input', {
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.phone,
            onChange: change('phone')
          })
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'توضیحات',
        h('textarea', {
          style: {
            ...inputStyle,
            display: 'block',
            width: '100%',
            minHeight: 60,
            marginTop: 4
          },
          value: form.notes,
          onChange: change('notes')
        })
      ),
      h(
        'div',
        { style: { display: 'flex', gap: 16, flexWrap: 'wrap' } },
        h(
          'label',
          { style: { fontSize: 12 } },
          h('input', {
            type: 'checkbox',
            checked: form.is_primary,
            onChange: change('is_primary')
          }),
          ' مجری اصلی پرونده'
        ),
        h(
          'label',
          { style: { fontSize: 12 } },
          h('input', {
            type: 'checkbox',
            checked: form.active,
            onChange: change('active')
          }),
          ' فعال'
        )
      ),
      h(
        'div',
        { style: { display: 'flex', gap: 8, justifyContent: 'flex-end' } },
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'انصراف'),
        h('button', { type: 'submit', style: primaryButton, disabled: busy }, 'ذخیره')
      )
    )
  );
}

function RequirementForm({ casePk, requirement, parts, contractors, onClose, onSaved, notify, context }) {
  const h = React.createElement;
  const api = context.api;
  const { useState } = React;
  const editing = Boolean(requirement);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    part: requirement?.part || '',
    contractor: requirement?.contractor || '',
    planned_quantity: requirement?.planned_quantity || '',
    note: requirement?.note || ''
  });

  const partOptions = (parts || []).slice();

  if (
    editing &&
    requirement.part &&
    !partOptions.some((item) => String(item.pk) === String(requirement.part))
  ) {
    partOptions.unshift({
      pk: requirement.part,
      name: (requirement.part_name || 'قطعه') + ' (غیرفعال)'
    });
  }

  const contractorOptions = (contractors || []).slice();

  if (
    editing &&
    requirement.contractor &&
    !contractorOptions.some(
      (item) => String(item.pk) === String(requirement.contractor)
    )
  ) {
    contractorOptions.unshift({
      pk: requirement.contractor,
      name: (requirement.contractor_name || 'مجری') + ' (غیرفعال)'
    });
  }

  const change = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));

  const submit = async (event) => {
    event.preventDefault();

    if (!form.part) {
      notify('انتخاب قطعه الزامی است', 'error');
      return;
    }

    if (!form.planned_quantity || Number(form.planned_quantity) <= 0) {
      notify('مقدار برنامه باید بزرگ‌تر از صفر باشد', 'error');
      return;
    }

    setBusy(true);

    try {
      const payload = {
        part: Number(form.part),
        contractor: form.contractor ? Number(form.contractor) : null,
        planned_quantity: Number(form.planned_quantity),
        note: form.note
      };
      const response = editing
        ? await api.patch(BASE + '/requirement/' + requirement.pk + '/', payload)
        : await api.post(BASE + '/case/' + casePk + '/requirements/', payload);
      onSaved(response.data);
      notify(editing ? 'برنامه به‌روزرسانی شد' : 'قلم برنامه افزوده شد');
      onClose();
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت برنامه', 'error');
    } finally {
      setBusy(false);
    }
  };

  return h(
    ModalBox,
    {
      title: editing ? 'ویرایش قلم برنامه' : 'افزودن قلم برنامهٔ تحویل',
      onClose,
      width: 620
    },
    h(
      'form',
      { onSubmit: submit, style: { display: 'grid', gap: 10 } },
      h(
        'label',
        { style: { fontSize: 12 } },
        'قطعه *',
        h(
          'select',
          {
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.part,
            onChange: change('part')
          },
          h('option', { value: '' }, '— انتخاب قطعه —'),
          partOptions.map((item) =>
            h('option', { key: item.pk, value: item.pk }, item.name)
          )
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'مجری (خالی = برنامهٔ کل پروژه)',
        h(
          'select',
          {
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.contractor,
            onChange: change('contractor')
          },
          h('option', { value: '' }, 'برنامهٔ کل پروژه (بدون مجری)'),
          contractorOptions.map((item) =>
            h('option', { key: item.pk, value: item.pk }, item.display_name)
          )
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'مقدار برنامه‌ریزی‌شده *',
        h('input', {
          type: 'number',
          min: '0',
          step: 'any',
          style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
          value: form.planned_quantity,
          onChange: change('planned_quantity')
        })
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'توضیح',
        h('textarea', {
          style: {
            ...inputStyle,
            display: 'block',
            width: '100%',
            minHeight: 60,
            marginTop: 4
          },
          value: form.note,
          onChange: change('note')
        })
      ),
      h(
        'div',
        { style: { display: 'flex', gap: 8, justifyContent: 'flex-end' } },
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'انصراف'),
        h('button', { type: 'submit', style: primaryButton, disabled: busy }, 'ذخیره')
      )
    )
  );
}

function TransferForm({ caseData, contractors, parts, onClose, onSaved, notify, context }) {
  const h = React.createElement;
  const api = context.api;
  const { useMemo, useState } = React;
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    from_contractor: '',
    to_contractor: '',
    part: '',
    quantity: '',
    transfer_date: new Date().toISOString().slice(0, 10),
    reference: '',
    note: ''
  });

  const change = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));

  const available = useMemo(() => {
    if (!form.from_contractor || !form.part) return null;

    const contractor = (caseData.contractors || []).find(
      (item) => String(item.pk) === String(form.from_contractor)
    );
    const part = contractor?.parts?.find(
      (item) => String(item.part) === String(form.part)
    );
    return part ? part.balance : 0;
  }, [caseData, form.from_contractor, form.part]);

  const submit = async (event) => {
    event.preventDefault();

    if (!form.from_contractor || !form.to_contractor) {
      notify('مجری مبدأ و مقصد الزامی است', 'error');
      return;
    }

    if (form.from_contractor === form.to_contractor) {
      notify('مجری مبدأ و مقصد باید متفاوت باشند', 'error');
      return;
    }

    if (!form.part || !form.quantity || Number(form.quantity) <= 0) {
      notify('قطعه و مقدار مثبت الزامی است', 'error');
      return;
    }

    setBusy(true);

    try {
      const response = await api.post(BASE + '/case/' + caseData.pk + '/transfers/', {
        from_contractor: Number(form.from_contractor),
        to_contractor: Number(form.to_contractor),
        part: Number(form.part),
        quantity: Number(form.quantity),
        transfer_date: form.transfer_date,
        reference: form.reference,
        note: form.note
      });
      onSaved(response.data);
      notify('انتقال بین مجریان ثبت شد');
      onClose();
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت انتقال', 'error');
    } finally {
      setBusy(false);
    }
  };

  return h(
    ModalBox,
    { title: 'انتقال کالا بین مجریان', onClose, width: 640 },
    h(
      'form',
      { onSubmit: submit, style: { display: 'grid', gap: 10 } },
      h(
        'div',
        { style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 } },
        h(
          'label',
          { style: { fontSize: 12 } },
          'از مجری *',
          h(
            'select',
            {
              style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
              value: form.from_contractor,
              onChange: change('from_contractor')
            },
            h('option', { value: '' }, '— انتخاب —'),
            (contractors || []).map((item) =>
              h('option', { key: item.pk, value: item.pk }, item.display_name)
            )
          )
        ),
        h(
          'label',
          { style: { fontSize: 12 } },
          'به مجری *',
          h(
            'select',
            {
              style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
              value: form.to_contractor,
              onChange: change('to_contractor')
            },
            h('option', { value: '' }, '— انتخاب —'),
            (contractors || []).map((item) =>
              h('option', { key: item.pk, value: item.pk }, item.display_name)
            )
          )
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'قطعه *',
        h(
          'select',
          {
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.part,
            onChange: change('part')
          },
          h('option', { value: '' }, '— انتخاب قطعه —'),
          (parts || []).map((item) =>
            h('option', { key: item.pk, value: item.pk }, item.name)
          )
        )
      ),
      available !== null
        ? h(
            'div',
            { style: hintStyle },
            'موجودی قابل انتقال این مجری از این قطعه: ' + qty(available)
          )
        : null,
      h(
        'div',
        { style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 } },
        h(
          'label',
          { style: { fontSize: 12 } },
          'مقدار *',
          h('input', {
            type: 'number',
            min: '0',
            step: 'any',
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.quantity,
            onChange: change('quantity')
          })
        ),
        h(
          'label',
          { style: { fontSize: 12 } },
          'تاریخ',
          h('input', {
            type: 'date',
            style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
            value: form.transfer_date,
            onChange: change('transfer_date')
          })
        )
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'شماره سند / رسید',
        h('input', {
          style: { ...inputStyle, display: 'block', width: '100%', marginTop: 4 },
          value: form.reference,
          onChange: change('reference')
        })
      ),
      h(
        'label',
        { style: { fontSize: 12 } },
        'توضیح',
        h('textarea', {
          style: {
            ...inputStyle,
            display: 'block',
            width: '100%',
            minHeight: 60,
            marginTop: 4
          },
          value: form.note,
          onChange: change('note')
        })
      ),
      h(
        'div',
        { style: { display: 'flex', gap: 8, justifyContent: 'flex-end' } },
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'انصراف'),
        h('button', { type: 'submit', style: primaryButton, disabled: busy }, 'ثبت انتقال')
      )
    )
  );
}

/* ------------------------------------------------------------------ */
/* Case creation                                                       */
/* ------------------------------------------------------------------ */

function CreateCaseForm(props) {
  const h = React.createElement;
  const { useState } = React;
  const { context, lookup, onClose, onCreated, notify } = props;
  const api = context.api;

  const [form, setForm] = useState({
    project_code: '',
    location: '',
    inspector: '',
    responsible: '',
    title: '',
    notes: ''
  });
  const [busy, setBusy] = useState(false);

  const update = (key) => (event) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  const submit = async () => {
    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/`, {
        ...form,
        project_code: form.project_code ? Number(form.project_code) : null,
        location: form.location ? Number(form.location) : null,
        inspector: form.inspector ? Number(form.inspector) : null,
        responsible: form.responsible ? Number(form.responsible) : null
      });

      if (!response.data.success) {
        notify(response.data.error || 'خطا در ایجاد پرونده', 'error');
        return;
      }

      onCreated(response.data.case);
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ایجاد پرونده', 'error');
    } finally {
      setBusy(false);
    }
  };

  return h(
    'div',
    { style: overlayStyle },
    h(
      'div',
      { style: { ...modalStyle, width: 560 } },
      h('h3', { style: { marginTop: 0 } }, 'پروندهٔ پروژه جدید'),
      h(
        'div',
        { style: hintStyle },
        'هر پروژه یک پروندهٔ تراز دارد. حواله‌های خروج، مصرف و برگشت بعد از ' +
          'ساخت پرونده به آن اضافه می‌شوند.'
      ),
      h(
        Field,
        {
          label: 'پروژه',
          value: form.project_code,
          onChange: update('project_code'),
          type: 'select',
          required: true
        },
        h('option', { value: '' }, '— انتخاب کنید —'),
        (lookup.projects || []).map((item) =>
          h(
            'option',
            { key: item.pk, value: item.pk },
            `${item.code}${item.description ? ' — ' + item.description : ''}`
          )
        )
      ),
      h(
        Field,
        {
          label: 'محل انبار پروژه',
          value: form.location,
          onChange: update('location'),
          type: 'select',
          required: true,
          hint:
            (lookup.locations || []).length === 0
              ? 'هیچ محل انباری تعریف نشده است؛ ابتدا در بخش انبار یک محل بسازید.'
              : 'مبدأ/مقصد حواله‌های خروج، مصرف و برگشت باید همین محل باشد'
        },
        h('option', { value: '' }, '— انتخاب کنید —'),
        (lookup.locations || []).map((item) =>
          h(
            'option',
            { key: item.pk, value: item.pk },
            item.path || item.name
          )
        )
      ),
      h(
        Field,
        {
          label: 'بازرس پروژه',
          value: form.inspector,
          onChange: update('inspector'),
          type: 'select',
          required: true,
          hint:
            (lookup.inspectors || []).length === 0
              ? `هیچ کاربری در گروه «${lookup.inspector_group || 'بازرس پروژه'}» نیست. ابتدا در تنظیمات کاربران، گروه را بسازید و عضو اضافه کنید.`
              : 'فقط اعضای گروه «بازرس پروژه» اینجا فهرست می‌شوند'
        },
        h('option', { value: '' }, '— انتخاب کنید —'),
        (lookup.inspectors || []).map((item) =>
          h('option', { key: item.pk, value: item.pk }, item.name)
        )
      ),
      h(
        Field,
        {
          label: 'مسئول پیگیری (اختیاری)',
          value: form.responsible,
          onChange: update('responsible'),
          type: 'select'
        },
        h('option', { value: '' }, '—'),
        (lookup.users || []).map((item) =>
          h('option', { key: item.pk, value: item.pk }, item.name)
        )
      ),
      h(Field, {
        label: 'عنوان (اختیاری)',
        value: form.title,
        onChange: update('title'),
        placeholder: 'اگر خالی بماند از نام پروژه پر می‌شود'
      }),
      h(Field, {
        label: 'یادداشت',
        type: 'textarea',
        value: form.notes,
        onChange: update('notes')
      }),
      h(
        'div',
        { style: { display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 16 } },
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'انصراف'),
        h(
          'button',
          { type: 'button', style: primaryButton, disabled: busy, onClick: submit },
          busy ? 'در حال ذخیره…' : 'ایجاد پرونده'
        )
      )
    )
  );
}

/* ------------------------------------------------------------------ */
/* Case detail                                                         */
/* ------------------------------------------------------------------ */

function CaseDetail(props) {
  const h = React.createElement;
  const { useState, useEffect, useCallback } = React;
  const { context, pk, lookup, onBack, notify } = props;
  const api = context.api;

  const [local, setLocal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [addOrderOpen, setAddOrderOpen] = useState(false);
  const [contractorOpen, setContractorOpen] = useState(false);
  const [editingContractor, setEditingContractor] = useState(null);
  const [requirementOpen, setRequirementOpen] = useState(false);
  const [editingRequirement, setEditingRequirement] = useState(null);
  const [transferOpen, setTransferOpen] = useState(false);
  // کارگاه هر پیمانکار = همان محلی که در «مقصد» حوالهٔ انتقال انتخاب می‌شود.
  // این اتصال سراسری است، نه مخصوص همین پرونده.
  const [sites, setSites] = useState(lookup.contractor_sites || []);
  const [siteBusy, setSiteBusy] = useState(null);

  const saveContractorSite = async (contractor, value) => {
    if (!contractor || !contractor.company) return;

    const existing = (sites || []).find(
      (item) => String(item.company) === String(contractor.company)
    );

    setSiteBusy(contractor.company);

    try {
      if (!value) {
        if (existing) {
          await api.delete(`${BASE}/contractor-site/${existing.pk}/`);
          const response = await api.get(`${BASE}/contractor-sites/`);
          setSites(response.data.sites || []);
          notify('کارگاه از این پیمانکار جدا شد');
        }
      } else if (value === 'create') {
        const response = await api.post(`${BASE}/contractor-sites/`, {
          company: contractor.company,
          create_location: true
        });
        setSites(response.data.sites || []);
        notify(`کارگاه «${response.data.site?.location_name || ''}» ساخته و به پیمانکار وصل شد`);
      } else {
        const response = await api.post(`${BASE}/contractor-sites/`, {
          company: contractor.company,
          location: Number(value)
        });
        setSites(response.data.sites || []);
        notify('کارگاه پیمانکار ثبت شد');
      }
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت کارگاه پیمانکار', 'error');
    } finally {
      setSiteBusy(null);
    }
  };

  const load = useCallback(async () => {
    setLoading(true);

    try {
      const response = await api.get(`${BASE}/case/${pk}/`);
      setLocal(response.data.case);
    } catch (err) {
      notify('خطا در خواندن پرونده', 'error');
    } finally {
      setLoading(false);
    }
  }, [api, pk]);

  useEffect(() => {
    load();
  }, [load]);

  // Workshop bindings are global reference data, so read them directly instead
  // of relying on the lookup snapshot taken on the list page.
  useEffect(() => {
    let cancelled = false;

    const loadSites = async () => {
      try {
        const response = await api.get(`${BASE}/contractor-sites/`);

        if (!cancelled) setSites(response.data.sites || []);
      } catch (err) {
        /* optional: the column falls back to «بدون کارگاه» */
      }
    };

    loadSites();

    return () => {
      cancelled = true;
    };
  }, [api]);

  const apply = (data) => {
    if (data && data.case) setLocal(data.case);
  };

  const syncLines = async () => {
    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${pk}/sync/`, {});
      apply(response.data);
      notify('تراز از روی حواله‌ها بازسازی شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در بازسازی تراز', 'error');
    } finally {
      setBusy(false);
    }
  };

  const approve = async () => {
    const hasMismatch =
      Object.keys(local.stock_mismatches || {}).length > 0;
    const accept = local.balance !== 0 || hasMismatch;

    if (accept) {
      const ok = window.confirm(
        hasMismatch
          ? 'موجودی واقعی محل پروژه با تراز پرونده نمی‌خواند. آیا به‌عنوان ' +
              'بازرس، این مغایرت را بررسی و تأیید می‌کنید؟'
          : `تراز پروژه ${qty(local.balance)} واحد است. آیا به‌عنوان بازرس، این ` +
              'باقی‌مانده را تأیید می‌کنید؟'
      );

      if (!ok) return;
    }

    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${pk}/approve/`, {
        accept_balance: accept
      });

      if (!response.data.success) {
        notify(response.data.error || 'خطا در تأیید تراز', 'error');
        return;
      }

      apply(response.data);
      notify('تراز پروژه تأیید شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در تأیید تراز', 'error');
    } finally {
      setBusy(false);
    }
  };

  const close = async () => {
    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${pk}/close/`, {});

      if (!response.data.success) {
        notify(response.data.error || 'شرایط بستن فراهم نیست', 'error');
        return;
      }

      apply(response.data);
      notify('پرونده بسته شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در بستن پرونده', 'error');
    } finally {
      setBusy(false);
    }
  };

  const finalApprove = async () => {
    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${pk}/final-approve/`, {});

      if (!response.data.success) {
        notify(response.data.error || 'شرایط بستن فراهم نیست', 'error');
        return;
      }

      apply(response.data);
      notify('تراز نهایی توسط مدیر سیستم تأیید شد — پرونده بسته شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در بستن پرونده', 'error');
    } finally {
      setBusy(false);
    }
  };

  const setLocation = async (value) => {
    if (!value) return;

    setBusy(true);

    try {
      const response = await api.patch(`${BASE}/case/${pk}/`, {
        location: Number(value)
      });
      apply(response.data);
      notify('محل انبار پروژه ثبت شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت محل پروژه', 'error');
    } finally {
      setBusy(false);
    }
  };

  const reopen = async () => {
    const reason = window.prompt('دلیل بازگشایی پرونده را وارد کنید:');

    if (!reason || !reason.trim()) return;

    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${pk}/reopen/`, {
        reason: reason.trim()
      });
      apply(response.data);
      notify('پرونده بازگشایی شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در بازگشایی', 'error');
    } finally {
      setBusy(false);
    }
  };

  const removeLink = async (link) => {
    const ok = window.confirm(`حوالهٔ ${link.reference} از پرونده جدا شود؟`);

    if (!ok) return;

    setBusy(true);

    try {
      const response = await api.delete(`${BASE}/order-link/${link.pk}/`);
      apply(response.data);
      notify(`حوالهٔ ${link.reference} جدا شد`);
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در جدا کردن حواله', 'error');
    } finally {
      setBusy(false);
    }
  };

  const assignLink = async (link, contractorId) => {
    if (!contractorId) return;

    setBusy(true);

    try {
      const response = await api.patch(BASE + '/order-link/' + link.pk + '/', {
        contractor: Number(contractorId)
      });
      apply(response.data);
      notify('مجری حواله ثبت شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت مجری حواله', 'error');
    } finally {
      setBusy(false);
    }
  };

  const toggleContractor = async (item) => {
    setBusy(true);

    try {
      const response = await api.patch(BASE + '/contractor/' + item.pk + '/', {
        active: !item.active
      });
      apply(response.data);
      notify(item.active ? 'مجری غیرفعال شد' : 'مجری فعال شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در تغییر وضعیت مجری', 'error');
    } finally {
      setBusy(false);
    }
  };

  const setPrimary = async (item) => {
    setBusy(true);

    try {
      const response = await api.patch(BASE + '/contractor/' + item.pk + '/', {
        is_primary: true
      });
      apply(response.data);
      notify('مجری اصلی تعیین شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در تعیین مجری اصلی', 'error');
    } finally {
      setBusy(false);
    }
  };

  const removeContractor = async (item) => {
    if (
      !window.confirm(
        'مجری «' + item.display_name + '» از این پرونده حذف شود؟ اگر سابقه داشته باشد، سیستم حذف را رد می‌کند.'
      )
    ) {
      return;
    }

    setBusy(true);

    try {
      const response = await api.delete(BASE + '/contractor/' + item.pk + '/');
      apply(response.data);
      notify('مجری از پرونده حذف شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در حذف مجری', 'error');
    } finally {
      setBusy(false);
    }
  };

  const removeRequirement = async (item) => {
    if (!window.confirm('این قلم برنامه حذف شود؟')) return;

    setBusy(true);

    try {
      const response = await api.delete(BASE + '/requirement/' + item.pk + '/');
      apply(response.data);
      notify('قلم برنامه حذف شد');
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در حذف برنامه', 'error');
    } finally {
      setBusy(false);
    }
  };

  if (loading || !local) {
    return h(
      'div',
      { style: pageStyle, dir: 'rtl' },
      h(
        'div',
        { style: { padding: 24, color: 'var(--mantine-color-dimmed)' } },
        'در حال بارگذاری…'
      )
    );
  }

  const canEdit = lookup.can_edit;

  return h(
    'div',
    { style: pageStyle, dir: 'rtl' },
    h(
      'div',
      { style: { display: 'flex', gap: 8, alignItems: 'center', marginBottom: 12, flexWrap: 'wrap' } },
      h('button', { type: 'button', style: secondaryButton, onClick: onBack }, '← بازگشت'),
      h('button', { type: 'button', style: secondaryButton, onClick: load }, 'به‌روزرسانی'),
      h(
        'button',
        {
          type: 'button',
          style: secondaryButton,
          disabled: busy,
          onClick: () =>
            downloadExcel(
              `${BASE}/case/${pk}/export/`,
              `project-case-${local.reference}.xlsx`
            )
              .then(() => notify('خروجی اکسل پرونده دانلود شد'))
              .catch((err) => notify(err?.message || 'خطا در خروجی اکسل', 'error'))
        },
        '📊 خروجی اکسل حواله‌ها'
      ),
      canEdit
        ? h(
            'button',
            { type: 'button', style: secondaryButton, disabled: busy, onClick: syncLines },
            'بازسازی تراز از حواله‌ها'
          )
        : null,
      canEdit && local.is_open && !local.can_close
        ? h(
            'button',
            { type: 'button', style: secondaryButton, disabled: busy, onClick: () => setAddOrderOpen(true) },
            '+ افزودن حواله'
          )
        : null,
      local.is_open && lookup.is_inspector
        ? h(
            'button',
            { type: 'button', style: secondaryButton, disabled: busy, onClick: () => setReportOpen(true) },
            '+ ثبت گزارش بازرس'
          )
        : null,
      local.is_open && lookup.is_inspector && !local.is_approval_valid
        ? h(
            'button',
            {
              type: 'button',
              style: {
                ...primaryButton,
                background:
                  local.balance === 0
                    ? 'var(--mantine-color-green-6)'
                    : 'var(--mantine-color-orange-6)'
              },
              disabled: busy,
              onClick: approve
            },
            local.balance === 0 ? 'تأیید تراز و آمادهٔ بستن' : 'تأیید با باقی‌مانده'
          )
        : null,
      lookup.can_close_case && local.is_open && local.can_close
        ? h(
            'button',
            {
              type: 'button',
              style: { ...primaryButton, background: 'var(--mantine-color-green-6)' },
              disabled: busy,
              onClick: close
            },
            'بستن پرونده'
          )
        : null,
      // The administrator (superuser) is the last gate: they must sign off on
      // the final balance (positive or negative) before the case can close.
      lookup.is_superuser &&
        local.is_open &&
        local.is_approval_valid &&
        !local.is_final_approval_valid
        ? h(
            'button',
            {
              type: 'button',
              style: {
                ...primaryButton,
                background: 'var(--mantine-color-blue-6)'
              },
              disabled: busy,
              onClick: finalApprove
            },
            'تأیید بستن نهایی'
          )
        : null,
      lookup.can_reopen && !local.is_open
        ? h(
            'button',
            { type: 'button', style: secondaryButton, disabled: busy, onClick: reopen },
            'بازگشایی'
          )
        : null
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h(
        'div',
        { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
        h(
          'div',
          null,
          h('h2', { style: { margin: 0 } }, `${local.reference} — ${local.title}`),
          h(
            'div',
            { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)', marginTop: 4 } },
            local.project_code_label || '—'
          )
        ),
        h(
          'span',
          {
            style: {
              ...pillStyle,
              background: STATUS_COLORS[local.status] || 'var(--mantine-color-dimmed)'
            }
          },
          local.status_label
        )
      ),
      h(
        'div',
        { style: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8, marginTop: 12 } },
        local.location_id
          ? info('محل انبار پروژه', local.location_path || local.location_name)
          : canEdit && local.is_open
            ? h(
                'div',
                null,
                h(
                  'div',
                  { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)' } },
                  'محل انبار پروژه (تعیین نشده)'
                ),
                h(
                  'select',
                  {
                    value: '',
                    disabled: busy,
                    style: { marginTop: 2, padding: 3, maxWidth: 240 },
                    onChange: (event) => setLocation(event.target.value)
                  },
                  h('option', { value: '' }, '— انتخاب محل —'),
                  (lookup.locations || []).map((item) =>
                    h(
                      'option',
                      { key: item.pk, value: item.pk },
                      item.path || item.name
                    )
                  )
                )
              )
            : info('محل انبار پروژه', '—'),
        info('بازرس پروژه', local.inspector_name),
        info('مسئول پیگیری', local.responsible_name),
        info('تاریخ افتتاح', faDate(local.opened_date)),
        info('تاریخ بستن', faDate(local.closed_date))
      ),
      local.mixed_units
        ? h(
            'div',
            { style: { ...hintStyle, marginTop: 8 } },
            'این پرونده چند واحد اندازه‌گیری متفاوت دارد؛ تراز کل فقط جنبهٔ ' +
              'نمایشی دارد و تأیید بر اساس تراز هر کالا انجام می‌شود.'
          )
        : null,
      local.notes
        ? h(
            'div',
            { style: { marginTop: 12, color: 'var(--mantine-color-text)', fontSize: 13 } },
            local.notes
          )
        : null
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h('h4', { style: { marginTop: 0 } }, 'تراز پروژه'),
      h(
        'div',
        { style: { display: 'flex', gap: 28, flexWrap: 'wrap' } },
        bigNumber('خروج به پروژه', local.outgoing, 'var(--mantine-primary-color-filled)'),
        bigNumber('مصرف/نصب', local.consumed, 'var(--mantine-color-green-6)'),
        bigNumber('برگشت به انبار', local.returned, 'var(--mantine-color-blue-6)'),
        bigNumber(
          'تراز باقی‌مانده',
          local.balance,
          local.balance === 0
            ? 'var(--mantine-color-green-6)'
            : 'var(--mantine-color-orange-6)'
        )
      ),
      h(
        'div',
        { style: { ...hintStyle, marginTop: 10 } },
        'تراز = خروج − مصرف − برگشت. اگر صفر نباشد، به این معنی است که کالا در ' +
          'محل پروژه باقی مانده و باید برگردد یا مصرف آن ثبت شود.'
      ),
      local.approval
        ? h(
            'div',
            {
              style: {
                marginTop: 12,
                padding: '8px 10px',
                borderRadius: 6,
                fontSize: 13,
                background: local.is_approval_valid
                  ? 'var(--mantine-color-green-light)'
                  : 'var(--mantine-color-yellow-light)',
                color: local.is_approval_valid
                  ? 'var(--mantine-color-green-light-color)'
                  : 'var(--mantine-color-yellow-light-color)'
              }
            },
            local.is_approval_valid
              ? `تراز بازرس با ${local.approval.approved_by_name} تأیید شده است (تراز زمان تأیید: ${qty(
                  local.approval.balance_at_approval
                )}).`
              : `آخرین تأیید برای تراز ${qty(
                  local.approval.balance_at_approval
                )} بود، ولی تراز فعلی ${qty(
                  local.balance
                )} است؛ تأیید باید تکرار شود.`
          )
        : null,
      local.is_approval_valid
        ? local.final_approval
          ? h(
              'div',
              {
                style: {
                  marginTop: 12,
                  padding: '8px 10px',
                  borderRadius: 6,
                  fontSize: 13,
                  background: 'var(--mantine-color-blue-light)',
                  color: 'var(--mantine-color-blue-light-color)'
                }
              },
              `تراز نهایی با ${local.final_approval.approved_by_name} تأیید شده است (تراز نهایی: ${qty(
                local.final_approval.balance_at_approval
              )}).`
            )
          : h(
              'div',
              {
                style: {
                  marginTop: 12,
                  padding: '8px 10px',
                  borderRadius: 6,
                  fontSize: 13,
                  background: 'var(--mantine-color-yellow-light)',
                  color: 'var(--mantine-color-yellow-light-color)'
                }
              },
              'بازرس تراز را تأیید کرد؛ تأیید نهایی هنوز از طرف مدیر سیستم نیست.'
            )
        : null,
      local.blockers && local.blockers.length > 0 && local.is_open
        ? h(
            'div',
            { style: { marginTop: 10 } },
            h(
              'div',
              { style: { fontSize: 12, fontWeight: 700, color: 'var(--mantine-color-dimmed)' } },
              'برای بستن پرونده:'
            ),
            h(
              'ul',
              { style: { margin: '4px 0 0', paddingInlineStart: 20, fontSize: 13 } },
              local.blockers.map((text, index) => h('li', { key: index }, text))
            )
          )
        : null
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h(
        'div',
        { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
        h(
          'div',
          null,
          h('h4', { style: { margin: 0 } }, 'مجریان'),
          h(
            'div',
            { style: { ...hintStyle, marginTop: 2 } },
            'هر مجری حساب مستقل دارد؛ انتقال بین مجریان فقط زیرحساب‌ها را جابه‌جا می‌کند و تراز کل پرونده را تغییر نمی‌دهد.'
          )
        ),
        canEdit && local.is_open
          ? h(
              'button',
              {
                type: 'button',
                style: { ...secondaryButton, padding: '4px 10px', fontSize: 12 },
                onClick: () => {
                  setEditingContractor(null);
                  setContractorOpen(true);
                }
              },
              '+ افزودن مجری'
            )
          : null
      ),
      (local.contractors || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)', marginTop: 8 } },
            'هنوز مجری‌ای برای این پرونده ثبت نشده است. با افزودن مجری، حواله‌ها به حساب هر مجری نسبت داده می‌شوند.'
          )
        : h(
            'table',
            { style: { ...tableStyle, marginTop: 8 } },
            h(
              'thead',
              null,
              h(
                'tr',
                null,
                [
                  'مجری',
                  'اصلی',
                  'کارگاه (مقصد حواله)',
                  'تحویل کل',
                  'مصرف',
                  'برگشت به انبار',
                  'انتقال ورودی',
                  'انتقال خروجی',
                  'تراز',
                  ''
                ].map((title) =>
                  h('th', { key: title || 'actions', style: thStyle }, title)
                )
              )
            ),
            h(
              'tbody',
              null,
              (local.contractors || []).map((item) =>
                h(
                  'tr',
                  { key: item.pk || 'none' },
                  h(
                    'td',
                    { style: tdStyle },
                    h(
                      'div',
                      null,
                      item.display_name,
                      item.active
                        ? null
                        : h(
                            'span',
                            {
                              style: {
                                marginInlineStart: 6,
                                fontSize: 10,
                                fontWeight: 700,
                                color: 'var(--mantine-color-red-6)'
                              }
                            },
                            'غیرفعال'
                          )
                    ),
                    h(
                      'div',
                      { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)' } },
                      item.company_name || '—'
                    )
                  ),
                  h('td', { style: tdStyle }, item.is_primary ? '★' : '—'),
                  h(
                    'td',
                    { style: tdStyle },
                    (() => {
                      const site = (sites || []).find(
                        (row) => String(row.company) === String(item.company)
                      );
                      const workshopLocations = (lookup.locations || []).filter(
                        (row) => !row.structural
                      );

                      if (!item.pk || !item.company || !canEdit) {
                        return h(
                          'span',
                          { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)' } },
                          site ? site.location_path || site.location_name : '—'
                        );
                      }

                      const options = [...workshopLocations];

                      if (
                        site &&
                        !options.some((row) => String(row.pk) === String(site.location))
                      ) {
                        options.push({
                          pk: site.location,
                          path: site.location_path || site.location_name,
                          name: site.location_name
                        });
                      }

                      return h(
                        'select',
                        {
                          style: { ...inputStyle, minWidth: 150, fontSize: 11 },
                          value: site ? String(site.location) : '',
                          disabled: siteBusy === item.company,
                          onChange: (event) => saveContractorSite(item, event.target.value)
                        },
                        h('option', { value: '' }, '— بدون کارگاه —'),
                        h('option', { value: 'create' }, '+ ساخت کارگاه جدید'),
                        options.map((row) =>
                          h(
                            'option',
                            { key: row.pk, value: row.pk },
                            row.path || row.name
                          )
                        )
                      );
                    })()
                  ),
                  h('td', { style: tdStyle }, qty(item.delivered)),
                  h('td', { style: tdStyle }, qty(item.consumed)),
                  h('td', { style: tdStyle }, qty(item.returned)),
                  h('td', { style: tdStyle }, qty(item.transfer_in)),
                  h('td', { style: tdStyle }, qty(item.transfer_out)),
                  h(
                    'td',
                    {
                      style: {
                        ...tdStyle,
                        fontWeight: 700,
                        color:
                          item.balance === 0
                            ? 'var(--mantine-color-green-6)'
                            : 'var(--mantine-color-orange-6)'
                      }
                    },
                    qty(item.balance)
                  ),
                  h(
                    'td',
                    { style: tdStyle },
                    item.pk && canEdit && local.is_open
                      ? h(
                          'div',
                          { style: { display: 'flex', gap: 4, flexWrap: 'wrap' } },
                          h(
                            'button',
                            {
                              type: 'button',
                              style: { ...secondaryButton, padding: '2px 6px', fontSize: 11 },
                              onClick: () => {
                                setEditingContractor(item);
                                setContractorOpen(true);
                              }
                            },
                            'ویرایش'
                          ),
                          item.is_primary
                            ? null
                            : h(
                                'button',
                                {
                                  type: 'button',
                                  style: { ...secondaryButton, padding: '2px 6px', fontSize: 11 },
                                  onClick: () => setPrimary(item)
                                },
                                'اصلی'
                              ),
                          h(
                            'button',
                            {
                              type: 'button',
                              style: { ...secondaryButton, padding: '2px 6px', fontSize: 11 },
                              onClick: () => toggleContractor(item)
                            },
                            item.active ? 'غیرفعال' : 'فعال'
                          ),
                          h(
                            'button',
                            {
                              type: 'button',
                              style: { ...secondaryButton, padding: '2px 6px', fontSize: 11 },
                              onClick: () => removeContractor(item)
                            },
                            'حذف'
                          )
                        )
                      : null
                  )
                )
              )
            )
          ),
      (local.contractors || []).some((item) => item.pk && (item.parts || []).length)
        ? h(
            'div',
            { style: { marginTop: 12 } },
            h('div', { style: { fontSize: 12, fontWeight: 700, marginBottom: 4 } }, 'ریز حساب هر مجری'),
            (local.contractors || [])
              .filter((item) => item.pk && (item.parts || []).length)
              .map((item) =>
                h(
                  'details',
                  { key: item.pk, style: { marginBottom: 6 } },
                  h(
                    'summary',
                    { style: { cursor: 'pointer', fontSize: 13, fontWeight: 600 } },
                    item.display_name + ' — ' + item.company_name
                  ),
                  h(
                    'table',
                    { style: { ...tableStyle, marginTop: 6 } },
                    h(
                      'thead',
                      null,
                      h(
                        'tr',
                        null,
                        ['کالا', 'برنامه', 'خروج', 'انتقال ورودی', 'تحویل کل', 'مصرف', 'برگشت به انبار', 'انتقال خروجی', 'تراز', 'باقی برنامه'].map((title) =>
                          h('th', { key: title, style: thStyle }, title)
                        )
                      )
                    ),
                    h(
                      'tbody',
                      null,
                      item.parts.map((part) =>
                        h(
                          'tr',
                          { key: part.part },
                          h('td', { style: tdStyle }, part.part_name),
                          h('td', { style: tdStyle }, qty(part.planned)),
                          h('td', { style: tdStyle }, qty(part.outgoing)),
                          h('td', { style: tdStyle }, qty(part.transfer_in)),
                          h('td', { style: tdStyle }, qty(part.delivered)),
                          h('td', { style: tdStyle }, qty(part.consumed)),
                          h('td', { style: tdStyle }, qty(part.returned)),
                          h('td', { style: tdStyle }, qty(part.transfer_out)),
                          h('td', { style: tdStyle }, qty(part.balance)),
                          h('td', { style: tdStyle }, qty(part.remaining_plan))
                        )
                      )
                    )
                  )
                )
              )
          )
        : null
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h(
        'div',
        { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
        h('h4', { style: { margin: 0 } }, 'برنامهٔ تحویل کالا'),
        canEdit && local.is_open
          ? h(
              'button',
              {
                type: 'button',
                style: { ...secondaryButton, padding: '4px 10px', fontSize: 12 },
                onClick: () => {
                  setEditingRequirement(null);
                  setRequirementOpen(true);
                }
              },
              '+ افزودن قلم برنامه'
            )
          : null
      ),
      (local.requirements || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)', marginTop: 8 } },
            'برنامه‌ای ثبت نشده است. مقدار برنامه‌ریزی‌شده برای هر کالا و هر مجری را اینجا وارد کنید.'
          )
        : h(
            'table',
            { style: { ...tableStyle, marginTop: 8 } },
            h(
              'thead',
              null,
              h(
                'tr',
                null,
                ['کالا', 'مجری', 'برنامه', 'تحویل', 'مصرف', 'تراز', 'باقی برنامه', 'توضیح', ''].map((title) =>
                  h('th', { key: title || 'actions', style: thStyle }, title)
                )
              )
            ),
            h(
              'tbody',
              null,
              (local.requirements || []).map((item) => {
                const ledger = item.contractor
                  ? (local.contractors || []).find((row) => row.pk === item.contractor)
                  : local.project_plan;
                const part = ledger?.parts?.find((row) => row.part === item.part);

                return h(
                  'tr',
                  { key: item.pk },
                  h('td', { style: tdStyle }, item.part_name),
                  h('td', { style: tdStyle }, item.contractor_name || 'برنامهٔ کل پروژه'),
                  h('td', { style: tdStyle }, qty(item.planned_quantity)),
                  h('td', { style: tdStyle }, qty(part?.delivered || 0)),
                  h('td', { style: tdStyle }, qty(part?.consumed || 0)),
                  h('td', { style: tdStyle }, qty(part?.balance || 0)),
                  h('td', { style: tdStyle }, qty(part?.remaining_plan ?? item.planned_quantity)),
                  h('td', { style: tdStyle }, item.note || '—'),
                  h(
                    'td',
                    { style: tdStyle },
                    canEdit && local.is_open
                      ? h(
                          'div',
                          { style: { display: 'flex', gap: 4 } },
                          h(
                            'button',
                            {
                              type: 'button',
                              style: { ...secondaryButton, padding: '2px 6px', fontSize: 11 },
                              onClick: () => {
                                setEditingRequirement(item);
                                setRequirementOpen(true);
                              }
                            },
                            'ویرایش'
                          ),
                          h(
                            'button',
                            {
                              type: 'button',
                              style: { ...secondaryButton, padding: '2px 6px', fontSize: 11 },
                              onClick: () => removeRequirement(item)
                            },
                            'حذف'
                          )
                        )
                      : null
                  )
                );
              })
            )
          )
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h(
        'div',
        { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
        h(
          'div',
          null,
          h('h4', { style: { margin: 0 } }, 'انتقال بین مجریان'),
          h(
            'div',
            { style: { ...hintStyle, marginTop: 2 } },
            'ثبت جابه‌جایی کالا در محل پروژه؛ موجودی از حساب مجری مبدأ کم و به حساب مجری مقصد اضافه می‌شود.'
          )
        ),
        canEdit && local.is_open
          ? h(
              'button',
              {
                type: 'button',
                style: { ...secondaryButton, padding: '4px 10px', fontSize: 12 },
                onClick: () => setTransferOpen(true)
              },
              '+ ثبت انتقال'
            )
          : null
      ),
      (local.transfers || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)', marginTop: 8 } },
            'انتقالی بین مجریان ثبت نشده است.'
          )
        : h(
            'table',
            { style: { ...tableStyle, marginTop: 8 } },
            h(
              'thead',
              null,
              h(
                'tr',
                null,
                ['تاریخ', 'از', 'به', 'کالا', 'مقدار', 'سند', 'توضیح', 'ثبت‌کننده'].map((title) =>
                  h('th', { key: title, style: thStyle }, title)
                )
              )
            ),
            h(
              'tbody',
              null,
              (local.transfers || []).map((item) =>
                h(
                  'tr',
                  { key: item.pk },
                  h('td', { style: tdStyle }, item.transfer_date || '—'),
                  h('td', { style: tdStyle }, item.from_name + ' / ' + item.from_company),
                  h('td', { style: tdStyle }, item.to_name + ' / ' + item.to_company),
                  h('td', { style: tdStyle }, item.part_name),
                  h('td', { style: tdStyle }, qty(item.quantity)),
                  h('td', { style: tdStyle }, item.reference || '—'),
                  h('td', { style: tdStyle }, item.note || '—'),
                  h('td', { style: tdStyle }, item.created_by_name || '—')
                )
              )
            )
          )
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h(
        'div',
        { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } },
        h('h4', { style: { margin: 0 } }, `حواله‌های پرونده (${qty(local.order_count)})`),
        canEdit && local.is_open
          ? h(
              'button',
              {
                type: 'button',
                style: { ...secondaryButton, padding: '4px 10px', fontSize: 12 },
                onClick: () => setAddOrderOpen(true)
              },
              '+ افزودن'
            )
          : null
      ),
      (local.links || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)', marginTop: 8 } },
            'هنوز حواله‌ای متصل نشده است.'
          )
        : h(
            'table',
            { style: { ...tableStyle, marginTop: 8 } },
            h(
              'thead',
              null,
              h(
                'tr',
                null,
                [
                  'حواله',
                  'نقش',
                  'مجری (طرف تحویل)',
                  'تحویل گیرنده',
                  'وضعیت',
                  'مقدار',
                  ''
                ].map((title) =>
                  h('th', { key: title || 'actions', style: thStyle }, title)
                )
              )
            ),
            h(
              'tbody',
              null,
              local.links.map((link) =>
                h(
                  'tr',
                  { key: link.pk },
                  h(
                    'td',
                    { style: tdStyle },
                    h(
                      'a',
                      { href: `/stock/transfer-order/${link.order}/`, style: { fontWeight: 600 } },
                      link.reference
                    )
                  ),
                  h(
                    'td',
                    { style: tdStyle },
                    h(
                      'span',
                      {
                        style: {
                          ...pillStyle,
                          background: ROLE_COLORS[link.role] || 'var(--mantine-color-dimmed)'
                        }
                      },
                      link.role_label
                    )
                  ),
                  h(
                    'td',
                    { style: tdStyle },
                    h(
                      'div',
                      null,
                      canEdit &&
                        local.is_open &&
                        (local.contractors || []).some((item) => item.pk && item.active)
                        ? h(
                            'select',
                            {
                              style: { ...inputStyle, minWidth: 120 },
                              value: link.contractor || '',
                              onChange: (event) => assignLink(link, event.target.value)
                            },
                            h('option', { value: '' }, '— بدون مجری —'),
                            (local.contractors || [])
                              .filter((item) => item.pk && item.active)
                              .map((item) =>
                                h(
                                  'option',
                                  { key: item.pk, value: item.pk },
                                  item.display_name
                                )
                              )
                          )
                        : link.contractor_name || '—',
                      link.contractor_side
                        ? h(
                            'div',
                            {
                              style: {
                                fontSize: 10,
                                color: 'var(--mantine-color-dimmed)',
                                marginTop: 2
                              }
                            },
                            link.contractor_side
                          )
                        : null
                    )
                  ),
                  h(
                    'td',
                    { style: tdStyle },
                    h('div', null, link.recipient_name || '—'),
                    link.order_contractor_name &&
                      link.order_contractor_name !== link.contractor_name
                      ? h(
                          'div',
                          {
                            style: {
                              fontSize: 10,
                              color: 'var(--mantine-color-dimmed)',
                              marginTop: 2
                            }
                          },
                          `پیمانکار ثبت‌شده: ${link.order_contractor_name}`
                        )
                      : null
                  ),
                  h('td', { style: tdStyle }, link.status_label),
                  h('td', { style: tdStyle }, qty(link.quantity)),
                  h(
                    'td',
                    { style: tdStyle },
                    canEdit && local.is_open
                      ? h(
                          'button',
                          {
                            type: 'button',
                            style: { ...secondaryButton, padding: '2px 8px', fontSize: 11 },
                            onClick: () => removeLink(link)
                          },
                          'جدا کردن'
                        )
                      : null
                  )
                )
              )
            )
          )
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h('h4', { style: { marginTop: 0 } }, 'تراز به تفکیک کالا'),
      (local.lines || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)' } },
            'کالایی در حواله‌ها نیست. بعد از افزودن حواله، دکمهٔ «بازسازی تراز» را بزنید.'
          )
        : h(
            'table',
            { style: tableStyle },
            h(
              'thead',
              null,
              h(
                'tr',
                null,
                [
                  'کالا',
                  'مجریان (طرف تحویل)',
                  'واحد',
                  'خروج',
                  'مصرف',
                  'برگشت',
                  'تراز',
                  'موجودی واقعی'
                ].map((title) => h('th', { key: title, style: thStyle }, title))
              )
            ),
            h(
              'tbody',
              null,
              local.lines.map((line) =>
                h(
                  'tr',
                  { key: line.pk },
                  h('td', { style: tdStyle }, line.part_name),
                  h(
                    'td',
                    { style: { ...tdStyle, maxWidth: 260, whiteSpace: 'normal' } },
                    (line.contractor_names || []).length
                      ? (line.contractor_names || []).join('، ')
                      : '—'
                  ),
                  h('td', { style: tdStyle }, line.unit || '—'),
                  h('td', { style: tdStyle }, qty(line.outgoing)),
                  h('td', { style: tdStyle }, qty(line.consumed)),
                  h('td', { style: tdStyle }, qty(line.returned)),
                  h(
                    'td',
                    {
                      style: {
                        ...tdStyle,
                        fontWeight: 700,
                        color:
                          line.balance === 0
                            ? 'var(--mantine-color-green-6)'
                            : 'var(--mantine-color-orange-6)'
                      }
                    },
                    qty(line.balance)
                  ),
                  h(
                    'td',
                    {
                      style: {
                        ...tdStyle,
                        color: line.mismatch
                          ? 'var(--mantine-color-red-6)'
                          : 'var(--mantine-color-dimmed)'
                      }
                    },
                    line.stock_actual === null || line.stock_actual === undefined
                      ? '—'
                      : qty(line.stock_actual)
                  )
                )
              )
            )
          ),
      Object.keys(local.stock_mismatches || {}).length > 0
        ? h(
            'div',
            { style: { ...hintStyle, marginTop: 8, color: 'var(--mantine-color-red-6)' } },
            'موجودی واقعی بعضی اقلام با تراز پرونده نمی‌خواند. قبل از تأیید، ' +
              'علت مغایرت را بررسی کنید یا با گزینهٔ «تأیید با باقی‌مانده» آن را بپذیرید.'
          )
        : null
    ),

    h(
      'div',
      { style: { ...cardStyle, marginBottom: 12 } },
      h('h4', { style: { marginTop: 0 } }, 'گزارش‌های بازرس'),
      (local.reports || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)' } },
            'گزارشی ثبت نشده است.'
          )
        : local.reports.map((report) =>
            h(
              'div',
              {
                key: report.pk,
                style: {
                  padding: '8px 0',
                  borderBottom: '1px solid var(--mantine-color-default-border)'
                }
              },
              h(
                'div',
                { style: { fontWeight: 700 } },
                `${report.report_number || 'بدون شماره'} — ${report.inspector_name}`
              ),
              h(
                'div',
                { style: { fontSize: 13, color: 'var(--mantine-color-text)' } },
                `${faDate(report.report_date)} • ${report.result_label} • تأییدشده ${qty(
                  report.verified_quantity
                )} • ردشده ${qty(report.rejected_quantity)}` +
                  (report.order_reference
                    ? ` • حوالهٔ ${report.order_reference} • مجری: ${
                        report.contractor_name || 'بدون مجری'
                      }${report.contractor_side ? ` (${report.contractor_side})` : ''}` +
                      (report.recipient_name
                        ? ` • تحویل گیرنده: ${report.recipient_name}`
                        : '')
                    : ' • مجری: کل پرونده')
              ),
              report.comment
                ? h('div', { style: { fontSize: 13, marginTop: 4 } }, report.comment)
                : null
            )
          )
    ),

    h(
      'div',
      { style: cardStyle },
      h('h4', { style: { marginTop: 0 } }, 'تاریخچهٔ تأیید تراز'),
      (local.approvals || []).length === 0
        ? h(
            'div',
            { style: { color: 'var(--mantine-color-dimmed)' } },
            'تراز پروژه هنوز تأیید نشده است.'
          )
        : local.approvals.map((item) =>
            h(
              'div',
              {
                key: item.pk,
                style: {
                  padding: '8px 0',
                  borderBottom: '1px solid var(--mantine-color-default-border)'
                }
              },
              h(
                'div',
                { style: { fontWeight: 700 } },
                `${item.approved_by_name} — تراز ${qty(item.balance_at_approval)}`
              ),
              h(
                'div',
                { style: { fontSize: 13, color: 'var(--mantine-color-text)' } },
                new Date(item.approved_at).toLocaleString('fa-IR')
              ),
              item.note
                ? h('div', { style: { fontSize: 13, marginTop: 4 } }, item.note)
                : null
            )
          )
    ),

    reportOpen
      ? h(ReportForm, {
          context,
          caseData: local,
          lookup,
          onClose: () => setReportOpen(false),
          onSaved: (data) => {
            setReportOpen(false);
            apply(data);
          },
          notify
        })
      : null,

    addOrderOpen
      ? h(AddOrderForm, {
          context,
          caseData: local,
          lookup,
          onClose: () => setAddOrderOpen(false),
          onSaved: (data) => {
            setAddOrderOpen(false);
            apply(data);
          },
          notify
        })
      : null,

    contractorOpen
      ? h(ContractorForm, {
          casePk: local.pk,
          contractor: editingContractor,
          companies: lookup.companies,
          defaultPrimary: !(local.contractors || []).some(
            (item) => item.pk && item.active && item.is_primary
          ),
          onClose: () => {
            setContractorOpen(false);
            setEditingContractor(null);
          },
          onSaved: apply,
          notify,
          context
        })
      : null,

    requirementOpen
      ? h(RequirementForm, {
          casePk: local.pk,
          requirement: editingRequirement,
          parts: lookup.parts,
          contractors: (local.contractors || []).filter((item) => item.pk && item.active),
          onClose: () => {
            setRequirementOpen(false);
            setEditingRequirement(null);
          },
          onSaved: apply,
          notify,
          context
        })
      : null,

    transferOpen
      ? h(TransferForm, {
          caseData: local,
          contractors: (local.contractors || []).filter((item) => item.pk && item.active),
          parts: lookup.parts,
          onClose: () => setTransferOpen(false),
          onSaved: apply,
          notify,
          context
        })
      : null
  );
}

/* ------------------------------------------------------------------ */
/* Attach an order                                                     */
/* ------------------------------------------------------------------ */

function AddOrderForm(props) {
  const h = React.createElement;
  const { useState } = React;
  const { context, caseData, lookup, onClose, onSaved, notify } = props;
  const api = context.api;

  const activeContractors = (caseData.contractors || []).filter(
    (item) => item.pk && item.active
  );
  const [order, setOrder] = useState('');
  const [role, setRole] = useState('out');
  const [contractor, setContractor] = useState(
    activeContractors.length === 1 ? String(activeContractors[0].pk) : ''
  );
  const [busy, setBusy] = useState(false);
  // Names typed on the order: «نام پیمانکار (مجری)» و «نام تحویل گیرنده».
  // The contractor name defaults to the chosen executor on the server side.
  const [contractorName, setContractorName] = useState('');
  const [recipientName, setRecipientName] = useState('');

  const attached = new Set((caseData.links || []).map((link) => link.order));

  const available = (lookup.orders || []).filter((item) => !attached.has(item.pk));

  const submit = async () => {
    if (activeContractors.length && !contractor) {
      notify('برای این پرونده مجری تحویل‌گیرنده یا برگشت‌دهنده را انتخاب کنید', 'error');
      return;
    }

    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${caseData.pk}/orders/`, {
        order: order ? Number(order) : null,
        role,
        contractor: contractor ? Number(contractor) : null,
        contractor_name: contractorName.trim() || null,
        recipient_name: recipientName.trim() || null
      });

      if (!response.data.success) {
        notify(response.data.error || 'خطا در افزودن حواله', 'error');
        return;
      }

      onSaved(response.data);
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در افزودن حواله', 'error');
    } finally {
      setBusy(false);
    }
  };

  return h(
    'div',
    { style: overlayStyle },
    h(
      'div',
      { style: { ...modalStyle, width: 520 } },
      h('h3', { style: { marginTop: 0 } }, 'افزودن حواله به پرونده'),
      h(
        'div',
        { style: hintStyle },
        'هر تعداد حواله می‌توانید اضافه کنید؛ تراز از جمع همهٔ آن‌ها حساب می‌شود. ' +
          'یک حواله فقط به یک پرونده تعلق می‌گیرد.'
      ),
      h(
        Field,
        { label: 'حواله', type: 'select', value: order, onChange: (e) => setOrder(e.target.value), required: true },
        h('option', { value: '' }, '— انتخاب کنید —'),
        available.map((item) =>
          h(
            'option',
            { key: item.pk, value: item.pk },
            `${item.reference}${item.consume ? ' — مصرف موجودی' : ''}${
              item.destination ? ' — ' + item.destination : ''
            }${item.recipient_name ? ' — تحویل گیرنده: ' + item.recipient_name : ''}`
          )
        )
      ),
      h(
        Field,
        { label: 'نقش این حواله', type: 'select', value: role, onChange: (e) => setRole(e.target.value) },
        (lookup.roles || []).map((item) =>
          h('option', { key: item.value, value: item.value }, item.label)
        )
      ),
      activeContractors.length
        ? h(
            Field,
            {
              label: 'مجری',
              type: 'select',
              value: contractor,
              onChange: (e) => setContractor(e.target.value),
              required: true
            },
            h('option', { value: '' }, '— انتخاب مجری —'),
            activeContractors.map((item) =>
              h(
                'option',
                { key: item.pk, value: item.pk },
                item.display_name + ' — ' + item.company_name
              )
            )
          )
        : null,
      h(Field, {
        label: 'نام پیمانکار (مجری)',
        value: contractorName,
        onChange: (e) => setContractorName(e.target.value),
        hint: 'اگر خالی بماند، نام مجری انتخاب‌شده ثبت می‌شود.'
      }),
      h(Field, {
        label: 'نام تحویل گیرنده',
        value: recipientName,
        onChange: (e) => setRecipientName(e.target.value),
        hint: 'در خروجی اکسل پرونده، ستون «تحویل گیرنده» را پر می‌کند.'
      }),
      h(
        'div',
        { style: hintStyle },
        role === 'consume'
          ? 'حوالهٔ مصرف باید در سامانه تیک «مصرف موجودی» داشته باشد.'
          : 'حوالهٔ خروج و برگشت نباید تیک «مصرف موجودی» داشته باشند.'
      ),
      h(
        'div',
        { style: { display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 16 } },
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'انصراف'),
        h(
          'button',
          {
            type: 'button',
            style: primaryButton,
            disabled: busy || !order || (activeContractors.length > 0 && !contractor),
            onClick: submit
          },
          busy ? 'در حال ذخیره…' : 'افزودن'
        )
      )
    )
  );
}

/* ------------------------------------------------------------------ */
/* Inspector report                                                    */
/* ------------------------------------------------------------------ */

function ReportForm(props) {
  const h = React.createElement;
  const { useState } = React;
  const { context, caseData, lookup, onClose, onSaved, notify } = props;
  const api = context.api;

  const today = new Date().toISOString().slice(0, 10);
  const consumeLinks = (caseData.links || []).filter(
    (link) => link.role === 'consume'
  );

  const [form, setForm] = useState({
    order: consumeLinks.length === 1 ? String(consumeLinks[0].order) : '',
    report_number: '',
    report_date: today,
    inspector: caseData.inspector || '',
    inspector_name: caseData.inspector_name || '',
    result: 'approved',
    verified_quantity: caseData.consumed || 0,
    rejected_quantity: 0,
    comment: ''
  });
  const [busy, setBusy] = useState(false);

  const update = (key) => (event) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  const submit = async () => {
    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${caseData.pk}/report/`, {
        ...form,
        order: form.order ? Number(form.order) : null,
        inspector: form.inspector ? Number(form.inspector) : null,
        verified_quantity: Number(form.verified_quantity || 0),
        rejected_quantity: Number(form.rejected_quantity || 0)
      });

      if (!response.data.success) {
        notify(response.data.error || 'خطا در ثبت گزارش', 'error');
        return;
      }

      onSaved(response.data);
    } catch (err) {
      notify(err?.response?.data?.error || 'خطا در ثبت گزارش', 'error');
    } finally {
      setBusy(false);
    }
  };

  return h(
    'div',
    { style: overlayStyle },
    h(
      'div',
      { style: { ...modalStyle, width: 540 } },
      h('h3', { style: { marginTop: 0 } }, 'ثبت گزارش بازرس'),
      consumeLinks.length > 0
        ? h(
            Field,
            {
              label: 'حوالهٔ مصرف (اختیاری)',
              type: 'select',
              value: form.order,
              onChange: update('order'),
              hint:
                'با انتخاب حواله، این گزارش فقط همان مصرف را پوشش می‌دهد و ' +
                'موجودی برای موج‌های بعدی باز می‌ماند'
            },
            h('option', { value: '' }, '— بدون اتصال به حواله —'),
            consumeLinks.map((link) =>
              h(
                'option',
                { key: link.pk, value: link.order },
                `${link.reference} — ${qty(link.quantity)}` +
                  (link.recipient_name ? ` — تحویل گیرنده: ${link.recipient_name}` : '')
              )
            )
          )
        : null,
      h(
        Field,
        { label: 'شمارهٔ گزارش', value: form.report_number, onChange: update('report_number'), placeholder: 'خودکار: IR-0001' }
      ),
      h(Field, {
        label: 'تاریخ بازدید',
        type: 'date',
        value: form.report_date,
        onChange: update('report_date')
      }),
      h(
        Field,
        {
          label: 'بازرس',
          type: 'select',
          value: form.inspector,
          onChange: update('inspector'),
          hint: 'اگر خالی بماند بازرس پرونده ثبت می‌شود'
        },
        h('option', { value: '' }, '—'),
        (lookup.inspectors || []).map((item) =>
          h('option', { key: item.pk, value: item.pk }, item.name)
        )
      ),
      h(
        Field,
        { label: 'نتیجه', type: 'select', value: form.result, onChange: update('result') },
        RESULT_OPTIONS.map(([value, label]) => h('option', { key: value, value }, label))
      ),
      h(Field, {
        label: 'مقدار تأییدشده',
        type: 'number',
        value: form.verified_quantity,
        onChange: update('verified_quantity')
      }),
      h(Field, {
        label: 'مقدار ردشده',
        type: 'number',
        value: form.rejected_quantity,
        onChange: update('rejected_quantity')
      }),
      h(Field, {
        label: 'توضیحات',
        type: 'textarea',
        value: form.comment,
        onChange: update('comment')
      }),
      h(
        'div',
        { style: { display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 16 } },
        h('button', { type: 'button', style: secondaryButton, onClick: onClose }, 'انصراف'),
        h(
          'button',
          { type: 'button', style: primaryButton, disabled: busy, onClick: submit },
          busy ? 'در حال ثبت…' : 'ثبت گزارش'
        )
      )
    )
  );
}

/* ------------------------------------------------------------------ */
/* Small presentational helpers                                        */
/* ------------------------------------------------------------------ */

function Field(props) {
  const h = React.createElement;
  const { label, type, value, onChange, placeholder, hint, required, children } = props;

  const common = {
    value: value ?? '',
    onChange,
    placeholder,
    style: { ...inputStyle, width: '100%' }
  };

  let control;

  if (type === 'select') {
    control = h('select', common, children);
  } else if (type === 'textarea') {
    control = h('textarea', { ...common, rows: 3 });
  } else {
    control = h('input', { ...common, type: type || 'text' });
  }

  return h(
    'label',
    { style: { display: 'block', marginBottom: 10 } },
    h(
      'div',
      { style: { fontSize: 13, color: 'var(--mantine-color-text)', marginBottom: 4 } },
      label,
      required ? h('span', { style: { color: 'var(--mantine-color-red-6)' } }, ' *') : null
    ),
    control,
    hint
      ? h(
          'div',
          { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)', marginTop: 2 } },
          hint
        )
      : null
  );
}

function info(label, value) {
  return React.createElement(
    'div',
    null,
    React.createElement(
      'div',
      { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)' } },
      label
    ),
    React.createElement('div', { style: { fontWeight: 600 } }, fa(value))
  );
}

function bigNumber(label, value, color) {
  return React.createElement(
    'div',
    null,
    React.createElement(
      'div',
      { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)' } },
      label
    ),
    React.createElement(
      'div',
      { style: { fontSize: 24, fontWeight: 800, color } },
      qty(value)
    )
  );
}

/* ------------------------------------------------------------------ */
/* Styles                                                              */
/* ------------------------------------------------------------------ */

const pageStyle = { padding: 16, fontFamily: 'Vazirmatn, system-ui, sans-serif' };

const headerStyle = {
  display: 'flex',
  justifyContent: 'space-between',
  alignItems: 'center',
  marginBottom: 16
};

const cardStyle = {
  padding: 12,
  border: '1px solid var(--mantine-color-default-border)',
  borderRadius: 8,
  background: 'var(--mantine-color-default)'
};

const tableStyle = {
  width: '100%',
  borderCollapse: 'collapse',
  fontSize: 13,
  background: 'var(--mantine-color-default)',
  border: '1px solid var(--mantine-color-default-border)',
  borderRadius: 8,
  overflow: 'hidden'
};

const thStyle = {
  textAlign: 'right',
  padding: '8px 10px',
  background: 'var(--mantine-color-default-hover)',
  borderBottom: '1px solid var(--mantine-color-default-border)',
  fontWeight: 700
};

const tdStyle = {
  padding: '6px 10px',
  borderBottom: '1px solid var(--mantine-color-default-border)',
  textAlign: 'right'
};

const pillStyle = {
  display: 'inline-block',
  padding: '2px 10px',
  borderRadius: 12,
  fontSize: 12,
  fontWeight: 600,
  color: 'var(--mantine-color-body)'
};

const hintStyle = {
  fontSize: 12,
  color: 'var(--mantine-color-dimmed)',
  lineHeight: 1.7
};

const inputStyle = {
  padding: '5px 8px',
  border: '1px solid var(--mantine-color-default-border)',
  borderRadius: 6,
  fontSize: 13,
  fontFamily: 'inherit',
  // Without an explicit background/colour the browser renders native white
  // inputs, which glare in the dark scheme.
  background: 'var(--mantine-color-default)',
  color: 'var(--mantine-color-text)'
};

const primaryButton = {
  padding: '7px 16px',
  borderRadius: 6,
  border: 'none',
  background: 'var(--mantine-primary-color-filled)',
  color: 'var(--mantine-primary-color-contrast)',
  cursor: 'pointer',
  fontSize: 13,
  fontWeight: 600
};

const secondaryButton = {
  padding: '7px 16px',
  borderRadius: 6,
  border: '1px solid var(--mantine-color-default-border)',
  background: 'var(--mantine-color-default)',
  color: 'var(--mantine-color-text)',
  cursor: 'pointer',
  fontSize: 13
};

const overlayStyle = {
  position: 'fixed',
  inset: 0,
  background: 'rgba(0,0,0,0.45)',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  zIndex: 4000
};

const modalStyle = {
  background: 'var(--mantine-color-default)',
  borderRadius: 10,
  padding: 20,
  maxHeight: '85vh',
  overflowY: 'auto',
  maxWidth: '92vw'
};

const ROLE_COLORS = {
  out: 'var(--mantine-primary-color-filled)',
  consume: 'var(--mantine-color-green-6)',
  return: 'var(--mantine-color-blue-6)'
};
