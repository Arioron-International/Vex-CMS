import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cms-test-")
for name in ("DATABASE_URL", "SETUP_CODE", "SECRET_KEY", "HTTPS_ONLY", "PROXY_COUNT", "TTS_ENABLED"):
    os.environ[name] = ""

import pytest

from app import create_app
from app.auth import throttle
from app.setup import install
from config import Config

PASSWORD = "a-long-test-password"


@pytest.fixture
def app(tmp_path):
    throttle._failures.clear()

    class TestConfig(Config):
        TESTING = True
        WTF_CSRF_ENABLED = False
        DATA_DIR = str(tmp_path)
        SQLALCHEMY_DATABASE_URI = "sqlite:///%s" % (tmp_path / "site.db")

    return create_app(TestConfig)


@pytest.fixture
def make(app):
    """make('blog') -> (visitor, signed-in owner)"""
    def build(kit="blank"):
        with app.app_context():
            install.install("Test site", "owner", PASSWORD, kit, "hello@example.com")
        owner = app.test_client()
        assert owner.post("/admin/login", data={"username": "owner", "password": PASSWORD}).status_code == 302
        return app.test_client(), owner
    return build
