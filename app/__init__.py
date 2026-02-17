# app/__init__.py - FIXED VERSION
from flask import Flask, app
import os
from datetime import datetime

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'dev'  # Dummy key for development only
    # Configuration
    app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10MB max file size
    app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
    app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'jpg', 'jpeg', 'png', 'doc', 'docx'}
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.config['SESSION_TYPE'] = 'filesystem'
    app.config['PERMANENT_SESSION_LIFETIME'] = 1800  # 30 minutes
    # Email configuration
    app.config['MAIL_SERVER'] = 'smtp.gmail.com'  # or your SMTP server
    app.config['MAIL_PORT'] = 587
    app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'true').lower() == 'true'
    app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', 'ankurchaudhary629@gmail.com')
    app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', 'Ankur@2005')
    app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'ankurchaudhary629@gmail.com')
    app.config['MAIL_MAX_EMAILS'] = None
    app.config['MAIL_ASCII_ATTACHMENTS'] = False

    os.makedirs(os.path.join(app.root_path, 'static', 'uploads', 'custom_clearance'), exist_ok=True)
    os.makedirs(os.path.join(app.root_path, 'static', 'uploads', 'shipments'), exist_ok=True)
    os.makedirs(os.path.join(app.root_path, 'static', 'uploads', 'pod'), exist_ok=True)

    
    # Add current time to template context
    # In app/__init__.py
    @app.context_processor
    def utility_processor():
     return dict(now=datetime.now())   # ← object, not function
    
    # Register blueprints - IMPORT ONLY THE BLUEPRINT
    from app.routes import bp  # ONLY import the blueprint
    app.register_blueprint(bp)
    
    return app