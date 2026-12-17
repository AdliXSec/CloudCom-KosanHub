"""App factory KosanHub."""
from flask import Flask
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.proxy_fix import ProxyFix

db = SQLAlchemy()
migrate = Migrate()


def create_app(config_class=None):
    app = Flask(__name__)
    # Hormati header X-Forwarded-* dari reverse proxy Azure App Service / Nginx.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    if config_class is None:
        from kosanhub.config import Config

        config_class = Config
    app.config.from_object(config_class)
    app.json.sort_keys = False

    db.init_app(app)
    migrate.init_app(app, db, directory="migrations")

    from kosanhub import models  # noqa: F401  (daftarkan model ke metadata)
    from kosanhub.errors import register_error_handlers
    from kosanhub.routes import register_blueprints

    register_error_handlers(app)
    register_blueprints(app)

    from kosanhub.seeder import register_cli

    register_cli(app)
    return app
