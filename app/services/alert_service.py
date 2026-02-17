# services/alert_service.py
from .email_service import send_email
from flask import current_app

class AlertService:
    @staticmethod
    def send_low_stock_alert(item):
        """
        Send low stock alert email
        
        Args:
            item: Dictionary with product details
        """
        subject = f"🚨 Low Stock Alert: {item.get('product_name', 'Unknown Product')}"
        
        # Plain text version
        body = f"""
TRADEFLOW PRO - LOW STOCK ALERT
{'='*50}

Product: {item.get('product_name', 'N/A')}
Code: {item.get('product_code', 'N/A')}
Current Stock: {item.get('current_stock', 0)} {item.get('unit', 'units')}
Reorder Level: {item.get('reorder_level', 0)} {item.get('unit', 'units')}
Supplier: {item.get('supplier_name', 'N/A')}
Last Updated: {item.get('updated_at', 'N/A')}

ACTION REQUIRED: Please reorder this item immediately.

{'='*50}
This is an automated alert from TradeFlow Pro.
"""
        
        # HTML version
        html_body = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; }}
        .alert {{ color: #721c24; background-color: #f8d7da; border: 1px solid #f5c6cb; padding: 15px; border-radius: 5px; }}
        .info {{ margin: 10px 0; }}
        .label {{ font-weight: bold; color: #333; }}
    </style>
</head>
<body>
    <div class="alert">
        <h2>🚨 Low Stock Alert</h2>
        <p><strong>{item.get('product_name', 'Unknown Product')}</strong> is below reorder level!</p>
    </div>
    
    <div class="info">
        <p><span class="label">Product Code:</span> {item.get('product_code', 'N/A')}</p>
        <p><span class="label">Current Stock:</span> 
           <span style="color: #dc3545; font-weight: bold;">
           {item.get('current_stock', 0)} {item.get('unit', 'units')}
           </span>
        </p>
        <p><span class="label">Reorder Level:</span> {item.get('reorder_level', 0)} {item.get('unit', 'units')}</p>
        <p><span class="label">Supplier:</span> {item.get('supplier_name', 'N/A')}</p>
    </div>
    
    <hr>
    <p><strong>Action Required:</strong> Please reorder this item immediately.</p>
    <p style="color: #666; font-size: 12px;">
        This is an automated alert from TradeFlow Pro • Generated on: {item.get('alert_time', 'N/A')}
    </p>
</body>
</html>
"""
        
        # Get admin email from config or database
        admin_email = current_app.config.get('ADMIN_EMAIL', 'admin@yourcompany.com')
        
        # Send email
        return send_email(
            to=admin_email,
            subject=subject,
            body=body,
            html_body=html_body
        )
    
    @staticmethod
    def send_payment_reminder(invoice):
        """Send payment reminder email"""
        # Similar implementation for payment reminders
        pass
    
    @staticmethod
    def send_order_confirmation(order):
        """Send order confirmation email"""
        # Similar implementation for order confirmations
        pass