# راهنمای نصب و راه‌اندازی Farsi-Inventree

این راهنما نحوهٔ نصب کامل **Farsi-Inventree** (بر پایهٔ InvenTree `1.7.2`) را روی سرور لینوکس (Ubuntu 22.04 / 24.04) به‌همراه فارسی‌سازی کامل، تقویم جلالی، فونت Vazirmatn، ماژول مدیریت پروژه (`lad_project`) و گزارش‌های فارسی شرح می‌دهد.

---

## ۱. پیش‌نیازهای سیستم

```bash
sudo apt update && sudo apt install -y \
  git curl build-essential python3.12 python3.12-venv python3.12-dev \
  libpq-dev postgresql postgresql-contrib redis-server \
  libcairo2 libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0 libffi-dev \
  gettext fonts-vazirmatn nginx certbot python3-certbot-nginx
```

### نصب Node.js 22 و Yarn (برای بیلد فرانت‌اند)

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
sudo corepack enable
```

---

## ۲. آماده‌سازی پایگاه‌داده PostgreSQL

```bash
sudo -u postgres psql -c "CREATE USER inventree WITH PASSWORD 'STRONG_DB_PASSWORD';"
sudo -u postgres psql -c "CREATE DATABASE inventree OWNER inventree ENCODING 'UTF8';"
```

> **نکته:** اگر روی سرور شما سرویس PostgreSQL دیگری فعال است و نمی‌خواهید تداخل ایجاد شود، می‌توانید یک کلاستر جداگانه روی پورت `5433` بسازید (`pg_createcluster 16 inventree --port=5433`) و همان پورت را در `config.yaml` وارد کنید.

---

## ۳. دریافت کد و ساخت محیط پایتون

```bash
sudo useradd -m -r -s /bin/bash -d /opt/inventree inventree
sudo mkdir -p /opt/inventree/{data,media,static,backup}
sudo chown -R inventree:inventree /opt/inventree

sudo -u inventree -H bash -lc '
  git clone -b custom/persian https://github.com/babakco/Farsi-Inventree.git /opt/inventree/src
  python3.12 -m venv /opt/inventree/src/env
  source /opt/inventree/src/env/bin/activate
  pip install --upgrade pip wheel
  pip install -r /opt/inventree/src/src/backend/requirements.txt
  pip install gunicorn
'
```

---

## ۴. پیکربندی `config.yaml`

فایل نمونه را کپی کرده و مقادیر دامنه، رمز پایگاه‌داده و مسیرها را تنظیم کنید:

```bash
sudo -u inventree cp /opt/inventree/src/contrib/farsi/deploy/config.yaml.example /opt/inventree/src/config/config.yaml
sudo chmod 600 /opt/inventree/src/config/config.yaml
```

فایل `/opt/inventree/src/config/config.yaml` را ویرایش کنید و `allowed_hosts`، `trusted_origins` و `database.PASSWORD` را متناسب با سرور خود تغییر دهید.

---

## ۵. کامپایل ترجمه‌ها، دیتابیس و بیلد فرانت‌اند

```bash
sudo -u inventree -H bash -lc '
  export INVENTREE_CONFIG_FILE=/opt/inventree/src/config/config.yaml
  export INVENTREE_MEDIA_ROOT=/opt/inventree/media
  export INVENTREE_STATIC_ROOT=/opt/inventree/static
  export INVENTREE_BACKUP_DIR=/opt/inventree/backup

  cd /opt/inventree/src/src/frontend
  yarn install --immutable
  yarn build

  cd /opt/inventree/src/src/backend/InvenTree
  source /opt/inventree/src/env/bin/activate
  python manage.py compilemessages -l fa
  python manage.py migrate
  python manage.py collectstatic --noinput
  python manage.py createsuperuser
'
```

### کپی پس‌زمینه و لوگوی صفحه ورود

```bash
sudo -u inventree mkdir -p /opt/inventree/static/img
sudo -u inventree cp /opt/inventree/src/contrib/farsi/deploy/branding/lad-login-bg2.png /opt/inventree/static/img/lad-login-bg2.png
# لوگوی سفید سازمان خود را در مسیر زیر قرار دهید:
# /opt/inventree/static/img/lad-logo-white.png
```

---

## ۶. فعال‌سازی ماژول پرونده‌های پروژه (`lad_project`) و گزارش‌های فارسی

1. در تنظیمات محیطی یا پنل ادمین مطمئن شوید `INVENTREE_PLUGINS_ENABLED=True` (`plugins_enabled: true` در `config.yaml`) فعال است.
2. مایگریشن ماژول `lad_project` را اجرا کنید:

```bash
sudo -u inventree -H bash -lc '
  export INVENTREE_CONFIG_FILE=/opt/inventree/src/config/config.yaml
  export INVENTREE_MEDIA_ROOT=/opt/inventree/media
  export INVENTREE_STATIC_ROOT=/opt/inventree/static
  cd /opt/inventree/src/src/backend/InvenTree
  source /opt/inventree/src/env/bin/activate
  python manage.py migrate lad_project
'
```

3. قالب‌های گزارش PDF و برچسب QR فارسی (با تقویم جلالی) را ثبت کنید:

```bash
sudo -u inventree -H bash -lc '
  export INVENTREE_CONFIG_FILE=/opt/inventree/src/config/config.yaml
  export INVENTREE_MEDIA_ROOT=/opt/inventree/media
  export INVENTREE_STATIC_ROOT=/opt/inventree/static
  cd /opt/inventree/src/src/backend/InvenTree
  source /opt/inventree/src/env/bin/activate
  python manage.py shell < /opt/inventree/src/contrib/farsi/scripts/setup_persian_reports.py
'
```

---

## ۷. راه‌اندازی سرویس‌های `systemd` و `nginx`

```bash
sudo cp /opt/inventree/src/contrib/farsi/deploy/inventree-web.service.example /etc/systemd/system/inventree-web.service
sudo cp /opt/inventree/src/contrib/farsi/deploy/inventree-worker.service.example /etc/systemd/system/inventree-worker.service
sudo systemctl daemon-reload
sudo systemctl enable --now inventree-web inventree-worker
```

سپس فایل `contrib/farsi/deploy/nginx-inventree.conf.example` را با دامنهٔ خود در `/etc/nginx/sites-available/inventree` قرار دهید، گواهی SSL را با `certbot` دریافت کنید و `nginx` را reload نمایید.

---

## ۸. همگام‌سازی و بروزرسانی با نسخهٔ اصلی InvenTree

```bash
git remote add upstream https://github.com/inventree/inventree.git
git fetch upstream
git checkout custom/persian
git merge upstream/stable   # یا tag نسخهٔ جدید
```

پس از حل تعارض‌های احتمالی، بیلد فرانت‌اند، `compilemessages`، `migrate` و `collectstatic` را مجدداً اجرا کنید.
