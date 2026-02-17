# app/utils.py
from datetime import datetime
import json

def generate_invoice_number():
    """Generate invoice number with format INV-YYYY-MM-NNNN"""
    year = datetime.now().year
    month = datetime.now().strftime('%m')
    
    # This should query your database for the last invoice number
    # For now, return a placeholder
    return f"INV-{year}-{month}-0001"

def generate_po_number():
    """Generate purchase order number"""
    year = datetime.now().year
    month = datetime.now().strftime('%m')
    return f"PO-{year}-{month}-0001"

def get_menu_permissions(role_names):
    """Return menu permissions based on roles"""
    menu_structure = {
        'dashboard': ['Owner', 'Admin', 'Sales', 'Purchase', 'Accounts', 'Marketing', 'Logistics', 'Customs'],
        'employees': ['Owner', 'Admin'],
        'companies': ['Owner', 'Admin', 'Accounts'],
        'customers': ['Owner', 'Admin', 'Sales', 'Accounts'],
        'suppliers': ['Owner', 'Admin', 'Purchase', 'Accounts'],
        'purchase': ['Owner', 'Admin', 'Purchase'],
        'sales': ['Owner', 'Admin', 'Sales'],
        'logistics': ['Owner', 'Admin', 'Logistics', 'Sales'],
        'customs': ['Owner', 'Admin', 'Customs', 'Logistics'],
        'reports': ['Owner', 'Admin', 'Accounts', 'Sales', 'Purchase'],
        'products': ['Owner', 'Admin', 'Sales', 'Purchase'],
    }
    
    permissions = {}
    for menu, allowed_roles in menu_structure.items():
        if any(role in role_names for role in allowed_roles):
            permissions[menu] = True
        else:
            permissions[menu] = False
    
    return permissions

def calculate_gst(amount, gst_rate, invoice_type='Local'):
    """Calculate GST amounts"""
    if invoice_type == 'Local':
        cgst = sgst = (amount * gst_rate) / (100 * 2)
        igst = 0
    else:
        cgst = sgst = 0
        igst = (amount * gst_rate) / 100
    
    return {
        'cgst': cgst,
        'sgst': sgst,
        'igst': igst,
        'total_tax': cgst + sgst + igst
    }

def log_activity(user_id, action, module=None, details=None):
    """Log user activity"""
    from .database import db
    from datetime import datetime, timezone
    
    try:
        details_json = json.dumps(details) if details else None
        
        # You'll need to implement this in your database.py
        db.execute_query('''
            INSERT INTO activity_logs (user_id, action, module, details, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, action, module, details_json, datetime.now(timezone.utc)))
    except Exception as e:
        print(f"Error logging activity: {e}")

# app/utils.py - Add these helper functions
from datetime import datetime

def format_currency(value):
    """Format number as currency"""
    try:
        return f"₹{float(value):,.2f}"
    except:
        return "₹0.00"

def status_badge_color(status):
    """Return Bootstrap badge color based on status"""
    status_colors = {
        'Active': 'success',
        'Inactive': 'secondary',
        'Draft': 'info',
        'Sent': 'primary',
        'Paid': 'success',
        'Pending': 'warning',
        'Completed': 'success',
        'Cancelled': 'danger',
        'Overdue': 'danger',
        'Partially Paid': 'warning'
    }
    return status_colors.get(status, 'secondary')

def format_date(date_string):
    """Format date string"""
    try:
        if not date_string:
            return ''
        date_obj = datetime.strptime(date_string, '%Y-%m-%d')
        return date_obj.strftime('%d-%m-%Y')
    except:
        return date_string

def get_user_roles(user_id):
    """Get roles for a user"""
    from .database import db
    
    try:
        roles = db.execute_query('''
            SELECT r.name FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ?
        ''', (user_id,))
        
        return [r['name'] for r in roles]
    except:
        return []        