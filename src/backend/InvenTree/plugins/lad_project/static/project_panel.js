/**
 * Project case panel, injected into the transfer order detail page.
 *
 * v2 design - "the exit orders have the attach form highlighted":
 * - When the order is attached to a case: full case summary, the current
 *   order card, and role sections (out / consume / return) listing the
 *   attached orders per role.
 * - When it is not attached: a high-prominence promo card with the
 *   "افزودن حوالهٔ به پرونده" action (the order must first be attached via
 *   the plug-in dashboard).
 *
 * Colour rules: never hard-code a colour. Everything is expressed through
 * Mantine CSS variables so the panel follows the light/dark scheme of the host.
 */

const SLUG = 'lad-project';
const BASE = `/plugin/${SLUG}/api`;

const ROLE_COLORS = {
  out: 'var(--mantine-primary-color-filled)',
  consume: 'var(--mantine-color-green-6)',
  return: 'var(--mantine-color-blue-6)'
};

function qty(value) {
  if (value === null || value === undefined) return '—';

  const n = Number(value);

  if (Number.isNaN(n)) return String(value);

  return n.toLocaleString('fa-IR', { maximumFractionDigits: 3 });
}

export function renderPanel(context) {
  // The plug-in loader calls this inline, so hooks must live in a component.
  return React.createElement(ProjectCasePanel, { context });
}

