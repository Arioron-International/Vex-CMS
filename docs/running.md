# Running Vex CMS

[Back to the front page](../README.md)

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/architecture-dark.svg">
  <img src="images/architecture-light.svg" alt="Visitors and your team reach Vex CMS through nginx or Caddy. It keeps everything in one database, which can be saved as one backup file." width="100%">
</picture>
</p>

## Settings

All optional, set in the environment or in `.env`. See `.env.example`.

| Name | Use |
| --- | --- |
| `DATABASE_URL` | PostgreSQL address. SQLite in `instance/` without it |
| `HTTPS_ONLY=1` | Set once the site is on https |
| `PROXY_COUNT=1` | Set behind one proxy, such as nginx or Caddy |
| `DATA_DIR` | Where the database, secret key and setup code live |
| `SETUP_CODE` | Choose the setup code yourself |
| `TTS_ENABLED=1` | A Listen button on articles. Sends their text to Microsoft's voice service. Needs `pip install edge-tts==7.4.2`, which the Docker image has |

Country statistics need MaxMind's `GeoLite2-City.mmdb` in the data folder.

## Going live

```bash
.venv/bin/gunicorn --preload --bind 127.0.0.1:8000 --workers 2 --threads 4 wsgi:app
```

Put nginx or Caddy in front for https, then set `HTTPS_ONLY=1` and
`PROXY_COUNT=1`. Sign-in attempts are limited per process, so add a limit in the
proxy too.

## Backups

**Backups** in the dashboard downloads the whole site as one zip file: pages,
design, content, uploads, messages, accounts and visitor numbers. Only the
Super Administrator can do this, because the file holds people's messages,
scrambled passwords and two-step sign-in keys. Keep it private, and not only on the same server.

The same from the command line, which can be run on a schedule. It works while
the site is running. Without a file name it saves to `backups/` in the data
folder.

```bash
.venv/bin/python manage.py backup
```

To restore, on the same site or a new install:

```bash
.venv/bin/python manage.py restore my-backup.zip
```

This replaces everything on the site. It first saves the site as it was, and a
damaged file changes nothing. Restart the site afterwards. A backup from SQLite
can be restored on PostgreSQL, and the other way round.

With Docker:

```bash
docker compose exec site python manage.py backup
docker compose cp site:/data/backups .
```

```bash
docker compose exec -T site sh -c "cat > /data/restore.zip" < my-backup.zip
docker compose exec site python manage.py restore /data/restore.zip
docker compose exec site rm /data/restore.zip
docker compose restart site
```

`.env`, the secret key and `GeoLite2-City.mmdb` are not in a backup, so keep
your own copy of any you set yourself. Old backups are never deleted for you.

## Updating

Make a backup, replace the code, then:

```bash
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py upgrade
```

It adds new tables and columns, and never removes anything. Docker does this
at start.

The version you have is shown under **Site health** and by
`manage.py --version`. [CHANGELOG.md](../CHANGELOG.md) lists what changed.
