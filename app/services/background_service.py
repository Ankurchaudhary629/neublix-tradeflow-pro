# services/background_service.py
import threading
import time
from datetime import datetime
from flask import current_app
from .alert_service import AlertService

class BackgroundService:
    def __init__(self, app):
        self.app = app
        self.running = False
        self.thread = None
        
    def start(self):
        """Start background services"""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
            current_app.logger.info("Background services started")
    
    def stop(self):
        """Stop background services"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        current_app.logger.info("Background services stopped")
    
    def _run(self):
        """Main background service loop"""
        with self.app.app_context():
            while self.running:
                try:
                    # Check for low stock every hour
                    if datetime.now().hour % 1 == 0 and datetime.now().minute < 5:
                        self.check_low_stock()
                    
                    # Other background tasks...
                    
                    time.sleep(60)  # Check every minute
                    
                except Exception as e:
                    current_app.logger.error(f"Background service error: {str(e)}")
                    time.sleep(300)  # Wait 5 minutes on error
    
    def check_low_stock(self):
        """Check for low stock items and send alerts"""
        from database import db
        
        try:
            query = """
                SELECT i.*, s.supplier_name
                FROM inventory i
                LEFT JOIN suppliers s ON i.supplier_id = s.id
                WHERE i.current_stock <= i.reorder_level
                AND i.status = 'Active'
            """
            
            low_stock_items = db.execute_query(query) or []
            
            for item in low_stock_items:
                item['alert_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                AlertService.send_low_stock_alert(item)
                
                current_app.logger.info(
                    f"Low stock alert sent for {item.get('product_name')} "
                    f"(Stock: {item.get('current_stock')}, Reorder: {item.get('reorder_level')})"
                )
                
        except Exception as e:
            current_app.logger.error(f"Failed to check low stock: {str(e)}")