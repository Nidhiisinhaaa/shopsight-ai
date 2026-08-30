# Deploying ShopSight AI

A single Linux host. SQLite, gunicorn behind Nginx, WhiteNoise for static files.

## 1. Code + venv

```bash
sudo mkdir -p /opt/shopsight && sudo chown $USER /opt/shopsight
git clone <repo> /opt/shopsight && cd /opt/shopsight
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 2. Environment

```bash
cp .env.example .env
```

Edit `.env`:

```
SECRET_KEY=<50+ random chars>
DEBUG=False
ALLOWED_HOSTS=shopsight.example.com
CSRF_TRUSTED_ORIGINS=https://shopsight.example.com
SECURE_SSL_REDIRECT=True
SECURE_HSTS_SECONDS=31536000
TIME_ZONE=America/Sao_Paulo
```

`wsgi.py` already defaults to `DJANGO_SETTINGS_MODULE=shopsight.settings.prod`.

## 3. Database, static, user

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py collectstatic --noinput   # -> staticfiles/
.venv/bin/python manage.py seed_demo                  # or load_olist
.venv/bin/python manage.py train_models
.venv/bin/python manage.py createsuperuser
```

`collectstatic` writes hashed, gzip/brotli-compressed files that WhiteNoise
serves directly — the app works with no web server in front of it. Nginx
(step 5) is only there to serve `/static/` from disk and terminate TLS.

## 4. gunicorn via systemd

```bash
sudo cp deploy/shopsight.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now shopsight
sudo systemctl status shopsight
```

The unit runs `migrate` and `collectstatic` on every start and binds a socket at
`/run/shopsight/gunicorn.sock`.

## 5. Nginx (optional)

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/shopsight
sudo ln -s /etc/nginx/sites-available/shopsight /etc/nginx/sites-enabled/
sudo certbot --nginx -d shopsight.example.com
sudo nginx -t && sudo systemctl reload nginx
```

## Updating

```bash
cd /opt/shopsight && git pull
.venv/bin/pip install -r requirements.txt
sudo systemctl restart shopsight
```
