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

    if (!caseId) return;

    setBusy(true);

    try {
      const response = await api.post(`${BASE}/case/${caseId}/orders/`, {
        order: Number(orderId),
        role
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
    } catch (err) {
      setMessage(err?.response?.data?.error || 'خطا در اتصال حواله');
    } finally {
      setBusy(false);
    }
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
                h(
                  'button',
                  {
                    type: 'button',
                    style: primaryButton,
                    disabled: busy || !chosenCaseId,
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
          `${case_.project_code_label} • بازرس: ${case_.inspector_name}`
        )
      ),
      h(
        'a',
        { href: '/web/plugin/lad-project/cases', style: { fontSize: 13, fontWeight: 600 } },
        'پرونده‌های پروژه'
      )
    ),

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
          (order.destination ? ` • مقصد: ${order.destination}` : '')
      )
    ),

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
            'tbody',
            null,
            attachedHere.map((item) =>
              h(
                'tr',
                { key: item.reference },
                h('td', { style: tdStyle }, item.reference),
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
    destination: link.destination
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
