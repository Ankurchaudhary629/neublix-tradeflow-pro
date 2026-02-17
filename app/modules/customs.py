from ...decorators import role_required
# app/routes/customs.py
from flask import Blueprint, render_template, request, flash, redirect, url_for, session, jsonify
from functools import wraps
from datetime import datetime
from ..database import db

customs_bp = Blueprint('customs', __name__, url_prefix='/customs')

customs_access = role_required(['Customs', 'Owner', 'Admin', 'Logistics'])
@customs_bp.route('/clearances')
@customs_access
def clearances():
    """List all custom clearances"""
    try:
        clearance_type = request.args.get('type', 'all')
        
        query = '''
            SELECT cc.*, si.invoice_number, c.customer_name
            FROM custom_clearances cc
            LEFT JOIN sales_invoices si ON cc.related_invoice_id = si.id
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE 1=1
        '''
        params = []
        
        if clearance_type != 'all':
            query += ' AND cc.clearance_type = ?'
            params.append(clearance_type)
        
        query += ' ORDER BY cc.created_date DESC'
        
        clearances = db.execute_query(query, params)
        
        return render_template('customs/clearances.html',
                             clearances=clearances,
                             clearance_type=clearance_type)
        
    except Exception as e:
        flash('Error loading clearances.', 'danger')
        return redirect(url_for('main.dashboard'))

@customs_bp.route('/clearances/create', methods=['GET', 'POST'])
@customs_access
def create_clearance():
    """Create new custom clearance"""
    if request.method == 'POST':
        try:
            # Generate shipping bill number
            clearance_type = request.form.get('clearance_type')
            prefix = 'IMP' if clearance_type == 'Import' else 'EXP'
            shipping_bill_number = generate_clearance_number(prefix)
            
            # Get form data
            invoice_id = request.form.get('invoice_id')
            bill_of_entry = request.form.get('bill_of_entry')
            port_of_loading = request.form.get('port_of_loading')
            custom_agent = request.form.get('custom_agent')
            filed_date = request.form.get('filed_date')
            
            # Insert clearance
            db.execute_query('''
                INSERT INTO custom_clearances (
                    clearance_type, shipping_bill_number, bill_of_entry,
                    port_of_loading, custom_agent, filed_date,
                    status, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?)
            ''', (
                clearance_type, shipping_bill_number, bill_of_entry,
                port_of_loading, custom_agent, filed_date,
                session['user_id']
            ))
            
            flash(f'Custom clearance {shipping_bill_number} created successfully!', 'success')
            return redirect(url_for('customs.clearances'))
            
        except Exception as e:
            flash('Error creating custom clearance.', 'danger')
            return redirect(url_for('customs.create_clearance'))
    
    # GET request - show form
    invoices = db.execute_query('''
        SELECT si.id, si.invoice_number, c.customer_name, si.invoice_type
        FROM sales_invoices si
        JOIN customers c ON si.customer_id = c.id
        WHERE si.invoice_type IN ('Export', 'Import')
        ORDER BY si.invoice_date DESC
    ''')
    
    return render_template('customs/create_clearance.html', invoices=invoices)

@customs_bp.route('/clearances/<int:id>')
@customs_access
def view_clearance(id):
    """View custom clearance details"""
    try:
        clearance = db.execute_query('''
            SELECT cc.*, si.invoice_number, c.customer_name
            FROM custom_clearances cc
            LEFT JOIN sales_invoices si ON cc.related_invoice_id = si.id
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE cc.id = ?
        ''', (id,))
        
        if not clearance:
            flash('Clearance not found.', 'danger')
            return redirect(url_for('customs.clearances'))
        
        clearance = clearance[0]
        return render_template('customs/view_clearance.html', clearance=clearance)
        
    except Exception as e:
        flash('Error loading clearance.', 'danger')
        return redirect(url_for('customs.clearances'))

def generate_clearance_number(prefix):
    """Generate custom clearance number"""
    year = datetime.now().year
    month = datetime.now().strftime('%m')
    
    last_doc = db.execute_query(f'''
        SELECT TOP 1 shipping_bill_number 
        FROM custom_clearances 
        WHERE shipping_bill_number LIKE ?
        ORDER BY shipping_bill_number DESC
    ''', (f'{prefix}/{year}-{month}/%',))
    
    if last_doc:
        last_num = int(last_doc[0]['shipping_bill_number'].split('/')[-1])
        new_num = last_num + 1
    else:
        new_num = 1
    
    return f'{prefix}/{year}-{month}/{new_num:05d}'