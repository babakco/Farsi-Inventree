"""Create and register Persian RTL + Jalali label and report templates for LADtelecom.

Upgrade-safe: templates live under MEDIA_ROOT/report/{label,report}/
without modifying upstream source templates in git. Uses installed Vazirmatn TTF and
the `{% load jalali %}` filters.
"""
import os

from django.conf import settings
from django.core.files.base import ContentFile

from common.models import InvenTreeSetting
from report.models import LabelTemplate, ReportTemplate

MEDIA_ROOT = str(settings.MEDIA_ROOT)
MEDIA_DIR = os.path.join(MEDIA_ROOT, 'report')
os.makedirs(f'{MEDIA_DIR}/label', exist_ok=True)
os.makedirs(f'{MEDIA_DIR}/report', exist_ok=True)

# Enable custom/built-in report printing globally
InvenTreeSetting.set_setting('REPORT_ENABLE', True, change_user=None)

LABEL_BASE_CSS = """
@page {
    margin: 0mm;
    size: {{ width }}mm {{ height }}mm;
}
body {
    font-family: 'Vazirmatn', 'DejaVu Sans', sans-serif;
    direction: rtl;
    margin: 0;
    padding: 0;
    color: #111;
    background: #fff;
}
.lbl {
    width: {{ width }}mm;
    height: {{ height }}mm;
    box-sizing: border-box;
    padding: 1.5mm;
    display: flex;
    flex-direction: row-reverse;
    align-items: center;
    justify-content: space-between;
    gap: 2mm;
}
.qr {
    width: calc({{ height }}mm - 3mm);
    height: calc({{ height }}mm - 3mm);
    image-rendering: pixelated;
}
.meta {
    flex: 1;
    overflow: hidden;
    font-size: 7.5pt;
    line-height: 1.35;
}
.title {
    font-weight: 700;
    font-size: 8.5pt;
    color: #1d2b3f;
    margin-bottom: 0.6mm;
}
.mono {
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
    font-weight: 600;
}
.sub {
    font-size: 6.5pt;
    color: #444;
}
"""

LABELS = [
    (
        'برچسب قطعه (QR) — لاد ارتباط',
        'برچسب فارسی راست‌به‌چپ قطعه همراه با کد QR و کد داخلی IPN',
        'part',
        'lad_part_label.html',
        65,
        28,
        '{% load l10n report barcode jalali %}\n'
        '<!DOCTYPE html><html dir="rtl" lang="fa"><head><meta charset="utf-8"><style>'
        + LABEL_BASE_CSS +
        '</style></head><body><div class="lbl">'
        '<img class="qr" src="{% qrcode qr_data %}" alt="QR">'
        '<div class="meta">'
        '<div class="title">لاد ارتباط قشم</div>'
        '<div><span class="mono">{{ part.name }}</span></div>'
        '{% if part.IPN %}<div class="sub">کد داخلی: <span class="mono">{{ part.IPN }}</span></div>{% endif %}'
        '<div class="sub">{{ part.description|truncatechars:42 }}</div>'
        '</div></div></body></html>',
    ),
    (
        'برچسب موجودی / حلقه / سریال (QR) — لاد ارتباط',
        'برچسب فارسی موجودی شامل قطعه، کد بچ/سریال، مقدار، محل و تاریخ جلالی',
        'stockitem',
        'lad_stockitem_label.html',
        70,
        32,
        '{% load l10n report barcode jalali %}\n'
        '<!DOCTYPE html><html dir="rtl" lang="fa"><head><meta charset="utf-8"><style>'
        + LABEL_BASE_CSS +
        '</style></head><body><div class="lbl">'
        '<img class="qr" src="{% qrcode qr_data %}" alt="QR">'
        '<div class="meta">'
        '<div class="title"><span class="mono">{{ part.name }}</span></div>'
        '{% if serial %}<div class="sub">سریال: <span class="mono">{{ serial }}</span></div>'
        '{% else %}<div class="sub">مقدار: <span class="mono">{{ quantity }} {{ part.units }}</span></div>{% endif %}'
        '{% if batch %}<div class="sub">بچ: <span class="mono">{{ batch }}</span></div>{% endif %}'
        '{% if item.location %}<div class="sub">محل: {{ item.location.name }}</div>{% endif %}'
        '<div class="sub">ثبت: <span class="mono">{{ item.creation_date|jalali }}</span></div>'
        '</div></div></body></html>',
    ),
    (
        'برچسب محل نگهداری انبار (QR) — لاد ارتباط',
        'برچسب شناسایی انبار، قفسه و محل نگهداری همراه با QR',
        'stocklocation',
        'lad_location_label.html',
        65,
        28,
        '{% load l10n report barcode %}\n'
        '<!DOCTYPE html><html dir="rtl" lang="fa"><head><meta charset="utf-8"><style>'
        + LABEL_BASE_CSS +
        '</style></head><body><div class="lbl">'
        '<img class="qr" src="{% qrcode qr_data %}" alt="QR">'
        '<div class="meta">'
        '<div class="title">{{ location.name }}</div>'
        '<div class="sub">{{ location.pathstring }}</div>'
        '{% if location.description %}<div class="sub">{{ location.description|truncatechars:44 }}</div>{% endif %}'
        '</div></div></body></html>',
    ),
]

