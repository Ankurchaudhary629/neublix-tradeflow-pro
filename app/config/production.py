# app/config/production.py
import os

class ProductionConfig:
    DEBUG = False
    TESTING = False
    
    # Security
    SECRET_KEY = os.environ.get('SECRET_KEY')
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_HTTPONLY = True
    
    # Database
    SQL_SERVER = os.environ.get('PROD_SQL_SERVER')
    SQL_DATABASE = os.environ.get('PROD_SQL_DATABASE')
    SQL_USERNAME = os.environ.get('PROD_SQL_USERNAME')
    SQL_PASSWORD = os.environ.get('PROD_SQL_PASSWORD')
    
    # Email
    MAIL_SERVER = os.environ.get('MAIL_SERVER')
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    
    # Logging
    LOG_LEVEL = 'INFO'
    LOG_FILE = '/var/log/tradeflow/app.log'
    
    # Rate limiting
    RATELIMIT_ENABLED = True
    RATELIMIT_STORAGE_URL = 'redis://localhost:6379'