# app/__init__.py
#
# Application factory för Flask.
# Denna fil bygger hela applikationen:
# 1. Läser konfiguration
# 2. Kopplar databasen
# 3. Aktiverar autentisering
# 4. Registrerar blueprints (routes)
# 5. Lägger till CLI-kommandon
# 6. Registrerar felhantering
#
# Vi använder create_app() istället för en global Flask-instans
# för att undvika cirkulära importer och göra applikationen
# enklare att testa och vidareutveckla.

import os
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, render_template
from sqlalchemy.exc import SQLAlchemyError
from app.extensions import db
from app.services.auth import register_auth
from app.services.utils import SWEDEN_TZ, utcify
from datetime import datetime
from app.config import MAX_CONTENT_LENGTH
        
def register_blueprints(app):
    from app.routes.assignments import assignments_bp
    from app.routes.auth import auth_bp
    from app.routes.gamification import gamification_bp
    from app.routes.groups import groups_bp
    from app.routes.main import main_bp
    from app.routes.media import media_bp
    from app.routes.questions import questions_bp
    from app.routes.responses import responses_bp
    from app.routes.statistics import statistics_bp
    from app.routes.student import student_bp
    from app.routes.students import students_bp
    from app.routes.tags import tags_bp
    from app.routes.templates import templates_bp
    app.register_blueprint(assignments_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(gamification_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(media_bp)
    app.register_blueprint(questions_bp)
    app.register_blueprint(responses_bp)
    app.register_blueprint(statistics_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(tags_bp)
    app.register_blueprint(templates_bp)

load_dotenv()

def configure_app(app):
    """
    Grundkonfiguration av Flask-applikationen.
    Här sätts:
    - databasanslutning
    - secret key
    - andra globala Flask-inställningar
    Miljövariabler prioriteras framför standardvärden.
    """
    default_db = "sqlite:///mina_elever.db"
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", default_db)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")
    upload_folder = Path(app.instance_path) / "uploads"
    upload_folder.mkdir(parents=True, exist_ok=True)
    app.config["UPLOAD_FOLDER"] = upload_folder

def register_commands(app):
    @app.cli.command("create-db")
    def create_db():
        with app.app_context():
            db.create_all()
            print("Databasen är skapad!")

def register_error_handlers(app):
    @app.errorhandler(SQLAlchemyError)
    def handle_sqlalchemy_error(error):
        db.session.rollback()
        return (
            render_template(
                "errors/db_error.html",
                error=error
            ),
            500,
        )    
    @app.errorhandler(404)
    def page_not_found(error):
        return render_template(
            "errors/404.html"
        ), 404
    @app.errorhandler(500)
    def internal_server_error(error):
        original = getattr(error, "original_exception", None)

        if original:
            app.logger.error(
                "Ursprungligt serverfel:",
                exc_info=(
                    type(original),
                    original,
                    original.__traceback__
                )
            )
        else:
            app.logger.error("500-fel: %s", error)

        return render_template(
            "errors/500.html",
            error=error
        ), 500

def local_datetime(dt):
    if dt is None:
        return ""
    return utcify(dt).astimezone(SWEDEN_TZ).strftime(
        "%Y-%m-%d %H:%M"
    )

def create_app():
    """
    Skapar och returnerar Flask-applikationen.
    Detta är startpunkten som används av run.py:
        from app import create_app
        app = create_app()
    All uppbyggnad av applikationen sker här.
    """
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static"
        )

    @app.context_processor
    def inject_now():
        return {"now": datetime.now()}

    configure_app(app)
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
    db.init_app(app)
    register_auth(app)
    app.jinja_env.filters["local_datetime"] = local_datetime
    register_blueprints(app)
    register_commands(app)
    register_error_handlers(app) 
    return app