# logging_config.py
import logging
from logging.handlers import RotatingFileHandler
import os

def setup_logging(app):
    """
    Setup application logging
    
    Args:
        app: Flask application instance
    """
    # Create logs directory if it doesn't exist
    log_dir = 'logs'
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # Remove default handlers
    for handler in app.logger.handlers[:]:
        app.logger.removeHandler(handler)
    
    # Set log level
    app.logger.setLevel(logging.INFO)
    
    # Console handler (always)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    console_handler.setFormatter(console_format)
    app.logger.addHandler(console_handler)
    
    # File handler (for production)
    if not app.debug and app.config.get('LOG_TO_FILE', True):
        log_file = app.config.get('LOG_FILE', 'logs/tradeflow.log')
        max_bytes = app.config.get('LOG_MAX_BYTES', 10240)
        backup_count = app.config.get('LOG_BACKUP_COUNT', 10)
        
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count
        )
        file_handler.setLevel(logging.INFO)
        file_format = logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
        )
        file_handler.setFormatter(file_format)
        app.logger.addHandler(file_handler)
        
        app.logger.info('=' * 60)
        app.logger.info('TradeFlow Pro Application Started')
        app.logger.info(f'Logging to file: {log_file}')
        app.logger.info('=' * 60)
    
    # SQL logging (optional)
    if app.config.get('LOG_SQL', False):
        logging.getLogger('sqlalchemy.engine').setLevel(logging.INFO)