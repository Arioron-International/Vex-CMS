"""The visual editor's rendering side.

    store.py     documents (layouts, theme, wording) and the draft overlay
    theme.py     design controls -> CSS custom properties
    blocks.py    the block library: every section type and its fields
    pages.py     the default layout of every built-in page
    render.py    helpers that block templates use to print editable content
    art.py       deterministic drawn artwork
    diagram.py   diagrams and charts, as data -> SVG

Nothing here writes to the database; see app/admin/views/builder.py.
"""
