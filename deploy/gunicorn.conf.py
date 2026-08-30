"""Gunicorn config for ShopSight AI.

Run:  gunicorn -c deploy/gunicorn.conf.py shopsight.wsgi:application
(shopsight.wsgi defaults to DJANGO_SETTINGS_MODULE=shopsight.settings.prod)
"""

import multiprocessing

# Bind to a Unix socket that Nginx proxies to (see deploy/nginx.conf).
bind = "unix:/run/shopsight/gunicorn.sock"

workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "sync"
timeout = 60
graceful_timeout = 30
keepalive = 5

max_requests = 1000
max_requests_jitter = 100

accesslog = "-"      # stdout -> journald
errorlog = "-"
loglevel = "info"

proc_name = "shopsight"
