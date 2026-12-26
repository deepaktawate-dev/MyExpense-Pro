import pytest

from app import create_app
from app.extensions import db
from config import Config


# ==========================================
# TEST CONFIGURATION
# ==========================================

class TestConfig(Config):

    TESTING = True

    SECRET_KEY = "test-secret-key"

    WTF_CSRF_ENABLED = False

    # IMPORTANT:
    # Tests must always use in-memory database.
    # Never use the real project database.
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


# ==========================================
# APPLICATION FIXTURE
# ==========================================

@pytest.fixture()
def app():

    # Configuration is loaded BEFORE extensions initialize.
    app = create_app(TestConfig)

    with app.app_context():

        # Safety check: prevent tests from using a disk database.
        assert db.engine.url.database == ":memory:"

        db.create_all()

        yield app

        db.session.remove()
        db.drop_all()


# ==========================================
# CLIENT FIXTURE
# ==========================================

@pytest.fixture()
def client(app):

    return app.test_client()