"""Runtime Persian localization for Django Admin app & model labels.

Applied from urls.py outside migrations so zero custom schema migrations are created.
"""
from django.apps import apps
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

APP_LABELS_FA = {
    'admin': _('مدیریت سامانه'),
    'auth': _('احراز هویت و دسترسی‌ها'),
    'account': _('حساب‌های کاربری'),
    'socialaccount': _('حساب‌های شخص ثالث'),
    'usersessions': _('نشست‌های کاربران'),
    'mfa': _('احراز هویت چندعاملی'),
    'audit': _('گزارش حسابرسی'),
    'django_q': _('وظایف پس‌زمینه'),
    'build': _('تولید و ساخت'),
    'common': _('تنظیمات و داده‌های عمومی'),
    'plugin': _('افزونه‌ها'),
    'company': _('شرکت‌ها و طرف‌حساب‌ها'),
    'order': _('سفارش‌ها و حواله‌ها'),
    'part': _('قطعات و مهندسی محصول'),
    'report': _('گزارش‌ها و برچسب‌ها'),
    'stock': _('انبار و موجودی'),
    'users': _('کاربران و گروه‌های سازمانی'),
    'machine': _('ماشین‌آلات و چاپگرها'),
    'importer': _('ورود دسته‌جمعی اطلاعات'),
    'pricing': _('قیمت‌گذاری'),
    'exchange': _('نرخ تبدیل ارز'),
    'error_report': _('گزارش خطاها'),
    'taggit': _('برچسب‌ها'),
    'flags': _('پرچم‌های سیستم'),
    'otp_totp': _('رمز یک‌بارمصرف (TOTP)'),
    'otp_static': _('کدهای پشتیبان دوعاملی'),
    'oauth2_provider': _('احراز هویت OAuth2'),
    'django_mailbox': _('صندوق ایمیل'),
    'sites': _('پایگاه‌ها'),
    'contenttypes': _('انواع محتوا'),
}

