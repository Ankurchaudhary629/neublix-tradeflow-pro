# services/inventory_alerts.py
class InventoryAlertService:
    @staticmethod
    def check_and_alert_low_stock():
        """Check for low stock and send alerts"""
        low_stock_items = db.execute_query('''
            SELECT i.*, s.supplier_name, s.email as supplier_email
            FROM inventory i
            LEFT JOIN suppliers s ON i.supplier_id = s.id
            WHERE i.current_stock <= i.reorder_level
            AND i.status = 'Active'
        ''')
        
        for item in low_stock_items:
            # Alert manager
            send_email(
                to='inventory@yourcompany.com',
                subject=f'🚨 Low Stock Alert: {item["product_name"]}',
                html_body=render_template('emails/low_stock_alert.html', item=item)
            )
            
            # Auto-generate PO for supplier
            if item['supplier_email']:
                send_email(
                    to=item['supplier_email'],
                    subject=f'Purchase Request: {item["product_name"]}',
                    body=f'''Dear {item['supplier_name']},
                    
We would like to place an order for:
Product: {item['product_name']} ({item['product_code']})
Quantity: {item['reorder_level'] * 2} {item['unit']}

Please confirm availability and pricing.

Best regards,
{current_app.config['COMPANY_NAME']}'''
                )