function ProjectCasePanel({ context }) {
  const h = React.createElement;
  const { useState, useEffect, useCallback } = React;

  const api = context.api;
  const orderId = context?.model?.pk ?? context?.id;

  const [data, setData] = useState(null);
  const [lookup, setLookup] = useState(null);
  const [cases, setCases] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const [attachCaseId, setAttachCaseId] = useState(null);
  const [attachRole, setAttachRole] = useState(null);
  const [attachContractor, setAttachContractor] = useState(null);
  // Names typed on this order: the contractor (مجری) and the recipient
  // (تحویل گیرنده). They are stored on the order and printed in the Excel
  // export of the project case.
  const [party, setParty] = useState({ contractor: '', recipient: '' });
  const [partyBusy, setPartyBusy] = useState(false);
  const [partyMessage, setPartyMessage] = useState(null);

  const roleLabel = (role) =>
    (lookup?.roles || []).find((r) => r.value === role)?.label || role;

  const load = useCallback(async () => {
    if (!orderId) {
      setLoading(false);
      return;
    }

    setLoading(true);

    try {
      const [orderR, caseR] = await Promise.all([
        api.get(`${BASE}/order/${orderId}/`),
        api.get(`${BASE}/order/${orderId}/case/`)
      ]);

      setData({
        order: orderR.data.order,
        case: caseR.data.case,
        link: caseR.data.link
      });
      setParty({
        contractor: orderR.data.order.contractor_name || '',
        recipient: orderR.data.order.recipient_name || ''
      });
      setError(null);
    } catch (err) {
      setError(err?.response?.data?.error || err?.message || String(err));
    } finally {
      setLoading(false);
    }
  }, [api, orderId]);

  const loadLookup = async () => {
    try {
      const response = await api.get(`${BASE}/lookup/`);
      setLookup(response.data);
    } catch (err) {
      /* optional */
    }
  };

  const loadCases = async () => {
    try {
      const response = await api.get(`${BASE}/case/`);
      setCases(response.data.cases || []);
    } catch (err) {
      setCases([]);
    }
  };

  useEffect(() => {
    load();
    loadLookup();
    loadCases();
  }, [load]);

  const attach = async (roleOverride) => {
    const caseId = attachCaseId || (cases || []).find((c) => c.is_open)?.pk;
    const role = roleOverride || attachRole || 'out';
    const chosenCase = (cases || []).find((c) => String(c.pk) === String(caseId));
    const contractorOptions = chosenCase?.contractor_options || [];
    const siteMatch = contractorOptions.find(
      (item) => String(item.company) === String(data?.order?.site_company_id)
    );
    const contractorId =
      attachContractor &&
      contractorOptions.some((item) => String(item.pk) === String(attachContractor))
        ? attachContractor
        : siteMatch?.pk || contractorOptions[0]?.pk;

    if (!caseId) return;

    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${caseId}/orders/`, {
        order: Number(orderId),
        role,
        contractor: contractorId ? Number(contractorId) : null
      });

      if (!response.data.success) {
        setMessage(response.data.error || 'خطا در اتصال حواله');
        return;
      }

      const case_ = response.data.case;

      setData((prev) => (prev ? { ...prev, case: case_ } : prev));
      setMessage(
        `حوالهٔ ${data?.order?.reference || orderId} با نقش «${roleLabel(role)}» ` +
          `به پروندهٔ ${case_?.reference} متصل شد.`
      );

      // The server fills the contractor name from the chosen case executor
      // when the order carried none, so read the order back.
      const refreshed = await api.get(`${BASE}/order/${orderId}/`);

      setParty({
        contractor: refreshed.data.order.contractor_name || '',
        recipient: refreshed.data.order.recipient_name || ''
      });
    } catch (err) {
      setMessage(err?.response?.data?.error || 'خطا در اتصال حواله');
    } finally {
      setBusy(false);
    }
  };

  const saveParty = async () => {
    setPartyBusy(true);
    setPartyMessage(null);

    try {
      const response = await api.post(`${BASE}/order/${orderId}/party/`, {
        contractor_name: party.contractor,
        recipient_name: party.recipient
      });

      if (!response.data.success) {
        setPartyMessage({
          kind: 'error',
          text: response.data.error || 'خطا در ذخیرهٔ نام پیمانکار و تحویل گیرنده'
        });
        return;
      }

      const saved = response.data.party || {};

      setParty({
        contractor: saved.contractor_name || '',
        recipient: saved.recipient_name || ''
      });
      setData((prev) =>
        prev
          ? {
              ...prev,
              order: {
                ...prev.order,
                contractor_name: saved.contractor_name || '',
                recipient_name: saved.recipient_name || ''
              }
            }
          : prev
      );
      setPartyMessage({ kind: 'ok', text: 'نام پیمانکار و تحویل گیرنده ذخیره شد.' });
    } catch (err) {
      setPartyMessage({
        kind: 'error',
        text: err?.response?.data?.error || 'خطا در ذخیرهٔ نام پیمانکار و تحویل گیرنده'
      });
    } finally {
      setPartyBusy(false);
    }
  };

  // «نام پیمانکار (مجری)» و «نام تحویل گیرنده» — the two fields the warehouse
  // clerk fills on the goods order. Shown whether or not the order is already
  // attached to a case.
  const renderParty = () => {
    const order = data?.order || {};
    const editable = Boolean(lookup?.can_edit);

    const note = partyMessage
      ? h(
          'div',
          {
            style: {
              marginTop: 6,
              fontSize: 12,
              color:
                partyMessage.kind === 'ok'
                  ? 'var(--mantine-color-green-6)'
                  : 'var(--mantine-color-red-light-color)'
            }
          },
          partyMessage.text
        )
      : null;

    if (!editable) {
      return h(
        'div',
        { style: { ...cardStyle, marginTop: 12 } },
        h('div', { style: { fontWeight: 700, marginBottom: 4 } }, 'پیمانکار و تحویل گیرنده'),
        h(
          'div',
          { style: { fontSize: 13 } },
          `پیمانکار (مجری): ${order.contractor_name || '—'} • تحویل گیرنده: ${
            order.recipient_name || '—'
          }`
        ),
        h(
          'div',
          { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)', marginTop: 4 } },
          'برای ویرایش، عضو گروه «مدیر انبار» یا «انباردار و اپراتور انبار» باشید.'
        )
      );
    }

    const caseExecutor = data?.link?.contractor_name || '';

    return h(
      'div',
      { style: { ...cardStyle, marginTop: 12 } },
      h(
        'div',
        { style: { fontWeight: 700, marginBottom: 4 } },
        'پیمانکار (مجری) و تحویل گیرنده'
      ),
      h(
        'div',
        { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)', marginBottom: 8 } },
        'این دو نام روی همین حواله ثبت می‌شوند و در خروجی اکسل پروندهٔ پروژه نمایش داده می‌شوند.' +
          (caseExecutor
            ? ` اگر نام پیمانکار خالی بماند، مجری پرونده («${caseExecutor}») در گزارش درج می‌شود.`
            : '')
      ),
      h(
        'div',
        { style: { display: 'grid', gap: 10, gridTemplateColumns: '1fr 1fr' } },
        h(
          'div',
          null,
          h('div', { style: labelStyle }, 'نام پیمانکار (مجری)'),
          h('input', {
            type: 'text',
            style: selectStyle,
            value: party.contractor,
            placeholder: 'نام پیمانکار / مجری',
            onChange: (event) =>
              setParty((prev) => ({ ...prev, contractor: event.target.value }))
          })
        ),
        h(
          'div',
          null,
          h('div', { style: labelStyle }, 'نام تحویل گیرنده'),
          h('input', {
            type: 'text',
            style: selectStyle,
            value: party.recipient,
            placeholder: 'نام تحویل گیرنده در محل پروژه',
            onChange: (event) =>
              setParty((prev) => ({ ...prev, recipient: event.target.value }))
          })
        )
      ),
      h(
        'div',
        { style: { marginTop: 8, display: 'flex', alignItems: 'center', gap: 10 } },
        h(
          'button',
          {
            type: 'button',
            style: primaryButton,
            disabled: partyBusy,
            onClick: saveParty
          },
          partyBusy ? 'در حال ذخیره…' : 'ذخیرهٔ نام‌ها'
        ),
        note
      )
    );
  };

  if (loading) {
    return h(
      'div',
      { style: { padding: 12, color: 'var(--mantine-color-dimmed)' }, dir: 'rtl' },
      'در حال بارگذاری…'
    );
  }

  if (error) {
    return h(
      'div',
      { style: { padding: 12, color: 'var(--mantine-color-red-light-color)' }, dir: 'rtl' },
      `خطا: ${error}`
    );
  }

  if (!data?.case) {
    // The order is not attached to any case: the promo card, highlighted
    // with the "فرم افزودن حوالهٔ به پرونده" form so the exit orders can be
    // attached directly from here.
    const order = data?.order || {};
    const openCases = (cases || []).filter((c) => c.is_open);
    const allowedRoles = order.consume ? ['consume'] : ['out', 'return'];
    const activeRole = attachRole || allowedRoles[0];
    const chosenCaseId = attachCaseId || (openCases[0] ? openCases[0].pk : null);
    const chosenCase = openCases.find(
      (item) => String(item.pk) === String(chosenCaseId)
    );
    const contractorOptions = chosenCase?.contractor_options || [];
    const siteMatch = contractorOptions.find(
      (item) => String(item.company) === String(order.site_company_id)
    );
    const activeContractor =
      attachContractor &&
      contractorOptions.some((item) => String(item.pk) === String(attachContractor))
        ? attachContractor
        : siteMatch?.pk || contractorOptions[0]?.pk || '';
    const contractorLabel =
      activeRole === 'return'
        ? 'مجری تحویل‌دهنده'
        : activeRole === 'consume'
          ? 'مجری تحویل‌گیرنده (مصرف‌کننده)'
          : 'مجری تحویل‌گیرنده';

    return h(
      'div',
      { style: boxStyle, dir: 'rtl' },
      h(
        'div',
        { style: promoCard },
        h('h4', { style: { margin: 0, fontSize: 16, fontWeight: 700 } }, 'این حواله به پروندهٔ پروژه‌ای متصل نیست'),
        h(
          'p',
          { style: { margin: '8px 0 0', color: 'var(--mantine-color-dimmed)', fontSize: 13 } },
          `حوالهٔ ${order.reference || ''} برای پروژه‌ای باز نشده است. پروندهٔ جدید ` +
            'برای این پروژه را در پنل «پرونده‌های پروژه» بسازید، سپس این حواله را اضافه کنید.'
        ),
        lookup?.can_edit && openCases.length > 0
          ? h(
              'div',
              { style: attachFormStyle },
              h('div', { style: { fontWeight: 700, marginBottom: 10 } }, 'فرم افزودن حوالهٔ به پرونده'),
              h(
                'div',
                { style: { display: 'grid', gap: 10 } },
                h(
                  'div',
                  null,
                  h('div', { style: labelStyle }, 'پرونده'),
                  h(
                    'select',
                    {
                      style: selectStyle,
                      value: chosenCaseId || '',
                      onChange: (event) => setAttachCaseId(event.target.value)
                    },
                    openCases.map((c) =>
                      h(
                        'option',
                        { key: c.pk, value: c.pk },
                        `${c.reference} — ${c.title || ''} (${c.status_label})`
                      )
                    )
                  )
                ),
                h(
                  'div',
                  null,
                  h('div', { style: labelStyle }, 'نقش'),
                  h(
                    'select',
                    {
                      style: selectStyle,
                      value: activeRole,
                      onChange: (event) => setAttachRole(event.target.value)
                    },
                    allowedRoles.map((r) => h('option', { key: r, value: r }, roleLabel(r)))
                  )
                ),
                contractorOptions.length
                  ? h(
                      'div',
                      null,
                      h('div', { style: labelStyle }, contractorLabel),
                      h(
                        'select',
                        {
                          style: selectStyle,
                          value: activeContractor,
                          onChange: (event) => setAttachContractor(event.target.value)
                        },
                        contractorOptions.map((item) =>
                          h('option', { key: item.pk, value: item.pk }, item.name)
                        )
                      )
                    )
                  : h(
                      'div',
                      { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)' } },
                      chosenCase?.has_contractors
                        ? 'این پرونده مجری فعال ندارد؛ برای اتصال حواله ابتدا مجری را فعال کنید.'
                        : 'این پرونده هنوز مجری ندارد؛ حواله بدون مجری ثبت می‌شود.'
                    ),
                h(
                  'button',
                  {
                    type: 'button',
                    style: primaryButton,
                    disabled:
                      busy ||
                      !chosenCaseId ||
                      (contractorOptions.length > 0 && !activeContractor),
                    onClick: () => attach(activeRole)
                  },
                  busy ? 'در حال اتصال…' : `افزودن حوالهٔ ${roleLabel(activeRole)} به پرونده`
                )
              )
            )
          : h(
              'p',
              { style: { color: 'var(--mantine-color-dimmed)', fontSize: 13, margin: '8px 0 0' } },
              lookup?.can_edit
                ? 'پروندهٔ بازی برای این حواله وجود ندارد. یک پروندهٔ پروژهٔ باز بسازید، سپس حواله را اضافه کنید.'
                : 'برای افزودن حواله به پرونده، باید عضو گروه «مدیر انبار» یا «انباردار و اپراتور انبار» باشید.'
            )
      ),
      renderParty(),
      h(
        'a',
        { href: '/web/plugin/lad-project/cases', style: { fontSize: 13, fontWeight: 600 } },
        'رفتن به پرونده‌های پروژه'
      )
    );
  }

  const case_ = data.case;
  const order = data.order;
  const links = case_.links || [];

  // For the current order, work out whether it is attached and in which role.
  const currentLink = links.find((l) => l.order === Number(orderId));

  return h(
    'div',
    { style: boxStyle, dir: 'rtl' },
    // ── Header: case summary ────────────────────────────────────────────────
    h(
      'div',
      { style: headerStyle },
      h(
        'div',
        null,
        h(
          'h3',
          { style: { margin: 0, fontSize: 16, fontWeight: 700 } },
          `${case_.reference} — ${case_.title}`
        ),
        h(
          'div',
          { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)', marginTop: 4 } },
          `${case_.project_code_label} • بازرس: ${case_.inspector_name} • مجریان: ${
            (case_.contractor_names || []).join('، ') || 'بدون مجری'
          }`
        )
      ),
      h(
        'a',
        { href: '/web/plugin/lad-project/cases', style: { fontSize: 13, fontWeight: 600 } },
        'پرونده‌های پروژه'
      )
    ),

    // ── Contractor / recipient of this order ────────────────────────────────
    renderParty(),

    // Balance summary
    h(
      'div',
      { style: { marginTop: 12, padding: '8px 10px', borderRadius: 6, background: 'var(--mantine-color-default)', fontSize: 13 } },
      `تراز باقی‌مانده: ${qty(case_.balance)} — خروج: ${qty(case_.outgoing)} — ` +
        `مصرف: ${qty(case_.consumed)} — برگشت: ${qty(case_.returned)}`
    ),

    // ── Current order card ─────────────────────────────────────────────────
    h(
      'div',
      { style: cardStyle, marginTop: 12 },
      h('div', { style: { fontWeight: 600, marginBottom: 4 } }, `حوالهٔ فعلی: ${order.reference}`),
      h(
        'div',
        { style: { fontSize: 12, color: 'var(--mantine-color-dimmed)' } },
        `${order.status_label} • مقدار منتقل شده: ${qty(order.moved)}` +
          (order.destination ? ` • مقصد: ${order.destination}` : '') +
          (order.site_name
            ? ` • کارگاه پیمانکار: ${order.site_name} (${order.site_company})`
            : '') +
          (currentLink
            ? ` • مجری: ${currentLink.contractor_name || 'بدون مجری'}${
                currentLink.contractor_side ? ` (${currentLink.contractor_side})` : ''
              }`
            : '')
      )
    ),

    // The destination workshop names its contractor; when the case charges the
    // order to a different executor, say so instead of hiding it in the report.
    currentLink &&
    order.site_company_id &&
    currentLink.contractor_company &&
    order.site_company_id !== currentLink.contractor_company
      ? h(
          'div',
          {
            style: {
              marginTop: 10,
              padding: '8px 10px',
              borderRadius: 6,
              fontSize: 12,
              background: 'var(--mantine-color-yellow-light)',
              color: 'var(--mantine-color-yellow-light-color)'
            }
          },
          `کارگاه این حواله به پیمانکار «${order.site_company}» تعلق دارد، اما حواله ` +
            `به مجری «${currentLink.contractor_name}» حساب شده است. مقصد حواله یا ` +
            'مجری آن را اصلاح کنید.'
        )
      : null,

    // ── Role sections ──────────────────────────────────────────────────────
    [
      {
        role: 'out',
        title: 'حواله‌های خروج به پروژه',
        hint: 'حوالهٔ خروج بار را از انبار به محل پروژه می‌فرستد.'
      },
      {
        role: 'consume',
        title: 'حواله‌های مصرف/نصاعت',
        hint: 'حوالهٔ مصرف/نصاعت کالا را در محل پروژه جایگزین انبار می‌کند.'
      },
      {
        role: 'return',
        title: 'حواله‌های برگشت به انبار',
        hint: 'مابقی کالای پروژه که برمی‌گردد به انبار.'
      }
    ].map((section) =>
      renderRoleSection({
        section,
        case_,
        links,
        currentLink,
                roleLabel,
        qty
      })
    ),

    // ── Message area (after a successful attach) ────────────────────────────
    message
      ? h(
          'div',
          {
            style: {
              marginTop: 12,
              padding: '8px 10px',
              borderRadius: 6,
              background: 'var(--mantine-color-blue-light)',
              color: 'var(--mantine-color-blue-light-color)',
              fontSize: 13
            }
          },
          message
        )
      : null
  );
}

function renderRoleSection(props) {
  const h = React.createElement;
  const { section, case_, links, currentLink, roleLabel, qty } = props;

  const attachedHere = links
    .filter((l) => l.role === section.role)
    .map((l) => orderForLink(l));

  const roleColor = ROLE_COLORS[section.role] || 'var(--mantine-color-dimmed)';

  return h(
    'div',
    { style: { marginTop: 16, padding: 10, borderRight: `4px solid ${roleColor}`, paddingRight: 12 } },
    h(
      'div',
      { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 } },
      h(
        'div',
        null,
        h('div', { style: { fontWeight: 700 } }, section.title),
        h(
          'div',
          { style: { fontSize: 11, color: 'var(--mantine-color-dimmed)', marginTop: 2 } },
          section.hint
        )
      )
    ),
    // Table of attached orders in this role
    attachedHere.length > 0
      ? h(
          'table',
          { style: { marginTop: 10, width: '100%', borderCollapse: 'collapse', fontSize: 13 } },
          h(
            'thead',
            null,
            h(
              'tr',
              null,
              [
                'حواله',
                'مجری (طرف تحویل)',
                'تحویل گیرنده',
                'وضعیت',
                'مقدار',
                'مقصد'
              ].map((title) =>
                h(
                  'th',
                  {
                    key: title,
                    style: {
                      ...tdStyle,
                      fontSize: 11,
                      color: 'var(--mantine-color-dimmed)',
                      fontWeight: 600
                    }
                  },
                  title
                )
              )
            )
          ),
          h(
            'tbody',
            null,
            attachedHere.map((item) =>
              h(
                'tr',
                { key: item.reference },
                h('td', { style: tdStyle }, item.reference),
                h(
                  'td',
                  { style: tdStyle },
                  h('div', null, item.contractor_name || 'بدون مجری'),
                  item.contractor_side
                    ? h(
                        'div',
                        {
                          style: {
                            fontSize: 10,
                            color: 'var(--mantine-color-dimmed)'
                          }
                        },
                        item.contractor_side
                      )
                    : null
                ),
                h('td', { style: tdStyle }, item.recipient_name || '—'),
                h('td', { style: tdStyle }, item.status_label),
                h('td', { style: tdStyle }, qty(item.moved)),
                h(
                  'td',
                  { style: { ...tdStyle, textAlign: 'left', fontSize: 12, color: 'var(--mantine-color-dimmed)' } },
                  item.destination || ''
                )
              )
            )
          )
        )
      : h('div', { style: { marginTop: 8, color: 'var(--mantine-color-dimmed)', fontSize: 13 } }, 'حواله‌ای وصل نیست.'),

    // The current order is attached to this case with this role
    currentLink && currentLink.role === section.role
      ? h(
          'div',
          {
            style: {
              marginTop: 10,
              fontSize: 13,
              padding: '6px 8px',
              borderRadius: 6,
              background: 'var(--mantine-color-default)',
              color: 'var(--mantine-color-dimmed)',
              fontWeight: 600
            }
          },
          'این حواله با این نقش به پروندهٔ ' + case_.reference + ' متصل است.'
        )
      : null,

    // Current order is attached to a different role
    currentLink && currentLink.role !== section.role
      ? h(
          'div',
          {
            style: {
              marginTop: 10,
              fontSize: 13,
              padding: '6px 8px',
              borderRadius: 6,
              background: 'var(--mantine-color-default)',
              color: 'var(--mantine-color-dimmed)'
            }
          },
          `این حواله با نقش «${roleLabel(currentLink.role)}» به پروندهٔ «${case_.reference}» متصل است.`
        )
      : null
  );
}

function orderForLink(link) {
  const moved = link.moved !== undefined ? link.moved : link.quantity;

  return {
    reference: link.reference,
    status_label: link.status_label,
    moved: moved,
    destination: link.destination,
    contractor_name: link.contractor_name,
    contractor_side: link.contractor_side,
    order_contractor_name: link.order_contractor_name,
    recipient_name: link.recipient_name
  };
}

const boxStyle = {
  padding: 12,
  border: '1px solid var(--mantine-color-default-border)',
  borderRadius: 8,
  background: 'var(--mantine-color-default)'
};

const cardStyle = {
  padding: 10,
  border: '1px solid var(--mantine-color-default-border)',
  borderRadius: 6,
  background: 'var(--mantine-color-default)'
};

const promoCard = {
  padding: 16,
  border: '2px solid var(--mantine-primary-color-filled)',
  borderRadius: 8,
  background: 'var(--mantine-color-default)',
  textAlign: 'right'
};

const attachFormStyle = {
  marginTop: 12,
  padding: 12,
  border: '2px solid var(--mantine-primary-color-filled)',
  borderRadius: 8,
  background: 'var(--mantine-color-default)'
};

const selectStyle = {
  width: '100%',
  padding: '6px 10px',
  borderRadius: 6,
  border: '1px solid var(--mantine-color-default-border)',
  background: 'var(--mantine-color-default)',
  color: 'var(--mantine-color-text)',
  fontSize: 13
};

const labelStyle = {
  fontSize: 12,
  color: 'var(--mantine-color-dimmed)',
  marginBottom: 4
};

const headerStyle = {
  display: 'flex',
  justifyContent: 'space-between',
  alignItems: 'center',
  gap: 8
};

const tdStyle = {
  padding: '4px 8px',
  borderBottom: '1px solid var(--mantine-color-default-border)',
  textAlign: 'right',
  fontSize: 12
};

const primaryButton = {
  padding: '6px 14px',
  borderRadius: 6,
  border: 'none',
  background: 'var(--mantine-primary-color-filled)',
  color: 'var(--mantine-primary-color-contrast)',
  cursor: 'pointer',
  fontSize: 13,
  fontWeight: 600
};
