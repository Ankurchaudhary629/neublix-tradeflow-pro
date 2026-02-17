import os
from datetime import timedelta

# Base directory
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    """Base configuration - use .env for secrets and database (SQL Server via app/database.py)."""
    SECRET_KEY = os.environ.get('SECRET_KEY')

    # Session configuration
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    
    # Application settings
    DEBUG = True
    ITEMS_PER_PAGE = 20
    
    # File upload
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
    
    # GST Rates (from env or defaults for app logic only)
    GST_RATES = {
        '0': int(os.getenv('GST_RATE_0', '0')),
        '5': int(os.getenv('GST_RATE_5', '5')),
        '12': int(os.getenv('GST_RATE_12', '12')),
        '18': int(os.getenv('GST_RATE_18', '18')),
        '28': int(os.getenv('GST_RATE_28', '28')),
    }

    # Email Configuration (set in .env)
    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', '587'))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_USERNAME = os.getenv('MAIL_USERNAME')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER')
    
    # Logging
    LOG_TO_FILE = True
    LOG_FILE = 'logs/tradeflow.log'
    LOG_MAX_BYTES = 10240  # 10KB
    LOG_BACKUP_COUNT = 10