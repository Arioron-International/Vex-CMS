<div align="center">

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.webp">
  <img src="docs/images/banner-light.webp" alt="Vex CMS. Edit your website on the page itself. The visual editor is open on a restaurant site." width="100%">
</picture>
</p>

[![Version 0.1.0](https://img.shields.io/badge/version-0.1.0-1C1C1C?style=flat-square)](CHANGELOG.md)
[![Licence AGPL v3 or later](https://img.shields.io/badge/licence-AGPL--3.0--or--later-1C1C1C?style=flat-square)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-1C1C1C?style=flat-square)](#install)
[![SQLite or PostgreSQL](https://img.shields.io/badge/database-SQLite%20or%20PostgreSQL-1C1C1C?style=flat-square)](docs/running.md)

**[Install](#install)** &nbsp;·&nbsp; **[What it does](#what-it-does)** &nbsp;·&nbsp; **[Templates](#templates)** &nbsp;·&nbsp; **[Guides](#guides)** &nbsp;·&nbsp; **[Contributing](CONTRIBUTING.md)**

</div>

## Your site, on your server

Vex CMS is a website engine for businesses, writers and studios who want a site
they fully own. Install it, pick a template, then click on anything to change
it: words, pictures, colours, menus, forms, whole layouts.

| You can | How it works |
| --- | --- |
| **Edit what you see** | Click on the page and type. There is no code to learn. |
| **Publish when ready** | Changes stay private until you publish, and every published version can be brought back. |
| **Shape it to your work** | Make your own kinds of content, such as events or recipes, with the fields you choose. |
| **Keep everything** | Your content, uploads and messages stay in your own database. One file backs up the whole site. |

> **Version 0.1.0 is an early public release.** Try it on a small site first, and
> keep backups.

## What it does

<p><img src="docs/images/editor.webp" alt="The editor, with sections on the left, the page in the middle and style controls on the right" width="100%"></p>

| Area | What you get |
| --- | --- |
| **Visual editor** | About 40 kinds of section, plus free layouts with columns and boxes |
| **Design** | Fonts, colours, spacing and buttons for the whole site, in light and dark |
| **Every screen** | Separate styles for tablets, phones and the pointer |
| **Content** | News, products, careers, research, companies and people, each optional, and types of your own |
| **Forms** | 13 kinds of answer, follow-up questions and an inbox |
| **Teamwork** | Nine staff roles, drafts, review and scheduled publishing |
| **Search engines** | Titles, descriptions and share images, a sitemap, redirects and site health |
| **Security** | Two-step sign-in, signing out other devices and an audit log |
| **Backups** | The whole site in one file, moved freely between SQLite and PostgreSQL |

### From idea to live

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flow-dark.svg">
  <img src="docs/images/flow-light.svg" alt="Edit, draft, publish, history. An old version can be brought back as a draft." width="100%">
</picture>
</p>

## Templates

Start from a finished design and make it yours. Each follows the visitor's light
or dark setting.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/templates-dark.webp">
  <img src="docs/images/templates-light.webp" alt="Four templates: company, blog, restaurant and portfolio" width="100%">
</picture>
</p>

| Template | Made for |
| --- | --- |
| `company` | Services, team, news and careers for a business |
| `blog` | Articles first, with categories and an about page |
| `restaurant` | Menu, opening hours, story and bookings |
| `portfolio` | Selected work, with a page for each project |
| `blank` | A home page, about and contact. Build the rest yourself |

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/phones-dark.webp">
  <img src="docs/images/phones-light.webp" alt="The templates on phones, in light and dark" width="100%">
</picture>
</p>

## Install

You need Python 3.12, or Docker.

```bash
git clone https://github.com/Arioron-International/vex-cms.git
cd vex-cms
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py run
```

Open http://localhost:8000. The first screen asks for the setup code printed in
the terminal, a site name, your account and a template. The code stops anyone
else claiming your site before you do.

<details>
<summary><b>With Docker</b></summary>

```bash
docker compose up -d
docker compose logs site
```

The setup code is in the log, and the site is on port 8000.

</details>

<details>
<summary><b>Without a browser</b></summary>

```bash
.venv/bin/python manage.py setup --name "My site" --username owner --template blog
```

</details>

Ready for real visitors? See [Going live](docs/running.md#going-live).

## How it fits together

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img src="docs/images/architecture-light.svg" alt="Visitors and your team reach Vex CMS through nginx or Caddy. It keeps everything in one database, which can be saved as one backup file." width="100%">
</picture>
</p>

Flask, SQLAlchemy, Jinja2 and plain JavaScript, with no npm and no build step.
Fonts and icons load from public services (Google Fonts and cdnjs), so visitors'
browsers contact them. The dashboard also uses jsDelivr.

## Guides

| Guide | Read it to |
| --- | --- |
| [Editing your site](docs/editing.md) | Change pages, design, forms and menus |
| [Your own content types](docs/content-types.md) | Add events, recipes, properties and more |
| [Running Vex CMS](docs/running.md) | Go live, change settings, back up, restore and update |
| [Accounts and sign-in](docs/accounts.md) | Set staff roles and two-step sign-in |
| [Contributing](CONTRIBUTING.md) | Work on the code and run the tests |
| [Security](SECURITY.md) | Report a problem privately |
| [Changes](CHANGELOG.md) | See what is new |

## Not included yet

Image resizing, file uploads and email notices in forms, several languages,
and plugins.

## Licence

Copyright (C) 2026 Arioron

Vex CMS is free software under the GNU Affero General Public License,
version 3 or later. See [LICENSE](LICENSE). You can use, change and share it,
including commercially. If you pass on a copy, or let people use a changed
version over a network, you must offer them its source code under the same
licence. It comes with no warranty.