MODEL_LABELS_FA = {
    'build.Build': (_('سفارش ساخت'), _('سفارش‌های ساخت')),
    'build.BuildItem': (_('تخصیص ساخت'), _('تخصیص‌های ساخت')),
    'build.BuildLine': (_('قلم دستور ساخت'), _('اقلام دستور ساخت')),
    'common.ParameterTemplate': (_('قالب پارامتر'), _('قالب‌های پارامتر')),
    'common.Parameter': (_('پارامتر'), _('پارامترها')),
    'common.SelectionList': (_('فهرست انتخاب'), _('فهرست‌های انتخاب')),
    'common.Note': (_('یادداشت'), _('یادداشت‌ها')),
    'common.Attachment': (_('پیوست'), _('پیوست‌ها')),
    'common.DataOutput': (_('خروجی داده'), _('خروجی‌های داده')),
    'common.BarcodeScanResult': (_('اسکن بارکد'), _('اسکن‌های بارکد')),
    'common.ProjectCode': (_('کد پروژه'), _('کدهای پروژه')),
    'common.InvenTreeSetting': (_('تنظیم سیستم'), _('تنظیمات سیستم')),
    'common.InvenTreeUserSetting': (_('تنظیم کاربر'), _('تنظیمات کاربر')),
    'common.WebhookEndpoint': (_('نقطه وب‌هوک'), _('نقاط وب‌هوک')),
    'common.WebhookMessage': (_('پیام وب‌هوک'), _('پیام‌های وب‌هوک')),
    'common.NotificationEntry': (_('ورودی اعلان'), _('ورودی‌های اعلان')),
    'common.NotificationMessage': (_('پیام اعلان'), _('پیام‌های اعلان')),
    'common.NewsFeedEntry': (_('خبر سامانه'), _('اخبار سامانه')),
    'common.EmailMessage': (_('پیام ایمیل'), _('پیام‌های ایمیل')),
    'common.EmailThread': (_('زنجیره ایمیل'), _('زنجیره‌های ایمیل')),
    'plugin.PluginConfig': (_('پیکربندی افزونه'), _('پیکربندی‌های افزونه')),
    'company.Company': (_('شرکت'), _('شرکت‌ها')),
    'company.SupplierPart': (_('قطعه تأمین‌کننده'), _('قطعات تأمین‌کننده')),
    'company.ManufacturerPart': (_('قطعه سازنده'), _('قطعات سازنده')),
    'company.SupplierPriceBreak': (_('پلکان قیمت تأمین‌کننده'), _('پلکان‌های قیمت تأمین‌کننده')),
    'company.Address': (_('نشانی'), _('نشانی‌ها')),
    'company.Contact': (_('مخاطب'), _('مخاطبان')),
    'order.PurchaseOrder': (_('سفارش خرید'), _('سفارش‌های خرید')),
    'order.PurchaseOrderLineItem': (_('قلم سفارش خرید'), _('اقلام سفارش خرید')),
    'order.PurchaseOrderExtraLine': (_('قلم اضافی سفارش خرید'), _('اقلام اضافی سفارش خرید')),
    'order.SalesOrder': (_('سفارش فروش'), _('سفارش‌های فروش')),
    'order.SalesOrderLineItem': (_('قلم سفارش فروش'), _('اقلام سفارش فروش')),
    'order.SalesOrderExtraLine': (_('قلم اضافی سفارش فروش'), _('اقلام اضافی سفارش فروش')),
    'order.SalesOrderShipment': (_('محموله سفارش فروش'), _('محموله‌های سفارش فروش')),
    'order.SalesOrderAllocation': (_('تخصیص سفارش فروش'), _('تخصیص‌های سفارش فروش')),
    'order.ReturnOrder': (_('سفارش امانی / مرجوعی'), _('سفارش‌های امانی / مرجوعی')),
    'order.ReturnOrderLineItem': (_('قلم سفارش امانی / مرجوعی'), _('اقلام سفارش امانی / مرجوعی')),
    'order.ReturnOrderExtraLine': (_('قلم اضافی سفارش مرجوعی'), _('اقلام اضافی سفارش مرجوعی')),
    'order.TransferOrder': (_('حواله انتقال'), _('حواله‌های انتقال')),
    'order.TransferOrderLineItem': (_('قلم حواله انتقال'), _('اقلام حواله انتقال')),
    'order.TransferOrderAllocation': (_('تخصیص حواله انتقال'), _('تخصیص‌های حواله انتقال')),
    'part.Part': (_('قطعه'), _('قطعات')),
    'part.PartStocktake': (_('سابقه انبارگردانی'), _('سوابق انبارگردانی')),
    'part.PartCategory': (_('دسته‌بندی قطعه'), _('دسته‌بندی‌های قطعه')),
    'part.PartRelated': (_('قطعه مرتبط'), _('قطعات مرتبط')),
    'part.PartTestTemplate': (_('قالب تست قطعه'), _('قالب‌های تست قطعه')),
    'part.BomItem': (_('قلم فهرست مواد (BOM)'), _('اقلام فهرست مواد (BOM)')),
    'report.ReportTemplate': (_('قالب گزارش'), _('قالب‌های گزارش')),
    'report.LabelTemplate': (_('قالب برچسب'), _('قالب‌های برچسب')),
    'report.ReportSnippet': (_('قطعه گزارش'), _('قطعات گزارش')),
    'report.ReportAsset': (_('فایل دارایی گزارش'), _('فایل‌های دارایی گزارش')),
    'stock.StockLocation': (_('محل نگهداری'), _('محل‌های نگهداری')),
    'stock.StockLocationType': (_('نوع محل نگهداری'), _('انواع محل نگهداری')),
    'stock.StockItem': (_('آیتم موجودی'), _('آیتم‌های موجودی')),
    'stock.StockItemTestResult': (_('نتیجه تست موجودی'), _('نتایج تست موجودی')),
    'auth.Group': (_('گروه دسترسی'), _('گروه‌های دسترسی')),
    'auth.User': (_('کاربر'), _('کاربران')),
    'users.ApiToken': (_('توکن API'), _('توکن‌های API')),
    'users.Owner': (_('مالک / مسئول'), _('مالکان و مسئولان')),
    'users.TipResult': (_('نکته راهنما'), _('نکات راهنما')),
    'machine.MachineConfig': (_('پیکربندی ماشین'), _('پیکربندی ماشین‌ها')),
    'importer.DataImportSession': (_('نشست ورود اطلاعات'), _('نشست‌های ورود اطلاعات')),
    'importer.DataImportRow': (_('ردیف ورود اطلاعات'), _('ردیف‌های ورود اطلاعات')),
    'pricing.PartPricing': (_('قیمت‌گذاری قطعه'), _('قیمت‌گذاری قطعات')),
    'pricing.PartSellPriceBreak': (_('پلکان قیمت فروش'), _('پلکان‌های قیمت فروش')),
    'pricing.PartInternalPriceBreak': (_('پلکان قیمت داخلی'), _('پلکان‌های قیمت داخلی')),
    'django_q.Success': (_('وظیفه موفق'), _('وظایف موفق')),
    'django_q.Failure': (_('وظیفه ناموفق'), _('وظایف ناموفق')),
    'django_q.OrmQ': (_('وظیفه در صف'), _('وظایف در صف')),
    'django_q.Schedule': (_('وظیفه زمان‌بندی‌شده'), _('وظایف زمان‌بندی‌شده')),
    'exchange.Rate': (_('نرخ ارز'), _('نرخ‌های ارز')),
    'usersessions.UserSession': (_('نشست کاربر'), _('نشست‌های کاربر')),
    'error_report.Error': (_('خطا'), _('خطاها')),
    'taggit.Tag': (_('برچسب'), _('برچسب‌ها')),
    'flags.FlagState': (_('وضعیت پرچم'), _('وضعیت پرچم‌ها')),
    'account.EmailAddress': (_('نشانی ایمیل'), _('نشانی‌های ایمیل')),
    'socialaccount.SocialApp': (_('اپلیکیشن ورود'), _('اپلیکیشن‌های ورود')),
    'socialaccount.SocialToken': (_('توکن ورود'), _('توکن‌های ورود')),
    'socialaccount.SocialAccount': (_('حساب متصل'), _('حساب‌های متصل')),
    'mfa.Authenticator': (_('احراز هویت‌گر دوعاملی'), _('احراز هویت‌گرهای دوعاملی')),
    'otp_totp.TOTPDevice': (_('دستگاه رمز یک‌بارمصرف'), _('دستگاه‌های رمز یک‌بارمصرف')),
    'otp_static.StaticDevice': (_('دستگاه کد پشتیبان'), _('دستگاه‌های کد پشتیبان')),
    'oauth2_provider.Application': (_('اپلیکیشن OAuth2'), _('اپلیکیشن‌های OAuth2')),
    'oauth2_provider.AccessToken': (_('توکن دسترسی OAuth2'), _('توکن‌های دسترسی OAuth2')),
    'oauth2_provider.Grant': (_('مجوز اعطایی OAuth2'), _('مجوزهای اعطایی OAuth2')),
    'oauth2_provider.IDToken': (_('توکن هویت OAuth2'), _('توکن‌های هویت OAuth2')),
    'oauth2_provider.RefreshToken': (_('توکن نوسازی OAuth2'), _('توکن‌های نوسازی OAuth2')),
    'django_mailbox.Message': (_('پیام ایمیل ورودی'), _('پیام‌های ایمیل ورودی')),
    'django_mailbox.MessageAttachment': (_('پیوست ایمیل ورودی'), _('پیوست‌های ایمیل ورودی')),
    'django_mailbox.Mailbox': (_('صندوق ایمیل'), _('صندوق‌های ایمیل')),
    'audit.AuditLogEntry': (_('ورودی گزارش حسابرسی'), _('ورودی‌های گزارش حسابرسی')),
}