REPORT_CSS = """
@page {
    size: {{ page_size|default:"A4" }};
    margin: 18mm 16mm 18mm 16mm;
    @bottom-left {
        content: "صفحه " counter(page) " از " counter(pages);
        font-family: 'Vazirmatn', sans-serif;
        font-size: 8pt;
        color: #555;
    }
    @bottom-right {
        content: "شرکت لاد ارتباط قشم — سامانه مدیریت انبار و تولید";
        font-family: 'Vazirmatn', sans-serif;
        font-size: 8pt;
        color: #555;
    }
}
body {
    font-family: 'Vazirmatn', 'DejaVu Sans', sans-serif;
    direction: rtl;
    text-align: right;
    font-size: 9.5pt;
    color: #1a202c;
    line-height: 1.55;
}
.hdr {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 2px solid #1d2b3f;
    padding-bottom: 8px;
    margin-bottom: 14px;
}
.hdr h1 {
    font-size: 14pt;
    margin: 0 0 4px 0;
    color: #1d2b3f;
}
.hdr .meta {
    font-size: 8.5pt;
    color: #4a5568;
}
.hdr img.logo {
    max-height: 15mm;
    max-width: 45mm;
}
.box {
    background: #f7f9fc;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 10px 12px;
    margin-bottom: 14px;
}
.grid {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 14px;
}
.grid td {
    padding: 4px 8px;
    border: none;
    vertical-align: top;
    font-size: 9pt;
}
table.items {
    width: 100%;
    border-collapse: collapse;
    margin-top: 6px;
    font-size: 8.8pt;
}
table.items th {
    background: #1d2b3f;
    color: #ffffff;
    padding: 7px 8px;
    border: 1px solid #1d2b3f;
    font-weight: 600;
    text-align: right;
}
table.items td {
    padding: 6px 8px;
    border: 1px solid #cbd5e1;
    vertical-align: middle;
}
table.items tr:nth-child(even) td {
    background: #f8fafc;
}
.mono {
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
    font-family: 'Vazirmatn', monospace;
}
.sign {
    margin-top: 24px;
    width: 100%;
    border-collapse: collapse;
}
.sign td {
    width: 33%;
    text-align: center;
    padding-top: 26px;
    border-top: 1px dashed #94a3b8;
    font-size: 8.5pt;
    color: #475569;
}
"""


