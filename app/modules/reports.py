from flask import Blueprint, render_template, request, flash, redirect, url_for, session, jsonify, send_file
from functools import wraps
from datetime import datetime, timedelta, timezone
import json
import io
import csv
from ..database import db, log_activity
from ...decorators import role_required

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')
reports_access = role_required(['Owner', 'Admin', 'Accounts', 'Sales', 'Purchase'])
@reports_bp.route('/')
@reports_access
def index():
    """Reports dashboard"""
    return render_template('reports/index.html')

@reports_bp.route('/sales')
@reports_access
def sales_reports():
    """Sales reports"""
    try:
        date_from = request.args.get('date_from', 
                                   (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
        date_to = request.args.get('date_to', 
                                 datetime.now().strftime('%Y-%m-%d'))
        
        # Sales summary
        summary = db.execute_query('''
            SELECT 
                COUNT(*) as total_invoices,
                SUM(total_amount) as total_sales,
                SUM(amount_paid) as total_collected,
                SUM(balance_due) as outstanding
            FROM sales_invoices
            WHERE invoice_date BETWEEN ? AND ?
        ''', (date_from, date_to))
        
        summary = summary[0] if summary else {}
        
        # Customer-wise sales
        customer_sales = db.execute_query('''
            SELECT 
                c.customer_name,
                COUNT(si.id) as invoice_count,
                SUM(si.total_amount) as total_amount
            FROM sales_invoices si
            JOIN customers c ON si.customer_id = c.id
            WHERE si.invoice_date BETWEEN ? AND ?
            GROUP BY c.customer_name
            ORDER BY total_amount DESC
        ''', (date_from, date_to))
        
        return render_template('reports/sales.html',
                             summary=summary,
                             customer_sales=customer_sales,
                             date_from=date_from,
                             date_to=date_to)
        
    except Exception as e:
        flash('Error loading sales reports.', 'danger')
        return redirect(url_for('reports.index'))

@reports_bp.route('/purchase')
@reports_access
def purchase_reports():
    """Purchase reports"""
    try:
        date_from = request.args.get('date_from', 
                                   (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
        date_to = request.args.get('date_to', 
                                 datetime.now().strftime('%Y-%m-%d'))
        
        # Purchase summary
        summary = db.execute_query('''
            SELECT 
                COUNT(*) as total_pos,
                SUM(total_amount) as total_purchase
            FROM purchase_orders
            WHERE po_date BETWEEN ? AND ?
        ''', (date_from, date_to))
        
        summary = summary[0] if summary else {}
        
        # Supplier-wise purchase
        supplier_purchase = db.execute_query('''
            SELECT 
                s.supplier_name,
                COUNT(po.id) as po_count,
                SUM(po.total_amount) as total_amount
            FROM purchase_orders po
            JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.po_date BETWEEN ? AND ?
            GROUP BY s.supplier_name
            ORDER BY total_amount DESC
        ''', (date_from, date_to))
        
        return render_template('reports/purchase.html',
                             summary=summary,
                             supplier_purchase=supplier_purchase,
                             date_from=date_from,
                             date_to=date_to)
        
    except Exception as e:
        flash('Error loading purchase reports.', 'danger')
        return redirect(url_for('reports.index'))

@reports_bp.route('/accounts')
@reports_access
def accounts_reports():
    """Accounts reports"""
    try:
        # Outstanding receivables
        receivables = db.execute_query('''
            SELECT 
                c.customer_name,
                si.invoice_number,
                si.invoice_date,
                si.due_date,
                si.total_amount,
                si.amount_paid,
                si.balance_due
            FROM sales_invoices si
            JOIN customers c ON si.customer_id = c.id
            WHERE si.balance_due > 0
            ORDER BY si.due_date
        ''')
        
        return render_template('reports/accounts.html',
                             receivables=receivables)
        
    except Exception as e:
        flash('Error loading accounts reports.', 'danger')
        return redirect(url_for('reports.index'))        
    except Exception as e:
        print(f"Accounts reports error: {e}")
        flash('Error loading accounts reports.', 'danger')
        return redirect(url_for('reports.index'))

@reports_bp.route('/gst')
@reports_required
def gst_reports():
    """GST Reports"""
    try:
        month = request.args.get('month', datetime.now().strftime('%Y-%m'))
        year, month_num = month.split('-')
        
        # GST Summary
        gst_summary = db.execute_query('''
            SELECT 
                invoice_type,
                COUNT(*) as invoice_count,
                SUM(subtotal) as taxable_value,
                SUM(tax_amount) as total_tax,
                SUM(total_amount) as total_value
            FROM sales_invoices
            WHERE YEAR(invoice_date) = ? AND MONTH(invoice_date) = ?
            GROUP BY invoice_type
        ''', (year, month_num))
        
        # HSN-wise Summary
        hsn_summary = db.execute_query('''
            SELECT 
                sii.hsn_sac_code,
                SUM(sii.quantity) as total_quantity,
                SUM(sii.amount) as taxable_value,
                SUM(sii.tax_amount) as tax_amount,
                SUM(sii.amount + sii.tax_amount) as total_value
            FROM sales_invoice_items sii
            JOIN sales_invoices si ON sii.invoice_id = si.id
            WHERE YEAR(si.invoice_date) = ? AND MONTH(si.invoice_date) = ?
                AND sii.hsn_sac_code IS NOT NULL
            GROUP BY sii.hsn_sac_code
            ORDER BY taxable_value DESC
        ''', (year, month_num))
        
        # Export Invoices
        export_invoices = db.execute_query('''
            SELECT 
                si.invoice_number,
                si.invoice_date,
                c.customer_name,
                c.gst_number,
                si.subtotal,
                si.tax_amount,
                si.total_amount,
                si.shipping_terms,
                si.port_of_loading
            FROM sales_invoices si
            JOIN customers c ON si.customer_id = c.id
            WHERE si.invoice_type = 'Export'
                AND YEAR(si.invoice_date) = ? AND MONTH(si.invoice_date) = ?
            ORDER BY si.invoice_date
        ''', (year, month_num))
        
        return render_template('reports/gst.html',
                             gst_summary=gst_summary,
                             hsn_summary=hsn_summary,
                             export_invoices=export_invoices,
                             month=month)
        
    except Exception as e:
        print(f"GST reports error: {e}")
        flash('Error loading GST reports.', 'danger')
        return redirect(url_for('reports.index'))

@reports_bp.route('/export/<report_type>')
@reports_required
def export_report(report_type):
    """Export report to CSV"""
    try:
        date_from = request.args.get('date_from', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
        date_to = request.args.get('date_to', datetime.now().strftime('%Y-%m-%d'))
        
        if report_type == 'sales':
            data = db.execute_query('''
                SELECT 
                    si.invoice_number,
                    si.invoice_date,
                    c.customer_name,
                    c.gst_number,
                    si.subtotal,
                    si.tax_amount,
                    si.total_amount,
                    si.amount_paid,
                    si.balance_due,
                    si.status
                FROM sales_invoices si
                JOIN customers c ON si.customer_id = c.id
                WHERE si.invoice_date BETWEEN ? AND ?
                ORDER BY si.invoice_date
            ''', (date_from, date_to))
            
            filename = f'sales_report_{date_from}_to_{date_to}.csv'
            headers = ['Invoice No', 'Date', 'Customer', 'GST No', 'Subtotal', 'Tax', 'Total', 'Paid', 'Balance', 'Status']
            
        elif report_type == 'purchase':
            data = db.execute_query('''
                SELECT 
                    po.po_number,
                    po.po_date,
                    s.supplier_name,
                    s.gst_number,
                    po.subtotal,
                    po.tax_amount,
                    po.total_amount,
                    po.status,
                    po.expected_delivery_date
                FROM purchase_orders po
                JOIN suppliers s ON po.supplier_id = s.id
                WHERE po.po_date BETWEEN ? AND ?
                ORDER BY po.po_date
            ''', (date_from, date_to))
            
            filename = f'purchase_report_{date_from}_to_{date_to}.csv'
            headers = ['PO No', 'Date', 'Supplier', 'GST No', 'Subtotal', 'Tax', 'Total', 'Status', 'Expected Delivery']
        
        else:
            flash('Invalid report type.', 'danger')
            return redirect(url_for('reports.index'))
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        
        for row in data:
            writer.writerow([row.get(h.lower().replace(' ', '_').replace(' no', '_no')) for h in headers])
        
        # Prepare response
        output.seek(0)
        
        log_activity(session['user_id'], f'Exported {report_type} report', 'Reports')
        
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        print(f"Export report error: {e}")
        flash('Error exporting report.', 'danger')
        return redirect(url_for('reports.index'))

@reports_bp.route('/dashboard-data')
@reports_required
def dashboard_data():
    """API for dashboard charts"""
    try:
        # Last 6 months sales data
        sales_data = db.execute_query('''
            SELECT 
                FORMAT(DATEADD(month, DATEDIFF(month, 0, invoice_date), 0), 'yyyy-MM') as month,
                COUNT(*) as invoice_count,
                SUM(total_amount) as total_sales
            FROM sales_invoices
            WHERE invoice_date >= DATEADD(month, -6, GETDATE())
            GROUP BY FORMAT(DATEADD(month, DATEDIFF(month, 0, invoice_date), 0), 'yyyy-MM')
            ORDER BY month
        ''')
        
        # Top customers
        top_customers = db.execute_query('''
            SELECT TOP 5
                c.customer_name,
                SUM(si.total_amount) as total_sales
            FROM sales_invoices si
            JOIN customers c ON si.customer_id = c.id
            WHERE si.invoice_date >= DATEADD(month, -3, GETDATE())
            GROUP BY c.customer_name
            ORDER BY total_sales DESC
        ''')
        
        # Invoice status distribution
        status_distribution = db.execute_query('''
            SELECT 
                status,
                COUNT(*) as count
            FROM sales_invoices
            WHERE invoice_date >= DATEADD(month, -3, GETDATE())
            GROUP BY status
        ''')
        
        return jsonify({
            'sales_data': sales_data,
            'top_customers': top_customers,
            'status_distribution': status_distribution
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500