# Contributing

Bug reports, ideas and fixes are welcome. For a larger change, please open an
issue first so nobody spends time on something that will not fit.

Security problems go through [SECURITY.md](SECURITY.md), not a public issue.

## Set up

You need Python 3.12.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

The tests make their own throwaway databases, so they never touch your site.

## How it is built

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
| `app/static/js/builder*.js` | the editor |

Everything the editor changes is stored in the `site_documents` table. With
nothing in it, the site renders from the defaults in the code. To add a section
type, add an entry to `blocks.py` and a template beside the others.

Each starter template is one JSON file in `app/kits/`, holding settings, pages
and example content. They contain no code, so adding one means adding a file.
The tests open every link in every template.

## Before you send a change

- Run the tests, and add one for what you fixed or added.
- Keep it to one topic, and match the code around it.
- No npm packages and no build step.
- If a new package is needed, give its exact version in `requirements.txt`.
- Add a line to [CHANGELOG.md](CHANGELOG.md) if people will notice the change.

Vex CMS is under the AGPL, version 3 or later, and so is what you contribute.
