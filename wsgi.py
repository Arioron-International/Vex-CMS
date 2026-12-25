"""For production servers: gunicorn --preload wsgi:app"""

from app import create_app
from app.setup.install import announce

app = create_app()
announce(app)
