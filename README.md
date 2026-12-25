# Vex CMS

A website engine you install yourself and edit by clicking on the page.
Text, fonts, colours, images, diagrams, menus and layouts are all changed in
the browser, without touching code.

- Flask, SQLAlchemy, Jinja2 and plain JavaScript. No npm and no build step.
- SQLite out of the box, PostgreSQL when you want it.
- Fonts, icons and charts load from public CDNs (Google Fonts, Font Awesome,
  Chart.js), so visitors' browsers contact those services.

## Install

You need Python 3.12.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py run
```

Open http://localhost:8000. The first screen asks for the setup code printed in
the terminal, a site name, your account and a template to start from. The code
stops anyone else claiming your site before you do.

With Docker:

```bash
docker compose up -d
docker compose logs site
```

The setup code is in the log, and the site is on port 8000.

Without a browser:

```bash
.venv/bin/python manage.py setup --name "My site" --username owner --template blog
```

## Templates

`company`, `blog`, `restaurant`, `portfolio` and `blank`. Each is one JSON file
in `app/kits/` holding settings, pages and example content. They contain no
code, so adding one means adding a file. The tests open every link in every
template.

## Features

News, products, careers, research, companies, and people and proof can each be
switched on or off in Site settings. Off means no pages, no admin screens and
no sections in the picker. The content is kept.

## Your own content types

**Content types** in the dashboard makes new kinds of content, such as events,
recipes or properties, each with the fields you choose. Administrators can do
this. A type gets its own entry screens, a page listing everything and a page
for each entry, and both can be redesigned in the editor.

- **List of content** repeats whatever you put inside it for every entry, and
  can sort, filter and split into pages.
- **Field** shows one detail of an entry. Any text can hold one too:
  `{item.title}`, `{item.url}`, or a field by name, such as `{item.place}`.
- Changing a type's web address forwards the old one. Removing a field keeps
  what was written in it, and a type can only be deleted once it is empty.

## Editing

Press **Edit site** in the dashboard at `/admin`.

- **Text**: click and type. Select words for bold, italic or a link.
- **Style** (right panel): font, size, weight, colour, spacing, alignment,
  corners, borders, shadows, position and visibility, with separate values
  for tablets, phones and while the pointer is on something.
- **Images, icons, drawings**: swap for an upload, a library file, a web
  address or a line drawing in the house style.
- **Diagrams**: drag boxes, resize them, pull lines between them.
- **Sections**: drag to reorder, add from about 40 types, duplicate, hide,
  delete, or copy to another page. Each has its own background, spacing,
  width and motion.
- **Free layout**: an open section for columns, boxes, text, pictures,
  buttons and more, dragged wherever you like. Save any part to use again.
- **Forms**: ask anything, with choices, required answers and questions that
  only appear after a certain answer. Answers arrive in the **Inbox**.
- **Pages**: create, duplicate, rename, take offline or delete. Any company,
  product, paper, article or role can have a layout of its own.
- **Design**: site-wide fonts (including uploads), type scale, light and dark
  colours, spacing, buttons, motion, brand files, custom CSS and code.
- **Menus**, **Wording**, **Page** (search title, description, share image)
  and **History** (bring back any published version).

Changes save as a draft only editors can see, and go live on **Publish**.
Editors with publish rights can change pages and content; design, menus,
wording, site settings and custom code need an administrator.

How it is built:

| Where | What |
| --- | --- |
| `app/cms/blocks.py` | every section type, its fields and defaults |
| `app/templates/blocks/` | the markup for each section |
| `app/models/custom.py`, `app/cms/records.py` | content types made in the dashboard |
| `app/cms/forms.py` | reading and checking form answers |
| `app/cms/pages.py` | the layout each page ships with |
| `app/cms/theme.py` | the design controls and the CSS they produce |
| `app/cms/diagram.py`, `art.py` | diagrams and generated line drawings |
| `app/admin/views/builder.py` | the editor's endpoints |
| `static/js/builder*.js` | the editor |

Everything the editor changes is stored in the `site_documents` table. With
nothing in it, the site renders from the defaults in the code. To add a section
type, add an entry to `blocks.py` and a template beside the others.

The dashboard also has drafts, review and scheduled publishing, revisions, a
media library, redirects and missing-page reports, search settings per record,
site health, visitor numbers, an audit log and staff roles.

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

## Two-step sign-in

Each person can turn it on in **My account**. Signing in then needs a code from
an authenticator app as well as the password. Ten recovery codes cover a lost
phone. If those are gone too, the Super Administrator can turn it off for that
person in **Users**, or on the server:

```bash
.venv/bin/python manage.py two-step-off USERNAME
```

With Docker:

```bash
docker compose exec site python manage.py two-step-off USERNAME
```

Codes depend on the time, so the server's clock must be right.

**Sign out other devices** in **My account** ends every other sign-in for that
person. Changing a password, turning on two-step sign-in and restoring a backup
do the same.

## When someone leaves

**Disable account** in **Users** signs them out at once and stops them signing
in. What they made stays, and the account can be enabled again. Administrators
can do this for everyone except Super Administrators.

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
`manage.py --version`. [CHANGELOG.md](CHANGELOG.md) lists what changed.

## Not included yet

Image resizing, file uploads and email notices in forms, several languages,
and plugins.

## Development

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## Security problems

Please report them privately. [SECURITY.md](SECURITY.md) says how.

## Licence

Copyright (C) 2026 Arioron

Vex CMS is free software under the GNU Affero General Public License,
version 3 or later. See [LICENSE](LICENSE). You can use, change and share it,
including commercially. If you pass on a copy, or let people use a changed
version over a network, you must offer them its source code under the same
licence. It comes with no warranty.
