# services/notification_service.py
from threading import Thread
from flask import current_app, render_template
from .email_service import send_email

class NotificationService:
    @staticmethod
    def send_daily_summary():
        """Send daily business summary email"""
        # Get daily stats
        daily_sales = db.execute_query('''
            SELECT SUM(total_amount) as total 
            FROM sales_invoices 
            WHERE CAST(invoice_date AS DATE) = CAST(GETDATE() AS DATE)
        ''')[0]['total'] or 0
        
        new_customers = db.execute_query('''
            SELECT COUNT(*) as count 
            FROM customers 
            WHERE CAST(created_at AS DATE) = CAST(GETDATE() AS DATE)
        ''')[0]['count'] or 0
        
        pending_orders = db.execute_query('''
            SELECT COUNT(*) as count 
            FROM purchase_orders 
            WHERE status = 'Pending'
        ''')[0]['count'] or 0
        
        # Send email
        subject = f"Daily Summary - {datetime.now().strftime('%Y-%m-%d')}"
        html = render_template('emails/daily_summary.html',
                             daily_sales=daily_sales,
                             new_customers=new_customers,
                             pending_orders=pending_orders)
        
        send_email(
            to='management@yourcompany.com',
            subject=subject,
            html_body=html
        )
    
    @staticmethod
    def send_payment_reminders():
        """Send payment due reminders"""
        overdue_invoices = db.execute_query('''
            SELECT c.customer_name, c.email, si.invoice_number, si.total_amount, si.due_date
            FROM sales_invoices si
            JOIN customers c ON si.customer_id = c.id
            WHERE si.status IN ('Pending', 'Partial')
            AND si.due_date < GETDATE()
        ''')
        
        for invoice in overdue_invoices:
            send_email(
                to=invoice['email'],
                subject=f'Payment Reminder: Invoice {invoice["invoice_number"]}',
                body=f'''Dear {invoice['customer_name']},
                
Your invoice {invoice['invoice_number']} for ₹{invoice['total_amount']:,.2f} 
was due on {invoice['due_date']}.

Please make payment at your earliest convenience.

Thank you,
TradeFlow Pro Team'''
            )