def wrap_report(title_block, body_block):
    return (
        '{% load i18n report barcode inventree_extras jalali %}\n'
        '<!DOCTYPE html><html dir="rtl" lang="fa"><head><meta charset="utf-8"><style>'
        + REPORT_CSS +
        '</style></head><body>'
        '<div class="hdr">'
        '<div>' + title_block + '</div>'
        '<div><img class="logo" src="{% logo_image %}" alt="LADtelecom"></div>'
        '</div>'
        + body_block +
        '<table class="sign"><tr>'
        '<td>تنظیم‌کننده / مسئول مربوطه</td>'
        '<td>تأیید مدیر انبار / تولید</td>'
        '<td>تحویل‌گیرنده</td>'
        '</tr></table>'
        '</body></html>'
    )


REPORTS = [
    (
        'برگه سفارش خرید و برون‌سپاری — لاد ارتباط',
        'گزارش چاپی فارسی سفارش خرید و برون‌سپاری با تاریخ شمسی',
        'purchaseorder',
        'lad_purchase_order.html',
        'PO-{{ reference }}.pdf',
        wrap_report(
            '<h1>سفارش خرید / برون‌سپاری <span class="mono">{{ reference }}</span></h1>'
            '<div class="meta">تأمین‌کننده / پیمانکار: <b>{% if supplier %}{{ supplier.name }}{% else %}-{% endif %}</b> | تاریخ چاپ: <span class="mono">{{ date|jalali }}</span></div>',
            '<div class="box"><table class="grid"><tr>'
            '<td><b>وضعیت:</b> {{ order.get_status_display }}</td>'
            '<td><b>تاریخ صدور:</b> <span class="mono">{% if order.issue_date %}{{ order.issue_date|jalali }}{% else %}-{% endif %}</span></td>'
            '<td><b>تاریخ هدف:</b> <span class="mono">{% if order.target_date %}{{ order.target_date|jalali }}{% else %}-{% endif %}</span></td>'
            '</tr><tr>'
            '<td><b>انبار مقصد:</b> {% if order.destination %}{{ order.destination.pathstring }}{% else %}-{% endif %}</td>'
            '<td><b>کد پروژه:</b> <span class="mono">{% if order.project_code %}{{ order.project_code.code }}{% else %}-{% endif %}</span></td>'
            '<td><b>شرح:</b> {{ description }}</td>'
            '</tr></table></div>'
            '<table class="items"><thead><tr>'
            '<th>#</th><th>قطعه / کالا</th><th>کد تأمین‌کننده</th><th>تعداد</th><th>دریافت‌شده</th><th>قیمت واحد</th><th>جمع کل</th><th>توضیحات</th>'
            '</tr></thead><tbody>'
            '{% for line in lines.all %}<tr>'
            '<td class="mono">{{ forloop.counter }}</td>'
            '<td><b>{{ line.part.part.name }}</b><br><small>{{ line.part.part.description }}</small></td>'
            '<td class="mono">{{ line.part.SKU }}</td>'
            '<td class="mono">{% decimal line.quantity %}</td>'
            '<td class="mono">{% decimal line.received %}</td>'
            '<td class="mono">{% render_currency line.purchase_price decimal_places=2 %}</td>'
            '<td class="mono">{% render_currency line.total_line_price decimal_places=2 %}</td>'
            '<td>{{ line.notes }}</td>'
            '</tr>{% endfor %}'
            '</tbody></table>'
        ),
    ),
    (
        'حواله فروش و ارسال پروژه — لاد ارتباط',
        'حواله فارسی سفارش فروش، ارسال به مشتری یا پروژه داخلی شرکت با تاریخ شمسی',
        'salesorder',
        'lad_sales_order.html',
        'SO-{{ reference }}.pdf',
        wrap_report(
            '<h1>حواله سفارش فروش / ارسال پروژه <span class="mono">{{ reference }}</span></h1>'
            '<div class="meta">مشتری / واحد تحویل‌گیرنده: <b>{% if customer %}{{ customer.name }}{% else %}-{% endif %}</b> | تاریخ چاپ: <span class="mono">{{ date|jalali }}</span></div>',
            '<div class="box"><table class="grid"><tr>'
            '<td><b>وضعیت:</b> {{ order.get_status_display }}</td>'
            '<td><b>تاریخ ثبت:</b> <span class="mono">{% if order.creation_date %}{{ order.creation_date|jalali }}{% else %}-{% endif %}</span></td>'
            '<td><b>تاریخ هدف:</b> <span class="mono">{% if order.target_date %}{{ order.target_date|jalali }}{% else %}-{% endif %}</span></td>'
            '</tr><tr>'
            '<td><b>کد پروژه:</b> <span class="mono">{% if order.project_code %}{{ order.project_code.code }}{% else %}-{% endif %}</span></td>'
            '<td colspan="2"><b>شرح:</b> {{ description }}</td>'
            '</tr></table></div>'
            '<table class="items"><thead><tr>'
            '<th>#</th><th>قطعه / محصول</th><th>واحد</th><th>تعداد سفارش</th><th>ارسال‌شده</th><th>قیمت واحد</th><th>جمع کل</th><th>توضیحات</th>'
            '</tr></thead><tbody>'
            '{% for line in lines.all %}<tr>'
            '<td class="mono">{{ forloop.counter }}</td>'
            '<td><b>{{ line.part.name }}</b><br><small>{{ line.part.description }}</small></td>'
            '<td class="mono">{{ line.part.units|default:"عدد" }}</td>'
            '<td class="mono">{% decimal line.quantity %}</td>'
            '<td class="mono">{% decimal line.shipped %}</td>'
            '<td class="mono">{% render_currency line.sale_price decimal_places=2 %}</td>'
            '<td class="mono">{% render_currency line.total_line_price decimal_places=2 %}</td>'
            '<td>{{ line.notes }}</td>'
            '</tr>{% endfor %}'
            '</tbody></table>'
        ),
    ),
    (
        'برگه دستور ساخت (داخلی / برون‌سپاری) — لاد ارتباط',
        'برگه دستور ساخت کارخانه و پیمانکاران به همراه جدول مواد اولیه BOM و تاریخ شمسی',
        'build',
        'lad_build_order.html',
        'BO-{{ reference }}.pdf',
        wrap_report(
            '<h1>دستور ساخت <span class="mono">{{ reference }}</span> {% if build.external %}(برون‌سپاری بیرونی){% else %}(تولید کارخانه){% endif %}</h1>'
            '<div class="meta">محصول: <b>{{ part.name }}</b> — {{ part.description }} | تاریخ چاپ: <span class="mono">{{ date|jalali }}</span></div>',
            '<div class="box"><table class="grid"><tr>'
            '<td><b>وضعیت:</b> {{ build.get_status_display }}</td>'
            '<td><b>تعداد هدف:</b> <span class="mono">{% decimal build.quantity %} {{ part.units }}</span></td>'
            '<td><b>تکمیل‌شده:</b> <span class="mono">{% decimal build.completed %} {{ part.units }}</span></td>'
            '</tr><tr>'
            '<td><b>انبار مبدأ مواد:</b> {% if build.take_from %}{{ build.take_from.pathstring }}{% else %}-{% endif %}</td>'
            '<td><b>انبار مقصد محصول:</b> {% if build.destination %}{{ build.destination.pathstring }}{% else %}-{% endif %}</td>'
            '<td><b>تاریخ هدف:</b> <span class="mono">{% if build.target_date %}{{ build.target_date|jalali }}{% else %}-{% endif %}</span></td>'
            '</tr></table></div>'
            '<h4>مواد اولیه و زیرقطعات مورد نیاز (BOM)</h4>'
            '<table class="items"><thead><tr>'
            '<th>#</th><th>زیرقطعه / ماده اولیه</th><th>واحد</th><th>مقدار مورد نیاز</th><th>تخصیص‌یافته</th><th>مصرف‌شده</th>'
            '</tr></thead><tbody>'
            '{% for line in line_items %}<tr>'
            '<td class="mono">{{ forloop.counter }}</td>'
            '<td><b>{{ line.bom_item.sub_part.name }}</b><br><small>{{ line.bom_item.sub_part.description }}</small></td>'
            '<td class="mono">{{ line.bom_item.sub_part.units|default:"عدد" }}</td>'
            '<td class="mono">{% decimal line.quantity %}</td>'
            '<td class="mono">{% decimal line.allocated_quantity %}</td>'
            '<td class="mono">{% decimal line.consumed %}</td>'
            '</tr>{% endfor %}'
            '</tbody></table>'
        ),
    ),
    (
        'رسید واگذاری و بازگشت امانی — لاد ارتباط',
        'رسید چاپی تحویل ابزار سریال‌دار و تجهیزات امانی به تیم‌های اجرا با تاریخ شمسی',
        'returnorder',
        'lad_return_order.html',
        'ROR-{{ reference }}.pdf',
        wrap_report(
            '<h1>رسید واگذاری / بازگشت امانی <span class="mono">{{ reference }}</span></h1>'
            '<div class="meta">تحویل‌گیرنده / تیم: <b>{% if customer %}{{ customer.name }}{% else %}-{% endif %}</b> | تاریخ چاپ: <span class="mono">{{ date|jalali }}</span></div>',
            '<div class="box"><table class="grid"><tr>'
            '<td><b>وضعیت:</b> {{ order.get_status_display }}</td>'
            '<td><b>تاریخ ثبت:</b> <span class="mono">{% if order.creation_date %}{{ order.creation_date|jalali }}{% else %}-{% endif %}</span></td>'
            '<td><b>موعد بازگشت:</b> <span class="mono">{% if order.target_date %}{{ order.target_date|jalali }}{% else %}-{% endif %}</span></td>'
            '</tr><tr>'
            '<td colspan="3"><b>شرح پروژه / مأموریت:</b> {{ description }}</td>'
            '</tr></table></div>'
            '<table class="items"><thead><tr>'
            '<th>#</th><th>تجهیز / ابزار</th><th>شماره سریال / بچ</th><th>تعداد</th><th>تاریخ بازگشت</th><th>توضیحات</th>'
            '</tr></thead><tbody>'
            '{% for line in lines.all %}<tr>'
            '<td class="mono">{{ forloop.counter }}</td>'
            '<td><b>{{ line.item.part.name }}</b><br><small>{{ line.item.part.description }}</small></td>'
            '<td class="mono">{% if line.item.serial %}{{ line.item.serial }}{% else %}{{ line.item.batch }}{% endif %}</td>'
            '<td class="mono">{% decimal line.quantity %}</td>'
            '<td class="mono">{% if line.received_date %}{{ line.received_date|jalali }}{% else %}در اختیار تیم{% endif %}</td>'
            '<td>{{ line.notes }}</td>'
            '</tr>{% endfor %}'
            '</tbody></table>'
        ),
    ),
    (
        'حواله انتقال بین انبارها و پیمانکاران — لاد ارتباط',
        'حواله رسمی جابه‌جایی کالا، درام و قالب بین انبارهای کارخانه، ساری، تهران و کارگاه پیمانکاران',
        'transferorder',
        'lad_transfer_order.html',
        'TO-{{ reference }}.pdf',
        wrap_report(
            '<h1>حواله انتقال موجودی <span class="mono">{{ reference }}</span></h1>'
            '<div class="meta">از: <b>{{ take_from.pathstring }}</b> ← به: <b>{{ destination.pathstring }}</b> | تاریخ چاپ: <span class="mono">{{ date|jalali }}</span></div>',
            '<div class="box"><table class="grid"><tr>'
            '<td><b>وضعیت:</b> {{ order.get_status_display }}</td>'
            '<td><b>تاریخ ثبت:</b> <span class="mono">{% if order.creation_date %}{{ order.creation_date|jalali }}{% else %}-{% endif %}</span></td>'
            '<td><b>تاریخ هدف:</b> <span class="mono">{% if order.target_date %}{{ order.target_date|jalali }}{% else %}-{% endif %}</span></td>'
            '</tr><tr>'
            '<td colspan="3"><b>شرح:</b> {{ description }}</td>'
            '</tr></table></div>'
            '<table class="items"><thead><tr>'
            '<th>#</th><th>قطعه / دارایی</th><th>واحد</th><th>تعداد حواله</th><th>انتقال‌یافته</th><th>توضیحات</th>'
            '</tr></thead><tbody>'
            '{% for line in lines.all %}<tr>'
            '<td class="mono">{{ forloop.counter }}</td>'
            '<td><b>{{ line.part.name }}</b><br><small>{{ line.part.description }}</small></td>'
            '<td class="mono">{{ line.part.units|default:"عدد" }}</td>'
            '<td class="mono">{% decimal line.quantity %}</td>'
            '<td class="mono">{% decimal line.transferred %}</td>'
            '<td>{{ line.notes }}</td>'
            '</tr>{% endfor %}'
            '</tbody></table>'
        ),
    ),
]