def apply_persian_admin_labels():
    """Patch app/model display titles and Admin site header for Persian UI."""
    admin.site.site_header = 'لاد ارتباط قشم — مدیریت سامانه'
    admin.site.site_title = 'پنل مدیریت انبار و تولید لاد ارتباط قشم'
    admin.site.index_title = 'مدیریت سامانه'

    for cfg in apps.get_app_configs():
        if cfg.label in APP_LABELS_FA:
            cfg.verbose_name = APP_LABELS_FA[cfg.label]

    for model in admin.site._registry:
        key = f'{model._meta.app_label}.{model.__name__}'
        if key in MODEL_LABELS_FA:
            vn, vnp = MODEL_LABELS_FA[key]
            model._meta.verbose_name = vn
            model._meta.verbose_name_plural = vnp

from django.contrib.admin.sites import AdminSite as _AdminSite
_APPLIED_GUARD = False
if not getattr(_AdminSite, '_lad_l10n_wrapped', False):
    _orig_build_app_dict = _AdminSite._build_app_dict
    def _lad_build_app_dict(self, request, label=None):
        apply_persian_admin_labels()
        return _orig_build_app_dict(self, request, label=label)
    _AdminSite._build_app_dict = _lad_build_app_dict
    _AdminSite._lad_l10n_wrapped = True
