from ...decorators import role_required
# app/routes/logistics.py
from flask import Blueprint, render_template, request, flash, redirect, url_for, session, jsonify
from functools import wraps
from datetime import datetime
from ..database import db

logistics_bp = Blueprint('logistics', __name__, url_prefix='/logistics')

@logistics_bp.route('/')
def logistics():
    return "Logistics module - Coming Soon"

logistics_access = role_required(['Logistics', 'Owner', 'Admin', 'Sales'])
@logistics_bp.route('/shipments')
@logistics_access
def shipments():
    """List all shipments"""
    try:
        status = request.args.get('status', 'all')
        
        query = '''
            SELECT s.*, si.invoice_number, c.customer_name
            FROM shipments s
            LEFT JOIN sales_invoices si ON s.invoice_id = si.id
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE 1=1
        '''
        params = []
        
        if status != 'all':
            query += ' AND s.status = ?'
            params.append(status)
        
        query += ' ORDER BY s.created_date DESC'
        
        shipments_list = db.execute_query(query, params)
        
        return render_template('logistics/shipments.html',
                             shipments=shipments_list,
                             status=status)
        
    except Exception as e:
        flash('Error loading shipments.', 'danger')
        return redirect(url_for('main.dashboard'))

@logistics_bp.route('/shipments/create', methods=['GET', 'POST'])
@logistics_access
def create_shipment():
    """Create new shipment"""
    if request.method == 'POST':
        try:
            # Generate shipment number
            shipment_number = generate_document_number('SHIP')
            
            # Get form data
            invoice_id = request.form.get('invoice_id')
            transport_mode = request.form.get('transport_mode')
            carrier_name = request.form.get('carrier_name')
            tracking_number = request.form.get('tracking_number')
            shipment_date = request.form.get('shipment_date')
            
            # Insert shipment
            db.execute_query('''
                INSERT INTO shipments (
                    shipment_number, invoice_id, transport_mode,
                    carrier_name, tracking_number, shipment_date,
                    status, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, 'Created', ?)
            ''', (
                shipment_number, invoice_id, transport_mode,
                carrier_name, tracking_number, shipment_date,
                session['user_id']
            ))
            
            flash(f'Shipment {shipment_number} created successfully!', 'success')
            return redirect(url_for('logistics.shipments'))
            
        except Exception as e:
            flash('Error creating shipment.', 'danger')
            return redirect(url_for('logistics.create_shipment'))
    
    # GET request - show form
    invoices = db.execute_query('''
        SELECT si.id, si.invoice_number, c.customer_name
        FROM sales_invoices si
        JOIN customers c ON si.customer_id = c.id
        WHERE si.status IN ('Sent', 'Paid', 'Partially Paid')
        ORDER BY si.invoice_date DESC
    ''')
    
    return render_template('logistics/create_shipment.html', invoices=invoices)

@logistics_bp.route('/shipments/<int:id>')
@logistics_access
def view_shipment(id):
    """View shipment details"""
    try:
        shipment = db.execute_query('''
            SELECT s.*, si.invoice_number, c.customer_name,
                   c.address_line1, c.address_line2, c.city,
                   c.state, c.postal_code, c.country
            FROM shipments s
            LEFT JOIN sales_invoices si ON s.invoice_id = si.id
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE s.id = ?
        ''', (id,))
        
        if not shipment:
            flash('Shipment not found.', 'danger')
            return redirect(url_for('logistics.shipments'))
        
        shipment = shipment[0]
        return render_template('logistics/view_shipment.html', shipment=shipment)
        
    except Exception as e:
        flash('Error loading shipment.', 'danger')
        return redirect(url_for('logistics.shipments'))

def generate_document_number(prefix):
    """Generate unique document numbers"""
    year = datetime.now().year
    month = datetime.now().strftime('%m')
    
    last_doc = db.execute_query(f'''
        SELECT TOP 1 shipment_number 
        FROM shipments 
        WHERE shipment_number LIKE ?
        ORDER BY shipment_number DESC
    ''', (f'{prefix}-{year}-{month}-%',))
    
    if last_doc:
        last_num = int(last_doc[0]['shipment_number'].split('-')[-1])
        new_num = last_num + 1
    else:
        new_num = 1
    
    return f'{prefix}-{year}-{month}-{new_num:04d}'