for name, desc, mtype, fname, width, height, html in LABELS:
    rel = f'report/label/{fname}'
    with open(os.path.join(MEDIA_ROOT, rel), 'w', encoding='utf-8') as f:
        f.write(html)
    obj, _ = LabelTemplate.objects.get_or_create(
        name=name, model_type=mtype,
        defaults={'description': desc, 'width': width, 'height': height, 'enabled': True}
    )
    obj.description = desc
    obj.width = width
    obj.height = height
    obj.enabled = True
    obj.template.name = rel
    obj.save()
    print('LABEL_OK:', name)

for name, desc, mtype, fname, pat, html in REPORTS:
    rel = f'report/report/{fname}'
    with open(os.path.join(MEDIA_ROOT, rel), 'w', encoding='utf-8') as f:
        f.write(html)
    obj, _ = ReportTemplate.objects.get_or_create(
        name=name, model_type=mtype,
        defaults={'description': desc, 'page_size': 'A4', 'filename_pattern': pat, 'enabled': True}
    )
    obj.description = desc
    obj.page_size = 'A4'
    obj.filename_pattern = pat
    obj.enabled = True
    obj.template.name = rel
    obj.save()
    print('REPORT_OK:', name)

# Real WeasyPrint render test for labels and reports
from part.models import Part
from stock.models import StockItem, StockLocation
from order.models import PurchaseOrder, SalesOrder, ReturnOrder
from build.models import Build

