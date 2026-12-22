
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


# Database
db = SQLAlchemy()

# Database migrations
migrate = Migrate()

# Authentication management
login_manager = LoginManager()

# CSRF security
csrf = CSRFProtect()

# Rate limiting
limiter = Limiter(
    get_remote_address
)
