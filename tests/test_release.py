"""What someone installing a release relies on."""

import re
from pathlib import Path

from app.setup import install
from tests.conftest import PASSWORD
from version import VERSION

ROOT = Path(__file__).parent.parent


def test_the_version_is_shown_and_explained(make):
    _, owner = make()
    assert "Vex CMS " + VERSION in owner.get("/admin/health").get_data(as_text=True)
    assert "## " + VERSION in (ROOT / "CHANGELOG.md").read_text()


def test_every_package_has_an_exact_version():
    lines = [line for line in (ROOT / "requirements.txt").read_text().splitlines() if line and not line.startswith("#")]
    assert lines and all(re.fullmatch(r"[\w.-]+==[\w.]+", line) for line in lines)


def test_the_setup_command_in_the_readme_works(app):
    name, user, kit = re.search(r'manage.py setup --name "(.+?)" --username (\S+) --template (\S+)', (ROOT / "README.md").read_text()).groups()
    with app.app_context():
        install.install(name, user, PASSWORD, kit, "")
        assert install.is_installed()
