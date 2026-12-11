# Production Deployment Guide

## 1. Environment Variables
Copy `backend/.env.example` to `backend/.env` and configure:
- `DJANGO_DEBUG=False`
- `DJANGO_SECRET_KEY=<long-cryptographically-random-secret>` (startup fails with `ImproperlyConfigured` if left on the dev key when `DEBUG=False`)
- `DJANGO_ALLOWED_HOSTS=api.yourschool.edu`
- `DATABASE_URL=postgresql://postgres.rhhbnnpqtzxgamaarazr:[YOUR-DATABASE-PASSWORD]@aws-1-ap-south-1.pooler.supabase.com:5432/postgresuser>:<password>@<host>:5432/<dbname>`
- `CORS_ALLOWED_ORIGINS=https://portal.yourschool.edu`
- `CSRF_TRUSTED_ORIGINS=https://portal.yourschool.edu`
- `SCHOOL_NAME` and `SCHOOL_ADDRESS` (used on ReportLab PDF mark sheets)

## 2. Production Dependencies & Database
```bash
pip install -r backend/requirements-prod.txt
python backend/manage.py migrate
python backend/manage.py collectstatic --noinput
python backend/manage.py create_teacher --username admin_teacher --password "<strong-password>" --first-name Admin --last-name Teacher
```

## 3. HTTPS & Application Server
When `DJANGO_DEBUG=False`, `settings.py` automatically enables:
- `SECURE_SSL_REDIRECT = True`
- `SESSION_COOKIE_SECURE = True`
- `CSRF_COOKIE_SECURE = True`
- `SECURE_HSTS_SECONDS = 31536000` (with subdomains & preload)
- `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`

Run behind Nginx (serving `frontend/` and `/static/` + `/media/` and proxying `/api/` to Gunicorn):
```bash
gunicorn school_result_system.wsgi:application --chdir backend --bind 127.0.0.1:8000 --workers 4
```

## 4. Database Backup & Restoration
- **PostgreSQL backup:**
  `pg_dump -Fc -U <user> -h <host> <dbname> > backup_$(date +%F).dump`
- **PostgreSQL restore:**
  `pg_restore -U <user> -h <host> -d <dbname> --clean --if-exists backup_YYYY-MM-DD.dump`
- **Development SQLite backup:** Copy `backend/db.sqlite3` when the server is stopped or use `sqlite3 backend/db.sqlite3 ".backup backup.sqlite3"`.