tests = [
    (LabelTemplate.objects.get(name='برچسب قطعه (QR) — لاد ارتباط'), Part.objects.first()),
    (LabelTemplate.objects.get(name='برچسب موجودی / حلقه / سریال (QR) — لاد ارتباط'), StockItem.objects.first()),
    (LabelTemplate.objects.get(name='برچسب محل نگهداری انبار (QR) — لاد ارتباط'), StockLocation.objects.first()),
    (ReportTemplate.objects.get(name='برگه سفارش خرید و برون‌سپاری — لاد ارتباط'), PurchaseOrder.objects.first()),
    (ReportTemplate.objects.get(name='حواله فروش و ارسال پروژه — لاد ارتباط'), SalesOrder.objects.first()),
    (ReportTemplate.objects.get(name='برگه دستور ساخت (داخلی / برون‌سپاری) — لاد ارتباط'), Build.objects.first()),
    (ReportTemplate.objects.get(name='رسید واگذاری و بازگشت امانی — لاد ارتباط'), ReturnOrder.objects.first()),
]
for tmpl, inst in tests:
    if inst is None:
        continue
    pdf = tmpl.render(inst)
    assert pdf.startswith(b'%PDF-'), f'Invalid PDF for {tmpl.name}'
    print(f'PDF_OK: {tmpl.name} -> {len(pdf)} bytes')
